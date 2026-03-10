"""Discord bot: setup, on_ready, and draft-sending logic with full interaction handling."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import aiosqlite
import discord
from openai import AsyncOpenAI
from discord.ext import commands

from src.db.queries import (
    count_drafts_for_tweet,
    finalize_draft,
    get_draft,
    get_latest_draft_for_tweet,
    get_seen_tweet_by_id,
    insert_draft,
    insert_posted_reply,
    update_draft_text,
    update_tweet_status,
)
from src.discord_bot.buttons import DraftView, EditModal, disabled_view
from src.discord_bot.embeds import build_draft_embed, build_posted_embed
from src.drafting.drafter import regenerate_reply
from src.drafting.voice import VoiceProfile
from src.posting.poster import post_reply

logger = logging.getLogger(__name__)

# Runtime state for pending interactions: message_id → metadata dict
# Keys: seen_tweet_id, draft_id, tweet_url, score, voice_profile, groq_client, db_path, ...
_pending: dict[int, dict[str, Any]] = {}


class XCopilotBot(commands.Bot):
    def __init__(
        self,
        channel_id: int,
        db_path: Path,
        max_regenerations: int,
        groq_client: AsyncOpenAI,
        voice_profile: VoiceProfile,
        tweepy_client: Any,  # tweepy.Client
    ) -> None:
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents)
        self.channel_id = channel_id
        self.db_path = db_path
        self.max_regenerations = max_regenerations
        self.groq_client = groq_client
        self.voice_profile = voice_profile
        self.tweepy_client = tweepy_client

    async def on_ready(self) -> None:
        logger.info("Discord bot ready: %s (ID %s)", self.user, self.user.id)

    # ─── Public API: send a draft embed ───────────────────────────────────────

    async def send_draft(
        self,
        *,
        seen_tweet_id: int,
        draft_id: int,
        tweet_text: str,
        author_username: str,
        author_followers: int,
        likes: int,
        replies: int,
        retweets: int,
        tweet_url: str,
        score: float,
        draft_text: str,
        draft_version: int,
        user_id: int,
    ) -> discord.Message | None:
        channel = self.get_channel(self.channel_id)
        if channel is None:
            logger.error("Discord channel %s not found", self.channel_id)
            return None

        async with aiosqlite.connect(self.db_path) as db:
            regen_count = await count_drafts_for_tweet(db, seen_tweet_id) - 1

        embed = build_draft_embed(
            tweet_text=tweet_text,
            author_username=author_username,
            author_followers=author_followers,
            likes=likes,
            replies=replies,
            retweets=retweets,
            tweet_url=tweet_url,
            score=score,
            draft_text=draft_text,
            draft_version=draft_version,
        )

        view = self._build_view(
            seen_tweet_id=seen_tweet_id,
            draft_id=draft_id,
            draft_text=draft_text,
            tweet_text=tweet_text,
            author_username=author_username,
            author_followers=author_followers,
            tweet_url=tweet_url,
            score=score,
            likes=likes,
            replies=replies,
            retweets=retweets,
            regen_count=regen_count,
            user_id=user_id,
        )

        msg = await channel.send(embed=embed, view=view)

        # Store runtime state keyed by message ID
        _pending[msg.id] = {
            "seen_tweet_id": seen_tweet_id,
            "draft_id": draft_id,
            "draft_text": draft_text,
            "tweet_text": tweet_text,
            "author_username": author_username,
            "author_followers": author_followers,
            "tweet_url": tweet_url,
            "score": score,
            "likes": likes,
            "replies": replies,
            "retweets": retweets,
            "regen_count": regen_count,
            "user_id": user_id,
            "message": msg,
        }

        logger.info(
            "Sent draft embed for seen_tweet_id=%s to channel %s (msg_id=%s)",
            seen_tweet_id, self.channel_id, msg.id,
        )
        return msg

    # ─── View factory (binds callbacks with closure over state) ───────────────

    def _build_view(self, **state) -> DraftView:
        seen_tweet_id = state["seen_tweet_id"]

        # Find the message ID for this seen_tweet_id (needed for edit/regen)
        def _get_msg_id() -> int | None:
            for mid, s in _pending.items():
                if s["seen_tweet_id"] == seen_tweet_id:
                    return mid
            return None

        async def on_approve(interaction: discord.Interaction) -> None:
            await interaction.response.defer()
            msg_id = _get_msg_id()
            if msg_id is None:
                return
            s = _pending[msg_id]
            await self._handle_approve(interaction, s, msg_id)

        async def on_edit(interaction: discord.Interaction) -> None:
            s_snapshot = dict(state)
            msg_id = _get_msg_id()

            async def on_modal_submit(new_text: str) -> None:
                if msg_id is None:
                    return
                s = _pending[msg_id]
                async with aiosqlite.connect(self.db_path) as db:
                    await update_draft_text(db, s["draft_id"], new_text, was_edited=True)
                    tweet = await get_seen_tweet_by_id(db, s["seen_tweet_id"])

                # Update stored state
                s["draft_text"] = new_text
                _pending[msg_id] = s

                embed = build_draft_embed(
                    tweet_text=s["tweet_text"],
                    author_username=s["author_username"],
                    author_followers=s["author_followers"],
                    likes=s["likes"],
                    replies=s["replies"],
                    retweets=s["retweets"],
                    tweet_url=s["tweet_url"],
                    score=s["score"],
                    draft_text=new_text,
                    draft_version=s.get("draft_version", 1),
                    status="pending",
                )
                new_view = self._build_view(**s)
                await s["message"].edit(embed=embed, view=new_view)
                logger.info("Draft edited for seen_tweet_id=%s", s["seen_tweet_id"])

            modal = EditModal(current_text=state["draft_text"], on_submit=on_modal_submit)
            await interaction.response.send_modal(modal)

        async def on_regenerate(interaction: discord.Interaction) -> None:
            await interaction.response.defer()
            msg_id = _get_msg_id()
            if msg_id is None:
                return
            s = _pending[msg_id]
            await self._handle_regenerate(interaction, s, msg_id)

        async def on_skip(interaction: discord.Interaction) -> None:
            await interaction.response.defer()
            msg_id = _get_msg_id()
            if msg_id is None:
                return
            s = _pending[msg_id]
            await self._handle_skip(interaction, s, msg_id)

        return DraftView(
            on_approve=on_approve,
            on_edit=on_edit,
            on_regenerate=on_regenerate,
            on_skip=on_skip,
            regen_count=state.get("regen_count", 0),
            max_regens=self.max_regenerations,
        )

    # ─── Action handlers ──────────────────────────────────────────────────────

    async def _handle_approve(
        self,
        interaction: discord.Interaction,
        state: dict[str, Any],
        msg_id: int,
    ) -> None:
        draft_text = state["draft_text"]
        tweet_id_str: str | None = None

        async with aiosqlite.connect(self.db_path) as db:
            tweet = await get_seen_tweet_by_id(db, state["seen_tweet_id"])
            if tweet:
                tweet_id_str = tweet.tweet_id

        if not tweet_id_str:
            logger.error("Approve: could not find tweet for seen_tweet_id=%s", state["seen_tweet_id"])
            return

        # Post to X
        reply_tweet_id, error = await post_reply(
            tweet_id=tweet_id_str,
            reply_text=draft_text,
            tweepy_client=self.tweepy_client,
        )

        async with aiosqlite.connect(self.db_path) as db:
            if reply_tweet_id:
                await finalize_draft(db, state["draft_id"], draft_text)
                await insert_posted_reply(db, state["draft_id"], tweet_id_str, reply_tweet_id)
                await update_tweet_status(db, tweet_id_str, "posted")

                reply_url = f"https://x.com/{state['author_username']}/status/{reply_tweet_id}"
                embed = build_draft_embed(
                    tweet_text=state["tweet_text"],
                    author_username=state["author_username"],
                    author_followers=state["author_followers"],
                    likes=state["likes"],
                    replies=state["replies"],
                    retweets=state["retweets"],
                    tweet_url=state["tweet_url"],
                    score=state["score"],
                    draft_text=draft_text,
                    draft_version=state.get("draft_version", 1),
                    status="posted",
                )
                await state["message"].edit(embed=embed, view=disabled_view())
                logger.info("Posted reply for tweet %s → reply %s", tweet_id_str, reply_tweet_id)
            else:
                await update_tweet_status(db, tweet_id_str, "error")
                embed = build_draft_embed(
                    tweet_text=state["tweet_text"],
                    author_username=state["author_username"],
                    author_followers=state["author_followers"],
                    likes=state["likes"],
                    replies=state["replies"],
                    retweets=state["retweets"],
                    tweet_url=state["tweet_url"],
                    score=state["score"],
                    draft_text=draft_text,
                    draft_version=state.get("draft_version", 1),
                    status="error",
                    error_message=error or "Unknown error posting to X",
                )
                await state["message"].edit(embed=embed, view=disabled_view())

        _pending.pop(msg_id, None)

    async def _handle_regenerate(
        self,
        interaction: discord.Interaction,
        state: dict[str, Any],
        msg_id: int,
    ) -> None:
        if state.get("regen_count", 0) >= self.max_regenerations:
            return

        # Generate new draft
        new_draft = await regenerate_reply(
            tweet_text=state["tweet_text"],
            author_username=state["author_username"],
            author_followers=state["author_followers"],
            voice_profile=self.voice_profile,
            client=self.groq_client,
            previous_draft=state["draft_text"],
        )

        new_version = state.get("draft_version", 1) + 1
        new_regen_count = state.get("regen_count", 0) + 1

        async with aiosqlite.connect(self.db_path) as db:
            tweet = await get_seen_tweet_by_id(db, state["seen_tweet_id"])
            new_draft_id = await insert_draft(
                db,
                seen_tweet_id=state["seen_tweet_id"],
                user_id=state["user_id"],
                draft_text=new_draft,
                version=new_version,
            )

        state["draft_text"] = new_draft
        state["draft_id"] = new_draft_id
        state["draft_version"] = new_version
        state["regen_count"] = new_regen_count
        _pending[msg_id] = state

        embed = build_draft_embed(
            tweet_text=state["tweet_text"],
            author_username=state["author_username"],
            author_followers=state["author_followers"],
            likes=state["likes"],
            replies=state["replies"],
            retweets=state["retweets"],
            tweet_url=state["tweet_url"],
            score=state["score"],
            draft_text=new_draft,
            draft_version=new_version,
        )
        new_view = self._build_view(**state)
        await state["message"].edit(embed=embed, view=new_view)
        logger.info(
            "Regenerated draft v%s for seen_tweet_id=%s", new_version, state["seen_tweet_id"]
        )

    async def _handle_skip(
        self,
        interaction: discord.Interaction,
        state: dict[str, Any],
        msg_id: int,
    ) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            tweet = await get_seen_tweet_by_id(db, state["seen_tweet_id"])
            if tweet:
                await update_tweet_status(db, tweet.tweet_id, "skipped")

        embed = build_draft_embed(
            tweet_text=state["tweet_text"],
            author_username=state["author_username"],
            author_followers=state["author_followers"],
            likes=state["likes"],
            replies=state["replies"],
            retweets=state["retweets"],
            tweet_url=state["tweet_url"],
            score=state["score"],
            draft_text=state["draft_text"],
            draft_version=state.get("draft_version", 1),
            status="skipped",
        )
        await state["message"].edit(embed=embed, view=disabled_view())
        _pending.pop(msg_id, None)
        logger.info("Skipped tweet seen_tweet_id=%s", state["seen_tweet_id"])
