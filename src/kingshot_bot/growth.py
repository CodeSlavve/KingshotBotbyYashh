from dataclasses import dataclass
from typing import Any

from .database import Snapshot


@dataclass(frozen=True)
class MetricDelta:
    name: str
    before: Any
    after: Any
    delta: Any


@dataclass(frozen=True)
class GrowthReport:
    period: str
    baseline_period: str
    alliance_power: MetricDelta
    member_count: MetricDelta
    joined: tuple[int, ...]
    departed: tuple[int, ...]
    member_deltas: dict[int, list[MetricDelta]]


def numeric_delta(name: str, before: Any, after: Any) -> MetricDelta:
    if before is None or after is None:
        delta = None
    else:
        delta = after - before
    return MetricDelta(name, before, after, delta)


def build_growth_report(
    period: str,
    baseline: Snapshot,
    current: Snapshot,
) -> GrowthReport:
    baseline_ids = set(baseline.members)
    current_ids = set(current.members)
    member_deltas: dict[int, list[MetricDelta]] = {}

    for governor_id in sorted(baseline_ids & current_ids):
        before = baseline.members[governor_id]
        after = current.members[governor_id]
        member_deltas[governor_id] = [
            numeric_delta("power", before.get("power"), after.get("power")),
            numeric_delta("kills", before.get("kills"), after.get("kills")),
            numeric_delta(
                "town_center_level",
                before.get("town_center_level"),
                after.get("town_center_level"),
            ),
            numeric_delta("power_rank", before.get("power_rank"), after.get("power_rank")),
        ]

    return GrowthReport(
        period=period,
        baseline_period=baseline.period,
        alliance_power=numeric_delta(
            "alliance_power", baseline.alliance_power, current.alliance_power
        ),
        member_count=numeric_delta("member_count", baseline.member_count, current.member_count),
        joined=tuple(sorted(current_ids - baseline_ids)),
        departed=tuple(sorted(baseline_ids - current_ids)),
        member_deltas=member_deltas,
    )
