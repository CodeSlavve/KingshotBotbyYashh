# Kingshot Alliance Discord Bot

A Python Discord bot for Kingshot player and alliance lookup, roster viewing,
kingdom rankings, event scores, and alliance summaries.

## Requirements

- Python 3.11+
- A Discord application with a bot token
- A MightPulse API key
- The configured alliance's kingdom ID and alliance tag

## Local setup

1. Create a virtual environment and install dependencies:

   ```powershell
   py -3.13 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -e ".[dev]"
   ```

For Render, use:

```text
Build command: pip install .
Start command: python -m kingshot_bot
Health check: /health
```

2. Copy `.env.example` to `.env` and fill in all values.
   For immediate command updates during development, set `DEV_GUILD_ID` to your private
   Discord server ID. Leave it blank to use global command synchronization.
3. In the Discord Developer Portal, enable the bot and invite it with `applications.commands`
   and `bot` scopes. The bot only needs permission to view channels and send messages.
4. Start it:

   ```powershell
   python -m kingshot_bot
   ```

The bot also serves a status website at `/` and a JSON health endpoint at `/health`.
Set `WEB_PORT` to the port provided by your hosting platform.

## Keep-alive setup

For a free web-service host, configure an external cron service to request
`https://your-host.example/health` every 5 minutes. The request keeps the web
service active, and the same process keeps the Discord connection and scheduler
running. Do not run a second bot instance.

## Commands

- `/help` — show a guide to every command
- `/player <governor_id>` — player summary
- `/alliance` — alliance summary
- `/alliance-other <kingdom_id> <alliance_tag>` — inspect another alliance
- `/members [sort]` — paginated alliance members with power and town-center level
- `/members-other <kingdom_id> <alliance_tag> [sort]` — inspect another alliance's roster
- `/rankings [board] [limit]` — kingdom leaderboard
- `/event-scores <event> <date_key> [board]` — captured event scores
- `/outposts [vulnerable] [level] [alliance_id]` — kingdom outpost status
- `/usage` — API quota information for an admin
- `/growth <daily|weekly|monthly>` — compare live alliance power with a stored snapshot
- `/growth-member <governor_id> <daily|weekly|monthly>` — compare an individual governor's
  power, Town Center, kills and roster presence
- `/stats <daily|weekly|monthly>` — private interactive stats dashboard
- `/blacklist [action] [governor_id] [reason]` — list or manage the alliance blacklist

## Growth data repository

Growth snapshots are stored as CSV in the private `KingshotBot-data` repository.
Configure these Render environment variables:

- `DATA_REPO_OWNER=CodeSlavve`
- `DATA_REPO_NAME=KingshotBot-data`
- `DATA_REPO_BRANCH=main`
- `DATA_REPO_TOKEN`: fine-grained PAT with Contents read/write for the data repository

The bot captures daily snapshots at 00:15 UTC, weekly snapshots Monday at 00:15 UTC,
and monthly snapshots on the first day of each month at 00:15 UTC. It posts power
reports to `REPORT_CHANNEL_ID`. `/growth` and `/growth-member` read live roster data
and compare it with the previous applicable stored period. Growth and scheduled
roster calls request MightPulse data no older than 10 minutes; stale responses are
not used for reports or live growth calculations.

The bot posts a daily alliance summary to `SUMMARY_CHANNEL_ID`, or to
`REPORT_CHANNEL_ID` when no separate summary channel is configured. Set
`SUMMARY_HOUR` to the hour in `TIMEZONE`. The default timezone is UTC. Scheduled
reports include Discord timestamps, which are displayed in each user's local time,
with the UTC time shown in parentheses.

## API quota notes

Roster commands use the cached `roster` section.
User-facing API commands pause when the account has 100 daily requests or fewer remaining,
reserving that allowance for scheduled bot activity. The pause lifts at 00:00 UTC;
`/usage` remains available. If the bot cannot verify quota usage,
it blocks the API command rather than risking the reserved allowance.
The bot returns promptly on HTTP 429 and tells the user when to retry instead of
leaving a Discord interaction pending. The API key is kept only in `.env`; it is never
shown in Discord or committed to source.

## Code layout

- `bot.py` — Discord client lifecycle
- `commands/` — slash commands grouped by general, kingdom, and growth features
- `jobs.py` — scheduled growth captures/reports and alliance summaries
- `api.py` — authenticated MightPulse requests, retries, and quota headers
- `config.py` — environment configuration validation
- `github_data.py` — GitHub repository CSV snapshot storage
- `growth.py` — roster normalization and growth calculations
- `formatting.py` — shared numeric and timestamp formatting
- `presenters.py` — Discord embed construction
- `views.py` — reusable paginated button views
- `services.py` — API payload transformations
