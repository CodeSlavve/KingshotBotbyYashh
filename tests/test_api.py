import asyncio
import time
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx
import pytest

from kingshot_bot.api import MightPulseClient, MightPulseError, retry_delay


def test_retry_delay_accepts_seconds():
    assert retry_delay("2.5") == 2.5


def test_retry_delay_accepts_http_date():
    retry_at = datetime.now(UTC) + timedelta(seconds=30)

    delay = retry_delay(format_datetime(retry_at, usegmt=True))

    assert 28 <= delay <= 30


def test_retry_delay_falls_back_for_invalid_value():
    assert retry_delay("invalid") == 1.0


def test_rate_limit_error_preserves_retry_time():
    error = MightPulseError("Quota exhausted", 429, "rate_limited", 60)

    assert error.retry_after == 60


def test_rate_limit_response_fails_without_waiting(monkeypatch):
    class FakeResponse:
        status_code = 429
        headers = httpx.Headers({"Retry-After": "3600"})

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def get(self, *_args, **_kwargs):
            return FakeResponse()

    monkeypatch.setattr(
        "kingshot_bot.api.httpx.AsyncClient",
        lambda **_kwargs: FakeClient(),
    )
    client = MightPulseClient("test-key")
    started = time.monotonic()

    with pytest.raises(MightPulseError) as error:
        asyncio.run(client.get("/usage"))

    assert error.value.status_code == 429
    assert error.value.retry_after == 3600
    assert time.monotonic() - started < 1
