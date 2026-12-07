# SPDX-License-Identifier: Apache-2.0
"""Update apps automatically from the OneMind catalogue (app pipeline step 4, docs/learning/app-pipeline.md).

In plain words: one switch on the update policy page. Off by default. When the owner turns it on, the box updates
the apps the OneMind catalogue marks as safe to update on their own (`spec.updates.auto: true`, carried into the
signed catalogue's index.json by sdk/tools/catalogue-build), inside the owner's maintenance window, and puts an app
back by itself when the new version fails its health check.

**What the switch makes.** Nothing new: one standing approval (automation/policies.py), created through the owner's
step-up like any other rule (under D-046 password bootstrap the password satisfies it), shown and revocable under
Standing approvals. It is the only rule whose `created_from` is AUTO_UPDATE_RULE, and it names exactly two box
automations:
- `automation:market-watch` filing `app.update` (appstore/upstream.py proposes it when the signed catalogue has
  other bytes for an installed app), and
- `automation:app-health` filing the code-only `app.rollback` (appstore/releases.py, the health watch) of an update
  this rule made.
Turning the switch on also moves those two automations to the Auto permission mode (a rule never fires for a
principal on Always ask); turning it off revokes the rule and moves them back to Always ask unless another live
rule names them. Agents never reach this: only an owner may turn it on (403 for everyone else, audited).

**What it never covers (the gate below, checked on every request):** an app whose catalogue entry is not
`auto: true`, an app from a community source or a custom repository (not signed for this box), a blocked tier, a
missing, failed or stale scan, a system app updated with the OS, an update the owner's update policy holds back
(cool-off, same major only, back-off after failures), an app with no kept release to roll back to, and an app that
declares data volumes when no data snapshot can be taken first. Those requests wait in Approvals as before.

**One update, start to end.** The market watch files the update while the window is open (it waits for the window
instead of leaving a request that the rule could no longer approve); the rule approves it; the update runs with
#1734's pre-update data snapshot; the health watch looks at the app's pods and at the manifest's `health` path for
the owner's `unhealthy_minutes`; when it stays unhealthy the box files the rollback, which this rule approves at
once (code and settings only: the data is never put back without the owner, the snapshot stays for that). The owner
gets one plain notification per update: updated, rolled back and why, or did not update and why. The usual "Done"
and "Approved by your rule" items for these two requests are left out so the owner is not told three times.
"""

from __future__ import annotations

import asyncio
import contextlib
import http.client
import logging
import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from ..auth import Principal
from ..automation.policies import AUTO_UPDATE_RULE, PolicyBody, requester_key
from ..errors import ApiError
from ..ledger import Action
from ..scan import scan_problem
from .channelindex import read_index, release_of

log = logging.getLogger("onemind.appstore.autoupdate")

RULE_NAME = "Update apps automatically from the OneMind catalogue"
MARKET_WATCH = "automation:market-watch"
APP_HEALTH = "automation:app-health"
PRINCIPALS = (MARKET_WATCH, APP_HEALTH)
RULE_DAYS = 180  # without a proven key (L2) the rule ends after the longest lifetime D-028 allows; on again renews
PER_DAY = 50
TICK_S = 900  # while the switch is on: look for updates every 15 minutes, filing only while the window is open
PROBE_TIMEOUT_S = 5.0
# Reasons the gate gives that pass by themselves; the market watch waits instead of filing a request the rule
# could not approve yet (a request is never looked at again by a rule once it waits for the owner).
WAIT_REASONS = frozenset({"cool_off", "outside_window"})
TEXT = (
    "OneMind updates the apps its catalogue marks as safe to update on their own, inside your maintenance window.",
    "Before each update the app's data gets a snapshot; after it the box checks the app's health.",
    "An update that fails its health check is rolled back by itself (code and settings; your data stays as it is).",
    "You get one notification per update. Other apps, new major versions and anything your update policy holds "
    "back still wait for you.",
)


