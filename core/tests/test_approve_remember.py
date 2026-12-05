# SPDX-License-Identifier: Apache-2.0
"""Gateway permissions PR 12: approve and remember (design §3.6.1, fix 4), on main's verification levels.

Each test fails without the change: before it an approval could not make a rule at all, and nothing
bound a rule body to the owner's passkey. D-028: a remembered T1 rule (or any forever rule) needs L2,
which approve-options asks for by raising the approval's required level to the rule's.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from conftest import AGENT, OWNER, action_body
from test_agent_l2_controls import household  # noqa: F401  (fixture)
from test_identity import csrf
from test_identity_levels import box_code, lvc, root  # noqa: F401  (fixtures)

from onemind_core.permissions import remember as rm


@pytest.fixture
def box(household, clock):  # noqa: F811
    """A claimed household (phone = L1, bio = L2), whoami installed, hermes asking to restart it."""
    c, phone, bio = household
    r = c.post("/v1/actions", json=action_body(clock, "whoami", key="inst"), headers=OWNER)
    assert r.status_code == 201, r.text
    assert approve(c, r.json()["id"], bio).json()["state"] == "succeeded"
    return c, phone, bio


def options(c, aid: str, remember: dict | None = None):
    return c.post(f"/v1/actions/{aid}/approve-options", headers=csrf(c),
                  json={"remember": remember} if remember is not None else {})


def approve(c, aid: str, key, opts: dict | None = None, rule: dict | None = None):
    opts = opts if opts is not None else options(c, aid).json()
    body = {"webauthn": key.assert_(opts["challenge"], flat=True), "plan_sha256": opts["plan_sha256"]}
    if opts.get("box_code_required"):
        body["box_code"] = box_code(c)
    if rule is not None:
        body["remember"] = {"rule": rule}
    return c.post(f"/v1/actions/{aid}/approve", json=body, headers=csrf(c))


def ask(c, clock, key_):
    r = c.post("/v1/actions", json=action_body(clock, "whoami", "app.restart", key=key_), headers=AGENT)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.mark.rules_may_fire
def test_approve_and_remember_makes_the_narrowest_rule_bound_to_the_passkey(box, clock):
    c, _phone, bio = box
    a = ask(c, clock, "r0")
    assert a["state"] == "awaiting_approval"
    opts = options(c, a["id"], {}).json()
    rule = opts["remember"]["rule"]
    assert rule["allow"] == {"types": ["app.restart"], "requested_by": ["agent:hermes"], "params": {"app_id": {"const": "whoami"}},
                             "open": []}
    assert rule["limits"] == {"per_day": 10} and rule["lapse_unused_days"] == 14 and rule["forever"] is False
    assert opts["remember"]["rule_sha256"] == rm.rule_sha256(rule)
    assert opts["remember"]["summary"].startswith("agent:hermes may app.restart for app_id = whoami and no other details, "
                                                  "up to 10 a day")
    assert opts["remember"]["required_level"] == "L2" and opts["required_level"] == "L2"  # a T1 rule needs L2
    r = approve(c, a["id"], bio, opts, rule)
    assert r.status_code == 200, r.text
    made = [p for p in c.get("/v1/approval-policies", headers=OWNER).json() if p.get("created_from") == a["id"]]
    assert len(made) == 1 and made[0]["allow"] == rule["allow"]
    # the next request like it goes through on the rule
    assert ask(c, clock, "r1")["state"] == "succeeded"


@pytest.mark.rules_may_fire
def test_an_l1_key_cannot_remember_a_t1_rule_but_still_approves_once(box, clock):
    c, phone, _bio = box
    a = ask(c, clock, "l0")
    opts = options(c, a["id"], {}).json()
    r = approve(c, a["id"], phone, opts, opts["remember"]["rule"])
    assert r.status_code == 401 and "proven key (L2)" in r.json()["message"], r.text
    assert c.get("/v1/approval-policies", headers=OWNER).json() == []
    assert approve(c, a["id"], phone).status_code == 200  # approving once is T1: L1 is enough


@pytest.mark.rules_may_fire
def test_a_tampered_rule_body_after_the_challenge_is_refused(box, clock):
    c, _phone, bio = box
    a = ask(c, clock, "t0")
    opts = options(c, a["id"], {}).json()
    wider = {**opts["remember"]["rule"], "limits": {"per_day": 1000}, "allow": {**opts["remember"]["rule"]["allow"], "params": {}}}
    r = approve(c, a["id"], bio, opts, wider)
    assert r.status_code == 409 and r.json()["reason"] == "rule_changed", r.text
    assert c.get(f"/v1/actions/{a['id']}", headers=OWNER).json()["state"] == "awaiting_approval"
    assert c.get("/v1/approval-policies", headers=OWNER).json() == []
    # a plain challenge cannot carry a rule either
    r = approve(c, a["id"], bio, options(c, a["id"]).json(), opts["remember"]["rule"])
    assert r.status_code == 409 and r.json()["reason"] == "rule_changed"


@pytest.mark.rules_may_fire
def test_remember_needs_the_passkey_not_the_phone_key_or_a_token(box, clock):
    c, _phone, _bio = box
    a = ask(c, clock, "p0")
    opts = options(c, a["id"], {}).json()
    sig = {"key_id": "apk_x", "challenge": opts["challenge"], "signature": "AAAA"}
    r = c.post(f"/v1/actions/{a['id']}/approve", headers=csrf(c),
               json={"device_signature": sig, "remember": {"rule": opts["remember"]["rule"]}})
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required"
    r = c.post(f"/v1/actions/{a['id']}/approve", headers=OWNER, json={"remember": {"rule": opts["remember"]["rule"]}})
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required"


@pytest.mark.rules_may_fire
def test_the_person_may_widen_one_field_at_a_time_and_the_summary_follows(box, clock):
    c, _phone, bio = box
    a = ask(c, clock, "w0")
    choice = {"lifetime": "forever", "lapse_unused": False, "per_day": 3, "unpin": ["app_id"], "notify_after": "each"}
    opts = options(c, a["id"], choice).json()
    rule = opts["remember"]["rule"]
    assert rule["forever"] is True and rule["expires_at"] is None and rule["allow"]["params"] == {}
    assert rule["allow"]["open"] == ["app_id"]  # the unticked key is named open, nothing else is
    assert "for any app_id and no other details, up to 3 a day, with no end date" in opts["remember"]["summary"]
    r = approve(c, a["id"], bio, opts, rule)
    assert r.status_code == 200, r.text
    made = [p for p in c.get("/v1/approval-policies", headers=OWNER).json() if p.get("created_from") == a["id"]]
    assert made and made[0]["forever"] is True  # the L2 passkey is the proven key a Forever rule needs
    assert options(c, a["id"], {"unpin": ["nope"]}).status_code == 409  # already approved


def test_remember_is_refused_above_write(box, clock):
    c, _phone, _bio = box
    r = c.post("/v1/actions", json=action_body(clock, "uptime-kuma", key="i0"), headers=AGENT)
    assert r.status_code == 201
    r = options(c, r.json()["id"], {})
    assert r.status_code == 422 and r.json()["reason"] == "remember_refused" and "sensitive" in r.json()["message"]


NOW = datetime(2026, 11, 25, tzinfo=UTC)
AGENT_REQ = {"id": "hermes", "kind": "agent"}


@pytest.mark.parametrize("action, physical, needle", [
    ({"type": "app.restart", "params": {"app_id": "x"}, "requested_by": AGENT_REQ, "risk": "write",
      "plan": {"taint": {"sources": ["input:web"]}}}, False, "tainted"),
    ({"type": "app.restart", "params": {"app_id": "x"}, "requested_by": AGENT_REQ, "risk": "write"}, True, "physical"),
    ({"type": "app.install", "params": {"app_id": "x"}, "requested_by": AGENT_REQ, "risk": "sensitive"}, False, "sensitive"),
    ({"type": "backup.restore", "params": {}, "requested_by": AGENT_REQ, "risk": "destructive"}, False, "destructive"),
    ({"type": "app.restart", "params": {"app_id": "x"}, "requested_by": AGENT_REQ, "risk": "write",
      "plan": {"network_paths": [{"from": "a", "to": "b"}]}}, False, "hard-floor"),
    ({"type": "automation.rule.enable", "params": {}, "requested_by": AGENT_REQ, "risk": "write"}, False, "hard-floor"),
    ({"type": "app.restart", "params": {"app_id": "x"}, "requested_by": {"id": "adult", "kind": "person"},
      "risk": "write"}, False, "own requests"),
])
def test_remember_is_refused_for_taint_physical_high_risk_and_floor_items(action, physical, needle):
    why = rm.why_not(action, physical)
    assert why is not None and needle in why


def test_a_dated_read_only_rule_needs_l1_and_everything_else_l2():
    read = rm.narrowest_rule({"id": "a", "type": "system.check", "params": {}, "requested_by": AGENT_REQ},
                             rm.RememberChoice(), NOW)
    assert rm.required_level(read) == "L1"
    assert rm.required_level({**read, "forever": True}) == "L2"
    write = rm.narrowest_rule({"id": "a", "type": "app.restart", "params": {"app_id": "x"}, "requested_by": AGENT_REQ},
                              rm.RememberChoice(lifetime="90d"), NOW)
    assert rm.required_level(write) == "L2" and write["expires_at"] == "2027-02-23T00:00:00Z"


def test_remember_is_refused_while_the_agent_is_on_always_ask(box, clock):
    c, _phone, _bio = box
    c.put("/v1/permission-modes/agent:hermes", headers=csrf(c), json={"mode": "ask"})  # tightening: no step-up
    a = ask(c, clock, "m0")
    r = options(c, a["id"], {})
    assert r.status_code == 409 and r.json()["reason"] == "mode_ignores_rules"
