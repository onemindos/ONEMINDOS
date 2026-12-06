# SPDX-License-Identifier: Apache-2.0
"""D-045 (founder, 2026-12-06): "Password only for approvals for now". An owner who set up the box with a
username and password only (passkeys and the authenticator are optional, D-034) approves the action tiers an
L1 passkey approves by default (T0, T1, T2 such as app.install, T4 such as a time zone or a restart) by typing
the account password again, once per approval, at home. Everything that needs L2 or more stays refused.
Authenticator follow-up: #1735."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from conftest import action_body
from onemind_core.identity.crypto import totp_code
from test_identity import PASSWORD, LOCAL_PEER, audit_events, csrf, setup_bearer_owner, setup_owner
from test_identity_levels import _enable_totp, file_action, plan_of, root  # noqa: F401 (pytest fixtures)
from test_identity_levels import lvc as levels_client  # noqa: F401 (pytest fixture)


@pytest.fixture
def lvc(levels_client):  # noqa: F811
    """D-045 as written, with D-046's password_bootstrap policy switched off (the setting that ends it later)."""
    from dataclasses import replace

    ident = levels_client.app.state.identity
    ident.cfg = replace(ident.cfg, password_bootstrap=False)
    return levels_client


def verification(r) -> dict:
    """The approval_verification detail a 401 or 409 carries."""
    return next(d["approval_verification"] for d in r.json().get("details") or [] if "approval_verification" in d)


def password_approve(c: TestClient, aid: str, password: str = PASSWORD, headers: dict | None = None):
    h = headers if headers is not None else csrf(c)
    opts = c.post(f"/v1/actions/{aid}/approve-options", json={"method": "password"}, headers=h)
    if opts.status_code != 200:
        return opts
    assert opts.json()["password_available"] is True, opts.text
    body = {"password": {"challenge": opts.json()["challenge"], "password": password},
            "plan_sha256": opts.json()["plan_sha256"]}
    return c.post(f"/v1/actions/{aid}/approve", json=body, headers=h)


def test_password_only_owner_is_told_the_password_works_for_an_install(lvc, clock):
    """The live bug: the plain approve tap is a 401, and before D-045 nothing told the client a password would do."""
    setup_owner(lvc)
    aid = file_action(lvc, clock, "app.install", {"app_id": "uptime-kuma"}, "pw-install-401")
    r = lvc.post(f"/v1/actions/{aid}/approve", json=plan_of(lvc, aid), headers=csrf(lvc))
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required", r.text
    assert verification(r)["password_available"] is True
    assert lvc.get(f"/v1/actions/{aid}").json()["state"] == "awaiting_approval"


def test_password_only_owner_approves_an_install_with_the_password(lvc, clock, settings):
    setup_owner(lvc)
    aid = file_action(lvc, clock, "app.install", {"app_id": "uptime-kuma"}, "pw-install")
    r = password_approve(lvc, aid)
    assert r.status_code == 200, r.text
    assert lvc.get(f"/v1/actions/{aid}").json()["state"] != "awaiting_approval"
    ok = [e for e in audit_events(settings) if e["event"] == "auth.step_up.succeeded"]
    assert ok and ok[-1]["data"]["payload"]["approval"] == "password", ok
    assert ok[-1]["data"]["payload"]["level"] == "L1"


def test_a_restart_tier_change_is_approved_with_the_password(lvc, clock):
    """T4 (a time zone, a restart: "actuate" but not physical) is L1 by default, so the password covers it."""
    from onemind_core.actions import FeatureAction
    from onemind_core.executors import ExecResult

    lvc.app.state.gateway.actions.register_type("test.actuate", FeatureAction(
        "actuate", lambda a, finish: finish(ExecResult("succeeded", "done")), frozenset({"person"}),
        params_model=lvc.app.state.gateway.actions.feature_types["test.wipe"].params_model))
    setup_owner(lvc)
    aid = file_action(lvc, clock, "test.actuate", {"target": "clock"}, "pw-actuate")
    assert password_approve(lvc, aid).status_code == 200


def test_the_phone_password_session_approves_with_the_password(lvc, clock):
    """The phone signs in with a password over its bearer session (#1727) and approves the same way."""
    headers = setup_bearer_owner(lvc)
    r = lvc.post("/v1/actions", json=action_body(clock, app_id="whoami", key="pw-phone"), headers=headers)
    assert r.status_code in (201, 202), r.text
    assert password_approve(lvc, r.json()["id"], headers=headers).status_code == 200


