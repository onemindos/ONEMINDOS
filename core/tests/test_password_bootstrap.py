# SPDX-License-Identifier: Apache-2.0
"""D-046 (founder, 2026-12-06): "all of them on password for now; we need to access the full feature set; later we can
add the security, but keep this structure". Policy password_bootstrap: while an owner account has no stronger factor
(no passkey, no authenticator, no phone approval key), the owner's password, typed again for one approval or one
owner change at home, meets every verification level. The D-028 level table is unchanged and applies again to the
account as soon as it enrols a factor. The policy can be switched off (IdentitySettings.password_bootstrap)."""

from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from conftest import AGENT, OWNER, action_body
from onemind_core.ca import MESH_NETS
from onemind_core.identity.crypto import totp_code
from test_identity import PASSWORD, SoftAuthenticator, audit_events, csrf, setup_owner, setup_owner_without_kit
from test_identity_levels import _enable_totp, add_key, file_action, lvc, root  # noqa: F401 (pytest fixtures)
from test_password_approvals import password_approve, verification
from test_ssh_access import Box, ed25519
from test_system_controls import Host


def payloads(settings, event: str) -> list[dict]:
    return [e["data"]["payload"] for e in audit_events(settings) if e["event"] == event]


def test_factory_reset_is_approved_with_the_password(lvc, settings):
    host = lvc.app.state.system.executor = Host()
    setup_owner(lvc)
    r = lvc.post("/v1/system/actions", json={"type": "system.factory_reset", "confirm": "factory reset"}, headers=csrf(lvc))
    assert r.status_code == 202, r.text
    assert password_approve(lvc, r.json()["id"]).status_code == 200
    assert host.ran == ["system.factory_reset"]
    ok = payloads(settings, "auth.step_up.succeeded")[-1]
    assert ok["factor"] == "password" and ok["policy"] == "password_bootstrap" and ok["required_level"] == "L2", ok


def test_an_ssh_key_is_approved_with_the_password(lvc):
    box = lvc.app.state.ssh.host = Box()
    setup_owner(lvc)
    r = lvc.post("/v1/ssh/keys", json={"public_key": ed25519()}, headers=csrf(lvc))
    assert r.status_code == 202, r.text
    assert password_approve(lvc, r.json()["id"]).status_code == 200
    assert box.keys


@pytest.mark.parametrize("type_, params", [
    ("data.grant", {"data_class": "private", "read": True, "expires_in_days": 7,
                    "grantee": {"kind": "agent", "id": "hermes"}}),  # the hard floor's "grants access" list
    ("test.wipe", {"target": "photos"}),  # destructive (T3, L2), standing in for a restore over live data
    ("verification.requirement.set", {"key": "tier.T3", "level": "L1"}),  # the verification table (L2)
])
def test_higher_levels_are_approved_with_the_password(lvc, clock, settings, type_, params):
    setup_owner(lvc)
    r = lvc.post("/v1/actions", json={**action_body(clock, type_=type_, key=f"boot-{type_}"), "params": params},
                 headers=csrf(lvc))
    assert r.status_code in (201, 202), r.text
    aid = r.json()["id"]
    bare = lvc.post(f"/v1/actions/{aid}/approve", json={"plan_sha256": r.json().get("plan_sha256")}, headers=csrf(lvc))
    assert bare.status_code in (401, 409) and verification(bare)["password_available"] is True, bare.text
    assert password_approve(lvc, aid).status_code == 200
    ok = payloads(settings, "auth.step_up.succeeded")[-1]
    assert ok["policy"] == "password_bootstrap" and ok["action_id"] == aid


