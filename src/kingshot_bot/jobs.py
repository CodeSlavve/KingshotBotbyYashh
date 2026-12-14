from __future__ import annotations

import calendar
import logging
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import discord
from discord.ext import tasks

from .api import MightPulseError
from .formatting import discord_timestamp, format_number, member_name
from .growth import build_growth_report
from .presenters import growth_embed
from .snapshots import normalize_alliance_payload

if TYPE_CHECKING:
    from .bot import KingshotBot

LOGGER = logging.getLogger(__name__)


class ScheduledJobs:
    def __init__(self, bot: KingshotBot):
        self.bot = bot

    async def capture_alliance_snapshot(self, period: str) -> None:
        alliance_power, members = await self.fetch_alliance_snapshot()
        self.bot.database.save_snapshot(period, alliance_power, members)
        self._prune_snapshots()

    async def fetch_alliance_snapshot(
        self,
    ) -> tuple[int | None, dict[int, dict[str, Any]]]:
        async with self.bot.user_api_lock:
            payload = await self.bot.api.alliance(
                self.bot.settings.kingdom_id,
                self.bot.settings.alliance_tag,
                include="info,members_full",
                wait=30,
            )
        return normalize_alliance_payload(payload)

    def _prune_snapshots(self) -> None:
        periods = self.bot.database.list_snapshot_periods()
        weekly = sorted(
            (
                period
                for period in periods
                if "-W" in period and not period.startswith("bootstrap:")
            ),
            reverse=True,
        )
        monthly = sorted(
            (
                period
                for period in periods
                if "-W" not in period and not period.startswith("bootstrap:")
            ),
            reverse=True,
        )
        bootstrap_weekly = sorted(
            (
                period
                for period in periods
                if period.startswith("bootstrap:") and "-W" in period
            ),
            reverse=True,
        )
        bootstrap_monthly = sorted(
            (
                period
                for period in periods
                if period.startswith("bootstrap:") and "-W" not in period
            ),
            reverse=True,
        )
        keep = set(weekly[:8] + monthly[:2] + bootstrap_weekly[:1] + bootstrap_monthly[:1])
        self.bot.database.prune_snapshots(keep)

    async def bootstrap_growth_snapshots(self) -> None:
        now = datetime.now(self.bot.timezone)
        weekly_period = now.strftime("%G-W%V")
        monthly_period = now.strftime("%Y-%m")
        weekly_bootstrap = f"bootstrap:{weekly_period}"
        monthly_bootstrap = f"bootstrap:{monthly_period}"
        if not self.bot.database.get_snapshot(weekly_bootstrap):
            try:
                alliance_power, members = await self.fetch_alliance_snapshot()
                self.bot.database.save_snapshot(weekly_bootstrap, alliance_power, members)
                if not self.bot.database.get_snapshot(monthly_bootstrap):
                    self.bot.database.save_snapshot(monthly_bootstrap, alliance_power, members)
                self._prune_snapshots()
                LOGGER.info("Created bootstrap weekly snapshot %s", weekly_bootstrap)
            except MightPulseError as exc:
                LOGGER.error("Bootstrap weekly snapshot failed: %s", exc)
        if not self.bot.database.get_snapshot(monthly_bootstrap):
            try:
                alliance_power, members = await self.fetch_alliance_snapshot()
                self.bot.database.save_snapshot(monthly_bootstrap, alliance_power, members)
                self._prune_snapshots()
                LOGGER.info("Created bootstrap monthly snapshot %s", monthly_bootstrap)
            except MightPulseError as exc:
                LOGGER.error("Bootstrap monthly snapshot failed: %s", exc)

    async def post_growth_report(self, period: str, baseline_period: str) -> bool:
        current = self.bot.database.get_snapshot(period)
        baseline = self.bot.database.get_snapshot(baseline_period)
        channel = self.bot.get_channel(self.bot.settings.report_channel_id)
        if current is None or baseline is None or not isinstance(channel, discord.TextChannel):
            LOGGER.warning("Could not post growth report: missing snapshot or channel")
            return False
        report = build_growth_report(period, baseline, current)
        embed = growth_embed(
            f"{'Weekly' if period.count('-W') else 'Monthly'} growth report",
            f"{baseline_period} → {period}",
            report,
        )
        embed.set_footer(text=f"Reported at {discord_timestamp(datetime.now(UTC))}")
        await channel.send(embed=embed)
        return True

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
                wait=0,
            )
        alliance_data = payload.get("alliance") or {}
        members = payload.get("members") or []
        top_members = sorted(
            members,
            key=lambda member: member.get("power") or 0,
            reverse=True,
        )[:5]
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
        embed.add_field(
            name="Power",
            value=format_number(alliance_data.get("power")),
            inline=True,
        )
        embed.add_field(
            name="Members",
            value=format_number(alliance_data.get("count", len(members))),
            inline=True,
        )
        embed.add_field(
            name="Top members",
            value="\n".join(top_lines) or "No members found.",
            inline=False,
        )
        embed.set_footer(text=f"Fresh: {payload.get('fresh', 'unknown')}")
        embed.add_field(
            name="Generated",
            value=discord_timestamp(datetime.now(UTC)),
            inline=False,
        )
        await channel.send(embed=embed)
        return True

    @tasks.loop(minutes=1)
    async def scheduler(self) -> None:
        now = datetime.now(self.bot.timezone)
        if now.weekday() == 0 and now.hour == 0:
            period = now.strftime("%G-W%V")
            if not self.bot.database.get_snapshot(period):
                try:
                    await self.capture_alliance_snapshot(period)
                except MightPulseError as exc:
                    LOGGER.error("Weekly snapshot failed: %s", exc)
        if now.day == 1 and now.hour == 0:
            period = now.strftime("%Y-%m")
            if not self.bot.database.get_snapshot(period):
                try:
                    await self.capture_alliance_snapshot(period)
                except MightPulseError as exc:
                    LOGGER.error("Monthly snapshot failed: %s", exc)
        if now.weekday() == 6 and now.hour == 23:
            period = now.strftime("%G-W%V")
            bootstrap_period = f"bootstrap:{period}"
            baseline_period = (
                bootstrap_period
                if self.bot.database.get_snapshot(bootstrap_period)
                else (now - timedelta(days=7)).strftime("%G-W%V")
            )
            job_key = f"report:{period}"
            if not self.bot.database.get_snapshot(period):
                try:
                    await self.capture_alliance_snapshot(period)
                except MightPulseError as exc:
                    LOGGER.error("Weekly period-end snapshot failed: %s", exc)
            if self.bot.database.get_snapshot(period) and not self.bot.database.job_done(job_key):
                try:
                    if await self.post_growth_report(period, baseline_period):
                        self.bot.database.mark_job_done(job_key)
                except (MightPulseError, discord.HTTPException) as exc:
                    LOGGER.error("Weekly report failed: %s", exc)
        if now.day == calendar.monthrange(now.year, now.month)[1] and now.hour == 23:
            period = now.strftime("%Y-%m")
            bootstrap_period = f"bootstrap:{period}"
            baseline_period = (
                bootstrap_period
                if self.bot.database.get_snapshot(bootstrap_period)
                else (now.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
            )
            job_key = f"report:{period}"
            if not self.bot.database.get_snapshot(period):
                try:
                    await self.capture_alliance_snapshot(period)
                except MightPulseError as exc:
                    LOGGER.error("Monthly period-end snapshot failed: %s", exc)
            if self.bot.database.get_snapshot(period) and not self.bot.database.job_done(job_key):
                try:
                    if await self.post_growth_report(period, baseline_period):
                        self.bot.database.mark_job_done(job_key)
                except (MightPulseError, discord.HTTPException) as exc:
                    LOGGER.error("Monthly report failed: %s", exc)
        if now.hour == self.bot.settings.summary_hour:
            period = now.strftime("%Y-%m-%d")
            job_key = f"summary:{period}"
            if not self.bot.database.job_done(job_key):
                try:
                    if await self.post_alliance_summary():
                        self.bot.database.mark_job_done(job_key)
                except (MightPulseError, discord.HTTPException) as exc:
                    LOGGER.error("Alliance summary failed: %s", exc)

    @scheduler.before_loop
    async def before_scheduler(self) -> None:
        await self.bot.wait_until_ready()
