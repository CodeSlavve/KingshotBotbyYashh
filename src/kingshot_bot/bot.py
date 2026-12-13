import asyncio
import calendar
import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import tasks

from .api import MightPulseClient, MightPulseError
from .config import Settings
from .database import Database
from .events import parse_event_time
from .formatting import discord_timestamp, format_delta, format_number, member_name
from .growth import build_growth_report
from .presenters import (
    event_scores_embed,
    growth_embed,
    members_embed,
    outposts_embed,
    ranking_embed,
)
from .services import event_score_rows, outpost_alert, rank_rows
from .snapshots import normalize_alliance_payload, normalize_kills
from .views import PagedRowsView
from .web_server import create_web_app

LOGGER = logging.getLogger(__name__)




class KingshotBot(discord.Client):
    def __init__(self, settings: Settings):
        intents = discord.Intents.default()
        super().__init__(intents=intents)
        self.settings = settings
        self.tree = app_commands.CommandTree(self)
        self.api = MightPulseClient(
            settings.mightpulse_api_key,
            settings.mightpulse_timeout_seconds,
        )
        self.database = Database(settings.database_path)
        self.timezone = ZoneInfo(settings.timezone)
        self.web_runner = None
        self.web_site = None
        self._register_commands()

    async def setup_hook(self) -> None:
        from aiohttp import web

        self.web_runner = web.AppRunner(create_web_app(self))
        await self.web_runner.setup()
        self.web_site = web.TCPSite(self.web_runner, "0.0.0.0", self.settings.web_port)
        await self.web_site.start()
        LOGGER.info("Web server listening on port %s", self.settings.web_port)
        if self.settings.dev_guild_id is not None:
            guild = discord.Object(id=self.settings.dev_guild_id)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            self.tree.clear_commands(guild=None)
            await self.tree.sync()
            LOGGER.info("Synced commands to development guild %s", self.settings.dev_guild_id)
        else:
            await self.tree.sync()
            LOGGER.info("Synced commands globally")
        await self.bootstrap_growth_snapshots()
        self.scheduler.start()

    async def close(self) -> None:
        self.scheduler.cancel()
        if self.web_runner is not None:
            await self.web_runner.cleanup()
        self.database.close()
        await super().close()

    async def on_ready(self) -> None:
        LOGGER.info("Logged in as %s", self.user)

    def _admin_check(self, interaction: discord.Interaction) -> bool:
        if self.settings.admin_role_id is None:
            return interaction.user.guild_permissions.manage_guild
        return any(
            getattr(role, "id", None) == self.settings.admin_role_id
            for role in interaction.user.roles
        )

    def _register_commands(self) -> None:
        @self.tree.command(name="help", description="Show a guide to all bot commands")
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
                name="Growth",
                value=(
                    "`/growth weekly|monthly` — Compare the latest stored period.\n"
                    "`/growth-leaderboard weekly|monthly` — Show top member power gains.\n"
                    "Growth reports need a baseline snapshot and a current snapshot."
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
                name="Account linking",
                value=(
                    "`/link <governor_id>` — Link your Discord account to a governor.\n"
                    "`/unlink` — Remove your governor link."
                ),
                inline=False,
            )
            embed.add_field(
                name="Event reminders",
                value=(
                    "`/event-add` — Schedule a one-time event reminder and ping a role.\n"
                    "`/events` — List pending reminders.\n"
                    "`/event-cancel <event_id>` — Cancel a pending reminder."
                ),
                inline=False,
            )
            embed.add_field(
                name="Administration",
                value=(
                    "`/usage` — Show MightPulse quota usage.\n"
                    "Event reminder commands require the configured admin role."
                ),
                inline=False,
            )
            embed.set_footer(
                text="Data comes from MightPulse. Some values can be cached or unavailable."
            )
            await interaction.response.send_message(embed=embed)

        @self.tree.command(name="player", description="Look up a Kingshot player")
        @app_commands.describe(governor_id="The player's governor ID")
        async def player(interaction: discord.Interaction, governor_id: int):
            await interaction.response.defer(thinking=True)
            try:
                payload = await self.api.player(governor_id)
            except MightPulseError as exc:
                await interaction.followup.send(f"Could not retrieve player: {exc}", ephemeral=True)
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

        @self.tree.command(name="alliance", description="Show the configured alliance")
        async def alliance(interaction: discord.Interaction):
            await interaction.response.defer(thinking=True)
            try:
                payload = await self.api.alliance(
                    self.settings.kingdom_id,
                    self.settings.alliance_tag,
                    include="info",
                    wait=0,
                )
            except MightPulseError as exc:
                await interaction.followup.send(f"Could not retrieve alliance: {exc}", ephemeral=True)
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

        @self.tree.command(name="alliance-other", description="Show another alliance")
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
                payload = await self.api.alliance(
                    kingdom_id,
                    alliance_tag,
                    include="info",
                    wait=0,
                )
            except MightPulseError as exc:
                await interaction.followup.send(
                    f"Could not retrieve alliance: {exc}",
                    ephemeral=True,
                )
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

        @self.tree.command(name="members", description="List alliance members")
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
                payload = await self.api.alliance(
                    self.settings.kingdom_id,
                    self.settings.alliance_tag,
                    include="info,roster",
                    wait=0,
                )
            except MightPulseError as exc:
                await interaction.followup.send(f"Could not retrieve members: {exc}", ephemeral=True)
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

        @self.tree.command(name="members-other", description="List another alliance's members")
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
                payload = await self.api.alliance(
                    kingdom_id,
                    alliance_tag,
                    include="info,roster",
                    wait=0,
                )
            except MightPulseError as exc:
                await interaction.followup.send(
                    f"Could not retrieve members: {exc}",
                    ephemeral=True,
                )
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

        @self.tree.command(name="rankings", description="Show a kingdom leaderboard")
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
                payload = await self.api.kingdom_ranks(
                    self.settings.kingdom_id,
                    board,
                    limit,
                )
            except MightPulseError as exc:
                await interaction.followup.send(
                    f"Could not retrieve rankings: {exc}",
                    ephemeral=True,
                )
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
                    self.settings.kingdom_id,
                ),
            )
            await interaction.followup.send(
                embed=ranking_embed(
                    rows,
                    0,
                    25,
                    title,
                    self.settings.kingdom_id,
                ),
                view=view,
            )

        @self.tree.command(name="event-scores", description="Show captured event scores")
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
                payload = await self.api.event_scores(
                    self.settings.kingdom_id,
                    event,
                    date_key,
                    board,
                )
            except MightPulseError as exc:
                await interaction.followup.send(
                    f"Could not retrieve event scores: {exc}",
                    ephemeral=True,
                )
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

        @self.tree.command(name="outposts", description="Show kingdom outpost status")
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
                payload = await self.api.outposts(
                    self.settings.kingdom_id,
                    vulnerable=vulnerable,
                    level=level,
                    alliance_id=alliance_id,
                )
            except MightPulseError as exc:
                await interaction.followup.send(
                    f"Could not retrieve outposts: {exc}",
                    ephemeral=True,
                )
                return
            outpost_rows = payload.get("outposts") or []
            total = payload.get("count", len(outpost_rows))
            view = PagedRowsView(
                outpost_rows,
                lambda items, page, page_size: outposts_embed(
                    items,
                    page,
                    page_size,
                    self.settings.kingdom_id,
                    total,
                ),
            )
            await interaction.followup.send(
                embed=outposts_embed(
                    outpost_rows,
                    0,
                    25,
                    self.settings.kingdom_id,
                    total,
                ),
                view=view,
            )

        @self.tree.command(name="link", description="Link your Discord account to a governor")
        @app_commands.describe(governor_id="Your in-game governor ID")
        async def link(interaction: discord.Interaction, governor_id: int):
            if governor_id <= 0:
                await interaction.response.send_message("Governor ID must be positive.", ephemeral=True)
                return
            await interaction.response.defer(thinking=True, ephemeral=True)
            try:
                payload = await self.api.player(governor_id, include="base")
            except MightPulseError as exc:
                await interaction.followup.send(f"Could not verify governor: {exc}", ephemeral=True)
                return
            profile = payload.get("player") or {}
            uid = profile.get("uid")
            self.database.link_member(interaction.user.id, governor_id, uid)
            await interaction.followup.send(
                f"Linked to {profile.get('nick_name') or f'governor {governor_id}'}.",
                ephemeral=True,
            )

        @self.tree.command(name="unlink", description="Unlink your Discord account")
        async def unlink(interaction: discord.Interaction):
            removed = self.database.unlink_member(interaction.user.id)
            message = "Your governor link was removed." if removed else "No governor link exists."
            await interaction.response.send_message(message, ephemeral=True)

        @self.tree.command(name="growth", description="Show weekly or monthly alliance growth")
        @app_commands.describe(period="Weekly or monthly report")
        @app_commands.choices(
            period=[
                app_commands.Choice(name="Weekly", value="weekly"),
                app_commands.Choice(name="Monthly", value="monthly"),
            ]
        )
        async def growth(interaction: discord.Interaction, period: str):
            now = datetime.now(self.timezone)
            if period == "weekly":
                current_period = now.strftime("%G-W%V")
                baseline_period = (now - timedelta(days=7)).strftime("%G-W%V")
            else:
                current_period = now.strftime("%Y-%m")
                baseline_period = (now.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
            current = self.database.get_snapshot(current_period)
            baseline = self.database.get_snapshot(baseline_period)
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

        @self.tree.command(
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
            now = datetime.now(self.timezone)
            if period == "weekly":
                current_period = now.strftime("%G-W%V")
                baseline_period = (now - timedelta(days=7)).strftime("%G-W%V")
            else:
                current_period = now.strftime("%Y-%m")
                baseline_period = (now.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
            current = self.database.get_snapshot(current_period)
            baseline = self.database.get_snapshot(baseline_period)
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

        @self.tree.command(name="usage", description="Show MightPulse API usage")
        async def usage(interaction: discord.Interaction):
            if not self._admin_check(interaction):
                await interaction.response.send_message(
                    "You need the configured admin role.", ephemeral=True
                )
                return
            try:
                payload = await self.api.usage()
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

        @self.tree.command(
            name="event-add",
            description="Schedule a one-time event reminder that pings a role",
        )
        @app_commands.guild_only()
        @app_commands.describe(
            title="Short event name",
            event_time="Event start: YYYY-MM-DD HH:MM in the bot's configured timezone",
            role="Discord role to ping",
            minutes_before="How many minutes before the event to send the reminder",
        )
        async def event_add(
            interaction: discord.Interaction,
            title: app_commands.Range[str, 1, 100],
            event_time: str,
            role: discord.Role,
            minutes_before: app_commands.Range[int, 1, 10080] = 5,
        ):
            if not self._admin_check(interaction):
                await interaction.response.send_message(
                    "You need the configured admin role.", ephemeral=True
                )
                return
            title = title.strip()
            if not title:
                await interaction.response.send_message(
                    "Event title cannot be blank.", ephemeral=True
                )
                return
            if role.is_default():
                await interaction.response.send_message(
                    "The @everyone role cannot be used for event reminders.", ephemeral=True
                )
                return
            if interaction.guild is None or interaction.channel is None:
                await interaction.response.send_message(
                    "Event reminders can only be created in a server text channel.",
                    ephemeral=True,
                )
                return
            bot_member = interaction.guild.me
            if (
                not role.mentionable
                and (
                    bot_member is None
                    or not interaction.channel.permissions_for(bot_member).mention_everyone
                )
            ):
                await interaction.response.send_message(
                    "Make the role mentionable or grant the bot permission to mention roles.",
                    ephemeral=True,
                )
                return
            try:
                starts_at = parse_event_time(event_time, self.timezone)
            except ValueError as exc:
                await interaction.response.send_message(str(exc), ephemeral=True)
                return
            now = datetime.now(self.timezone)
            remind_at = starts_at - timedelta(minutes=minutes_before)
            if starts_at <= now or remind_at <= now:
                await interaction.response.send_message(
                    "The event and its reminder time must both be in the future.",
                    ephemeral=True,
                )
                return
            event_id = self.database.schedule_event(
                guild_id=interaction.guild_id,
                channel_id=interaction.channel_id,
                role_id=role.id,
                title=title,
                event_at=starts_at,
                remind_at=remind_at,
            )
            await interaction.response.send_message(
                f"Scheduled event **#{event_id}: {title}** in "
                f"<#{interaction.channel_id}>. I will ping {role.mention} "
                f"{minutes_before} minute(s) before it starts at "
                f"{discord_timestamp(starts_at)}.",
                ephemeral=True,
            )

        @self.tree.command(name="events", description="List pending event reminders")
        @app_commands.guild_only()
        async def events(interaction: discord.Interaction):
            if not self._admin_check(interaction):
                await interaction.response.send_message(
                    "You need the configured admin role.", ephemeral=True
                )
                return
            pending_events = self.database.list_pending_events(interaction.guild_id)
            if not pending_events:
                await interaction.response.send_message(
                    "There are no pending event reminders.", ephemeral=True
                )
                return
            lines = []
            for event in pending_events:
                starts_at = datetime.fromisoformat(event.event_at)
                remind_at = datetime.fromisoformat(event.remind_at)
                minutes_before = int((starts_at - remind_at).total_seconds() // 60)
                lines.append(
                    f"**#{event.event_id} — {event.title}**: "
                    f"{discord_timestamp(starts_at)} · "
                    f"<#{event.channel_id}> · <@&{event.role_id}> "
                    f"({minutes_before} min before)"
                )
            await interaction.response.send_message(
                "\n".join(lines), ephemeral=True, allowed_mentions=discord.AllowedMentions.none()
            )

        @self.tree.command(name="event-cancel", description="Cancel a pending event reminder")
        @app_commands.guild_only()
        @app_commands.describe(event_id="The reminder ID shown by /events")
        async def event_cancel(interaction: discord.Interaction, event_id: int):
            if not self._admin_check(interaction):
                await interaction.response.send_message(
                    "You need the configured admin role.", ephemeral=True
                )
                return
            if self.database.cancel_event(interaction.guild_id, event_id):
                message = f"Cancelled event reminder **#{event_id}**."
            else:
                message = f"No pending event reminder **#{event_id}** was found."
            await interaction.response.send_message(message, ephemeral=True)

    async def capture_alliance_snapshot(self, period: str) -> None:
        payload = await self.api.alliance(
            self.settings.kingdom_id,
            self.settings.alliance_tag,
            include="info,members_full",
            wait=30,
        )
        alliance_power, members = normalize_alliance_payload(payload)
        self.database.save_snapshot(period, alliance_power, members)
        self._prune_snapshots()

    async def fetch_alliance_snapshot(self) -> tuple[int | None, dict]:
        payload = await self.api.alliance(
            self.settings.kingdom_id,
            self.settings.alliance_tag,
            include="info,members_full",
            wait=30,
        )
        return normalize_alliance_payload(payload)

    def _prune_snapshots(self) -> None:
        snapshots = self.database.list_snapshots()
        keep = {
            snapshot.period
            for snapshot in sorted(
                (
                    item
                    for item in snapshots
                    if "-W" in item.period and not item.period.startswith("bootstrap:")
                ),
                key=lambda item: item.period,
                reverse=True,
            )[:8]
        }
        keep.update(
            snapshot.period
            for snapshot in sorted(
                (
                    item
                    for item in snapshots
                    if "-W" not in item.period
                    and not item.period.startswith("bootstrap:")
                ),
                key=lambda item: item.period,
                reverse=True,
            )[:2]
        )
        keep.update(
            snapshot.period
            for snapshot in snapshots
            if snapshot.period.startswith("bootstrap:")
        )
        self.database.prune_snapshots(keep)

    async def bootstrap_growth_snapshots(self) -> None:
        now = datetime.now(self.timezone)
        weekly_period = now.strftime("%G-W%V")
        monthly_period = now.strftime("%Y-%m")
        weekly_bootstrap = f"bootstrap:{weekly_period}"
        monthly_bootstrap = f"bootstrap:{monthly_period}"
        if not self.database.get_snapshot(weekly_bootstrap):
            try:
                alliance_power, members = await self.fetch_alliance_snapshot()
                self.database.save_snapshot(weekly_bootstrap, alliance_power, members)
                if not self.database.get_snapshot(monthly_bootstrap):
                    self.database.save_snapshot(monthly_bootstrap, alliance_power, members)
                self._prune_snapshots()
                LOGGER.info("Created bootstrap weekly snapshot %s", weekly_bootstrap)
            except MightPulseError as exc:
                LOGGER.error("Bootstrap weekly snapshot failed: %s", exc)
        if not self.database.get_snapshot(monthly_bootstrap):
            try:
                alliance_power, members = await self.fetch_alliance_snapshot()
                self.database.save_snapshot(monthly_bootstrap, alliance_power, members)
                self._prune_snapshots()
                LOGGER.info("Created bootstrap monthly snapshot %s", monthly_bootstrap)
            except MightPulseError as exc:
                LOGGER.error("Bootstrap monthly snapshot failed: %s", exc)

    async def post_growth_report(self, period: str, baseline_period: str) -> bool:
        current = self.database.get_snapshot(period)
        baseline = self.database.get_snapshot(baseline_period)
        channel = self.get_channel(self.settings.report_channel_id)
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
        channel_id = self.settings.summary_channel_id or self.settings.report_channel_id
        channel = self.get_channel(channel_id)
        if not isinstance(channel, discord.TextChannel):
            LOGGER.warning("Could not post alliance summary: channel is unavailable")
            return False
        payload = await self.api.alliance(
            self.settings.kingdom_id,
            self.settings.alliance_tag,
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

    async def check_outpost_alerts(self) -> int:
        channel_id = self.settings.alert_channel_id or self.settings.report_channel_id
        channel = self.get_channel(channel_id)
        if not isinstance(channel, discord.TextChannel):
            LOGGER.warning("Could not check outpost alerts: channel is unavailable")
            return 0
        payload = await self.api.outposts(self.settings.kingdom_id)
        alerts = []
        for outpost in payload.get("outposts") or []:
            outpost_id = outpost.get("outpost_id")
            if outpost_id is None:
                continue
            previous = self.database.get_outpost_state(int(outpost_id))
            alert = outpost_alert(outpost, previous, self.settings.alliance_aid)
            if alert:
                alerts.append(alert)
            self.database.save_outpost_state(int(outpost_id), outpost)
        for alert in alerts:
            await channel.send(alert)
        return len(alerts)

    @tasks.loop(minutes=1)
    async def scheduler(self) -> None:
        now = datetime.now(self.timezone)
        await self.dispatch_event_reminders()
        if now.minute % self.settings.outpost_alert_interval_minutes == 0:
            try:
                await self.check_outpost_alerts()
            except (MightPulseError, discord.HTTPException) as exc:
                LOGGER.error("Outpost alert check failed: %s", exc)
        if now.weekday() == 0 and now.hour == 0:
            period = now.strftime("%G-W%V")
            if not self.database.get_snapshot(period):
                try:
                    await self.capture_alliance_snapshot(period)
                    self.database.mark_job_done(f"snapshot:{period}")
                except MightPulseError as exc:
                    LOGGER.error("Weekly snapshot failed: %s", exc)
        if now.day == 1 and now.hour == 0:
            period = now.strftime("%Y-%m")
            if not self.database.get_snapshot(period):
                try:
                    await self.capture_alliance_snapshot(period)
                    self.database.mark_job_done(f"snapshot:{period}")
                except MightPulseError as exc:
                    LOGGER.error("Monthly snapshot failed: %s", exc)
        if now.weekday() == 6 and now.hour == 23:
            period = now.strftime("%G-W%V")
            bootstrap_period = f"bootstrap:{period}"
            baseline_period = (
                bootstrap_period
                if self.database.get_snapshot(bootstrap_period)
                else (now - timedelta(days=7)).strftime("%G-W%V")
            )
            job_key = f"report:{period}"
            if not self.database.get_snapshot(period):
                try:
                    await self.capture_alliance_snapshot(period)
                except MightPulseError as exc:
                    LOGGER.error("Weekly period-end snapshot failed: %s", exc)
            if self.database.get_snapshot(period) and not self.database.job_done(job_key):
                try:
                    if await self.post_growth_report(period, baseline_period):
                        self.database.mark_job_done(job_key)
                except (MightPulseError, discord.HTTPException) as exc:
                    LOGGER.error("Weekly report failed: %s", exc)
        if now.day == calendar.monthrange(now.year, now.month)[1] and now.hour == 23:
            period = now.strftime("%Y-%m")
            bootstrap_period = f"bootstrap:{period}"
            baseline_period = (
                bootstrap_period
                if self.database.get_snapshot(bootstrap_period)
                else (now.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
            )
            job_key = f"report:{period}"
            if not self.database.get_snapshot(period):
                try:
                    await self.capture_alliance_snapshot(period)
                except MightPulseError as exc:
                    LOGGER.error("Monthly period-end snapshot failed: %s", exc)
            if self.database.get_snapshot(period) and not self.database.job_done(job_key):
                try:
                    if await self.post_growth_report(period, baseline_period):
                        self.database.mark_job_done(job_key)
                except (MightPulseError, discord.HTTPException) as exc:
                    LOGGER.error("Monthly report failed: %s", exc)
        if now.hour == self.settings.summary_hour:
            period = now.strftime("%Y-%m-%d")
            job_key = f"summary:{period}"
            if not self.database.job_done(job_key):
                try:
                    if await self.post_alliance_summary():
                        self.database.mark_job_done(job_key)
                except (MightPulseError, discord.HTTPException) as exc:
                    LOGGER.error("Alliance summary failed: %s", exc)

    async def dispatch_event_reminders(self) -> int:
        due_events = self.database.get_due_events(datetime.now(UTC))
        sent = 0
        for event in due_events:
            channel = self.get_channel(event.channel_id)
            if channel is None:
                try:
                    channel = await self.fetch_channel(event.channel_id)
                except discord.HTTPException as exc:
                    LOGGER.error(
                        "Could not fetch channel for event reminder #%s: %s",
                        event.event_id,
                        exc,
                    )
                    continue
            if not isinstance(channel, (discord.TextChannel, discord.Thread)):
                LOGGER.error(
                    "Event reminder #%s targets an unsupported channel type",
                    event.event_id,
                )
                continue
            guild = channel.guild
            role = guild.get_role(event.role_id)
            if role is None:
                LOGGER.error(
                    "Could not send event reminder #%s: role %s no longer exists",
                    event.event_id,
                    event.role_id,
                )
                continue
            starts_at = datetime.fromisoformat(event.event_at)
            try:
                await channel.send(
                    f"{role.mention} Reminder: **{event.title}** starts "
                    f"{discord_timestamp(starts_at)}.",
                    allowed_mentions=discord.AllowedMentions(
                        everyone=False,
                        users=False,
                        roles=[role],
                        replied_user=False,
                    ),
                )
            except discord.HTTPException as exc:
                LOGGER.error("Could not send event reminder #%s: %s", event.event_id, exc)
                continue
            if self.database.mark_event_sent(event.event_id):
                sent += 1
        return sent

    @scheduler.before_loop
    async def before_scheduler(self) -> None:
        await self.wait_until_ready()


def run() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = Settings()
    bot = KingshotBot(settings)
    try:
        asyncio.run(bot.start(settings.discord_token))
    finally:
        asyncio.run(bot.close())
