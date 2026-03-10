"""Entry point — wires everything together and starts the Discord bot + scheduler."""

from __future__ import annotations

import asyncio
import logging
import sys

from openai import AsyncOpenAI

from src.config import load_config
from src.db.models import init_db
from src.db.queries import get_or_create_user
from src.discord_bot.bot import XCopilotBot
from src.drafting.voice import load_voice_profile
from src.ingestion.client import XReadClient
from src.posting.auth import build_tweepy_client
from src.scheduler.loop import create_scheduler, run_pipeline
from src.scoring.relevance import prime_niche_embedding

import aiosqlite

# ─── Logging ──────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger(__name__)


async def _async_main() -> None:
    # ── Config ─────────────────────────────────────────────────────────────────
    cfg = load_config()
    logger.info("XCopilot starting up…")

    # ── Database ───────────────────────────────────────────────────────────────
    await init_db(cfg.db_path)

    async with aiosqlite.connect(cfg.db_path) as db:
        user = await get_or_create_user(db, x_username="default")
        user_id = user.id
        logger.info("Running as user_id=%s", user_id)

    # ── Clients ────────────────────────────────────────────────────────────────
    read_client = XReadClient(cfg.x_read_base_url, cfg.x_read_key)
    groq_client = AsyncOpenAI(
        base_url="https://api.groq.com/openai/v1",
        api_key=cfg.groq_api_key,
    )
    tweepy_client = build_tweepy_client(
        cfg.x_api_key, cfg.x_api_secret, cfg.x_access_token, cfg.x_access_token_secret
    )

    # ── Voice profile ──────────────────────────────────────────────────────────
    voice_profile = load_voice_profile(cfg.voice_examples_path)

    # ── Niche embedding (warm up model now, not on first tweet) ────────────────
    async with aiosqlite.connect(cfg.db_path) as db:
        user_row = await get_or_create_user(db, "default")
        niche = user_row.niche_description or "technology, startups, software engineering, AI"

    logger.info("Warming up sentence-transformer model…")
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, prime_niche_embedding, niche)

    # ── Discord bot ────────────────────────────────────────────────────────────
    bot = XCopilotBot(
        channel_id=cfg.discord_channel_id,
        db_path=cfg.db_path,
        max_regenerations=cfg.max_regenerations,
        groq_client=groq_client,
        voice_profile=voice_profile,
        tweepy_client=tweepy_client,
    )

    # ── Scheduler ──────────────────────────────────────────────────────────────
    scheduler = create_scheduler(
        db_path=cfg.db_path,
        read_client=read_client,
        groq_client=groq_client,
        discord_bot=bot,
        voice_profile=voice_profile,
        user_id=user_id,
        score_threshold=cfg.score_threshold,
        max_tweets_per_run=cfg.max_tweets_per_run,
        interval_minutes=cfg.poll_interval_minutes,
    )

    # ── on_ready hook: start scheduler and run pipeline immediately ────────────
    @bot.event
    async def on_ready() -> None:
        logger.info("Bot ready as %s", bot.user)
        scheduler.start()
        logger.info(
            "Scheduler started — pipeline will run every %d minutes",
            cfg.poll_interval_minutes,
        )
        asyncio.create_task(
            run_pipeline(
                db_path=cfg.db_path,
                read_client=read_client,
                groq_client=groq_client,
                discord_bot=bot,
                voice_profile=voice_profile,
                user_id=user_id,
                score_threshold=cfg.score_threshold,
                max_tweets_per_run=cfg.max_tweets_per_run,
            )
        )

    # ── Run ────────────────────────────────────────────────────────────────────
    try:
        await bot.start(cfg.discord_bot_token)
    finally:
        scheduler.shutdown(wait=False)
        await read_client.close()
        await groq_client.close()
        logger.info("XCopilot shut down cleanly.")


def main() -> None:
    asyncio.run(_async_main())


if __name__ == "__main__":
    main()
