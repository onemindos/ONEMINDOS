# SPDX-License-Identifier: Apache-2.0
"""Backups of apps that run on a worker machine (Market 3.0 task 10, MARKET-3.md section 8).

> **In plain words.** An app's data stays on the machine that runs it (k3s local-path volumes are node-local).
> The hub's backup agent cannot read a worker's disk, so when an app is installed on a worker the gateway
> remembers "app X is backed up from machine Y" (one row in `backups_node_apps`). Every scheduled run the gateway
> still lists the app's volumes and runs its hooks (kubectl reaches every machine), then signs a `backup.run`
> job (onemind.job/v2 for that machine, the gateway's one job key) naming only that app and publishes it to
> `onemind.node.<id>.job.backup.run`. The machine's own onemindd checks the signature and hands the job to its
> own backup agent (internal/nodebackup). The result is the machine's heartbeat `backup` object, which the
> app's backup card shows as it is: nothing is invented when the machine says nothing.

What is NOT here (follow-ups, see the change fragment): giving a worker its own backup destination, and a
verified backup and restore drill on real worker hardware.
"""

from __future__ import annotations

import json
import logging
from datetime import timedelta
from typing import TYPE_CHECKING

from ..ledger import iso, utc
from ..fabric_policy import EpochError, job_epoch
from .jobs import sign_job_v2
from .store import NodeAppRow

if TYPE_CHECKING:
    from ..context import Gateway
    from .store import BackupsRepository

log = logging.getLogger("onemind.backups")

RUN_KIND = "backup.run"
TTL_MINUTES = 60


def subject(node_id: str) -> str:
    return f"onemind.node.{node_id}.job.{RUN_KIND}"


class NodeBackups:
    def __init__(self, gw: "Gateway", repo: "BackupsRepository"):
        self.gw, self.repo = gw, repo

    def _node(self, node_id: str) -> dict | None:
        return next((n for n in self.gw.registry.list() if n.get("node_id") == node_id), None)

    # ---- registration: at install, update and removal ----------------------------------------------
    def after_dispatch(self, a, outcome: str) -> None:
        """Registered when an install or update that the owner pinned to a worker succeeds; dropped when the
        app is removed or moved back to the hub. An app update that names no machine changes nothing here."""
        if outcome != "succeeded" or a.type not in ("app.install", "app.update", "app.remove"):
            return
        app_id = a.params["app_id"]
        if a.type == "app.remove":
            self.unregister(app_id, "removed")
            return
        node_id = a.params.get("target_node")
        if not node_id:
            return
        node = self._node(node_id)
        if node is None or node.get("role") == "hub":
            self.unregister(app_id, "on the hub")
        else:
            self.register(app_id, node_id, a.id)

    def register(self, app_id: str, node_id: str, action_id: str) -> None:
        self.repo.set_node_app(NodeAppRow(app_id=app_id, node_id=node_id, action_id=action_id,
                                          registered_at=utc(self.gw.clock())), app_id)
        self.gw.audit.append("backup.node_app.registered", None, action_id, {"app_id": app_id, "node_id": node_id})

    def unregister(self, app_id: str, why: str) -> None:
        if app_id in self.repo.node_apps():
            self.repo.set_node_app(None, app_id)
            self.gw.audit.append("backup.node_app.unregistered", None, None, {"app_id": app_id, "reason": why})

    def where(self) -> dict[str, str]:
        """app id -> machine id, for every app backed up from a worker."""
        return {k: r.node_id for k, r in self.repo.node_apps().items()}

    # ---- the job -------------------------------------------------------------------------------------
    def send(self, key, node_id: str, run_id: str, reason: str, entries: list[dict], action_id: str | None,
             units: list[str] | None = None) -> str | None:
        """Publish one signed backup.run job for `entries` to the machine. Returns why it was not sent, or None."""
        bus = self.gw.bus
        if not entries:
            return None
        if not bus.connected:
            return "the message bus is not connected, so machine %s was not asked" % node_id
        params: dict = {"reason": reason, "run_id": f"{run_id}.{node_id}"[:128], "apps": entries,
                        "units": units or [f"app:{e['id']}" for e in entries]}
        try:
            epoch = job_epoch(self.gw)  # D-029 N7: the live stop and revoke epoch
        except EpochError as exc:
            return f"machine {node_id} was not asked: the policy epoch cannot be read ({exc})"[:300]
        job = sign_job_v2(key, RUN_KIND, params, self.gw.clock(), node_id=node_id, action_id=action_id,
                          ttl=timedelta(minutes=TTL_MINUTES), policy_epoch=epoch)
        bus.publish_threadsafe(subject(node_id), json.dumps(job).encode())
        self.repo.mark_node_sent([e["id"] for e in entries], utc(self.gw.clock()))
        self.gw.audit.append("backup.node_job.sent", None, action_id,
                             {"node_id": node_id, "apps": [e["id"] for e in entries], "job_id": job["job_id"]})
        return None

    # ---- the card ------------------------------------------------------------------------------------
    def card(self, app_id: str) -> dict:
        """Where the app is backed up from and what that machine last reported. Real facts only."""
        row = self.repo.node_apps().get(app_id)
        if row is None:
            return {"app_id": app_id, "where": "hub", "node_id": None, "hostname": None, "machine": None,
                    "registered_at": None, "last_job_sent_at": None, "last_run_at": None, "last_result": None,
                    "state": "hub", "reason": "This app runs on the hub, so the hub's own backup covers it."}
        node = self._node(row.node_id)
        base = {"app_id": app_id, "where": "machine", "node_id": row.node_id,
                "hostname": (node or {}).get("hostname"), "registered_at": iso(row.registered_at),
                "last_job_sent_at": iso(row.last_sent_at), "last_run_at": None, "last_result": None}
        base["machine"] = "unknown" if node is None else node.get("status", "unknown")
        if node is None:
            return {**base, "state": "unreachable", "reason": f"Machine {row.node_id} has not reported to the hub."}
        bk = node.get("backup") if isinstance(node.get("backup"), dict) else None
        if bk is None:
            return {**base, "state": "no_agent", "reason": f"Machine {row.node_id} reports no backup agent, so nothing "
                    "is backed up yet. It needs a backup destination (not set up from the hub yet)."}
        result = bk.get("last_result") if isinstance(bk.get("last_result"), str) else "none"
        base.update(last_run_at=bk.get("last_run_at") if isinstance(bk.get("last_run_at"), str) else None, last_result=result)
        if base["machine"] != "online":
            return {**base, "state": "unreachable", "reason": f"Machine {row.node_id} is {base['machine']}; its last report is shown."}
        state = {"succeeded": "ok", "partial": "partial", "failed": "failing"}.get(result, "none")
        reason = {"ok": None, "partial": "The last run on this machine did not cover every part.",
                  "failing": "The last backup run on this machine failed.",
                  "none": "This machine has not finished a backup run yet."}[state]
        return {**base, "state": state, "reason": reason}

