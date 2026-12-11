from pathlib import Path


def test_help_lists_every_public_command():
    source = Path("src/kingshot_bot/bot.py").read_text(encoding="utf-8")

    commands = (
        "player",
        "alliance",
        "alliance-other",
        "members",
        "members-other",
        "rankings",
        "event-scores",
        "outposts",
        "link",
        "unlink",
        "growth",
        "growth-leaderboard",
        "usage",
    )

    for command in commands:
        assert f"`/{command}" in source
