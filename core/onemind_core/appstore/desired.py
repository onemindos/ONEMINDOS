# SPDX-License-Identifier: Apache-2.0
"""Market 3.0 task 12: desired state and the reconciler (MARKET-3.md §5.3 and §8).

The gateway database holds what the owner approved for each installed app (`appstore_desired_state`:
revision, version, digest-pinned images, machine, settings hash, approval id, risk). Only an approved,
succeeded app.install, app.update or app.configure writes it, and app.remove deletes it. k3s is the
actuator: the reconciler compares the row with what runs and **only reports** the difference as
"Needs attention" (the `app.needs_attention` alert). It never changes desired state, never restarts,
moves or removes anything; the owner decides through the approval queue (D-027, D-029).

Drift is one of:
- `missing`: the app is installed but no pod of it exists;
- `wrong_node`: the owner picked a machine and a pod runs on another one;
- `wrong_digest`: a container runs an image whose digest the owner did not approve.
"""

from __future__ import annotations

import hashlib
import logging
import re
import threading

from ..audit import canonical_json
from ..context import Gateway
from ..ledger import Action
from ..monitoring import health as H
from .sources import static_scan
from .store import AppStoreRepository, Desired

log = logging.getLogger("onemind.appstore.desired")

DIGEST_RE = re.compile(r"sha256:[0-9a-f]{64}")


def settings_hash(values: dict) -> str:
    return hashlib.sha256(canonical_json(values).encode("utf-8")).hexdigest()


def digests_of(refs) -> set[str]:
    """The sha256 digests inside image references (`repo@sha256:...`)."""
    return {m for r in refs if "@" in r for m in DIGEST_RE.findall(r.split("@", 1)[1])}


def _live(pods: list[dict]) -> list[dict]:
    return [p for p in pods if (p.get("status") or {}).get("phase") not in ("Succeeded",)
            and not (p.get("metadata") or {}).get("deletionTimestamp")]


def assess(desired: Desired, pods: list[dict], nodes: list[dict]) -> tuple[list[dict], dict]:
    """(drift, observed) of one app: desired against its pods. Pure: reads nothing, changes nothing."""
    live = _live(pods)
    by_host = {str(n["hostname"]).lower(): n["node_id"] for n in nodes if n.get("hostname") and n.get("node_id")}
    hosts = sorted({(p.get("spec") or {}).get("nodeName") or "" for p in live} - {""})
    observed = {"pods": len(live), "ready": bool(live) and all(H.pod_ready(p) for p in live),
                "nodes": [by_host.get(h, h) for h in hosts]}
    drift: list[dict] = []
    if not live:
        return [{"kind": "missing", "detail": "No pod of this app is running."}], observed
    if desired.target_node:
        want = next((str(n.get("hostname", "")).lower() for n in nodes if n.get("node_id") == desired.target_node), None)
        wrong = [by_host.get(h, h) for h in hosts if want is not None and h != want]
        if wrong:
            drift.append({"kind": "wrong_node", "detail": f"Approved for machine {desired.target_node}, but a pod runs on "
                          f"{', '.join(wrong)}.", "expected": desired.target_node, "observed": wrong})
    approved = digests_of(desired.digests)
    if approved:
        running = {d for p in live for key in ("containerStatuses", "initContainerStatuses")
                   for cs in (p.get("status") or {}).get(key) or [] for d in digests_of([cs.get("imageID") or ""])}
        other = sorted(running - approved)
        if other:
            drift.append({"kind": "wrong_digest", "detail": "A container runs an image the owner did not approve.",
                          "expected": sorted(approved), "observed": other})
    return drift, observed


class DesiredStates:
    """Writes desired state after an approved action and reconciles it against the pods."""

    def __init__(self, gw: Gateway, repo: AppStoreRepository):
        self.gw, self.repo = gw, repo
        self._lock = threading.Lock()
        self.findings: dict[str, dict] = {}  # app_id -> {"drift": [...], "observed": {...}, "checked_at": iso}

    # ---- desired state ------------------------------------------------------------------------------
    def record(self, a: Action, outcome: str) -> None:
        """after_dispatch hook: an approved action that succeeded changes what the owner wants."""
        if outcome != "succeeded" or a.type not in ("app.install", "app.update", "app.configure", "app.remove"):
            return
        app_id = a.params["app_id"]
        if a.type == "app.remove":
            self.repo.delete_desired(app_id)
            with self._lock:
                self.findings.pop(app_id, None)
            self._changed(app_id, None, a)
            return
        old = self.repo.get_desired(app_id)
        entry = self.gw.catalog.get(app_id)
        if a.type == "app.configure" and old is None:
            return  # nothing was approved to run yet
        version, digests = (old.version, list(old.digests)) if old else (None, [])
        target = old.target_node if old else None
        if a.type != "app.configure":
            if entry is not None:
                v = (entry.manifest.get("metadata") or {}).get("version")
                version = str(v) if v is not None else None
                try:
                    digests = sorted({i for i in static_scan(entry)[1] if "@sha256:" in i})
                except Exception:  # an app folder that cannot be read leaves the digests unrecorded
                    log.warning("desired state of %s: images not read", app_id, exc_info=True)
            target = a.params.get("target_node") or None
        row = self.repo.put_desired(
            app_id, version=version, digests=digests, target_node=target,
            settings_hash=settings_hash(self.repo.get_settings(app_id)[0]), approval_id=a.id, risk=a.risk,
            now=self.gw.clock())
        self._changed(app_id, row, a)

    def _changed(self, app_id: str, row: Desired | None, a: Action) -> None:
        try:
            self.gw.events.publish_event(
                "app", "desired.changed",
                {"app_id": app_id, "revision": row.revision if row else None, "removed": row is None,
                 "target_node": row.target_node if row else None, "action_id": a.id},
                action_id=a.id, resource={"kind": "app", "id": app_id}, source_id="gateway:appstore")
        except Exception:
            log.exception("desired.changed event for %s failed", app_id)

    # ---- reconcile ----------------------------------------------------------------------------------
    def observe(self, app_id: str, pods: list[dict] | None, nodes: list[dict]) -> list[dict] | None:
        """Compare one installed app with its pods. None when nothing can be said (no desired row, or the
        Kubernetes API could not be read): then no alert opens and none closes."""
        desired = self.repo.get_desired(app_id)
        if desired is None or pods is None:
            return None
        drift, observed = assess(desired, pods, nodes)
        with self._lock:
            self.findings[app_id] = {"drift": drift, "observed": observed, "checked_at": self.gw.clock().isoformat()}
        return drift

    def forget_except(self, installed: set[str]) -> None:
        with self._lock:
            for app_id in set(self.findings) - installed:
                del self.findings[app_id]

    def finding(self, app_id: str) -> dict | None:
        with self._lock:
            f = self.findings.get(app_id)
            return dict(f) if f else None