@pytest.mark.rules_may_fire
def test_approve_and_remember_works_with_the_password(lvc, clock):
    setup_owner(lvc)
    inst = lvc.post("/v1/actions", json=action_body(clock, "whoami", key="inst"), headers=csrf(lvc)).json()
    assert password_approve(lvc, inst["id"]).status_code == 200
    a = lvc.post("/v1/actions", json=action_body(clock, "whoami", "app.restart", key="r0"), headers=AGENT).json()
    assert a["state"] == "awaiting_approval"
    opts = lvc.post(f"/v1/actions/{a['id']}/approve-options", json={"method": "password", "remember": {}}, headers=csrf(lvc))
    assert opts.status_code == 200, opts.text
    rule = opts.json()["remember"]["rule"]
    r = lvc.post(f"/v1/actions/{a['id']}/approve", headers=csrf(lvc), json={
        "password": {"challenge": opts.json()["challenge"], "password": PASSWORD},
        "plan_sha256": opts.json()["plan_sha256"], "remember": {"rule": rule}})
    assert r.status_code == 200 and r.json().get("remembered_policy"), r.text
    again = lvc.post("/v1/actions", json=action_body(clock, "whoami", "app.restart", key="r1"), headers=AGENT).json()
    assert again["state"] == "succeeded", again  # the rule now covers the next request like it


def test_an_owner_change_at_l2_is_confirmed_with_the_password(lvc):
    """Owner routes too (users.create is admin.high_risk, L2): a password step-up grant for that exact change."""
    setup_owner(lvc)
    body = {"display_name": "Barb", "role": "adult"}
    r = lvc.post("/v1/users", json=body, headers=csrf(lvc))
    assert r.status_code == 401, r.text
    step = next(d["step_up"] for d in r.json()["details"] if "step_up" in d)
    assert step["password_available"] is True
    opts = lvc.post("/v1/auth/step-up/options", json={"op": step["op"], "target": step["target"], "body": step["body"],
                                                      "method": "password"}, headers=csrf(lvc))
    assert opts.status_code == 200 and not opts.json()["box_code_required"], opts.text
    g = lvc.post("/v1/auth/step-up", json={"password": {"challenge": opts.json()["challenge"], "password": PASSWORD}},
                 headers=csrf(lvc))
    assert g.status_code == 200, g.text
    headers = {**csrf(lvc), "OneMind-Step-Up": g.json()["step_up"]}
    assert lvc.post("/v1/users", json=body, headers=headers).status_code == 201
    assert lvc.post("/v1/users", json=body, headers=headers).status_code == 401  # single use


def test_enrolling_a_passkey_ends_the_policy_for_that_account(lvc, clock):
    setup_owner(lvc)
    assert lvc.get("/v1/me").json()["step_up"]["policy"] == "password_bootstrap"
    add_key(lvc, SoftAuthenticator(), "phone")
    assert lvc.get("/v1/me").json()["step_up"]["policy"] == "levels"
    aid = file_action(lvc, clock, "test.wipe", {"target": "photos"}, "boot-after-key")
    r = lvc.post(f"/v1/actions/{aid}/approve-options", json={"method": "password"}, headers=csrf(lvc))
    assert r.status_code == 409 and r.json()["reason"] == "password_approval_refused", r.text
    assert lvc.get(f"/v1/actions/{aid}").json()["state"] == "awaiting_approval"