def updates_of(entry: Any, signed_by: str | None, channel_dir: Any) -> dict | None:
    """The catalogue's update facts for an app ({auto, health, dataVolumes}), or None when it is not signed for
    this box. A channel app reads its signed index.json entry (catalogue-build copies them from spec.updates); an app
    from the signed OS image reads its manifest, which the image signs. A release built before catalogue-build
    carried them says nothing, which means not auto."""
    if signed_by == "channel":
        release = release_of(channel_dir, entry)
        index = read_index(release) if release is not None else None
        raw = ((index or {}).get("apps", {}).get(entry.id) or {}).get("updates")
    elif signed_by == "image":
        raw = (entry.manifest.get("spec") or {}).get("updates")
    else:
        return None
    raw = raw if isinstance(raw, dict) else {}
    health = raw.get("health") if isinstance(raw.get("health"), dict) else {}
    path = health.get("path")
    vols = raw.get("dataVolumes")
    return {"auto": raw.get("auto") is True,
            "health": path if isinstance(path, str) and path.startswith("/") and len(path) <= 256 else None,
            "dataVolumes": [v for v in vols if isinstance(v, str)] if isinstance(vols, list) else []}


def http_status(host: str, port: int, path: str) -> int | None:
    """GET path on the app's Service; the status code (redirects are not followed), or None when nothing answers."""
    conn = http.client.HTTPConnection(host, port, timeout=PROBE_TIMEOUT_S)
    try:
        conn.request("GET", path, headers={"User-Agent": "onemind-health"})
        return conn.getresponse().status
    except (OSError, http.client.HTTPException):
        return None
    finally:
        conn.close()


