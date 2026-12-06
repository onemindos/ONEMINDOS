# SPDX-License-Identifier: Apache-2.0
"""Approve and remember (gateway permissions design §3.6.1, fix 4; F-10, D-028).

The owner approves one request and, in the same passkey ceremony, makes a standing approval for
requests like it. The danger is a rule the owner did not mean: a cross-site script on the dashboard or
a malicious app screen could swap a wider rule under the owner's real passkey. So:

1. The gateway builds the narrowest rule that covers *this* request: the same principal and type,
   every parameter pinned to this request's value, 30 days, at most 10 a day, "end if unused for
   14 days" on, notices in the daily digest. The person may widen it one field at a time (lifetime,
   per day, open a parameter); each choice is part of the body.
   Open keys (F-25, G-8): the rule is closed. `allow.open` lists the parameters the owner unticked on the
   sheet; a request matches only if every parameter it carries is pinned or open, so a parameter the
   approved request did not have is refused, and a rule made from a request with no parameters matches
   only requests with no parameters. Before this a rule with no pins matched a request with any parameters.
2. `approve-options` canonicalises that body and binds its hash, `rule_sha256`, into the passkey
   challenge: sha256(action_id || action_sha256 || plan_sha256 || rule_sha256 || nonce).
3. The plain-language summary is written by the gateway from the bound body, never from client text.
4. On approve the gateway stores the rule only if the canonical hash of the body sent equals the one
   in the consumed challenge. A changed body is refused (`rule_changed`), and so is any approval
   that would remember without a passkey assertion.
5. The phone's approver key may remember (design PR 18a) only with everything below; otherwise it is
   refused with step_up_required before the challenge is used, and the phone falls back to its passkey:
   - the signature is fresh and single use: it is over approve-options' challenge (2 minutes, claimed once);
   - it is bound to this approval AND to the rule: the phone signs a payload with its own tag
     (onemind-approve-remember-v1) that carries the action and plan hashes, `rule_sha256` and the sha256
     of the exact summary text the phone showed before its biometric prompt;
   - the key is an enrolled, unrevoked approver key of an active owner, kept in the phone's secure
     hardware (a `software` key is refused), which signs only after a strong biometric on every use;
   - the rule widens nothing past this request: the same type and requester, every parameter pinned to
     this request's value, and it is dated (a Forever rule is made with the passkey, founder call
     2026-12-06 "approve and remember for the phone: add attestation", #1706);
   - the rule's level is one the key meets (D-028): a key the box proved by Android Key Attestation
     acts at its recorded level (L2, or L3 when only a biometric unlocks it), so it may make a dated T1
     rule; any other key is L1;
   - and, founder call 2026-12-04 ("phone remember only with solid biometric proof"), the key is proven
     by attestation at all: an L1 phone key approves once but never remembers (service.py
     `_phone_remember_refusal`), stricter than D-028's L1 exception for passkeys.
6. Refused for: tainted or exposed requests, physical actions, anything above write (T2 to T4), every
   hard-floor item, a type no rule may cover, the owner's own requests, and before the owner has a
   passkey (F-8). The design allows remember for an exposed agent's read-only (T0) requests; the floor
   keeps every tainted automatic approval closed (permissions/floor.py), so remember stays refused too.

Verification level (D-028): an L1 key may create a dated read-only (T0) rule; T1 and up, and any
forever rule, need L2. approve-options raises the approval's required level to the rule's, so the
existing level checks (a proven key, or L1 plus the box's code at home) enforce it in the same ceremony.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta
from typing import Literal

from pydantic import ConfigDict, Field

from ..automation import registry
from ..automation.policies import requester_key
from ..jsonbody import JsonBody
from .floor import floor_items

LIFETIMES = {"30d": 30, "90d": 90, "180d": 180, "forever": None}
DEFAULT_PER_DAY = 10


class RememberChoice(JsonBody):
    """What the person chose on the "Approve and remember" sheet. Everything else is the narrowest rule."""

    model_config = ConfigDict(extra="forbid")
    lifetime: Literal["30d", "90d", "180d", "forever"] = "30d"
    lapse_unused: bool = Field(default=True, description='"end if unused for 14 days" (on by default)')
    per_day: int = Field(default=DEFAULT_PER_DAY, ge=1, le=1000)
    open: list[str] = Field(default_factory=list, max_length=20,
                            description="parameter names that may take any value (open keys); every other parameter stays "
                                        "this request's value, and a parameter this request did not have is refused")
    unpin: list[str] = Field(default_factory=list, max_length=20,
                             description="deprecated name for open; the two lists are joined")
    notify_after: Literal["each", "digest", "silent"] = "digest"


def canonical(rule: dict) -> bytes:
    return json.dumps(rule, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def rule_sha256(rule: dict) -> str:
    return "sha256:" + hashlib.sha256(canonical(rule)).hexdigest()


def why_not(action: dict, physical: bool) -> str | None:
    """Why this request cannot be remembered, or None."""
    t, who = str(action.get("type")), action.get("requested_by") or {}
    if (action.get("plan") or {}).get("taint"):
        return "the requester read outside text (tainted or exposed): only a person approves each request"
    if physical:
        return "it moves something physical: a person approves each one (#723)"
    if who.get("kind") == "person":
        return "a person's own requests are not remembered"
    risk = registry.effective_risk(t, action.get("params") or {}, action.get("risk")) if registry.known(t) else None
    if risk not in ("read", "write"):
        return f"its risk is {risk or 'unknown'}: a rule covers only read and write requests"
    items = floor_items(action_type=t, kind=str(who.get("kind") or ""), risk=risk,
                        network_paths=bool((action.get("plan") or {}).get("network_paths")),
                        sealed=t == "app.configure" and bool((action.get("params") or {}).get("sealed")))
    if items:
        return f"it is a hard-floor item ({items[0]}): a person approves it at the time"
    problem = registry.policy_may_cover(t, action.get("params") or {}, action.get("risk"))
    return problem


def narrowest_rule(action: dict, choice: RememberChoice, now: datetime) -> dict:
    """The PolicyBody JSON of the narrowest rule covering this request, with the person's choices."""
    params = action.get("params") or {}
    open_keys = set(choice.open) | set(choice.unpin)
    unknown = sorted(open_keys - set(params))
    if unknown:
        raise ValueError(f"open names parameters this request does not have: {', '.join(unknown)}")
    pinned = {}
    for k, v in sorted(params.items()):
        if k in open_keys:
            continue
        if not isinstance(v, (str, int, float, bool)) or v is None:
            raise ValueError(f"parameter {k!r} is not a plain value, so it cannot be pinned; leave it open or approve once")
        pinned[k] = {"const": v}
    days = LIFETIMES[choice.lifetime]
    return {
        "name": f"Remembered from {action.get('id')}",
        "allow": {"types": [action["type"]], "requested_by": [requester_key(action.get("requested_by") or {})],
                  "params": pinned, "open": sorted(open_keys)},
        "limits": {"per_day": choice.per_day},
        "expires_at": None if days is None else (now + timedelta(days=days)).isoformat().replace("+00:00", "Z"),
        "forever": days is None,
        "notify_after": choice.notify_after,
        "lapse_unused_days": 14 if choice.lapse_unused else None,
    }


