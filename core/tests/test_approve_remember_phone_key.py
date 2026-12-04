# SPDX-License-Identifier: Apache-2.0
"""Approve and remember from the phone (design PR 18a, follow-up to #1684).

The phone's approver key may make a standing rule only when its biometric signature is fresh, single use,
bound to this approval AND to the rule hash and the exact summary the phone showed, the key is an enrolled
hardware key of an active owner, and the rule is one an L1 key may make anyway (D-028: dated, read-only)
that widens nothing past this request. Everything else is refused before the challenge is spent, so the
phone falls back to its passkey. Each accept/refuse case below fails without the change or guards the bar.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from conftest import AGENT, OWNER
from pydantic import BaseModel
from test_agent_l2_controls import household  # noqa: F401  (fixture)
from test_approve_remember import approve, ask, box, options  # noqa: F401  (fixture and helpers)
from test_identity import audit_events, csrf, stepped
from test_identity_approver_keys import PhoneKey
from test_identity_levels import box_code, lvc, root  # noqa: F401  (fixtures)

from onemind_core.actions import FeatureAction
from onemind_core.executors import ExecResult
from onemind_core.identity import approver_keys as ak
from onemind_core.permissions import remember as rm


READ_TYPE = "test.remember.read"  # a read-only (T0) type an agent may file: no such built-in type exists yet


class ReadParams(BaseModel):
    app_id: str


@pytest.fixture
def phoned(box):  # noqa: F811
    """The household of test_approve_remember plus this phone's hardware approver key (registering it is L2),
    and a read-only type hermes may ask for."""
    c, phone, bio = box
    c.app.state.actions.register_type(READ_TYPE, FeatureAction(
        risk="read", run=lambda a, finish: finish(ExecResult("succeeded", "ok")),
        requesters=frozenset({"person", "agent"}), params_model=ReadParams))
    key = PhoneKey()
    r = stepped(c, "POST", "/v1/auth/approver-keys", auth=bio,
                json={"public_key": key.spki, "label": "Pixel 9", "key_kind": "hardware-reported"})
    assert r.status_code == 201, r.text
    return c, key, r.json()["key_id"], bio


def ask_read(c, clock, key_: str) -> dict:
    """hermes asks for a read-only check: a dated rule for it is one an L1 key may make (D-028)."""
    r = c.post("/v1/actions", headers=AGENT, json={
        "type": READ_TYPE, "params": {"app_id": "whoami"}, "idempotency_key": key_,
        "expires_at": (clock.now + timedelta(minutes=10)).isoformat().replace("+00:00", "Z")})
    assert r.status_code == 201, r.text
    return r.json()


def signed_remember(opts: dict, key_id: str, key: PhoneKey, rule: dict | None = None, payload: str | None = None) -> dict:
    return {"device_signature": {"key_id": key_id, "challenge": opts["challenge"],
                                 "signature": key.sign(payload if payload is not None else opts["device_payload"])},
            "plan_sha256": opts["plan_sha256"], "remember": {"rule": rule if rule is not None else opts["remember"]["rule"]}}


def policies_from(c, aid: str) -> list[dict]:
    return [p for p in c.get("/v1/approval-policies", headers=OWNER).json() if p.get("created_from") == aid]


@pytest.mark.rules_may_fire
def test_the_phone_key_remembers_a_dated_read_only_rule_bound_to_the_rule_and_its_words(phoned, clock, settings):
    c, key, key_id, _bio = phoned
    a = ask_read(c, clock, "pk0")
    assert a["state"] == "awaiting_approval"
    opts = options(c, a["id"], {}).json()
    mem = opts["remember"]
    assert mem["required_level"] == "L1" and mem["phone_key"] == {"allowed": True, "why": None}
    assert mem["summary_sha256"] == rm.summary_sha256(mem["summary"]) and "fingerprint or face" in mem["proof"]
    # The phone signs the remember payload: its own tag, the rule hash and the hash of the words it showed.
    assert opts["device_payload"] == ak.remember_payload(opts["challenge"], a["id"], opts["action_sha256"],
                                                         opts["plan_sha256"], mem["rule_sha256"],
                                                         mem["summary_sha256"]).decode()
    r = c.post(f"/v1/actions/{a['id']}/approve", json=signed_remember(opts, key_id, key), headers=csrf(c))
    assert r.status_code == 200, r.text
    made = policies_from(c, a["id"])
    assert len(made) == 1 and made[0]["allow"] == mem["rule"]["allow"] and made[0]["forever"] is False
    created = [e for e in audit_events(settings) if e["event"] == "automation.policy.created"
               and e["data"].get("created_from") == a["id"]]
    assert created and created[-1]["data"]["approval"] == f"device_key:L1:{key_id}"
    ok = [e for e in audit_events(settings) if e["event"] == "auth.step_up.succeeded"
          and e["data"]["payload"].get("action_id") == a["id"]]
    assert ok and ok[-1]["data"]["payload"]["remember"] == {"rule_sha256": mem["rule_sha256"],
                                                            "summary_sha256": mem["summary_sha256"]}
    assert ok[-1]["data"]["payload"]["approval"] == "device_key"
    # the next request like it goes through on the rule
    assert ask_read(c, clock, "pk1")["state"] != "awaiting_approval"


@pytest.mark.rules_may_fire
def test_a_stale_challenge_is_refused_and_nothing_is_remembered(phoned, clock):
    c, key, key_id, _bio = phoned
    a = ask_read(c, clock, "st0")
    opts = options(c, a["id"], {}).json()
    clock.advance(180)  # past the 2-minute challenge
    r = c.post(f"/v1/actions/{a['id']}/approve", json=signed_remember(opts, key_id, key), headers=csrf(c))
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required", r.text
    assert policies_from(c, a["id"]) == []
    assert c.get(f"/v1/actions/{a['id']}", headers=OWNER).json()["state"] == "awaiting_approval"


@pytest.mark.rules_may_fire
def test_a_wrong_rule_or_a_signature_over_other_words_is_refused(phoned, clock):
    c, key, key_id, _bio = phoned
    a = ask_read(c, clock, "wr0")
    # Another rule body than the one bound into the challenge (a longer life, same level): rule_changed.
    opts = options(c, a["id"], {}).json()
    other = {**opts["remember"]["rule"], "limits": {"per_day": 999}}
    r = c.post(f"/v1/actions/{a['id']}/approve", json=signed_remember(opts, key_id, key, rule=other), headers=csrf(c))
    assert r.status_code == 409 and r.json()["reason"] == "rule_changed", r.text
    # The right rule, but the phone signed a payload naming another rule hash and other words: no.
    opts = options(c, a["id"], {}).json()
    forged = ak.remember_payload(opts["challenge"], a["id"], opts["action_sha256"], opts["plan_sha256"],
                                 rm.rule_sha256(other), rm.summary_sha256("anything a script wrote")).decode()
    r = c.post(f"/v1/actions/{a['id']}/approve", json=signed_remember(opts, key_id, key, payload=forged), headers=csrf(c))
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required", r.text
    # A plain-approval signature (the old tag) cannot be lifted into remembering.
    opts = options(c, a["id"], {}).json()
    plain = ak.signing_payload(opts["challenge"], a["id"], opts["action_sha256"], opts["plan_sha256"]).decode()
    r = c.post(f"/v1/actions/{a['id']}/approve", json=signed_remember(opts, key_id, key, payload=plain), headers=csrf(c))
    assert r.status_code == 401, r.text
    assert policies_from(c, a["id"]) == []
    assert c.get(f"/v1/actions/{a['id']}", headers=OWNER).json()["state"] == "awaiting_approval"


@pytest.mark.rules_may_fire
def test_a_used_signature_is_never_replayed(phoned, clock):
    c, key, key_id, _bio = phoned
    a = ask_read(c, clock, "rp0")
    opts = options(c, a["id"], {}).json()
    good = signed_remember(opts, key_id, key)
    # A first send with a changed rule spends the challenge ...
    bad = {**good, "remember": {"rule": {**opts["remember"]["rule"], "limits": {"per_day": 2}}}}
    assert c.post(f"/v1/actions/{a['id']}/approve", json=bad, headers=csrf(c)).status_code == 409
    # ... so the same signature with the right rule is refused: single use.
    r = c.post(f"/v1/actions/{a['id']}/approve", json=good, headers=csrf(c))
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required", r.text
    assert policies_from(c, a["id"]) == []


@pytest.mark.rules_may_fire
def test_a_revoked_unknown_or_software_key_cannot_remember(phoned, clock):
    c, key, key_id, bio = phoned
    # software: the key lives in app storage, so no hardware biometric gate: refused before the challenge is spent
    soft = PhoneKey()
    r = stepped(c, "POST", "/v1/auth/approver-keys", auth=bio,
                json={"public_key": soft.spki, "label": "Old phone", "key_kind": "software"})
    assert r.status_code == 201, r.text
    a = ask_read(c, clock, "nk0")
    opts = options(c, a["id"], {}).json()
    r = c.post(f"/v1/actions/{a['id']}/approve", json=signed_remember(opts, r.json()["key_id"], soft), headers=csrf(c))
    assert r.status_code == 401 and "secure hardware" in r.json()["message"], r.text
    # unknown key id
    r = c.post(f"/v1/actions/{a['id']}/approve", json=signed_remember(opts, "apk_nope", key), headers=csrf(c))
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required", r.text
    # revoked key
    assert stepped(c, "DELETE", f"/v1/auth/approver-keys/{key_id}", auth=bio).status_code in (200, 204)
    opts = options(c, a["id"], {}).json()
    r = c.post(f"/v1/actions/{a['id']}/approve", json=signed_remember(opts, key_id, key), headers=csrf(c))
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required", r.text
    assert policies_from(c, a["id"]) == []


@pytest.mark.rules_may_fire
def test_a_write_rule_a_forever_rule_or_an_open_parameter_still_needs_the_proven_key(phoned, clock):
    c, key, key_id, bio = phoned
    # A write (T1) rule needs L2: the phone key is refused before the challenge is spent ...
    w = ask(c, clock, "lv0")
    opts = options(c, w["id"], {}).json()
    assert opts["remember"]["phone_key"]["allowed"] is False and "L2" in opts["remember"]["phone_key"]["why"]
    r = c.post(f"/v1/actions/{w['id']}/approve", json=signed_remember(opts, key_id, key), headers=csrf(c))
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required", r.text
    # ... so the same challenge still works with the proven passkey (the phone's fallback).
    assert approve(c, w["id"], bio, opts, opts["remember"]["rule"]).status_code == 200
    # Forever, or a parameter left open, on a read-only request: refused for the phone key too.
    for choice in ({"lifetime": "forever"}, {"unpin": ["app_id"]}):
        a = ask_read(c, clock, f"lv-{len(choice)}-{next(iter(choice))}")
        opts = options(c, a["id"], choice).json()
        assert opts["remember"]["phone_key"]["allowed"] is False, choice
        r = c.post(f"/v1/actions/{a['id']}/approve", json=signed_remember(opts, key_id, key), headers=csrf(c))
        assert r.status_code == 401 and r.json()["reason"] == "step_up_required", (choice, r.text)
        assert policies_from(c, a["id"]) == []


AGENT_REQ = {"id": "hermes", "kind": "agent"}


def test_the_phone_key_rule_refuses_a_physical_or_wider_rule():
    """Physical requests never get a rule at all (why_not); the phone-key rule refuses anything wider."""
    assert "physical" in (rm.why_not({"type": "app.restart", "params": {}, "requested_by": AGENT_REQ}, True) or "")
    action = {"id": "a", "type": "os.update.check", "params": {"app_id": "x"}, "requested_by": AGENT_REQ}
    from datetime import UTC, datetime

    rule = rm.narrowest_rule(action, rm.RememberChoice(), datetime(2026, 12, 4, tzinfo=UTC))
    assert rm.phone_key_refusal(rule, action) is None
    wider = [
        {**rule, "allow": {**rule["allow"], "types": ["os.update.check", "app.restart"]}},
        {**rule, "allow": {**rule["allow"], "requested_by": ["agent:other"]}},
        {**rule, "allow": {**rule["allow"], "params": {"app_id": {"const": "y"}}}},
        {**rule, "allow": {**rule["allow"], "params": {}}},
        {**rule, "forever": True, "expires_at": None},
        "not a rule",
    ]
    for w in wider:
        assert rm.phone_key_refusal(w, action) is not None, w


@pytest.mark.rules_may_fire
def test_a_physical_action_is_refused_for_the_phone_key_before_remember(phoned, clock, monkeypatch):
    c, key, key_id, _bio = phoned
    a = ask_read(c, clock, "ph0")
    opts = options(c, a["id"], {}).json()
    # The type turns physical after the challenge (a plugin re-registered it): the phone key must still say no.
    monkeypatch.setattr(c.app.state.identity.gw.actions, "is_physical", lambda t: True)
    r = c.post(f"/v1/actions/{a['id']}/approve", json=signed_remember(opts, key_id, key), headers=csrf(c))
    assert r.status_code == 401 and "physical" in r.json()["message"], r.text
    assert policies_from(c, a["id"]) == []


@pytest.mark.rules_may_fire
def test_a_read_type_raised_by_its_parameters_needs_the_proven_key(phoned, clock):
    """Review of #1693: required_level reads the table risk only. A type that is read in the table but whose
    risk_for raises this request (here to write, by its parameters) must not be remembered with the phone key."""
    c, key, key_id, _bio = phoned
    raised = "test.remember.raised"
    c.app.state.actions.register_type(raised, FeatureAction(
        risk="read", run=lambda a, finish: finish(ExecResult("succeeded", "ok")),
        requesters=frozenset({"person", "agent"}), params_model=ReadParams,
        risk_for=lambda params: "write" if params.get("app_id") == "whoami" else "read"))
    r = c.post("/v1/actions", headers=AGENT, json={
        "type": raised, "params": {"app_id": "whoami"}, "idempotency_key": "rs0",
        "expires_at": (clock.now + timedelta(minutes=10)).isoformat().replace("+00:00", "Z")})
    assert r.status_code == 201 and r.json()["risk"] == "write", r.text
    a = r.json()
    opts = options(c, a["id"], {}).json()
    assert opts["remember"]["phone_key"]["allowed"] is False and "not read-only" in opts["remember"]["phone_key"]["why"]
    r = c.post(f"/v1/actions/{a['id']}/approve", json=signed_remember(opts, key_id, key), headers=csrf(c))
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required", r.text
    assert policies_from(c, a["id"]) == []
    # The pure rule says the same: the table says read, the request says write.
    assert rm.phone_key_refusal(opts["remember"]["rule"], {**a, "risk": "write"}) is not None
