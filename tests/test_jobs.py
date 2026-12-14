from kingshot_bot.jobs import ScheduledJobs


class FakeDatabase:
    def __init__(self, periods: list[str]):
        self.periods = periods
        self.kept_periods = None

    def list_snapshot_periods(self) -> list[str]:
        return self.periods

    def prune_snapshots(self, keep_periods: set[str]) -> None:
        self.kept_periods = keep_periods


class FakeBot:
    def __init__(self, database: FakeDatabase):
        self.database = database


def test_snapshot_pruning_keeps_recent_periods_and_current_bootstraps():
    periods = [f"2026-W{week:02d}" for week in range(1, 11)]
    periods.extend(f"2026-{month:02d}" for month in range(1, 4))
    periods.extend(
        [
            "bootstrap:2026-W09",
            "bootstrap:2026-W10",
            "bootstrap:2026-02",
            "bootstrap:2026-03",
        ]
    )
    database = FakeDatabase(periods)

    ScheduledJobs(FakeBot(database))._prune_snapshots()

    assert database.kept_periods == {
        *(f"2026-W{week:02d}" for week in range(3, 11)),
        "2026-02",
        "2026-03",
        "bootstrap:2026-W10",
        "bootstrap:2026-03",
    }
