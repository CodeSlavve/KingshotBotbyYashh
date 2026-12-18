from __future__ import annotations

import base64
import csv
import io
import json
from datetime import datetime
from typing import Any

import httpx


class GitHubDataError(RuntimeError):
    pass


class GitHubDataStore:
    API_URL = "https://api.github.com"

    def __init__(self, owner: str, repo: str, token: str, branch: str = "main"):
        self.owner = owner
        self.repo = repo
        self.branch = branch
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    @property
    def repository(self) -> str:
        return f"{self.owner}/{self.repo}"

    def snapshot_path(self, period: str, key: str) -> str:
        return f"snapshots/{period}/{key}.csv"

    def marker_path(self, period: str, key: str) -> str:
        return f"reports/{period}/{key}.txt"

    @property
    def blacklist_path(self) -> str:
        return "blacklist/blacklist.json"

    async def read_blacklist(self) -> list[dict[str, Any]]:
        payload = await self._contents(self.blacklist_path)
        if payload is None:
            return []
        content = payload.get("content")
        if not isinstance(content, str):
            raise GitHubDataError("Blacklist response did not include file content")
        raw = base64.b64decode(content).decode("utf-8")
        try:
            document = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise GitHubDataError("Blacklist file contains invalid JSON") from exc
        entries = document.get("entries") if isinstance(document, dict) else None
        if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
            raise GitHubDataError("Blacklist file has an invalid entries list")
        return entries

    async def write_blacklist(self, entries: list[dict[str, Any]]) -> bool:
        raw = json.dumps({"entries": entries}, ensure_ascii=False, indent=2) + "\n"
        return await self._put(self.blacklist_path, raw, "Update alliance blacklist")

    async def read_snapshot(self, period: str, key: str) -> list[dict[str, str]] | None:
        path = self.snapshot_path(period, key)
        payload = await self._contents(path)
        if payload is None:
            return None
        content = payload.get("content")
        if not isinstance(content, str):
            raise GitHubDataError("Snapshot response did not include file content")
        raw = base64.b64decode(content).decode("utf-8")
        return list(csv.DictReader(io.StringIO(raw)))

    async def write_snapshot(
        self,
        period: str,
        key: str,
        captured_at: datetime,
        kingdom_id: int,
        alliance_tag: str,
        members: dict[int, dict[str, Any]],
    ) -> bool:
        path = self.snapshot_path(period, key)
        existing = await self._contents(path)
        if existing is not None:
            return False

        output = io.StringIO(newline="")
        fields = [
            "captured_at_utc",
            "kingdom_id",
            "alliance_tag",
            "member_count",
            "governor_id",
            "name",
            "power",
            "town_center_level",
            "kills",
            "alliance_rank",
        ]
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        for governor_id, member in sorted(members.items()):
            writer.writerow({
                "captured_at_utc": captured_at.isoformat(),
                "kingdom_id": kingdom_id,
                "alliance_tag": alliance_tag,
                "member_count": len(members),
                "governor_id": governor_id,
                "name": member.get("name") or "",
                "power": member.get("power") if member.get("power") is not None else "",
                "town_center_level": (
                    member.get("town_center_level")
                    if member.get("town_center_level") is not None
                    else ""
                ),
                "kills": member.get("kills") if member.get("kills") is not None else "",
                "alliance_rank": member.get("alliance_rank") or "",
            })
        return await self._put(path, output.getvalue(), f"Add {period} snapshot {key}")

    async def marker_exists(self, period: str, key: str) -> bool:
        return await self._contents(self.marker_path(period, key)) is not None

    async def write_marker(self, period: str, key: str) -> bool:
        path = self.marker_path(period, key)
        if await self._contents(path) is not None:
            return False
        return await self._put(path, "reported\n", f"Mark {period} report {key}")

    async def _contents(self, path: str) -> dict[str, Any] | None:
        try:
            async with httpx.AsyncClient(timeout=30, headers=self.headers) as client:
                response = await client.get(
                    f"{self.API_URL}/repos/{self.repository}/contents/{path}",
                    params={"ref": self.branch},
                )
        except httpx.TransportError as exc:
            raise GitHubDataError("GitHub data request failed due to a network error") from exc
        if response.status_code == 404:
            return None
        if response.status_code >= 400:
            raise GitHubDataError(
                f"GitHub data request failed ({response.status_code})"
            )
        payload = response.json()
        return payload if isinstance(payload, dict) else None

    async def _put(self, path: str, content: str, message: str) -> bool:
        encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
        body: dict[str, Any] = {
            "message": message,
            "content": encoded,
            "branch": self.branch,
        }
        existing = await self._contents(path)
        if existing is not None:
            sha = existing.get("sha")
            if isinstance(sha, str):
                body["sha"] = sha
        try:
            async with httpx.AsyncClient(timeout=30, headers=self.headers) as client:
                response = await client.put(
                    f"{self.API_URL}/repos/{self.repository}/contents/{path}",
                    json=body,
                )
        except httpx.TransportError as exc:
            raise GitHubDataError("GitHub data write failed due to a network error") from exc
        if response.status_code in (409, 422):
            return False
        if response.status_code >= 400:
            raise GitHubDataError(
                f"GitHub data write failed ({response.status_code})"
            )
        return True
