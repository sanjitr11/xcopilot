"""X API read client — abstracts a third-party REST provider.

Swap providers by changing X_API_READ_BASE_URL and X_API_READ_KEY.
The expected JSON shape from the provider is documented inline. Adapt
the `_normalize_*` methods if your provider returns different field names.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import httpx

logger = logging.getLogger(__name__)


@dataclass
class TweetData:
    """Normalised tweet, independent of the provider's wire format."""
    tweet_id: str
    text: str
    author_username: str
    author_user_id: str
    author_followers: int
    likes: int
    replies: int
    retweets: int
    tweet_created_at: str  # ISO8601 string
    url: str = field(default="")

    def __post_init__(self) -> None:
        if not self.url:
            self.url = f"https://x.com/{self.author_username}/status/{self.tweet_id}"


class XReadClient:
    """Thin async wrapper around a third-party X read API.

    Expected provider response format for tweet lists:
    {
        "data": [
            {
                "id": "1234567890",
                "text": "tweet content",
                "created_at": "2024-01-15T12:00:00Z",
                "public_metrics": {
                    "like_count": 42,
                    "reply_count": 5,
                    "retweet_count": 12
                },
                "author": {
                    "id": "987654321",
                    "username": "handle",
                    "public_metrics": {
                        "followers_count": 50000
                    }
                }
            }
        ]
    }
    """

    def __init__(self, base_url: str, api_key: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "application/json",
            },
            timeout=30.0,
        )

    async def close(self) -> None:
        await self._client.aclose()

    # ─── Public interface ───────────────────────────────────────────────────

    async def get_user_tweets(
        self,
        username: str,
        max_results: int = 20,
        exclude_replies: bool = False,
        exclude_retweets: bool = True,
    ) -> list[TweetData]:
        """Fetch recent tweets from a user's timeline."""
        params: dict[str, Any] = {
            "username": username,
            "max_results": max_results,
            "exclude_replies": exclude_replies,
            "exclude_retweets": exclude_retweets,
        }
        data = await self._get("/tweets/user", params)
        return self._normalize_list(data)

    async def search_tweets(
        self,
        query: str,
        max_results: int = 20,
    ) -> list[TweetData]:
        """Search recent tweets by keyword/hashtag."""
        params: dict[str, Any] = {
            "query": query,
            "max_results": max_results,
        }
        data = await self._get("/tweets/search", params)
        return self._normalize_list(data)

    async def get_tweet(self, tweet_id: str) -> TweetData | None:
        """Fetch a single tweet by ID (for refreshing engagement stats)."""
        data = await self._get(f"/tweets/{tweet_id}", {})
        if not data:
            return None
        # Single-tweet response may be wrapped or bare
        tweet_raw = data.get("data", data)
        if isinstance(tweet_raw, list):
            tweet_raw = tweet_raw[0] if tweet_raw else None
        return self._normalize_one(tweet_raw) if tweet_raw else None

    # ─── HTTP ───────────────────────────────────────────────────────────────

    async def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        url = f"{self._base_url}{path}"
        try:
            resp = await self._client.get(url, params=params)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as exc:
            logger.error("HTTP %s from %s: %s", exc.response.status_code, url, exc.response.text[:200])
            return {}
        except httpx.RequestError as exc:
            logger.error("Request error calling %s: %s", url, exc)
            return {}

    # ─── Normalisation ──────────────────────────────────────────────────────

    def _normalize_list(self, payload: dict[str, Any]) -> list[TweetData]:
        items = payload.get("data", [])
        if not isinstance(items, list):
            return []
        result = []
        for raw in items:
            try:
                tweet = self._normalize_one(raw)
                if tweet:
                    result.append(tweet)
            except Exception:
                logger.debug("Failed to normalise tweet: %s", raw, exc_info=True)
        return result

    def _normalize_one(self, raw: dict[str, Any]) -> TweetData | None:
        if not raw or not raw.get("id"):
            return None
        author = raw.get("author", {})
        metrics = raw.get("public_metrics", {})
        author_metrics = author.get("public_metrics", {})
        return TweetData(
            tweet_id=str(raw["id"]),
            text=raw.get("text", ""),
            author_username=author.get("username", "unknown"),
            author_user_id=str(author.get("id", "")),
            author_followers=int(author_metrics.get("followers_count", 0)),
            likes=int(metrics.get("like_count", 0)),
            replies=int(metrics.get("reply_count", 0)),
            retweets=int(metrics.get("retweet_count", 0)),
            tweet_created_at=raw.get("created_at", ""),
        )
