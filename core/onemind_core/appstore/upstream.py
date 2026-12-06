# SPDX-License-Identifier: Apache-2.0
"""The signed catalogue as a list of upstream references, and updates the box proposes from it (Market 2.0 task 6).

Two signed places give this box its Market apps: the read-only OS image (RAUC-signed) and the signed catalog channel
(`onemind catalog sync`, its own TUF root, internal/update/catalog.go), which a timer refreshes every 6 hours. This
module reads only those two and says, per app, which upstream images it runs: registry reference, tag and digest.
That is the "catalogue of upstream references" the owner and the CLI can read (`GET /v1/market/catalogue`). Apps from
community sources, Git, Compose or Helm are not on it: nobody signed them for this box.

**Proposed updates.** When the signed catalogue carries other bytes for an installed app than the ones it runs (the
app's bundle fingerprint differs from the one recorded at its last install or update), the box proposes an
`app.update`: it files the request as the `automation:market-watch` principal, and an owner approves it in Approvals,
or a standing rule the owner made covers it (D-028). Rules this keeps:
- it only ever *requests*. Nothing here approves, applies or installs;
- an app whose scan is missing, failed or older than 7 days, or whose tier is blocked, is listed with the reason and
  never proposed: the approval would be refused anyway (nothing unscanned runs);
- one proposal per app and catalogue bundle: the idempotency key is built from both, so a denied update is not filed
  again until the catalogue changes;
- system apps updated with the OS image are left to the OS update;
- while the owner's "update apps automatically" switch is on (appstore/autoupdate.py), an app it covers is filed only
  when that rule can approve it now: outside the maintenance window or during a cool-off it waits instead (`defer`).

What is not here yet (Market 2.0 tasks 1-4): following an upstream tag on the box with skopeo and scanning the new
digest before it reaches the catalogue. Until then new digests arrive through reviewed catalogue releases.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

from starlette.concurrency import run_in_threadpool

from ..actions import ActionRequest
from ..auth import Principal
from ..catalog import AppEntry
from ..errors import ApiError
from ..ledger import iso
from ..lifecycle import bundle_sha256
from ..scan import scan_problem
from ..sections import config_section
from .sources import static_scan

log = logging.getLogger("onemind.market.watch")

WATCHER = Principal(id="automation:market-watch", kind="automation", role="automation")
OPEN_STATES = frozenset({"requested", "awaiting_approval", "accepted", "dispatched"})
PROPOSAL_TTL = timedelta(hours=72)  # the longest an automation request may wait (actions.PENDING_MAX_AGENT)


@config_section("marketwatch")
@dataclass(frozen=True)
class MarketWatchSettings:
    interval_s: int = 21600  # ONEMIND_MARKETWATCH_INTERVAL_S: after each catalog sync (6 h); 0 turns proposals off
    first_delay_s: int = 900  # ONEMIND_MARKETWATCH_FIRST_DELAY_S: after start, once the catalog timer had a chance

    def validate(self) -> None:
        if self.interval_s != 0 and not 300 <= self.interval_s <= 604800:
            raise ValueError("ONEMIND_MARKETWATCH_INTERVAL_S must be 0 or 300-604800")
        if not 0 <= self.first_delay_s <= 86400:
            raise ValueError("ONEMIND_MARKETWATCH_FIRST_DELAY_S must be 0-86400")


def split_ref(image: str) -> dict:
    """`ghcr.io/a/b:1.2@sha256:…` -> {ref: ghcr.io/a/b, tag: 1.2, digest: sha256:…}."""
    name, _, digest = image.partition("@")
    last = name.rsplit("/", 1)[-1]
    ref, tag = (name.rsplit(":", 1) if ":" in last else (name, None))
    return {"ref": ref, "tag": tag, "digest": digest or None}


def _under(path: Path, root: Path | None) -> bool:
    if root is None:
        return False
    try:
        return path.resolve().is_relative_to(root.resolve())
    except OSError:
        return False


class MarketWatch:
    def __init__(self, store: Any):
        self.store = store
        self.gw = store.gw
        # Automatic app updates (appstore/autoupdate.py): fn(app_id) -> why this update should wait instead of being
        # filed now (the owner's auto-update rule will approve it once its window opens), or None.
        self.defer: Callable[[str], str | None] = lambda _app_id: None

    # ---- the signed catalogue ---------------------------------------------------------------------
    def signed_by(self, entry: AppEntry) -> str | None:
        """`channel` (the TUF-signed catalog channel), `image` (the signed OS image) or None (not signed for this box)."""
        cat = self.gw.catalog
        if _under(entry.dir, getattr(cat, "channel_dir", None)):
            return "channel"
        if _under(entry.dir, cat.apps_dir) and type(entry) is AppEntry:  # providers' subclasses are never signed
            return "image"
        return None

    def references(self) -> list[dict]:
        out = []
        system = self.gw.catalog.system_ids()
        for app_id, entry in sorted(self.gw.catalog.load().items()):
            signed = self.signed_by(entry)
            if signed is None or app_id in system:
                continue
            md = entry.manifest.get("metadata") or {}
            _, images = static_scan(entry)
            out.append({
                "id": app_id, "name": md.get("name") or app_id,
                "version": str(md["version"]) if md.get("version") is not None else None,
                "licence": md.get("license"), "licence_class": entry.licence_class,
                "source": md.get("source") if isinstance(md.get("source"), str) else None,
                "signed_by": signed, "bundle_sha256": bundle_sha256(entry), "images": [split_ref(i) for i in images],
            })
        return out

    # ---- updates ----------------------------------------------------------------------------------
    def _open_updates(self) -> dict[str, str]:
        return {str(a.params.get("app_id")): a.id for a in self.gw.repo.list(set(OPEN_STATES)) if a.type == "app.update"}

    def candidates(self) -> list[dict]:
        """Installed signed-catalogue apps whose catalogue bytes differ from what runs, each with its verdict."""
        now = self.gw.clock()
        open_updates = self._open_updates()
        system = self.store.system.list
        out = []
        for app_id, status in sorted(self.store.statuses().items()):
            entry = self.gw.catalog.get(app_id)
            runtime = self.gw.repo.get_runtime(app_id)
            if status != "installed" or entry is None or runtime is None or not runtime.bundle_sha256:
                continue
            sys_app = system.get(app_id)
            if sys_app is not None and sys_app.update == "os":
                continue
            signed = self.signed_by(entry)
            target = bundle_sha256(entry)
            if signed is None or not target or target == runtime.bundle_sha256:
                continue
            md = entry.manifest.get("metadata") or {}
            problem = ("tier blocked: a human has to review it first" if md.get("tier") == "blocked"
                       else scan_problem(app_id, entry.scan, now))
            out.append({
                "app_id": app_id, "name": md.get("name") or app_id, "signed_by": signed,
                "from_version": runtime.version, "to_version": str(md["version"]) if md.get("version") is not None else None,
                "from_bundle": runtime.bundle_sha256, "to_bundle": target,
                "verdict": "blocked" if problem else "ready", "reason": problem,
                "action_id": open_updates.get(app_id),
            })
        return out

    def propose(self, only: set[str] | None = None) -> dict:
        """File one app.update request per ready candidate that has none open (only those in `only`, when given).
        Requests only; never approves."""
        now = self.gw.clock()
        filed, skipped = [], []
        for c in self.candidates():
            if only is not None and c["app_id"] not in only:
                continue
            if c["verdict"] != "ready" or c["action_id"]:
                skipped.append({"app_id": c["app_id"], "reason": c["reason"] or "already_requested"})
                continue
            wait = self.defer(c["app_id"])
            if wait:
                skipped.append({"app_id": c["app_id"], "reason": wait})
                continue
            req = ActionRequest.model_validate({
                "type": "app.update", "params": {"app_id": c["app_id"]},
                "idempotency_key": f"market-watch:{c['app_id']}:{c['to_bundle'].removeprefix('sha256:')[:32]}",
                "expires_at": iso(now + PROPOSAL_TTL),
            })
            try:
                action, created = self.gw.actions.create(WATCHER, req, reason="the signed catalogue has an update")
            except ApiError as exc:
                skipped.append({"app_id": c["app_id"], "reason": exc.message[:200]})
                continue
            if created:
                filed.append({"app_id": c["app_id"], "action_id": action["id"], "state": action["state"]})
                self.gw.audit.append("market.update.proposed", None, action["id"], {
                    "app_id": c["app_id"], "to_bundle": c["to_bundle"], "signed_by": c["signed_by"]})
            else:
                skipped.append({"app_id": c["app_id"], "reason": "proposed_before"})
        return {"filed": filed, "skipped": skipped}

    # ---- the loop ---------------------------------------------------------------------------------
    def attach(self) -> None:
        cfg = self.gw.settings.section(MarketWatchSettings)
        if cfg.interval_s == 0:
            return
        task = None

        async def loop() -> None:
            await asyncio.sleep(cfg.first_delay_s)
            while True:
                try:
                    out = await run_in_threadpool(self.propose)
                    if out["filed"]:
                        log.info("market watch proposed %d update(s)", len(out["filed"]))
                except Exception:
                    log.exception("market watch failed; it tries again at the next interval")
                await asyncio.sleep(cfg.interval_s)

        @self.gw.on_startup
        async def start() -> None:
            nonlocal task
            task = asyncio.create_task(loop(), name="market-watch")

        @self.gw.on_shutdown
        async def stop() -> None:
            if task is not None:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
