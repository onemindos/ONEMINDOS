# SPDX-License-Identifier: Apache-2.0
"""Rolling back one app (founder 2026-12-06, roadmap "Plugins roll back"; contract §12.5 `app.rollback`).

In plain words: when an app update goes wrong, the owner can put that one app back to the release it ran
before, without touching the OS or any other app.

**What is kept.** Every successful `app.install` and `app.update` keeps a *release*: a copy of the app's
bundle as it ran (its manifest and manifests folder, so the same images by digest), the settings it ran
with, its scan record and tier, and the action that installed it. They live in the gateway's state folder,
`<state>/app-releases/<app id>/r<n>/`, next to `index.json`. The last `KEPT` releases of each app stay.

**The data.** Before an update the app is stopped for a moment and its volumes get a local copy-on-write
snapshot (the backup agent's `backup.volumes.snapshot` job, internal/backup/appsnap.go). That is the data
as the release being replaced left it; it is recorded on that release. It needs the box's backup agent and
a btrfs data disk; otherwise the release says why data rollback is not available, and the update plan says
so before the owner approves.

**Rolling back.** `app.rollback {app_id, to_revision?, restore_data?}` is an ordinary request: the owner
approves its plan, which shows the version it returns to, the images, the settings, and whether the data
comes back. It runs through the same executor path as an update, with the kept copy as the app. With
`restore_data` the app is stopped, its current data is kept as one more snapshot (nothing is lost), and the
pre-update snapshot is put back. The OS, other apps, the app's secrets and its login are untouched.

**Automatic rollback (owner setting, default `notify`).** The update policy's `after_update_unhealthy`:
- `off`: nothing;
- `notify` (default): when an app updated in the last 24 hours has not been healthy for `unhealthy_minutes`,
  the owner gets an alert with a Roll back button. Why the default: AI and the box never change anything
  without a person (D-027, D-028), and a rollback after a data migration needs the owner's judgement;
- `rollback`: the box also files the code-only rollback request as `automation:app-health`. It runs at
  once only if the owner's own permission rules approve it in advance (the permissions engine); otherwise
  it waits in Approvals like any other request. Data is never restored without the owner.
"""

from __future__ import annotations

import dataclasses
import json
import logging
import os
import shutil
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from ..actions import ActionRequest
from ..auth import Principal
from ..catalog import AppEntry
from ..errors import ApiError
from ..ledger import Action, iso, utc
from ..lifecycle import bundle_sha256, plan_images
from ..scan import ScanRecord

log = logging.getLogger("onemind.appstore.releases")

KEPT = 3  # releases kept per app (the running one is never dropped)
WATCH_WINDOW = timedelta(hours=24)  # automatic rollback looks at apps updated this recently
PROBE_TTL_S = 60.0
WATCHER = Principal(id="automation:app-health", kind="automation", role="automation")
REQUEST_TTL = timedelta(hours=72)  # the longest an automation request may wait (actions.PENDING_MAX_AGENT)
INDEX = "index.json"


def _stamp(now: datetime) -> str:
    return utc(now).strftime("%Y%m%dt%H%M%S")


@dataclass
class Release:
    revision: int
    version: str | None
    bundle_sha256: str
    images: list[str]
    settings: dict
    tier: str | None
    recorded_at: str
    action_id: str | None
    installed_by: str  # app.install | app.update
    scan: dict | None = None  # the scan record when it was kept (a copied scan.json is never read back)
    # The snapshot of this release's data taken just before the next update replaced it:
    # {"available": True, "tag", "taken_at"} or {"available": False, "reason"}; None before any update.
    data: dict | None = None
    # Set when the owner rolled back away from this release: {"at", "action_id", "data_tag"} (data_tag: its
    # data, kept when a rollback with data replaced it).
    rolled_back: dict | None = None

    def data_tag(self) -> str | None:
        return self.data.get("tag") if self.data and self.data.get("available") else None

    def tags(self) -> list[str]:
        return [t for t in (self.data_tag(), (self.rolled_back or {}).get("data_tag")) if t]


