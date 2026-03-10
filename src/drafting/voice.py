"""Voice profile loader — reads few-shot examples and style summary from JSON."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class VoiceProfile:
    style_summary: str
    examples: list[dict]


def load_voice_profile(path: Path) -> VoiceProfile:
    """Load and validate voice_examples/examples.json."""
    if not path.exists():
        logger.warning("Voice examples file not found at %s; using empty profile", path)
        return VoiceProfile(style_summary="", examples=[])

    try:
        with open(path) as f:
            data = json.load(f)
    except json.JSONDecodeError:
        logger.error("Failed to parse voice examples JSON at %s", path)
        return VoiceProfile(style_summary="", examples=[])

    style_summary = data.get("style_summary", "")
    examples = data.get("examples", [])

    if not style_summary:
        logger.warning("Voice profile has no style_summary")
    if not examples:
        logger.warning("Voice profile has no examples")

    logger.info("Loaded voice profile: %d examples", len(examples))
    return VoiceProfile(style_summary=style_summary, examples=examples)
