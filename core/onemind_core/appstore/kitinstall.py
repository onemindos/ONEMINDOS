# SPDX-License-Identifier: Apache-2.0
"""kit.install: every app of a kit installed under one approval (founder "Market kits", after #1776).

Why one approval is safe here, in plain words. A kit is a list of apps (appstore/kits.py). Installing it one
app at a time meant one card per app; this action puts every member's own install plan on one card instead,
and changes nothing about what each install needs:

- The plan is made of each member's ordinary app.install plan (ActionService.render: pinned image digests,
  egress, network paths, plugin grants, the machine it runs on, the offline facts of #1755), plus the member's
  tier, licence class, risk level with its reasons (risk.py), host ports and data volumes. The card lists every
  app and every risk. Members already installed are listed and left alone.
- The fingerprint (plan_sha256) covers every member's plan. At approval each member is rendered again; a
  member whose plan, tier, licence or risk level changed answers 409 plan_changed, so the owner is asked again.
- At approval every member is checked again as a single install would be (tier blocked, a scan that is
  missing, stale or failed, a KEV CVE, a Red level), and so are its secrets, dependencies and host fit. One
  member that fails fails the whole kit with a plain reason naming it; nothing is ever skipped silently.
- What one approval cannot do for a kit, it refuses and says so: a licence class that is not green (the owner
  types the app id), a Red app (L2 in person), an old shipped scan (accept_scan) or secrets the owner types in.
  Those apps are installed on their own.
- After approval each member is installed in kit order by its own app.install, filed and approved for the kit
  (`approved_via: kit.install` in its audit lines), so the scan gate, claims, install hooks, secrets and agent
  grants all run exactly as for a single install. When one fails, the apps this kit installed are removed again
  in reverse order (app.remove: the workloads go, the data stays on the box) and the result says exactly what
  was installed, what failed, what was undone and what could not be. #1734's app.rollback returns an app to an
  earlier kept release; a kit only installs apps that were not installed, so they have no earlier release and
  removal is their undo.

Who: whoever may request app.install may request kit.install (the owner, or an agent; an adult, guest or child
may not), and only the owner approves. An agent never approves. A standing approval covers kit.install only if
it would cover every member's app.install; app.install is `sensitive`, which no standing approval covers
(§12.3), so kit.install is registered `sensitive` too and always waits for the owner.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .. import ai_policy
from .. import lifecycle as lc
from ..auth import Principal
from ..catalog import APP_ID_RE, GREEN_LICENCE_CLASSES, AppEntry
from ..errors import ApiError
from ..executors import ExecResult
from ..ledger import Action, iso, new_action_id
from ..risk import assess
from ..scan import scan_problem
from . import deps, hostports
from .kits import KIT_ID_RE, read_kits

if TYPE_CHECKING:
    from ..context import Gateway

log = logging.getLogger("onemind.appstore.kits")

KIT_INSTALL = "kit.install"
MAX_KIT_APPS = 50
CHILD_TTL = timedelta(hours=1)
# What must be the same at approval as at the request for the approval to stand (the stored plan is hashed whole;
# these are compared against a fresh render, so a scan age that moves by a day does not re-ask by itself).
_COMPARED = ("app_id", "action", "plan_sha256", "tier", "licence_class")
_VOLUME_FILES = 64
_VOLUME_FILE_BYTES = 512 * 1024


class KitInstallParams(BaseModel):
    """kit.install: the kit, and optionally which of its apps (default: every app of the kit not yet installed)."""

    model_config = ConfigDict(extra="forbid")
    kit_id: str = Field(min_length=1, max_length=63, pattern=KIT_ID_RE.pattern)
    apps: list[str] | None = Field(default=None, min_length=1, max_length=MAX_KIT_APPS)

    @field_validator("apps")
    @classmethod
    def _apps(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        if len(set(v)) != len(v):
            raise ValueError("apps names an app twice")
        if not all(isinstance(a, str) and len(a) <= 59 and APP_ID_RE.match(a) for a in v):
            raise ValueError("apps holds an id that is not an app id")
        return v


def data_volumes(app: AppEntry) -> list[dict]:
    """The data volumes the app's manifests declare (PersistentVolumeClaims and StatefulSet claim templates), read as
    data from the manifest folder; never rendered or run. [] when the folder cannot be read."""
    try:
        folder = app.manifests_dir
    except ValueError:
        return []
    if not folder.is_dir():
        return []
    out: list[dict] = []
    files = sorted(p for p in folder.rglob("*") if p.suffix in (".yaml", ".yml") and p.is_file())[:_VOLUME_FILES]
    for path in files:
        try:
            if path.stat().st_size > _VOLUME_FILE_BYTES:
                continue
            docs = list(yaml.safe_load_all(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, yaml.YAMLError):
            continue
        for doc in docs:
            if not isinstance(doc, dict):
                continue
            if doc.get("kind") == "PersistentVolumeClaim":
                out.append(_claim(doc))
            elif doc.get("kind") == "StatefulSet":
                spec = doc.get("spec") if isinstance(doc.get("spec"), dict) else {}
                out.extend(_claim(t) for t in spec.get("volumeClaimTemplates") or [] if isinstance(t, dict))
    return out


def _claim(doc: dict) -> dict:
    md = doc.get("metadata") if isinstance(doc.get("metadata"), dict) else {}
    spec = doc.get("spec") if isinstance(doc.get("spec"), dict) else {}
    res = spec.get("resources") if isinstance(spec.get("resources"), dict) else {}
    req = res.get("requests") if isinstance(res.get("requests"), dict) else {}
    return {"name": str(md.get("name") or ""), "size": str(req["storage"]) if req.get("storage") is not None else None}


def _same(old: dict, new: dict) -> str | None:
    """The first fact that differs between the requested member row and a fresh one, or None."""
    for key in _COMPARED:
        if old.get(key) != new.get(key):
            return key
    if (old.get("risk") or {}).get("level") != (new.get("risk") or {}).get("level"):
        return "risk"
    return None


class KitInstaller:
    """Registers kit.install on the action service and composes, checks and runs it."""

    def __init__(self, gw: Gateway):
        from ..actions import FeatureAction  # imported late: actions imports the app store

        self.gw = gw
        gw.actions.register_type(KIT_INSTALL, FeatureAction(
            "sensitive", self._run, frozenset({"agent"}), check=self._check, params_model=KitInstallParams,
            check_request=self.check_request, plan_for=self.plan_for, background=True))

    # ---- who may ask ------------------------------------------------------------------------------
    def may_request(self, p: Principal) -> bool:
        """Exactly who may request a single app.install: the owner or an agent, never an adult, guest or child."""
        return p.can_request_actions and p.kind in ("person", "agent") and p.may_request_action("app.install") and (
            p.is_owner or p.kind == "agent")

    def check_request(self, params: dict, p: Principal) -> None:
        """Before a kit.install is filed: the caller may install apps, every member can be requested as a single
        install by this caller (an agent that read third-party text only names apps visible to AI), and the
        permission rules let this caller ask for each member's app.install."""
        acts = self.gw.actions
        if not self.may_request(p):
            raise acts._deny(p, f"request {KIT_INSTALL}")
        plan = self.compose(params, "request")
        tainted = acts.taint.get(p.id, p.kind) is not None
        for row in plan["apps"]:
            if row["action"] != "install":
                continue
            app = self.gw.catalog.get(row["app_id"])
            if tainted and app is not None:
                try:
                    ai_policy.require(app.manifest, ai_policy.CATALOG)
                except ai_policy.AIPolicyDenied as exc:
                    raise acts._deny(p, f"request {KIT_INSTALL} with {row['app_id']!r} after reading third-party "
                                        f"text: {exc.decision.reason}") from None
            acts._gate({"id": p.id, "kind": p.kind}, "app.install", {"app_id": row["app_id"]},
                       lc.TYPES["app.install"].risk, plan=row["plan"])

    # ---- the plan ---------------------------------------------------------------------------------
    def plan_for(self, params: dict) -> dict:
        """The plan stored with the request and fingerprinted whole (actions.feature_plan)."""
        plan = self.compose(params, "request")
        for row in plan["apps"]:
            row.pop("plan", None)  # the member's own plan is summarised in the row; its fingerprint stays
        return plan

    def _risk(self, app: AppEntry, now: datetime) -> dict:
        gate = getattr(self.gw.actions, "risk_gate", None)
        return gate.describe(app, now) if gate is not None else assess(app, now, False)

    def compose(self, params: dict, phase: str) -> dict:
        """Every member's install plan on one card. Raises 404 for an unknown kit, 422 for an app that is not in it,
        and 409 kit_member_refused naming each member that cannot be installed under one approval."""
        kit_id = params["kit_id"]
        docs, _ = read_kits(self.gw.settings.apps_dir)
        doc = docs.get(kit_id)
        if doc is None:
            raise ApiError(404, "not_found", "no such kit")
        ids = [m["id"] for m in doc["apps"]]
        wanted = params.get("apps")
        if wanted is not None:
            stray = [a for a in wanted if a not in ids]
            if stray:
                raise ApiError(422, "conflict", f"not in kit {kit_id}: {', '.join(stray)}", reason="not_in_kit")
        chosen = [m for m in doc["apps"] if wanted is None or m["id"] in wanted]
        now = self.gw.clock()
        statuses = {a: s.status for a, s in self.gw.repo.list_app_states().items() if s.status != "removed"}
        rows: list[dict] = []
        refused: list[str] = []
        earlier: list[str] = []
        for m in chosen:
            app_id = m["id"]
            base = {"order": len(rows) + 1, "app_id": app_id, "why": str(m.get("why") or ""),
                    "optional": m.get("optional") is True}
            if statuses.get(app_id) == "installed":
                app = self.gw.catalog.get(app_id)
                name = ((app.manifest.get("metadata") or {}).get("name") if app else None) or app_id
                rows.append({**base, "name": name, "action": "already_installed"})
                continue
            row, problem = self._member(base, phase, statuses, earlier, now)
            if problem:
                refused.append(problem)
                continue
            rows.append(row)
            earlier.append(app_id)
        name = doc["name"]
        if refused:
            tail = "Nothing was installed." if phase == "approve" else "Nothing was filed."
            raise ApiError(409, "stale_precondition",
                           f"{name} cannot be installed under one approval: " + "; ".join(refused) + f". {tail}",
                           reason="kit_member_refused",
                           details=[{"field": "kit.apps", "problem": r[:300]} for r in refused[:MAX_KIT_APPS]])
        installs = [r for r in rows if r["action"] == "install"]
        if not installs:
            raise ApiError(409, "stale_precondition", f"Every app of {name} you named is already installed.",
                           reason="kit_installed")
        return self._card(doc, rows, installs)

    def _member(self, base: dict, phase: str, statuses: dict, earlier: list[str], now: datetime
                ) -> tuple[dict, str | None]:
        """(the member's row, why it cannot be installed under one approval or None)."""
        acts = self.gw.actions
        app_id = base["app_id"]
        app, rendered, problem = acts.render("app.install", {"app_id": app_id})
        if app is None:
            return base, f"{app_id} is not in this box's catalogue"
        if problem:
            return base, problem
        md = app.manifest.get("metadata") or {}
        name = md.get("name") or app_id
        plan = rendered["plan"]
        obj = (plan.get("objects") or [{}])[0] or {}
        risk = self._risk(app, now)
        row = {
            **base, "name": name, "version": str(md["version"]) if md.get("version") is not None else None,
            "action": "install", "plan_sha256": rendered["plan_sha256"], "tier": md.get("tier"),
            "licence_class": app.licence_class,
            "risk": {"level": risk["level"], "approval": risk.get("approval"),
                     "reasons": [r["text"] for r in risk.get("reasons") or []]},
            "images": list(plan.get("images") or []), "egress": list(plan.get("egress") or []),
            "network_paths": list(plan.get("network_paths") or []),
            "ports": [hp.to_json() for hp in hostports.declared(app.manifest)],
            "volumes": data_volumes(app), "plugin_grants": list(obj.get("plugin_grants") or []),
            "agent": plan.get("agent"), "placement": obj.get("placement"),
            "warnings": list(plan.get("warnings") or []), "offline": plan.get("offline"),
            "plan": plan,
        }
        problem = self._hard_problem(app, name, phase, statuses, earlier)
        if problem is None and phase == "approve":
            problem = self._approval_problem(app, name, plan, risk, now)
        return row, problem

    def _hard_problem(self, app: AppEntry, name: str, phase: str, statuses: dict, earlier: list[str]) -> str | None:
        """What refuses a member at the request and again at approval."""
        if (app.manifest.get("metadata") or {}).get("tier") == "blocked":
            return f"{name} is tier blocked; a human has to review it first"
        if app.licence_class not in GREEN_LICENCE_CLASSES:
            return (f"{name} has licence class {app.licence_class}, which you accept by typing its id: install it on "
                    "its own")
        secrets = self.gw.actions.app_secrets
        if secrets is not None and app.secrets:
            try:
                secrets.prepare(SimpleNamespace(type="app.install", id=None), app, None)
            except ApiError as exc:
                return f"{name} needs values you enter yourself ({exc.message}): install it on its own"
        for hook in self.gw.actions.app_checks:
            try:
                hook("app.install", {"app_id": app.id}, app, phase)
            except ApiError as exc:
                if exc.reason == "dependency_missing" and not deps.unsatisfied(
                        app.manifest, deps.providing(statuses) | set(earlier)):
                    continue  # an app earlier in this kit provides it; it is installed first
                return f"{name}: {exc.message}"
        return None

    def _approval_problem(self, app: AppEntry, name: str, plan: dict, risk: dict, now: datetime) -> str | None:
        """The checks app.install makes at approval, made again for each member before the kit is accepted."""
        acts = self.gw.actions
        if acts.require_scan:
            problem = scan_problem(app.id, app.scan, now)
            if problem is not None:
                facts = plan.get("offline") or {}
                shipped = facts.get("scan") if facts.get("installs_offline") else None
                record = app.scan
                if not (shipped and shipped.get("valid_for_release") and (record is None or record.result == "pass")):
                    if shipped and record is None:
                        return (f"{name} installs with the scan its OS release shipped, which you confirm by typing its "
                                "id: install it on its own")
                    return f"{name}: {problem}"
        gate = getattr(acts, "risk_gate", None)
        kev = gate.kev_problem(app, now) if gate is not None else None
        if kev:
            return f"{name}: {kev}"
        if risk["level"] == "red":
            return f"{name} is Red, which needs you in person with your passkey: install it on its own"
        if risk["level"] == "blocked":
            hard = [r["text"] for r in risk.get("reasons") or []
                    if r.get("code") not in ("scan_missing", "scan_stale", "scan_invalid")]
            if hard:
                return f"{name} is blocked: {hard[0]}"
        return None

    @staticmethod
    def _card(doc: dict, rows: list[dict], installs: list[dict]) -> dict:
        names = ", ".join(f"{r['name']}" for r in installs)
        n = len(installs)
        warnings: list[str] = []
        risks: list[dict] = []
        for r in installs:
            level = r["risk"]["level"]
            head = f"{r['order']}. {r['name']} {r.get('version') or ''}".rstrip() + f": new install, risk {level}"
            reasons = list(r["risk"]["reasons"])
            warnings.append(head + (" (" + " ".join(reasons) + ")" if reasons and level != "green" else ""))
            if level != "green":
                risks.extend({"app_id": r["app_id"], "level": level, "text": t} for t in reasons)
            warnings.extend(f"{r['name']}: {w}" for w in r["warnings"])
            for p in r["ports"]:
                warnings.append(f"{r['name']}: uses host port {p['port']}/{p['protocol']}"
                                + (f" ({p['description']})" if p.get("description") else "") + ".")
            for v in r["volumes"]:
                warnings.append(f"{r['name']}: keeps its data in volume {v['name'] or '(unnamed)'}"
                                + (f" ({v['size']})" if v.get("size") else "") + ".")
        for r in rows:
            if r["action"] == "already_installed":
                warnings.append(f"{r['name']} is already installed and is left as it is.")
        warnings.append("Apps are installed one at a time in this order. If one fails, the apps this kit installed are "
                        "removed again (their data stays on the box), and the result says exactly what happened.")
        egress: list[str] = []
        for r in installs:
            egress.extend(e for e in r["egress"] if e not in egress)
        return {
            "summary": f"Install {n} {'app' if n == 1 else 'apps'} from {doc['name']} under one approval: {names}.",
            "kit": {"id": doc["id"], "name": doc["name"]},
            "apps": rows, "risks": risks, "warnings": warnings,
            "images": [i for r in installs for i in r["images"]], "egress": egress,
            "network_paths": [p for r in installs for p in r["network_paths"]],
            "volumes": [], "nodes": [],
        }

    # ---- approval ---------------------------------------------------------------------------------
    def _check(self, a: Action) -> str | None:
        """At approval: every member again (a refusal names it and nothing is installed), and the same plan."""
        fresh = self.compose(a.params, "approve")
        old = [r for r in (a.plan or {}).get("apps") or [] if isinstance(r, dict)]
        new = fresh["apps"]
        if [r.get("app_id") for r in old] != [r["app_id"] for r in new]:
            raise ApiError(409, "stale_precondition", "The apps of this kit changed since the request; ask again.",
                           reason="plan_changed")
        for o, n in zip(old, new, strict=True):
            what = _same(o, n)
            if what is not None:
                raise ApiError(409, "stale_precondition",
                               f"{n.get('name') or n['app_id']} changed since the request ({what.replace('_', ' ')}); "
                               "ask for the kit again so you see what it would install now.", reason="plan_changed")
        return None

    # ---- after approval ---------------------------------------------------------------------------
    def _run(self, a: Action, finish) -> None:
        approver = Principal(**{k: (a.decided_by or {})[k] for k in ("id", "kind", "role")})
        rows = [r for r in (a.plan or {}).get("apps") or [] if isinstance(r, dict) and r.get("action") == "install"]
        name = ((a.plan or {}).get("kit") or {}).get("name") or a.params["kit_id"]
        steps: list[dict] = []
        done: list[dict] = []
        failed: dict | None = None
        for row in rows:
            step = self._child(a, approver, "app.install", row, row.get("plan_sha256"))
            steps.append(step)
            if step["outcome"] != "succeeded":
                failed = step
                break
            done.append(row)
        if failed is None:
            finish(ExecResult("succeeded", f"Installed {len(done)} {'app' if len(done) == 1 else 'apps'} from {name}: "
                              + ", ".join(r["name"] for r in done) + ".", steps))
            return
        undone, stuck = [], []
        for row in reversed(done):
            step = self._child(a, approver, "app.remove", row, None)
            steps.append(step)
            (undone if step["outcome"] == "succeeded" else stuck).append((row, step))
        left = [r["name"] for r in rows[len(done) + 1:]]
        bad = next(r for r in rows if r["app_id"] == failed["app_id"])
        parts = [f"{name} was not installed: {bad['name']} "
                 + ("failed" if failed["outcome"] == "failed" else "ended with an unknown outcome")
                 + (f" ({failed['message']})" if failed.get("message") else "") + "."]
        if undone:
            parts.append("Undone: " + ", ".join(r["name"] for r, _ in undone)
                         + (" was" if len(undone) == 1 else " were") + " removed again (data kept on the box).")
        for row, step in stuck:
            parts.append(f"Could not remove {row['name']} again ({step.get('message') or step['outcome']}): it is "
                         "still installed; remove it from Apps.")
        if left:
            parts.append("Not started: " + ", ".join(left) + ".")
        if failed["outcome"] == "outcome_unknown":
            parts.append(f"Check {bad['name']} in Apps: the box could not tell whether it was installed.")
        elif not stuck:
            parts.append("Nothing from this kit is left installed.")
        outcome = "outcome_unknown" if failed["outcome"] == "outcome_unknown" or any(
            s["outcome"] == "outcome_unknown" for _, s in stuck) else "failed"
        finish(ExecResult(outcome, " ".join(parts)[:2000], steps))

    def _child(self, kit: Action, approver: Principal, action_type: str, row: dict, expect: str | None) -> dict:
        """File one app action for the kit and approve it as the kit's approver; the ordinary lifecycle runs it."""
        acts = self.gw.actions
        from ..automation import registry  # imported late: the registry imports the action module

        app_id = row["app_id"]
        step: dict[str, Any] = {"app_id": app_id, "step": "install" if action_type == "app.install" else "remove"}
        params = {"app_id": app_id}
        app, rendered, problem = acts.render(action_type, params)
        if app is None or problem:
            return {**step, "outcome": "failed", "message": problem or f"{app_id} is not in this box's catalogue"}
        if expect is not None and rendered["plan_sha256"] != expect:
            return {**step, "outcome": "failed", "reason": "plan_changed",
                    "message": "its plan changed after you approved the kit, so it was not run"}
        now = self.gw.clock()
        child = Action(
            id=new_action_id(), type=action_type, params=params, state="requested",
            requested_by=dict(kit.requested_by), idempotency_key=f"kit:{kit.id}:{action_type}:{app_id}",
            created_at=now, updated_at=now, expires_at=now + CHILD_TTL, plan=rendered["plan"],
            plan_sha256=rendered["plan_sha256"],
            risk=registry.effective_risk(action_type, params, lc.TYPES[action_type].risk))
        stored, created = acts.repo.create(child)
        if not created:
            return {**step, "outcome": "failed", "message": "this step was already filed once for this kit"}
        step["action_id"] = stored.id
        acts.audit.append("action.requested", kit.requested_by, stored.id, {
            "type": action_type, "params": params, "expires_at": iso(stored.expires_at),
            "requested_by": kit.requested_by.get("id"), "risk": stored.risk, "plan_sha256": stored.plan_sha256,
            "kit_action": kit.id})
        acts.repo.transition(stored.id, {"requested"}, "awaiting_approval", self.gw.clock())
        try:
            out = acts._approve(approver, stored.id, plan_sha256=rendered["plan_sha256"],
                                standing={"approved_via": KIT_INSTALL, "kit_action": kit.id})
        except ApiError as exc:
            acts.audit.append("action.rejected", approver.as_dict(), stored.id, {
                "attempted": "approve action", "status": exc.status, "error": exc.error, "message": exc.message,
                "kit_action": kit.id})
            if acts.repo.transition(stored.id, {"awaiting_approval"}, "cancelled", self.gw.clock()) is not None:
                acts.audit.append("action.cancelled", None, stored.id, {"reason": "kit_step_refused", "kit_action": kit.id})
                return {**step, "outcome": "failed", "message": exc.message}
            out = acts.get(stored.id)
        except Exception as exc:  # the effect is unknown: never retried, never treated as installed
            log.exception("kit %s: %s %s crashed", kit.id, action_type, app_id)
            return {**step, "outcome": "outcome_unknown", "message": f"error: {exc.__class__.__name__}"}
        state = out.get("state")
        result = out.get("result") or {}
        outcome = state if state in ("succeeded", "failed", "outcome_unknown") else "outcome_unknown"
        return {**step, "outcome": outcome, "message": str(result.get("message") or "")[:500]}
