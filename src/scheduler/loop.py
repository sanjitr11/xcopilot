"""APScheduler async loop — runs the full pipeline on a fixed interval."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import aiosqlite
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from openai import AsyncOpenAI

from src.db.queries import (
    get_seen_tweet_by_id,
    insert_draft,
    update_tweet_score,
    update_tweet_status,
)
from src.drafting.drafter import draft_reply
from src.drafting.voice import VoiceProfile
from src.ingestion.client import XReadClient
from src.ingestion.poller import poll_once
from src.scoring.scorer import compute_score

logger = logging.getLogger(__name__)


async def run_pipeline(
    db_path: Path,
    read_client: XReadClient,
    groq_client: AsyncOpenAI,
    discord_bot: Any,  # XCopilotBot — avoids circular import
    voice_profile: VoiceProfile,
    user_id: int,
    score_threshold: float,
    max_tweets_per_run: int,
) -> None:
    """One full pipeline run: ingest → score → filter → draft → ping Discord."""
    logger.info("Pipeline run starting (user_id=%s)", user_id)

    async with aiosqlite.connect(db_path) as db:
        # ── 1. INGEST ──────────────────────────────────────────────────────────
        new_ids = await poll_once(
            db, read_client, user_id, max_total=max_tweets_per_run
        )
        if not new_ids:
            logger.info("Pipeline: no new tweets, done.")
            return

        # ── 2 & 3. SCORE + FILTER ──────────────────────────────────────────────
        qualifying: list[Any] = []
        for row_id in new_ids:
            tweet = await get_seen_tweet_by_id(db, row_id)
            if not tweet:
                continue
            score = compute_score(
                tweet_id=tweet.tweet_id,
                tweet_text=tweet.text,
                author_followers=tweet.author_followers,
                likes=tweet.likes,
                replies=tweet.replies,
                tweet_created_at=tweet.tweet_created_at,
            )
            await update_tweet_score(db, tweet.tweet_id, score)
            if score >= score_threshold:
                qualifying.append(tweet)
            else:
                await update_tweet_status(db, tweet.tweet_id, "skipped")
                logger.debug("Filtered out tweet %s (score=%.3f)", tweet.tweet_id, score)

        logger.info(
            "Pipeline: %d/%d tweets above threshold %.2f",
            len(qualifying), len(new_ids), score_threshold,
        )

        # ── 4. DRAFT ───────────────────────────────────────────────────────────
        for tweet in qualifying:
            try:
                reply_text = await draft_reply(
                    tweet_text=tweet.text,
                    author_username=tweet.author_username,
                    author_followers=tweet.author_followers,
                    voice_profile=voice_profile,
                    client=groq_client,
                )
                draft_id = await insert_draft(
                    db,
                    seen_tweet_id=tweet.id,
                    user_id=user_id,
                    draft_text=reply_text,
                    version=1,
                )
                await update_tweet_status(db, tweet.tweet_id, "drafted")

                # ── 5. PING Discord ─────────────────────────────────────────────
                tweet_url = f"https://x.com/{tweet.author_username}/status/{tweet.tweet_id}"
                refreshed = await get_seen_tweet_by_id(db, tweet.id)
                score = refreshed.score if refreshed else 0.0

                await discord_bot.send_draft(
                    seen_tweet_id=tweet.id,
                    draft_id=draft_id,
                    tweet_text=tweet.text,
                    author_username=tweet.author_username,
                    author_followers=tweet.author_followers,
                    likes=tweet.likes,
                    replies=tweet.replies,
                    retweets=tweet.retweets,
                    tweet_url=tweet_url,
                    score=score,
                    draft_text=reply_text,
                    draft_version=1,
                    user_id=user_id,
                )
            except Exception:
                logger.error(
                    "Failed to draft/send for tweet %s", tweet.tweet_id, exc_info=True
                )
                await update_tweet_status(db, tweet.tweet_id, "error")

    logger.info("Pipeline run complete.")


def create_scheduler(
    *,
    db_path: Path,
    read_client: XReadClient,
    groq_client: AsyncOpenAI,
    discord_bot: Any,
    voice_profile: VoiceProfile,
    user_id: int,
    score_threshold: float,
    max_tweets_per_run: int,
    interval_minutes: int,
) -> AsyncIOScheduler:
    """Create and return a configured AsyncIOScheduler."""
    scheduler = AsyncIOScheduler()

    scheduler.add_job(
        run_pipeline,
        trigger="interval",
        minutes=interval_minutes,
        kwargs=dict(
            db_path=db_path,
            read_client=read_client,
            groq_client=groq_client,
            discord_bot=discord_bot,
            voice_profile=voice_profile,
            user_id=user_id,
            score_threshold=score_threshold,
            max_tweets_per_run=max_tweets_per_run,
        ),
        id="pipeline",
        name="XCopilot pipeline",
        max_instances=1,
        misfire_grace_time=60,
    )

    return scheduler
