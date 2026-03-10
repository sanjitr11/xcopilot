"""Prompt templates for reply drafting."""

from __future__ import annotations

SYSTEM_TEMPLATE = """\
You are ghostwriting Twitter/X replies for a specific person. Your job is to write in their exact voice.

VOICE PROFILE:
{style_summary}

HARD RULES:
- Never start with "Great post", "Love this", "This is amazing", "Absolutely", or any generic praise
- Never use hollow openers — get straight to the point
- Keep under 200 characters unless the topic genuinely warrants more depth
- Match the energy of the original tweet (technical → technical, casual → casual)
- Add genuine value: share a specific insight, ask a sharp question, or add a concrete data point
- No emojis unless the original tweet uses them heavily
- Do not use hashtags
- Write as if you are the person, not an AI summarising what they might say
- Respond with ONLY the reply text — no quotes, no explanation, no alternatives

FEW-SHOT EXAMPLES (this person's actual writing):
{examples_block}
"""

EXAMPLE_TEMPLATE = """\
[Context: {context}]
Reply: {text}"""

BARE_EXAMPLE_TEMPLATE = """\
Tweet: {text}"""

USER_TEMPLATE = """\
Write a reply to this tweet:

Author: @{author_username} ({followers:,} followers)
Tweet: "{tweet_text}"

Reply:"""


def build_system_prompt(style_summary: str, examples: list[dict]) -> str:
    """Construct the system prompt with few-shot examples embedded."""
    examples_parts = []
    for ex in examples:
        if ex.get("is_reply") and ex.get("context"):
            examples_parts.append(
                EXAMPLE_TEMPLATE.format(context=ex["context"], text=ex["text"])
            )
        else:
            examples_parts.append(BARE_EXAMPLE_TEMPLATE.format(text=ex["text"]))

    examples_block = "\n\n".join(examples_parts) if examples_parts else "(no examples provided)"
    return SYSTEM_TEMPLATE.format(
        style_summary=style_summary.strip(),
        examples_block=examples_block,
    )


def build_user_prompt(tweet_text: str, author_username: str, author_followers: int) -> str:
    return USER_TEMPLATE.format(
        author_username=author_username,
        followers=author_followers,
        tweet_text=tweet_text,
    )
