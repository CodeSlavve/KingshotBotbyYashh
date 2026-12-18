from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

import discord
from discord import app_commands

from ..api import MightPulseError
from ..github_data import GitHubDataError
from ..views import PagedRowsView

if TYPE_CHECKING:
    from ..bot import KingshotBot


def register_blacklist_commands(bot: KingshotBot) -> None:
    @bot.tree.command(name="blacklist", description="List or manage the alliance blacklist")
    @app_commands.describe(
        action="Action to perform",
        governor_id="Governor ID to add or remove",
        reason="Optional reason for adding the governor",
    )
    @app_commands.choices(
        action=[
            app_commands.Choice(name="List", value="list"),
            app_commands.Choice(name="Add", value="add"),
            app_commands.Choice(name="Remove", value="remove"),
        ]
    )
    async def blacklist(
        interaction: discord.Interaction,
        action: str = "list",
        governor_id: int | None = None,
        reason: str | None = None,
    ):
        if action != "list" and not bot._admin_check(interaction):
            await interaction.response.send_message(
                "You need the configured admin role.",
                ephemeral=True,
            )
            return
        if bot.data_store is None:
            await interaction.response.send_message(
                "Blacklist storage is not configured.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(thinking=True, ephemeral=action == "list")

        async def read_entries() -> list[dict]:
            try:
                return await bot.data_store.read_blacklist()
            except GitHubDataError as exc:
                await interaction.followup.send(
                    f"Could not read blacklist: {exc}",
                    ephemeral=True,
                )
                raise

        async with bot.blacklist_lock:
            try:
                entries = await read_entries()
            except GitHubDataError:
                return

            if action == "list":
                pass
            elif action == "add":
                if governor_id is None:
                    await interaction.followup.send(
                        "A governor ID is required when adding to the blacklist.",
                        ephemeral=True,
                    )
                    return
                if governor_id <= 0:
                    await interaction.followup.send(
                        "Governor ID must be a positive number.",
                        ephemeral=True,
                    )
                    return
                if any(int(entry.get("governor_id", 0)) == governor_id for entry in entries):
                    await interaction.followup.send(
                        f"Governor {governor_id} is already in the blacklist.",
                        ephemeral=True,
                    )
                    return

                name = f"Governor {governor_id}"
                try:
                    payload = await bot.api.player(governor_id)
                    profile = payload.get("player") or {}
                    if isinstance(profile.get("nick_name"), str) and profile["nick_name"]:
                        name = profile["nick_name"]
                except MightPulseError:
                    pass

                entries.append({
                    "governor_id": governor_id,
                    "name": name,
                    "reason": (reason or "").strip() or None,
                    "added_at": datetime.now(UTC).isoformat(),
                    "added_by": str(interaction.user.id),
                })
                entries.sort(key=lambda entry: int(entry["governor_id"]))
                try:
                    await bot.data_store.write_blacklist(entries)
                except GitHubDataError as exc:
                    await interaction.followup.send(
                        f"Could not update blacklist: {exc}",
                        ephemeral=True,
                    )
                    return
                await interaction.followup.send(
                    f"Added governor {governor_id} ({name}) to the blacklist.",
                    ephemeral=True,
                )
                return
            elif action == "remove":
                if governor_id is None:
                    await interaction.followup.send(
                        "A governor ID is required when removing from the blacklist.",
                        ephemeral=True,
                    )
                    return
                remaining = [
                    entry
                    for entry in entries
                    if int(entry.get("governor_id", 0)) != governor_id
                ]
                if len(remaining) == len(entries):
                    await interaction.followup.send(
                        f"Governor {governor_id} is not in the blacklist.",
                        ephemeral=True,
                    )
                    return
                try:
                    await bot.data_store.write_blacklist(remaining)
                except GitHubDataError as exc:
                    await interaction.followup.send(
                        f"Could not update blacklist: {exc}",
                        ephemeral=True,
                    )
                    return
                await interaction.followup.send(
                    f"Removed governor {governor_id} from the blacklist.",
                    ephemeral=True,
                )
                return
            else:
                await interaction.followup.send("Unknown blacklist action.", ephemeral=True)
                return

        def blacklist_embed(items: list[dict], page: int, page_size: int) -> discord.Embed:
            start = page * page_size
            lines = []
            for entry in items[start:start + page_size]:
                governor_id = entry.get("governor_id")
                name = str(entry.get("name") or f"Governor {governor_id}")
                if len(name) > 40:
                    name = name[:37] + "..."
                lines.append(f"{governor_id} — {name}")
            page_count = max(1, (len(items) + page_size - 1) // page_size)
            embed = discord.Embed(
                title="Alliance blacklist",
                description="\n".join(lines) or "The blacklist is empty.",
                color=discord.Color.red(),
            )
            embed.set_footer(text=f"Page {page + 1}/{page_count}")
            return embed

        entries.sort(key=lambda entry: int(entry["governor_id"]))
        view = PagedRowsView(entries, blacklist_embed, page_size=10)
        await interaction.followup.send(
            embed=blacklist_embed(entries, 0, 10),
            view=view,
            ephemeral=True,
        )
