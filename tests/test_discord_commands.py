from kingshot_bot.bot import KingshotBot
from kingshot_bot.config import Settings


def test_bot_registers_expected_commands():
    settings = Settings(
        _env_file=None,
        discord_token="test-token",
        mightpulse_api_key="test-key",
        kingdom_id=1,
        alliance_tag="ABC",
        report_channel_id=2,
    )
    bot = KingshotBot(settings)
    command_names = {command.name for command in bot.tree.get_commands()}

    assert {
        "help",
        "blacklist",
        "player",
        "alliance",
        "members",
        "rankings",
        "outposts",
        "growth",
        "growth-member",
        "stats",
        "usage",
    } <= command_names
    assert not {"snapshots", "link", "unlink", "growth-leaderboard"} & command_names
