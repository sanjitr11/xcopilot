"""LLM reply generator using Groq (Kimi K2) via the OpenAI-compatible API."""

from __future__ import annotations

import logging

from openai import AsyncOpenAI

from src.drafting.prompts import build_system_prompt, build_user_prompt
from src.drafting.voice import VoiceProfile

logger = logging.getLogger(__name__)

_DEFAULT_MODEL = "moonshotai/kimi-k2-instruct"
_DEFAULT_MAX_TOKENS = 300
_DEFAULT_TEMPERATURE = 0.7
_REGEN_TEMPERATURE = 0.9  # Higher temperature for regeneration passes


async def draft_reply(
    tweet_text: str,
    author_username: str,
    author_followers: int,
    voice_profile: VoiceProfile,
    client: AsyncOpenAI,
    temperature: float = _DEFAULT_TEMPERATURE,
) -> str:
    """Generate a reply draft. Returns the draft text."""
    system_prompt = build_system_prompt(voice_profile.style_summary, voice_profile.examples)
    user_prompt = build_user_prompt(tweet_text, author_username, author_followers)

    response = await client.chat.completions.create(
        model=_DEFAULT_MODEL,
        max_tokens=_DEFAULT_MAX_TOKENS,
        temperature=temperature,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )

    draft = response.choices[0].message.content.strip()
    # Strip surrounding quotes if the model added them
    if len(draft) >= 2 and draft[0] == '"' and draft[-1] == '"':
        draft = draft[1:-1].strip()

    logger.info("Drafted reply for @%s: '%s…'", author_username, draft[:60])
    return draft


async def regenerate_reply(
    tweet_text: str,
    author_username: str,
    author_followers: int,
    voice_profile: VoiceProfile,
    client: AsyncOpenAI,
    previous_draft: str,
) -> str:
    """Regenerate a reply at higher temperature, explicitly avoiding the previous draft."""
    system_prompt = build_system_prompt(voice_profile.style_summary, voice_profile.examples)
    user_prompt = (
        build_user_prompt(tweet_text, author_username, author_followers)
        + f"\n\nNote: A previous attempt produced this reply — please write something noticeably different:\n\"{previous_draft}\""
    )

    response = await client.chat.completions.create(
        model=_DEFAULT_MODEL,
        max_tokens=_DEFAULT_MAX_TOKENS,
        temperature=_REGEN_TEMPERATURE,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )

    draft = response.choices[0].message.content.strip()
    if len(draft) >= 2 and draft[0] == '"' and draft[-1] == '"':
        draft = draft[1:-1].strip()

    logger.info("Regenerated reply for @%s: '%s…'", author_username, draft[:60])
    return draft
