# SPDX-License-Identifier: Apache-2.0
"""Standing approvals (contract §12.17, docs/architecture/AUTOMATION.md §3.2, CORE-AUTO-3).

A standing approval is the owner's "yes, in advance" for a narrow set of requests:

    {"allow": {"types": ["app.remove"], "requested_by": ["automation:update-policy"],
               "params": {"app_id": {"enum": ["whoami"]}}},
     "limits": {"per_day": 3}, "window_id": "win_nightly", "expires_at": "..."}

Hard limits, checked when it is created and again on every match:
- it covers only `read` and `write` requests (§12.3); a request whose parameters make it
  `sensitive` or `destructive` (e.g. `app.remove` with `delete_data`) is never covered, nor is
  `automation.rule.*` (registry.NEVER_BY_POLICY); actions.py checks the same again;
- it expires at most 180 days ahead (30, 90 or 180 on the sheet), or it is a *forever* rule: only for
  read and write types, never a floor item, never with accept_injection_risk, and only with a proven
  key (L2) behind the step-up (F-10, D-028);
- accept_injection_risk (D-028: the owner accepts the risk per action type) lets a rule cover a tainted
  agent's request, only for taint.ACCEPTABLE_RISK_TYPES (app.start), only naming agents or plugins,
  never Forever, and only with a proven key (L2); a tainted request matches no other rule;
- by default it ends itself after 14 days without a use (`lapse_unused_days`), and it may end after
  `max_uses` uses, or cap the bytes and items it writes per day;
- it can be narrowed at once and widened only with a fresh step-up; every edit is a new revision;
  a one-tap revoke needs no step-up;
- it covers an agent or a plugin only when it names it exactly (`agent:*` is refused);
- `per_day` is counted in the database over the last 24 hours, so a restart keeps the count;
- with a window, it approves only while the window is open; editing that window pauses the rule
  until the owner confirms it again (L2), so it never runs in hours nobody reviewed with it;
- it covers an agent identity, not only its name: when that identity ends (cancelled, its token
  revoked, its app removed or installed again, its NATS key replaced) every rule naming it is paused
  until the owner confirms it again (#1322 review; ActionService.retire_agent);
- `app.update` (F-6) needs a window and matches only a patch update of a `verified` app whose
  scan passes, and that the owner's update policy does not hold back (updatepolicy.py, #132);
- the one rule the "Update apps automatically from the OneMind catalogue" switch makes (created_from
  AUTO_UPDATE_RULE, appstore/autoupdate.py) is checked by its own gate instead of F-6: an `app.update`
  the market watch filed for an app whose signed catalogue entry says `auto: true` (never a blocked tier,
  never a failing scan, never what the owner's update policy holds back, only with a release to roll back
  to), and the code-only `app.rollback` the health watch files for an update that rule made, which does not
  wait for the window.

Evaluation order is deterministic: kill switch, risk, then every live policy that matches, most
specific first (most constrained parameters, then oldest), and the first with room left wins.
An approval is recorded as `approved_by: policy:<id>@<revision>`, with the owner who created it.
"""

from __future__ import annotations

import posixpath
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from ..actions import StandingGrant
from ..audit import AuditLog
from ..auth import Principal
from ..catalog import Catalog
from ..errors import ApiError
from ..jsonbody import JsonBody
from ..ledger import Action, iso, utc
from ..scan import scan_problem
from ..taint import ACCEPTABLE_RISK_TYPES, plan_taint
from . import registry
from .cron import parse_ranges, resolve_tz, window_open
from .store import AutomationRepository, new_id

MAX_POLICY_DAYS = 180  # D-028 / F-10: 30, 90 or 180 days, or forever (was 90)
FOREVER = datetime(9999, 12, 31, tzinfo=UTC)  # expires_at of a forever rule
DEFAULT_LAPSE_DAYS = 14  # "end if unused for 14 days", on by default (F-10)
REVIEW_EVERY = timedelta(days=90)  # "still want these rules that never end?" (design §3.6.2 item 5)
NOTIFY = ("each", "digest", "silent")
ENDED_STATES = ("deleted", "revoked", "lapsed", "ended")
# No new wildcard rule is accepted (gateway permissions PR 5, gap 18). Rules made before that keep a
# narrow reading: `person:*` covers only an owner or an adult, and `automation:*` only an automation
# an owner or adult wrote by hand (never one an agent proposed); legacy `automation:*` rules were
# also paused by migration until the owner confirms them.
WILDCARD_KINDS: tuple[str, ...] = ()
LEGACY_WILDCARD_KINDS = ("automation", "person")
WILDCARD_PERSON_ROLES = frozenset({"owner", "adult"})
SYSTEM_AUTOMATIONS = frozenset({"automation:update-policy"})
# created_from of the rule the update policy page's auto-update switch makes (appstore/autoupdate.py). Set only
# by that route: approve-and-remember stores an action id there, and the create body has no such field.
AUTO_UPDATE_RULE = "app-autoupdate"
REQUESTER_RE = re.compile(r"^(automation|person|agent|plugin):([A-Za-z0-9][A-Za-z0-9_.:-]{0,79}|\*)$")
PARAM_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:[-+].*)?$")


class Allow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    types: list[str] = Field(min_length=1, max_length=20)
    requested_by: list[str] = Field(min_length=1, max_length=20)
    params: dict[str, dict] = Field(default_factory=dict)
    open: list[str] | None = Field(
        default=None, max_length=20,
        description="open keys (F-25): when set, the rule is closed: a request matches only if every parameter it "
                    "carries is constrained in params or named here, and a named parameter may take any value. "
                    "Approve and remember always sets it ([] = only the pinned parameters). Left out, parameters "
                    "params does not name are not checked (rules written by hand before open keys).")

    def dump(self) -> dict:
        """The stored JSON: `open` only when it is set, so a rule without open keys keeps its old shape."""
        return self.model_dump(exclude={"open"} if self.open is None else set())


