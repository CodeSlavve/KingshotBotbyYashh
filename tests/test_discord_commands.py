import inspect

import discord


def test_defer_uses_supported_discord_keyword():
    parameters = inspect.signature(discord.InteractionResponse.defer).parameters

    assert "thinking" in parameters
    assert "thought" not in parameters


def test_link_uses_ephemeral_defer():
    source = inspect.getsource(__import__("kingshot_bot.bot", fromlist=["KingshotBot"]))

    assert "await interaction.response.defer(thinking=True, ephemeral=True)" in source


def test_player_command_includes_coordinates():
    source = inspect.getsource(__import__("kingshot_bot.bot", fromlist=["KingshotBot"]))

    assert 'name="Coordinates"' in source


def test_event_reminder_commands_are_registered_and_role_mentions_are_restricted():
    source = inspect.getsource(__import__("kingshot_bot.bot", fromlist=["KingshotBot"]))

    assert 'name="event-add"' in source
    assert 'name="events"' in source
    assert 'name="event-cancel"' in source
    assert "roles=[role]" in source
