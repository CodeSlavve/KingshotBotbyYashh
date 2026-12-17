from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

import discord
from discord import app_commands

from ..api import MightPulseError
from ..github_data import GitHubDataError
from ..growth import (
    csv_members,
    normalize_roster,
    snapshot_key,
    validate_complete_roster,
    validate_recent_roster,
)
from ..presenters import event_scores_embed, outposts_embed, ranking_embed
from ..services import event_score_rows, rank_rows
from ..views import PagedRowsView
from .quota import quota_limited_request

if TYPE_CHECKING:
    from ..bot import KingshotBot


def freshness_footer(payload: dict) -> str:
    fresh = payload.get("fresh", "unknown")
    age = payload.get("age_seconds", "unknown")
    age_text = f"{age}s" if isinstance(age, (int, float)) and not isinstance(age, bool) else str(age)
    return f"Fresh: {fresh} · Age: {age_text}"


def register_kingdom_commands(bot: KingshotBot) -> None:
    @bot.tree.command(name="growth-leaderboard", description="Rank alliance members by power growth")
    @app_commands.describe(period="Daily, weekly, or monthly baseline")
    @app_commands.choices(
        period=[
            app_commands.Choice(name="Daily", value="daily"),
            app_commands.Choice(name="Weekly", value="weekly"),
            app_commands.Choice(name="Monthly", value="monthly"),
        ]
    )
    async def growth_leaderboard(interaction: discord.Interaction, period: str):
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
            await interaction.followup.send(f"Could not retrieve live roster: {exc}")
            return
        if payload is None:
            return
        try:
            validate_recent_roster(payload)
            current, expected_count = normalize_roster(payload)
            validate_complete_roster(current, expected_count)
        except ValueError as exc:
            await interaction.followup.send(str(exc))
            return
        key = snapshot_key(period, datetime.now(bot.timezone))
        try:
            rows = await bot.data_store.read_snapshot(period, key)
        except GitHubDataError as exc:
            await interaction.followup.send(f"Could not read growth storage: {exc}")
            return
        if rows is None:
            await interaction.followup.send(f"No {period} snapshot ({key}) is available.")
            return
        baseline = csv_members(rows)
        ranked = []
        for governor_id, member in current.items():
            before = baseline.get(governor_id, {}).get("power")
            after = member.get("power")
            if isinstance(before, int) and isinstance(after, int):
                ranked.append((after - before, member.get("name") or str(governor_id)))
        ranked.sort(reverse=True)
        def growth_embed(items, page, page_size):
            start = page * page_size
            lines = [
                f"{index}. {name} — {delta:+,}"
                for index, (delta, name) in enumerate(items, start=start + 1)
            ]
            embed = discord.Embed(
                title=f"{period.title()} power growth leaderboard",
                description=f"Snapshot {key} → live",
                color=discord.Color.gold(),
            )
            embed.add_field(
                name="Members",
                value="\n".join(lines) or "No comparable member power.",
                inline=False,
            )
            page_count = max(1, (len(ranked) + page_size - 1) // page_size)
            embed.set_footer(text=f"{freshness_footer(payload)} · Page {page + 1}/{page_count}")
            return embed

        view = PagedRowsView(ranked, growth_embed, page_size=10)
        await interaction.followup.send(
            embed=growth_embed(ranked, 0, 10),
            view=view,
        )

    @bot.tree.command(name="rankings", description="Show a kingdom leaderboard")
    @app_commands.describe(board="Leaderboard to show", limit="Number of rows, up to 100")
    @app_commands.choices(
        board=[
            app_commands.Choice(name="Alliance power", value="alliance_power"),
            app_commands.Choice(name="Alliance kills", value="alliance_kills"),
            app_commands.Choice(name="Personal power", value="personal_power"),
            app_commands.Choice(name="Kills", value="kills"),
            app_commands.Choice(name="Town center", value="town_center"),
            app_commands.Choice(name="Troop power", value="troop_power"),
            app_commands.Choice(name="Hero power", value="hero_total"),
            app_commands.Choice(name="Governor gear", value="gov_gear"),
        ]
    )
    async def rankings(
        interaction: discord.Interaction,
        board: str = "personal_power",
        limit: int = 25,
    ):
        limit = min(100, max(1, limit))
        await interaction.response.defer(thinking=True)
        try:
            payload = await quota_limited_request(
                bot,
                interaction,
                lambda: bot.api.kingdom_ranks(
                    bot.settings.kingdom_id,
                    board,
                    limit,
                ),
            )
        except MightPulseError as exc:
            await interaction.followup.send(
                f"Could not retrieve rankings: {exc}",
                ephemeral=True,
            )
            return
        if payload is None:
            return
        rows = rank_rows(payload)
        title = payload.get("name") or board.replace("_", " ").title()
        view = PagedRowsView(
            rows,
            lambda items, page, page_size: ranking_embed(
                items,
                page,
                page_size,
                title,
                bot.settings.kingdom_id,
            ),
        )
        await interaction.followup.send(
            embed=ranking_embed(
                rows,
                0,
                25,
                title,
                bot.settings.kingdom_id,
            ),
            view=view,
        )

    @bot.tree.command(name="event-scores", description="Show captured event scores")
    @app_commands.describe(
        event="Event type",
        date_key="Date key, for example 2026-11-29_2026-11-30",
        board="Board to show",
    )
    @app_commands.choices(
        event=[
            app_commands.Choice(name="Officer Project", value="officer_project"),
            app_commands.Choice(name="Armament Competition", value="armament_competition"),
            app_commands.Choice(name="All Out", value="all_out"),
            app_commands.Choice(name="Strongest Governor", value="strongest_governor"),
        ],
        board=[
            app_commands.Choice(name="All", value="all"),
            app_commands.Choice(name="Overall", value="overall"),
            app_commands.Choice(name="Cross kingdom", value="cross_kingdom"),
        ],
    )
    async def event_scores(
        interaction: discord.Interaction,
        event: str,
        date_key: str,
        board: str = "all",
    ):
        await interaction.response.defer(thinking=True)
        try:
            payload = await quota_limited_request(
                bot,
                interaction,
                lambda: bot.api.event_scores(
                    bot.settings.kingdom_id,
                    event,
                    date_key,
                    board,
                ),
            )
        except MightPulseError as exc:
            await interaction.followup.send(
                f"Could not retrieve event scores: {exc}",
                ephemeral=True,
            )
            return
        if payload is None:
            return
        rows = event_score_rows(payload)
        snapshot = payload.get("snapshot") or {}
        title = payload.get("title") or event.replace("_", " ").title()
        view = PagedRowsView(
            rows,
            lambda items, page, page_size: event_scores_embed(
                items,
                page,
                page_size,
                title,
                snapshot,
            ),
        )
        await interaction.followup.send(
            embed=event_scores_embed(rows, 0, 25, title, snapshot),
            view=view,
        )

    @bot.tree.command(name="outposts", description="Show kingdom outpost status")
    @app_commands.describe(
        vulnerable="Only show vulnerable outposts",
        level="Only show a specific outpost level",
        alliance_id="Only show outposts owned by an alliance ID",
    )
    async def outposts(
        interaction: discord.Interaction,
        vulnerable: bool | None = None,
        level: int | None = None,
        alliance_id: int | None = None,
    ):
        if level is not None and level not in range(1, 5):
            await interaction.response.send_message(
                "Outpost level must be from 1 to 4.",
                ephemeral=True,
            )
            return
        await interaction.response.defer(thinking=True)
        try:
            payload = await quota_limited_request(
                bot,
                interaction,
                lambda: bot.api.outposts(
                    bot.settings.kingdom_id,
                    vulnerable=vulnerable,
                    level=level,
                    alliance_id=alliance_id,
                ),
            )
        except MightPulseError as exc:
            await interaction.followup.send(
                f"Could not retrieve outposts: {exc}",
                ephemeral=True,
            )
            return
        if payload is None:
            return
        outpost_rows = payload.get("outposts") or []
        total = payload.get("count", len(outpost_rows))
        view = PagedRowsView(
            outpost_rows,
            lambda items, page, page_size: outposts_embed(
                items,
                page,
                page_size,
                bot.settings.kingdom_id,
                total,
            ),
        )
        await interaction.followup.send(
            embed=outposts_embed(
                outpost_rows,
                0,
                25,
                bot.settings.kingdom_id,
                total,
            ),
            view=view,
        )