class Limits(JsonBody):
    model_config = ConfigDict(extra="forbid")
    per_day: int = Field(ge=1, le=1000)
    max_uses: int | None = Field(default=None, ge=1, le=100_000, description="total uses, then the rule ends itself; 1 = once more")
    bytes_per_day: int | None = Field(default=None, ge=1, le=1 << 34, description="bytes its uses may write in 24 hours")
    items_per_day: int | None = Field(default=None, ge=1, le=100_000, description="items its uses may write in 24 hours")


class LimitsPatch(JsonBody):
    """Limits to change; the ones left out keep their value (null clears an optional one)."""

    model_config = ConfigDict(extra="forbid")
    per_day: int | None = Field(default=None, ge=1, le=1000)
    max_uses: int | None = Field(default=None, ge=1, le=100_000)
    bytes_per_day: int | None = Field(default=None, ge=1, le=1 << 34)
    items_per_day: int | None = Field(default=None, ge=1, le=100_000)


class Target(BaseModel):
    """RFC 9396-shaped resource pattern: what the request's target must be (e.g. a Notes folder)."""

    model_config = ConfigDict(extra="forbid")
    type: str = Field(min_length=1, max_length=40)
    locations: list[str] = Field(min_length=1, max_length=20)


class PolicyBody(JsonBody):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, max_length=120)
    allow: Allow
    limits: Limits
    window_id: str | None = Field(default=None, max_length=40)
    expires_at: AwareDatetime | None = Field(default=None, description="required unless forever is true; at most 180 days ahead")
    forever: bool = Field(default=False, description="no end date (read and write types only; never a floor item); "
                                                     "needs a proven key (L2, D-028) behind the step-up")
    notify_after: Literal["each", "digest", "silent"] = "digest"
    lapse_unused_days: int | None = Field(default=DEFAULT_LAPSE_DAYS, ge=1, le=90,
                                          description="end after this many days without a use; null keeps it")
    target: Target | None = None
    accept_injection_risk: bool = Field(default=False, description="needs a proven key (L2, D-028) behind the step-up")


class PolicyPatch(JsonBody):
    """A new revision. Fields left out keep their value. Narrowing applies at once; widening needs a
    fresh passkey (the route asks); either way the revision goes up."""

    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, max_length=120)
    allow: Allow | None = None
    limits: LimitsPatch | None = None
    window_id: str | None = Field(default=None, max_length=40)
    expires_at: AwareDatetime | None = None
    forever: bool | None = None
    notify_after: Literal["each", "digest", "silent"] | None = None
    lapse_unused_days: int | None = Field(default=None, ge=1, le=90)
    target: Target | None = None
    revision: int | None = Field(default=None, ge=1, description="the revision you read; a newer one answers 409")


def requester_key(requested_by: dict) -> str:
    """`kind:id` for a requester; v0 file tokens carry a bare id (`owner`, `hermes`)."""
    kind, pid = str(requested_by.get("kind", "")), str(requested_by.get("id", ""))
    return pid if pid.startswith(kind + ":") else f"{kind}:{pid}"


def _check_constraint(name: str, c: dict) -> None:
    if not PARAM_NAME_RE.match(name):
        raise ValueError(f"allow.params: bad parameter name {name!r}")
    if not isinstance(c, dict) or not c or set(c) - {"const", "enum", "pattern", "min", "max"}:
        raise ValueError(f"allow.params.{name} takes const, enum, pattern, min or max")
    if "const" in c and not isinstance(c["const"], (str, int, float, bool)):
        raise ValueError(f"allow.params.{name}.const must be a scalar")
    if "enum" in c and (not isinstance(c["enum"], list) or not 1 <= len(c["enum"]) <= 100
                        or not all(isinstance(v, (str, int, float, bool)) for v in c["enum"])):
        raise ValueError(f"allow.params.{name}.enum must be 1 to 100 scalars")
    if "pattern" in c:
        if not isinstance(c["pattern"], str) or len(c["pattern"]) > 200:
            raise ValueError(f"allow.params.{name}.pattern must be a string of at most 200 characters")
        try:
            re.compile(c["pattern"])
        except re.error as exc:
            raise ValueError(f"allow.params.{name}.pattern: {exc}") from None
    for k in ("min", "max"):
        if k in c and (isinstance(c[k], bool) or not isinstance(c[k], (int, float))):
            raise ValueError(f"allow.params.{name}.{k} must be a number")


def _param_ok(value: object, c: dict) -> bool:
    if value is None:
        return False
    if "const" in c and value != c["const"]:
        return False
    if "enum" in c and value not in c["enum"]:
        return False
    if "pattern" in c and not (isinstance(value, str) and re.fullmatch(c["pattern"], value)):
        return False
    for k, ok in (("min", lambda v, b: v >= b), ("max", lambda v, b: v <= b)):
        if k in c and not (isinstance(value, (int, float)) and not isinstance(value, bool) and ok(value, c[k])):
            return False
    return True


def closed_keys_ok(allow: dict, params: dict) -> bool:
    """Open keys (F-25, G-8): a closed rule (`open` set) covers a request only when every parameter the request
    carries is constrained in `params` or named in `open`. A rule without `open` checks only what it names."""
    open_keys = allow.get("open")
    if open_keys is None:
        return True
    return set(params) <= set(allow.get("params") or {}) | set(open_keys)


