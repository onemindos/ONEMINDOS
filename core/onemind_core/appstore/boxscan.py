# SPDX-License-Identifier: Apache-2.0
"""Market 2.0 task 1: the box scans a catalogue app itself when its gate scan has gone stale.

Why: the gate (scan.py) refuses an install unless the app has a passing scan at most 7 days old.
That scan is apps/<id>/scan.json, written by CI and shipped in the image, so on a real box it goes
stale a week after the image was built, and almost every catalogue install is refused as
stale_precondition. The rule is right; the record is fed from the wrong place.

What this module does, in plain words:
- when someone asks to install or update a catalogue app whose gate scan is stale, the box starts
  its own scan of the app's exact digest-pinned images in the background (the pinned Trivy Job in
  imagescan.py). The owner can also start one (POST /v1/apps/{id}/scan, `onemind apps scan`);
- the result is kept per app and per image set (the digests), so a new digest never inherits an
  old verdict;
- the approval check then reads the newest evidence: a box pass refreshes a gate pass, a box fail
  blocks with its reason.

What it never does (every existing safety rule stays):
- a box pass only refreshes a gate pass for the same image digests. The gate also ran ClamAV, the
  licence check and the smoke test on those bytes; the box re-checks vulnerabilities and secrets
  with today's database. An app with no gate pass, a failed gate scan, or changed digests is not
  unblocked by a box scan (ClamAV on the box is Market 2.0 task 2);
- a box fail always blocks, whatever the gate file says, and the refusal names the findings;
- a scan that could not finish (no scanner, a Job error) is never stored as evidence: it is shown
  as the reason and the gate stays closed;
- it installs and approves nothing. The install is still the owner's approval of an app.install,
  with the tier, licence and owner-override rules unchanged.
"""

from __future__ import annotations

import hashlib
import logging
import threading
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from typing import TYPE_CHECKING, Any

from ..catalog import AppEntry
from ..scan import ScanRecord, scan_problem
from .sources import static_scan
from .store import BoxScan

if TYPE_CHECKING:
    from .service import AppStore

log = logging.getLogger("onemind.boxscan")


def images_sha(images: list[str]) -> str:
    return hashlib.sha256("\n".join(sorted(set(images))).encode()).hexdigest()


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="onemind-box-scan", daemon=True).start()


