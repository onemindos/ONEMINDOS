# SPDX-License-Identifier: Apache-2.0
"""The owner’s durable software Stop. This service has no physical command adapter."""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta

import httpx
from sqlalchemy import JSON, DateTime, String, select
from sqlalchemy.orm import Mapped, mapped_column

from .agent_callout import KICK_SEED
from .agent_kick import kick, pick
from .agent_stop import is_agent
from .agents_nats import agent_users
from .auth import Principal
from .backups.kube import Kube
from .engine.monitor import DEFAULT_URL
from .errors import ApiError
from .identity.models import SessionRow, TokenRow
from .ledger import Action, Base, iso, utc
from .natsconf import AGENTS_ACCOUNT
from .notify.ids import new_id
from .stop_apps import AppStop
from .stop_machines import MachineStop
from .store import FeatureSchema

SCHEMA = FeatureSchema("stop")
log = logging.getLogger(__name__)
MINUTES = {"15m": 15, "1h": 60}
SCOPED_CATEGORIES = {"app": ("apps", "apps"), "machine": ("machines", "virtual machines")}


class StopRow(Base):
    __tablename__ = "system_stops"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    key: Mapped[str] = mapped_column(String(200), unique=True)
    owner_id: Mapped[str] = mapped_column(String(100))
    request: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    targets: Mapped[list | None] = mapped_column(JSON)
    app_recovery: Mapped[list | None] = mapped_column(JSON)
    machine_recovery: Mapped[list | None] = mapped_column(JSON)


def target(kind: str, id: str, confirmed: bool, detail: str) -> dict:
    return {"kind": kind, "id": id, "status": "confirmed" if confirmed else "unconfirmed", "detail": detail}