def canonical_location(loc: str) -> str | None:
    """A target location normalised for matching, or None when it climbs out (`..`) or is empty."""
    if not isinstance(loc, str) or not loc or "\x00" in loc or "\\" in loc:
        return None
    head, sep, rest = loc.partition(":")
    path = rest if sep else loc
    norm = posixpath.normpath("/" + path)
    if ".." in path.split("/") or norm in ("/", ""):
        return None
    return (head + ":" if sep else "") + norm.lstrip("/")


def location_matches(pattern: str, loc: str) -> bool:
    """Glob match: `*` stays inside one folder, `**` crosses folders. Both sides canonical."""
    p, value = canonical_location(pattern), canonical_location(loc)
    if p is None or value is None:
        return False
    rx = "".join(".*" if part == "**" else "[^/]*" if part == "*" else re.escape(part)
                 for part in re.split(r"(\*\*|\*)", p))
    return re.fullmatch(rx, value) is not None


def proven_via(approval: str) -> bool:
    """Does a step-up answer ("<method>:<level>[+box]", IdentityService.require_step_up) meet L2? A proven
    passkey at L2 or more does; so does L1 with the code on the box's own screen at home (D-034)."""
    method, _, proof = (approval or "").partition(":")
    level, _, extra = proof.partition("+")
    if level not in ("L0", "L1", "L2", "L3") or not method:
        return False
    return level in ("L2", "L3") or (extra == "box" and level == "L1")


def update_kind(installed: object, target: object) -> str | None:
    """`patch`, `minor` or `major` between two release versions; None when either is unknown.

    A pre-release (`1.10.2-rc1`) on either side is never a patch update (F-6 covers releases only).
    """
    if not isinstance(installed, str) or not isinstance(target, str) or "-" in installed + target:
        return None
    a, b = SEMVER_RE.match(installed), SEMVER_RE.match(target)
    if not a or not b:
        return None
    x, y = tuple(map(int, a.groups())), tuple(map(int, b.groups()))
    if y <= x:
        return None
    return "patch" if x[:2] == y[:2] else "minor" if x[0] == y[0] else "major"


@dataclass
class Verdict:
    outcome: str  # auto_approved | needs_approval
    reason: str | None = None
    policy: dict | None = None
    uses: str | None = None  # "n/limit"
    extra: dict = field(default_factory=dict)

    @property
    def approver(self) -> str | None:
        return f"policy:{self.policy['id']}@{self.policy['revision']}" if self.policy else None

    def to_json(self) -> dict:
        out: dict = {"verdict": self.outcome}
        if self.reason:
            out["reason"] = self.reason
        if self.policy:
            out["policy"] = self.approver
        if self.uses:
            out["uses"] = self.uses
        return out