class BoxScans:
    def __init__(self, store: AppStore):
        self.store = store  # image_scanner and repo are read from it on each use (tests swap the scanner)
        self.spawn: Callable[[Callable[[], None]], None] = _spawn
        self._lock = threading.Lock()
        self._running: set[str] = set()
        self._errors: dict[str, tuple[str, datetime]] = {}  # app id -> (why the last box scan did not finish, when)

    # ---- what the box knows ---------------------------------------------------------------------
    @staticmethod
    def covers(app: AppEntry) -> bool:
        """Only official catalogue apps: community sources and custom apps keep their own on-box scans."""
        return type(app) is AppEntry

    def images(self, app: AppEntry) -> tuple[list[str], list[str]]:
        """(problems, sorted digest-pinned images) read from the app's manifests as data."""
        problems, images = static_scan(app)
        return problems, sorted(set(images))

    def refusal(self, app: AppEntry) -> str | None:
        """Why the box will not scan this app, or None when a box scan can count."""
        if not self.covers(app):
            return f"app {app.id!r} comes from a community source or a Git repository; it has its own on-box scan"
        if (app.manifest.get("metadata") or {}).get("tier") == "blocked":
            return f"app {app.id!r} is tier blocked; a human has to review it first"
        if getattr(self.store.image_scanner, "name", "none") == "none":
            return "no on-box image scanner is installed on this box"
        gate = app.scan
        if gate is None:
            return (f"app {app.id!r} has no scan record from the full app gate (malware, licence and smoke checks); "
                    "a box scan refreshes only images the gate passed")
        if gate.result != "pass":
            return f"app {app.id!r} failed its last full gate scan; a box scan cannot lift that"
        problems, images = self.images(app)
        if problems:
            return f"the manifests of {app.id!r} fail the sandbox checks: {'; '.join(problems[:3])}"[:300]
        if gate.images is None or list(gate.images) != images:
            return f"the images of {app.id!r} changed since its gate scan; the new digests need the full gate"
        return None

    def _box(self, app: AppEntry, rows: dict[tuple[str, str], BoxScan] | None = None) -> BoxScan | None:
        problems, images = self.images(app)
        if problems:
            return None
        key = (app.id, images_sha(images))
        rows = self.store.repo.box_scans({app.id}) if rows is None else rows
        return rows.get(key)

    def effective(self, app: AppEntry, rows: dict[tuple[str, str], BoxScan] | None = None) -> ScanRecord | None:
        """The scan record the gate reads: the newest evidence, failing closed."""
        gate = app.scan
        if not self.covers(app):
            return gate
        box = self._box(app, rows)
        if box is not None and box.result == "fail":  # a box fail always wins, whatever the gate file says
            return ScanRecord(scanned_at=box.scanned_at, result="fail", reason=f"on-box scan: {box.detail}"[:600],
                              licence=gate.licence if gate else None, images=tuple(box.images), scanned_by="box")
        if (box is None or gate is None or gate.result != "pass" or gate.images is None
                or list(gate.images) != sorted(box.images) or box.scanned_at <= gate.scanned_at):
            return gate
        # Same bytes the gate passed, re-checked today: the gate's licence, malware and quality evidence still holds.
        return replace(gate, scanned_at=box.scanned_at, scanned_by="box")

    def overlay(self, apps: dict[str, AppEntry]) -> dict[str, ScanRecord | None]:
        """For GET /v1/apps: the apps whose effective record is a box record (one query for all)."""
        rows = self.store.repo.box_scans()
        out: dict[str, ScanRecord | None] = {}
        for app_id in {a for a, _ in rows}:
            app = apps.get(app_id)
            if app is not None and self.covers(app):
                rec = self.effective(app, rows)
                if rec is not None and rec.scanned_by == "box":
                    out[app_id] = rec
        return out

    def problem(self, app: AppEntry, now: datetime) -> str | None:
        """scan.py's refusal on the effective record, plus what the box is doing about it."""
        rec = self.effective(app)
        problem = scan_problem(app.id, rec, now)
        if problem is None or not self.covers(app):
            return problem
        if rec is not None and rec.scanned_by == "box" and rec.reason:
            problem = f"{problem}: {rec.reason}"
        with self._lock:
            running, error = app.id in self._running, self._errors.get(app.id)
        if running:
            return f"{problem}; an on-box scan is running now, approve again when it finishes"
        if error is not None:
            return f"{problem}; the on-box scan could not finish: {error[0]}"
        return problem

    def view(self, app: AppEntry) -> dict[str, Any]:
        box = self._box(app) if self.covers(app) else None
        rec = self.effective(app)
        with self._lock:
            running, error = app.id in self._running, self._errors.get(app.id)
        return {
            "app_id": app.id,
            "state": "running" if running else "idle",
            "scanner": getattr(self.store.image_scanner, "name", "none"),
            "refusal": self.refusal(app),
            "last": None if box is None else {
                "result": box.result, "scanned_at": _iso(box.scanned_at), "detail": box.detail,
                "images": box.images, "scanner": box.scanner,
            },
            "last_error": error[0] if error else None,
            "scan": rec.summary() if rec is not None else None,
            "scanned_by": rec.scanned_by if rec is not None else None,
            "problem": scan_problem(app.id, rec, self.store.gw.clock()),
        }

    # ---- running a scan -------------------------------------------------------------------------
    def on_request(self, app: AppEntry) -> None:
        """An install or update was requested: scan now if the gate would refuse a stale record."""
        if self.refusal(app) is not None:
            return
        rec = self.effective(app)
        if scan_problem(app.id, rec, self.store.gw.clock()) is None:
            return  # fresh pass (nothing to do) or a fail (a rescan is the owner's explicit choice)
        self.start(app, "action request")

    def start(self, app: AppEntry, why: str) -> bool:
        """Start a background scan unless one is running for this app. False when one already was."""
        _, images = self.images(app)
        with self._lock:
            if app.id in self._running:
                return False
            self._running.add(app.id)
        try:
            self.spawn(lambda: self._run(app, images, why))
        except Exception:
            with self._lock:
                self._running.discard(app.id)
            raise
        return True

    def _run(self, app: AppEntry, images: list[str], why: str) -> None:
        scanner = self.store.image_scanner
        name = str(getattr(scanner, "name", "unknown"))
        entries: list[dict] = []
        try:
            if hasattr(scanner, "scan_images"):
                result, detail, entries = scanner.scan_images(images)
            else:
                result, detail = scanner.scan(images)
        except Exception as exc:  # a crashed scanner is no evidence
            log.exception("box scan of %s crashed", app.id)
            result, detail = "unavailable", f"the scanner stopped with {exc.__class__.__name__}"
        now = self.store.gw.clock()
        try:
            if result in ("pass", "fail"):
                self.store.repo.put_box_scan(BoxScan(app.id, images_sha(images), result, images, list(entries or []),
                                                     str(detail)[:300], name, now))
                with self._lock:
                    self._errors.pop(app.id, None)
            else:
                with self._lock:
                    self._errors[app.id] = (str(detail)[:300] or "the scanner gave no reason", now)
            self.store.gw.audit.append("app.scan.box", None, None, {
                "app_id": app.id, "result": result, "images": len(images), "scanner": name, "why": why,
            })
        finally:
            with self._lock:
                self._running.discard(app.id)


def _iso(ts: datetime) -> str:
    return ts.isoformat().replace("+00:00", "Z")
