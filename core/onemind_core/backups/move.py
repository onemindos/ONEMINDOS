# SPDX-License-Identifier: Apache-2.0
"""app.move: move an app and its data to another machine (Market 3.0 task 11, MARKET-3.md section 8).

> **In plain words.** An app's data lives on the machine that runs it, so moving the app means moving the data.
> The owner approves one `app.move` (risk class sensitive, L2: only a person owner, never an agent or a rule).
> Then, in this order: (1) back the app up on the machine it runs on; (2) restore that backup on the target
> machine, beside the running app; (3) compare the data checksum taken at the source with the one taken on the
> target, and stop if they differ; (4) switch: stop the app on the old machine and start it on the new one,
> health-gated. Only after the switch worked does the gateway record the new machine. The old copy stays on the
> old machine for 7 days (`KEEP_OLD_DAYS`) so the owner can go back, then the gateway removes it.
>
> **Any failure leaves the app where it was**: steps 1 to 3 never touch the running app, a failed switch is
> reverted to the old machine, and the half-made copy on the target is removed. What happened is kept in
> `backups_app_moves` (steps, error) and the audit log.

The machine side (the ports below) is real work on the machines: a restore job and a data checksum on a worker,
and the switch. This build wires the gateway side only; until a machine can serve all the ports the gateway
refuses the request (503 unavailable, reason `move_unavailable`) instead of pretending. The two-machine drill is UNVERIFIED.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING, Protocol

from pydantic import BaseModel, ConfigDict, Field

from ..errors import ApiError
from ..executors import ExecResult
from ..ledger import iso, utc
from .store import MoveRow

if TYPE_CHECKING:
    from ..context import Gateway
    from ..ledger import Action
    from .nodes import NodeBackups
    from .store import BackupsRepository

log = logging.getLogger("onemind.backups")

KEEP_OLD_DAYS = 7
NODE_ID_RE = r"^[a-z0-9][a-z0-9-]{0,62}$"


class MoveParams(BaseModel):
    model_config = ConfigDict(extra="forbid")
    app_id: str = Field(min_length=1, max_length=59, pattern=r"^[a-z0-9][a-z0-9-]*$")
    to_node_id: str = Field(min_length=1, max_length=64, pattern=NODE_ID_RE)


class MoveError(Exception):
    """A machine step failed. The message is shown to the owner as it is."""


@dataclass(frozen=True)
class BackupRef:
    snapshot_id: str
    checksum: str  # sha256 of the app's data, taken at the source while the backup was made


class MovePorts(Protocol):
    """What the machines do. Every method raises MoveError (or any exception) on failure."""

    def backup(self, app_id: str, node_id: str) -> BackupRef: ...

    def restore(self, app_id: str, node_id: str, ref: BackupRef) -> str:
        """Restore beside the running app on the target; return the sha256 of the restored data."""

    def discard_restored(self, app_id: str, node_id: str) -> None: ...

    def switch(self, app_id: str, from_node: str, to_node: str) -> None:
        """Stop on from_node, start on to_node, wait for healthy. Raise if it is not healthy."""

    def revert(self, app_id: str, from_node: str, to_node: str) -> None:
        """Make sure the app runs on from_node again and is stopped on to_node."""

    def discard_old(self, app_id: str, node_id: str) -> None: ...


class AppMoves:
    def __init__(self, gw: Gateway, repo: BackupsRepository, nodes: NodeBackups):
        self.gw, self.repo, self.nodes = gw, repo, nodes
        self.ports: MovePorts | None = None  # set by whatever can reach the machines

    # ---- checks, at request and again at approval -------------------------------------------------
    def source_of(self, app_id: str) -> str | None:
        """The machine the app runs on: its worker, else the hub."""
        if (n := self.nodes.where().get(app_id)) is not None:
            return n
        hub = next((n for n in self.gw.registry.list() if n.get("role") == "hub"), None)
        return hub.get("node_id") if hub else None

    def problem(self, params: dict) -> str | None:
        app_id, to = params["app_id"], params["to_node_id"]
        if self.ports is None:
            raise ApiError(503, "unavailable", "moving an app needs the machines' restore and checksum "
                           "support, which this build does not have yet; the app stays where it is",
                           reason="move_unavailable")
        if app_id not in self.gw.catalog.load():
            return f"{app_id} is not in the catalogue"
        src = self.source_of(app_id)
        if src is None:
            return "the hub has not reported, so where the app runs is not known"
        if src == to:
            return f"{app_id} already runs on {to}"
        node = self.nodes._node(to)
        if node is None:
            return f"machine {to} has not reported to the hub"
        if node.get("status") != "online":
            return f"machine {to} is {node.get('status', 'unknown')}, not online"
        if self.repo.active_move(app_id) is not None:
            return f"{app_id} is already being moved"
        return None

    def check_request(self, params: dict, _principal) -> None:
        if (why := self.problem(params)) is not None:
            raise ApiError(409, "stale_precondition", why)

    def check(self, a: Action) -> str | None:
        return self.problem(a.params)

    # ---- the move ----------------------------------------------------------------------------------
    def run(self, a: Action) -> ExecResult:
        app_id, to = a.params["app_id"], a.params["to_node_id"]
        ports, src = self.ports, self.source_of(app_id)
        if ports is None or src is None:
            return ExecResult("failed", "the machines cannot be reached for a move; the app stays where it is", [])
        now = lambda: utc(self.gw.clock())
        row = MoveRow(id=a.id, app_id=app_id, from_node=src, to_node=to, state="backing_up", steps=[],
                      started_at=now())
        self.repo.add_move(row)
        steps: list[dict] = []
        restored = switched = False

        def step(text: str, state: str | None = None, **extra) -> None:
            steps.append({"at": iso(self.gw.clock()), "step": text, **extra})
            self.repo.update_move(a.id, steps=list(steps), **({"state": state} if state else {}))

        try:
            ref = ports.backup(app_id, src)
            step(f"backed up {app_id} on {src}", "restoring", checksum=ref.checksum)
            restored = True
            got = ports.restore(app_id, to, ref)
            step(f"restored on {to}", "verifying")
            if got != ref.checksum:
                raise MoveError(f"the data on {to} does not match the backup (checksum differs); nothing was switched")
            step("data checksum matches", "switching", checksum=ref.checksum)
            switched = True
            ports.switch(app_id, src, to)
            if self.nodes._node(to) is not None and self.nodes._node(to).get("role") == "hub":
                self.nodes.unregister(app_id, "moved to the hub")
            else:
                self.nodes.register(app_id, to, a.id)
            switched = False  # recorded: from here the app is on the new machine
            keep_until = now() + timedelta(days=KEEP_OLD_DAYS)
            step(f"switched to {to}; the old copy on {src} is kept until {iso(keep_until)}")
            self.repo.update_move(a.id, state="done", finished_at=now(), checksum=ref.checksum, keep_until=keep_until)
            self.gw.audit.append("app.move.done", None, a.id, {"app_id": app_id, "from": src, "to": to})
            return ExecResult("succeeded", f"{app_id} moved from {src} to {to}", steps)
        except Exception as e:  # noqa: BLE001 - a machine step may fail any way; never hide it  # any failure: the app stays on src
            why = str(e) if isinstance(e, MoveError) else f"{type(e).__name__}: {e}"
            notes = []
            if switched:
                try:
                    ports.revert(app_id, src, to)
                except Exception as e2:  # noqa: BLE001 - a machine step may fail any way; never hide it
                    notes.append(f"putting the app back on {src} failed: {e2}")
            if restored:
                try:
                    ports.discard_restored(app_id, to)
                except Exception as e2:  # noqa: BLE001 - a machine step may fail any way; never hide it
                    notes.append(f"removing the copy on {to} failed: {e2}")
            msg = why + (" | " + "; ".join(notes) if notes else "")
            steps.append({"at": iso(self.gw.clock()), "step": "failed: app stays on " + src, "error": msg})
            self.repo.update_move(a.id, state="failed", finished_at=now(), error=msg, steps=list(steps))
            self.gw.audit.append("app.move.failed", None, a.id, {"app_id": app_id, "from": src, "to": to, "error": msg})
            # a revert that itself failed leaves the app state unknown: say so, never "failed cleanly"
            outcome = "outcome_unknown" if any("putting the app back" in n for n in notes) else "failed"
            return ExecResult(outcome, f"{app_id} was not moved: {msg}", steps)

    # ---- the old copy, removed after KEEP_OLD_DAYS ---------------------------------------------------
    def sweep(self) -> int:
        """Remove old copies whose 7 days are over. A failure is kept and retried next time."""
        ports, n = self.ports, 0
        if ports is None:
            return 0
        for r in self.repo.moves_due(utc(self.gw.clock())):
            try:
                ports.discard_old(r.app_id, r.from_node)
            except Exception as e:  # noqa: BLE001 - a machine step may fail any way; never hide it
                log.warning("old copy of %s on %s not removed: %s", r.app_id, r.from_node, e)
                continue
            self.repo.update_move(r.id, old_copy_removed_at=utc(self.gw.clock()))
            self.gw.audit.append("app.move.old_copy_removed", None, r.id, {"app_id": r.app_id, "node_id": r.from_node})
            n += 1
        return n