def test_a_wrong_password_is_refused_and_audited(lvc, clock, settings):
    setup_owner(lvc)
    aid = file_action(lvc, clock, "app.install", {"app_id": "uptime-kuma"}, "pw-wrong")
    r = password_approve(lvc, aid, password="not the password at all")
    assert r.status_code == 401 and r.json()["reason"] == "bad_credentials", r.text
    assert lvc.get(f"/v1/actions/{aid}").json()["state"] == "awaiting_approval"
    failed = [e for e in audit_events(settings) if e["event"] == "auth.step_up.failed"]
    assert failed and failed[-1]["data"]["payload"]["approval"] == "password", failed
    assert PASSWORD not in "".join(str(e) for e in audit_events(settings))


def test_wrong_passwords_lock_approvals_like_sign_in(lvc, clock):
    setup_owner(lvc)
    aid = file_action(lvc, clock, "app.install", {"app_id": "uptime-kuma"}, "pw-lockout")
    limit = lvc.app.state.identity.cfg.login_failures_per_min
    for _ in range(limit):
        assert password_approve(lvc, aid, password="wrong wrong wrong").status_code == 401
    r = password_approve(lvc, aid)
    assert r.status_code == 429 and r.json()["reason"] == "too_many_failures", r.text
    # Shared with sign-in: the same lockout holds there.
    r = TestClient(lvc.app, client=LOCAL_PEER).post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD})
    assert r.status_code == 429, r.text
    assert lvc.get(f"/v1/actions/{aid}").json()["state"] == "awaiting_approval"


@pytest.mark.parametrize("type_, params", [
    ("test.wipe", {"target": "photos"}),  # destructive (T3): L2
    ("verification.requirement.set", {"key": "tier.T3", "level": "L1"}),  # changing the table: L2
])
def test_l2_types_stay_refused_with_a_plain_message(lvc, clock, type_, params):
    setup_owner(lvc)
    aid = file_action(lvc, clock, type_, params, f"pw-{type_}")
    r = lvc.post(f"/v1/actions/{aid}/approve-options", json={"method": "password"}, headers=csrf(lvc))
    assert r.status_code == 409 and r.json()["reason"] == "password_approval_refused", r.text
    assert "L2" in r.json()["message"]
    assert verification(r)["password_available"] is False
    assert lvc.get(f"/v1/actions/{aid}").json()["state"] == "awaiting_approval"


def test_a_challenge_for_an_install_cannot_approve_a_destructive_action(lvc, clock):
    """The proof is bound to its action: an install's password challenge never approves something else."""
    setup_owner(lvc)
    install = file_action(lvc, clock, "app.install", {"app_id": "uptime-kuma"}, "pw-bound")
    wipe = file_action(lvc, clock, "test.wipe", {"target": "photos"}, "pw-bound-wipe")
    opts = lvc.post(f"/v1/actions/{install}/approve-options", json={"method": "password"}, headers=csrf(lvc)).json()
    r = lvc.post(f"/v1/actions/{wipe}/approve", json={"password": {"challenge": opts["challenge"], "password": PASSWORD}},
                 headers=csrf(lvc))
    assert r.status_code in (401, 409), r.text
    assert lvc.get(f"/v1/actions/{wipe}").json()["state"] == "awaiting_approval"


def test_an_account_with_an_authenticator_uses_it_not_the_password_alone(lvc, clock):
    setup_owner(lvc)
    secret = _enable_totp(lvc, clock)
    r = lvc.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD,
                                        "totp": totp_code(secret, int(clock.now.timestamp() // 30))})
    assert r.status_code == 200, r.text
    clock.advance(lvc.app.state.identity.cfg.step_up_s + 1)
    aid = file_action(lvc, clock, "app.install", {"app_id": "uptime-kuma"}, "pw-has-totp")
    r = lvc.post(f"/v1/actions/{aid}/approve-options", json={"method": "password"}, headers=csrf(lvc))
    assert r.status_code == 409 and r.json()["reason"] == "password_approval_refused", r.text


def test_approve_and_remember_still_needs_a_passkey(lvc, clock):
    setup_owner(lvc)
    aid = file_action(lvc, clock, "app.install", {"app_id": "uptime-kuma"}, "pw-remember")
    r = lvc.post(f"/v1/actions/{aid}/approve-options", json={"method": "password", "remember": {}}, headers=csrf(lvc))
    assert r.status_code == 422 and r.json()["reason"] == "remember_refused", r.text


def test_access_widening_types_are_never_password_approvable():
    """Key changes, reach and access grants keep needing a passkey or an authenticator (listed for the founder)."""
    from onemind_core.identity import levels as lv
    from onemind_core.permissions.floor import GRANTS_ACCESS

    assert {"system.factory_reset", "ssh.key.add", "ssh.toggle", "mesh.device.add", "mesh.settings.set",
            "exposure.public", "firewall.allow", "network.configure"} | GRANTS_ACCESS <= lv.PASSWORD_NEVER_TYPES
    assert "app.install" not in lv.PASSWORD_NEVER_TYPES and "system.set_timezone" not in lv.PASSWORD_NEVER_TYPES
