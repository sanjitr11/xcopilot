"""Rich embed builder for tweet + draft display."""

from __future__ import annotations

import discord

# Colour palette
COLOR_PENDING = discord.Color.blue()
COLOR_APPROVED = discord.Color.green()
COLOR_POSTED = discord.Color.from_rgb(0, 180, 80)
COLOR_SKIPPED = discord.Color.grayed()
COLOR_ERROR = discord.Color.red()
COLOR_EDITED = discord.Color.from_rgb(100, 149, 237)  # cornflower blue


def build_draft_embed(
    tweet_text: str,
    author_username: str,
    author_followers: int,
    likes: int,
    replies: int,
    retweets: int,
    tweet_url: str,
    score: float,
    draft_text: str,
    draft_version: int = 1,
    status: str = "pending",
    error_message: str | None = None,
) -> discord.Embed:
    """Build the main draft review embed."""

    # Choose colour by status
    color_map = {
        "pending": COLOR_PENDING,
        "approved": COLOR_APPROVED,
        "posted": COLOR_POSTED,
        "skipped": COLOR_SKIPPED,
        "error": COLOR_ERROR,
    }
    color = color_map.get(status, COLOR_PENDING)

    title_map = {
        "pending": "Reply Opportunity",
        "approved": "Approved",
        "posted": "Posted",
        "skipped": "Skipped",
        "error": "Post Failed",
    }
    title = title_map.get(status, "Reply Opportunity")

    embed = discord.Embed(
        title=title,
        color=color,
    )

    # Original tweet section
    embed.add_field(
        name=f"@{author_username}  ·  {author_followers:,} followers",
        value=f">>> {tweet_text[:500]}",
        inline=False,
    )

    # Engagement stats + score
    stats = (
        f"❤️ {likes:,}  💬 {replies:,}  🔁 {retweets:,}"
        f"   ·   Score: **{score:.2f}**"
        f"   ·   [View tweet]({tweet_url})"
    )
    embed.add_field(name="\u200b", value=stats, inline=False)

    # Draft reply
    version_label = f"Draft v{draft_version}" if draft_version == 1 else f"Draft v{draft_version} (regenerated)"
    embed.add_field(
        name=f"✏️ {version_label}",
        value=f"```\n{draft_text[:1800]}\n```",
        inline=False,
    )

    if error_message:
        embed.add_field(
            name="⚠️ Error",
            value=error_message[:500],
            inline=False,
        )

    embed.set_footer(text=f"Status: {status}")
    return embed


def build_posted_embed(
    base_embed: discord.Embed,
    reply_url: str,
) -> discord.Embed:
    """Clone and update an embed to show a successful post."""
    new_embed = base_embed.copy()
    new_embed.title = "Posted"
    new_embed.color = COLOR_POSTED
    new_embed.set_footer(text=f"Status: posted  ·  {reply_url}")
    return new_embed
