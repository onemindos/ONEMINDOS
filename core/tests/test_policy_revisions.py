# SPDX-License-Identifier: Apache-2.0
"""Gateway permissions PR 9: rule revisions, max_uses, size caps, notify_after, unused lapse, target,
forever, suspension (design §3.6, §3.6.2; F-10, D-028).

Each test fails without the change: before it a rule could not be edited (only deleted), had no use
or size limits, never lapsed, matched no target, always expired within 90 days, and kept firing after
its agent's token was rotated or the agent started reading outside text.
"""

from __future__ import annotations

import json
from datetime import timedelta

import pytest

from conftest import AGENT, OWNER, action_body
from onemind_core.actions import FeatureAction
from onemind_core.auth import Principal
from onemind_core.automation.policies import PolicyBody, PolicyPatch
from onemind_core.errors import ApiError
from onemind_core.executors import ExecResult
from test_agent_l2_controls import household  # noqa: F401  (fixture)
from test_automation import auto_settings, client, install, iso  # noqa: F401  (fixtures)
from test_identity import csrf
from test_identity_levels import grant_from, lvc, root, step_up_of  # noqa: F401  (fixtures)

HERMES = Principal("hermes", "agent", "agent")


def body(clock, **kw) -> dict:
    out = {"allow": {"types": ["app.restart"], "requested_by": ["agent:hermes"], "params": {}},
           "limits": {"per_day": 50}, "expires_at": iso(clock.now + timedelta(days=30))}
    for k, v in kw.items():
        if k in ("max_uses", "bytes_per_day", "items_per_day"):
            out["limits"][k] = v
        elif k in ("types", "requested_by"):
            out["allow"][k] = v
        else:
            out[k] = v
    return out


def make(client, clock, **kw):
    return client.post("/v1/approval-policies", json=body(clock, **kw), headers=OWNER)


def restart(client, clock, key):
    return client.post("/v1/actions", json=action_body(clock, "whoami", "app.restart", key=key), headers=AGENT).json()


def audit(client) -> list[dict]:
    return [json.loads(x) for x in client.app.state.settings.audit_path.read_text().splitlines()]


@pytest.mark.rules_may_fire
def test_narrowing_applies_at_once_and_every_widening_is_classified_as_one(client, clock):
    pol = make(client, clock).json()
    r = client.patch(f"/v1/approval-policies/{pol['id']}", headers=OWNER, json={"limits": {"per_day": 2}})
    assert r.status_code == 200 and r.json()["revision"] == 2 and r.json()["limits"]["per_day"] == 2
    policies = client.app.state.automation.policies
    for widen in ({"limits": {"per_day": 3}}, {"expires_at": iso(clock.now + timedelta(days=60))}, {"forever": True},
                  {"lapse_unused_days": None}, {"allow": {"types": ["app.restart", "backup.run"], "requested_by": ["agent:hermes"]}}):
        assert policies.plan_revision(pol["id"], PolicyPatch.model_validate(widen))[0] == "widen", widen
        # the service never widens without a step-up answer (the route asks for one, test_widening_needs_l2)
        with pytest.raises(ApiError) as exc:
            policies.revise(Principal("owner", "person", "owner"), pol["id"], PolicyPatch.model_validate(widen), None)
        assert exc.value.reason == "step_up_required", widen
    assert client.get("/v1/approval-policies", headers=OWNER).json()[0]["revision"] == 2
    # a stale revision is refused; an agent never edits
    assert client.patch(f"/v1/approval-policies/{pol['id']}", headers=OWNER, json={"revision": 1, "name": "x"}).status_code == 409
    assert client.patch(f"/v1/approval-policies/{pol['id']}", headers=AGENT, json={"name": "x"}).status_code == 403
    revised = [e for e in audit(client) if e["event"] == "approval.policy.revised"]
    assert revised[0]["data"]["direction"] == "narrow" and revised[0]["data"]["changed"] == ["limits.per_day"]
    # before the household claims the box there is no one to step up: the owner token widens (as create does)
    r = client.patch(f"/v1/approval-policies/{pol['id']}", headers=OWNER, json={"limits": {"per_day": 3}})
    assert r.status_code == 200 and r.json()["revision"] == 3


@pytest.mark.rules_may_fire
def test_max_uses_one_approves_once_then_the_rule_ends(client, clock):
    install(client, clock)
    pid = make(client, clock, max_uses=1).json()["id"]
    assert restart(client, clock, "m0")["state"] == "succeeded"
    assert restart(client, clock, "m1")["state"] == "awaiting_approval"
    assert client.app.state.automation.repo.get_policy(pid)["state"] == "ended"


