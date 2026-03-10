"""Engagement velocity: (likes + replies) per minute since tweet was posted."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

# Tweets older than this get a velocity score of 0 (no opportunity)
MAX_AGE_HOURS = 6
# Normalisation cap: a tweet with this many engagements/min scores 1.0
VELOCITY_CAP = 5.0  # engagements per minute


def score_velocity(
    likes: int,
    replies: int,
    tweet_created_at: str | None,
) -> float:
    """Return a [0, 1] velocity score.

    Falls back to a neutral 0.3 if the created_at timestamp is missing.
    """
    if not tweet_created_at:
        return 0.3

    try:
        created = datetime.fromisoformat(tweet_created_at.replace("Z", "+00:00"))
    except ValueError:
        logger.debug("Could not parse tweet_created_at: %s", tweet_created_at)
        return 0.3

    now = datetime.now(timezone.utc)
    age_minutes = (now - created).total_seconds() / 60.0

    if age_minutes <= 0:
        age_minutes = 0.01  # avoid division by zero

    if age_minutes > MAX_AGE_HOURS * 60:
        return 0.0

    engagements = likes + replies
    rate = engagements / age_minutes  # engagements per minute
    score = min(1.0, rate / VELOCITY_CAP)
    return score
