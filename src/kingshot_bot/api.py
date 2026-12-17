import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

import httpx


class MightPulseError(RuntimeError):
    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        code: str | None = None,
        retry_after: float | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.retry_after = retry_after


@dataclass(frozen=True)
class RateLimit:
    minute_limit: int | None
    minute_remaining: int | None
    minute_reset: int | None
    day_limit: int | None
    day_remaining: int | None
    day_reset: int | None


def retry_delay(value: str | None) -> float:
    if not value:
        return 1.0
    try:
        return max(0.0, float(value))
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=UTC)
            return max(0.0, (retry_at - datetime.now(UTC)).total_seconds())
        except (TypeError, ValueError):
            return 1.0


class MightPulseClient:
    BASE_URL = "https://api.mightpulse.com/v1"

    def __init__(self, api_key: str, timeout_seconds: float = 75):
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._timeout = httpx.Timeout(timeout_seconds)
        self.rate_limit: RateLimit | None = None

    async def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        for attempt in range(3):
            try:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    response = await client.get(
                        f"{self.BASE_URL}{path}",
                        params=params,
                        headers=self._headers,
                    )
            except httpx.TransportError as exc:
                if attempt == 2:
                    raise MightPulseError("MightPulse connection failed") from exc
                await asyncio.sleep(1 + attempt)
                continue

            self._read_rate_limit(response.headers)
            if response.status_code == 429:
                retry_after = retry_delay(response.headers.get("Retry-After"))
                retry_at = datetime.now(UTC).timestamp() + retry_after
                retry_time = datetime.fromtimestamp(retry_at, UTC).strftime("%H:%M UTC")
                raise MightPulseError(
                    f"MightPulse daily/minute quota is exhausted. Try again after {retry_time}.",
                    429,
                    "rate_limited",
                    retry_after,
                )
            if response.status_code >= 500:
                if attempt == 2:
                    raise MightPulseError("MightPulse is unavailable", response.status_code)
                await asyncio.sleep(1 + attempt)
                continue

            try:
                payload = response.json()
            except ValueError as exc:
                raise MightPulseError("MightPulse returned invalid JSON", response.status_code) from exc

            if response.status_code >= 400:
                code = payload.get("error") or payload.get("code")
                message = payload.get("message") or f"MightPulse request failed ({response.status_code})"
                raise MightPulseError(message, response.status_code, code)
            if not isinstance(payload, dict):
                raise MightPulseError("MightPulse returned an unexpected response")
            return payload

        raise AssertionError("unreachable")

    async def player(self, governor_id: int, include: str = "base,troops") -> dict[str, Any]:
        return await self.get(f"/players/{governor_id}", {"include": include})

    async def alliance(
        self,
        kingdom_id: int,
        alliance_tag: str,
        include: str = "info,members_base",
        wait: int = 30,
        max_age: int | None = None,
    ) -> dict[str, Any]:
        params = {"include": include, "wait": wait}
        if max_age is not None:
            params["max_age"] = max_age
        return await self.get(
            f"/alliances/{kingdom_id}/{alliance_tag}",
            params,
        )

    async def usage(self) -> dict[str, Any]:
        return await self.get("/usage")

    async def kingdom_ranks(
        self,
        kingdom_id: int,
        board: str,
        limit: int = 100,
    ) -> dict[str, Any]:
        return await self.get(
            f"/kingdoms/{kingdom_id}/ranks",
            {"board": board, "limit": limit},
        )

    async def event_scores(
        self,
        kingdom_id: int,
        event: str,
        date_key: str,
        board: str = "all",
    ) -> dict[str, Any]:
        return await self.get(
            f"/kingdoms/{kingdom_id}/event-scores/{event}/{date_key}",
            {"board": board},
        )

    async def outposts(
        self,
        kingdom_id: int,
        *,
        vulnerable: bool | None = None,
        level: int | None = None,
        alliance_id: int | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if vulnerable is not None:
            params["vulnerable"] = str(vulnerable).lower()
        if level is not None:
            params["level"] = level
        if alliance_id is not None:
            params["alliance_id"] = alliance_id
        return await self.get(f"/kingdoms/{kingdom_id}/outposts", params)

    def _read_rate_limit(self, headers: httpx.Headers) -> None:
        def number(name: str) -> int | None:
            value = headers.get(name)
            return int(value) if value is not None else None

        self.rate_limit = RateLimit(
            minute_limit=number("X-RateLimit-Limit-Minute"),
            minute_remaining=number("X-RateLimit-Remaining-Minute"),
            minute_reset=number("X-RateLimit-Reset-Minute"),
            day_limit=number("X-RateLimit-Limit-Day"),
            day_remaining=number("X-RateLimit-Remaining-Day"),
            day_reset=number("X-RateLimit-Reset-Day"),
        )