@pytest.mark.rules_may_fire
def test_a_use_that_did_not_go_through_reopens_a_max_uses_rule_at_the_new_revision(client, clock):
    """Intended: release_use makes the ended rule live again but keeps the bumped revision, so an
    approval or plan pinned to the old revision is not silently valid again."""
    install(client, clock)
    pid = make(client, clock, max_uses=1).json()["id"]
    used = restart(client, clock, "r0")
    repo = client.app.state.automation.repo
    ended = repo.get_policy(pid)
    assert ended["state"] == "ended" and ended["revision"] == 2
    repo.release_use(used["id"])
    back = repo.get_policy(pid)
    assert back["state"] == "active" and back["revision"] == 2 and back["uses"] == 0
    repo.release_use(used["id"])  # a second release changes nothing
    assert repo.get_policy(pid)["uses"] == 0


@pytest.mark.rules_may_fire
def test_a_rule_unused_for_14_days_lapses(client, clock):
    install(client, clock)
    pid = make(client, clock).json()["id"]
    keep = make(client, clock, lapse_unused_days=None, types=["backup.run"]).json()["id"]
    assert client.get("/v1/approval-policies", headers=OWNER).json()[0]["lapse_unused_days"] == 14  # on by default
    clock.advance(13 * 86400)
    assert restart(client, clock, "l0")["state"] == "succeeded"  # a use restarts the 14 days
    clock.advance(13 * 86400)
    assert restart(client, clock, "l1")["state"] == "succeeded"
    clock.advance(14 * 86400 + 1)
    assert restart(client, clock, "l2")["state"] == "awaiting_approval"
    ids = {p["id"] for p in client.get("/v1/approval-policies", headers=OWNER).json()}
    assert pid not in ids and keep in ids  # lapsed and gone; the unticked one stays
    assert any(e["event"] == "approval.policy.lapsed" and e["data"]["policy_id"] == pid for e in audit(client))


@pytest.fixture
def notes(client):
    """A write type that names a target and a size (as notes.write will, design PR 20)."""
    gw = client.app.state.gateway
    ran = []

    def run(a, finish):
        ran.append(a.params)
        finish(ExecResult("succeeded", "written"))

    if "test.note.write" not in gw.actions.feature_types:
        gw.actions.register_type("test.note.write", FeatureAction(
            "write", run, frozenset({"person", "agent"}),
            target_for=lambda p: ("notes", f"vault:u1/{p['path']}"), size_for=lambda p: (p["bytes"], 1)))
    return gw, ran


def note(gw, clock, key, path="Agent Inbox/a.md", size=10):
    out, _ = gw.actions.request_feature(HERMES, "test.note.write", {"path": path, "bytes": size},
                                        idempotency_key=key, expires_at=clock.now + timedelta(hours=1))
    return out["state"]


@pytest.mark.rules_may_fire
def test_byte_caps_hold(client, clock, notes):
    gw, _ = notes
    assert make(client, clock, types=["test.note.write"], bytes_per_day=100, items_per_day=5).status_code == 201
    assert note(gw, clock, "b0", size=60) == "succeeded"
    assert note(gw, clock, "b1", size=60) == "awaiting_approval"  # 120 bytes would pass the cap
    assert note(gw, clock, "b2", size=40) == "succeeded"  # exactly 100
    assert any(e["event"] == "automation.policy.limit_reached" and e["data"]["reason"] == "cap_reached" for e in audit(client))


@pytest.mark.rules_may_fire
def test_a_target_rule_matches_only_inside_its_locations(client, clock, notes):
    gw, _ = notes
    r = make(client, clock, types=["test.note.write"], target={"type": "notes", "locations": ["vault:u1/Agent Inbox/**"]})
    assert r.status_code == 201, r.text
    assert note(gw, clock, "t0", "Agent Inbox/today.md") == "succeeded"
    assert note(gw, clock, "t1", "Diary/today.md") == "awaiting_approval"
    assert note(gw, clock, "t2", "Agent Inbox/../Diary/x.md") == "awaiting_approval"
    bad = make(client, clock, types=["test.note.write"], target={"type": "notes", "locations": ["vault:u1/../**"]})
    assert bad.status_code == 422
    # a type that names no target cannot carry one
    assert make(client, clock, target={"type": "notes", "locations": ["x/**"]}).status_code == 422


