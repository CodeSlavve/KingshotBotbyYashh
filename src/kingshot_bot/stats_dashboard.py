from __future__ import annotations

from typing import Any

import discord


PAGE_SIZE = 8
TABS = ("overview", "power", "relative", "town_center", "roster")


def format_number(value: int) -> str:
    return f"{value:,}"


def build_stats_report(
    period: str,
    key: str,
    current: dict[int, dict[str, Any]],
    baseline: dict[int, dict[str, Any]],
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    matched = []
    for governor_id in sorted(current.keys() & baseline.keys()):
        before = baseline[governor_id]
        after = current[governor_id]
        before_power = before.get("power")
        after_power = after.get("power")
        power_delta = (
            after_power - before_power
            if isinstance(before_power, int) and isinstance(after_power, int)
            else None
        )
        relative = (
            power_delta / before_power * 100
            if power_delta is not None and before_power
            else None
        )
        matched.append({
            "governor_id": governor_id,
            "name": after.get("name") or str(governor_id),
            "before_power": before_power,
            "after_power": after_power,
            "power_delta": power_delta,
            "relative": relative,
            "before_tc": before.get("town_center_level"),
            "after_tc": after.get("town_center_level"),
        })
    return {
        "period": period,
        "key": key,
        "current": current,
        "baseline": baseline,
        "matched": matched,
        "only_current": sorted(current.keys() - baseline.keys()),
        "only_baseline": sorted(baseline.keys() - current.keys()),
        "fresh": (payload or {}).get("fresh", "unknown"),
        "age_seconds": (payload or {}).get("age_seconds", "unknown"),
    }


def freshness_text(report: dict[str, Any]) -> str:
    fresh = report.get("fresh", "unknown")
    age = report.get("age_seconds", "unknown")
    age_text = f"{age}s" if isinstance(age, (int, float)) and not isinstance(age, bool) else str(age)
    return f"Fresh: {fresh} · Age: {age_text}"


def _roster_power(members: dict[int, dict[str, Any]]) -> int:
    return sum(
        member.get("power")
        for member in members.values()
        if isinstance(member.get("power"), int)
    )


def _overview(report: dict[str, Any]) -> list[tuple[str, str, bool]]:
    baseline_power = _roster_power(report["baseline"])
    current_power = _roster_power(report["current"])
    matched_delta = sum(
        row["power_delta"]
        for row in report["matched"]
        if isinstance(row["power_delta"], int)
    )
    tc_upgrades = sum(
        1
        for row in report["matched"]
        if isinstance(row["before_tc"], int)
        and isinstance(row["after_tc"], int)
        and row["after_tc"] > row["before_tc"]
    )
    return [
        (
            "Alliance roster power",
            f"{format_number(baseline_power)} → {format_number(current_power)} "
            f"({current_power - baseline_power:+,})",
            False,
        ),
        ("Matched power change", f"{matched_delta:+,}", True),
        ("Members", f"{len(report['baseline'])} → {len(report['current'])}", True),
        ("Town Center upgrades", str(tc_upgrades), True),
    ]


def _ranked_rows(report: dict[str, Any], tab: str) -> list[tuple[str, int]]:
    if tab == "relative":
        rows = [row for row in report["matched"] if isinstance(row["relative"], float)]
        rows.sort(key=lambda row: (-row["relative"], row["governor_id"]))
        return [(f"{row['name']} — {row['relative']:+.2f}% ", row["governor_id"]) for row in rows]
    rows = [row for row in report["matched"] if isinstance(row["power_delta"], int)]
    rows.sort(key=lambda row: (-row["power_delta"], row["governor_id"]))
    if tab == "town_center":
        rows = [
            row for row in rows
            if isinstance(row["before_tc"], int) and isinstance(row["after_tc"], int)
        ]
        rows.sort(
            key=lambda row: (
                -(row["after_tc"] - row["before_tc"]),
                -row["power_delta"] if isinstance(row["power_delta"], int) else 0,
                row["governor_id"],
            )
        )
        return [
            (
                f"{row['name']} — TC {row['before_tc']} → {row['after_tc']} "
                f"({row['after_tc'] - row['before_tc']:+})",
                row["governor_id"],
            )
            for row in rows
        ]
    return [(f"{row['name']} — {row['power_delta']:+,}", row["governor_id"]) for row in rows]


def _roster_rows(report: dict[str, Any]) -> list[tuple[str, int]]:
    rows = [
        (f"Live only — {report['current'][governor_id].get('name') or governor_id}", governor_id)
        for governor_id in report["only_current"]
    ]
    rows.extend(
        (f"Snapshot only — {report['baseline'][governor_id].get('name') or governor_id}", governor_id)
        for governor_id in report["only_baseline"]
    )
    return rows


class StatsDashboard(discord.ui.View):
    def __init__(self, report: dict[str, Any]):
        super().__init__(timeout=900)
        self.report = report
        self.tab = "overview"
        self.page = 0

    def _page_count(self, rows: list[Any]) -> int:
        return max(1, (len(rows) + PAGE_SIZE - 1) // PAGE_SIZE)

    def _rows(self) -> list[tuple[str, int]]:
        if self.tab in ("power", "relative", "town_center"):
            return _ranked_rows(self.report, self.tab)
        if self.tab == "roster":
            return _roster_rows(self.report)
        return []

    def build_embed(self) -> discord.Embed:
        period = self.report["period"].title()
        key = self.report["key"]
        metadata = freshness_text(self.report)
        embed = discord.Embed(
            title=f"{period} stats",
            description=f"Snapshot {key} → live",
            color=discord.Color.gold(),
        )
        if self.tab == "overview":
            embed.description += "\nOverview"
            for name, value, inline in _overview(self.report):
                embed.add_field(name=name, value=value, inline=inline)
            embed.set_footer(text=metadata)
        else:
            rows = self._rows()
            page_count = self._page_count(rows)
            self.page = min(self.page, page_count - 1)
            start = self.page * PAGE_SIZE
            lines = [
                f"{index}. {text}"
                for index, (text, _governor_id) in enumerate(rows[start:start + PAGE_SIZE], start=start + 1)
            ]
            embed.add_field(
                name={
                    "power": "Absolute power gain",
                    "relative": "Relative growth",
                    "town_center": "Town Center changes",
                    "roster": "Roster differences",
                }[self.tab],
                value="\n".join(lines) or "No comparable records.",
                inline=False,
            )
            embed.set_footer(text=f"{metadata} · Page {self.page + 1}/{page_count}")
        return embed

    async def _update(self, interaction: discord.Interaction) -> None:
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Overview", style=discord.ButtonStyle.primary)
    async def overview(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.tab = "overview"
        self.page = 0
        await self._update(interaction)

    @discord.ui.button(label="Power", style=discord.ButtonStyle.secondary)
    async def power(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.tab = "power"
        self.page = 0
        await self._update(interaction)

    @discord.ui.button(label="Growth %", style=discord.ButtonStyle.secondary)
    async def relative(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.tab = "relative"
        self.page = 0
        await self._update(interaction)

    @discord.ui.button(label="Town Center", style=discord.ButtonStyle.secondary)
    async def town_center(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.tab = "town_center"
        self.page = 0
        await self._update(interaction)

    @discord.ui.button(label="Roster", style=discord.ButtonStyle.secondary)
    async def roster(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.tab = "roster"
        self.page = 0
        await self._update(interaction)

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary, row=1)
    async def previous(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.page = max(0, self.page - 1)
        await self._update(interaction)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.primary, row=1)
    async def next(self, interaction: discord.Interaction, button: discord.ui.Button):
        page_count = self._page_count(self._rows())
        self.page = min(page_count - 1, self.page + 1)
        await self._update(interaction)
