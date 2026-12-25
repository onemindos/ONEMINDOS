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
from ..vexkev import load_vex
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
    tri = [(r.entry.get("trivy") or {}) for r in rows]

    def n(t: dict, k: str) -> int:
        return int(t.get(k) or 0)

    findings = {
        "critical_fixable": sum(n(t, "critical_fixable") for t in tri), "critical": sum(n(t, "critical") for t in tri),
        "high": sum(n(t, "high") for t in tri),
        "high_fixable": sum(n(t, "high_fixable") for t in tri) if all("high_fixable" in t for t in tri) else None,
        "secrets": sum(int(r.entry.get("secrets") or 0) for r in rows), "other_fail": False,
        # Every CVE id found, also those a VEX statement suppressed: a KEV CVE is never hidden (N-02).
        "cves": sorted({str(c) for r in rows for k in ("cves", "vex_suppressed_cves") for c in r.entry.get(k) or []}),
    }
    failed = [r for r in rows if r.result == "fail"]
    if failed:
        reason = "; ".join(r.reason or f"{r.ref.split('@')[0]}: failed" for r in failed)[:600]
        return ScanRecord(scanned_at=max(r.scanned_at for r in failed), result="fail", reason=reason,
                          malware=infected, origin="box", findings=findings)
    return ScanRecord(scanned_at=min(r.scanned_at for r in rows), result="pass", malware=infected, origin="box",
                      findings=findings)


