from typing import Any

import discord

from .formatting import format_delta, format_number, member_name


def page_count(row_count: int, page_size: int) -> int:
    return max(1, (row_count + page_size - 1) // page_size)


def members_embed(
    members: list[dict[str, Any]],
    sort: str,
    page: int,
    page_size: int = 25,
) -> discord.Embed:
    start = page * page_size
    def metric(member: dict[str, Any]) -> object:
        value = member.get(sort)
        if sort == "kills" and (
            not isinstance(value, int) or value < 0 or value >= 1_000_000_000
        ):
            return None
        return value

    metric_label = "kills" if sort == "kills" else "power"
    lines = [
        f"{index}. {member_name(member, member.get('governor_id', 0))} — "
        f"{format_number(metric(member))} {metric_label} · "
        f"TC {format_number(member.get('town_center_level'))}"
        for index, member in enumerate(members[start : start + page_size], start=start + 1)
    ]
    embed = discord.Embed(
        title=f"Alliance members by {sort.replace('_', ' ')}",
        description="\n".join(lines) or "No members found.",
        color=discord.Color.green(),
    )
    embed.set_footer(text=f"Page {page + 1}/{page_count(len(members), page_size)}")
    return embed


def ranking_embed(
    rows: list[dict[str, Any]],
    page: int,
    page_size: int,
    board: str,
    kingdom_id: int,
) -> discord.Embed:
    start = page * page_size
    lines = []
    for row in rows[start : start + page_size]:
        name = row.get("nick_name") or row.get("name") or row.get("abbr") or "Unknown"
        lines.append(f"{row.get('rank', '?')}. {name} — {format_number(row.get('score'))}")
    embed = discord.Embed(
        title=board.replace("_", " ").title(),
        description="\n".join(lines) or "No rankings found.",
        color=discord.Color.purple(),
    )
    embed.set_footer(
        text=f"Kingdom {kingdom_id} · Page {page + 1}/{page_count(len(rows), page_size)}"
    )
    return embed


def event_scores_embed(
    rows: list[dict[str, Any]],
    page: int,
    page_size: int,
    title: str,
    snapshot: dict[str, Any],
) -> discord.Embed:
    start = page * page_size
    lines = []
    for row in rows[start : start + page_size]:
        name = row.get("nick_name") or row.get("name") or "Unknown"
        lines.append(
            f"{row.get('rank', '?')}. {name} — "
            f"{format_number(row.get('score'))} ({row['_board']})"
        )
    embed = discord.Embed(
        title=title,
        description="\n".join(lines) or "No captured scores were returned.",
        color=discord.Color.orange(),
    )
    embed.set_footer(
        text=f"Captured: {snapshot.get('captured_at', 'unknown')} · "
        f"Final: {snapshot.get('is_final_result', 'unknown')} · "
        f"Page {page + 1}/{page_count(len(rows), page_size)}"
    )
    return embed


def outpost_state(outpost: dict[str, Any]) -> str:
    state = outpost.get("state") or "unknown"
    owner = outpost.get("owner") or {}
    owner_text = owner.get("abbr") or owner.get("name") or "unoccupied"
    return f"{outpost.get('name', 'Outpost')} · {state} · {owner_text}"


def outposts_embed(
    rows: list[dict[str, Any]],
    page: int,
    page_size: int,
    kingdom_id: int,
    total: int,
) -> discord.Embed:
    start = page * page_size
    lines = [outpost_state(row) for row in rows[start : start + page_size]]
    embed = discord.Embed(
        title=f"Kingdom {kingdom_id} outposts",
        description="\n".join(lines) or "No outposts matched the filters.",
        color=discord.Color.teal(),
    )
    embed.set_footer(
        text=f"Showing {len(lines)} on page · Total {total} · "
        f"Page {page + 1}/{page_count(len(rows), page_size)}"
    )
    return embed
