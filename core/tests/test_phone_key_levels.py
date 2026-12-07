# SPDX-License-Identifier: Apache-2.0
"""#1706: a phone approval key acts at the level its verified Android Key Attestation recorded (D-028).

Before this every phone key counted as L1, whatever enrolment proved. Now an attested L2 key approves what a
row asks L2 for, an L3 key what asks L3, an unproven (L1) key still cannot, and a physical action is refused
for every phone key (D-027, D-029). Each test fails on the code before #1706 (the L2 and L3 approvals) or
guards the bar (L1 and physical)."""

from __future__ import annotations

from test_agent_l2_controls import household  # noqa: F401  (fixture)
from test_approve_remember import ask, box, options  # noqa: F401  (fixture and helpers)
from test_approve_remember_phone_key import phoned, prove  # noqa: F401  (fixture and helper)
from test_identity import audit_events, csrf
from test_identity_levels import box_code, lvc, root  # noqa: F401  (fixtures)

from onemind_core.identity.models import VerificationLevelRow


def raise_row(c, clock, action: dict, level: str) -> str:
    """The owner raised the row that decides this action (an audited L2 change in real use)."""
    row = c.app.state.identity.levels.for_action(action)[2]
    c.app.state.identity.repo.add(VerificationLevelRow(key=row, level=level, updated_at=clock.now,
                                                       updated_by="person:owner"))
    return row


def signed(c, aid: str, key_id: str, key) -> dict:
    opts = options(c, aid).json()
    return {"device_signature": {"key_id": key_id, "challenge": opts["challenge"],
                                 "signature": key.sign(opts["device_payload"])}, "plan_sha256": opts["plan_sha256"]}


def test_an_l2_attested_key_approves_an_l2_action_and_an_l1_key_still_cannot(phoned, clock, settings):  # noqa: F811
    c, key, key_id, _bio = phoned
    a = ask(c, clock, "l2a")
    raise_row(c, clock, a, "L2")
    # L1 (hardware-reported, unproven): refused before the challenge is spent.
    r = c.post(f"/v1/actions/{a['id']}/approve", json=signed(c, a["id"], key_id, key), headers=csrf(c))
    assert r.status_code == 401 and "proven key (L2)" in r.json()["message"], r.text
    prove(c, key_id, "L2")
    r = c.post(f"/v1/actions/{a['id']}/approve", json=signed(c, a["id"], key_id, key), headers=csrf(c))
    assert r.status_code == 200, r.text
    ok = [e for e in audit_events(settings) if e["event"] == "auth.step_up.succeeded"
          and e["data"]["payload"].get("action_id") == a["id"]]
    assert ok[-1]["data"]["payload"]["level"] == "L2" and ok[-1]["data"]["payload"]["approval"] == "device_key"


def test_an_l3_row_needs_an_l3_key(phoned, clock):  # noqa: F811
    c, key, key_id, _bio = phoned
    a = ask(c, clock, "l3a")
    raise_row(c, clock, a, "L3")
    prove(c, key_id, "L2")
    # No key of this owner meets L3: approve-options says so before any challenge exists.
    r = options(c, a["id"])
    assert r.status_code == 409 and r.json()["reason"] == "verification_level_unmet", r.text
    prove(c, key_id, "L3")
    r = c.post(f"/v1/actions/{a['id']}/approve", json=signed(c, a["id"], key_id, key), headers=csrf(c))
    assert r.status_code == 200, r.text


def test_a_physical_action_is_refused_for_every_phone_key(phoned, clock, monkeypatch):  # noqa: F811
    c, key, key_id, _bio = phoned
    prove(c, key_id, "L3")
    a = ask(c, clock, "ph1")
    monkeypatch.setattr(c.app.state.identity.gw.actions, "is_physical", lambda t: True)
    r = c.post(f"/v1/actions/{a['id']}/approve", json=signed(c, a["id"], key_id, key), headers=csrf(c))
    assert r.status_code == 401 and "physical" in r.json()["message"], r.text


def test_a_revoked_chain_drops_an_l2_key_to_l1_at_its_next_approval(phoned, clock):  # noqa: F811
    c, key, key_id, _bio = phoned
    a = ask(c, clock, "rv1")
    raise_row(c, clock, a, "L2")
    prove(c, key_id, "L2")
    c.app.state.identity._ak_revoked = frozenset({"1"})  # the leaf's serial, on a newer snapshot
    r = c.post(f"/v1/actions/{a['id']}/approve", json=signed(c, a["id"], key_id, key), headers=csrf(c))
    assert r.status_code == 401 and "proven key (L2)" in r.json()["message"], r.text


def test_attested_keys_count_at_their_acting_level_for_approve_options(phoned, clock):  # noqa: F811
    """approve-options refuses an L2 approval up front when no key meets L2; an attested phone key now counts there."""
    c, key, key_id, _bio = phoned
    a = ask(c, clock, "op1")
    raise_row(c, clock, a, "L2")
    svc = c.app.state.identity
    prove(c, key_id, "L2")
    owner_ids = svc.active_owner_ids()
    assert svc._approver_keys_meeting(owner_ids, 2) and not svc._approver_keys_meeting(owner_ids, 3)
    assert svc._best_approver_level(owner_ids) == 2


def test_only_an_l3_key_approves_a_destructive_request_without_the_f2_switch(phoned, clock):  # noqa: F811
    """D-028: "the phone key may approve destructive or reboot actions only as an L3 key, never physical ones"."""
    from datetime import timedelta

    from onemind_core.actions import FeatureAction
    from onemind_core.auth import Principal
    from onemind_core.executors import ExecResult

    c, key, key_id, _bio = phoned
    svc = c.app.state.actions
    svc.register_type("test.disk.wipe", FeatureAction(
        risk="destructive", run=lambda a, finish: finish(ExecResult("succeeded", "ok")), requesters=frozenset({"person"})))
    wipe, _ = svc.request_feature(Principal(id="person:owner", kind="person", role="owner"), "test.disk.wipe",
                                  {"disk": "sdb"}, idempotency_key="w3", expires_at=clock.now + timedelta(minutes=10))
    prove(c, key_id, "L2")
    r = c.post(f"/v1/actions/{wipe['id']}/approve", json=signed(c, wipe["id"], key_id, key), headers=csrf(c))
    assert r.status_code == 401 and "destructive" in r.json()["message"], r.text
    prove(c, key_id, "L3")
    r = c.post(f"/v1/actions/{wipe['id']}/approve", json=signed(c, wipe["id"], key_id, key), headers=csrf(c))
    assert r.status_code == 200, r.text
