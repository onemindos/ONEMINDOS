# SPDX-License-Identifier: Apache-2.0
"""Read the authenticated Todoist task and project lists through API v1.

https://developer.todoist.com/api/v1/
"""

import json
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

from ..errors import ApiError
from .import_tasks import SourceTask, TaskSnapshot

ORIGIN = "https://api.todoist.com/api/v1"
MAX_PAGES = 50
MAX_PAGE_BYTES = 1024 * 1024
MAX_SOURCE_BYTES = 12 * 1024 * 1024


class TodoistProvider:
    id = "todoist"
    name = "Todoist"

    def __init__(self, client: httpx.Client | None = None):
        self.client = client  # optional transport seam for tests

    def snapshot(self, key: str, source: str | None = None) -> TaskSnapshot:
        if source is not None:
            raise ApiError(422, "conflict", "Todoist does not need a source selector")
        try:
            if self.client is not None:
                return self._snapshot(self.client, key)
            with httpx.Client(timeout=8, follow_redirects=False, trust_env=False) as client:
                return self._snapshot(client, key)
        except (httpx.HTTPError, ValueError, TypeError, OverflowError):
            raise ApiError(503, "unavailable", "Todoist did not return a readable task snapshot") from None

    def _snapshot(self, client: httpx.Client, key: str) -> TaskSnapshot:
        budget = [MAX_SOURCE_BYTES]
        projects = self._pages(client, key, "projects", budget)
        tasks = self._pages(client, key, "tasks", budget)
        zone = self._account_zone(client, key, budget) if any(_floating_due(row.get("due")) for row in tasks) else None
        names = {str(row["id"]): row["name"] for row in projects
                 if isinstance(row.get("id"), str) and isinstance(row.get("name"), str)}
        normalized = []
        seen = set()
        for row in tasks:
            if not all(isinstance(row.get(field), str) and row[field] for field in ("id", "project_id", "content")):
                raise ValueError("invalid Todoist task")
            if row["id"] in seen:
                raise ValueError("duplicate Todoist task")
            seen.add(row["id"])
            due = row.get("due")
            labels = row.get("labels") or []
            priority = row.get("priority")
            normalized.append(SourceTask(
                id=row["id"], project_id=row["project_id"], title=row["content"],
                body=row["description"] if isinstance(row.get("description"), str) else "",
                labels=tuple(label for label in labels if isinstance(label, str)) if isinstance(labels, list) else (),
                priority=5 - priority if type(priority) is int and 1 <= priority <= 4 else 4,
                due_at=_due_date(due, zone),
            ))
        return TaskSnapshot(names, normalized, {"projects": projects, "tasks": tasks})

    @staticmethod
    def _account_zone(client: httpx.Client, key: str, budget: list[int]) -> ZoneInfo | None:
        # The documented read-only Sync request sends no commands. Only extract the IANA zone:
        # Todoist's user resource also contains sensitive fields that must never enter an export.
        try:
            data = _provider_json(client, key, "sync", budget, form={"sync_token": "*", "resource_types": '["user"]'})
            name = data["user"]["tz_info"]["timezone"]
            return ZoneInfo(name) if isinstance(name, str) and len(name) <= 64 else None
        except (ApiError, httpx.HTTPError, KeyError, TypeError, ValueError, ZoneInfoNotFoundError):
            return None

    @staticmethod
    def _pages(client: httpx.Client, key: str, endpoint: str, budget: list[int]) -> list[dict]:
        rows = []
        cursor = None
        seen = set()
        for _ in range(MAX_PAGES):
            params = {"limit": 100}
            if cursor:
                params["cursor"] = cursor
            page = _provider_json(client, key, endpoint, budget, params=params)
            if not isinstance(page, dict) or not isinstance(page.get("results"), list) or "next_cursor" not in page:
                raise ValueError("invalid Todoist page")
            if len(page["results"]) > 200 or not all(isinstance(row, dict) for row in page["results"]):
                raise ValueError("invalid Todoist results")
            rows.extend(page["results"])
            cursor = page["next_cursor"]
            if cursor is None:
                return rows
            if not isinstance(cursor, str) or not 1 <= len(cursor) <= 2048 or cursor in seen:
                raise ValueError("invalid Todoist cursor")
            seen.add(cursor)
        raise ApiError(413, "payload_too_large", "Todoist exceeded the connector's page limit")


def _provider_json(client: httpx.Client, key: str, endpoint: str, budget: list[int], *,
                   params: dict | None = None, form: dict | None = None):
    with client.stream("GET" if form is None else "POST", f"{ORIGIN}/{endpoint}", params=params, data=form,
                       headers={"Authorization": f"Bearer {key}"}, follow_redirects=False) as response:
        if response.status_code in (401, 403):
            raise ApiError(422, "conflict", "Todoist rejected this API key", reason="connector_auth_failed")
        if response.status_code == 429:
            raise ApiError(503, "unavailable", "Todoist rate-limited this import; retry later")
        response.raise_for_status()
        data = bytearray()
        for chunk in response.iter_bytes():
            budget[0] -= len(chunk)
            if budget[0] < 0 or len(data) + len(chunk) > MAX_PAGE_BYTES:
                raise ValueError("Todoist response exceeds the import limit")
            data.extend(chunk)
    return json.loads(data)


def _due_date(value: object, zone: ZoneInfo | None = None) -> datetime | None:
    if not isinstance(value, dict) or not isinstance(value.get("date"), str):
        return None
    try:
        due = datetime.fromisoformat(value["date"])
    except ValueError:
        return None
    return due if due.tzinfo else due.replace(tzinfo=zone) if zone else None


def _floating_due(value: object) -> bool:
    if isinstance(value, dict) and isinstance(value.get("date"), str):
        try:
            return datetime.fromisoformat(value["date"]).tzinfo is None
        except ValueError:
            pass
    return False
