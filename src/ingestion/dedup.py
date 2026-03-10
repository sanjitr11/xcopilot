"""Deduplication: filters out tweets already seen in the database."""

from __future__ import annotations

import logging

import aiosqlite

from src.db.queries import is_seen
from src.ingestion.client import TweetData

logger = logging.getLogger(__name__)


async def filter_new(
    db: aiosqlite.Connection, tweets: list[TweetData]
) -> list[TweetData]:
    """Return only tweets whose tweet_id is not in seen_tweets."""
    if not tweets:
        return []
    new: list[TweetData] = []
    for tweet in tweets:
        if not await is_seen(db, tweet.tweet_id):
            new.append(tweet)
    logger.debug("Dedup: %d in → %d new", len(tweets), len(new))
    return new
