from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

import discord
from discord import app_commands

from ..api import MightPulseError
from ..growth import (
    csv_members,
    normalize_roster,
    power_delta,
    snapshot_key,
    validate_complete_roster,
    validate_recent_roster,
)
from ..github_data import GitHubDataError
from ..stats_dashboard import StatsDashboard, build_stats_report
from .quota import quota_limited_request

if TYPE_CHECKING:
    from ..bot import KingshotBot


def freshness_footer(payload: dict) -> str:
    fresh = payload.get("fresh", "unknown")
    age = payload.get("age_seconds", "unknown")
    age_text = f"{age}s" if isinstance(age, (int, float)) and not isinstance(age, bool) else str(age)
    return f"Fresh: {fresh} · Age: {age_text}"


def register_growth_commands(bot: KingshotBot) -> None:
    @bot.tree.command(name="stats", description="Show an interactive alliance stats dashboard")
    @app_commands.describe(period="Daily, weekly, or monthly baseline")
    @app_commands.choices(
        period=[
            app_commands.Choice(name="Daily", value="daily"),
            app_commands.Choice(name="Weekly", value="weekly"),
            app_commands.Choice(name="Monthly", value="monthly"),
        ]
    )
    async def stats(interaction: discord.Interaction, period: str):
        await interaction.response.defer(thinking=True, ephemeral=True)
        if bot.data_store is None:
            await interaction.followup.send("Growth storage is not configured.", ephemeral=True)
            return
        try:
            payload = await quota_limited_request(
                bot,
                interaction,
                lambda: bot.api.alliance(
                    bot.settings.kingdom_id,
                    bot.settings.alliance_tag,
                    include="info,roster",
                    wait=30,
                    max_age=600,
                ),
            )
        except MightPulseError as exc:
            await interaction.followup.send(f"Could not retrieve live roster: {exc}", ephemeral=True)
            return
        if payload is None:
            return
        try:
            validate_recent_roster(payload)
            current, expected_count = normalize_roster(payload)
            validate_complete_roster(current, expected_count)
        except ValueError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
            return
        key = snapshot_key(period, datetime.now(bot.timezone))
        try:
            rows = await bot.data_store.read_snapshot(period, key)
        except GitHubDataError as exc:
            await interaction.followup.send(f"Could not read growth storage: {exc}", ephemeral=True)
            return
        if rows is None:
            await interaction.followup.send(f"No {period} snapshot ({key}) is available.", ephemeral=True)
            return
        report = build_stats_report(period, key, current, csv_members(rows), payload)
        dashboard = StatsDashboard(report)
        await interaction.followup.send(
            embed=dashboard.build_embed(),
            view=dashboard,
            ephemeral=True,
        )

    @bot.tree.command(name="growth", description="Compare live alliance power with a stored period")
    @app_commands.describe(period="Daily, weekly, or monthly baseline")
    @app_commands.choices(
        period=[
            app_commands.Choice(name="Daily", value="daily"),
            app_commands.Choice(name="Weekly", value="weekly"),
            app_commands.Choice(name="Monthly", value="monthly"),
        ]
    )
    async def growth(interaction: discord.Interaction, period: str):
        await interaction.response.defer(thinking=True)
        if bot.data_store is None:
            await interaction.followup.send(
                "Growth storage is not configured."
            )
            return
        try:
            payload = await quota_limited_request(
                bot,
                interaction,
                lambda: bot.api.alliance(
                    bot.settings.kingdom_id,
                    bot.settings.alliance_tag,
                    include="info,roster",
                    wait=30,
                    max_age=600,
                ),
            )
        except MightPulseError as exc:
            await interaction.followup.send(f"Could not retrieve live roster: {exc}", ephemeral=True)
            return
        if payload is None:
            return
        try:
            validate_recent_roster(payload)
            current, expected_count = normalize_roster(payload)
            validate_complete_roster(current, expected_count)
        except ValueError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
            return
        key = snapshot_key(period, datetime.now(bot.timezone))
        try:
            rows = await bot.data_store.read_snapshot(period, key)
        except GitHubDataError as exc:
            await interaction.followup.send(f"Could not read growth storage: {exc}", ephemeral=True)
            return
        if rows is None:
            await interaction.followup.send(
                f"No {period} snapshot ({key}) is available.", ephemeral=True
            )
            return
        baseline = csv_members(rows)
        result = power_delta(current, baseline)
        gains = "\n".join(
            f"{row['name']}: {row['delta']:+,}"
            for row in result["matched"][:10]
        ) or "No comparable matched members."
        alliance_before = sum(
            int(row["power"]) for row in rows if row.get("power")
        )
        alliance_after = sum(
            member.get("power", 0)
            for member in current.values()
            if isinstance(member.get("power"), int)
        )
        embed = discord.Embed(
            title=f"{period.title()} power growth",
            description=f"Snapshot {key} → live",
            color=discord.Color.gold(),
        )
        embed.add_field(
            name="Alliance roster power",
            value=f"{alliance_before:,} → {alliance_after:,} ({alliance_after - alliance_before:+,})",
            inline=False,
        )
        embed.add_field(name="Top power changes", value=gains, inline=False)
        embed.add_field(
            name="Roster differences",
            value=f"Only live: {len(result['only_current'])} · "
                  f"Only snapshot: {len(result['only_baseline'])}",
            inline=False,
        )
        embed.set_footer(text=freshness_footer(payload))
        await interaction.followup.send(embed=embed)

    @bot.tree.command(name="growth-member", description="Compare one governor across stored and live fields")
    @app_commands.describe(governor_id="Governor ID", period="Daily, weekly, or monthly baseline")
    @app_commands.choices(
        period=[
            app_commands.Choice(name="Daily", value="daily"),
            app_commands.Choice(name="Weekly", value="weekly"),
            app_commands.Choice(name="Monthly", value="monthly"),
        ]
    )
    async def growth_member(interaction: discord.Interaction, governor_id: int, period: str):
        await interaction.response.defer(thinking=True)
        if bot.data_store is None:
            await interaction.followup.send("Growth storage is not configured.")
            return
        try:
            payload = await quota_limited_request(
                bot,
                interaction,
                lambda: bot.api.alliance(
                    bot.settings.kingdom_id,
                    bot.settings.alliance_tag,
                    include="info,roster",
                    wait=30,
                    max_age=600,
                ),
            )
        except MightPulseError as exc:
            await interaction.followup.send(f"Could not retrieve live roster: {exc}", ephemeral=True)
            return
        if payload is None:
            return
        try:
            validate_recent_roster(payload)
        except ValueError as exc:
            await interaction.followup.send(str(exc))
            return
        current, expected_count = normalize_roster(payload)
        try:
            validate_complete_roster(current, expected_count)
        except ValueError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
            return
        key = snapshot_key(period, datetime.now(bot.timezone))
        try:
            rows = await bot.data_store.read_snapshot(period, key)
        except GitHubDataError as exc:
            await interaction.followup.send(f"Could not read growth storage: {exc}", ephemeral=True)
            return
        if rows is None:
            await interaction.followup.send(f"No {period} snapshot ({key}) is available.", ephemeral=True)
            return
        baseline = csv_members(rows)
        live = current.get(governor_id)
        old = baseline.get(governor_id)
        if live is None and old is None:
            await interaction.followup.send(
                f"Governor {governor_id} is absent from both the live roster and {key}.",
                ephemeral=True,
            )
            return

        def delta(field: str) -> str:
            before = old.get(field) if old else None
            after = live.get(field) if live else None
            if isinstance(before, int) and isinstance(after, int):
                return f"{before:,} → {after:,} ({after - before:+,})"
            return "unknown"

        name = (live or old or {}).get("name") or str(governor_id)
        embed = discord.Embed(title=str(name), description=f"{period.title()} · snapshot {key}", color=discord.Color.gold())
        embed.add_field(name="Power", value=delta("power"), inline=False)
        embed.add_field(name="Town Center", value=delta("town_center_level"), inline=True)
        embed.add_field(name="Kills", value=delta("kills"), inline=True)
        embed.add_field(
            name="Roster presence",
            value=f"Snapshot: {'Yes' if old else 'No'} · Live: {'Yes' if live else 'No'}",
            inline=False,
        )
        embed.set_footer(text=freshness_footer(payload))
        await interaction.followup.send(embed=embed)
