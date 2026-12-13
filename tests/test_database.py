from datetime import UTC, datetime, timedelta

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


def test_scheduled_event_persists_and_can_be_cancelled(tmp_path):
    database_path = tmp_path / "bot.db"
    database = Database(database_path)
    event_at = datetime(2026, 12, 14, 12, tzinfo=UTC)
    remind_at = event_at - timedelta(minutes=5)
    event_id = database.schedule_event(
        1, 2, 3, "Alliance rally", event_at, remind_at
    )
    database.close()

    database = Database(database_path)
    pending = database.list_pending_events(1)

    assert len(pending) == 1
    assert pending[0].event_id == event_id
    assert pending[0].title == "Alliance rally"
    assert database.get_due_events(remind_at) == [pending[0]]
    assert database.cancel_event(1, event_id)
    assert database.list_pending_events(1) == []
    database.close()


def test_sent_event_is_not_listed_or_dispatched_again(tmp_path):
    database = Database(tmp_path / "bot.db")
    event_at = datetime(2026, 12, 14, 12, tzinfo=UTC)
    event_id = database.schedule_event(
        1, 2, 3, "Alliance rally", event_at, event_at - timedelta(minutes=5)
    )

    assert database.mark_event_sent(event_id)
    assert not database.mark_event_sent(event_id)
    assert database.list_pending_events(1) == []
    assert database.get_due_events(event_at) == []
    database.close()
