import json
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


def growth_embed(title: str, description: str, report) -> discord.Embed:
    embed = discord.Embed(title=title, description=description, color=discord.Color.gold())
    embed.add_field(
        name="Alliance power",
        value=format_delta(report.alliance_power.delta),
        inline=True,
    )
    embed.add_field(
        name="Members",
        value=f"{format_delta(report.member_count.delta)} "
        f"(+{len(report.joined)} / -{len(report.departed)})",
        inline=True,
    )

    def ranked_lines(metric: str, limit: int = 5, *, ascending: bool = False) -> list[str]:
        ranked = [
            (delta.delta, governor_id)
            for governor_id, deltas in report.member_deltas.items()
            if (delta := next((item for item in deltas if item.name == metric), None))
            and delta.delta is not None
        ]
        ranked.sort(reverse=not ascending)
        return [
            f"Governor {governor_id}: {format_delta(value)}"
            for value, governor_id in ranked[:limit]
        ]

    for label, metric in (
        ("Top power gains", "power"),
        ("Top kill gains", "kills"),
        ("Town-center gains", "town_center_level"),
    ):
        lines = ranked_lines(metric)
        if lines:
            embed.add_field(name=label, value="\n".join(lines), inline=True)

    rank_lines = ranked_lines("power_rank", ascending=True)
    if rank_lines:
        embed.add_field(
            name="Power-rank improvements",
            value="\n".join(rank_lines),
            inline=True,
        )
    if report.joined:
        embed.add_field(
            name="Joined",
            value=", ".join(str(governor_id) for governor_id in report.joined[:10]),
            inline=False,
        )
    if report.departed:
        embed.add_field(
            name="Departed",
            value=", ".join(str(governor_id) for governor_id in report.departed[:10]),
            inline=False,
        )
    return embed


def snapshot_member_rows(
    members: dict[int, dict[str, Any]],
) -> list[dict[str, str]]:
    rows = []
    for governor_id, member in sorted(members.items()):
        data = json.dumps(member, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        chunks = [data[index : index + 900] for index in range(0, len(data), 900)] or ["{}"]
        name = member.get("nick_name") or f"Governor {governor_id}"
        for index, chunk in enumerate(chunks, start=1):
            part = f" (part {index}/{len(chunks)})" if len(chunks) > 1 else ""
            rows.append(
                {
                    "name": f"{name} · {governor_id}{part}",
                    "data": f"```json\n{chunk}\n```",
                }
            )
    return rows


def snapshot_members_embed(
    period: str,
    captured_at: str,
    alliance_power: int | None,
    member_count: int,
    rows: list[dict[str, Any]],
    page: int,
    page_size: int,
) -> discord.Embed:
    start = page * page_size
    embed = discord.Embed(
        title=f"Snapshot data: {period}",
        description=(
            f"Captured: {captured_at}\n"
            f"Alliance power: {format_number(alliance_power)} · "
            f"Members: {format_number(member_count)}\n"
            "Member fields show the saved data as JSON."
        ),
        color=discord.Color.blurple(),
    )
    for row in rows[start : start + page_size]:
        embed.add_field(name=row["name"][:256], value=row["data"], inline=False)
    embed.set_footer(text=f"Page {page + 1}/{page_count(len(rows), page_size)}")
    return embed