class AutoUpdate:
    def __init__(self, gw: Any, *, automation: Callable[[], Any], update_policy: Callable[[], Any],
                 appstore: Callable[[], Any], releases: Callable[[], Any], proxy: Callable[[], Any],
                 modes: Callable[[], Any]):
        self.gw = gw
        self._automation, self._update_policy, self._appstore = automation, update_policy, appstore
        self._releases, self._proxy, self._modes = releases, proxy, modes
        self.http: Callable[[str, int, str], int | None] = http_status
        self._failing: dict[str, tuple[datetime, str]] = {}  # update action id -> (failing since, why)
        self._why: dict[str, str] = {}  # update action id -> why it was rolled back
        self._told: set[str] = set()  # update action ids the owner was told about
        self._lock = threading.Lock()

    # ---- the rule --------------------------------------------------------------------------------
    @property
    def policies(self):
        return self._automation().policies

    def rule(self) -> dict | None:
        """The live (active or paused) auto-update rule, or None."""
        for p in self._automation().repo.list_policies(with_paused=True):
            if p.get("created_from") == AUTO_UPDATE_RULE:
                return p
        return None

    def active_rule(self) -> dict | None:
        """The rule when it is in force now (not paused, not past its end date), else None."""
        rule = self.rule()
        return rule if rule is not None and self.policies.to_json(rule)["state"] == "active" else None

    def _rule_of(self, approved_by: object) -> bool:
        """Was this approval (`policy:<id>@<rev>`) given by an auto-update rule, live or ended?"""
        if not isinstance(approved_by, str) or not approved_by.startswith("policy:"):
            return False
        p = self._automation().repo.get_policy(approved_by.removeprefix("policy:").split("@", 1)[0])
        return p is not None and p.get("created_from") == AUTO_UPDATE_RULE

    def made_by_rule(self, action_id: str | None) -> bool:
        """Is this the id of an app.update the auto-update rule approved?"""
        a = self.gw.repo.get(action_id) if action_id else None
        return a is not None and a.type == "app.update" and self._rule_of(a.approved_by)

    def _rollback_of(self, a: Action) -> str | None:
        """The auto update this health-watch rollback undoes, or None."""
        key = a.idempotency_key or ""
        if a.type != "app.rollback" or a.requested_by.get("id") != APP_HEALTH or not key.startswith("auto-rollback:"):
            return None
        upd = key.removeprefix("auto-rollback:")
        return upd if self.made_by_rule(upd) else None

    def quiet(self, a: Action, policy_id: str | None = None) -> bool:
        """NotificationService hook: leave out the generic Done / Failed / Approved-by-your-rule items for the two
        requests of an automatic update; this module sends the one notice the owner gets."""
        if policy_id is not None:
            p = self._automation().repo.get_policy(policy_id)
            if p is not None and p.get("created_from") == AUTO_UPDATE_RULE:
                return True
        return (a.type == "app.update" and self._rule_of(a.approved_by)) or self._rollback_of(a) is not None

    # ---- eligibility and the gate ----------------------------------------------------------------
    def eligibility(self, app_id: str) -> tuple[dict | None, str | None]:
        """(catalogue update facts, why the switch never covers this app) for an installed app."""
        store = self._appstore()
        entry = self.gw.catalog.get(app_id)
        if entry is None or store is None:
            return None, "app_unknown"
        sys_app = store.system.list.get(app_id)
        if sys_app is not None and sys_app.update == "os":
            return None, "updated_with_the_os"
        facts = updates_of(entry, store.watch.signed_by(entry), getattr(self.gw.catalog, "channel_dir", None))
        if facts is None:
            return None, "not_in_the_signed_catalogue"
        if not facts["auto"]:
            return facts, "not_marked_auto"
        if (entry.manifest.get("metadata") or {}).get("tier") == "blocked":
            return facts, "tier_blocked"
        return facts, None

    def update_problem(self, app_id: object, at: datetime) -> str | None:
        """Why the rule does not cover an app.update of this app at `at`, or None."""
        if not isinstance(app_id, str):
            return "app_unknown"
        state = self.gw.repo.get_app_state(app_id)
        if state is None or state.status != "installed":
            return "app_not_installed"
        facts, why = self.eligibility(app_id)
        if why:
            return why
        entry = self.gw.catalog.get(app_id)
        if scan_problem(app_id, entry.scan, at):
            return "scan_not_passing"
        md = entry.manifest.get("metadata") or {}
        target = str(md["version"]) if md.get("version") is not None else None
        up = self._update_policy()
        if up is not None:
            held = up.hold(app_id, self.policies.installed_version(app_id), target, at)
            if held:
                return held[0]
        rel = self._releases()
        if rel is None or rel.releases(app_id)[0] is None:
            return "no_release_to_roll_back_to"
        if facts["dataVolumes"] and not rel.data_support(app_id)["available"]:
            return "no_data_snapshot"
        return None

    def gate(self, action_type: str, params: dict, requested_by: dict, at: datetime) -> str | None:
        """PolicyService.auto_update_gate: why the auto-update rule does not cover this request, or None."""
        who = requester_key(requested_by)
        if action_type == "app.update":
            return "not_the_catalogue_watch" if who != MARKET_WATCH else self.update_problem(params.get("app_id"), at)
        if action_type == "app.rollback":
            if who != APP_HEALTH:
                return "not_the_health_watch"
            if params.get("restore_data") or params.get("to_revision") is not None:
                return "rollback_not_code_only"
            rel = self._releases()
            current = rel.releases(str(params.get("app_id")))[0] if rel is not None else None
            if current is None or not self.made_by_rule(current.action_id):
                return "not_an_automatic_update"
            return None
        return "not_an_app_update"

    def defer(self, app_id: str) -> str | None:
        """MarketWatch hook: while the switch is on, an eligible app's update is filed only when the rule can approve
        it now; a reason that passes by itself (window closed, cool-off) waits instead of filing."""
        rule = self.active_rule()
        if rule is None:
            return None
        now = self.gw.clock()
        if self.eligibility(app_id)[1]:
            return None
        why = self.update_problem(app_id, now)
        if why is None and not self.policies.window_is_open(rule["window_id"], now):
            why = "outside_window"
        if why in WAIT_REASONS:
            return f"waits for automatic update ({why})"
        return None

    # ---- the switch ------------------------------------------------------------------------------
    def status(self) -> dict:
        rule = self.rule()
        view = self.policies.to_json(rule) if rule is not None else None
        on = view is not None and view["state"] == "active"
        apps = []
        store = self._appstore()
        statuses = store.statuses() if store is not None else {}
        for app_id, status in sorted(statuses.items()):
            if status != "installed":
                continue
            _, why = self.eligibility(app_id)
            entry = self.gw.catalog.get(app_id)
            name = ((entry.manifest.get("metadata") or {}).get("name") if entry else None) or app_id
            apps.append({"app_id": app_id, "name": name, "eligible": why is None, "reason": why})
        window = None
        wid = view["window_id"] if view else (self._update_policy().policy().window_id if self._update_policy() else None)
        w = self._automation().repo.get_window(wid) if wid else None
        if w is not None:
            window = {"id": w["id"], "name": w["name"], "open_now": self.policies.window_is_open(w["id"], self.gw.clock())}
        return {"on": on, "policy_id": view["id"] if view else None, "state": view["state"] if view else None,
                "paused_reason": view["paused_reason"] if view else None,
                "expires_at": view["expires_at"] if view else None, "forever": bool(view and view["forever"]),
                "window": window, "apps": apps, "text": list(TEXT)}

    def _owner(self, p: Principal) -> None:
        if not p.is_owner:
            self.gw.audit.append("authz.denied", p.as_dict(), None,
                                 {"attempted": "change automatic app updates", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", f"{p.kind}/{p.role} may not change automatic app updates")

    def turn_off(self, p: Principal, user_id: str | None) -> dict:
        """Revoke the rule (no step-up: ending a rule only narrows) and tighten the two automations again."""
        self._owner(p)
        rule = self.rule()
        if rule is not None:
            self.policies.revoke(p, rule["id"])
        modes = self._modes()
        tightened = False
        if modes is not None:
            named = {w for x in self._automation().repo.list_policies(with_paused=True) for w in x["allow"]["requested_by"]}
            for name in PRINCIPALS:
                if name not in named and modes.check_change(p, name, "ask", user_id) == "tighten":
                    modes.set(p, name, "ask", "Automatic app updates turned off", "tighten", None)
                    tightened = True
        if rule is not None or tightened:
            self.gw.audit.append("app.autoupdate.off", p.as_dict(), None, {"policy_id": rule["id"] if rule else None})
        return self.status()

    def needs_step_up(self, p: Principal, user_id: str | None) -> bool:
        """Would turning it on loosen anything (a new rule or a mode)? Answers 403 for a non-owner first."""
        self._owner(p)
        rule = self.active_rule()
        modes = self._modes()
        loosens = modes is not None and any(modes.check_change(p, n, "auto", user_id) == "loosen"
                                            and modes.effective(n) not in ("remember", "auto", "headless", "bypass")
                                            for n in PRINCIPALS)
        return rule is None or loosens

    def turn_on(self, p: Principal, via: str, user_id: str | None) -> dict:
        """Create the rule through the step-up the route already asked for (`via` is how presence was proved)."""
        self._owner(p)
        changed = False
        if self.active_rule() is None:
            changed = True
            old = self.rule()
            if old is not None:  # a paused or ended one: start again from a fresh rule bound to today's window
                self.policies.revoke(p, old["id"])
            up = self._update_policy()
            window = up.policy().window_id if up is not None else "win_nightly"
            forever = self.policies.proven_key(via)
            body = {"name": RULE_NAME,
                    "allow": {"types": ["app.update", "app.rollback"], "requested_by": list(PRINCIPALS),
                              "params": {}, "open": ["app_id"]},
                    "limits": {"per_day": PER_DAY}, "window_id": window, "notify_after": "digest",
                    "lapse_unused_days": None}
            if forever:
                body["forever"] = True
            else:
                body["expires_at"] = (self.gw.clock() + timedelta(days=RULE_DAYS)).isoformat()
            self.policies.create(p, PolicyBody.model_validate(body), approval=via, created_from=AUTO_UPDATE_RULE)
        modes = self._modes()
        if modes is not None:
            for name in PRINCIPALS:
                if modes.effective(name) in ("remember", "auto", "headless", "bypass"):
                    continue
                if modes.check_change(p, name, "auto", user_id) == "loosen":
                    modes.set(p, name, "auto", "Automatic app updates turned on", "loosen", via)
                    changed = True
        out = self.status()
        if changed:
            self.gw.audit.append("app.autoupdate.on", p.as_dict(), None,
                                 {"policy_id": out["policy_id"], "approval": via, "forever": out["forever"]})
        return out

    # ---- the health watch ------------------------------------------------------------------------
    def probe_failing(self, app_id: str, action_id: str, now: datetime) -> tuple[datetime, str] | None:
        """Probe the manifest's health path; (failing since, why) while it fails, None while it answers (or when the
        app declares no path, or its Service cannot be found: the pods' readiness then decides alone)."""
        facts, _ = self.eligibility(app_id)
        path = (facts or {}).get("health")
        proxy = self._proxy()
        route = proxy.route_for(app_id) if path and proxy is not None else None
        if route is None:
            with self._lock:
                self._failing.pop(action_id, None)
            return None
        status = self.http(route.host, route.port, path)
        with self._lock:
            if status is not None and 200 <= status < 400:
                self._failing.pop(action_id, None)
                return None
            why = (f"its health check {path} answered {status}" if status is not None
                   else f"its health check {path} did not answer")
            since = self._failing.get(action_id, (now, why))[0]
            self._failing[action_id] = (since, why)
            return since, why

    def _name(self, app_id: str) -> str:
        entry = self.gw.catalog.get(app_id)
        return ((entry.manifest.get("metadata") or {}).get("name") if entry else None) or app_id

    def _tell(self, action_id: str, name: str, payload: dict, severity: str) -> bool:
        with self._lock:
            if action_id in self._told:
                return False
            self._told.add(action_id)
        self.gw.events.publish_event("app", name, payload, severity=severity, source_id="gateway:app-autoupdate",
                                     dedupe_key=f"autoupdate:{action_id}")
        return True

    def confirm(self, app_id: str, current: Any) -> str | None:
        """The update has been healthy for the owner's minutes: tell the owner once that it is done."""
        told = self._tell(current.action_id, "auto_updated", {
            "app_id": app_id, "name": self._name(app_id), "to_version": current.version or "?",
            "action_id": current.action_id}, "info")
        return "confirmed" if told else None

    def expect_rollback(self, update_id: str, why: str) -> None:
        """The health watch is about to file the rollback of this update: remember why, for the notice."""
        with self._lock:
            self._why[update_id] = why

    def rollback_filed(self, action: dict | None, suggested: dict) -> None:
        """A rollback that could not be filed, or that waits for a person (the rule ran out of uses, or was revoked
        in between), is shown as the usual Roll back alert."""
        if action is None or action.get("state") == "awaiting_approval":
            self.gw.events.publish_event("app", "rollback_suggested", suggested, severity="warning",
                                         source_id="gateway:app-autoupdate")

    def after_dispatch(self, a: Action, outcome: str) -> None:
        """ActionService hook: the owner's one notice when an automatic update did not go through, and when the
        health watch's rollback of one finished."""
        app_id = a.params.get("app_id")
        if not isinstance(app_id, str):
            return
        try:
            if a.type == "app.update" and outcome != "succeeded" and self.made_by_rule(a.id):
                fresh = self.gw.repo.get(a.id)
                msg = str(((fresh.result if fresh else None) or {}).get("message") or "the update did not finish")[:300]
                self._tell(a.id, "auto_update_failed", {"app_id": app_id, "name": self._name(app_id),
                                                         "why": msg, "action_id": a.id}, "warning")
                return
            upd = self._rollback_of(a)
            if upd is None:
                return
            with self._lock:
                why = self._why.pop(upd, "it failed its health check")
                self._failing.pop(upd, None)
            obj = ((a.plan or {}).get("objects") or [{}])[0] or {}
            payload = {"app_id": app_id, "name": self._name(app_id), "why": why, "action_id": a.id,
                       "from_version": str(obj.get("from_version") or "?"), "to_version": str(obj.get("to_version") or "?")}
            if outcome == "succeeded":
                self._tell(upd, "auto_update_rolled_back", payload, "warning")
            else:
                payload["why"] = f"{why}, and putting it back failed too; open the app to roll it back yourself"
                self._tell(upd, "auto_update_failed", payload, "warning")
        except Exception:  # never break the action that just ran
            log.exception("automatic update notice failed for %s", app_id)

    # ---- the loop --------------------------------------------------------------------------------
    def tick(self) -> dict | None:
        """While the switch is on and the window is open: file the eligible updates the catalogue has."""
        rule = self.active_rule()
        store = self._appstore()
        if rule is None or store is None:
            return None
        if not self.policies.window_is_open(rule["window_id"], self.gw.clock()):
            return None
        apps = {c["app_id"] for c in store.watch.candidates() if not self.eligibility(c["app_id"])[1]}
        return store.watch.propose(only=apps) if apps else None

    def attach(self, interval_s: int = TICK_S) -> None:
        task = None

        async def loop() -> None:
            while True:
                await asyncio.sleep(interval_s)
                try:
                    out = await asyncio.to_thread(self.tick)
                    if out and out["filed"]:
                        log.info("automatic app updates filed %d update(s)", len(out["filed"]))
                except Exception:
                    log.exception("automatic app update tick failed; it tries again at the next interval")

        @self.gw.on_startup
        async def start() -> None:
            nonlocal task
            task = asyncio.create_task(loop(), name="app-autoupdate")

        @self.gw.on_shutdown
        async def stop() -> None:
            if task is not None:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