@pytest.mark.rules_may_fire
def test_forever_rules_are_fenced(client, clock):
    assert make(client, clock, forever=True, expires_at=None, accept_injection_risk=True).status_code == 422
    assert make(client, clock, accept_injection_risk=True).status_code == 422  # needs L2 (design PR 11)
    assert make(client, clock, types=["app.install"], forever=True, expires_at=None).status_code == 422
    assert make(client, clock, forever=True).status_code == 422  # forever has no expires_at
    assert make(client, clock, expires_at=iso(clock.now + timedelta(days=181))).status_code == 422
    assert make(client, clock, expires_at=iso(clock.now + timedelta(days=180))).status_code == 201
    assert make(client, clock, notify_after="silent").status_code == 422  # silent is for read-only rules
    # D-028: any Forever rule needs a proven key (L2); an owner token alone is not one
    r = make(client, clock, forever=True, expires_at=None, lapse_unused_days=None, types=["backup.run"])
    assert r.status_code == 409 and r.json()["reason"] == "needs_proven_key", r.text
    pid = make(client, clock).json()["id"]
    r = client.patch(f"/v1/approval-policies/{pid}", headers=OWNER, json={"forever": True})
    assert r.status_code == 409 and r.json()["reason"] == "needs_proven_key", r.text
    assert next(p for p in client.get("/v1/approval-policies", headers=OWNER).json() if p["id"] == pid)["forever"] is False
    client.app.state.automation.policies.proven_key = lambda _via: True  # as an L2 step-up answer would
    r = make(client, clock, forever=True, expires_at=None, lapse_unused_days=None, types=["backup.run"])
    assert r.status_code == 201 and r.json()["forever"] is True and r.json()["expires_at"] is None


@pytest.mark.rules_may_fire
def test_forever_rules_get_a_90_day_review_that_ends_nothing(client, clock):
    install(client, clock)
    client.app.state.automation.policies.proven_key = lambda _via: True  # Forever needs L2 (D-028)
    pid = make(client, clock, forever=True, expires_at=None, lapse_unused_days=None).json()["id"]
    clock.advance(91 * 86400)
    svc = client.app.state.automation
    assert svc.policies.review_tick(clock.now) == [pid]
    assert svc.policies.review_tick(clock.now) == []  # once per period
    row = next(p for p in client.get("/v1/approval-policies", headers=OWNER).json() if p["id"] == pid)
    assert row["review_due"] is True and row["state"] == "active"
    assert restart(client, clock, "f0")["state"] == "succeeded"  # ignoring the reminder ends nothing
    assert client.post(f"/v1/approval-policies/{pid}/keep", headers=OWNER).json()["review_due"] is False
    assert any(e["event"] == "approval.policy.review_due" for e in audit(client))


def mint(client, name="agent:notes"):
    r = client.post("/v1/tokens", headers=OWNER, json={"name": "t", "principal": {"kind": "agent", "id": name}})
    assert r.status_code in (200, 201), r.text
    return r.json()


def covered(client, clock, who="agent:notes"):
    return client.app.state.automation.policies.evaluate(
        "app.restart", {"app_id": "whoami"}, {"id": who, "kind": "agent"}, clock.now, paused=False)


@pytest.mark.rules_may_fire
def test_rotating_the_agents_token_pauses_its_rules_until_confirmed(client, clock):
    tok = mint(client)
    pid = make(client, clock, requested_by=["agent:notes"]).json()["id"]
    assert covered(client, clock).outcome == "auto_approved"
    assert client.post(f"/v1/tokens/{tok['id']}/rotate", headers=OWNER, json={"grace_s": 0}).status_code == 201
    assert covered(client, clock).outcome == "needs_approval"
    row = client.get("/v1/approval-policies", headers=OWNER).json()[0]
    assert row["state"] == "paused" and row["paused_reason"] == "token_rotated"
    r = client.post(f"/v1/approval-policies/{pid}/confirm", headers=OWNER)
    assert r.status_code == 200 and r.json()["state"] == "active" and r.json()["paused_reason"] is None
    assert covered(client, clock).outcome == "auto_approved"
    paused = [e for e in audit(client) if e["event"] == "automation.policy.paused"]
    assert paused and paused[-1]["data"]["reason"] == "token_rotated"
    assert "automation.policy.confirmed" in {e["event"] for e in audit(client)}


@pytest.mark.rules_may_fire
def test_a_second_token_for_the_same_agent_pauses_its_rules(client, clock):
    mint(client)
    make(client, clock, requested_by=["agent:notes"])
    mint(client)
    row = client.get("/v1/approval-policies", headers=OWNER).json()[0]
    assert (row["state"], row["paused_reason"]) == ("paused", "token_reminted")


