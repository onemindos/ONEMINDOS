# SPDX-License-Identifier: Apache-2.0
"""Owner-scoped connector credentials and first/local sync orchestration."""

import json
import os
from collections.abc import Callable
from hashlib import sha256
from threading import RLock
from typing import Protocol
from uuid import uuid4

from ..appsecrets.crypto import SealedInputError, sealed_context
from ..auth import Principal
from ..errors import ApiError
from ..files.errors import FilesError
from .import_tasks import TaskImporter, TaskSnapshot

REPLAY_SECONDS = 24 * 60 * 60
MAX_RECEIPTS = 128
MAX_EXPORT_BYTES = 64 * 1024 * 1024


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
             source: str | None = None, on_replay: Callable[[], None] | None = None) -> dict:
        adapter = self._provider(actor, provider)
        namespace = _namespace(provider, actor)
        with self.lock:
            profile = self._profile(namespace)
            now = self.files.clock()
            receipts = {key: value for key, value in profile.get("receipts", {}).items()
                        if value["at"] + REPLAY_SECONDS > now.timestamp()}
            receipt_key = self._digest(request_key)
            receipt = receipts.get(receipt_key)
            if sealed is not None:
                key = self._open(provider, sealed)
            elif "key" in profile:
                key, source = profile["key"], profile.get("source")
            else:
                raise ApiError(409, "stale_precondition", "Connect this account first")
            connection = self._digest(json.dumps([key, source]))
            request = connection if sealed is not None else "sync"
            if receipt is not None:
                if receipt["request"] != request:
                    raise ApiError(409, "conflict", "Idempotency-Key was used for a different connection")
                if "result" in receipt:
                    if on_replay is not None:
                        on_replay()
                    return receipt["result"]
                if receipt["connection"] != connection:
                    raise ApiError(409, "conflict", "Connection changed while the previous import was pending")
            elif len(receipts) >= MAX_RECEIPTS:
                raise ApiError(429, "rate_limited", "Connector import limit reached for the last 24 hours")

            if receipt is None:
                folder = now.strftime("%Y%m%dT%H%M%S") + "-" + uuid4().hex[:12]
                receipt = {"request": request, "connection": connection, "at": now.timestamp(), "folder": folder}
                receipts[receipt_key] = receipt
            profile["receipts"] = receipts
            path = f"/Imports/{provider}/{receipt['folder']}"
            snapshot = self._restore(actor, path, receipt) if "digest" in receipt else None
            if snapshot is None:
                snapshot = adapter.snapshot(key, source)
                data = snapshot.export()
                if len(data) > MAX_EXPORT_BYTES:
                    raise ApiError(413, "payload_too_large", "Connector export exceeds its size limit")
                receipt["digest"] = sha256(data).hexdigest()
                self.secrets.store_connector_profile(namespace, actor, json.dumps(profile))
                path = self.files.publish_import(actor, provider, {"tasks.json": data,
                    "tasks.md": self._markdown(adapter.name, snapshot)}, snapshot_id=receipt["folder"])
                receipt["published"] = True
                self.secrets.store_connector_profile(namespace, actor, json.dumps(profile))
            created, projects = self.work.import_snapshot(actor, provider, adapter.name, snapshot)
            profile.pop("last_key", None)
            profile.update(key=key, source=source, last={
                "tasks": len(snapshot.tasks), "created": created, "projects": projects, "snapshot_path": path,
            })
            status = self._status(provider, profile)
            receipt["at"] = self.files.clock().timestamp()
            receipt["result"] = status
            self.secrets.store_connector_profile(namespace, actor, json.dumps(profile))
            return status

    @staticmethod
    def _digest(value: str) -> str:
        return sha256(value.encode()).hexdigest()

    def read_snapshot(self, actor: Principal, path: str, digest: str) -> bytes | None:
        """Read a pending export after a retry and verify that it is the saved copy."""
        try:
            with self.files.open_file(actor, f"home:{actor.id}", path) as (fd, st, _):
                if st.st_size > MAX_EXPORT_BYTES:
                    raise ApiError(409, "conflict", "The pending connector snapshot was modified")
                with os.fdopen(fd, "rb", closefd=False) as stream:
                    data = stream.read(MAX_EXPORT_BYTES + 1)
        except FilesError as exc:
            if exc.status == 404:
                return None
            raise
        if sha256(data).hexdigest() != digest:
            raise ApiError(409, "conflict", "The pending connector snapshot was modified")
        return data

    def _restore(self, actor: Principal, path: str, receipt: dict) -> TaskSnapshot | None:
        data = self.read_snapshot(actor, f"{path}/tasks.json", receipt["digest"])
        if data is None:
            if receipt.get("published"):
                raise ApiError(409, "conflict", "The pending connector snapshot was removed")
            return None
        return TaskSnapshot.restore(data)

    @staticmethod
    def _markdown(name: str, snapshot: TaskSnapshot) -> bytes:
        markdown = [f"# {name} task snapshot", ""]
        for task in snapshot.tasks:
            title = " ".join(task.title.splitlines()).strip()
            project = " ".join(snapshot.projects.get(task.project_id, task.project_id).splitlines())
            markdown.extend((f"## {title}", "", f"Project: {project}", f"Status: {task.status}", f"Priority: {task.priority}"))
            if task.labels:
                markdown.append("Labels: " + ", ".join(" ".join(label.splitlines()) for label in task.labels))
            if task.due_at:
                markdown.append("Due: " + task.due_at.isoformat())
            markdown.extend(("", task.body, ""))
        return "\n".join(markdown).encode(errors="replace")