class BoxScans:
    """This box's scan records for official catalogue apps, and the scan run before an approval."""

    def __init__(self, store: AppStore, repo: AppStoreRepository, clock: Callable[[], float] = time.monotonic):
        self.store, self.repo, self._clock = store, repo, clock
        self._rows: dict[tuple[str, str], ImageScan] | None = None
        self._read_at = 0.0
        self._lock = threading.Lock()
        self._claims: dict[Path, tuple[dict[str, prov.Claim], str | None]] = {}

    def forget(self) -> None:
        with self._lock:
            self._rows = None  # the next read goes to the database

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
    def _stale(self, app: AppEntry, arch: str, now: datetime) -> bool:
        """True when a digest the app names has no record for `arch` from the last 7 days."""
        problems, images = static_scan(app)
        rows = self.rows()
        return bool(problems) or any((row := rows.get((_digest(ref), arch))) is None or now - row.scanned_at > MAX_AGE
                                     for ref in images)

    def _can_scan(self, app: AppEntry) -> bool:
        gw = self.store.gw
        if gw.skip_scan or type(app) is not AppEntry or app.id in gw.catalog.system_ids():
            return False  # community and custom apps have their own records; system apps ship scanned
        if (app.manifest.get("metadata") or {}).get("tier") == "blocked":
            return False  # only a human lifts it (contract 9.4); a scan never does
        if not callable(getattr(self.store.image_scanner, "scan_digest", None)):
            return False  # no on-box scanner: exactly the behaviour before
        return True

    def needs_scan(self, app: AppEntry, now: datetime, arch: str | None = None) -> bool:
        if not self._can_scan(app):
            return False
        current = app.scan
        if scan_problem(app.id, current, now) is None:
            # A fresh pass already. A box pass covers this box's CPU only, so the owner's machine's build is looked at too.
            return bool(arch) and arch != self.arch() and current.origin == "box" and self._stale(app, arch, now)
        if current is not None and current.result == "fail":
            # A repository fail stays (pick_scan). A box fail stands for 7 days, then the box looks again.
            return current.origin == "box" and now - current.scanned_at > MAX_AGE
        return True

    def rescan_on_request(self, app: AppEntry, scan: dict | None, now: datetime) -> bool:
        """Only offer a stale pass when approval cannot fall back to the offline release scan."""
        # Use the same summary the Market sees. Reading app.scan again can reparse every manifest.
        if not scan or scan["result"] != "pass" or not self._can_scan(app):
            return False
        if now - datetime.fromisoformat(scan["scanned_at"]) <= MAX_AGE:
            return False
        preloaded = self.store.gw.actions.preloaded
        idx = preloaded.index() if preloaded else None
        if idx is None or app.id not in idx.apps:
            return True  # no release scan to fall back to, so its manifests need not be read on every poll
        problems, images = static_scan(app)
        if problems or not images:
            return False
        facts = preloaded.facts(app.id, images, now)
        return not (facts and facts.get("installs_offline"))

    def ensure(self, action_type: str, app: AppEntry, phase: str, arch: str | None = None) -> None:
        """Scan what needs it before a request or approval. `arch` is the CPU of the machine the owner
        chose (Market 3.0 task 9): that build is resolved, copied and scanned as well, after this box's own
        (whose record the approval gate reads), and the approval needs both to pass."""
        if action_type not in SCANNED_TYPES:
            return
        now = self.store.gw.clock()
        if (arch and arch != self.arch() and type(app) is not AppEntry and not self.store.gw.skip_scan
                and app.id not in self.store.gw.catalog.system_ids()):
            # Second review N-04: a community, custom or Compose/Helm app has its own record, but that scan read
            # the hub's build only. The machine the owner picked runs its own CPU's build: scan that one too.
            self._ensure_target(app, phase, arch, now)
            return
        if not self.needs_scan(app, now, arch):
            current = app.scan  # a box pass covers this box's CPU; the owner's machine needs its own build to pass
            if (arch and arch != self.arch() and phase == "approve" and not self.store.gw.skip_scan
                    and current is not None and current.origin == "box" and current.result == "pass"):
                problems, images = static_scan(app)
                if not problems and images:
                    self._require_pass(app, images, arch)
            return
        scanner: Any = self.store.image_scanner
        name, own = str(getattr(scanner, "name", "unknown"))[:40], self.arch()
        arches = list(dict.fromkeys([own, arch or own]))
        if phase == "request":
            problems, images = static_scan(app)
            if not problems and self._preloaded_scan(app, images, arches[-1], now):
                # Alpha item 9: an app whose images all ship in this OS image installs offline, so asking for it must
                # not wait on the internet. The on-box scan needs the network (it resolves and copies the image, and
                # pulls the scanner on first use); on a box without it the request would sit until the scan Job's
                # deadline (train alpha-4: F47's POST /v1/actions timed out). A request runs nothing, and the
                # approval still scans first and judges the result (or the release scan) exactly as before.
                log.info("on-box scan of %s left to the approval: its images are preloaded", app.id)
                return
        if callable(getattr(scanner, "set_vex", None)):  # the release's mirrored publisher VEX (task 7)
            scanner.set_vex(load_vex(self.store.gw.catalog.release_dir()))
        problems, images = static_scan(app)
        rows, scanned, problem = self.rows(), [], None
        claims, trusted_root = self.claims(app)
        if problems or not images:
            problem = "the box cannot read the app's images: " + ("; ".join(problems[:3]) or "the manifests name no image")
        for ref, cpu in [] if problem else [(ref, cpu) for ref in images for cpu in arches]:
            row, claim = rows.get((_digest(ref), cpu)), claims.get(prov.repository(ref))
            if row is not None and now - row.scanned_at <= MAX_AGE and prov.covers(row.entry, claim):
                continue  # this digest was scanned (and its signer checked) for this CPU on this box within 7 days; a fail stands
            extra = {"claim": claim, "trusted_root": trusted_root} if claim else {}
            result, detail, rec = scanner.scan_digest(ref, cpu, **extra)
            if result not in ("pass", "fail") or not rec:
                problem = f"{ref.split('@')[0]} ({cpu}): {detail}"
                break
            self.repo.put_image_scan(ImageScan(
                digest=_digest(ref), arch=cpu, ref=ref, arch_digest=rec["arch_digest"], result=result,
                reason=str(detail)[:600] if result == "fail" else None, entry=rec["entry"], scanner=name,
                scanned_at=now,
            ), rec.get("sbom"))
            scanned.append(result)
        with self._lock:
            self._rows = None  # this process reads its own writes at once
        audit = {"app_id": app.id, "phase": phase, "scanner": name, "arch": ",".join(arches), "images": len(images)}
        if scanned:
            self.store.gw.audit.append("app.scanned", None, None, {**audit, "scanned": len(scanned),
                                                                   "result": "fail" if "fail" in scanned else "pass"})
            log.info("on-box scan of %s: %d image(s) scanned", app.id, len(scanned))
        if problem is None:
            if len(arches) > 1 and phase == "approve":
                self._require_pass(app, images, arches[1])
            return
        self.store.gw.audit.append("app.scan.unavailable", None, None, {**audit, "detail": problem[:300]})
        if phase == "approve" and self._preloaded_scan(app, images, arches[-1], now):
            # Alpha item 9: every image ships in this OS image and the release shipped a passing scan for exactly
            # those digests. The box could not rescan (no internet, or no scanner database), so the approval gate
            # judges the release scan (ActionService._release_scan), which may still ask the owner to confirm it.
            log.info("on-box scan of %s could not finish; its images are preloaded, the release scan decides", app.id)
            return
        if phase == "approve":
            raise ApiError(
                409, "stale_precondition",
                f"app {app.id!r} needs a fresh scan and the on-box scan could not finish: {problem[:300]}. "
                "Nothing unscanned runs; try again when the scanner is back",
                reason="scan_unavailable",
            )

    def _preloaded_scan(self, app: AppEntry, images: list[str], arch: str, now: datetime) -> bool:
        """True when all of the app's images ship in this OS image for `arch` with the release's scan for them."""
        preloaded = getattr(getattr(self.store.gw, "actions", None), "preloaded", None)
        if preloaded is None or not images:
            return False
        facts = preloaded.facts(app.id, images, now, arch if arch != self.arch() else None) or {}
        return bool(facts.get("installs_offline") and facts.get("scan"))

    def _ensure_target(self, app: AppEntry, phase: str, arch: str, now: datetime) -> None:
        """Scan the `arch` build of every image of an app that is not an official catalogue app (its own
        record covers the hub's build only), and at approval require that build to pass as well."""
        scanner: Any = self.store.image_scanner
        name = str(getattr(scanner, "name", "unknown"))[:40]
        problems, images = static_scan(app)
        problem = None
        if problems:
            problem = "the box cannot read the app's images: " + "; ".join(problems[:3])
        elif images and not callable(getattr(scanner, "scan_digest", None)):
            problem = f"this box has no scanner that can read the {arch} build"
        rows, scanned = self.rows(), []
        for ref in [] if problem else images:
            row = rows.get((_digest(ref), arch))
            if row is not None and now - row.scanned_at <= MAX_AGE:
                continue
            result, detail, rec = scanner.scan_digest(ref, arch)
            if result not in ("pass", "fail") or not rec:
                problem = f"{ref.split('@')[0]} ({arch}): {detail}"
                break
            self.repo.put_image_scan(ImageScan(
                digest=_digest(ref), arch=arch, ref=ref, arch_digest=rec["arch_digest"], result=result,
                reason=str(detail)[:600] if result == "fail" else None, entry=rec["entry"], scanner=name,
                scanned_at=now,
            ), rec.get("sbom"))
            scanned.append(result)
        with self._lock:
            self._rows = None
        audit = {"app_id": app.id, "phase": phase, "scanner": name, "arch": arch, "images": len(images)}
        if scanned:
            self.store.gw.audit.append("app.scanned", None, None, {**audit, "scanned": len(scanned),
                                                                   "result": "fail" if "fail" in scanned else "pass"})
        if problem is not None:
            self.store.gw.audit.append("app.scan.unavailable", None, None, {**audit, "detail": problem[:300]})
            if phase == "approve":
                raise ApiError(409, "stale_precondition",
                               f"app {app.id!r} runs on a {arch} machine and the box could not scan that build: "
                               f"{problem[:300]}. Nothing unscanned runs", reason="scan_unavailable")
            return
        if phase == "approve" and images:
            self._require_pass(app, images, arch)

    def _require_pass(self, app: AppEntry, images: list[str], arch: str) -> None:
        """The owner's machine runs its own CPU's build: that build's box record must be a pass too."""
        rows = self.rows()
        found = [rows.get((_digest(ref), arch)) for ref in images]
        rec = app_record([r for r in found if r is not None]) if all(found) else None
        if rec is None or rec.result != "pass":
            why = rec.reason if rec is not None else "no record"
            raise ApiError(409, "stale_precondition", f"app {app.id!r} failed the on-box scan of its {arch} build: "
                           f"{why}"[:600], reason="scan_failed")
