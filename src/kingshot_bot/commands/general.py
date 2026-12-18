from __future__ import annotations

from typing import TYPE_CHECKING

import discord
from discord import app_commands

from ..api import MightPulseError
from ..formatting import format_number
from ..presenters import members_embed
from ..views import PagedRowsView
from .quota import quota_limited_request

if TYPE_CHECKING:
    from ..bot import KingshotBot


def normalize_kills(value: object) -> int:
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 1_000_000_000:
        return value
    return 0


def register_general_commands(bot: KingshotBot) -> None:
    @bot.tree.command(name="help", description="Show a guide to all bot commands")
    async def help_command(interaction: discord.Interaction):
        embed = discord.Embed(
            title="Kingshot Alliance Bot — Help",
            description="Use `/` to see and autocomplete commands.",
            color=discord.Color.blurple(),
        )
        embed.add_field(
            name="Player and alliance",
            value=(
                "`/player <governor_id>` — Show a player's stats, troops, and coordinates.\n"
                "`/alliance` — Show alliance power, members, and leader.\n"
                "`/members [sort]` — Browse the configured alliance roster.\n"
                "`/alliance-other <kingdom_id> <alliance_tag>` — Inspect another alliance.\n"
                "`/members-other <kingdom_id> <alliance_tag> [sort]` — Browse another alliance roster."
            ),
            inline=False,
        )
        embed.add_field(
            name="Kingdom information",
            value=(
                "`/rankings [board] [limit]` — Show a kingdom leaderboard.\n"
                "`/event-scores <event> <date_key> [board]` — Show captured event scores.\n"
                "`/outposts [vulnerable] [level] [alliance_id]` — Show outpost status."
            ),
            inline=False,
        )
        embed.add_field(
            name="Growth",
            value=(
                "`/growth <daily|weekly|monthly>` — Compare live alliance power with a stored snapshot.\n"
                "`/growth-member <governor_id> <daily|weekly|monthly>` — Compare one governor's power, "
                "Town Center, kills and roster presence.\n"
                "`/stats <daily|weekly|monthly>` — Open the private interactive stats dashboard."
            ),
            inline=False,
        )
        embed.add_field(
            name="Administration",
            value=(
                "`/usage` — Show MightPulse quota usage.\n"
                "`/blacklist [action] [governor_id] [reason]` — List or manage the alliance blacklist."
            ),
            inline=False,
        )
        embed.set_footer(
            text="Data comes from MightPulse. Some values can be cached or unavailable."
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

    @bot.tree.command(name="player", description="Look up a Kingshot player")
    @app_commands.describe(governor_id="The player's governor ID")
    async def player(interaction: discord.Interaction, governor_id: int):
        await interaction.response.defer(thinking=True)
        try:
            payload = await quota_limited_request(
                bot,
                interaction,
                lambda: bot.api.player(governor_id),
            )
        except MightPulseError as exc:
            await interaction.followup.send(f"Could not retrieve player: {exc}", ephemeral=True)
            return
        if payload is None:
            return

        profile = payload.get("player") or {}
        alliance = profile.get("alliance") or {}
        troops = profile.get("troops") or {}
        embed = discord.Embed(
            title=profile.get("nick_name") or f"Governor {governor_id}",
            color=discord.Color.gold(),
        )
        embed.add_field(name="Power", value=format_number(profile.get("power")), inline=True)
        embed.add_field(
            name="Town Center",
            value=str(profile.get("town_center_level", "unknown")),
            inline=True,
        )
        embed.add_field(name="Kills", value=format_number(profile.get("kills")), inline=True)
        embed.add_field(
            name="Alliance",
            value=f"{alliance.get('abbr') or '-'} · {alliance.get('name') or 'None'}",
            inline=False,
        )
        x = profile.get("x")
        y = profile.get("y")
        coordinates = (
            f"({x}, {y})"
            if isinstance(x, (int, float)) and isinstance(y, (int, float))
            else "unknown"
        )
        embed.add_field(name="Coordinates", value=coordinates, inline=True)
        troop_text = ", ".join(
            f"{kind.title()} T{data.get('tier', '?')}"
            for kind, data in troops.items()
            if kind in {"infantry", "cavalry", "archer"} and isinstance(data, dict)
        )
        if troop_text:
            embed.add_field(name="Troops", value=troop_text, inline=False)
        embed.set_footer(text=f"Data age: {payload.get('age_seconds', 'unknown')} seconds")
        await interaction.followup.send(embed=embed)

    @bot.tree.command(name="alliance", description="Show the configured alliance")
    async def alliance(interaction: discord.Interaction):
        await interaction.response.defer(thinking=True)
        try:
            payload = await quota_limited_request(
                bot,
                interaction,
                lambda: bot.api.alliance(
                    bot.settings.kingdom_id,
                    bot.settings.alliance_tag,
                    include="info",
                    wait=0,
                ),
            )
        except MightPulseError as exc:
            await interaction.followup.send(f"Could not retrieve alliance: {exc}", ephemeral=True)
            return
        if payload is None:
            return
        alliance_data = payload.get("alliance") or {}
        embed = discord.Embed(
            title=f"[{alliance_data.get('abbr', '')}] {alliance_data.get('name', 'Alliance')}",
            color=discord.Color.blue(),
        )
        embed.add_field(
            name="Power",
            value=format_number(alliance_data.get("power")),
            inline=True,
        )
        embed.add_field(
            name="Members",
            value=format_number(
                alliance_data.get("count", len(payload.get("members", [])))
            ),
            inline=True,
        )
        embed.add_field(
            name="Leader",
            value=str(alliance_data.get("leader_name", "unknown")),
            inline=True,
        )
        embed.set_footer(text=f"Fresh: {payload.get('fresh', 'unknown')}")
        await interaction.followup.send(embed=embed)

    @bot.tree.command(name="alliance-other", description="Show another alliance")
    @app_commands.describe(
        kingdom_id="The alliance's kingdom ID",
        alliance_tag="The alliance tag, such as MVF",
    )
    async def alliance_other(
        interaction: discord.Interaction,
        kingdom_id: int,
        alliance_tag: str,
    ):
        alliance_tag = alliance_tag.strip().upper()
        if kingdom_id <= 0 or not alliance_tag:
            await interaction.response.send_message(
                "Kingdom ID must be positive and alliance tag cannot be empty.",
                ephemeral=True,
            )
            return
        await interaction.response.defer(thinking=True)
        try:
            payload = await quota_limited_request(
                bot,
                interaction,
                lambda: bot.api.alliance(
                    kingdom_id,
                    alliance_tag,
                    include="info",
                    wait=0,
                ),
            )
        except MightPulseError as exc:
            await interaction.followup.send(
                f"Could not retrieve alliance: {exc}",
                ephemeral=True,
            )
            return
        if payload is None:
            return
        alliance_data = payload.get("alliance") or {}
        embed = discord.Embed(
            title=f"[{alliance_data.get('abbr', alliance_tag)}] "
            f"{alliance_data.get('name', 'Alliance')}",
            color=discord.Color.blue(),
        )
        embed.add_field(
            name="Kingdom",
            value=str(alliance_data.get("kid", kingdom_id)),
            inline=True,
        )
        embed.add_field(
            name="Power",
            value=format_number(alliance_data.get("power")),
            inline=True,
        )
        embed.add_field(
            name="Members",
            value=format_number(
                alliance_data.get("count", len(payload.get("members", [])))
            ),
            inline=True,
        )
        embed.add_field(
            name="Leader",
            value=str(alliance_data.get("leader_name", "unknown")),
            inline=True,
        )
        embed.set_footer(text=f"Fresh: {payload.get('fresh', 'unknown')}")
        await interaction.followup.send(embed=embed)

    @bot.tree.command(name="members", description="List alliance members")
    @app_commands.describe(sort="Sort members by power, kills, or town center")
    @app_commands.choices(
        sort=[
            app_commands.Choice(name="Power", value="power"),
            app_commands.Choice(name="Kills", value="kills"),
            app_commands.Choice(name="Town center", value="town_center_level"),
        ]
    )
    async def members(interaction: discord.Interaction, sort: str = "power"):
        await interaction.response.defer(thinking=True)
        try:
            payload = await quota_limited_request(
                bot,
                interaction,
                lambda: bot.api.alliance(
                    bot.settings.kingdom_id,
                    bot.settings.alliance_tag,
                    include="info,roster",
                    wait=0,
                ),
            )
        except MightPulseError as exc:
            await interaction.followup.send(f"Could not retrieve members: {exc}", ephemeral=True)
            return
        if payload is None:
            return
        rows = sorted(
            payload.get("members", []),
            key=lambda row: (
                row.get(sort)
                if sort != "kills"
                and isinstance(row.get(sort), (int, float))
                else (
                    row.get(sort)
                    if sort == "kills"
                    and isinstance(row.get(sort), int)
                    and 0 <= row.get(sort) < 1_000_000_000
                    else 0
                )
            ),
            reverse=True,
        )
        view = PagedRowsView(
            rows,
            lambda items, page, page_size: members_embed(
                items,
                sort,
                page,
                page_size,
            ),
        )
        await interaction.followup.send(
            embed=members_embed(rows, sort, 0),
            view=view,
        )

    @bot.tree.command(name="members-other", description="List another alliance's members")
    @app_commands.describe(
        kingdom_id="The alliance's kingdom ID",
        alliance_tag="The alliance tag, such as MVF",
        sort="Sort members by power, kills, or town center",
    )
    @app_commands.choices(
        sort=[
            app_commands.Choice(name="Power", value="power"),
            app_commands.Choice(name="Kills", value="kills"),
            app_commands.Choice(name="Town center", value="town_center_level"),
        ]
    )
    async def members_other(
        interaction: discord.Interaction,
        kingdom_id: int,
        alliance_tag: str,
        sort: str = "power",
    ):
        alliance_tag = alliance_tag.strip().upper()
        if kingdom_id <= 0 or not alliance_tag:
            await interaction.response.send_message(
                "Kingdom ID must be positive and alliance tag cannot be empty.",
                ephemeral=True,
            )
            return
        await interaction.response.defer(thinking=True)
        try:
            payload = await quota_limited_request(
                bot,
                interaction,
                lambda: bot.api.alliance(
                    kingdom_id,
                    alliance_tag,
                    include="info,roster",
                    wait=0,
                ),
            )
        except MightPulseError as exc:
            await interaction.followup.send(
                f"Could not retrieve members: {exc}",
                ephemeral=True,
            )
            return
        if payload is None:
            return
        rows = sorted(
            payload.get("members", []),
            key=lambda row: (
                normalize_kills(row.get(sort))
                if sort == "kills"
                else row.get(sort) if isinstance(row.get(sort), (int, float)) else 0
            ),
            reverse=True,
        )
        view = PagedRowsView(
            rows,
            lambda items, page, page_size: members_embed(
                items,
                sort,
                page,
                page_size,
            ),
        )
        await interaction.followup.send(
            embed=members_embed(rows, sort, 0),
            view=view,
        )
