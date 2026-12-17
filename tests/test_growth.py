from datetime import UTC, datetime

from kingshot_bot.growth import (
    csv_members,
    normalize_roster,
    power_delta,
    previous_snapshot_key,
    snapshot_key,
    validate_complete_roster,
    validate_recent_roster,
)


def test_period_snapshot_keys():
    now = datetime(2026, 12, 17, 12, tzinfo=UTC)

    assert snapshot_key("daily", now) == "2026-12-16"
    assert snapshot_key("weekly", now) == "2026-W50"
    assert snapshot_key("monthly", now) == "2026-11"


def test_previous_snapshot_keys():
    assert previous_snapshot_key("daily", "2026-12-17") == "2026-12-16"
    assert previous_snapshot_key("weekly", "2026-W51") == "2026-W50"
    assert previous_snapshot_key("monthly", "2026-12") == "2026-11"


def test_roster_normalization_and_power_delta():
    payload = {
        "alliance": {"count": 2},
        "members": [
            {"governor_id": 10, "nick_name": "A", "power": 150, "town_center_level": 30},
            {"governor_id": 20, "nick_name": "B", "power": 90, "town_center_level": 20},
        ],
    }
    members, count = normalize_roster(payload)
    validate_complete_roster(members, count)
    result = power_delta(
        members,
        {
            10: {"power": 100},
            20: {"power": 120},
        },
    )

    assert [row["delta"] for row in result["matched"]] == [50, -30]
    assert result["only_current"] == []
    assert result["only_baseline"] == []


def test_csv_members_preserves_unknown_values():
    members = csv_members([
        {
            "governor_id": "10",
            "name": "A",
            "power": "150",
            "town_center_level": "",
            "kills": "",
            "alliance_rank": "",
        }
    ])

    assert members[10]["power"] == 150
    assert members[10]["town_center_level"] is None
    assert members[10]["kills"] is None


def test_recent_roster_validation():
    validate_recent_roster({"fresh": True, "age_seconds": 600})
    try:
        validate_recent_roster({"fresh": True, "age_seconds": 601})
    except ValueError:
        pass
    else:
        raise AssertionError("Expected stale roster to be rejected")