class PolicyService:
    def __init__(
        self,
        repo: AutomationRepository,
        audit: AuditLog,
        catalog: Catalog,
        clock: Callable[[], datetime],
        box_tz: str = "UTC",
        installed_version: Callable[[str], str | None] | None = None,
    ):
        self.repo = repo
        self.audit = audit
        self.catalog = catalog
        self.clock = clock
        self.box_tz = box_tz
        # F-6 needs the version an app runs now (app_runtime, recorded by app.install and
        # app.update). Unknown means app.update always waits for a person.
        self.installed_version = installed_version or (lambda _app_id: None)
        # NMD-07 (#132): the owner's update policy (cool-off, same major, back-off) may hold an
        # update back; fn(params, at) -> reason or None. It never approves anything.
        self.update_gate: Callable[[dict, datetime], str | None] = lambda _params, _at: None
        # The auto-update rule's own gate (appstore/autoupdate.py): fn(action type, params, requested_by, at) ->
        # why that rule does not cover this request, or None. Until it is wired the rule covers nothing.
        self.auto_update_gate: Callable[[str, dict, dict, datetime], str | None] = \
            lambda _t, _params, _who, _at: "auto_update_unavailable"
        # Whether the gateway files requests of a type (ActionService.can_file); a rule that names
        # a type nothing files could never fire, so it is refused when made.
        self.can_file: Callable[[str], bool] = lambda _type: True
        # Who a legacy wildcard may cover: person id -> role (identity), unknown means not covered.
        self.person_role: Callable[[str], str | None] = lambda _pid: None
        self.mode_allowed: Callable[[str, datetime], bool] = lambda _type, _at: True
        # PR 9: (type, params | None) -> the request's target ("notes", "vault:u/Agent Inbox/x.md"), or None
        # when the type names none; params None asks only whether the type can name one. And
        # (type, params) -> (bytes, items) one request writes, for the size caps. Set by the router.
        self.target_of: Callable[[str, dict | None], tuple[str, str] | None] = lambda _t, _p: None
        self.size_of: Callable[[str, dict], tuple[int, int]] = lambda _t, _p: (0, 1)
        # D-028: a Forever rule needs a proven key (L2). fn(how the owner proved presence, require_step_up's
        # "<method>:<level>[+box]") -> whether that meets L2. A bare owner token ("token") never does.
        self.proven_key: Callable[[str], bool] = proven_via
        # PR 10 (F-8): why nothing may be loosened yet (no owner passkey), or None. Creating, widening or
        # confirming a paused rule loosens.
        self.loosen_guard: Callable[[], str | None] = lambda: None
        # PR 10: (kind:id) -> its permission mode, shown on each rule: a rule for a principal on Always ask
        # (the default) or Locked never fires until its mode lets rules apply.
        self.mode_of: Callable[[str], str] | None = None

    def _check_loosen(self) -> None:
        why = self.loosen_guard()
        if why:
            raise ApiError(409, "conflict", "add a passkey first: no standing approval is made or widened before the "
                                            "owner has one (F-8)", reason=why)

    def _wildcard_covers(self, kind: str, who: str) -> bool:
        """May a legacy `person:*` / `automation:*` entry cover this requester? Fails closed."""
        if kind == "person":
            return self.person_role(who.split(":", 1)[1]) in WILDCARD_PERSON_ROLES
        if kind == "automation":
            if who in SYSTEM_AUTOMATIONS:
                return True
            rule = self.repo.get_rule(who.split(":", 1)[1])
            if rule is None or rule.proposed_by:
                return False
            return rule.created_by.get("kind") == "person" and rule.created_by.get("role") in WILDCARD_PERSON_ROLES
        return False

    # ---- windows -------------------------------------------------------------------------------
    def window_is_open(self, window_id: str | None, at: datetime) -> bool:
        if window_id is None:
            return True
        w = self.repo.get_window(window_id)
        if w is None:
            return False
        return window_open(parse_ranges(w["ranges"]), resolve_tz(w["tz"], self.box_tz), at)

    # ---- create / list / delete ----------------------------------------------------------------
    def to_json(self, p: dict) -> dict:
        now = self.clock()
        forever = bool(p.get("forever"))
        expired = not forever and utc(p["expires_at"]) <= now
        state = "expired" if p["state"] == "active" and expired else p["state"]
        return {
            "id": p["id"], "revision": p["revision"], "name": p["name"], "allow": p["allow"],
            "limits": {"per_day": p["per_day"], "max_uses": p.get("max_uses"), "bytes_per_day": p.get("bytes_per_day"),
                       "items_per_day": p.get("items_per_day")},
            "window_id": p["window_id"],
            "expires_at": None if forever else iso(p["expires_at"]), "forever": forever,
            "notify_after": p.get("notify_after") or "digest", "lapse_unused_days": p.get("lapse_unused_days"),
            "target": p.get("target"), "accept_injection_risk": bool(p.get("accept_injection_risk")),
            "created_from": p.get("created_from"),
            "created_by": p["created_by"], "created_at": iso(p["created_at"]),
            "state": state, "paused_reason": p.get("paused_reason") if state == "paused" else None,
            "revoked_at": iso(p["revoked_at"]) if p.get("revoked_at") else None, "revoked_by": p.get("revoked_by"),
            "uses": p.get("uses") or 0, "last_used_at": iso(p["last_used_at"]) if p.get("last_used_at") else None,
            "uses_24h": self.repo.count_uses(p["id"], now - timedelta(days=1)),
            "review_due": forever and state == "active" and self._review_base(p) + REVIEW_EVERY <= now,
            "modes": {w: self.mode_of(w) for w in p["allow"]["requested_by"]} if self.mode_of is not None else {},
        }

    @staticmethod
    def _review_base(p: dict) -> datetime:
        return max(utc(p["created_at"]), utc(p["reviewed_at"]) if p.get("reviewed_at") else utc(p["created_at"]))

    def _floor_type(self, t: str) -> str | None:
        from ..permissions.floor import GRANTS_ACCESS, SMB_TYPES, radio_transmit

        if t in GRANTS_ACCESS or t in SMB_TYPES or radio_transmit(t):
            return f"{t} is a hard-floor item: a person approves it at the time, so no rule may name it"
        return None

    def validate(self, body: PolicyBody) -> None:
        now = self.clock()
        try:
            for t in body.allow.types:
                problem = registry.policy_may_cover(t) or self._floor_type(t)
                if problem:
                    raise ValueError(problem)
                if not self.can_file(t):
                    raise ValueError(f"{t} is not a request type this gateway files, so a standing approval could never fire")
            if len(set(body.allow.types)) != len(body.allow.types):
                raise ValueError("allow.types lists a type twice")
            for r in body.allow.requested_by:
                m = REQUESTER_RE.match(r)
                if not m:
                    raise ValueError(f"requested_by entry {r!r} must be <kind>:<id> or automation:* / person:*")
                if m.group(2) == "*":
                    raise ValueError(f"{r!r}: a standing approval covers an {m.group(1)} only when it names it exactly"
                                     " (wildcards are no longer accepted)")
            for name, c in body.allow.params.items():
                _check_constraint(name, c)
            if body.allow.open is not None:
                for name in body.allow.open:
                    if not PARAM_NAME_RE.match(name):
                        raise ValueError(f"allow.open: bad parameter name {name!r}")
                if len(set(body.allow.open)) != len(body.allow.open):
                    raise ValueError("allow.open lists a parameter twice")
                both = sorted(set(body.allow.open) & set(body.allow.params))
                if both:
                    raise ValueError(f"allow.open names a parameter params also constrains: {', '.join(both)}")
            if "app.update" in body.allow.types and body.window_id is None:
                raise ValueError("app.update needs a window_id (F-6: patch updates inside the window)")
            if body.accept_injection_risk:
                # D-028: the owner may accept the injection risk per action type. Only the reversible digital types in
                # ACCEPTABLE_RISK_TYPES, only for named agents or plugins, never Forever; create() asks for L2.
                outside = sorted(set(body.allow.types) - ACCEPTABLE_RISK_TYPES)
                if outside:
                    raise ValueError(f"accept_injection_risk covers only {', '.join(sorted(ACCEPTABLE_RISK_TYPES))}; "
                                     f"not {', '.join(outside)}: the hard floor keeps those tainted requests for a person")
                if any(not r.startswith(("agent:", "plugin:")) for r in body.allow.requested_by):
                    raise ValueError("accept_injection_risk names agents or plugins only (a person or automation is never tainted)")
                if body.forever:
                    raise ValueError("accept_injection_risk is never Forever (D-028): pick 30, 90 or 180 days")
            if body.notify_after == "silent" and any(registry.risk_of(t) != "read" for t in body.allow.types):
                raise ValueError("notify_after silent is for read-only (T0) rules only")
            if body.target is not None:
                if any(canonical_location(x) is None for x in body.target.locations):
                    raise ValueError("target.locations: every location must be a plain path (no '..')")
                missing = [t for t in body.allow.types if self.target_of(t, None) is None]
                if missing:
                    raise ValueError(f"{', '.join(missing)} cannot name a target, so a rule with a target would never fire")
        except ValueError as exc:
            raise ApiError(422, "conflict", str(exc)) from None
        if body.forever:
            if body.expires_at is not None:
                raise ApiError(422, "conflict", "a forever rule has no expires_at")
        else:
            if body.expires_at is None:
                raise ApiError(422, "conflict", "expires_at is required unless forever is true")
            expires = utc(body.expires_at)
            if expires <= now:
                raise ApiError(422, "conflict", "expires_at must be in the future")
            if expires > now + timedelta(days=MAX_POLICY_DAYS):
                raise ApiError(422, "conflict", f"a standing approval expires at most {MAX_POLICY_DAYS} days ahead, or is forever")
        if body.window_id is not None and self.repo.get_window(body.window_id) is None:
            raise ApiError(404, "not_found", f"no window {body.window_id!r}")

    def pause_for_agent(self, principal_id: str, reason: str) -> list[str]:
        """ActionService.agent_retired listener: rules naming the identity that ended wait for the owner."""
        return self.pause_naming(requester_key({"id": principal_id, "kind": "agent"}), reason)

    def pause_naming(self, name: str, reason: str, *, action_type: str | None = None) -> list[str]:
        """Pause every live rule naming `name` (kind:id) until the owner confirms it again (PR 9): its agent's
        identity ended, its credential changed (token rotated or minted again), it started reading outside
        text, its owning person's role changed, or a request it names turned out riskier than its type.
        Not a revoke: the rule keeps its id, history and use count."""
        ids = self.repo.pause_policies_naming(name, reason, action_type=action_type)
        for pid in ids:
            self.audit.append("automation.policy.paused", None, None,
                              {"policy_id": pid, "agent" if name.startswith("agent:") else "principal": name,
                               "reason": reason, **({"type": action_type} if action_type else {})})
        return ids

    def _owner_only(self, principal: Principal, what: str) -> None:
        if not principal.is_owner:
            self.audit.append("authz.denied", principal.as_dict(), None, {"attempted": what, "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", f"{principal.kind}/{principal.role} may not {what}")

    def _require_proven(self, what: str, approval: str | None) -> None:
        """D-028: a Forever rule needs a proven key (L2): the step-up must have been made at L2 or more."""
        if not self.proven_key(approval or ""):
            raise ApiError(409, "conflict", f"{what} needs a proven key (L2, D-028): confirm with your proven "
                                            "passkey, or with the code on the box's screen at home", reason="needs_proven_key")

    def confirm(self, principal: Principal, policy_id: str) -> dict:
        """The owner re-enables a paused rule: one migration paused (a legacy wildcard keeps its narrow
        reading), one whose window was edited, or one naming an agent whose identity ended or changed.
        Confirming binds it to the window and the agent as they are now (the route asks for L2)."""
        self._owner_only(principal, "confirm standing approvals")
        self._check_loosen()  # re-enabling a paused rule loosens (F-8)
        if not self.repo.confirm_policy(policy_id, self.clock()):
            raise ApiError(404, "not_found", "no paused standing approval with that id")
        self.audit.append("automation.policy.confirmed", principal.as_dict(), None, {"policy_id": policy_id})
        return self.to_json(self.repo.get_policy(policy_id))  # type: ignore[arg-type]

    @staticmethod
    def _columns(body: PolicyBody) -> dict:
        return {"name": body.name, "allow": body.allow.dump(), "per_day": body.limits.per_day,
                "max_uses": body.limits.max_uses, "bytes_per_day": body.limits.bytes_per_day,
                "items_per_day": body.limits.items_per_day, "window_id": body.window_id,
                "expires_at": FOREVER if body.forever else utc(body.expires_at), "forever": body.forever,
                "notify_after": body.notify_after, "lapse_unused_days": body.lapse_unused_days,
                "target": body.target.model_dump() if body.target else None,
                "accept_injection_risk": body.accept_injection_risk}

    def create(self, principal: Principal, body: PolicyBody, approval: str = "token", *,
               created_from: str | None = None) -> dict:
        self._owner_only(principal, "create standing approvals")
        self._check_loosen()
        self.validate(body)
        if body.forever:
            self._require_proven("a Forever rule", approval)
        if body.accept_injection_risk:
            self._require_proven("accepting the injection risk", approval)
        now = self.clock()
        p = self.repo.add_policy(id=new_id("pol_"), created_by=principal.as_dict(), created_at=now,
                                 created_from=created_from, **self._columns(body))
        # F-2: the route has already required identity step-up (a fresh passkey once passkeys are
        # active); `approval` records how the owner proved presence. Only an owner reaches here.
        out = self.to_json(p)
        self.audit.append("automation.policy.created", principal.as_dict(), None,
                          {"policy_id": p["id"], "revision": 1, "allow": p["allow"], "per_day": p["per_day"],
                           "window_id": p["window_id"], "expires_at": out["expires_at"], "forever": out["forever"],
                           "limits": out["limits"], "notify_after": out["notify_after"],
                           "lapse_unused_days": out["lapse_unused_days"], "target": out["target"],
                           "approval": approval, **({"created_from": created_from} if created_from else {})})
        return out

    def delete(self, principal: Principal, policy_id: str) -> None:
        self._owner_only(principal, "delete standing approvals")
        if not self.repo.delete_policy(policy_id):
            raise ApiError(404, "not_found", "no such standing approval")
        self.audit.append("automation.policy.deleted", principal.as_dict(), None, {"policy_id": policy_id})

    # ---- revisions, revoke, suspension (gateway permissions PR 9) ------------------------------
    def _get(self, policy_id: str) -> dict:
        p = self.repo.get_policy(policy_id)
        if p is None or p["state"] in ENDED_STATES:
            raise ApiError(404, "not_found", "no such standing approval")
        return p

    def _body_of(self, p: dict) -> PolicyBody:
        forever = bool(p.get("forever"))
        return PolicyBody(name=p["name"], allow=Allow(**p["allow"]),
                          limits=Limits(per_day=p["per_day"], max_uses=p.get("max_uses"), bytes_per_day=p.get("bytes_per_day"),
                                        items_per_day=p.get("items_per_day")),
                          window_id=p["window_id"], expires_at=None if forever else utc(p["expires_at"]), forever=forever,
                          notify_after=p.get("notify_after") or "digest", lapse_unused_days=p.get("lapse_unused_days"),
                          target=Target(**p["target"]) if p.get("target") else None)

    def _merged(self, p: dict, patch: PolicyPatch) -> PolicyBody:
        old = self._body_of(p).model_dump()
        sent = patch.model_dump(exclude_unset=True)
        sent.pop("revision", None)
        if "limits" in sent:
            sent["limits"] = {**old["limits"], **(sent["limits"] or {})}
            if sent["limits"].get("per_day") is None:
                raise ApiError(422, "conflict", "limits.per_day cannot be cleared")
        if sent.get("forever") is False and "expires_at" not in sent:
            raise ApiError(422, "conflict", "ending a forever rule's forever needs an expires_at")
        if sent.get("forever"):
            sent["expires_at"] = None
        elif sent.get("expires_at") is not None:
            sent["forever"] = False
        return PolicyBody.model_validate({**old, **sent})

    @staticmethod
    def classify(old: PolicyBody, new: PolicyBody) -> tuple[str, list[str]]:
        """("narrow" | "widen", changed fields). Anything that could approve more is a widening."""
        changed, wider = [], False

        def note(field: str, widens: bool) -> None:
            nonlocal wider
            changed.append(field)
            wider = wider or widens

        if new.name != old.name:
            note("name", False)
        if new.allow.types != old.allow.types:
            note("allow.types", not set(new.allow.types) <= set(old.allow.types))
        if new.allow.requested_by != old.allow.requested_by:
            note("allow.requested_by", not set(new.allow.requested_by) <= set(old.allow.requested_by))
        if new.allow.params != old.allow.params:
            kept = all(new.allow.params.get(k) == c for k, c in old.allow.params.items())
            # In a closed rule (open keys) a parameter neither constrained nor open is refused, so constraining
            # one more lets requests through that were refused before: that widens too.
            added = set(new.allow.params) - set(old.allow.params) - set(old.allow.open or ())
            note("allow.params", not kept or (old.allow.open is not None and bool(added)))
        if new.allow.open != old.allow.open:
            if new.allow.open is None:
                widens = True  # closed -> unchecked extra parameters
            elif old.allow.open is None:
                widens = False  # closing the rule only refuses more
            else:
                widens = not set(new.allow.open) <= set(old.allow.open)
            note("allow.open", widens)
        for k in ("per_day", "max_uses", "bytes_per_day", "items_per_day"):
            a, b = getattr(old.limits, k), getattr(new.limits, k)
            if a != b:
                note(f"limits.{k}", b is None or (a is not None and b > a))
        if new.window_id != old.window_id:
            note("window_id", old.window_id is not None)
        if (new.forever, new.expires_at) != (old.forever, old.expires_at):
            longer = new.forever or (not old.forever and utc(new.expires_at) > utc(old.expires_at))
            note("expires_at", longer)
        if new.notify_after != old.notify_after:
            note("notify_after", NOTIFY.index(new.notify_after) > NOTIFY.index(old.notify_after))
        if new.lapse_unused_days != old.lapse_unused_days:
            a, b = old.lapse_unused_days, new.lapse_unused_days
            note("lapse_unused_days", b is None or (a is not None and b > a))
        if new.target != old.target:
            if old.target is None:
                widens = False  # adding a target narrows
            elif new.target is None:
                widens = True
            else:
                widens = new.target.type != old.target.type or not set(new.target.locations) <= set(old.target.locations)
            note("target", widens)
        return ("widen" if wider else "narrow"), changed

    def plan_revision(self, policy_id: str, patch: PolicyPatch) -> tuple[str, list[str]]:
        p = self._get(policy_id)
        return self.classify(self._body_of(p), self._merged(p, patch))

    def revise(self, principal: Principal, policy_id: str, patch: PolicyPatch, approval: str | None) -> dict:
        """PATCH: a new revision. The route has asked for a passkey when this widens."""
        self._owner_only(principal, "edit standing approvals")
        p = self._get(policy_id)
        if patch.revision is not None and patch.revision != p["revision"]:
            raise ApiError(409, "conflict", f"the rule is at revision {p['revision']} now; read it again")
        old, new = self._body_of(p), self._merged(p, patch)
        direction, changed = self.classify(old, new)
        if not changed:
            return self.to_json(p)
        if direction == "widen":
            self._check_loosen()
        if direction == "widen" and approval is None:
            raise ApiError(401, "unauthenticated", "widening a standing approval needs a fresh passkey", reason="step_up_required")
        self.validate(new)
        if new.forever and not old.forever:
            self._require_proven("making a rule Forever", approval)
        cols = self._columns(new)
        if not self.repo.set_policy(policy_id, expect_revision=p["revision"], **cols):
            raise ApiError(409, "conflict", "the rule changed meanwhile; read it again")
        out = self.to_json(self.repo.get_policy(policy_id))  # type: ignore[arg-type]
        self.audit.append("approval.policy.revised", principal.as_dict(), None,
                          {"policy_id": policy_id, "revision": out["revision"], "direction": direction,
                           "changed": changed, "approval": approval or "none (narrowing)"})
        return out

    def may_revoke(self, principal: Principal, p: dict, owned: set[str]) -> bool:
        """Revoking only narrows: the owner, or the person who owns every agent the rule names."""
        if principal.is_owner:
            return True
        names = set(p["allow"]["requested_by"])
        return principal.kind == "person" and bool(names) and names <= owned

    def revoke(self, principal: Principal, policy_id: str, owned: set[str] = frozenset()) -> dict:
        p = self._get(policy_id)
        if not self.may_revoke(principal, p, set(owned)):
            self._owner_only(principal, "revoke this standing approval")
        now = self.clock()
        # One UPDATE sets the state and bumps the revision, so reserve_use can never take a use after it.
        if not self.repo.set_policy(policy_id, states=("active", "paused"), state="revoked", revoked_at=now,
                                    revoked_by=principal.as_dict()):
            raise ApiError(404, "not_found", "no such standing approval")
        self.audit.append("approval.policy.revoked", principal.as_dict(), None, {"policy_id": policy_id})
        return self.to_json(self.repo.get_policy(policy_id))  # type: ignore[arg-type]

    def revoke_all(self, principal: Principal, name: str | None, owned: set[str] = frozenset()) -> list[str]:
        if name is None:
            self._owner_only(principal, "revoke every standing approval")
        done = []
        for p in self.repo.list_policies(with_paused=True):
            if name is None or name in p["allow"]["requested_by"]:
                if self.may_revoke(principal, p, set(owned)) or (name is not None and principal.is_owner):
                    self.revoke(principal, p["id"], owned)
                    done.append(p["id"])
        return done

    def pause(self, policy_id: str, reason: str) -> bool:
        """PR 13: an `each` rule whose notice could not be pushed pauses until the owner confirms it again.

        Called on the first failed push attempt, before any retry: a transient failure pauses the rule too.
        That fails closed by design (an `each` rule must not keep approving while the owner is not told)."""
        p = self.repo.get_policy(policy_id)
        if p is None or p["state"] != "active":
            return False
        if not self.repo.set_policy(policy_id, states=("active",), state="paused", paused_reason=reason[:80]):
            return False
        self.audit.append("automation.policy.paused", None, None, {"policy_id": policy_id, "reason": reason[:80]})
        return True

    def keep(self, principal: Principal, policy_id: str) -> dict:
        """The 90-day review of a forever rule: keep it (End is revoke)."""
        self._owner_only(principal, "review standing approvals")
        p = self._get(policy_id)
        self.repo.set_policy(policy_id, bump=False, states=("active",), reviewed_at=self.clock(), review_notified_at=None)
        self.audit.append("approval.policy.kept", principal.as_dict(), None, {"policy_id": policy_id, "forever": bool(p.get("forever"))})
        return self.to_json(self.repo.get_policy(policy_id))  # type: ignore[arg-type]

    def _lapse_due(self, p: dict, at: datetime) -> bool:
        days = p.get("lapse_unused_days")
        if not days:
            return False
        base = max(t for t in (utc(p["created_at"]), utc(p["last_used_at"]) if p.get("last_used_at") else None,
                               utc(p["reviewed_at"]) if p.get("reviewed_at") else None) if t is not None)
        return at - base >= timedelta(days=days)

    def lapse_due(self, at: datetime) -> list[str]:
        """End every rule unused for its lapse period (audited once, as approval.policy.lapsed)."""
        out = []
        for p in self.repo.list_policies(with_paused=True):
            if self._lapse_due(p, at) and self.repo.set_policy(p["id"], states=("active", "paused"), state="lapsed"):
                out.append(p["id"])
                self.audit.append("approval.policy.lapsed", None, None,
                                  {"policy_id": p["id"], "unused_days": p["lapse_unused_days"]})
        return out

    def review_tick(self, at: datetime) -> list[str]:
        """Every 90 days, remind the owner of each forever rule (approval.policy.review_due). Ignoring the
        reminder ends nothing: that is what forever means; the rule shows review_due until kept or revoked."""
        self.lapse_due(at)
        due = []
        for p in self.repo.list_policies():
            if not p.get("forever") or self._review_base(p) + REVIEW_EVERY > at:
                continue
            if p.get("review_notified_at") and utc(p["review_notified_at"]) >= self._review_base(p) + REVIEW_EVERY:
                continue
            self.repo.set_policy(p["id"], bump=False, states=("active",), review_notified_at=at)
            due.append(p["id"])
        if due:
            self.audit.append("approval.policy.review_due", None, None, {"policy_ids": due, "count": len(due)})
        return due

    # ---- evaluation ----------------------------------------------------------------------------
    def _f6_problem(self, params: dict, at: datetime) -> str | None:
        app_id = params.get("app_id")
        app = self.catalog.get(app_id) if isinstance(app_id, str) else None
        if app is None:
            return "app_unknown"
        if app.manifest_tier != "verified":
            return "app_not_verified"
        if scan_problem(app.id, app.scan, at):
            return "scan_not_passing"
        if update_kind(self.installed_version(app.id), params.get("to_version")) != "patch":
            return "not_a_patch_update"
        return self.update_gate(params, at)

    def candidates(self, action_type: str, params: dict, requested_by: dict, at: datetime,
                   paused: bool, stored_risk: object = registry._UNSET, *, tainted: bool = False) -> tuple[list[dict], str]:
        """Live policies that cover this request, most specific first, and why there are none.

        tainted: the requester read third-party text, so only a rule that accepts the injection risk for an
        acceptable type may cover it (taint.ACCEPTABLE_RISK_TYPES, D-028)."""
        if tainted and action_type not in ACCEPTABLE_RISK_TYPES:
            return [], "tainted"
        if paused:
            return [], "automation_paused"
        if not registry.known(action_type):
            return [], "no_policy"
        who = requester_key(requested_by)
        if registry.policy_may_cover(action_type, params, stored_risk):
            if stored_risk is not registry._UNSET and registry.policy_may_cover(action_type) is None:
                # PR 9: this request is riskier than its type's own class (fix 2 refuses it); make that
                # visible by pausing the rules that name this requester and type until the owner confirms them.
                self.pause_naming(who, "risk_raised", action_type=action_type)
            return [], "never_by_policy"
        if not self.mode_allowed(action_type, at):
            return [], "held_by_mode"
        kind = who.split(":", 1)[0]
        matched, reason = [], "no_policy"
        target = None
        for p in self.repo.list_policies():
            if utc(p["expires_at"]) <= at or action_type not in p["allow"]["types"]:
                continue
            if tainted and (not p.get("accept_injection_risk") or p.get("forever")):
                reason = "tainted"
                continue
            if self._lapse_due(p, at):
                reason = "rule_lapsed"
                continue
            if p.get("target"):
                target = target or self.target_of(action_type, params) or ("", "")
                t = p["target"]
                if target[0] != t["type"] or not any(location_matches(x, target[1]) for x in t["locations"]):
                    reason = "outside_target"
                    continue
            req = p["allow"]["requested_by"]
            if who not in req and not (kind in LEGACY_WILDCARD_KINDS and f"{kind}:*" in req
                                       and self._wildcard_covers(kind, who)):
                continue
            if not all(_param_ok(params.get(k), c) for k, c in p["allow"]["params"].items()):
                continue
            if not closed_keys_ok(p["allow"], params):
                reason = "parameter_not_pinned"
                continue
            auto = p.get("created_from") == AUTO_UPDATE_RULE
            if auto:
                problem = self.auto_update_gate(action_type, params, requested_by, at)
                if problem:
                    reason = problem
                    continue
            elif action_type == "app.update":
                problem = self._f6_problem(params, at)
                if problem:
                    reason = problem
                    continue
            # The auto-update rule's rollback of an update it made does not wait for the window: it puts back
            # the release that ran before, and a broken app should not stay broken until the next night.
            if not (auto and action_type == "app.rollback") and not self.window_is_open(p["window_id"], at):
                reason = "outside_window"
                continue
            matched.append(p)
        matched.sort(key=lambda p: (-len(p["allow"]["params"]), utc(p["created_at"]), p["id"]))
        return matched, reason

    def evaluate(self, action_type: str, params: dict, requested_by: dict, at: datetime, *,
                 paused: bool, extra_uses: dict[str, list[datetime]] | None = None) -> Verdict:
        """What would happen to this request at `at`, without taking a use (dry runs, POST /v1/plans)."""
        matched, reason = self.candidates(action_type, params, requested_by, at, paused)
        over = None
        for p in matched:
            n = self.repo.count_uses(p["id"], at - timedelta(days=1))
            n += sum(1 for t in (extra_uses or {}).get(p["id"], []) if t > at - timedelta(days=1))
            if n < p["per_day"]:
                return Verdict("auto_approved", policy=p, uses=f"{n + 1}/{p['per_day']}")
            over = over or (p, n)
        if over:
            return Verdict("needs_approval", "limit_reached", policy=None, uses=f"{over[1]}/{over[0]['per_day']}",
                           extra={"policy_id": over[0]["id"]})
        return Verdict("needs_approval", reason)

    def decide(self, action: Action, paused: bool) -> StandingGrant | None:
        """The ActionService hook: reserve a use of the first matching policy with room left."""
        now = self.clock()
        tainted = plan_taint(action.plan) is not None
        matched, reason = self.candidates(action.type, action.params, action.requested_by, now, paused, action.risk,
                                          tainted=tainted)
        over = None
        for p in matched:
            size, items = self.size_of(action.type, action.params)
            status, n = self.repo.reserve_use(p["id"], p["revision"], p["per_day"], action.id, now,
                                              max_uses=p.get("max_uses"), size=size, items=items,
                                              bytes_per_day=p.get("bytes_per_day"), items_per_day=p.get("items_per_day"))
            if status == "ok":
                approver = f"policy:{p['id']}@{p['revision']}"
                return StandingGrant(
                    principal=Principal(id=approver, kind="policy", role="policy"),
                    audit={"approved_via": "policy", "approval": "policy", "policy_id": p["id"],
                           "policy_revision": p["revision"], "policy_created_by": p["created_by"].get("id"),
                           "uses": f"{n}/{p['per_day']}", "notify_after": p.get("notify_after") or "digest",
                           **({"forever": True} if p.get("forever") else {}),
                           **({"accept_injection_risk": True} if tainted and p.get("accept_injection_risk") else {})},
                    release=lambda aid=action.id: self.repo.release_use(aid),
                )
            if status == "limit":
                over = over or (p, n)
            elif status == "cap":
                self.audit.append("automation.policy.limit_reached", None, action.id,
                                  {"policy_id": p["id"], "reason": "cap_reached", "max_uses": p.get("max_uses"),
                                   "bytes_per_day": p.get("bytes_per_day"), "items_per_day": p.get("items_per_day")})
        if over:
            self.audit.append("automation.policy.limit_reached", None, action.id,
                              {"policy_id": over[0]["id"], "uses": f"{over[1]}/{over[0]['per_day']}",
                               "reason": "limit_reached"})
        elif matched == [] and reason in ("outside_window", "automation_paused") and action.requested_by.get("kind") == "automation":
            self.audit.append("automation.policy.not_applied", None, action.id, {"reason": reason})
        return None
