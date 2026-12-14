import inspect

import discord


def test_defer_uses_supported_discord_keyword():
    parameters = inspect.signature(discord.InteractionResponse.defer).parameters

    assert "thinking" in parameters
    assert "thought" not in parameters


def test_removed_commands_are_not_registered():
    source = inspect.getsource(__import__("kingshot_bot.bot", fromlist=["KingshotBot"]))

    assert 'name="link"' not in source
    assert 'name="unlink"' not in source
    assert "check_outpost_alerts" not in source
    assert "outpost_alert(" not in source


def test_player_command_includes_coordinates():
    source = inspect.getsource(__import__("kingshot_bot.bot", fromlist=["KingshotBot"]))

    assert 'name="Coordinates"' in source
