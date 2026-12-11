from collections.abc import Callable
from typing import Any

import discord


class PagedRowsView(discord.ui.View):
    def __init__(
        self,
        rows: list[dict[str, Any]],
        render: Callable[[list[dict[str, Any]], int, int], discord.Embed],
        *,
        page_size: int = 25,
        timeout: float = 180,
    ):
        super().__init__(timeout=timeout)
        self.rows = rows
        self.render = render
        self.page_size = page_size
        self.page = 0
        self._update_buttons()

    def _update_buttons(self) -> None:
        page_count = max(1, (len(self.rows) + self.page_size - 1) // self.page_size)
        self.previous.disabled = self.page == 0
        self.next.disabled = self.page >= page_count - 1

    async def _show_page(self, interaction: discord.Interaction) -> None:
        self._update_buttons()
        await interaction.response.edit_message(
            embed=self.render(self.rows, self.page, self.page_size),
            view=self,
        )

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary)
    async def previous(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.page = max(0, self.page - 1)
        await self._show_page(interaction)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.primary)
    async def next(self, interaction: discord.Interaction, button: discord.ui.Button):
        page_count = max(1, (len(self.rows) + self.page_size - 1) // self.page_size)
        self.page = min(page_count - 1, self.page + 1)
        await self._show_page(interaction)
