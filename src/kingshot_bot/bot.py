import asyncio
import logging
from zoneinfo import ZoneInfo

import discord
from discord import app_commands

from .api import MightPulseClient
from .commands import (
    register_blacklist_commands,
    register_general_commands,
    register_growth_commands,
    register_kingdom_commands,
)
from .config import Settings
from .github_data import GitHubDataStore
from .jobs import ScheduledJobs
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
        self.user_api_lock = asyncio.Lock()
        self.blacklist_lock = asyncio.Lock()
        self.timezone = ZoneInfo(settings.timezone)
        if (
            settings.data_repo_owner
            and settings.data_repo_name
            and settings.data_repo_token
        ):
            self.data_store = GitHubDataStore(
                settings.data_repo_owner,
                settings.data_repo_name,
                settings.data_repo_token,
                settings.data_repo_branch,
            )
        else:
            self.data_store = None
        self.jobs = ScheduledJobs(self)
        self.web_runner = None
        self.web_site = None
        register_blacklist_commands(self)
        register_general_commands(self)
        register_growth_commands(self)
        register_kingdom_commands(self)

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
        self.jobs.scheduler.start()

    async def close(self) -> None:
        self.jobs.scheduler.cancel()
        if self.web_runner is not None:
            await self.web_runner.cleanup()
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


def run() -> None:
    logging.basicConfig(level=logging.INFO)

    async def run_bot() -> None:
        settings = Settings()
        bot = KingshotBot(settings)
        try:
            await bot.start(settings.discord_token)
        finally:
            await bot.close()

    asyncio.run(run_bot())
