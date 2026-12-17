from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import discord
from discord.ext import tasks

from .api import MightPulseError
from .formatting import discord_timestamp, format_number, member_name
from .github_data import GitHubDataError
from .growth import (
    csv_members,
    normalize_roster,
    previous_snapshot_key,
    scheduled_capture_key,
    validate_complete_roster,
    validate_recent_roster,
)

if TYPE_CHECKING:
    from .bot import KingshotBot

LOGGER = logging.getLogger(__name__)


class ScheduledJobs:
    def __init__(self, bot: KingshotBot):
        self.bot = bot
        self._completed_summaries: set[str] = set()

    async def _fetch_complete_roster(self):
        async with self.bot.user_api_lock:
            payload = await self.bot.api.alliance(
                self.bot.settings.kingdom_id,
                self.bot.settings.alliance_tag,
                include="info,roster",
                wait=30,
                max_age=600,
            )
        members, expected_count = normalize_roster(payload)
        validate_recent_roster(payload)
        validate_complete_roster(members, expected_count)
        return members

    async def post_alliance_summary(self) -> bool:
        channel_id = (
            self.bot.settings.summary_channel_id or self.bot.settings.report_channel_id
        )
        channel = self.bot.get_channel(channel_id)
        if not isinstance(channel, discord.TextChannel):
            LOGGER.warning("Could not post alliance summary: channel is unavailable")
            return False
        async with self.bot.user_api_lock:
            payload = await self.bot.api.alliance(
                self.bot.settings.kingdom_id,
                self.bot.settings.alliance_tag,
                include="info,roster",
                wait=30,
                max_age=600,
            )
        members, expected_count = normalize_roster(payload)
        validate_recent_roster(payload)
        validate_complete_roster(members, expected_count)
        alliance_data = payload.get("alliance") or {}
        rows = payload.get("members") or []
        top_members = sorted(rows, key=lambda row: row.get("power") or 0, reverse=True)[:5]
        top_lines = [
            f"{index}. {member_name(member, member.get('governor_id', 0))} — "
            f"{format_number(member.get('power'))}"
            for index, member in enumerate(top_members, start=1)
        ]
        embed = discord.Embed(
            title=f"[{alliance_data.get('abbr', '')}] {alliance_data.get('name', 'Alliance')}",
            description="Daily alliance summary",
            color=discord.Color.blue(),
        )
        embed.add_field(name="Power", value=format_number(alliance_data.get("power")), inline=True)
        embed.add_field(name="Members", value=format_number(alliance_data.get("count", len(rows))), inline=True)
        embed.add_field(name="Top members", value="\n".join(top_lines) or "No members found.", inline=False)
        embed.set_footer(text=f"Fresh: {payload.get('fresh', 'unknown')}")
        embed.add_field(name="Generated", value=discord_timestamp(datetime.now(UTC)), inline=False)
        await channel.send(embed=embed)
        return True

    async def _capture_and_report(self, period: str, now: datetime) -> None:
        if self.bot.data_store is None:
            LOGGER.warning("Growth storage is not configured")
            return
        key = scheduled_capture_key(period, now)
        existing = await self.bot.data_store.read_snapshot(period, key)
        if existing is None:
            members = await self._fetch_complete_roster()
            await self.bot.data_store.write_snapshot(
                period,
                key,
                now,
                self.bot.settings.kingdom_id,
                self.bot.settings.alliance_tag,
                members,
            )
            existing = await self.bot.data_store.read_snapshot(period, key)
        if existing is None:
            LOGGER.error("Could not read newly written %s snapshot %s", period, key)
            return
        if await self.bot.data_store.marker_exists(period, key):
            return
        baseline_key = previous_snapshot_key(period, key)
        baseline_rows = await self.bot.data_store.read_snapshot(period, baseline_key)
        if baseline_rows is None:
            LOGGER.warning("No baseline %s snapshot %s", period, baseline_key)
            return
        current = csv_members(existing)
        baseline = csv_members(baseline_rows)
        changes = []
        for governor_id in sorted(current.keys() & baseline.keys()):
            before = baseline[governor_id].get("power")
            after = current[governor_id].get("power")
            if isinstance(before, int) and isinstance(after, int):
                changes.append((after - before, current[governor_id].get("name") or str(governor_id)))
        changes.sort(reverse=True)
        lines = [f"{name}: {delta:+,}" for delta, name in changes[:10]] or ["No comparable member power."]
        current_power = sum(member.get("power") or 0 for member in current.values())
        baseline_power = sum(member.get("power") or 0 for member in baseline.values())
        channel = self.bot.get_channel(self.bot.settings.report_channel_id)
        if not isinstance(channel, discord.TextChannel):
            LOGGER.warning("Could not post growth report: channel is unavailable")
            return
        embed = discord.Embed(
            title=f"{period.title()} power growth report",
            description=f"{baseline_key} → {key}",
            color=discord.Color.gold(),
        )
        embed.add_field(
            name="Alliance roster power",
            value=f"{baseline_power:,} → {current_power:,} ({current_power - baseline_power:+,})",
            inline=False,
        )
        embed.add_field(name="Top power changes", value="\n".join(lines), inline=False)
        embed.set_footer(text=f"Reported at {discord_timestamp(datetime.now(UTC))}")
        await channel.send(embed=embed)
        await self.bot.data_store.write_marker(period, key)

    @tasks.loop(minutes=1)
    async def scheduler(self) -> None:
        now = datetime.now(self.bot.timezone)
        if now.hour == 0 and now.minute == 15:
            try:
                await self._capture_and_report("daily", now)
                if now.weekday() == 0:
                    await self._capture_and_report("weekly", now)
                if now.day == 1:
                    await self._capture_and_report("monthly", now)
            except (MightPulseError, discord.HTTPException, OSError, GitHubDataError) as exc:
                LOGGER.error("Scheduled growth capture/report failed: %s", exc)

        if now.hour == self.bot.settings.summary_hour and now.minute == 0:
            job_key = f"summary:{now.strftime('%Y-%m-%d')}"
            if job_key in self._completed_summaries:
                return
            try:
                if await self.post_alliance_summary():
                    self._completed_summaries.add(job_key)
            except (MightPulseError, discord.HTTPException) as exc:
                LOGGER.error("Alliance summary failed: %s", exc)

    @scheduler.before_loop
    async def before_scheduler(self) -> None:
        await self.bot.wait_until_ready()
