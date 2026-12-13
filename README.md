# Kingshot Alliance Discord Bot

A local-first Python Discord bot for Kingshot alliance player lookup, roster viewing,
Discord-to-governor linking, and weekly/monthly growth reports.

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
- `/link <governor_id>` — link a Discord account
- `/unlink` — remove a link
- `/growth weekly|monthly` — compare the latest stored snapshot
- `/growth-leaderboard weekly|monthly` — largest member power gains
- `/event-add` — schedule a one-time role-ping reminder
- `/events` — list pending event reminders
- `/event-cancel <event_id>` — cancel a pending event reminder
- `/usage` — API quota information for an admin

Event reminders are managed by users with the configured admin role (or
`Manage Server` permission if no admin role is configured). Use `/event-add` with
an event title, start time (`YYYY-MM-DD HH:MM` in `TIMEZONE`), role, and number
of minutes before the event (defaults to 5). The bot stores reminders in SQLite,
sends them in the channel where they were created, and restricts mentions to the
selected role. The role must be mentionable or the bot must have permission to
mention roles. Reminders survive bot restarts as long as the SQLite database is
persistent.

## Growth snapshots

The bot stores snapshots in SQLite. It captures a weekly snapshot every Monday and a
monthly snapshot on the first of each month. Weekly reports run Sunday at 23:00 and
monthly reports run at 23:00 on the final day of the month. Reports compare power,
kills, town-center level, ranks, member count, troop tiers, joins, and departures.

MightPulse does not provide historical data. The first report can only be generated
after the bot has captured both the baseline and current period snapshots.

On first startup, the bot captures one bootstrap snapshot for the current week and
month. It captures the period-end snapshot automatically and compares it with the
bootstrap snapshot. Later periods return to the normal Monday/month-start cadence.

The bot posts a daily alliance summary to `SUMMARY_CHANNEL_ID`, or to
`REPORT_CHANNEL_ID` when no separate summary channel is configured. Set
`SUMMARY_HOUR` to the hour in `TIMEZONE`. The default timezone is UTC. Scheduled
reports include Discord timestamps, which are displayed in each user's local time,
with the UTC time shown in parentheses.

Outpost alerts run every `OUTPOST_ALERT_INTERVAL_MINUTES` and post to
`ALERT_CHANNEL_ID`, falling back to `REPORT_CHANNEL_ID`. Set `ALLIANCE_AID` to
receive clearer capture/loss alerts for your alliance. The bot alerts when an
outpost becomes vulnerable or changes owner and stores its last state in SQLite
to prevent duplicate notifications.

## API quota notes

Roster commands use the cached `roster` section. Full scheduled growth snapshots use
`members_full`, which is billed per alliance member and can consume substantial quota.
The bot returns promptly on HTTP 429 and tells the user when to retry instead of
leaving a Discord interaction pending. The API key is kept only in `.env`; it is never
shown in Discord or committed to source.

## Code layout

- `bot.py` — Discord client lifecycle, command registration, and scheduled jobs
- `api.py` — authenticated MightPulse requests, retries, and quota headers
- `config.py` — environment configuration validation
- `database.py` — SQLite repositories for links, snapshots, job markers, and outpost state
- `formatting.py` — shared numeric and timestamp formatting
- `presenters.py` — Discord embed construction
- `views.py` — reusable paginated button views
- `services.py` — API payload transformations and outpost alert rules
- `growth.py` and `snapshots.py` — growth calculations and API snapshot normalization
