from datetime import datetime

from kingshot_bot.commands.growth import _comparison_periods
from kingshot_bot.database import Snapshot
from kingshot_bot.growth import build_growth_report


def test_comparison_periods_handle_year_boundaries():
    now = datetime(2026, 1, 2)

    assert _comparison_periods("weekly", now) == ("2026-W01", "2025-W52")
    assert _comparison_periods("monthly", now) == ("2026-01", "2025-12")


def test_growth_report_tracks_changes_and_members():
    baseline = Snapshot(
        period="2026-W48",
        captured_at="2026-11-30",
        alliance_power=100,
        member_count=2,
        members={
            1: {"power": 10, "kills": 5, "town_center_level": 20},
            2: {"power": 20, "kills": 8, "town_center_level": 21},
        },
    )
    current = Snapshot(
        period="2026-W49",
        captured_at="2026-12-07",
        alliance_power=130,
        member_count=2,
        members={
            1: {"power": 15, "kills": 9, "town_center_level": 21},
            3: {"power": 25, "kills": 12, "town_center_level": 22},
        },
    )

    report = build_growth_report("2026-W49", baseline, current)

    assert report.alliance_power.delta == 30
    assert report.member_count.delta == 0
    assert report.joined == (3,)
    assert report.departed == (2,)
    assert report.member_deltas[1][0].delta == 5


def test_growth_report_keeps_unknown_values_unknown():
    baseline = Snapshot("2026-11", "x", 100, 1, {1: {"power": None}})
    current = Snapshot("2026-12", "y", 110, 1, {1: {"power": 10}})

    report = build_growth_report("2026-12", baseline, current)

    assert report.member_deltas[1][0].delta is None
