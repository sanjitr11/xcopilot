"""SQLite schema definitions and database initialization."""

import asyncio
import logging
from pathlib import Path

import aiosqlite

logger = logging.getLogger(__name__)

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS users (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    x_username          TEXT NOT NULL UNIQUE,
    x_user_id           TEXT,
    discord_user_id     TEXT,
    niche_description   TEXT NOT NULL DEFAULT '',
    voice_profile_json  TEXT,
    created_at          TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS monitored_accounts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    x_username  TEXT NOT NULL,
    x_user_id   TEXT,
    priority    INTEGER NOT NULL DEFAULT 5,  -- 1 (highest) to 10 (lowest)
    UNIQUE(user_id, x_username)
);

CREATE TABLE IF NOT EXISTS keywords (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    keyword     TEXT NOT NULL,
    category    TEXT NOT NULL DEFAULT 'general',
    UNIQUE(user_id, keyword)
);

CREATE TABLE IF NOT EXISTS seen_tweets (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    tweet_id            TEXT NOT NULL UNIQUE,
    author_username     TEXT NOT NULL,
    author_user_id      TEXT,
    author_followers    INTEGER NOT NULL DEFAULT 0,
    text                TEXT NOT NULL,
    likes               INTEGER NOT NULL DEFAULT 0,
    replies             INTEGER NOT NULL DEFAULT 0,
    retweets            INTEGER NOT NULL DEFAULT 0,
    score               REAL,
    scored_at           TEXT,
    -- status: pending | drafted | approved | posted | skipped | error
    status              TEXT NOT NULL DEFAULT 'pending',
    tweet_created_at    TEXT,
    created_at          TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS drafts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    seen_tweet_id   INTEGER NOT NULL REFERENCES seen_tweets(id) ON DELETE CASCADE,
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    draft_text      TEXT NOT NULL,
    draft_version   INTEGER NOT NULL DEFAULT 1,
    was_edited      INTEGER NOT NULL DEFAULT 0,  -- boolean
    final_text      TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS posted_replies (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id        INTEGER NOT NULL REFERENCES drafts(id) ON DELETE CASCADE,
    tweet_id        TEXT NOT NULL,       -- original tweet
    reply_tweet_id  TEXT,                -- X tweet ID of our reply
    posted_at       TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS voice_examples (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    tweet_text  TEXT NOT NULL,
    is_reply    INTEGER NOT NULL DEFAULT 0,  -- boolean
    context     TEXT
);

CREATE INDEX IF NOT EXISTS idx_seen_tweets_status ON seen_tweets(status);
CREATE INDEX IF NOT EXISTS idx_seen_tweets_score  ON seen_tweets(score DESC);
CREATE INDEX IF NOT EXISTS idx_drafts_tweet_id    ON drafts(seen_tweet_id);
"""


async def init_db(db_path: Path) -> None:
    """Create tables if they don't exist."""
    async with aiosqlite.connect(db_path) as db:
        await db.executescript(SCHEMA)
        await db.commit()
    logger.info("Database initialised at %s", db_path)


if __name__ == "__main__":
    import sys
    from pathlib import Path

    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("xcopilot.db")
    asyncio.run(init_db(path))
    print(f"Database ready at {path}")
