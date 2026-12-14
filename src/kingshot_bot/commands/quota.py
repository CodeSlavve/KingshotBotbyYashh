from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

import discord

from ..api import MightPulseError

if TYPE_CHECKING:
    from ..bot import KingshotBot


DAILY_AUTOMATION_RESERVE = 100


async def quota_limited_request(
    bot: KingshotBot,
    interaction: discord.Interaction,
    request: Callable[[], Awaitable[dict[str, Any]]],
) -> dict[str, Any] | None:
    async with bot.user_api_lock:
        try:
            usage = await bot.api.usage()
        except MightPulseError:
            await interaction.followup.send(
                "Could not verify daily API availability. Please try again later.",
                ephemeral=True,
            )
            return None

        daily = usage.get("daily")
        limit = daily.get("limit") if isinstance(daily, dict) else None
        remaining = daily.get("remaining") if isinstance(daily, dict) else None
        if (
            type(limit) is not int
            or type(remaining) is not int
            or limit <= 0
            or remaining < 0
            or remaining > limit
        ):
            await interaction.followup.send(
                "Could not verify daily API availability. Please try again later.",
                ephemeral=True,
            )
            return None

        if remaining <= min(DAILY_AUTOMATION_RESERVE, limit):
            await interaction.followup.send(
                "The daily quota for user requests has been reached. "
                "Try again after 00:00 UTC, when it resets. "
                "Quota is reserved for scheduled snapshots and reports.",
                ephemeral=True,
            )
            return None

        return await request()
