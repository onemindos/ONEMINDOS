# SPDX-License-Identifier: Apache-2.0
"""Apply the effects of the hub mode stored by the desktop settings API."""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic

from sqlalchemy import inspect, text

from .executors import KubernetesExecutor
from .hostlink import HostLinkSettings
from .policy import _pod_spec
from .storage import _UnixConnection

log = logging.getLogger("onemind.mode")
MODE_STATE = text("SELECT mode, previous_mode, expires_at FROM desktop_mode_state WHERE id = 'hub'")
EXPIRE_OMNI = text("""UPDATE desktop_mode_state SET mode = :mode, previous_mode = NULL, expires_at = NULL
    WHERE id = 'hub' AND mode = 'omni' AND expires_at = :expires_at""")
LEVELS = ("info", "notice", "warning", "critical", "emergency")
IMAGE_PRIORITIES = Path("/usr/lib/onemind/manifests/onemind-priority-classes.yaml")
MAINTENANCE = frozenset({"app.update", "backup.run", "backup.verify"})


@dataclass(frozen=True)
class Profile:
    priority: str
    cpu: str
    memory: str
    external_alerts: str
    standing_actions: frozenset[str] | None = None


PROFILES = {
    "calm": Profile("onemind-default", "2", "2Gi", "info"),
    "focus": Profile("onemind-background", "1", "1Gi", "warning", frozenset()),
    "away": Profile("onemind-default", "1", "1Gi", "warning", frozenset()),
    "night": Profile("onemind-background", "1", "1Gi", "critical", MAINTENANCE),
    "ops": Profile("onemind-responsive", "3", "3Gi", "notice", frozenset()),
    "omni": Profile("onemind-responsive", "4", "4Gi", "info"),
}


def workload_defaults(docs: list[dict], profile: Profile) -> None:
    """Fill missing scheduler defaults without replacing app resource promises."""
    for doc in docs:
        spec, _ = _pod_spec(doc)
        if not isinstance(spec, dict):
            continue
        spec.setdefault("priorityClassName", profile.priority)
        for name in ("initContainers", "containers"):
            for container in spec.get(name) or []:
                if not isinstance(container, dict):
                    continue
                resources = container.setdefault("resources", {})
                if not isinstance(resources, dict):
                    continue
                limits = resources.setdefault("limits", {})
                requests = resources.setdefault("requests", {})
                if not isinstance(limits, dict) or not isinstance(requests, dict):
                    continue
                for key, limit, request in (("cpu", profile.cpu, "25m"), ("memory", profile.memory, "64Mi")):
                    # Preserve explicit app quantities. Kubernetes otherwise uses
                    # the limit as the request, reserving the whole budget.
                    if key not in requests and key not in limits:
                        limits[key], requests[key] = limit, request


class ModeEffects:
    def __init__(self, app, gw):
        self.gw = gw
        self.enabled = inspect(gw.db.engine).has_table("desktop_mode_state")
        self.host_enabled = isinstance(gw.executor, KubernetesExecutor) and IMAGE_PRIORITIES.is_file()
        self.host_mode: str | None = None
        self.host_observation: tuple[str, str] | None = None
        self.host_retry_at = 0.0
        self.task: asyncio.Task | None = None
        if not self.enabled:
            return
        app.state.automation.policies.mode_allowed = self.mode_allows_policy
        app.state.notify.mode_allows_external = self.mode_allows_external
        if self.host_enabled:
            gw.executor.mode_profile = lambda: PROFILES[self.current(gw.clock())[0]]
        gw.on_startup(self.start)
        gw.on_shutdown(self.stop)

    def current(self, now: datetime) -> tuple[str, datetime | str | None, bool]:
        with self.gw.db.engine.connect() as conn:
            row = conn.execute(MODE_STATE).mappings().first()
        if not row:
            return "calm", None, False
        mode, previous, expires = row["mode"], row["previous_mode"], row["expires_at"]
        if mode == "omni" and expires:
            stamp = datetime.fromisoformat(expires) if isinstance(expires, str) else expires
            stamp = stamp.replace(tzinfo=UTC) if stamp.tzinfo is None else stamp
            if stamp <= now:
                return previous if previous in PROFILES else "calm", expires, True
            return "omni", stamp, False
        return mode if mode in PROFILES and mode != "omni" else "calm", None, False

    def expire_omni(self, mode: str, expiry: str | datetime) -> bool:
        with self.gw.db.engine.begin() as conn:
            committed = conn.execute(EXPIRE_OMNI, {"mode": mode, "expires_at": expiry})
            return committed.rowcount == 1

    def mode_allows_policy(self, action: str, at: datetime) -> bool:
        allowed = PROFILES[self.current(at)[0]].standing_actions
        return allowed is None or action in allowed

    def mode_allows_external(self, level: str, at: datetime) -> bool:
        floor = PROFILES[self.current(at)[0]].external_alerts
        return level in LEVELS and LEVELS.index(level) >= LEVELS.index(floor)

    def apply_host(self, mode: str) -> str:
        settings = self.gw.settings.section(HostLinkSettings)
        conn = _UnixConnection(str(settings.socket), 5)
        try:
            conn.request("PUT", "/v1/operating-mode", json.dumps({"mode": mode}),
                         {"Content-Type": "application/json"})
            response = conn.getresponse()
            if response.status != 200:
                return "unavailable"
            result = json.loads(response.read(8192))
            if not result.get("cpu_weights_verified"):
                return "unconfirmed"
            return "applied" if result.get("power_verified") else "partial"
        finally:
            conn.close()

    async def start(self) -> None:
        self.task = asyncio.create_task(self.loop())

    async def stop(self) -> None:
        if self.task:
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task

    async def loop(self) -> None:
        while True:
            try:
                mode, expiry, expired = await asyncio.to_thread(self.current, self.gw.clock())
                if expired and await asyncio.to_thread(self.expire_omni, mode, expiry):
                    self.gw.events.publish_event("system", "mode", {
                        "mode": mode, "previous_mode": None, "expires_at": None,
                        "observed_at": self.gw.clock().isoformat(), "reason": "omni_expired",
                    })
                new_mode = self.host_observation is None or self.host_observation[0] != mode
                if self.host_enabled and mode != self.host_mode and (new_mode or monotonic() >= self.host_retry_at):
                    outcome = await asyncio.to_thread(self.apply_host, mode)
                    self.host_mode = mode if outcome == "applied" else None
                    self.host_retry_at = monotonic() + 60
                    observation = (mode, outcome)
                    if self.host_observation != observation:
                        self.gw.audit.append("system.mode.host_profile", None, None, {"mode": mode, "result": outcome})
                        self.host_observation = observation

            except (OSError, ValueError):
                log.debug("host mode could not be confirmed")
            except Exception:
                log.exception("reconciling the hub mode failed")
            await asyncio.sleep(10)