@dataclass(frozen=True)
class ReleaseEntry(AppEntry):
    """The kept copy of an earlier release, run by app.rollback. Its tier and scan are the ones recorded when it
    was kept: files in the copy never raise them (a community app stays capped, a failed scan stays failed)."""

    kept_tier: str | None = None
    kept_scan: ScanRecord | None = field(default=None, compare=False)

    @property
    def scan(self) -> ScanRecord | None:
        return self.kept_scan

    @property
    def manifest_tier(self) -> str | None:
        return self.kept_tier


def _scan_to_json(rec: ScanRecord | None) -> dict | None:
    if rec is None:
        return None
    out = dataclasses.asdict(rec)
    out["scanned_at"] = iso(rec.scanned_at)
    return out


def _scan_from_json(raw: dict | None) -> ScanRecord | None:
    if not isinstance(raw, dict):
        return None
    try:
        return ScanRecord(**{**raw, "scanned_at": utc(datetime.fromisoformat(str(raw["scanned_at"]).replace("Z", "+00:00")))})
    except (KeyError, TypeError, ValueError):
        return None


def _bundle_files(app: AppEntry) -> list[Path]:
    """The files bundle_sha256 covers (the manifest, the manifests folder, a plugin's extension files) and the
    scan record. Only these are kept: a custom app's folder can be a whole Git checkout."""
    files = [app.dir / "onemind.app.yaml", app.dir / "scan.json"]
    root = app.manifests_dir
    if root.is_dir():
        files += sorted(p for p in root.rglob("*") if p.is_file() and not p.is_symlink())
    if "extensions" in (app.manifest.get("spec") or {}):
        from ..plugins.bundle import fingerprint_files
        files += fingerprint_files(app)
    return files


def _copy_bundle(app: AppEntry, dest: Path) -> None:
    base = app.dir.resolve()
    for p in _bundle_files(app):
        if not p.is_file() or p.is_symlink():
            continue
        rel = p.resolve().relative_to(base)  # ValueError for anything outside the app folder
        out = dest / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, out)


