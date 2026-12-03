# SPDX-License-Identifier: Apache-2.0
"""Translate external task snapshots into the owner's native Work projects."""

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from hashlib import sha256
from typing import Literal

from sqlalchemy import select

from ..audit import canonical_json
from ..auth import Principal
from ..events import EventHub
from ..geo.sites import GeoSite, SiteRow
from ..work.service import CaptureFields, ProjectFields, WorkService


@dataclass(frozen=True)
class SourceTask:
    id: str
    project_id: str
    title: str
    body: str = ""
    labels: tuple[str, ...] = ()
    priority: int = 4
    due_at: datetime | None = None
    status: Literal["todo", "in_progress", "done"] = "todo"


@dataclass(frozen=True)
class TaskSnapshot:
    projects: dict[str, str]
    tasks: list[SourceTask]
    raw: dict

    def export(self) -> bytes:
        tasks = [asdict(task) | {"due_at": task.due_at.isoformat() if task.due_at else None}
                 for task in self.tasks]
        return json.dumps({"source": self.raw, "projects": self.projects, "native_tasks": tasks},
                          ensure_ascii=True).encode()

    @classmethod
    def restore(cls, data: bytes) -> "TaskSnapshot":
        doc = json.loads(data)
        tasks = []
        for row in doc["native_tasks"]:
            if row["due_at"]:
                row["due_at"] = datetime.fromisoformat(row["due_at"])
            row["labels"] = tuple(row["labels"])
            tasks.append(SourceTask(**row))
        return cls(doc["projects"], tasks, doc["source"])


class TaskImporter:
    def __init__(self, work: WorkService, events: EventHub | None = None):
        self.work = work
        self.events = events

    def import_snapshot(self, person: Principal, provider: str, name: str, snapshot: TaskSnapshot) -> tuple[int, int]:
        with self.work.db.session() as session:
            sites = [GeoSite.model_validate(doc) for doc in session.scalars(select(SiteRow.record))]
        labels: dict[str, set[str]] = {}
        for site in sites:
            for label in (site.id, site.name, *(area.name for area in site.areas)):
                labels.setdefault(label.strip().casefold(), set()).add(site.id)
        projects = {}
        count = 0
        for task in snapshot.tasks:
            places = {place for label in task.labels for place in labels.get(label.strip().casefold(), ())}
            place = next(iter(places)) if len(places) == 1 else None
            group = (task.project_id, place)
            if group not in projects:
                title = snapshot.projects.get(task.project_id) or "Imported tasks"
                title = f"{name} • {title}"
                if place:
                    title += " • " + next(site.name for site in sites if site.id == place)
                projects[group] = self.work.import_project(person, ProjectFields(name=title[:160], place_id=place),
                                                           self._key(provider, *group))
            project = projects[group]
            if project:
                saved = self.work.import_task(person, CaptureFields(
                    project_id=project.id, title=task.title.strip()[:160] or "Untitled task", body=task.body[:10000],
                    labels=tuple(dict.fromkeys(label.strip()[:64] for label in task.labels if label.strip()))[:32],
                    priority=task.priority, due_at=task.due_at, status=task.status,
                ), self._key(provider, task.id))
                if saved is not None:
                    count += 1
                    if self.events is not None:
                        self.events.publish_event("work", "task_created", {
                            "task_id": saved.id, "project_id": saved.project_id,
                        }, principal=person.as_dict())
        return count, sum(project is not None for project in projects.values())

    @staticmethod
    def _key(*parts: str | None) -> str:
        return sha256(canonical_json(parts).encode()).hexdigest()
