"""OAuth 1.0a token management for X API v2 writes via tweepy."""

from __future__ import annotations

import tweepy


def build_tweepy_client(
    api_key: str,
    api_secret: str,
    access_token: str,
    access_token_secret: str,
) -> tweepy.Client:
    """Return an authenticated tweepy Client for v2 API writes."""
    return tweepy.Client(
        consumer_key=api_key,
        consumer_secret=api_secret,
        access_token=access_token,
        access_token_secret=access_token_secret,
    )
