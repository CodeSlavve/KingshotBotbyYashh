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