@pytest.mark.rules_may_fire
def test_an_agent_that_starts_reading_outside_text_has_its_rules_paused(client, clock):
    mint(client)
    client.put("/v1/agents/agent:notes/inputs", headers=OWNER, json={"external_inputs": [], "accept_injection_risk": []})
    pid = make(client, clock, requested_by=["agent:notes"]).json()["id"]
    r = client.put("/v1/agents/agent:notes/inputs", headers=OWNER, json={"external_inputs": ["web"], "accept_injection_risk": []})
    assert r.status_code == 200, r.text
    row = next(p for p in client.get("/v1/approval-policies", headers=OWNER).json() if p["id"] == pid)
    assert (row["state"], row["paused_reason"]) == ("paused", "became_exposed")


@pytest.mark.rules_may_fire
def test_a_revoked_token_pauses_and_confirm_covers_the_new_identity(client, clock):
    tok = mint(client)
    pid = make(client, clock, requested_by=["agent:notes"]).json()["id"]
    client.delete(f"/v1/tokens/{tok['id']}", headers=OWNER)
    mint(client)  # a new token under the same name is a new identity: the old rule does not cover it
    assert covered(client, clock).outcome == "needs_approval"
    assert client.get("/v1/approval-policies", headers=OWNER).json()[0]["paused_reason"] == "token_revoked"
    r = client.post(f"/v1/approval-policies/{pid}/confirm", headers=OWNER)
    assert r.status_code == 200
    assert covered(client, clock).outcome == "auto_approved"


@pytest.mark.rules_may_fire
def test_revoke_is_one_tap_without_a_passkey(client, clock):
    install(client, clock)
    a = make(client, clock).json()["id"]
    b = make(client, clock, types=["backup.run"]).json()["id"]
    r = client.post(f"/v1/approval-policies/{a}/revoke", headers=OWNER)
    assert r.status_code == 200 and r.json()["state"] == "revoked" and r.json()["revoked_by"]["id"] == "owner"
    assert restart(client, clock, "r0")["state"] == "awaiting_approval"
    assert client.post(f"/v1/approval-policies/{a}/revoke", headers=OWNER).status_code == 404
    assert client.post(f"/v1/approval-policies/{b}/revoke", headers=AGENT).status_code == 403
    r = client.post("/v1/approval-policies/revoke-all", headers=OWNER, json={"principal": "agent:hermes"})
    assert r.json()["revoked"] == [b]
    assert client.get("/v1/approval-policies", headers=OWNER).json() == []


# ---- on a claimed box: widening, Forever and removing a deny rule need a body-bound L2 step-up (D-028) ----


def with_l2(c, method: str, path: str, body: dict | None, bio):
    """Refused on the owner's token alone and on a fresh L1 sign-in; sent once more with an L2 grant for it."""
    r = c.request(method, path, json=body, headers=OWNER)
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required", r.text
    step = step_up_of(c.request(method, path, json=body, headers=csrf(c)))
    assert step["required_level"] == "L2", step
    return step, c.request(method, path, json=body, headers={**csrf(c), "OneMind-Step-Up": grant_from(c, bio, step)})


def test_widening_a_rule_making_it_forever_and_removing_a_deny_need_l2(household):  # noqa: F811
    c, _phone, bio = household
    pol = c.app.state.automation.policies
    rule = pol.create(Principal("owner", "person", "owner"), PolicyBody.model_validate({
        "allow": {"types": ["app.restart"], "requested_by": ["agent:hermes"]}, "limits": {"per_day": 5},
        "expires_at": iso(pol.clock() + timedelta(days=30))}))
    path = f"/v1/approval-policies/{rule['id']}"
    r = c.patch(path, json={"limits": {"per_day": 2}}, headers=csrf(c))  # narrowing: no step-up
    assert r.status_code == 200 and r.json()["revision"] == 2, r.text
    step, r = with_l2(c, "PATCH", path, {"limits": {"per_day": 9}}, bio)
    assert (step["op"], step["target"], r.status_code, r.json()["limits"]["per_day"]) == \
        ("approvals.policies.update", rule["id"], 200, 9)
    step, r = with_l2(c, "PATCH", path, {"forever": True, "lapse_unused_days": None}, bio)
    assert r.status_code == 200 and r.json()["forever"] is True, r.text  # the L2 grant is the proven key
    deny = c.post("/v1/approval-denies", json={"principal": "agent:hermes", "tier": "T3"}, headers=csrf(c)).json()
    step, r = with_l2(c, "DELETE", f"/v1/approval-denies/{deny['id']}", None, bio)
    assert step["op"] == "approvals.denies.delete" and r.status_code == 204, r.text
