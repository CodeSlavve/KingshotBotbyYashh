from typing import Any


def rank_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows = payload.get("rows")
    if isinstance(rows, list):
        return rows
    for board in payload.get("boards") or []:
        if isinstance(board, dict) and isinstance(board.get("rows"), list):
            return board["rows"]
    return []


def event_score_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for board in payload.get("boards") or []:
        if not isinstance(board, dict):
            continue
        board_name = board.get("name") or board.get("key") or "Event"
        for row in board.get("rows") or []:
            if isinstance(row, dict):
                rows.append({**row, "_board": board_name})
    return rows


def outpost_owner_id(outpost: dict[str, Any]) -> int | None:
    owner = outpost.get("owner") or {}
    aid = owner.get("aid")
    return int(aid) if isinstance(aid, (int, float)) else None


def outpost_alert(
    outpost: dict[str, Any],
    previous: dict[str, Any] | None,
    alliance_aid: int | None,
) -> str | None:
    outpost_id = outpost.get("outpost_id")
    name = outpost.get("name") or f"Outpost {outpost_id}"
    state = outpost.get("state") or "unknown"
    owner_id = outpost_owner_id(outpost)
    previous_owner_id = outpost_owner_id(previous) if previous else None

    if previous and owner_id != previous_owner_id:
        old_owner = (previous.get("owner") or {}).get("abbr") or "unoccupied"
        new_owner = (outpost.get("owner") or {}).get("abbr") or "unoccupied"
        if alliance_aid is not None and owner_id != alliance_aid and previous_owner_id != alliance_aid:
            return None
        if alliance_aid is not None and owner_id == alliance_aid:
            return f"**{name} captured by your alliance**\n{old_owner} → {new_owner}"
        if alliance_aid is not None and previous_owner_id == alliance_aid:
            return f"**{name} lost by your alliance**\n{old_owner} → {new_owner}"
        return f"**{name} ownership changed**\n{old_owner} → {new_owner}"

    if state == "vulnerable" and (previous or {}).get("state") != "vulnerable":
        if alliance_aid is not None:
            if owner_id == alliance_aid:
                return f"**Your alliance's {name} is now vulnerable**"
            return None
        return f"**{name} is now vulnerable**"
    return None
