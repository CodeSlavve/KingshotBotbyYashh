import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class MemberLink:
    discord_id: int
    governor_id: int
    uid: int | None
    created_at: str


@dataclass(frozen=True)
class Snapshot:
    period: str
    captured_at: str
    alliance_power: int | None
    member_count: int
    members: dict[int, dict[str, Any]]


@dataclass(frozen=True)
class ScheduledEvent:
    event_id: int
    guild_id: int
    channel_id: int
    role_id: int
    title: str
    event_at: str
    remind_at: str


class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._create_schema()

    def close(self) -> None:
        self._connection.close()

    def link_member(self, discord_id: int, governor_id: int, uid: int | None) -> None:
        self._connection.execute(
            """
            INSERT INTO member_links(discord_id, governor_id, uid, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(discord_id) DO UPDATE SET
                governor_id = excluded.governor_id,
                uid = excluded.uid,
                updated_at = excluded.created_at
            """,
            (discord_id, governor_id, uid, datetime.now(UTC).isoformat()),
        )
        self._connection.commit()

    def unlink_member(self, discord_id: int) -> bool:
        cursor = self._connection.execute(
            "DELETE FROM member_links WHERE discord_id = ?", (discord_id,)
        )
        self._connection.commit()
        return cursor.rowcount > 0

    def get_link(self, discord_id: int) -> MemberLink | None:
        row = self._connection.execute(
            """
            SELECT discord_id, governor_id, uid, created_at
            FROM member_links WHERE discord_id = ?
            """,
            (discord_id,),
        ).fetchone()
        return MemberLink(**dict(row)) if row else None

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

    def schedule_event(
        self,
        guild_id: int,
        channel_id: int,
        role_id: int,
        title: str,
        event_at: datetime,
        remind_at: datetime,
    ) -> int:
        cursor = self._connection.execute(
            """
            INSERT INTO scheduled_events(
                guild_id, channel_id, role_id, title, event_at, remind_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                guild_id,
                channel_id,
                role_id,
                title,
                event_at.astimezone(UTC).isoformat(),
                remind_at.astimezone(UTC).isoformat(),
            ),
        )
        self._connection.commit()
        return int(cursor.lastrowid)

    def list_pending_events(self, guild_id: int, limit: int = 10) -> list[ScheduledEvent]:
        rows = self._connection.execute(
            """
            SELECT event_id, guild_id, channel_id, role_id, title, event_at, remind_at
            FROM scheduled_events
            WHERE guild_id = ? AND sent_at IS NULL
            ORDER BY event_at
            LIMIT ?
            """,
            (guild_id, limit),
        ).fetchall()
        return [ScheduledEvent(**dict(row)) for row in rows]

    def get_due_events(self, now: datetime) -> list[ScheduledEvent]:
        rows = self._connection.execute(
            """
            SELECT event_id, guild_id, channel_id, role_id, title, event_at, remind_at
            FROM scheduled_events
            WHERE sent_at IS NULL AND remind_at <= ?
            ORDER BY remind_at
            """,
            (now.astimezone(UTC).isoformat(),),
        ).fetchall()
        return [ScheduledEvent(**dict(row)) for row in rows]

    def mark_event_sent(self, event_id: int) -> bool:
        cursor = self._connection.execute(
            """
            UPDATE scheduled_events
            SET sent_at = ?
            WHERE event_id = ? AND sent_at IS NULL
            """,
            (datetime.now(UTC).isoformat(), event_id),
        )
        self._connection.commit()
        return cursor.rowcount == 1

    def cancel_event(self, guild_id: int, event_id: int) -> bool:
        cursor = self._connection.execute(
            """
            DELETE FROM scheduled_events
            WHERE guild_id = ? AND event_id = ? AND sent_at IS NULL
            """,
            (guild_id, event_id),
        )
        self._connection.commit()
        return cursor.rowcount == 1

    def get_outpost_state(self, outpost_id: int) -> dict[str, Any] | None:
        row = self._connection.execute(
            "SELECT state_json FROM outpost_states WHERE outpost_id = ?",
            (outpost_id,),
        ).fetchone()
        return json.loads(row["state_json"]) if row else None

    def save_outpost_state(self, outpost_id: int, state: dict[str, Any]) -> None:
        self._connection.execute(
            """
            INSERT INTO outpost_states(outpost_id, state_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(outpost_id) DO UPDATE SET
                state_json = excluded.state_json,
                updated_at = excluded.updated_at
            """,
            (outpost_id, json.dumps(state, sort_keys=True), datetime.now(UTC).isoformat()),
        )
        self._connection.commit()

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
            CREATE TABLE IF NOT EXISTS member_links(
                discord_id INTEGER PRIMARY KEY,
                governor_id INTEGER NOT NULL UNIQUE,
                uid INTEGER UNIQUE,
                created_at TEXT NOT NULL,
                updated_at TEXT
            )
            """
        )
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
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS outpost_states(
                outpost_id INTEGER PRIMARY KEY,
                state_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS scheduled_events(
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                role_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                event_at TEXT NOT NULL,
                remind_at TEXT NOT NULL,
                sent_at TEXT
            )
            """
        )
        self._connection.execute(
            """
            CREATE INDEX IF NOT EXISTS scheduled_events_due_idx
            ON scheduled_events(sent_at, remind_at)
            """
        )
        self._connection.commit()
