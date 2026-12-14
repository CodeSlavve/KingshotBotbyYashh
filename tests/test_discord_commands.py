from kingshot_bot.bot import KingshotBot
from kingshot_bot.config import Settings


def test_bot_registers_expected_commands(tmp_path):
    settings = Settings(
        _env_file=None,
        discord_token="test-token",
        mightpulse_api_key="test-key",
        kingdom_id=1,
        alliance_tag="ABC",
        report_channel_id=2,
        database_path=tmp_path / "bot.db",
    )
    bot = KingshotBot(settings)

    try:
        command_names = {command.name for command in bot.tree.get_commands()}
    finally:
        bot.database.close()

    assert {
        "help",
        "player",
        "alliance",
        "members",
        "rankings",
        "outposts",
        "growth",
        "usage",
    } <= command_names
    assert not {"snapshots", "link", "unlink"} & command_names
