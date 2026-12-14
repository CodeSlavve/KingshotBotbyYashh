from kingshot_bot.database import Database


def test_snapshot_round_trip_and_summary(tmp_path):
    database = Database(tmp_path / "bot.db")

    database.save_snapshot("2026-W49", 1000, {123: {"power": 50}})

    snapshot = database.get_snapshot("2026-W49")
    summaries = database.list_snapshot_summaries()

    assert snapshot is not None
    assert snapshot.members[123]["power"] == 50
    assert len(summaries) == 1
    assert summaries[0].period == "2026-W49"
    assert summaries[0].alliance_power == 1000
    assert summaries[0].member_count == 1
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
