# SPDX-License-Identifier: Apache-2.0
"""Owner-scoped connector credentials and first/local sync orchestration."""

import json
from hashlib import sha256
from threading import RLock
from typing import Protocol

from ..appsecrets.crypto import SealedInputError, sealed_context
from ..auth import Principal
from ..errors import ApiError
from .import_tasks import TaskImporter, TaskSnapshot


class Provider(Protocol):
    id: str
    name: str

    def snapshot(self, key: str, source: str | None) -> TaskSnapshot: ...


def purpose(provider: str) -> str:
    return f"connector:{provider}"


def _namespace(provider: str, person: Principal) -> str:
    identity = sha256(f"{provider}\0{person.id}".encode()).hexdigest()
    return "connector:" + identity[:40]


class ConnectorService:
    def __init__(self, secrets, files, work, providers: dict[str, Provider], events=None):
        self.secrets = secrets
        self.files = files
        self.work = TaskImporter(work, events)
        self.providers = providers
        self.lock = RLock()

    def _profile(self, namespace: str) -> dict:
        stored = self.secrets.connector_profile(namespace)
        return json.loads(stored) if stored else {}

    def status(self, actor: Principal, provider: str) -> dict:
        self._provider(actor, provider)
        return self._status(provider, self._profile(_namespace(provider, actor)))

    def _provider(self, actor: Principal, provider: str) -> Provider:
        if not actor.is_owner:
            raise ApiError(403, "permission_denied", "Only an owner may connect an external account")
        if provider not in self.providers:
            raise ApiError(404, "not_found", "Unknown connector")
        return self.providers[provider]

    @staticmethod
    def _status(provider: str, profile: dict) -> dict:
        last = profile.get("last") or {}
        return {"provider": provider, "connected": "key" in profile, "move_offer": last.get("projects", 0) > 0,
                "last": last or None}

    def _open(self, provider: str, sealed: dict) -> str:
        try:
            clear = self.secrets.key.open_sealed(sealed, sealed_context(purpose(provider)))
            value = json.loads(clear)["values"]["connector"]["api_key"]
            if not isinstance(value, str) or not 1 <= len(value) <= 4096 or not all(33 <= ord(c) <= 126 for c in value):
                raise ValueError
            return value
        except (SealedInputError, ValueError, TypeError, KeyError):
            raise ApiError(422, "conflict", "The sealed connector API key is invalid", reason="invalid_sealed_key") from None

    def sync(self, actor: Principal, provider: str, request_key: str, *, sealed: dict | None = None,
             source: str | None = None) -> dict:
        adapter = self._provider(actor, provider)
        namespace = _namespace(provider, actor)
        with self.lock:
            profile = self._profile(namespace)
            if sealed is not None:
                key = self._open(provider, sealed)
            elif "key" in profile:
                key, source = profile["key"], profile.get("source")
            else:
                raise ApiError(409, "stale_precondition", "Connect this account first")
            same_connection = key == profile.get("key") and source == profile.get("source")
            if request_key == profile.get("last_key"):
                if not same_connection:
                    raise ApiError(409, "conflict", "Idempotency-Key was used for a different connection")
                return self._status(provider, profile)
            snapshot = adapter.snapshot(key, source)
            if not same_connection:
                profile = {"key": key, "source": source}
                self.secrets.store_connector_profile(namespace, actor, json.dumps(profile))
            markdown = [f"# {adapter.name} task snapshot", ""]
            for task in snapshot.tasks:
                title = " ".join(task.title.splitlines()).strip()
                project = " ".join(snapshot.projects.get(task.project_id, task.project_id).splitlines())
                markdown.extend((f"## {title}", "", f"Project: {project}", f"Status: {task.status}", f"Priority: {task.priority}"))
                if task.labels:
                    markdown.append("Labels: " + ", ".join(" ".join(label.splitlines()) for label in task.labels))
                if task.due_at:
                    markdown.append("Due: " + task.due_at.isoformat())
                markdown.extend(("", task.body, ""))
            path = self.files.publish_import(actor, provider, {
                "tasks.json": json.dumps(snapshot.raw, ensure_ascii=False, indent=2).encode(),
                "tasks.md": "\n".join(markdown).encode(),
            })
            created, projects = self.work.import_snapshot(actor, provider, adapter.name, snapshot)
            profile.update(last_key=request_key, last={
                "tasks": len(snapshot.tasks), "created": created, "projects": projects, "snapshot_path": path,
            })
            self.secrets.store_connector_profile(namespace, actor, json.dumps(profile))
            return self._status(provider, profile)
