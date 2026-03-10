"""Scheduled polling loop — fetches tweets from monitored accounts + keyword searches."""

from __future__ import annotations

import logging
from typing import Any

import aiosqlite

from src.db.queries import bulk_insert_tweets, get_keywords, get_monitored_accounts
from src.ingestion.client import TweetData, XReadClient
from src.ingestion.dedup import filter_new

logger = logging.getLogger(__name__)


async def poll_once(
    db: aiosqlite.Connection,
    client: XReadClient,
    user_id: int,
    max_per_source: int = 20,
    max_total: int = 50,
) -> list[int]:
    """Run one polling cycle. Returns list of new seen_tweet row IDs."""
    raw: list[TweetData] = []

    # 1. Fetch from monitored accounts
    accounts = await get_monitored_accounts(db, user_id)
    for account in accounts:
        try:
            tweets = await client.get_user_tweets(
                account["x_username"], max_results=max_per_source
            )
            raw.extend(tweets)
            logger.debug("Fetched %d tweets from @%s", len(tweets), account["x_username"])
        except Exception:
            logger.warning("Failed to fetch tweets from @%s", account["x_username"], exc_info=True)

    # 2. Fetch from keyword searches
    keywords = await get_keywords(db, user_id)
    for kw in keywords:
        try:
            tweets = await client.search_tweets(kw["keyword"], max_results=max_per_source)
            raw.extend(tweets)
            logger.debug("Fetched %d tweets for keyword '%s'", len(tweets), kw["keyword"])
        except Exception:
            logger.warning("Failed keyword search for '%s'", kw["keyword"], exc_info=True)

    # 3. Deduplicate against DB
    new_tweets = await filter_new(db, raw)

    # 4. Cap to max_total
    new_tweets = new_tweets[:max_total]

    if not new_tweets:
        logger.info("Poll complete: no new tweets found")
        return []

    # 5. Persist new tweets
    rows: list[dict[str, Any]] = [
        {
            "tweet_id": t.tweet_id,
            "author_username": t.author_username,
            "author_user_id": t.author_user_id,
            "author_followers": t.author_followers,
            "text": t.text,
            "likes": t.likes,
            "replies": t.replies,
            "retweets": t.retweets,
            "tweet_created_at": t.tweet_created_at,
        }
        for t in new_tweets
    ]
    inserted_ids = await bulk_insert_tweets(db, rows)
    logger.info("Poll complete: %d new tweets ingested (ids: %s)", len(inserted_ids), inserted_ids[:5])
    return inserted_ids
