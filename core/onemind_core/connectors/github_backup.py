# SPDX-License-Identifier: Apache-2.0
"""The owner-opted, private GitHub Issues backup. Imports and their Work changes are separate."""

import asyncio
import json
import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from hashlib import sha256
from uuid import uuid4

from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError
from ..files.errors import FilesError
from .service import MAX_EXPORT_BYTES, MAX_RECEIPTS, REPLAY_SECONDS, ConnectorService, _namespace

PROFILE_KEY = "offline_backup"
RECEIPTS = "offline_backup_receipts"
FOLDER = "github-issues-backup"
INTERVAL = timedelta(days=1)
RETRY = timedelta(hours=1)
log = logging.getLogger(__name__)


class GithubIssueBackups:
    def __init__(self, gw: Gateway, connectors: ConnectorService):
        self.gw = gw
        self.connectors = connectors
        self.running: set[str] = set()
        self.stop_signal: asyncio.Event | None = None
        self.worker: asyncio.Task | None = None

    async def start(self) -> None:
        self.stop_signal = asyncio.Event()
        self.worker = asyncio.create_task(self.loop(self.stop_signal), name="github-issues-backup")

    async def stop(self) -> None:
        if self.stop_signal is not None and self.worker is not None:
            self.stop_signal.set()
            await self.worker

    async def loop(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                await asyncio.to_thread(self.run_due, stop.is_set)
            except Exception:
                # Do not expose provider details, source data or credentials in the journal.
                log.error("GitHub Issues backup scheduler could not finish its check")
            try:
                await asyncio.wait_for(stop.wait(), timeout=60)
            except TimeoutError:
                continue

    def owners(self) -> set[str]:
        people = {p.id: p.role for _, p in self.gw.tokens.entries() if p.kind == "person"}
        for source in self.gw.people_sources:
            people.update(source())
        return {person for person, role in people.items() if role == "owner"}

    @staticmethod
    def source(profile: dict) -> str | None:
        source = profile.get("source")
        return source.casefold() if "key" in profile and isinstance(source, str) and source else None

    def status(self, actor: Principal) -> dict:
        self.connectors._provider(actor, "github")
        with self.connectors.lock:
            return self.view(self.connectors._profile(_namespace("github", actor)))

    def configure(self, actor: Principal, enabled: bool, expected_source: str | None, request_key: str,
                  on_replay: Callable[[], None]) -> dict:
        self.connectors._provider(actor, "github")
        namespace = _namespace("github", actor)
        with self.connectors.lock:
            profile = self.connectors._profile(namespace)
            source = self.source(profile)
            now = self.gw.clock()
            requested = [enabled, expected_source]
            key = self.connectors._digest(request_key)
            receipts = {digest: record for digest, record in profile.get(RECEIPTS, {}).items()
                        if record["at"] + REPLAY_SECONDS > now.timestamp()}
            if key in receipts:
                record = receipts[key]
                if requested != record["request"]:
                    raise ApiError(409, "conflict", "Idempotency-Key was used for another backup setting")
                on_replay()
                return record["result"]
            if len(receipts) >= MAX_RECEIPTS:
                if enabled:
                    raise ApiError(429, "rate_limited", "Backup settings update limit reached for the last 24 hours")
                # Switching off always works, even if all replay slots are in use.
                del receipts[min(receipts, key=lambda digest: receipts[digest]["at"])]
            previous = profile.get(PROFILE_KEY, {})
            if enabled and source is None:
                raise ApiError(409, "stale_precondition", "Connect a GitHub repository first", reason="not_connected")
            if enabled and source != expected_source:
                raise ApiError(409, "stale_precondition", "The connected GitHub repository changed",
                               reason="connection_changed")
            if enabled and (previous.get("enabled") is not True or previous.get("repository") != source):
                # A fresh generation fences an older fetch, even across a quick off/on toggle.
                retained = dict(previous) if previous.get("repository") == source else {}
                retained.pop("pending", None)
                profile[PROFILE_KEY] = retained | {
                    "enabled": True, "repository": source, "generation": uuid4().hex,
                    "next_run_at": now.isoformat(), "error": None,
                }
            elif not enabled and previous.get("enabled"):
                profile[PROFILE_KEY] = previous | {"enabled": False, "next_run_at": None, "error": None}
                profile[PROFILE_KEY].pop("pending", None)
            result = self.view(profile)
            receipts[key] = {"at": now.timestamp(), "request": requested, "result": result}
            profile[RECEIPTS] = receipts
            self.save(namespace, actor, profile)
            if previous != profile.get(PROFILE_KEY, {}):
                self.gw.audit.append("connectors.github_backup.configured", actor.as_dict(), None, {"enabled": enabled})
            return result

    def view(self, profile: dict) -> dict:
        schedule = profile.get(PROFILE_KEY, {})
        source = self.source(profile)
        same_source = source == schedule.get("repository")
        changed = bool(schedule.get("enabled") and not same_source)
        enabled = schedule.get("enabled", False) and not changed
        return {"connected": source is not None, "repository": source, "enabled": enabled,
                "next_run_at": schedule.get("next_run_at") if enabled else None,
                "last_success_at": schedule.get("last_success_at") if same_source else None,
                "snapshot_path": schedule.get("snapshot_path") if same_source else None,
                "error": "connection_changed" if changed else schedule.get("error")}

    def save(self, namespace: str, actor: Principal, profile: dict) -> None:
        self.connectors.secrets.store_connector_profile(namespace, actor, json.dumps(profile))

    def run_due(self, stopping: Callable[[], bool] = lambda: False) -> None:
        for owner in sorted(self.owners()):
            if stopping():
                return
            actor = Principal(id=owner, kind="person", role="owner")
            try:
                self.run_owner(actor)
            except Exception:
                log.error("GitHub Issues backup could not check an owner schedule")

    def run_owner(self, actor: Principal) -> None:
        namespace = _namespace("github", actor)
        with self.connectors.lock:
            profile = self.connectors._profile(namespace)
            view = self.view(profile)
            due = view["next_run_at"]
            if not due or datetime.fromisoformat(due) > self.gw.clock() or namespace in self.running:
                return
            self.running.add(namespace)
        try:
            self.capture(actor, namespace, profile)
        finally:
            with self.connectors.lock:
                self.running.remove(namespace)

    def capture(self, actor: Principal, namespace: str, profile: dict) -> None:
        schedule = profile[PROFILE_KEY]
        repository = schedule["repository"]
        provider = self.connectors.providers["github"]
        pending = schedule.get("pending", {})
        captured_at = datetime.fromisoformat(pending["captured_at"]) if pending else self.gw.clock()
        folder = pending.get("folder") or captured_at.strftime("%Y%m%dT%H%M%S") + "-" + uuid4().hex[:12]
        path = f"/Imports/{FOLDER}/{folder}"
        recovered = False
        error, payload = None, b""
        try:
            if pending:
                recovered = self.connectors.read_snapshot(actor, f"{path}/issues.json", pending["digest"]) is not None
        except (ApiError, FilesError):
            error = "files_unavailable"
        if error is None and not recovered:
            try:
                archive = provider.archive(profile["key"], repository)
                payload = json.dumps({"schema": 1, "provider": "github", "repository": repository,
                                      "captured_at": captured_at.isoformat(), **archive}, ensure_ascii=True).encode()
                if len(payload) > MAX_EXPORT_BYTES:
                    error = "archive_too_large"
            except ApiError as exc:
                error = "rate_limited" if exc.status == 429 else "provider_unavailable"

        with self.connectors.lock:
            current = self.connectors._profile(namespace)
            if (actor.id not in self.owners() or current.get(PROFILE_KEY) != schedule
                    or self.source(current) != repository or current.get("key") != profile["key"]):
                return
            if error is None and not recovered:
                schedule["pending"] = {"folder": folder, "captured_at": captured_at.isoformat(),
                                       "digest": sha256(payload).hexdigest()}
                current[PROFILE_KEY] = schedule
                self.save(namespace, actor, current)
                try:
                    path = self.connectors.files.publish_import(actor, FOLDER, {"issues.json": payload}, snapshot_id=folder)
                except FilesError:
                    error = "files_unavailable"
            if error is None:
                schedule.update(last_success_at=captured_at.isoformat(), snapshot_path=path)
                schedule.pop("pending", None)
            schedule.update(next_run_at=(self.gw.clock() + (RETRY if error else INTERVAL)).isoformat(), error=error)
            current[PROFILE_KEY] = schedule
            self.save(namespace, actor, current)
