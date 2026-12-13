from datetime import UTC
from zoneinfo import ZoneInfo

import pytest

from kingshot_bot.events import parse_event_time


def test_parse_event_time_uses_configured_timezone():
    event_time = parse_event_time(
        "2026-12-14 12:30",
        ZoneInfo("Asia/Kolkata"),
    )

    assert event_time.isoformat() == "2026-12-14T12:30:00+05:30"
    assert event_time.astimezone(UTC).isoformat() == "2026-12-14T07:00:00+00:00"


@pytest.mark.parametrize(
    "value",
    ["2026-2-14 12:30", "14-12-2026 12:30", "2026-12-14T12:30"],
)
def test_parse_event_time_rejects_noncanonical_formats(value):
    with pytest.raises(ValueError, match="YYYY-MM-DD HH:MM"):
        parse_event_time(value, ZoneInfo("UTC"))


def test_parse_event_time_rejects_nonexistent_daylight_saving_time():
    with pytest.raises(ValueError, match="daylight-saving"):
        parse_event_time(
            "2026-03-08 02:30",
            ZoneInfo("America/New_York"),
        )
