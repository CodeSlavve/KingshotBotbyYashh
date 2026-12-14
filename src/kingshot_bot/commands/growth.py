from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING

import discord
from discord import app_commands

from ..api import MightPulseError
from ..formatting import format_delta
from ..growth import build_growth_report
from ..presenters import growth_embed

if TYPE_CHECKING:
    from ..bot import KingshotBot


def _comparison_periods(period: str, now: datetime) -> tuple[str, str]:
    if period == "weekly":
        return now.strftime("%G-W%V"), (now - timedelta(days=7)).strftime("%G-W%V")
    return (
        now.strftime("%Y-%m"),
        (now.replace(day=1) - timedelta(days=1)).strftime("%Y-%m"),
    )


def register_growth_commands(bot: KingshotBot) -> None:
    @bot.tree.command(name="growth", description="Show weekly or monthly alliance growth")
    @app_commands.describe(period="Weekly or monthly report")
    @app_commands.choices(
        period=[
            app_commands.Choice(name="Weekly", value="weekly"),
            app_commands.Choice(name="Monthly", value="monthly"),
        ]
    )
    async def growth(interaction: discord.Interaction, period: str):
        now = datetime.now(bot.timezone)
        current_period, baseline_period = _comparison_periods(period, now)
        current = bot.database.get_snapshot(current_period)
        baseline = bot.database.get_snapshot(baseline_period)
        if current is None or baseline is None:
            await interaction.response.send_message(
                "Insufficient history for this report yet.",
                ephemeral=True,
            )
            return
        report = build_growth_report(current_period, baseline, current)
        embed = growth_embed(
            f"{period.title()} growth",
            f"Compared with {baseline_period}",
            report,
        )
        await interaction.response.send_message(embed=embed)

    @bot.tree.command(
        name="growth-leaderboard",
        description="Show the largest weekly or monthly alliance gains",
    )
    @app_commands.describe(period="Weekly or monthly comparison")
    @app_commands.choices(
        period=[
            app_commands.Choice(name="Weekly", value="weekly"),
            app_commands.Choice(name="Monthly", value="monthly"),
        ]
    )
    async def growth_leaderboard(interaction: discord.Interaction, period: str):
        now = datetime.now(bot.timezone)
        current_period, baseline_period = _comparison_periods(period, now)
        current = bot.database.get_snapshot(current_period)
        baseline = bot.database.get_snapshot(baseline_period)
        if current is None or baseline is None:
            await interaction.response.send_message(
                "Insufficient history for a growth leaderboard yet.",
                ephemeral=True,
            )
            return
        report = build_growth_report(current_period, baseline, current)
        ranked = []
        for governor_id, deltas in report.member_deltas.items():
            power_delta = next(
                (item.delta for item in deltas if item.name == "power"),
                None,
            )
            if power_delta is not None:
                name = current.members[governor_id].get("nick_name") or str(governor_id)
                ranked.append((power_delta, name))
        ranked.sort(reverse=True)
        lines = [
            f"{index}. {name} — {format_delta(delta)}"
            for index, (delta, name) in enumerate(ranked[:10], start=1)
        ]
        embed = discord.Embed(
            title=f"{period.title()} power leaderboard",
            description=f"{baseline_period} → {current_period}\n"
            + ("\n".join(lines) or "No comparable member data."),
            color=discord.Color.gold(),
        )
        await interaction.response.send_message(embed=embed)

    @bot.tree.command(name="usage", description="Show MightPulse API usage")
    async def usage(interaction: discord.Interaction):
        if not bot._admin_check(interaction):
            await interaction.response.send_message(
                "You need the configured admin role.", ephemeral=True
            )
            return
        try:
            payload = await bot.api.usage()
        except MightPulseError as exc:
            await interaction.response.send_message(
                f"Could not retrieve usage: {exc}", ephemeral=True
            )
            return
        minute = payload.get("minute", {})
        daily = payload.get("daily", {})
        await interaction.response.send_message(
            f"Minute: {minute.get('remaining', '?')}/{minute.get('limit', '?')} remaining\n"
            f"Daily: {daily.get('remaining', '?')}/{daily.get('limit', '?')} remaining",
            ephemeral=True,
        )
