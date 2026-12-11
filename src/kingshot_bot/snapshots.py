from typing import Any


def normalize_kills(value: Any) -> int | None:
    if not isinstance(value, int) or value < 0 or value >= 1_000_000_000:
        return None
    return value


def normalize_alliance_payload(payload: dict[str, Any]) -> tuple[int | None, dict[int, dict[str, Any]]]:
    alliance = payload.get("alliance") or {}
    members = payload.get("members") or []
    normalized: dict[int, dict[str, Any]] = {}

    for member in members:
        profile = member.get("player") or {}
        ranks = member.get("ranks") or {}
        governor_id = member.get("governor_id") or profile.get("governor_id")
        if governor_id is None:
            continue
        normalized[int(governor_id)] = {
            "uid": member.get("uid") or profile.get("uid"),
            "nick_name": member.get("nick_name") or profile.get("nick_name"),
            "power": member.get("power", profile.get("power")),
            "kills": normalize_kills(member.get("kills", profile.get("kills"))),
            "town_center_level": member.get(
                "town_center_level", profile.get("town_center_level")
            ),
            "power_rank": ranks.get("power_rank"),
            "kills_rank": ranks.get("kills_rank"),
            "troops": member.get("troops"),
        }

    return alliance.get("power"), normalized