def test_enrolling_an_authenticator_ends_the_policy_for_that_account(lvc, clock):
    setup_owner(lvc)
    secret = _enable_totp(lvc, clock)
    assert lvc.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD,
                                           "totp": totp_code(secret, int(clock.now.timestamp() // 30))}).status_code == 200
    aid = file_action(lvc, clock, "test.wipe", {"target": "photos"}, "boot-after-totp")
    r = lvc.post(f"/v1/actions/{aid}/approve-options", json={"method": "password"}, headers=csrf(lvc))
    assert r.status_code == 409 and r.json()["reason"] == "password_approval_refused", r.text


def test_tokens_agents_and_outside_paths_never_approve_with_the_password(lvc, clock):
    setup_owner(lvc)
    aid = file_action(lvc, clock, "test.wipe", {"target": "photos"}, "boot-token")
    opts = lvc.post(f"/v1/actions/{aid}/approve-options", json={"method": "password"}, headers=csrf(lvc)).json()
    proof = {"password": {"challenge": opts["challenge"], "password": PASSWORD}}
    # a static owner token: no person's session; an agent: never an approver
    assert TestClient(lvc.app).post(f"/v1/actions/{aid}/approve", json=proof, headers=OWNER).status_code in (401, 403, 409)
    assert TestClient(lvc.app).post(f"/v1/actions/{aid}/approve", json=proof, headers=AGENT).status_code == 403
    r = TestClient(lvc.app).post(f"/v1/actions/{aid}/approve-options", json={"method": "password"}, headers=OWNER)
    assert r.status_code == 409 and r.json()["reason"] == "password_approval_refused", r.text
    # from the mesh (away from home) a password session does not even exist (D-034), so the cookie is refused
    remote = TestClient(lvc.app, client=(str(MESH_NETS[0].network_address + 1), 50000), cookies=lvc.cookies)
    assert remote.post(f"/v1/actions/{aid}/approve", json=proof, headers=csrf(lvc)).status_code == 401
    assert lvc.get(f"/v1/actions/{aid}").json()["state"] == "awaiting_approval"


def test_policy_off_restores_the_l1_only_rule(lvc, clock):
    ident = lvc.app.state.identity
    ident.cfg = replace(ident.cfg, password_bootstrap=False)
    setup_owner(lvc)
    assert lvc.get("/v1/me").json()["step_up"]["policy"] == "levels"
    aid = file_action(lvc, clock, "test.wipe", {"target": "photos"}, "boot-off")
    r = lvc.post(f"/v1/actions/{aid}/approve-options", json={"method": "password"}, headers=csrf(lvc))
    assert r.status_code == 409 and r.json()["reason"] == "password_approval_refused", r.text
    ok = file_action(lvc, clock, "app.install", {"app_id": "uptime-kuma"}, "boot-off-install")
    assert password_approve(lvc, ok).status_code == 200


def _password_step_up(c: TestClient, r) -> dict:
    """Answer a 401 step_up_required with the password (D-046) and return headers carrying the grant."""
    assert r.status_code == 401, r.text
    step = next(d["step_up"] for d in r.json()["details"] if "step_up" in d)
    assert step["password_available"] is True, step
    opts = c.post("/v1/auth/step-up/options", json={"op": step["op"], "target": step["target"], "body": step["body"],
                                                    "method": "password"}, headers=csrf(c))
    assert opts.status_code == 200, opts.text
    g = c.post("/v1/auth/step-up", json={"password": {"challenge": opts.json()["challenge"], "password": PASSWORD}},
               headers=csrf(c))
    assert g.status_code == 200, g.text
    return {**csrf(c), "OneMind-Step-Up": g.json()["step_up"]}


@pytest.mark.rules_may_fire
def test_settings_ai_key_and_rule_work_with_the_password(lvc):
    """Train alpha-4: Settings > AI (#1757) under D-046. A password-only owner approves the key change (ai.settings.set)
    and turns on the built-in AI's start-apps rule (a proven-key loosening) by typing the password again; once the
    account has a passkey the password no longer does."""
    from onemind_core.appsecrets.crypto import seal_values
    from onemind_core.legacy.aikey import NAMESPACE
    from test_ai_settings import AI, KEY

    setup_owner(lvc)
    public = lvc.get("/v1/secrets/public-key", headers=csrf(lvc)).json()
    body = {"provider": "anthropic", "expected_version": lvc.get(AI, headers=csrf(lvc)).json()["version"], "key": "set",
            "sealed": seal_values(public, f"{NAMESPACE}/anthropic", {"provider": {"api_key": KEY}}),
            "model": "claude-opus-5-5", "chat_enabled": True}
    filed = lvc.post(AI + "/settings", json=body, headers={**csrf(lvc), "Idempotency-Key": "pw-ai-key"})
    assert filed.status_code == 202, filed.text
    ok = password_approve(lvc, filed.json()["id"])
    assert ok.status_code == 200 and ok.json()["state"] == "succeeded", ok.text
    view = lvc.get(AI, headers=csrf(lvc)).json()
    assert view["key_set"] is True and view["key_last4"] == KEY[-4:]

    rule = {"app_start": True}
    r = lvc.put(AI + "/rules", json=rule, headers={**csrf(lvc), "Idempotency-Key": "pw-ai-rule"})
    on = lvc.put(AI + "/rules", json=rule, headers={**_password_step_up(lvc, r), "Idempotency-Key": "pw-ai-rule"})
    assert on.status_code == 200 and on.json()["on"] is True and on.json()["mode"] == "auto", on.text
    off = lvc.put(AI + "/rules", json={"app_start": False}, headers={**csrf(lvc), "Idempotency-Key": "pw-ai-off"})
    assert off.status_code == 200 and off.json()["on"] is False, off.text

    add_key(lvc, SoftAuthenticator(), "phone")  # a stronger factor ends the policy for this account
    r = lvc.put(AI + "/rules", json=rule, headers={**csrf(lvc), "Idempotency-Key": "pw-ai-rule-2"})
    assert r.status_code == 401, r.text
    step = next(d["step_up"] for d in r.json()["details"] if "step_up" in d)
    assert not step.get("password_available"), step
    opts = lvc.post("/v1/auth/step-up/options", json={"op": step["op"], "target": step["target"], "body": step["body"],
                                                      "method": "password"}, headers=csrf(lvc))
    assert opts.status_code == 409 and opts.json()["reason"] == "password_step_up_refused", opts.text



def test_the_rescue_terminal_opens_with_the_password(lvc, settings):
    """Train alpha-4 (#35, SEC-TERM-01): the Terminal is the rescue console's, which needs a fresh proof per session.
    Under D-046 a password-only owner gives it by typing the account password again, through the console on the box;
    once the account has a passkey the password no longer does, and the passkey is asked for again."""
    setup_owner_without_kit(lvc)  # the password path is the subject; setup's printed kit would add a kit method
    box = TestClient(lvc.app, client=("127.0.0.1", 40000))  # the rescue console connects from loopback
    opts = lvc.post("/v1/auth/rescue/options", headers=OWNER)
    assert opts.status_code == 200 and opts.json() == {"methods": ["password"], "kit": False}, opts.text
    body = {"username": "zeus", "password": PASSWORD}
    away = lvc.post("/v1/auth/rescue/password", headers=OWNER, json=body)
    assert (away.status_code, away.json()["reason"]) == (403, "not_from_console"), away.text
    assert box.post("/v1/auth/rescue/password", headers=AGENT, json=body).status_code == 403
    wrong = box.post("/v1/auth/rescue/password", headers=OWNER, json={**body, "password": "not it"})
    assert (wrong.status_code, wrong.json()["reason"]) == (401, "bad_credentials"), wrong.text
    nobody = box.post("/v1/auth/rescue/password", headers=OWNER, json={**body, "username": "mallory"})
    assert (nobody.status_code, nobody.json()["reason"]) == (401, "bad_credentials"), nobody.text
    ok = box.post("/v1/auth/rescue/password", headers=OWNER, json=body)
    assert ok.status_code == 200 and ok.headers["cache-control"] == "no-store", ok.text
    assert ok.json()["credential_id"].startswith("password:") and PASSWORD not in ok.text
    done = payloads(settings, "auth.step_up.succeeded")[-1]
    assert done["attempted"] == "rescue session" and done["factor"] == "password" and done["policy"] == "password_bootstrap"

    add_key(lvc, SoftAuthenticator(), "phone")  # a stronger factor ends the policy for this account
    again = box.post("/v1/auth/rescue/password", headers=OWNER, json=body)
    assert (again.status_code, again.json()["reason"]) == (409, "password_step_up_refused"), again.text
    assert lvc.post("/v1/auth/rescue/options", headers=OWNER).json()["methods"] == ["passkey"]
