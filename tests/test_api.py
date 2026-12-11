from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

from kingshot_bot.api import retry_delay


def test_retry_delay_accepts_seconds():
    assert retry_delay("2.5") == 2.5


def test_retry_delay_accepts_http_date():
    retry_at = datetime.now(UTC) + timedelta(seconds=30)

    delay = retry_delay(format_datetime(retry_at, usegmt=True))

    assert 28 <= delay <= 30


def test_retry_delay_falls_back_for_invalid_value():
    assert retry_delay("invalid") == 1.0
