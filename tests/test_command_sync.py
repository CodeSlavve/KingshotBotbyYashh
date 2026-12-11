from pathlib import Path


def test_command_sync_supports_development_guild():
    source = Path("src/kingshot_bot/bot.py").read_text(encoding="utf-8")

    assert "copy_global_to" in source
    assert "tree.sync(guild=guild)" in source
    assert "self.tree.clear_commands(guild=None)" in source
    assert "await self.tree.clear_commands(guild=None)" not in source