class ReleaseStore:
    """The kept releases on disk. index.json is replaced atomically (write, fsync, rename)."""

    def __init__(self, root: Path):
        self.root = root
        self._lock = threading.RLock()

    def _dir(self, app_id: str) -> Path:
        return self.root / app_id

    def load(self, app_id: str) -> tuple[int | None, list[Release]]:
        try:
            raw = json.loads((self._dir(app_id) / INDEX).read_text())
        except (OSError, ValueError):
            return None, []
        rels = []
        for r in raw.get("releases") or []:
            try:
                rels.append(Release(**r))
            except TypeError:
                log.warning("app %s: a kept release record could not be read; skipped", app_id)
        return raw.get("current"), sorted(rels, key=lambda r: r.revision)

    def save(self, app_id: str, current: int | None, rels: list[Release]) -> None:
        d = self._dir(app_id)
        d.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = d / f".{INDEX}.tmp"
        body = json.dumps({"current": current, "releases": [dataclasses.asdict(r) for r in rels]}, indent=1)
        with open(tmp, "w") as f:
            f.write(body)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, d / INDEX)
        fd = os.open(d, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def update(self, app_id: str, fn: Callable[[int | None, list[Release]], int | None]) -> None:
        """Read, let fn change the releases in place and return the current revision, save."""
        with self._lock:
            cur, rels = self.load(app_id)
            cur = fn(cur, rels)
            self.save(app_id, cur, rels)

    def bundle_dir(self, app_id: str, revision: int) -> Path:
        return self._dir(app_id) / f"r{revision}"

    def keep(self, app: AppEntry, rel: Release) -> list[Release]:
        """Copy the app's folder as release rel, make it current and drop the oldest beyond KEPT. Returns
        the dropped releases (their data snapshots are forgotten by the caller). Raises ValueError when the
        copy is not the bundle that was approved."""
        with self._lock:
            cur, rels = self.load(app.id)
            rel.revision = max([r.revision for r in rels], default=0) + 1
            dest = self.bundle_dir(app.id, rel.revision)
            if dest.exists():
                shutil.rmtree(dest)
            dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            try:
                _copy_bundle(app, dest)
                copied = bundle_sha256(AppEntry(id=app.id, dir=dest, manifest=app.manifest))
            except Exception:
                shutil.rmtree(dest, ignore_errors=True)
                raise
            if copied != rel.bundle_sha256:
                shutil.rmtree(dest, ignore_errors=True)
                raise ValueError("the app's files changed while it was deployed; this release was not kept")
            rels.append(rel)
            dropped = []
            while len(rels) > KEPT:
                old = next(r for r in rels if r.revision != rel.revision)
                rels.remove(old)
                dropped.append(old)
                shutil.rmtree(self.bundle_dir(app.id, old.revision), ignore_errors=True)
            self.save(app.id, rel.revision, rels)
            return dropped

    def entry(self, app_id: str, rel: Release, box_lookup=None) -> ReleaseEntry | None:
        """The kept copy as an app the executor can run, or None when it is missing or not what was kept."""
        d = self.bundle_dir(app_id, rel.revision)
        try:
            manifest = yaml.safe_load((d / "onemind.app.yaml").read_text())
        except (OSError, yaml.YAMLError):
            return None
        if not isinstance(manifest, dict):
            return None
        e = ReleaseEntry(id=app_id, dir=d, manifest=manifest, box_lookup=box_lookup, kept_tier=rel.tier,
                         kept_scan=_scan_from_json(rel.scan))
        if bundle_sha256(e) != rel.bundle_sha256:
            log.warning("app %s: kept release r%d does not match its fingerprint; not offered", app_id, rel.revision)
            return None
        return e

    def drop_app(self, app_id: str) -> None:
        with self._lock:
            shutil.rmtree(self._dir(app_id), ignore_errors=True)


class AppReleases:
    """The ActionService hooks for app.rollback and kept releases, the data snapshots and the health watch."""

    def __init__(self, gw: Any, store: ReleaseStore, *, backups: Callable[[], Any] = lambda: None,
                 monitoring: Callable[[], Any] = lambda: None, policy: Callable[[], Any] = lambda: None):
        self.gw = gw
        self.store = store
        self._backups = backups
        self._monitoring = monitoring
        self._policy = policy
        self._probes: dict[str, tuple[float, dict]] = {}
        self._suggested: set[str] = set()
        self._lock = threading.Lock()
        # Automatic app updates (appstore/autoupdate.py, set by routers/app_autoupdate.py), or None.
        self.auto: Any = None

    # ---- which release a rollback returns to ---------------------------------------------------
    def releases(self, app_id: str) -> tuple[Release | None, list[Release]]:
        """(the running release, every kept release). The running one is the current record only while the
        app runs exactly that bundle; an app installed before releases were kept has none."""
        cur, rels = self.store.load(app_id)
        runtime = self.gw.repo.get_runtime(app_id)
        current = next((r for r in rels if r.revision == cur), None)
        if current is None or runtime is None or runtime.bundle_sha256 != current.bundle_sha256:
            return None, rels
        return current, rels

    def pick(self, app_id: str, to_revision: int | None) -> tuple[Release | None, Release | None, str | None]:
        """(running release, target release, why there is none)."""
        current, rels = self.releases(app_id)
        if current is None:
            return None, None, (f"no earlier release of {app_id!r} is kept on this box: releases are kept from the first "
                                "install or update made with app rollback, and the version running now came before")
        older = [r for r in rels if r.revision < current.revision]
        if to_revision is not None:
            target = next((r for r in older if r.revision == to_revision), None)
            if target is None:
                return current, None, f"release {to_revision} of {app_id!r} is not an earlier kept release"
            return current, target, None
        if not older:
            return current, None, f"no earlier release of {app_id!r} is kept on this box"
        return current, older[-1], None

    def target(self, app_id: str, params: dict) -> tuple[AppEntry | None, dict | None, str | None]:
        """ActionService hook: (kept copy to run, plan facts, problem) for app.rollback."""
        _, target, why = self.pick(app_id, params.get("to_revision"))
        if target is None:
            return None, None, why
        entry = self.store.entry(app_id, target, getattr(self.gw.catalog, "_box_scan", None))
        if entry is None:
            return None, None, f"the kept copy of release {target.revision} of {app_id!r} is missing or damaged"
        data = target.data or {}
        facts = {"revision": target.revision, "settings": dict(target.settings), "data_tag": target.data_tag(),
                 "data_taken_at": data.get("taken_at"),
                 "data_reason": data.get("reason") if data else "no snapshot was taken before the update"}
        return entry, facts, None

    def problem(self, app_id: str, params: dict) -> str | None:
        """ActionService hook: why this rollback cannot run as asked (restore_data with nothing to restore)."""
        if not params.get("restore_data"):
            return None
        _, target, why = self.pick(app_id, params.get("to_revision"))
        if target is None:
            return why
        if target.data_tag() is None:
            reason = (target.data or {}).get("reason") or "no snapshot was taken before the update"
            return f"the data from before the update cannot be restored: {reason}"
        if self._agent() is None:
            return "the data from before the update cannot be restored: the box's backup agent is not running"
        return None

    # ---- data snapshots ----------------------------------------------------------------------
    def _agent(self):
        svc = self._backups()
        return getattr(svc, "agent", None) if svc is not None else None

    def _volumes(self, app_id: str) -> list[dict]:
        svc = self._backups()
        kube = getattr(svc, "kube", None)
        if kube is None:
            return []
        ns = f"app-{app_id}"
        return [{"namespace": ns, "claim": p["claim"], "volume": p["volume"]} for p in kube.pvcs(ns) if p.get("volume")]

    def data_support(self, app_id: str, *, fresh: bool = False) -> dict:
        """{"available": bool, "reason"}: can this app's data get a snapshot now. Cached a minute (plans read it)."""
        now = time.monotonic()
        with self._lock:
            hit = self._probes.get(app_id)
        if hit is not None and not fresh and now - hit[0] < PROBE_TTL_S:
            return hit[1]
        out = self._probe(app_id)
        with self._lock:
            self._probes[app_id] = (now, out)
        return out

    def _probe(self, app_id: str) -> dict:
        app = self.gw.catalog.get(app_id)
        if app is not None and isinstance((app.manifest.get("spec") or {}).get("browser"), dict):
            return {"available": False, "reason": "data snapshots are not taken for browser apps (each person's "
                                                  "browser keeps its own profile)"}
        agent = self._agent()
        if agent is None:
            return {"available": False, "reason": "the box's backup agent is not running; it keeps app data snapshots"}
        try:
            vols = self._volumes(app_id)
        except Exception as exc:  # noqa: BLE001 (a kubectl failure is shown, never fatal)
            return {"available": False, "reason": f"the app's volumes could not be listed ({exc.__class__.__name__})"}
        if not vols:
            return {"available": False, "reason": "the app keeps no data volumes"}
        try:
            res = agent.job("backup.volumes.probe", {"app_id": app_id, "volumes": vols}, timeout=15) or {}
        except Exception as exc:  # noqa: BLE001
            return {"available": False, "reason": f"the backup agent did not answer ({exc})"[:300]}
        return {"available": bool(res.get("available")), "reason": res.get("reason") or None}

    def data_note(self, app_id: str) -> str:
        """ActionService hook: the data line of an update plan (shown, not hashed)."""
        current, _ = self.releases(app_id)
        if current is None:
            return ("Data: no snapshot is taken. The version running now was installed before OneMind kept releases, so "
                    "it cannot be rolled back to; from this update on the app can be.")
        support = self.data_support(app_id)
        if support["available"]:
            return ("Data: the app is stopped for a moment and a copy-on-write snapshot of its data is taken first, so a "
                    "rollback can bring this data back.")
        return (f"Data: no snapshot is taken ({support['reason']}). A rollback can return the app's code and settings, "
                "not its data.")

    def data_step(self, a: Action, app: AppEntry) -> Callable[[list[dict]], str | None] | None:
        """ActionService hook: what runs while the app is stopped (lifecycle.ExecContext.data_step), or None."""
        if a.type == "app.update":
            return self._snapshot_step(a, app)
        if a.type == "app.rollback" and a.params.get("restore_data"):
            return self._restore_step(a, app)
        return None

    def _set_data(self, app_id: str, revision: int, data: dict) -> list[str]:
        """Record data on a release; returns the snapshot tags it replaces."""
        replaced: list[str] = []

        def change(cur, rels):
            for r in rels:
                if r.revision == revision:
                    old = r.data_tag()
                    if old and old != data.get("tag"):
                        replaced.append(old)
                    r.data = data
            return cur
        self.store.update(app_id, change)
        return replaced

    def _forget(self, app_id: str, tags: list[str], action_id: str | None, *, everything: bool = False) -> None:
        agent = self._agent()
        if agent is None or (not tags and not everything) or not action_id:
            return
        params = {"app_id": app_id, **({"all": True} if everything else {"tags": tags})}
        try:
            agent.job("backup.volumes.forget", params, action_id=action_id, timeout=120)
        except Exception:  # best effort: a left-over snapshot only costs disk space; the next forget retries
            log.exception("could not forget data snapshots of %s", app_id)

    def _snapshot_step(self, a: Action, app: AppEntry) -> Callable[[list[dict]], str | None] | None:
        current, _ = self.releases(app.id)
        if current is None:
            return None
        support = self.data_support(app.id, fresh=True)
        if not support["available"]:
            self._set_data(app.id, current.revision, {"available": False, "reason": support["reason"]})
            return None
        agent = self._agent()
        tag = f"r{current.revision}-pre-{_stamp(self.gw.clock())}"

        def step(steps: list[dict]) -> str | None:
            try:
                vols = self._volumes(app.id)
                res = agent.job("backup.volumes.snapshot", {"app_id": app.id, "volumes": vols, "tag": tag},
                                action_id=a.id, timeout=3600) or {}
            except Exception as exc:  # noqa: BLE001
                steps.append({"data": "snapshot failed", "error": str(exc)[:300]})
                return f"the snapshot of the app's data before the update failed ({str(exc)[:200]})"
            if not res.get("available"):
                steps.append({"data": "no snapshot", "reason": res.get("reason")})
                self._set_data(app.id, current.revision, {"available": False, "reason": res.get("reason")})
                return None  # the plan said a snapshot would be taken; the update still runs, recorded honestly
            steps.append({"data": "snapshot taken", "tag": tag, "volumes": len(vols)})
            old = self._set_data(app.id, current.revision, {"available": True, "tag": tag,
                                                             "taken_at": iso(self.gw.clock())})
            self._forget(app.id, old, a.id)
            self.gw.audit.append("app.data.snapshot", None, a.id, {"app_id": app.id, "release": current.revision,
                                                                   "tag": tag, "volumes": len(vols)})
            return None
        return step

    def _restore_step(self, a: Action, app: AppEntry) -> Callable[[list[dict]], str | None] | None:
        current, target, why = self.pick(app.id, a.params.get("to_revision"))
        agent = self._agent()

        def step(steps: list[dict]) -> str | None:
            if target is None or current is None:
                return f"the data was not restored: {why}"
            tag = target.data_tag()
            if tag is None or agent is None:
                return "the data was not restored: no snapshot or no backup agent"
            keep = f"r{current.revision}-replaced-{_stamp(self.gw.clock())}"
            try:
                vols = self._volumes(app.id)
                res = agent.job("backup.volumes.restore", {"app_id": app.id, "volumes": vols, "tag": tag,
                                                           "keep_tag": keep}, action_id=a.id, timeout=3600) or {}
            except Exception as exc:  # noqa: BLE001
                steps.append({"data": "restore failed", "error": str(exc)[:300]})
                return f"the data was not restored ({str(exc)[:200]})"
            if not res.get("available"):
                return f"the data was not restored: {res.get('reason')}"

            def mark(cur, rels):
                for r in rels:
                    if r.revision == current.revision:
                        r.rolled_back = {**(r.rolled_back or {}), "data_tag": keep}
                return cur
            self.store.update(app.id, mark)
            steps.append({"data": "restored", "from": tag, "kept_current_as": keep, "volumes": len(vols)})
            self.gw.audit.append("app.data.restored", None, a.id, {"app_id": app.id, "from": tag, "kept": keep,
                                                                   "release": target.revision})
            return None
        return step

    # ---- after an action ------------------------------------------------------------------------
    def after_dispatch(self, a: Action, outcome: str) -> None:
        app_id = a.params.get("app_id")
        if not isinstance(app_id, str):
            return
        if a.type == "app.delete_data" and outcome == "succeeded":
            self._forget(app_id, [], a.id, everything=True)  # deleted data must not live on in a snapshot
            self.store.drop_app(app_id)
            return
        if outcome != "succeeded":
            return
        if a.type in ("app.install", "app.update"):
            self._keep(a, app_id)
        elif a.type == "app.rollback":
            self._rolled_back(a, app_id)

    def _keep(self, a: Action, app_id: str) -> None:
        app = self.gw.catalog.get(app_id)
        obj = ((a.plan or {}).get("objects") or [{}])[0] or {}
        approved = obj.get("bundle_sha256")
        if app is None or not approved:
            return
        runtime = self.gw.repo.get_runtime(app_id)
        md = app.manifest.get("metadata") or {}
        rel = Release(revision=0, version=str(md["version"]) if md.get("version") is not None else None,
                      bundle_sha256=approved, images=list(obj.get("images") or plan_images(app)),
                      settings=dict(runtime.settings) if runtime else {}, tier=app.manifest_tier,
                      recorded_at=iso(self.gw.clock()), action_id=a.id, installed_by=a.type,
                      scan=_scan_to_json(app.scan))
        try:
            dropped = self.store.keep(app, rel)
        except (OSError, ValueError, TypeError) as exc:
            log.warning("app %s: release not kept: %s", app_id, exc)
            self.gw.audit.append("app.release.not_kept", None, a.id, {"app_id": app_id, "reason": str(exc)[:300]})
            return
        self.gw.audit.append("app.release.kept", None, a.id, {"app_id": app_id, "release": rel.revision,
                                                              "version": rel.version, "bundle_sha256": approved})
        tags = [t for r in dropped for t in r.tags()]
        self._forget(app_id, tags, a.id)

    def _rolled_back(self, a: Action, app_id: str) -> None:
        obj = ((a.plan or {}).get("objects") or [{}])[0] or {}
        to = obj.get("to_revision")
        if not isinstance(to, int):
            return

        def change(cur, rels):
            for r in rels:
                if r.revision == cur:
                    r.rolled_back = {**(r.rolled_back or {}), "at": iso(self.gw.clock()), "action_id": a.id}
            return to
        self.store.update(app_id, change)

    # ---- automatic rollback ----------------------------------------------------------------------
    def observe(self, app_id: str, pods, nodes) -> None:
        """Monitoring observer (called after each pass looked at the app's pods). Reports no drift."""
        try:
            self.check(app_id)
        except Exception:  # never break the monitoring pass
            log.exception("automatic rollback check failed for %s", app_id)
        return None

    def check(self, app_id: str) -> str | None:
        """Act on an app updated in the last day that has not been healthy for the owner's minutes. Returns what
        was done ("notified", "requested", or "confirmed" for an automatic update that stayed healthy) or None.

        An update the auto-update rule made (appstore/autoupdate.py) is always rolled back when it stays unhealthy,
        whatever the owner's after_update_unhealthy says: that promise is what the owner turned on. Its health is
        the pods' readiness and, when the manifest declares one, its health path."""
        pol = self._policy()
        mode = getattr(pol, "after_update_unhealthy", "notify") if pol is not None else "notify"
        minutes = getattr(pol, "unhealthy_minutes", 10) if pol is not None else 10
        current, _ = self.releases(app_id)
        if current is None or current.installed_by != "app.update" or not current.action_id:
            return None
        auto = self.auto is not None and self.auto.made_by_rule(current.action_id)
        if auto:
            mode = "rollback"
        if mode == "off":
            return None
        now = self.gw.clock()
        updated = utc(datetime.fromisoformat(current.recorded_at.replace("Z", "+00:00")))
        if now - updated > WATCH_WINDOW:
            return None
        mon = self._monitoring()
        since = mon.not_ready_since(app_id) if mon is not None else None
        unhealthy: tuple[datetime, str] | None = None
        if since is not None and since >= updated - timedelta(seconds=60):
            unhealthy = (since, "its pods were not ready")
        if auto and current.action_id not in self._suggested:
            probed = self.auto.probe_failing(app_id, current.action_id, now)
            if probed is not None and (unhealthy is None or probed[0] < unhealthy[0]):
                unhealthy = probed
        if unhealthy is None or now - unhealthy[0] < timedelta(minutes=minutes):
            if auto and unhealthy is None and since is None and now - updated >= timedelta(minutes=minutes):
                return self.auto.confirm(app_id, current)
            return None
        if current.action_id in self._suggested:
            return None
        _, target, _ = self.pick(app_id, None)
        if target is None:
            return None
        self._suggested.add(current.action_id)
        data = {"app_id": app_id, "from_version": current.version or "?", "to_version": target.version or "?",
                "minutes": int((now - unhealthy[0]).total_seconds() // 60), "mode": mode}
        if not auto:
            self.gw.events.publish_event("app", "rollback_suggested", data, severity="warning",
                                         source_id="gateway:app-releases")
        if mode != "rollback":
            return "notified"
        why = f"{unhealthy[1]} for {data['minutes']} minutes after the update"
        req = ActionRequest.model_validate({
            "type": "app.rollback", "params": {"app_id": app_id},
            "idempotency_key": f"auto-rollback:{current.action_id}", "expires_at": iso(now + REQUEST_TTL)})
        if auto:  # before filing: the rule approves it at once, so the rollback may finish inside create()
            self.auto.expect_rollback(current.action_id, why)
        try:
            action, created = self.gw.actions.create(
                WATCHER, req, reason=f"not healthy for {data['minutes']} minutes since its update to {current.version}")
        except ApiError as exc:
            log.info("automatic rollback of %s not filed: %s", app_id, exc.message)
            if auto:
                self.auto.rollback_filed(None, data)
            return "notified"
        if created:
            self.gw.audit.append("app.rollback.proposed", None, action["id"], {
                "app_id": app_id, "from_version": current.version, "to_version": target.version, "state": action["state"]})
        if auto:
            self.auto.rollback_filed(action, data)
        return "requested"

    # ---- what the owner reads ----------------------------------------------------------------------
    def view(self, app_id: str) -> dict:
        current, rels = self.releases(app_id)
        _, target, why = self.pick(app_id, None)
        pol = self._policy()

        def row(r: Release) -> dict:
            data = r.data or None
            return {"revision": r.revision, "version": r.version, "bundle_sha256": r.bundle_sha256,
                    "images": list(r.images), "recorded_at": r.recorded_at, "installed_by": r.installed_by,
                    "current": current is not None and r.revision == current.revision,
                    "data_snapshot": None if data is None else {"available": bool(data.get("available")),
                                                                "taken_at": data.get("taken_at"),
                                                                "reason": data.get("reason")},
                    "rolled_back_at": (r.rolled_back or {}).get("at")}

        restore = {"available": False, "reason": why}
        if target is not None:
            p = self.problem(app_id, {"restore_data": True})
            restore = {"available": p is None, "reason": p.split(": ", 1)[-1] if p else None}
        return {
            "app_id": app_id, "current_revision": current.revision if current else None,
            "can_roll_back": target is not None, "reason": None if target is not None else why,
            "rollback_to": row(target) if target is not None else None, "data_rollback": restore,
            "auto_rollback": {"mode": getattr(pol, "after_update_unhealthy", "notify") if pol else "notify",
                              "unhealthy_minutes": getattr(pol, "unhealthy_minutes", 10) if pol else 10},
            "releases": [row(r) for r in reversed(rels)],
        }
