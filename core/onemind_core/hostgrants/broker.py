# SPDX-License-Identifier: Apache-2.0
"""The broker: a host grant is pending until an owner approves it, active until the owner revokes it.

Flow (contract §12.5 feature action, #186 E2):
1. An owner or an agent files `host.grant` for one app and one thing (kinds.py). The action waits
   in awaiting_approval; nothing is granted yet, and the approval card shows the app, the kind,
   the device node and the reason.
2. Only a person with role owner approves it (actions.py refuses everyone else, and a standing
   approval never covers an unregistered-in-automation type), at the security-settings level (L2,
   identity/levels.py TYPE_ROWS, as for a plugin key change; D-028). It is on the hard floor's
   grants-access list (permissions/floor.py), so the password alone never approves it (D-045). `activate` checks again that the
   approval came from an owner before it writes the grant.
3. The executor asks `allowance(app_id)` at every render; the sandbox (policy.py) then allows
   exactly the granted node, host network or capability for that app, nothing wider.
4. `revoke` turns the grant off at once, and then takes it away from the app that runs with it
   (endpoint audit 2026-12-06): a running app is rendered again under the reduced allowance and
   re-applied through the executor's normal update step; if that render is refused (the app's
   manifests still ask for the device) or fails, the app is stopped (scaled to zero, data kept). A
   stopped app is left stopped, and start or restart is refused until it is rendered again (update,
   or remove and install), because both reuse the old render. Each outcome is audited as
   `hostgrant.enforced`.
"""

from __future__ import annotations

import inspect
import logging
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .. import lifecycle as lc
from ..actions import ActionRequest, FeatureAction
from ..catalog import APP_ID_RE
from ..errors import ApiError
from ..executors import ExecResult
from ..identity.models import utc
from . import kinds
from .kinds import HostAllowance
from .models import HostGrantRepository, HostGrantRow, grant_id

ACTION_TYPE = "host.grant"
log = logging.getLogger("onemind.hostgrants")
# Lifecycle steps that reuse the app's current render instead of rendering it again.
REUSES_RENDER = frozenset({"app.start", "app.restart", "app.configure"})
# Steps after which the app no longer runs a render older than a revocation that came before the request.
RENDERS_AGAIN = frozenset({"app.install", "app.update", "app.remove", "app.delete_data"})


class GrantParams(BaseModel):
    """What the owner approves: one app, one thing, and why the app needs it."""

    model_config = ConfigDict(extra="forbid")
    app_id: str = Field(pattern=APP_ID_RE.pattern, max_length=59)
    kind: Literal["device", "gpu", "host-network", "realtime"]
    device_class: Literal["usb-serial", "usb", "video"] | None = None
    path: str | None = Field(default=None, min_length=1, max_length=220)
    reason: str = Field(min_length=1, max_length=300)

    @model_validator(mode="after")
    def _one_thing(self):
        why = kinds.problem(self.kind, self.device_class, self.path)
        if why:
            raise ValueError(why)
        if not self.reason.strip():
            raise ValueError("reason must not be blank")
        return self


def grant_json(row: HostGrantRow) -> dict:
    return {
        "id": row.id, "app_id": row.app_id, "kind": row.kind, "device_class": row.device_class, "path": row.path,
        "reason": row.reason, "active": row.active, "granted_at": utc(row.granted_at), "approved_by": row.approved_by,
        "action_id": row.action_id, "revoked_at": utc(row.revoked_at) if row.revoked_at else None,
        "revoked_by": row.revoked_by, "enforced_at": utc(row.enforced_at) if row.enforced_at else None,
    }


