# SPDX-License-Identifier: Apache-2.0
"""Market 3.0 task 8: the daily re-check and the update watch of installed catalogue apps.

Why: a scan is a photograph of one day. An app that passed on Monday can match a new fixable CRITICAL
vulnerability on Thursday although nothing in it changed, and a fresh ClamAV signature can recognise
something older scans missed. This module looks again, on a timer, and tells the owner.

What runs, in plain words (the timer is `Recheck.run_due`, polled by the gateway; each job has its own
last-finished time in the database, so a restart neither repeats nor skips one):
- daily, SBOM re-match: the SBOM stored with each scanned image digest (task 3) is matched against
  today's vulnerability database (imagescan.KubeJobImageScanner.rematch_sbom, no image copy, no network
  except the database refresh). A fixable CRITICAL makes the app "Needs attention" (a row in
  appstore_watch, shown as `attention` on GET /v1/apps, with an alert to the owner). The app keeps
  running: nothing here stops, removes or updates anything;
- daily, track watch: when the catalogue offers a newer version than the one installed on the app's
  update track (spec.updates.channel), the owner gets one notice per version. The update itself is
  still an owner request and approval;
- weekly, ClamAV: every image digest of an installed app is scanned again with fresh signatures and
  the per-digest record is replaced. A malware hit makes the app "Needs attention" and offers to
  isolate it: the alert carries a prepared app.stop request. It is only an offer; the owner approves
  it (AI never actuates without human approval) or leaves the app running.

A re-check that could not finish (no scanner, Job failed, registry down) changes nothing and is
retried at the next poll: an unreadable check is no evidence, in either direction.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from ..catalog import AppEntry
from .imagescan import ScanError
from .sources import static_scan
from .store import ImageScan

if TYPE_CHECKING:
    from .service import AppStore

log = logging.getLogger("onemind.appstore.recheck")

DAILY, WEEKLY = timedelta(days=1), timedelta(days=7)
POLL_S = 3600.0
ATTENTION_KINDS = ("cve", "malware")
MAX_IDS = 20


def _digest(ref: str) -> str:
    return ref.rsplit("@", 1)[-1]


def version_key(v: str | None) -> tuple[int, ...] | None:
    """1.2.3 and v1.2.3 as (1, 2, 3); None for anything that is not dotted numbers (never guessed)."""
    m = re.fullmatch(r"v?(\d+(?:\.\d+){0,3})", (v or "").strip())
    return tuple(int(p) for p in m.group(1).split(".")) if m else None


class Recheck:
    def __init__(self, store: AppStore):
        self.store = store
        self.repo = store.repo

    # ---- what the owner sees --------------------------------------------------------------------
    def attention(self) -> dict[str, list[dict]]:
        """app id -> why it needs attention (cve, malware), oldest first."""
        out: dict[str, list[dict]] = {}
        for (app_id, kind), (detail, since) in sorted(self.repo.watch().items(), key=lambda kv: kv[1][1]):
            if kind in ATTENTION_KINDS:
                out.setdefault(app_id, []).append({"kind": kind, "detail": detail.get("reason", ""), "since": since})
        return out

    # ---- the timer -------------------------------------------------------------------------------
    def due(self, job: str, now: datetime) -> bool:
        last = self.repo.last_run(job)
        return last is None or now - last >= (DAILY if job == "daily" else WEEKLY)

    def run_due(self, now: datetime) -> list[str]:
        """Run whatever is due; the jobs that finished (a job with a problem is retried at the next poll)."""
        done = []
        for job, fn in (("daily", self._daily), ("weekly", self._weekly)):
            if not self.due(job, now):
                continue
            try:
                complete = fn(now)
            except Exception:
                log.exception("the %s re-check failed", job)
                complete = False
            if complete:
                self.repo.set_run(job, now)
                done.append(job)
        return done

    # ---- shared ------------------------------------------------------------------------------------
    def _installed(self) -> list[tuple[AppEntry, list[str]]]:
        gw = self.store.gw
        system = gw.catalog.system_ids()
        found = []
        for app_id, st in sorted(gw.repo.list_app_states().items()):
            entry = gw.catalog.get(app_id)
            if st.status != "installed" or type(entry) is not AppEntry or app_id in system:
                continue
            problems, images = static_scan(entry)
            found.append((entry, [] if problems else images))
        return found

    def _emit(self, name: str, data: dict, severity: str) -> None:
        try:
            self.store.gw.events.publish_event("app", name, data, severity=severity, source_id="gateway:recheck")
        except Exception:
            log.exception("event app.%s failed", name)

    def _unavailable(self, job: str, detail: str, now: datetime) -> None:
        self.store.gw.audit.append("app.recheck.unavailable", None, None, {"job": job, "detail": detail[:300]})

    def _attend(self, app_id: str, kind: str, reason: str | None, now: datetime, event: str, severity: str,
                data: dict[str, Any]) -> None:
        """Set or clear one attention kind. The owner is told when it is new or grew, and again never."""
        if reason is None:
            if self.repo.clear_watch(app_id, kind) and not any(
                    (app_id, k) in self.repo.watch() for k in ATTENTION_KINDS):
                self._emit("attention_cleared", {"app_id": app_id}, "info")
            return
        known = self.repo.watch().get((app_id, kind))
        before = set((known[0].get("ids") or [])) if known else set()
        ids = set(data.get("ids") or [])
        self.repo.put_watch(app_id, kind, {"reason": reason, "ids": sorted(ids)}, now)
        if known is None or ids - before:
            self.store.gw.audit.append("app.needs_attention", None, None, {"app_id": app_id, "kind": kind, "reason": reason[:300]})
            self._emit("needs_attention", {"app_id": app_id, "reason": reason, "cause": "attention"}, "warning")
            if event:
                self._emit(event, {"app_id": app_id, "reason": reason}, severity)

    # ---- daily ---------------------------------------------------------------------------------------
    def _daily(self, now: datetime) -> bool:
        ok = self._track_watch(now)
        return self._sbom_rematch(now) and ok

    def _sbom_rematch(self, now: datetime) -> bool:
        scanner: Any = self.store.image_scanner
        if not callable(getattr(scanner, "rematch_sbom", None)):
            return True  # no on-box scanner: nothing to match, nothing to retry
        rows, arch, complete = self.store.box.rows(), self.store.box.arch(), True
        for entry, images in self._installed():
            ids: set[str] = set()
            for ref in images:
                sbom = self.repo.image_sbom(_digest(ref), arch) if (_digest(ref), arch) in rows else None
                if sbom is None:
                    ids = set()
                    complete = False  # an app without a stored SBOM is not judged, in either direction
                    break
                try:
                    ids.update(scanner.rematch_sbom(sbom))
                except ScanError as exc:
                    self._unavailable("daily", f"{entry.id}: {exc}", now)
                    complete = False
                    break
            else:
                if not images:
                    continue
                listed = sorted(ids)
                reason = None if not ids else (
                    f"{len(ids)} fixable CRITICAL vulnerabilit{'y' if len(ids) == 1 else 'ies'} "
                    f"found since the last scan: {', '.join(listed[:5])}" + (" ..." if len(ids) > 5 else ""))
                self._attend(entry.id, "cve", reason, now, "", "warning", {"ids": listed[:MAX_IDS]})
        return complete

    def _track_watch(self, now: datetime) -> bool:
        gw = self.store.gw
        for entry, _ in self._installed():
            runtime = gw.repo.get_runtime(entry.id)
            have, offered = version_key(runtime.version if runtime else None), version_key(entry.summary()["version"])
            channel = str(((entry.manifest.get("spec") or {}).get("updates") or {}).get("channel") or "stable")
            if have is None or offered is None or offered <= have:
                if self.repo.clear_watch(entry.id, "update"):
                    self._emit("update_applied", {"app_id": entry.id}, "info")
                continue
            version = str(entry.summary()["version"])
            known = self.repo.watch().get((entry.id, "update"))
            self.repo.put_watch(entry.id, "update", {"version": version, "channel": channel}, now)
            if known is None or known[0].get("version") != version:
                self._emit("update_available", {"app_id": entry.id, "installed": runtime.version if runtime else "",
                                                "version": version, "channel": channel}, "notice")
        return True

    # ---- weekly ------------------------------------------------------------------------------------
    def _weekly(self, now: datetime) -> bool:
        scanner: Any = self.store.image_scanner
        if not callable(getattr(scanner, "scan_digest", None)):
            return True
        arch, complete, infected = self.store.box.arch(), True, {}
        name = str(getattr(scanner, "name", "unknown"))[:40]
        for entry, images in self._installed():
            total, seen = 0, True
            for ref in images:
                if ref not in infected:
                    result, detail, rec = scanner.scan_digest(ref, arch)
                    if result not in ("pass", "fail") or not rec:
                        self._unavailable("weekly", f"{ref.split('@')[0]}: {detail}", now)
                        complete = seen = False
                        break
                    self.repo.put_image_scan(ImageScan(
                        digest=_digest(ref), arch=arch, ref=ref, arch_digest=rec["arch_digest"], result=result,
                        reason=str(detail)[:600] if result == "fail" else None, entry=rec["entry"], scanner=name,
                        scanned_at=now), rec.get("sbom"))
                    infected[ref] = int((rec["entry"].get("clamav") or {}).get("infected") or 0)
                total += infected[ref]
            if not seen or not images:
                continue
            reason = None if not total else (
                f"ClamAV found {total} malware hit(s) in the images of {entry.id}. It is still running; "
                "you can approve a request to stop and isolate it")
            self._attend(entry.id, "malware", reason, now, "malware_found", "critical", {"ids": [f"hits:{total}"]})
        self.store.box.forget()
        return complete
