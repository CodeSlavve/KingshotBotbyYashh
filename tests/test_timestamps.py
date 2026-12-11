from datetime import UTC, datetime

from kingshot_bot.formatting import discord_timestamp


def test_discord_timestamp_includes_local_and_utc_time():
    value = datetime(2026, 12, 11, 12, 30, tzinfo=UTC)

    timestamp = discord_timestamp(value)

    assert "<t:" in timestamp
    assert ":F>" in timestamp
    assert "(11 Dec 2026, 12:30 UTC)" in timestamp