class HostGrantBroker:
    def __init__(self, gw):
        self.gw = gw
        self.repo = HostGrantRepository(gw.db)
        gw.actions.register_type(ACTION_TYPE, FeatureAction(
            "sensitive", self.activate, requesters=frozenset({"agent"}), params_model=GrantParams,
            check_request=self.check_request, check=self.check_action, risk_for=lambda _: "sensitive",
        ))
        # The executor asks at every render; an executor without the hook (a test double) ignores it.
        try:
            gw.executor.host_grants = self.allowance
        except AttributeError:
            pass
        gw.actions.app_checks.append(self.check_lifecycle)
        gw.actions.after_dispatch.append(self.after_dispatch)

    # ---- reads ---------------------------------------------------------------------------------
    def owner(self, principal, what: str) -> None:
        if not principal.is_owner:
            self.gw.audit.append("authz.denied", principal.as_dict(), None, {"attempted": what, "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", f"{principal.kind}/{principal.role} may not {what}")

    def grants(self, principal, app_id: str | None) -> list[dict]:
        self.owner(principal, "read host grants")
        return [grant_json(r) for r in self.repo.list(app_id)]

    def allowance(self, app_id: str) -> HostAllowance:
        return HostAllowance.of((r.kind, r.path) for r in self.repo.list(app_id, active_only=True))

    # ---- request and approval ------------------------------------------------------------------
    def request(self, principal, body) -> dict:
        params = {"app_id": body.app_id, "kind": body.kind, "device_class": body.device_class,
                  "path": body.path, "reason": body.reason.strip()}
        params = {k: v for k, v in params.items() if v is not None}
        return self.gw.actions.create(principal, ActionRequest(
            type=ACTION_TYPE, params=params, idempotency_key=body.idempotency_key, expires_at=body.expires_at))[0]

    def _problem(self, params: dict) -> tuple[int, str, str] | None:
        app = self.gw.catalog.get(params["app_id"])
        if app is None:
            return 404, "not_found", "no such app"
        if app.summary().get("tier") == "community":
            return 409, "conflict", "a community-tier app never gets a host grant (Z-21); it must be Verified"
        row = self.repo.get(self._id(params))
        if row is not None and row.active:
            return 409, "conflict", "this host grant is already active"
        return None

    @staticmethod
    def _id(params: dict) -> str:
        return grant_id(params["app_id"], params["kind"], params.get("device_class"), params.get("path"))

    def check_request(self, params: dict, principal) -> None:
        found = self._problem(params)
        if found:
            raise ApiError(*found)

    def check_action(self, action) -> str | None:
        found = self._problem(action.params)
        if found:
            return found[2]
        return self._revoked_since(action)

    def _revoked_since(self, action) -> str | None:
        """A revocation is final for every request filed before it: the owner files a new one."""
        row = self.repo.get(self._id(action.params))
        if row is not None and row.revoked_at is not None and utc(action.created_at) <= utc(row.revoked_at):
            return "this host grant was revoked after the request was filed; request it again"
        return None

    def activate(self, action, finish) -> None:
        decided = self.gw.repo.get(action.id)
        by = (decided.decided_by or {}) if decided else {}
        if by.get("kind") != "person" or by.get("role") != "owner":  # never an agent, automation or policy
            finish(ExecResult("failed", "a host grant is activated only by an owner's approval"))
            return
        stale = self.check_action(action)
        if stale:
            finish(ExecResult("failed", stale))
            return
        p = action.params
        values = dict(id=self._id(p), app_id=p["app_id"], kind=p["kind"], device_class=p.get("device_class"),
                      path=p.get("path"), reason=p["reason"], active=True, granted_at=self.gw.clock(),
                      approved_by=str(by.get("id")), action_id=action.id, revoked_at=None, revoked_by=None)
        if not self.repo.activate(values):
            finish(ExecResult("failed", "this host grant is already active"))
            return
        self.gw.audit.append("hostgrant.activated", by, action.id, {k: p.get(k) for k in ("app_id", "kind", "device_class", "path")})
        finish(ExecResult("succeeded", f"host grant {p['kind']} active for {p['app_id']}"))

    # ---- revocation ----------------------------------------------------------------------------
    def revoke(self, principal, gid: str) -> dict:
        self.owner(principal, "revoke host grants")
        row = self.repo.get(gid)
        if row is None or not row.active:
            raise ApiError(404, "not_found", "no active host grant with this id")
        if not self.repo.revoke(gid, principal.id, self.gw.clock()):
            raise ApiError(404, "not_found", "no active host grant with this id")
        self.gw.audit.append("hostgrant.revoked", principal.as_dict(), row.action_id,
                             {"id": gid, "app_id": row.app_id, "kind": row.kind, "path": row.path})
        how = self.enforce(row.app_id, gid)
        return {**grant_json(self.repo.get(gid)), "enforcement": how}

    # ---- taking a revoked grant away from the app ------------------------------------------------
    def _run(self, action_type: str, entry, ctx: lc.ExecContext):
        run = self.gw.executor.run
        try:
            if "ctx" in inspect.signature(run).parameters:
                return run(action_type, entry, agent=None, ctx=ctx)
            return run(action_type, entry, agent=None)
        except Exception as exc:  # unknown effect: report it, never claim the grant is gone
            log.exception("host grant enforcement: %s %s crashed", action_type, entry.id)
            return ExecResult("outcome_unknown", f"executor error: {exc.__class__.__name__}")

    def enforce(self, app_id: str, gid: str | None = None) -> str:
        """Make the app stop running with its revoked grants. Returns redeployed | stopped | not_running |
        due (a stopped or busy app: start and restart wait for a new render) | failed."""
        acts, now = self.gw.actions, self.gw.clock
        state = acts.repo.get_app_state(app_id)
        status = state.status if state else None
        entry = self.gw.catalog.get(app_id)
        message = ""
        if status in (None, "removed") or entry is None:
            how = "not_running"
        elif status != "installed":
            # stopped (old render at zero replicas), failed, unknown or an action in flight: nothing is
            # started just to re-render it; check_lifecycle holds start/restart and after_dispatch retries.
            return "due"
        else:
            runtime = acts.repo.get_runtime(app_id)
            acts.repo.set_app_state(app_id, "updating", now(), state.action_id)  # holds other lifecycle actions
            result = None
            if runtime is None or runtime.bundle_sha256 in (None, lc.bundle_sha256(entry)):
                # The same bundle that runs now, rendered again without the grant (never a version jump).
                params = {"app_id": app_id}
                ctx = lc.ExecContext(params=params, settings=dict(runtime.settings) if runtime else {},
                                     placement=acts._schedule(entry, "app.update", params))
                result = self._run("app.update", entry, ctx)
            if result is not None and result.outcome == "succeeded":
                acts.repo.set_app_state(app_id, "installed", now(), state.action_id)
                how, message = "redeployed", result.message
            else:
                stopped = self._run("app.stop", entry, lc.ExecContext(params={"app_id": app_id}))
                if stopped.outcome == "succeeded":
                    acts.repo.set_app_state(app_id, "stopped", now(), state.action_id)
                    how = "stopped"
                    message = result.message if result is not None else "a newer version is in the catalog; update the app"
                else:
                    acts.repo.set_app_state(app_id, "unknown" if stopped.outcome == "outcome_unknown" else "failed",
                                            now(), state.action_id)
                    how, message = "failed", stopped.message
        if how == "failed":
            self.gw.audit.append("hostgrant.enforce_failed", None, None, {"id": gid, "app_id": app_id, "message": message[:300]})
            return how
        # Stopped: nothing runs with the grant, but its old render remains at zero replicas, so the grant stays
        # due (enforced_at None) and start or restart waits for a new render.
        enforced = [r.id for r in self.repo.due(app_id)] if how == "stopped" else self.repo.mark_enforced(app_id, now())
        for each in enforced:
            self.gw.audit.append("hostgrant.enforced", None, None,
                                 {"id": each, "app_id": app_id, "how": how, "message": message[:300]})
        return how

    def check_lifecycle(self, action_type: str, params: dict, app, phase: str) -> None:
        if action_type in REUSES_RENDER and self.repo.due(app.id):
            raise ApiError(409, "stale_precondition",
                           f"a host grant of {app.id} was revoked and its current render still uses it: update it "
                           "(or remove and install it, data kept) so it runs without the grant", reason="host_grant_revoked")

    def after_dispatch(self, a, outcome: str) -> None:
        app_id = (a.params or {}).get("app_id") if a.type.startswith("app.") else None
        if not app_id or not self.repo.due(app_id):
            return
        if outcome == "succeeded" and a.type in RENDERS_AGAIN and all(
                utc(a.created_at) > utc(r.revoked_at) for r in self.repo.due(app_id)):
            for gid in self.repo.mark_enforced(app_id, self.gw.clock()):
                self.gw.audit.append("hostgrant.enforced", None, a.id,
                                     {"id": gid, "app_id": app_id, "how": a.type.split(".", 1)[1], "message": ""})
            return
        self.enforce(app_id)  # an action that was already running when the grant was revoked has settled