class StopService:
    def __init__(self, gw, app):
        self.gw, self.app = gw, app
        self._lock = threading.Lock()
        self.monitor_url = DEFAULT_URL
        self.nats_url = gw.settings.nats_url  # MH-15: where the kick user signs in (system account)
        self._shutdown = threading.Event()
        kube = Kube(gw.settings.kubectl, timeout_s=5) if gw.settings.executor == "kubernetes" else None
        self.apps = AppStop(kube) if kube else None
        self.machines = MachineStop(kube) if kube else None
        # Called after a Stop is applied or resumed (fabric_policy.py: the machines' stop note).
        self.listeners: list = []

    def owner_only(self, p: Principal) -> None:
        if not p.is_owner:
            self.gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "control Stop"})
            raise ApiError(403, "permission_denied", "Only the owner can use Stop")

    def live(self) -> list[StopRow]:
        with self.gw.db.session() as s:
            return list(s.scalars(select(StopRow).where(StopRow.resumed_at.is_(None))))

    def _timed_hold(self, row: StopRow) -> bool:
        return row.expires_at is None or utc(row.expires_at) > self.gw.clock()

    @staticmethod
    def _marker(row: StopRow) -> dict | None:
        """The exact target is private metadata on an old-reader-compatible warning."""
        first = row.targets[0] if row.targets else None
        if not isinstance(first, dict) or first.get("kind") != "scope":
            return None
        exact = first.get("exact")
        if not isinstance(exact, dict) or exact.get("kind") not in ("app", "machine") or not isinstance(exact.get("id"), str):
            return None
        category, _ = SCOPED_CATEGORIES[exact["kind"]]
        return first if row.request["scope"] == {"kind": "category", "id": category} else None

    def _effective_scope(self, row: StopRow) -> dict:
        marker = self._marker(row)
        return marker["exact"] if marker is not None else row.request["scope"]

    @staticmethod
    def _agent_matches(scope: dict, agent_id: str | None) -> bool:
        return (scope["kind"] == "everything" or scope == {"kind": "category", "id": "agents"}
                or (agent_id is not None and scope == {"kind": "started_by", "id": agent_id}))

    def agent_held(self, agent_id: str | None) -> bool:
        # Stop everything cuts the agents off the bus until the owner resumes (D-029).
        scopes = ((row, self._effective_scope(row)) for row in self.live())
        return any(self._agent_matches(scope, agent_id) and (scope["kind"] == "everything" or self._timed_hold(row))
                   for row, scope in scopes)

    def _action_matches(self, scope: dict, action: Action) -> bool:
        kind, ident = scope["kind"], scope["id"]
        if kind == "everything":
            return True
        if kind == "started_by":
            return is_agent(action.requested_by) and action.requested_by.get("id") == ident
        if kind == "node":
            return action.params.get("node_id") == ident
        if kind == "place":
            return ident in (action.params.get("place_id"), action.params.get("area_id"))
        if kind == "app":
            return action.type.startswith("app.") and action.params.get("app_id") == ident
        if kind == "machine":
            return action.type.startswith("machine.") and ident in self._machine_names(action)
        return (ident == "actions" or (ident == "agents" and is_agent(action.requested_by))
                or (ident == "apps" and action.type.startswith("app."))
                or (ident == "machines" and action.type.startswith("machine."))
                or (ident == "physical" and self.gw.actions.is_physical(action.type)))

    def action_held(self, action: Action) -> bool:
        for row in self.live():
            scope = self._effective_scope(row)
            if self._action_matches(scope, action) and (self._timed_hold(row) or
                    (scope["kind"] == "everything" and is_agent(action.requested_by))):
                return True
            if action.type.startswith("app.") and any(
                    item["app"] == action.params.get("app_id") for item in row.app_recovery or []):
                return True
            if action.type.startswith("machine.") and any(
                    item["name"] in self._machine_names(action) for item in row.machine_recovery or []):
                return True
        return False

    def view(self, row: StopRow) -> dict:
        scope = self._effective_scope(row)
        marker = self._marker(row)
        targets = row.targets[1:] if marker is not None else row.targets
        if targets is None or (marker is not None and not targets):
            targets = [target("scope", row.id, False, "Stop has no completed confirmation record")]
        return {"id": row.id, **row.request, "scope": scope, "created_at": iso(row.created_at),
                "expires_at": iso(row.expires_at), "resumed_at": iso(row.resumed_at), "targets": targets,
                "active": row.resumed_at is None and (self._timed_hold(row) or scope["kind"] == "everything"
                                                       or bool(row.app_recovery or row.machine_recovery))}

    def listing(self) -> list[dict]:
        with self.gw.db.session() as s:
            return [self.view(row) for row in s.scalars(select(StopRow).order_by(StopRow.created_at.desc()).limit(100))]

    def _actions(self, p: Principal, scope: dict, level: str) -> list[dict]:
        results = []
        for a in self.gw.repo.list(states={"requested", "awaiting_approval", "accepted", "dispatched"}):
            if not self._action_matches(scope, a):
                continue
            if a.state == "awaiting_approval" and level != "pause":
                try:
                    state = self.gw.actions.deny(p, a.id)["state"]
                except ApiError:
                    state = self.gw.repo.get(a.id).state
                confirmed = state in {"cancelled", "expired"}
                detail = f"Action state is {state}"
            elif a.state == "awaiting_approval":
                confirmed, detail = self.action_held(a), "The gateway is holding this approval"
            else:
                confirmed, detail = False, "The gateway did not verify that execution stopped"
            results.append(target("action", a.id, confirmed, detail))
        return results

    def _credentials(self, p: Principal, ctx, category: str) -> list[dict]:
        ident = self.app.state.identity
        if category == "sessions":
            current = ctx.session.id if ctx is not None and ctx.session is not None else None
            model = SessionRow
            rows = ident.repo.all(select(model).where(model.revoked_at.is_(None), model.id != current))
            revoke = ident.revoke_session
        else:
            model = TokenRow
            rows = ident.repo.all(select(model).where(model.revoked_at.is_(None), model.kind.in_(("agent", "plugin"))))
            revoke = ident.revoke_token
        results = []
        for row in rows:
            try:
                revoke(ctx, p, row.id)
                confirmed = ident.repo.get(model, row.id).revoked_at is not None
            except ApiError:
                confirmed = False
            results.append(target(category, row.id, confirmed, "Credential revoked" if confirmed else "Revocation not verified"))
        if category == "tokens" and any(is_agent(principal) for principal in self.gw.tokens.principals()):
            results.append(target("tokens", "static", False, "Static-file agents retain their credentials"))
        return results

    def reconcile_bus(self, *, force_reload: bool = False) -> bool:
        fabric = self.gw.actions.handlers.get("node.join")
        if fabric is None or fabric.d.fabric.nats_accounts_file is None:
            return False
        return fabric.write_accounts(force_reload=True) if force_reload else fabric.write_accounts()

    def start(self) -> None:
        fabric = self.gw.actions.handlers.get("node.join")
        if fabric is None or fabric.d.fabric.nats_accounts_file is None:
            return

        def loop() -> None:
            previous = None
            while not self._shutdown.is_set():
                try:
                    current = tuple(u for u in agent_users(self.gw.db, self.gw.clock())
                                    if not self.app.state.agent_stop.held(u.principal_id))
                    if current != previous:
                        self.reconcile_bus()
                        previous = current
                except OSError:
                    log.exception("could not reconcile Stop with the agent accounts")
                self._shutdown.wait(5)
        threading.Thread(target=loop, name="onemind-stop-expiry", daemon=True).start()

    def close(self) -> None:
        self._shutdown.set()

    def _broker_cutoff(self, keys: set[str] | None, *, retry_reload: bool = False) -> tuple[bool, str]:
        """Reconcile the broker, then verify no matching authorized connection remains."""
        fabric = self.gw.actions.handlers.get("node.join")
        path = fabric.d.fabric.nats_accounts_file if fabric is not None else None
        if path is None:
            return False, "No configurable hub broker was found"
        unconfirmed = "The narrowed configuration has no live broker confirmation"
        with httpx.Client(base_url=self.monitor_url, timeout=1, trust_env=False) as client:
            try:
                start = client.get("/varz").raise_for_status().json()["config_load_time"]
            except (httpx.HTTPError, KeyError, ValueError):
                self.reconcile_bus()  # write the desired file even without a monitor
                return False, unconfirmed
            changed = self.reconcile_bus()
            config = path.read_text()
            if any(line.startswith("no_auth_user:") for line in config.splitlines()):
                return False, "The broker permits anonymous loopback sign-in"
            if keys and any(f'nkey: "{key}"' in config for key in keys):
                return False, unconfirmed
            if not changed and retry_reload:
                changed = self.reconcile_bus(force_reload=True)
            callout = "auth_callout" in config
            # MH-15: with the callout on, close the matching connections now instead of waiting for a reload; the
            # callout refuses them when they sign in again, because the gateway's state already holds them.
            kicked = callout and self._kick(client, path.parent / KICK_SEED, keys)
            try:
                end = time.monotonic() + 3
                while time.monotonic() < end:
                    load = client.get("/varz").raise_for_status().json()["config_load_time"]
                    accounts = client.get("/accountz").raise_for_status().json()["accounts"]
                    if isinstance(accounts, list) and AGENTS_ACCOUNT not in accounts:
                        if not changed or load != start:
                            return True, "The live broker has no AGENTS account"
                    # MH-5: with the auth callout on, AGENTS stays when every agent is stopped; then no agent
                    # connection may remain (the reload made each one ask the callout again, which refuses).
                    # MH-15: or the kick closed them, and the callout refuses them when they sign in again.
                    if (isinstance(accounts, list) and AGENTS_ACCOUNT in accounts and (keys or callout)
                            and (kicked or (changed and load != start))):
                        conn = client.get("/connz", params={"acc": AGENTS_ACCOUNT, "auth": "true", "limit": 4096})
                        active = conn.raise_for_status().json()
                        rows = active.get("connections") or []
                        if active.get("total") == len(rows) and (all(
                                r.get("authorized_user") and r["authorized_user"] not in keys for r in rows) if keys
                                else not rows):
                            return True, ("The broker closed the stopped agents' connections and refuses them"
                                          if kicked else "The broker reloaded and the stopped key has no connection")
                    time.sleep(0.15)
            except (httpx.HTTPError, KeyError, ValueError):
                pass
        return False, unconfirmed

    def _kick(self, client: httpx.Client, seed, keys: set[str] | None) -> bool:
        """MH-15: ask the server, through the system account, to close every AGENTS connection of `keys` (None:
        all of them). True when the request could be made; the caller still confirms against /connz."""
        if not self.nats_url or not seed.exists():
            return False
        try:
            server_id = client.get("/varz").raise_for_status().json()["server_id"]
            conns = client.get("/connz", params={"acc": AGENTS_ACCOUNT, "auth": "true", "limit": 4096})
            cids = pick(conns.raise_for_status().json().get("connections") or [], keys)
            failed = {cid: why for cid, why in (kick(self.nats_url, seed, server_id, cids) if cids else {}).items() if why}
        except Exception:  # no kick: the reload path below still applies
            log.exception("could not kick agent connections through the system account")
            return False
        if failed:  # a connection that closed by itself in the meantime is fine; /connz decides
            log.warning("agent kick: the server did not close %s", failed)
        return True

    def confirm_agent_disconnect(self, keys: set[str]) -> bool:
        return self._broker_cutoff(keys, retry_reload=True)[0]

    def update_kill_switch_bus(self, on: bool) -> bool | None:
        try:
            if on:
                return self._broker_cutoff(None, retry_reload=True)[0]
            self.reconcile_bus()
        except OSError:
            log.exception("could not apply the agent kill switch to the broker")
            return False
        return None

    def _bus(self, scope: dict) -> dict:
        ident = scope["id"] or "agents"
        keys = None
        if scope["kind"] == "started_by":
            keys = {u.nkey for u in agent_users(self.gw.db, self.gw.clock()) if u.principal_id == ident}
        try:
            confirmed, detail = self._broker_cutoff(keys)
        except OSError:
            log.exception("could not restrict the hub agent account")
            confirmed, detail = False, "The narrowed configuration has no live broker confirmation"
        return target("nats", ident, confirmed, detail)

    def activate(self, p: Principal, ctx, data: dict, key: str) -> dict:
        self.owner_only(p)
        with self._lock:
            with self.gw.db.session.begin() as s:
                replay = s.scalar(select(StopRow).where(StopRow.key == key))
                if replay is not None:
                    if {**replay.request, "scope": self._effective_scope(replay)} != data or replay.owner_id != p.id:
                        raise ApiError(409, "conflict", "That Idempotency-Key already names another Stop")
                    return self.view(replay)
                self._require_target(data["scope"])
                now, minutes = self.gw.clock(), MINUTES.get(data["duration"])
                stored, targets = self._stored_request(data)
                row = StopRow(id=new_id("stop"), key=key, owner_id=p.id, request=stored, created_at=now,
                              expires_at=now + timedelta(minutes=minutes) if minutes is not None else None,
                              resumed_at=None, targets=targets, app_recovery=None)
                s.add(row)
                stop_id = row.id
            results = self._apply(p, ctx, data, stop_id)
            with self.gw.db.session.begin() as s:
                row = s.get(StopRow, stop_id)
                marker = self._marker(row)
                row.targets = [marker, *results] if marker is not None else results
                out = self.view(row)
            self._emit(p, out, "applied")
            return out

    @staticmethod
    def _stored_request(data: dict) -> tuple[dict, list[dict] | None]:
        scope = data["scope"]
        if scope["kind"] not in SCOPED_CATEGORIES:
            return data, None
        category, label = SCOPED_CATEGORIES[scope["kind"]]
        marker = target("scope", f"other {label}", False, f"Only {scope['id']} was stopped. Other {label} keep running.")
        return {**data, "scope": {"kind": "category", "id": category}}, [{**marker, "exact": scope}]

    @staticmethod
    def _stops_category(data: dict, category: str) -> bool:
        scope = data["scope"]
        return scope == {"kind": "category", "id": category} or (scope["kind"] == "everything" and data["level"] != "pause")

    def _require_target(self, scope: dict) -> None:
        kind, ident = scope["kind"], scope["id"]
        if kind == "app":
            state = self.gw.repo.get_app_state(ident)
            if state is None or state.status == "not_installed":
                raise ApiError(404, "not_found", "No installed app with that ID")
        if kind == "machine" and self.app.state.machines.repo.get(ident) is None:
            raise ApiError(404, "not_found", "No managed virtual machine with that name")

    def _covers(self, row: StopRow, kind: str, name: str) -> bool:
        scope = self._effective_scope(row)
        return scope == {"kind": kind, "id": name} or self._stops_category(
            {**row.request, "scope": scope}, SCOPED_CATEGORIES[kind][0]
        )

    def _holds_target(self, row: StopRow, kind: str, name: str) -> bool:
        return self._covers(row, kind, name) and (
            self._timed_hold(row) or self._effective_scope(row)["kind"] == "everything"
        )

    def _stop_app(self, stop_id: str, name: str) -> dict:
        if self.apps is None:
            return target("app", name, False, "Kubernetes is unavailable for app Stop")

        def checkpoint(changes: list[dict]) -> None:
            with self.gw.db.session.begin() as s:
                row = s.get(StopRow, stop_id)
                row.app_recovery = [*(row.app_recovery or []), *changes]

        confirmed, detail = self.apps.freeze(name, checkpoint)
        return target("app", name, confirmed, detail)

    @staticmethod
    def _machine_names(action: Action) -> set[str]:
        return {name for key in ("name", "source") if (name := action.params.get(key))}

    def _stop_machine(self, stop_id: str, name: str, busy: set[str]) -> dict:
        if self.machines is None:
            return target("machine", name, False, "KubeVirt is unavailable for machine Stop")
        if name in busy:
            return target("machine", name, False, "A machine action is still in progress")

        def checkpoint(item: dict) -> None:
            with self.gw.db.session.begin() as s:
                row = s.get(StopRow, stop_id)
                existing = [i for i in row.machine_recovery or [] if i["name"] != name]
                row.machine_recovery = [*existing, {"name": name, **item}]

        confirmed, detail = self.machines.pause(name, checkpoint)
        return target("machine", name, confirmed, detail)

    def _resume_machines(self, row: StopRow, others: list[StopRow]) -> None:
        for item in row.machine_recovery or []:
            key = item["name"], item["uid"]
            hold = next((other for other in others if self._holds_target(other, "machine", item["name"])
                         or any((i["name"], i["uid"]) == key for i in other.machine_recovery or [])), None)
            if hold is not None:
                plans = {(i["name"], i["uid"]): i for i in hold.machine_recovery or []}
                if not (plans.get(key) or {}).get("transition"):
                    plans[key] = item
                hold.machine_recovery = list(plans.values())
            elif self.machines is None or not self.machines.resume(item):
                raise ApiError(409, "conflict", "KubeVirt did not confirm machine recovery. This Stop remains active.")
        row.machine_recovery = None

    def _resume_apps(self, row: StopRow, others: list[StopRow]) -> None:
        for item in row.app_recovery or []:
            key = self._app_workload(item)
            hold = next((other for other in others if self._holds_target(other, "app", item["app"])
                         or any(self._app_workload(plan) == key for plan in other.app_recovery or [])), None)
            if hold is not None:
                plans = {self._app_workload(plan): plan for plan in hold.app_recovery or []}
                if key not in plans or row.created_at <= hold.created_at:
                    plans[key] = item
                hold.app_recovery = list(plans.values())
            elif self.apps is None or not self.apps.resume(item):
                raise ApiError(409, "conflict", "Kubernetes did not confirm app recovery. This Stop remains active.")
        row.app_recovery = None

    @staticmethod
    def _app_workload(item: dict) -> tuple[str, str, str, str]:
        return item["app"], item["kind"], item["name"], item["uid"]

    def _apply(self, p: Principal, ctx, data: dict, stop_id: str) -> list[dict]:
        scope, level = data["scope"], data["level"]
        kind, ident = scope["kind"], scope["id"]
        all_ = kind == "everything"
        categories = {ident} if kind == "category" else set()
        results = self._actions(p, scope, level)
        if all_ or "agents" in categories or kind == "started_by":
            agent = ident if kind == "started_by" else None
            results.extend([target("agent", agent or "all", self.agent_held(agent), "The gateway refuses agent requests"),
                            self._bus(scope)])
        if all_ or categories & {"sessions", "tokens"}:
            for category in ("sessions", "tokens"):
                if category in categories or (all_ and level != "pause"):
                    results.extend(self._credentials(p, ctx, category))
        if kind in {"place", "node"}:
            results.append(target("scope", ident, False, "The gateway has no inventory-wide place or node control"))
        freeze_everything = all_ and level != "pause"
        if self._stops_category(data, "apps"):
            apps = self.gw.repo.list_app_states()
            results.extend(self._stop_app(stop_id, name) for name, state in apps.items() if state.status == "installed")
        elif kind == "app":
            busy = any(self._action_matches(scope, action)
                       for action in self.gw.repo.list(states={"accepted", "dispatched"}))
            outcome = self._stop_app(stop_id, ident)
            if busy and outcome["status"] == "confirmed":
                outcome = target("app", ident, False, "Switched off, but an app action is still running and can start it again.")
            results.append(outcome)
        if self._stops_category(data, "machines") or kind == "machine":
            busy = {name for action in self.gw.repo.list(states={"accepted", "dispatched"})
                    if action.type.startswith("machine.") for name in self._machine_names(action)}
            names = [ident] if kind == "machine" else [machine["name"] for machine in self.app.state.machines.repo.all()]
            results.extend(self._stop_machine(stop_id, name, busy) for name in names)
        elif kind == "node":
            results.extend(target("machine", machine["name"], False, "Live machine placement on this node was not verified")
                           for machine in self.app.state.machines.repo.all() if machine["node_id"] == ident)
        if "network" in categories or freeze_everything:
            results.append(target("network", "all", False, "No confirmed uplink or remote-access Stop adapter"))
        if "physical" in categories or freeze_everything:
            results.append(target("physical", "all", False, "Physical commands require their own human approval"))
        integrations = getattr(self.app.state, "integrations", None)
        if integrations is not None and ("physical" in categories or all_):
            # Every device integration gets the stop at every level, with no approval (sdk/contracts/integrations.md).
            results.extend(integrations.stop_all(stop_id, level))
        return results

    def resume(self, p: Principal, id: str) -> dict:
        self.owner_only(p)
        with self._lock:
            with self.gw.db.session.begin() as s:
                row = s.get(StopRow, id)
                if row is None:
                    raise ApiError(404, "not_found", "No such Stop")
                if row.resumed_at is not None:
                    return self.view(row)
                other_holds = list(s.scalars(select(StopRow).where(StopRow.id != id, StopRow.resumed_at.is_(None))))
                self._resume_apps(row, other_holds)
                self._resume_machines(row, other_holds)
                row.resumed_at = self.gw.clock()
                out = self.view(row)
            try:
                self.reconcile_bus()
            except OSError:
                log.exception("could not rewrite agent accounts after owner resume")
            self._emit(p, out, "resumed")
            return out

    def physical_held(self) -> bool:
        """A live Stop of everything or of physical things: the machines' stop note counts it as the
        motion lockout (D-029 N7). A timed Stop counts until it ends; Stop everything until resumed."""
        for row in self.live():
            scope = self._effective_scope(row)
            if scope["kind"] == "everything" or (scope == {"kind": "category", "id": "physical"} and self._timed_hold(row)):
                return True
        return False

    def _emit(self, p: Principal, result: dict, phase: str) -> None:
        for listener in list(self.listeners):
            try:
                listener(phase == "applied")
            except Exception as exc:  # noqa: BLE001 - Stop itself already holds in the gateway
                log.warning("Stop listener failed: %s", exc.__class__.__name__)
        self.gw.events.publish_event("system", "stop", {"stop_id": result["id"], "scope": result["scope"],
                                     "level": result["level"], "phase": phase,
                                     "unconfirmed": sum(t["status"] == "unconfirmed" for t in result["targets"])},
                                     principal=p.as_dict(), severity="warning" if phase == "applied" else "info")
