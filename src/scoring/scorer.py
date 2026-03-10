"""Composite scoring engine.

Weights:
  niche relevance     40%  — embedding cosine similarity
  engagement velocity 30%  — (likes+replies) per minute
  account size fit    22%  — bell curve around 5K–100K followers
  freshness            8%  — exponential decay after 2 hours
"""

from __future__ import annotations

import logging
import math
from datetime import datetime, timezone

from src.scoring.relevance import score_relevance
from src.scoring.velocity import score_velocity

logger = logging.getLogger(__name__)

# Composite weights (must sum to 1.0)
WEIGHTS = {
    "relevance": 0.40,
    "velocity": 0.30,
    "account_size": 0.22,
    "freshness": 0.08,
}

# Account size fit: bell curve peak range
ACCOUNT_SIZE_IDEAL_MIN = 5_000
ACCOUNT_SIZE_IDEAL_MAX = 100_000


def _score_account_size(followers: int) -> float:
    """Bell curve scoring: peaks at 50K followers, falls off on either side."""
    if followers <= 0:
        return 0.1
    log_f = math.log10(followers)
    ideal_log_min = math.log10(ACCOUNT_SIZE_IDEAL_MIN)  # ~3.7
    ideal_log_max = math.log10(ACCOUNT_SIZE_IDEAL_MAX)  # 5.0
    ideal_center = (ideal_log_min + ideal_log_max) / 2   # ~4.35
    ideal_width = (ideal_log_max - ideal_log_min) / 2    # ~0.65 (one sigma)
    score = math.exp(-0.5 * ((log_f - ideal_center) / ideal_width) ** 2)
    return max(0.0, min(1.0, score))


def _score_freshness(tweet_created_at: str | None) -> float:
    """Exponential decay: 1.0 at 0 min, ~0.5 at 2 hours, ~0.0 at 6 hours."""
    if not tweet_created_at:
        return 0.5
    try:
        created = datetime.fromisoformat(tweet_created_at.replace("Z", "+00:00"))
    except ValueError:
        return 0.5
    age_hours = (datetime.now(timezone.utc) - created).total_seconds() / 3600
    score = math.exp(-0.347 * age_hours)  # -0.347 ≈ ln(0.5)/2 → halves every 2h
    return max(0.0, min(1.0, score))


def compute_score(
    tweet_id: str,
    tweet_text: str,
    author_followers: int,
    likes: int,
    replies: int,
    tweet_created_at: str | None,
) -> float:
    """Compute and return a composite score in [0, 1]. Pure sync — no LLM calls."""
    relevance = score_relevance(tweet_text)
    velocity = score_velocity(likes, replies, tweet_created_at)
    account_size = _score_account_size(author_followers)
    freshness = _score_freshness(tweet_created_at)

    composite = (
        WEIGHTS["relevance"] * relevance
        + WEIGHTS["velocity"] * velocity
        + WEIGHTS["account_size"] * account_size
        + WEIGHTS["freshness"] * freshness
    )

    logger.info(
        "Score for %s: %.3f (rel=%.2f vel=%.2f acc=%.2f fresh=%.2f)",
        tweet_id, composite, relevance, velocity, account_size, freshness,
    )
    return round(composite, 4)
