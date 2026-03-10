"""Application configuration — loads .env and exposes typed settings."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Load .env from project root (two levels up from this file)
_ROOT = Path(__file__).parent.parent
load_dotenv(_ROOT / ".env")


def _require(key: str) -> str:
    value = os.getenv(key)
    if not value:
        raise ValueError(f"Required environment variable '{key}' is not set. Check your .env file.")
    return value


def _optional(key: str, default: str = "") -> str:
    return os.getenv(key, default)


@dataclass(frozen=True)
class Config:
    # X API — read (third-party provider)
    x_read_base_url: str
    x_read_key: str

    # X API — write (official v2, OAuth 1.0a)
    x_api_key: str
    x_api_secret: str
    x_access_token: str
    x_access_token_secret: str

    # Groq
    groq_api_key: str

    # Discord
    discord_bot_token: str
    discord_channel_id: int

    # Pipeline
    poll_interval_minutes: int
    score_threshold: float
    max_tweets_per_run: int
    max_regenerations: int

    # Paths
    db_path: Path
    voice_examples_path: Path


def load_config() -> Config:
    return Config(
        x_read_base_url=_require("X_API_READ_BASE_URL"),
        x_read_key=_require("X_API_READ_KEY"),
        x_api_key=_require("X_API_KEY"),
        x_api_secret=_require("X_API_SECRET"),
        x_access_token=_require("X_ACCESS_TOKEN"),
        x_access_token_secret=_require("X_ACCESS_TOKEN_SECRET"),
        groq_api_key=_require("GROQ_API_KEY"),
        discord_bot_token=_require("DISCORD_BOT_TOKEN"),
        discord_channel_id=int(_require("DISCORD_CHANNEL_ID")),
        poll_interval_minutes=int(_optional("POLL_INTERVAL_MINUTES", "20")),
        score_threshold=float(_optional("SCORE_THRESHOLD", "0.6")),
        max_tweets_per_run=int(_optional("MAX_TWEETS_PER_RUN", "50")),
        max_regenerations=int(_optional("MAX_REGENERATIONS", "3")),
        db_path=_ROOT / "xcopilot.db",
        voice_examples_path=_ROOT / "voice_examples" / "examples.json",
    )
