# XCopilot

AI-powered X/Twitter reply agent in copilot mode. Finds high-value tweets in your niche, drafts replies in your voice, and sends them to Discord for approval before posting.

## How It Works

The pipeline runs every 20 minutes (configurable):

1. **Ingest** — Poll X for new tweets from monitored accounts + keyword searches. Deduplicate.
2. **Score** — Composite score: niche relevance (35%), engagement velocity (25%), account size fit (20%), reply opportunity (15%), freshness (5%).
3. **Filter** — Only tweets above the `SCORE_THRESHOLD` (default 0.6) proceed.
4. **Draft** — Generate a reply using Claude Sonnet, grounded in your voice profile from `voice_examples/examples.json`.
5. **Ping** — Send a Discord embed with the original tweet, the draft, and action buttons.
6. **Act** — Approve posts immediately, Edit opens a modal, Regenerate calls the LLM again, Skip marks it done.

## Setup

### 1. Install dependencies

```bash
pip install -e ".[dev]"
```

### 2. Configure environment

```bash
cp .env.example .env
# Fill in all values in .env
```

### 3. Initialize the database

```bash
python -m src.db.models
```

### 4. Edit your voice profile

Edit `voice_examples/examples.json` with your own tweets and style summary.

### 5. Run

```bash
python -m src.main
```

## Configuration

| Variable | Description | Default |
|---|---|---|
| `X_API_READ_BASE_URL` | Third-party read provider base URL | — |
| `X_API_READ_KEY` | Third-party read provider API key | — |
| `X_API_KEY` | Official X API consumer key | — |
| `X_API_SECRET` | Official X API consumer secret | — |
| `X_ACCESS_TOKEN` | OAuth 1.0a access token | — |
| `X_ACCESS_TOKEN_SECRET` | OAuth 1.0a access token secret | — |
| `ANTHROPIC_API_KEY` | Claude API key | — |
| `DISCORD_BOT_TOKEN` | Discord bot token | — |
| `DISCORD_CHANNEL_ID` | Channel ID for draft embeds | — |
| `POLL_INTERVAL_MINUTES` | Pipeline run interval | `20` |
| `SCORE_THRESHOLD` | Minimum score to draft | `0.6` |
| `MAX_TWEETS_PER_RUN` | Max tweets processed per run | `50` |
| `MAX_REGENERATIONS` | Max LLM regenerations per tweet | `3` |

## Voice Profile

Edit `voice_examples/examples.json`:

```json
{
  "style_summary": "Your writing style in 2-3 sentences.",
  "examples": [
    {"text": "an example tweet you wrote", "is_reply": false},
    {"text": "an example reply you wrote", "is_reply": true, "context": "what you were replying to"}
  ]
}
```

More examples = better voice matching. Aim for 10–20.

## X API Notes

- **Reads** go through a configurable third-party provider (set `X_API_READ_BASE_URL`). Swap providers by updating the URL without changing any code.
- **Writes** use the official X API v2 with OAuth 1.0a via tweepy.

## Monitored Accounts & Keywords

Add accounts and keywords directly to the SQLite database (`xcopilot.db`) in the `monitored_accounts` and `keywords` tables, keyed to your `user_id`. A CLI for this is a planned improvement.
