"""Posts approved replies to X via API v2."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

logger = logging.getLogger(__name__)


async def post_reply(
    tweet_id: str,
    reply_text: str,
    tweepy_client: Any,  # tweepy.Client
) -> tuple[str | None, str | None]:
    """Post a reply to X. Returns (reply_tweet_id, error_message).

    Runs the blocking tweepy call in a thread pool to avoid blocking the event loop.
    """
    loop = asyncio.get_event_loop()
    try:
        response = await loop.run_in_executor(
            None,
            lambda: tweepy_client.create_tweet(
                text=reply_text,
                reply={"in_reply_to_tweet_id": tweet_id},
            ),
        )
        reply_tweet_id = str(response.data["id"])
        logger.info("Posted reply %s in response to tweet %s", reply_tweet_id, tweet_id)
        return reply_tweet_id, None
    except Exception as exc:
        error_msg = str(exc)
        logger.error("Failed to post reply to tweet %s: %s", tweet_id, error_msg)
        return None, error_msg