def required_level(rule: dict) -> str:
    """D-028: a dated read-only rule needs L1; T1 and up, or any forever rule, need L2."""
    risks = {registry.risk_of(t) for t in rule["allow"]["types"] if registry.known(t)}
    return "L1" if risks <= {"read"} and not rule.get("forever") else "L2"


def phone_key_refusal(rule: object, action: dict, key_level: int = 1) -> str | None:
    """Why a phone approver key at `key_level` (1 = L1, 2 = L2, 3 = L3) cannot make this rule (point 5), or
    None when the rule's shape and level allow it. The attestation requirement itself is the caller's."""
    if not isinstance(rule, dict) or not isinstance(rule.get("allow"), dict):
        return "the rule is not one the gateway built"
    allow = rule["allow"]
    if allow.get("types") != [action.get("type")] or \
            allow.get("requested_by") != [requester_key(action.get("requested_by") or {})]:
        return "the rule covers more than this request: approve and remember it with your passkey"
    params = action.get("params") or {}
    pins = allow.get("params") or {}
    if set(pins) != set(params) or any(pins[k] != {"const": params[k]} for k in params) or allow.get("open") != []:
        return "the rule leaves a parameter open, which widens it past this request: use your passkey"
    try:
        level = required_level(rule)
    except (KeyError, TypeError):
        return "the rule is not one the gateway built"
    if key_level < 2 and level != "L1":
        return ("a rule for a change, or one with no end date, needs your proven key (L2); "
                "this phone's approval key is L1 (D-028)")
    if rule.get("forever") or rule.get("expires_at") is None:
        return "a rule with no end date is made with your passkey; from the phone pick 30, 90 or 180 days"
    # required_level reads the type's table risk only. This exact request must fit the key too: its parameters
    # (registry.risk_of upgrades) or a feature's risk_for (the class stored on the request) may raise it.
    t = str(action.get("type"))
    stored = action["risk"] if action.get("risk") is not None else registry._UNSET
    risk = registry.effective_risk(t, params, stored)
    if risk != "read" and key_level < 2:
        return "this request is not read-only, so a rule for it needs your proven key (L2) (D-028)"
    if risk not in ("read", "write"):  # why_not already refuses T2 and up; never let a phone key make one
        return f"a rule for a {risk} request is never made from the phone"
    return None


def summary_sha256(text: str) -> str:
    """The hash of the exact summary the phone shows; it is part of what the phone key signs."""
    return "sha256:" + hashlib.sha256(text.encode()).hexdigest()


def summary(rule: dict) -> str:
    """The plain-language line the person approves, written from the bound body (never client text)."""
    who = ", ".join(rule["allow"]["requested_by"])
    what = ", ".join(rule["allow"]["types"])
    pins, open_keys = rule["allow"]["params"], rule["allow"].get("open")
    parts = [f"{k} = {c['const']}" for k, c in pins.items()] + [f"any {k}" for k in open_keys or ()]
    if open_keys is None:  # a rule written before open keys; not one narrowest_rule builds
        on = (" for " + ", ".join(parts)) if parts else " with any parameters"
    else:
        on = (" for " + ", ".join(parts) + " and no other details") if parts else " with no parameters"
    life = "with no end date" if rule.get("forever") else f"until {rule['expires_at']}"
    lapse = f"; it ends if unused for {rule['lapse_unused_days']} days" if rule.get("lapse_unused_days") else ""
    return f"{who} may {what}{on}, up to {rule['limits']['per_day']} a day, {life}{lapse}. Notices: {rule['notify_after']}."
