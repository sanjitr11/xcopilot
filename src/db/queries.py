"""All database read/write helpers. Every function takes a db connection."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import aiosqlite

logger = logging.getLogger(__name__)


# ─── Data classes (lightweight row wrappers) ─────────────────────────────────

@dataclass
class SeenTweet:
    id: int
    tweet_id: str
    author_username: str
    author_user_id: str | None
    author_followers: int
    text: str
    likes: int
    replies: int
    retweets: int
    score: float | None
    scored_at: str | None
    status: str
    tweet_created_at: str | None
    created_at: str


@dataclass
class Draft:
    id: int
    seen_tweet_id: int
    user_id: int
    draft_text: str
    draft_version: int
    was_edited: bool
    final_text: str | None
    created_at: str


@dataclass
class User:
    id: int
    x_username: str
    x_user_id: str | None
    discord_user_id: str | None
    niche_description: str
    voice_profile_json: str | None


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _row_to_seen_tweet(row: aiosqlite.Row) -> SeenTweet:
    return SeenTweet(*row)


def _row_to_draft(row: aiosqlite.Row) -> Draft:
    d = Draft(*row)
    d.was_edited = bool(d.was_edited)
    return d


# ─── User queries ─────────────────────────────────────────────────────────────

async def get_or_create_user(db: aiosqlite.Connection, x_username: str) -> User:
    async with db.execute(
        "SELECT id, x_username, x_user_id, discord_user_id, niche_description, voice_profile_json "
        "FROM users WHERE x_username = ?",
        (x_username,),
    ) as cur:
        row = await cur.fetchone()
    if row:
        return User(*row)
    await db.execute(
        "INSERT INTO users (x_username) VALUES (?)",
        (x_username,),
    )
    await db.commit()
    return await get_or_create_user(db, x_username)


async def update_user_niche(db: aiosqlite.Connection, user_id: int, niche: str) -> None:
    await db.execute("UPDATE users SET niche_description = ? WHERE id = ?", (niche, user_id))
    await db.commit()


# ─── Monitored accounts ───────────────────────────────────────────────────────

async def get_monitored_accounts(db: aiosqlite.Connection, user_id: int) -> list[dict[str, Any]]:
    async with db.execute(
        "SELECT x_username, x_user_id, priority FROM monitored_accounts WHERE user_id = ? ORDER BY priority",
        (user_id,),
    ) as cur:
        rows = await cur.fetchall()
    return [{"x_username": r[0], "x_user_id": r[1], "priority": r[2]} for r in rows]


async def upsert_monitored_account(
    db: aiosqlite.Connection, user_id: int, x_username: str, priority: int = 5
) -> None:
    await db.execute(
        "INSERT INTO monitored_accounts (user_id, x_username, priority) VALUES (?, ?, ?) "
        "ON CONFLICT(user_id, x_username) DO UPDATE SET priority = excluded.priority",
        (user_id, x_username, priority),
    )
    await db.commit()


# ─── Keywords ─────────────────────────────────────────────────────────────────

async def get_keywords(db: aiosqlite.Connection, user_id: int) -> list[dict[str, Any]]:
    async with db.execute(
        "SELECT keyword, category FROM keywords WHERE user_id = ? ORDER BY keyword",
        (user_id,),
    ) as cur:
        rows = await cur.fetchall()
    return [{"keyword": r[0], "category": r[1]} for r in rows]


async def upsert_keyword(
    db: aiosqlite.Connection, user_id: int, keyword: str, category: str = "general"
) -> None:
    await db.execute(
        "INSERT INTO keywords (user_id, keyword, category) VALUES (?, ?, ?) "
        "ON CONFLICT(user_id, keyword) DO UPDATE SET category = excluded.category",
        (user_id, keyword, category),
    )
    await db.commit()


# ─── Seen tweets ──────────────────────────────────────────────────────────────

async def is_seen(db: aiosqlite.Connection, tweet_id: str) -> bool:
    async with db.execute(
        "SELECT 1 FROM seen_tweets WHERE tweet_id = ?", (tweet_id,)
    ) as cur:
        return await cur.fetchone() is not None


async def bulk_insert_tweets(
    db: aiosqlite.Connection, tweets: list[dict[str, Any]]
) -> list[int]:
    """Insert new tweets, skip duplicates. Returns list of inserted row IDs."""
    inserted_ids: list[int] = []
    for t in tweets:
        try:
            async with db.execute(
                """INSERT INTO seen_tweets
                   (tweet_id, author_username, author_user_id, author_followers,
                    text, likes, replies, retweets, tweet_created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    t["tweet_id"],
                    t["author_username"],
                    t.get("author_user_id"),
                    t.get("author_followers", 0),
                    t["text"],
                    t.get("likes", 0),
                    t.get("replies", 0),
                    t.get("retweets", 0),
                    t.get("tweet_created_at"),
                ),
            ) as cur:
                if cur.lastrowid:
                    inserted_ids.append(cur.lastrowid)
        except aiosqlite.IntegrityError:
            pass  # duplicate
    await db.commit()
    return inserted_ids


