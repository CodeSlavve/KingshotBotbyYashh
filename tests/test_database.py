from kingshot_bot.database import Database


def test_member_link_and_snapshot_round_trip(tmp_path):
    database = Database(tmp_path / "bot.db")

    database.link_member(10, 123, 456)
    database.save_snapshot("2026-W49", 1000, {123: {"power": 50}})

    link = database.get_link(10)
    snapshot = database.get_snapshot("2026-W49")

    assert link is not None
    assert link.governor_id == 123
    assert snapshot is not None
    assert snapshot.members[123]["power"] == 50

    assert database.unlink_member(10)
    assert database.get_link(10) is None
    database.close()
