# SPDX-License-Identifier: Apache-2.0
"""G-03 (rv4 review): an owner's approval is bound to the plan they read, by default.

POST /v1/actions/{id}/approve refuses an action that has a plan fingerprint unless the body names
that plan_sha256 (409 plan_unchecked; a different one is 409 plan_changed), for lifecycle, feature and
handled types alike. The only opt-out is a client that names itself in OneMind-Legacy-Client; its
approval is recorded with plan_unchecked and the client's name. OneMind-API-Version: 1 always binds.
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import pytest
from pydantic import BaseModel

from conftest import OWNER, action_body
from onemind_core.actions import FeatureAction
from onemind_core.automation import registry
from onemind_core.executors import ExecResult
from onemind_core.routers.actions import LEGACY_CLIENT_HEADER

CURRENT = {"Authorization": OWNER["Authorization"]}  # the owner, as a client that names no legacy
WRONG = {"plan_sha256": "sha256:" + "0" * 64}


def approved_line(settings, action_id: str) -> dict:
    lines = [json.loads(x) for x in Path(settings.audit_path).read_text().splitlines()]
    return next(x for x in lines if x["event"] == "action.approved" and x.get("action_id") == action_id)


def approve(client, action_id: str, headers=CURRENT, **body):
    return client.post(f"/v1/actions/{action_id}/approve", headers=headers, json=body or None)


def state(client, action_id: str) -> str:
    return client.get(f"/v1/actions/{action_id}", headers=OWNER).json()["state"]


def assert_refused(r, reason: str) -> None:
    assert r.status_code == 409 and r.json()["reason"] == reason, r.text


def test_a_lifecycle_approval_binds_to_the_plan_by_default(client, clock, settings):
    a = client.post("/v1/actions", json=action_body(clock), headers=OWNER).json()
    assert a["plan_sha256"]
    assert_refused(approve(client, a["id"]), "plan_unchecked")
    assert_refused(approve(client, a["id"], **WRONG), "plan_changed")
    assert state(client, a["id"]) == "awaiting_approval"
    ok = approve(client, a["id"], plan_sha256=a["plan_sha256"])
    assert ok.status_code == 200, ok.text
    assert "plan_unchecked" not in approved_line(settings, a["id"])["data"]


@pytest.mark.parametrize("name", ["", "has space", "x" * 65, "-leading", "ok\u00e9"])
def test_a_missing_or_malformed_legacy_name_still_binds(client, clock, name):
    a = client.post("/v1/actions", json=action_body(clock), headers=OWNER).json()
    r = approve(client, a["id"], headers={**CURRENT, LEGACY_CLIENT_HEADER: name.encode("utf-8")})
    assert_refused(r, "plan_unchecked")


def test_only_a_named_legacy_client_approves_unbound_and_the_audit_names_it(client, clock, settings):
    a = client.post("/v1/actions", json=action_body(clock), headers=OWNER).json()
    legacy = {**CURRENT, LEGACY_CLIENT_HEADER: "onemind-cli/0.2"}
    # A client that promises the §12.1 version always binds, whatever else it sends.
    assert_refused(approve(client, a["id"], headers={**legacy, "OneMind-API-Version": "1"}), "plan_unchecked")
    assert_refused(approve(client, a["id"], headers=legacy, **WRONG), "plan_changed")  # a named plan is checked
    ok = approve(client, a["id"], headers=legacy)
    assert ok.status_code == 200, ok.text
    data = approved_line(settings, a["id"])["data"]
    assert data["plan_unchecked"] is True and data["legacy_client"] == "onemind-cli/0.2"


def test_a_self_chosen_legacy_name_does_not_opt_out_and_a_real_one_logs(client, clock, caplog):
    a = client.post("/v1/actions", json=action_body(clock), headers=OWNER).json()
    caplog.set_level("WARNING", logger="onemind.actions")
    assert_refused(approve(client, a["id"], headers={**CURRENT, LEGACY_CLIENT_HEADER: "my-own-script/1"}), "plan_unchecked")
    assert "unknown legacy client" in caplog.text
    caplog.clear()
    assert approve(client, a["id"], headers={**CURRENT, LEGACY_CLIENT_HEADER: "ONEMIND-CLI/0.2"}).status_code == 200
    assert "legacy client 'ONEMIND-CLI/0.2'" in caplog.text


class PokeParams(BaseModel):
    app_id: str


def test_a_feature_approval_binds_to_the_plan_by_default(client, clock, settings):
    ran = []
    client.app.state.actions.register_type("demo.poke", FeatureAction(
        risk="write", run=lambda a, finish: (ran.append(a.id), finish(ExecResult("succeeded", "poked"))),
        params_model=PokeParams, plan_for=lambda params: {"summary": f"poke {params['app_id']}"}))
    r = client.post("/v1/actions", headers=OWNER, json={
        "type": "demo.poke", "params": {"app_id": "whoami"}, "idempotency_key": "poke-1",
        "expires_at": (clock.now + timedelta(minutes=5)).isoformat().replace("+00:00", "Z")})
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["plan_sha256"]
    assert_refused(approve(client, a["id"]), "plan_unchecked")
    assert_refused(approve(client, a["id"], **WRONG), "plan_changed")
    assert ran == [] and state(client, a["id"]) == "awaiting_approval"
    ok = approve(client, a["id"], plan_sha256=a["plan_sha256"])
    assert ok.status_code == 200 and ok.json()["state"] == "succeeded", ok.text
    assert ran == [a["id"]]

    legacy = client.post("/v1/actions", headers=OWNER, json={
        "type": "demo.poke", "params": {"app_id": "whoami"}, "idempotency_key": "poke-2",
        "expires_at": (clock.now + timedelta(minutes=5)).isoformat().replace("+00:00", "Z")}).json()
    ok = approve(client, legacy["id"], headers={**CURRENT, LEGACY_CLIENT_HEADER: "onemind-mobile/0.1"})
    assert ok.status_code == 200, ok.text
    data = approved_line(settings, legacy["id"])["data"]
    assert data["plan_unchecked"] is True and data["legacy_client"] == "onemind-mobile/0.1"


def test_a_feature_action_without_a_plan_has_nothing_to_bind(client, clock):
    client.app.state.actions.register_type("demo.wipe", FeatureAction(
        risk="destructive", run=lambda a, finish: finish(ExecResult("succeeded", "wiped")), params_model=PokeParams))
    a = client.post("/v1/actions", headers=OWNER, json={
        "type": "demo.wipe", "params": {"app_id": "whoami"}, "idempotency_key": "wipe-1",
        "expires_at": (clock.now + timedelta(minutes=5)).isoformat().replace("+00:00", "Z")}).json()
    assert a["plan_sha256"] is None
    ok = approve(client, a["id"])
    assert ok.status_code == 200 and ok.json()["state"] == "succeeded", ok.text


class Handler:
    def __init__(self):
        self.dispatched = []

    def recheck(self, action):
        return None

    def dispatch(self, action):
        self.dispatched.append(action.id)
        return ExecResult("succeeded", "done")


def test_a_handled_approval_checks_the_plan_too(client, clock, monkeypatch):
    svc, handler = client.app.state.actions, Handler()
    svc.register_handler("demo.handled", handler)
    monkeypatch.setattr(registry, "policy_may_cover", lambda *a, **k: None)  # a rule could cover it: it gets a plan
    # gateway permissions PR 8: a request with no known risk class is refused before it is filed, so the demo
    # type gets one (a write), as every real handler type has in registry.TYPES
    monkeypatch.setitem(registry.TYPES, "demo.handled", registry.TypeInfo("write", False))
    a = svc.file("demo.handled", {"n": 1}, {"id": "owner", "kind": "person"},
                 expires_at=clock.now + timedelta(minutes=5), idempotency_key="handled-1")
    monkeypatch.undo()
    assert a.plan_sha256 and a.state == "awaiting_approval"
    assert_refused(approve(client, a.id), "plan_unchecked")
    assert_refused(approve(client, a.id, **WRONG), "plan_changed")
    assert handler.dispatched == []
    ok = approve(client, a.id, plan_sha256=a.plan_sha256)
    assert ok.status_code == 200 and ok.json()["state"] == "succeeded", ok.text
    assert handler.dispatched == [a.id]
