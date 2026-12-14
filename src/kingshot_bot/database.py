import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Snapshot:
    period: str
    captured_at: str
    alliance_power: int | None
    member_count: int
    members: dict[int, dict[str, Any]]


@dataclass(frozen=True)
class SnapshotSummary:
    period: str
    captured_at: str
    alliance_power: int | None
    member_count: int


class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._create_schema()

    def close(self) -> None:
        self._connection.close()

    def save_snapshot(
        self,
        period: str,
        alliance_power: int | None,
        members: dict[int, dict[str, Any]],
    ) -> None:
        captured_at = datetime.now(UTC).isoformat()
        self._connection.execute(
            """
            INSERT INTO snapshots(period, captured_at, alliance_power, member_count, members_json)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(period) DO UPDATE SET
                captured_at = excluded.captured_at,
                alliance_power = excluded.alliance_power,
                member_count = excluded.member_count,
                members_json = excluded.members_json
            """,
            (
                period,
                captured_at,
                alliance_power,
                len(members),
                json.dumps({str(key): value for key, value in members.items()}, sort_keys=True),
            ),
        )
        self._connection.commit()

    def get_snapshot(self, period: str) -> Snapshot | None:
        row = self._connection.execute(
            """
            SELECT period, captured_at, alliance_power, member_count, members_json
            FROM snapshots WHERE period = ?
            """,
            (period,),
        ).fetchone()
        if not row:
            return None
        members = {int(key): value for key, value in json.loads(row["members_json"]).items()}
        return Snapshot(
            period=row["period"],
            captured_at=row["captured_at"],
            alliance_power=row["alliance_power"],
            member_count=row["member_count"],
            members=members,
        )

    def list_snapshots(self) -> list[Snapshot]:
        rows = self._connection.execute(
            """
            SELECT period, captured_at, alliance_power, member_count, members_json
            FROM snapshots ORDER BY period
            """
        ).fetchall()
        return [
            Snapshot(
                period=row["period"],
                captured_at=row["captured_at"],
                alliance_power=row["alliance_power"],
                member_count=row["member_count"],
                members={int(key): value for key, value in json.loads(row["members_json"]).items()},
            )
            for row in rows
        ]

    def list_snapshot_summaries(self) -> list[SnapshotSummary]:
        rows = self._connection.execute(
            """
            SELECT period, captured_at, alliance_power, member_count
            FROM snapshots ORDER BY period
            """
        ).fetchall()
        return [SnapshotSummary(**dict(row)) for row in rows]

    def mark_job_done(self, job_key: str) -> bool:
        cursor = self._connection.execute(
            "INSERT OR IGNORE INTO job_runs(job_key, completed_at) VALUES (?, ?)",
            (job_key, datetime.now(UTC).isoformat()),
        )
        self._connection.commit()
        return cursor.rowcount == 1

    def job_done(self, job_key: str) -> bool:
        row = self._connection.execute(
            "SELECT 1 FROM job_runs WHERE job_key = ?", (job_key,)
        ).fetchone()
        return row is not None

    def prune_snapshots(self, keep_periods: set[str]) -> None:
        if not keep_periods:
            return
        placeholders = ",".join("?" for _ in keep_periods)
        self._connection.execute(
            f"DELETE FROM snapshots WHERE period NOT IN ({placeholders})",
            tuple(sorted(keep_periods)),
        )
        self._connection.commit()

    def _create_schema(self) -> None:
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS snapshots(
                period TEXT PRIMARY KEY,
                captured_at TEXT NOT NULL,
                alliance_power INTEGER,
                member_count INTEGER NOT NULL,
                members_json TEXT NOT NULL
            )
            """
        )
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS job_runs(
                job_key TEXT PRIMARY KEY,
                completed_at TEXT NOT NULL
            )
            """
        )
        self._connection.commit()