async def update_tweet_score(
    db: aiosqlite.Connection, tweet_id: str, score: float
) -> None:
    await db.execute(
        "UPDATE seen_tweets SET score = ?, scored_at = datetime('now') WHERE tweet_id = ?",
        (score, tweet_id),
    )
    await db.commit()


async def update_tweet_status(
    db: aiosqlite.Connection, tweet_id: str, status: str
) -> None:
    await db.execute(
        "UPDATE seen_tweets SET status = ? WHERE tweet_id = ?",
        (status, tweet_id),
    )
    await db.commit()


async def get_seen_tweet_by_id(
    db: aiosqlite.Connection, seen_tweet_id: int
) -> SeenTweet | None:
    async with db.execute(
        "SELECT id, tweet_id, author_username, author_user_id, author_followers, "
        "text, likes, replies, retweets, score, scored_at, status, tweet_created_at, created_at "
        "FROM seen_tweets WHERE id = ?",
        (seen_tweet_id,),
    ) as cur:
        row = await cur.fetchone()
    return SeenTweet(*row) if row else None


async def get_seen_tweet_by_tweet_id(
    db: aiosqlite.Connection, tweet_id: str
) -> SeenTweet | None:
    async with db.execute(
        "SELECT id, tweet_id, author_username, author_user_id, author_followers, "
        "text, likes, replies, retweets, score, scored_at, status, tweet_created_at, created_at "
        "FROM seen_tweets WHERE tweet_id = ?",
        (tweet_id,),
    ) as cur:
        row = await cur.fetchone()
    return SeenTweet(*row) if row else None


# ─── Drafts ───────────────────────────────────────────────────────────────────

async def insert_draft(
    db: aiosqlite.Connection,
    seen_tweet_id: int,
    user_id: int,
    draft_text: str,
    version: int = 1,
) -> int:
    async with db.execute(
        "INSERT INTO drafts (seen_tweet_id, user_id, draft_text, draft_version) VALUES (?, ?, ?, ?)",
        (seen_tweet_id, user_id, draft_text, version),
    ) as cur:
        row_id = cur.lastrowid
    await db.commit()
    return row_id


async def get_draft(db: aiosqlite.Connection, draft_id: int) -> Draft | None:
    async with db.execute(
        "SELECT id, seen_tweet_id, user_id, draft_text, draft_version, was_edited, final_text, created_at "
        "FROM drafts WHERE id = ?",
        (draft_id,),
    ) as cur:
        row = await cur.fetchone()
    return _row_to_draft(row) if row else None


async def get_latest_draft_for_tweet(
    db: aiosqlite.Connection, seen_tweet_id: int
) -> Draft | None:
    async with db.execute(
        "SELECT id, seen_tweet_id, user_id, draft_text, draft_version, was_edited, final_text, created_at "
        "FROM drafts WHERE seen_tweet_id = ? ORDER BY draft_version DESC LIMIT 1",
        (seen_tweet_id,),
    ) as cur:
        row = await cur.fetchone()
    return _row_to_draft(row) if row else None


async def count_drafts_for_tweet(
    db: aiosqlite.Connection, seen_tweet_id: int
) -> int:
    async with db.execute(
        "SELECT COUNT(*) FROM drafts WHERE seen_tweet_id = ?", (seen_tweet_id,)
    ) as cur:
        row = await cur.fetchone()
    return row[0] if row else 0


async def update_draft_text(
    db: aiosqlite.Connection, draft_id: int, new_text: str, was_edited: bool = True
) -> None:
    await db.execute(
        "UPDATE drafts SET draft_text = ?, was_edited = ?, final_text = ? WHERE id = ?",
        (new_text, int(was_edited), new_text, draft_id),
    )
    await db.commit()


async def finalize_draft(
    db: aiosqlite.Connection, draft_id: int, final_text: str
) -> None:
    await db.execute(
        "UPDATE drafts SET final_text = ? WHERE id = ?",
        (final_text, draft_id),
    )
    await db.commit()


# ─── Posted replies ───────────────────────────────────────────────────────────

async def insert_posted_reply(
    db: aiosqlite.Connection,
    draft_id: int,
    tweet_id: str,
    reply_tweet_id: str,
) -> None:
    await db.execute(
        "INSERT INTO posted_replies (draft_id, tweet_id, reply_tweet_id) VALUES (?, ?, ?)",
        (draft_id, tweet_id, reply_tweet_id),
    )
    await db.commit()
