# SPDX-License-Identifier: Apache-2.0
"""Market 2.0 task 1: the box scans a catalogue app itself when its repository scan is stale.

Why: apps/<id>/scan.json is written by CI and committed. It goes stale after 7 days unless someone
merges the daily rescan PR, and then scan.py refuses the install (stale_precondition) even though
nothing about the app changed. Community sources and custom apps already get an on-box scan
(sources.py, custom.py); official catalogue apps did not.

What happens now, in plain words:
- when an owner (or an agent) requests app.install or app.update, and the app's record is missing or
  older than 7 days, the box runs its own scan: the sandbox rules on the manifests (static_scan) and
  the pinned Trivy Job on every image (imagescan.py);
- the result is stored per app together with the exact digest-pinned images it covered. The catalog
  uses it only while the app still runs exactly those images, so an image change needs a new scan;
- the gate itself does not change: approval still needs a "pass" at most 7 days old (scan.py), the
  owner still approves every install, a tier "blocked" app stays blocked, a licence that is not green
  still needs the owner in person, and a repository "fail" is never lifted by a box scan (pick_scan);
- a failed scan is stored and blocks with its reason ("2 fixable CRITICAL ..."). A scan that could
  not run is never stored ("an unreadable scan is no evidence") and the approval is refused with
  reason scan_unavailable and what went wrong.

Nothing here installs, approves or runs an app. Without an on-box scanner (the noop executor, or
appstore scanner "none") nothing changes at all.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any

from ..catalog import AppEntry
from ..errors import ApiError
from ..scan import MAX_AGE, ScanRecord, scan_problem
from .sources import static_scan
from .store import AppStoreRepository, BoxScan

if TYPE_CHECKING:
    from .service import AppStore

log = logging.getLogger("onemind.appstore.boxscan")

ROWS_TTL_S = 10.0  # rows are re-read at most this often (and at once after this process writes one)
SCANNED_TYPES = ("app.install", "app.update")


class BoxScans:
    """The box's own scan records for official catalogue apps, and the scan run before an approval."""

    def __init__(self, store: AppStore, repo: AppStoreRepository, clock: Callable[[], float] = time.monotonic):
        self.store, self.repo, self._clock = store, repo, clock
        self._rows: dict[str, BoxScan] | None = None
        self._read_at = 0.0
        self._lock = threading.Lock()

    # ---- reading (Catalog.box_scans) -------------------------------------------------------------
    def rows(self) -> dict[str, BoxScan]:
        with self._lock:
            if self._rows is None or self._clock() - self._read_at > ROWS_TTL_S:
                self._rows, self._read_at = self.repo.box_scans(), self._clock()
            return self._rows

    def record_for(self, entry: AppEntry) -> ScanRecord | None:
        """The box record for `entry`, or None when there is none for the images it runs now.

        The images are read from the manifests on every call (never cached): a manifest edit that
        swaps a digest must never inherit the old digest's pass."""
        row = self.rows().get(entry.id)
        if row is None or type(entry) is not AppEntry:
            return None
        problems, images = static_scan(entry)
        if problems or tuple(images) != row.images:
            return None
        return ScanRecord(scanned_at=row.scanned_at, result=row.result, origin="box",
                          reason=(row.reason or "the on-box scan computed fail") if row.result == "fail" else None)

    # ---- scanning (an app check, before request and before approval) -----------------------------
    def needs_scan(self, app: AppEntry, now: datetime) -> bool:
        gw = self.store.gw
        if gw.skip_scan or type(app) is not AppEntry or app.id in gw.catalog.system_ids():
            return False  # community and custom apps have their own records; system apps ship scanned
        if (app.manifest.get("metadata") or {}).get("tier") == "blocked":
            return False  # only a human lifts it (contract 9.4); a scan never does
        if not callable(getattr(self.store.image_scanner, "scan_images", None)):
            return False  # no on-box scanner: exactly the behaviour before Market 2.0
        current = app.scan
        if scan_problem(app.id, current, now) is None:
            return False  # a fresh pass already
        if current is not None and current.result == "fail":
            # A repository fail stays (pick_scan). A box fail stands for 7 days, then the box looks again.
            return current.origin == "box" and now - current.scanned_at > MAX_AGE
        return True

    def ensure(self, action_type: str, app: AppEntry, phase: str) -> None:
        if action_type not in SCANNED_TYPES:
            return
        now = self.store.gw.clock()
        if not self.needs_scan(app, now):
            return
        scanner: Any = self.store.image_scanner
        problems, images = static_scan(app)
        if problems:
            result, detail, entries = "unavailable", "the box cannot read the app's images: " + "; ".join(problems[:3]), []
        else:
            result, detail, entries = scanner.scan_images(images)
        audit = {"app_id": app.id, "phase": phase, "scanner": getattr(scanner, "name", "unknown"),
                 "images": len(images), "result": result}
        if result not in ("pass", "fail"):
            self.store.gw.audit.append("app.scan.unavailable", None, None, {**audit, "detail": str(detail)[:300]})
            if phase == "approve":
                raise ApiError(
                    409, "stale_precondition",
                    f"app {app.id!r} needs a fresh scan and the on-box scan could not run: {str(detail)[:300]}. "
                    "Nothing unscanned runs; try again when the scanner is back",
                    reason="scan_unavailable",
                )
            return  # the request is filed; the approval gate refuses it until a scan works
        self.repo.put_box_scan(BoxScan(
            app_id=app.id, images=tuple(images), result=result,
            reason=str(detail)[:600] if result == "fail" else None,
            entries=list(entries), scanner=str(getattr(scanner, "name", "unknown"))[:40], scanned_at=now,
        ))
        with self._lock:
            self._rows = None  # this process reads its own write at once
        self.store.gw.audit.append("app.scanned", None, None, audit)
        log.info("on-box scan of %s: %s (%d image(s))", app.id, result, len(images))
