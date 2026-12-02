# SPDX-License-Identifier: Apache-2.0
"""Market 3.0 task 3: the box scans a catalogue app itself when its CI scan record is stale.

This lands PR #1486 (M2-1) and Market 2.0 tasks 1 and 2 (docs: MARKET-3.md section 8, task 3).

Why: apps/<id>/scan.json is written by CI and committed. It goes stale after 7 days unless someone
merges the rescan PR, and then scan.py refuses the install (stale_precondition) although nothing about
the app changed. Community sources and custom apps already get an on-box scan; official apps did not.

What happens now, in plain words:
- when an owner (or an agent) requests or approves app.install or app.update and the app's record is
  missing or older than 7 days, the box scans every image the app's manifests pin by digest:
  resolve the digest for this machine's CPU (regctl), copy the image onto the box, then scan that copy
  in a pod with no network at all: Trivy for CVEs and secrets, a CycloneDX SBOM, and ClamAV for malware
  (imagescan.KubeJobImageScanner.scan_digest);
- the result is stored once per image digest and CPU arch (appstore_image_scans), with the SBOM. Two
  apps that run the same bytes share one record, and an app whose manifests name another digest has no
  record until that digest is scanned. A record is reused for 7 days, then the digest is scanned again;
- the gate itself does not change: approval still needs a "pass" at most 7 days old (scan.py), the
  owner still approves every install, a tier "blocked" app stays blocked, a licence that is not green
  still needs the owner in person, and a repository "fail" is never lifted by a box scan (pick_scan);
- a failed scan (fixable CRITICAL, a secret, malware) is stored and blocks with its reason. A scan
  that could not finish is never stored ("an unreadable scan is no evidence") and the approval is
  refused with reason scan_unavailable and what went wrong.

Nothing here installs, approves or runs an app. Without an on-box scanner (the noop executor, or
appstore scanner "none") nothing changes at all.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..catalog import AppEntry
from ..errors import ApiError
from ..scan import MAX_AGE, ScanRecord, scan_problem
from . import provenance as prov
from .imagescan import host_arch
from .sources import static_scan
from .store import AppStoreRepository, ImageScan

if TYPE_CHECKING:
    from .service import AppStore

log = logging.getLogger("onemind.appstore.boxscan")

ROWS_TTL_S = 10.0  # rows are re-read at most this often (and at once after this process writes one)
SCANNED_TYPES = ("app.install", "app.update")


def _digest(ref: str) -> str:
    return ref.rsplit("@", 1)[-1]


def app_record(rows: list[ImageScan]) -> ScanRecord:
    """One app's box record from the records of the digests it runs: any fail fails it, and a pass is
    as old as its oldest image scan. ClamAV ran on every image, so the malware count is known."""
    infected = sum(int((r.entry.get("clamav") or {}).get("infected") or 0) for r in rows)
    failed = [r for r in rows if r.result == "fail"]
    if failed:
        reason = "; ".join(r.reason or f"{r.ref.split('@')[0]}: failed" for r in failed)[:600]
        return ScanRecord(scanned_at=max(r.scanned_at for r in failed), result="fail", reason=reason,
                          malware=infected, origin="box")
    return ScanRecord(scanned_at=min(r.scanned_at for r in rows), result="pass", malware=infected, origin="box")


class BoxScans:
    """This box's scan records for official catalogue apps, and the scan run before an approval."""

    def __init__(self, store: AppStore, repo: AppStoreRepository, clock: Callable[[], float] = time.monotonic):
        self.store, self.repo, self._clock = store, repo, clock
        self._rows: dict[tuple[str, str], ImageScan] | None = None
        self._read_at = 0.0
        self._lock = threading.Lock()
        self._claims: dict[Path, tuple[dict[str, prov.Claim], str | None]] = {}

    def arch(self) -> str:
        return str(getattr(self.store.image_scanner, "arch", "") or host_arch())

    def claims(self, app: AppEntry) -> tuple[dict[str, prov.Claim], str | None]:
        """Market 3.0 task 6: the P1 claims and trust root of the signed release the app came from. A release
        folder never changes once activated (a new one gets a new version), so this is read once per folder."""
        if app.dir not in self._claims:
            self._claims[app.dir] = prov.release_claims(app.dir, self.store.gw.catalog.channel_dir)
        return self._claims[app.dir]

    # ---- reading (Catalog.box_scans) -------------------------------------------------------------
    def rows(self) -> dict[tuple[str, str], ImageScan]:
        with self._lock:
            if self._rows is None or self._clock() - self._read_at > ROWS_TTL_S:
                self._rows, self._read_at = self.repo.image_scans(), self._clock()
            return self._rows

    def record_for(self, entry: AppEntry) -> ScanRecord | None:
        """The box record for the digests `entry` names now, or None when one of them has no record.

        The images are read from the manifests on every call (never cached): a manifest edit that
        swaps a digest must never inherit the old digest's pass."""
        rows = self.rows()
        if not rows or type(entry) is not AppEntry:
            return None  # no box scan yet: GET /v1/apps does not read every app's manifests for nothing
        problems, images = static_scan(entry)
        if problems or not images:
            return None
        arch = self.arch()
        found = [rows.get((_digest(ref), arch)) for ref in images]
        claims = self.claims(entry)[0]
        if any(r is None or not prov.covers(r.entry, claims.get(prov.repository(ref))) for r, ref in zip(found, images)):
            return None  # a digest not scanned yet, or not checked against the signer the release names now
        return app_record([r for r in found if r is not None])

    # ---- scanning (an app check, before request and before approval) -----------------------------
    def needs_scan(self, app: AppEntry, now: datetime) -> bool:
        gw = self.store.gw
        if gw.skip_scan or type(app) is not AppEntry or app.id in gw.catalog.system_ids():
            return False  # community and custom apps have their own records; system apps ship scanned
        if (app.manifest.get("metadata") or {}).get("tier") == "blocked":
            return False  # only a human lifts it (contract 9.4); a scan never does
        if not callable(getattr(self.store.image_scanner, "scan_digest", None)):
            return False  # no on-box scanner: exactly the behaviour before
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
        name, arch = str(getattr(scanner, "name", "unknown"))[:40], self.arch()
        problems, images = static_scan(app)
        rows, scanned, problem = self.rows(), [], None
        claims, trusted_root = self.claims(app)
        if problems or not images:
            problem = "the box cannot read the app's images: " + ("; ".join(problems[:3]) or "the manifests name no image")
        for ref in [] if problem else images:
            row, claim = rows.get((_digest(ref), arch)), claims.get(prov.repository(ref))
            if row is not None and now - row.scanned_at <= MAX_AGE and prov.covers(row.entry, claim):
                continue  # this digest was scanned (and its signer checked) on this box within 7 days; a fail stands
            extra = {"claim": claim, "trusted_root": trusted_root} if claim else {}
            result, detail, rec = scanner.scan_digest(ref, arch, **extra)
            if result not in ("pass", "fail") or not rec:
                problem = f"{ref.split('@')[0]}: {detail}"
                break
            self.repo.put_image_scan(ImageScan(
                digest=_digest(ref), arch=arch, ref=ref, arch_digest=rec["arch_digest"], result=result,
                reason=str(detail)[:600] if result == "fail" else None, entry=rec["entry"], scanner=name,
                scanned_at=now,
            ), rec.get("sbom"))
            scanned.append(result)
        with self._lock:
            self._rows = None  # this process reads its own writes at once
        audit = {"app_id": app.id, "phase": phase, "scanner": name, "arch": arch, "images": len(images)}
        if scanned:
            self.store.gw.audit.append("app.scanned", None, None, {**audit, "scanned": len(scanned),
                                                                   "result": "fail" if "fail" in scanned else "pass"})
            log.info("on-box scan of %s: %d image(s) scanned", app.id, len(scanned))
        if problem is None:
            return
        self.store.gw.audit.append("app.scan.unavailable", None, None, {**audit, "detail": problem[:300]})
        if phase == "approve":
            raise ApiError(
                409, "stale_precondition",
                f"app {app.id!r} needs a fresh scan and the on-box scan could not finish: {problem[:300]}. "
                "Nothing unscanned runs; try again when the scanner is back",
                reason="scan_unavailable",
            )
