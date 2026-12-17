from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any


PERIOD_KEYS = ("daily", "weekly", "monthly")


def normalize_roster(payload: dict[str, Any]) -> tuple[dict[int, dict[str, Any]], int | None]:
    alliance = payload.get("alliance") or {}
    rows = payload.get("members") or []
    members: dict[int, dict[str, Any]] = {}
    for row in rows:
        governor_id = row.get("governor_id")
        if governor_id is None:
            continue
        try:
            governor_id = int(governor_id)
        except (TypeError, ValueError):
            continue
        members[governor_id] = {
            "name": row.get("nick_name") or str(governor_id),
            "power": row.get("power"),
            "town_center_level": row.get("town_center_level"),
            "kills": row.get("kills"),
            "alliance_rank": row.get("alliance_rank"),
        }
    count = alliance.get("count")
    if not isinstance(count, int):
        count = None
    return members, count


def validate_complete_roster(
    members: dict[int, dict[str, Any]],
    expected_count: int | None,
) -> None:
    if expected_count is not None and len(members) != expected_count:
        raise ValueError(
            f"Roster was incomplete: received {len(members)}, expected {expected_count}"
        )
    if len(members) == 0:
        raise ValueError("Roster was empty")


def validate_recent_roster(payload: dict[str, Any], max_age_seconds: int = 600) -> None:
    fresh = payload.get("fresh")
    age = payload.get("age_seconds")
    if fresh is False:
        raise ValueError(
            f"MightPulse could not provide a roster newer than {max_age_seconds // 60} minutes"
        )
    if not isinstance(age, (int, float)) or isinstance(age, bool):
        raise ValueError("MightPulse did not provide roster freshness age")
    if age > max_age_seconds:
        raise ValueError(
            f"MightPulse roster is older than {max_age_seconds // 60} minutes"
        )


def snapshot_key(period: str, now: datetime) -> str:
    now = now.astimezone(UTC)
    if period == "daily":
        return (now - timedelta(days=1)).strftime("%Y-%m-%d")
    if period == "weekly":
        year, week, _ = (now - timedelta(days=7)).isocalendar()
        return f"{year}-W{week:02d}"
    if period == "monthly":
        previous = now.replace(day=1) - timedelta(days=1)
        return previous.strftime("%Y-%m")
    raise ValueError("Unknown period")


def scheduled_capture_key(period: str, now: datetime) -> str:
    now = now.astimezone(UTC)
    if period == "daily":
        return (now - timedelta(days=1)).strftime("%Y-%m-%d")
    if period == "weekly":
        year, week, _ = now.isocalendar()
        return f"{year}-W{week:02d}"
    if period == "monthly":
        return now.strftime("%Y-%m")
    raise ValueError("Unknown period")


def previous_snapshot_key(period: str, key: str) -> str:
    if period == "daily":
        day = datetime.strptime(key, "%Y-%m-%d").replace(tzinfo=UTC)
        return (day - timedelta(days=1)).strftime("%Y-%m-%d")
    if period == "weekly":
        year, week = (int(part) for part in key.split("-W"))
        day = datetime.fromisocalendar(year, week, 1)
        year, week, _ = (day - timedelta(days=7)).isocalendar()
        return f"{year}-W{week:02d}"
    if period == "monthly":
        day = datetime.strptime(key, "%Y-%m").replace(tzinfo=UTC)
        previous = (day.replace(day=1) - timedelta(days=1))
        return previous.strftime("%Y-%m")
    raise ValueError("Unknown period")


def csv_members(rows: list[dict[str, str]]) -> dict[int, dict[str, Any]]:
    members: dict[int, dict[str, Any]] = {}
    for row in rows:
        try:
            governor_id = int(row["governor_id"])
        except (KeyError, TypeError, ValueError):
            continue
        members[governor_id] = {
            "name": row.get("name") or str(governor_id),
            "power": int(row["power"]) if row.get("power") else None,
            "town_center_level": (
                int(row["town_center_level"]) if row.get("town_center_level") else None
            ),
            "kills": int(row["kills"]) if row.get("kills") else None,
            "alliance_rank": row.get("alliance_rank") or None,
        }
    return members


def power_delta(current: dict[int, dict[str, Any]], baseline: dict[int, dict[str, Any]]) -> dict:
    matched = []
    for governor_id in sorted(current.keys() & baseline.keys()):
        before = baseline[governor_id].get("power")
        after = current[governor_id].get("power")
        if isinstance(before, int) and isinstance(after, int):
            matched.append({
                "governor_id": governor_id,
                "name": current[governor_id].get("name"),
                "before": before,
                "after": after,
                "delta": after - before,
            })
    matched.sort(key=lambda row: (-row["delta"], row["governor_id"]))
    return {
        "matched": matched,
        "only_current": sorted(current.keys() - baseline.keys()),
        "only_baseline": sorted(baseline.keys() - current.keys()),
    }
