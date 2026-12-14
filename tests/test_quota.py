import asyncio
from types import SimpleNamespace

from kingshot_bot.api import MightPulseError
from kingshot_bot.commands.quota import quota_limited_request


class FakeFollowup:
    def __init__(self):
        self.messages = []

    async def send(self, message, **kwargs):
        self.messages.append((message, kwargs))


def make_bot(remaining, limit=5000, usage_error=None):
    async def usage():
        if usage_error is not None:
            raise usage_error
        return {"daily": {"limit": limit, "remaining": remaining}}

    api = SimpleNamespace(usage=usage)
    return SimpleNamespace(api=api, user_api_lock=asyncio.Lock())


def test_quota_guard_allows_requests_above_reserved_amount():
    interaction = SimpleNamespace(followup=FakeFollowup())
    requested = []

    async def request():
        requested.append(True)
        return {"ok": True}

    result = asyncio.run(
        quota_limited_request(make_bot(remaining=101), interaction, request)
    )

    assert result == {"ok": True}
    assert requested == [True]
    assert interaction.followup.messages == []


def test_quota_guard_blocks_at_reserved_amount_without_revealing_threshold():
    interaction = SimpleNamespace(followup=FakeFollowup())
    requested = []

    async def request():
        requested.append(True)
        return {"ok": True}

    result = asyncio.run(
        quota_limited_request(make_bot(remaining=100), interaction, request)
    )

    message, kwargs = interaction.followup.messages[0]
    assert result is None
    assert requested == []
    assert kwargs == {"ephemeral": True}
    assert "00:00 UTC" in message
    assert "4900" not in message


def test_quota_guard_fails_closed_when_usage_is_unavailable():
    interaction = SimpleNamespace(followup=FakeFollowup())
    requested = []

    async def request():
        requested.append(True)
        return {"ok": True}

    result = asyncio.run(
        quota_limited_request(
            make_bot(
                remaining=5000,
                usage_error=MightPulseError("usage unavailable"),
            ),
            interaction,
            request,
        )
    )

    assert result is None
    assert requested == []
    assert "Could not verify" in interaction.followup.messages[0][0]
