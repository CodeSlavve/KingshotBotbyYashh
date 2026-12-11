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


def test_bootstrap_snapshot_periods_are_distinct(tmp_path):
    database = Database(tmp_path / "bot.db")
    database.save_snapshot("2026-W50", 100, {})
    database.save_snapshot("2026-12", 100, {})

    assert database.get_snapshot("2026-W50") is not None
    assert database.get_snapshot("2026-12") is not None
    database.close()


def test_pruning_keeps_bootstrap_snapshots(tmp_path):
    database = Database(tmp_path / "bot.db")
    database.save_snapshot("bootstrap:2026-W50", 100, {})
    database.save_snapshot("bootstrap:2026-12", 100, {})
    database.save_snapshot("2026-W50", 100, {})

    database.prune_snapshots(
        {
            "bootstrap:2026-W50",
            "bootstrap:2026-12",
            "2026-W50",
        }
    )

    assert database.get_snapshot("bootstrap:2026-W50") is not None
    assert database.get_snapshot("bootstrap:2026-12") is not None
    database.close()
