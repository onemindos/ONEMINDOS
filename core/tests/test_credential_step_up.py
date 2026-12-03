# SPDX-License-Identifier: Apache-2.0
"""#1281 (D-028): changing your own sign-in needs the gateway's step-up once the box has passkeys.

POST /v1/auth/password, /v1/auth/totp/setup, /v1/auth/totp/confirm and /v1/auth/totp/disable answer 401
step_up_required (naming the step-up, so the SDK confirms in place) unless the session holds a fresh passkey or
password-and-authenticator proof, or a grant made for that op. Setting up an authenticator also asks for the
current password. An agent or an API token can never make any of these changes."""

from __future__ import annotations

from conftest import AGENT, OWNER
from onemind_core.identity.crypto import totp_code
from test_identity import (  # noqa: F401 - idc is a pytest fixture
    PASSWORD, SoftAuthenticator, csrf, enrol, idc, new_session_client, register_passkey, setup_owner,
)

NEW_PASSWORD = "another long passphrase"
STALE = 301  # one second past the step-up window (IdentitySettings.step_up_s)


def owner_with_stale_passkey(c, clock) -> SoftAuthenticator:
    """An owner whose box has passkeys, signed in long enough ago that the session's proof is no longer fresh."""
    setup_owner(c)
    key = SoftAuthenticator()
    register_passkey(c, key)
    clock.advance(STALE)
    return key


def step_up_of(r) -> dict:
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required", r.text
    (detail,) = r.json()["details"]
    return detail["step_up"]


def grant(c, key: SoftAuthenticator, step: dict) -> dict:
    """Make the step-up the 401 named, exactly as the SDK's completeStepUp does, and return the header."""
    opts = c.post("/v1/auth/step-up/options", json={k: step[k] for k in ("op", "target", "body")}, headers=csrf(c))
    assert opts.status_code == 200, opts.text
    r = c.post("/v1/auth/step-up", json={"credential": key.assert_(opts.json()["publicKey"]["challenge"])},
               headers=csrf(c))
    assert r.status_code == 200, r.text
    return {**csrf(c), "OneMind-Step-Up": r.json()["step_up"]}


def signs_in_with(c, password: str) -> bool:
    return new_session_client(c).post("/v1/auth/login", json={"username": "zeus", "password": password}).status_code == 200


def test_password_change_is_refused_without_step_up_and_accepted_with_it(idc, clock):
    key = owner_with_stale_passkey(idc, clock)
    body = {"current_password": PASSWORD, "new_password": NEW_PASSWORD}
    step = step_up_of(idc.post("/v1/auth/password", json=body, headers=csrf(idc)))
    # L1, bound to the op and no body: the passwords never travel in the step-up's details.
    assert step == {"op": "auth.password.change", "target": "", "body": {}, "required_level": "L1", "box": None}
    assert signs_in_with(idc, PASSWORD) and not signs_in_with(idc, NEW_PASSWORD)
    r = idc.post("/v1/auth/password", json=body, headers=grant(idc, key, step))
    assert r.status_code == 204, r.text
    assert signs_in_with(idc, NEW_PASSWORD)


def test_a_grant_is_single_use_and_bound_to_its_op(idc, clock):
    key = owner_with_stale_passkey(idc, clock)
    step = step_up_of(idc.post("/v1/auth/totp/setup", json={"password": PASSWORD}, headers=csrf(idc)))
    assert step["op"] == "auth.totp.setup"
    wrong_op = grant(idc, key, step)
    clock.advance(STALE)  # the passkey proof the grant left on the session is stale again
    r = idc.post("/v1/auth/password", json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
                 headers=wrong_op)
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required", r.text
    assert signs_in_with(idc, PASSWORD)


def test_authenticator_setup_needs_step_up_and_the_current_password(idc, clock):
    key = owner_with_stale_passkey(idc, clock)
    step = step_up_of(idc.post("/v1/auth/totp/setup", json={"password": PASSWORD}, headers=csrf(idc)))
    proof = grant(idc, key, step)
    # The step-up alone is not enough: the current password is asked too (as turning it off asks).
    r = idc.post("/v1/auth/totp/setup", headers=proof)
    assert r.status_code == 401 and r.json()["reason"] == "password_required", r.text
    r = idc.post("/v1/auth/totp/setup", json={"password": "not the password"}, headers=csrf(idc))
    assert r.status_code == 401 and r.json()["reason"] == "bad_credentials", r.text
    r = idc.post("/v1/auth/totp/setup", json={"password": PASSWORD}, headers=csrf(idc))  # the fresh passkey proof
    assert r.status_code == 200, r.text
    secret = r.json()["one_time"]["secret"]
    code = totp_code(secret, int(clock.now.timestamp() // 30))
    assert idc.post("/v1/auth/totp/confirm", json={"code": code}, headers=csrf(idc)).status_code == 204
    assert idc.get("/v1/auth/methods").json()["totp"] is True


def test_confirm_after_the_window_asks_again(idc, clock):
    key = owner_with_stale_passkey(idc, clock)
    step = step_up_of(idc.post("/v1/auth/totp/setup", json={"password": PASSWORD}, headers=csrf(idc)))
    r = idc.post("/v1/auth/totp/setup", json={"password": PASSWORD}, headers=grant(idc, key, step))
    assert r.status_code == 200, r.text
    secret = r.json()["one_time"]["secret"]
    clock.advance(STALE)
    code = {"code": totp_code(secret, int(clock.now.timestamp() // 30))}
    step = step_up_of(idc.post("/v1/auth/totp/confirm", json=code, headers=csrf(idc)))
    assert step["op"] == "auth.totp.confirm"
    assert idc.get("/v1/auth/methods").json()["totp"] is False
    assert idc.post("/v1/auth/totp/confirm", json=code, headers=grant(idc, key, step)).status_code == 204


def test_turning_the_authenticator_off_needs_step_up(idc, clock):
    key = owner_with_stale_passkey(idc, clock)
    step = step_up_of(idc.post("/v1/auth/totp/setup", json={"password": PASSWORD}, headers=csrf(idc)))
    secret = idc.post("/v1/auth/totp/setup", json={"password": PASSWORD},
                      headers=grant(idc, key, step)).json()["one_time"]["secret"]
    assert idc.post("/v1/auth/totp/confirm", json={"code": totp_code(secret, int(clock.now.timestamp() // 30))},
                    headers=csrf(idc)).status_code == 204
    clock.advance(STALE)
    step = step_up_of(idc.post("/v1/auth/totp/disable", json={"password": PASSWORD}, headers=csrf(idc)))
    assert step["op"] == "auth.totp.disable"
    assert idc.get("/v1/auth/methods").json()["totp"] is True
    r = idc.post("/v1/auth/totp/disable", json={"password": PASSWORD}, headers=grant(idc, key, step))
    assert r.status_code == 204, r.text
    assert idc.get("/v1/auth/methods").json()["totp"] is False


def test_an_agent_or_a_token_can_never_change_sign_in(idc, clock):
    setup_owner(idc)
    register_passkey(idc, SoftAuthenticator())
    pat = idc.post("/v1/tokens", json={"name": "script"}, headers=csrf(idc))
    assert pat.status_code == 201, pat.text
    clock.advance(STALE)
    # The dev agent token, a static-file token and the owner's own API token: none is a signed-in session.
    callers = [AGENT, OWNER, {"Authorization": f"Bearer {pat.json()['one_time']['token']}"}]
    changes = [("/v1/auth/password", {"current_password": PASSWORD, "new_password": NEW_PASSWORD}),
               ("/v1/auth/totp/setup", {"password": PASSWORD}), ("/v1/auth/totp/confirm", {"code": "123456"}),
               ("/v1/auth/totp/disable", {"password": PASSWORD})]
    for headers in callers:
        for path, body in changes:
            r = idc.post(path, json=body, headers=headers)
            assert r.status_code == 403, (path, r.text)
        # Nor can it make a step-up to carry one through: a grant belongs to a signed-in session.
        r = idc.post("/v1/auth/step-up/options", json={"op": "auth.password.change", "target": "", "body": {}},
                     headers=headers)
        assert r.status_code == 403, r.text
    assert signs_in_with(idc, PASSWORD)
    assert idc.get("/v1/auth/methods").json()["totp"] is False


def test_a_person_with_only_a_password_is_not_locked_out(idc, clock):
    owner_with_stale_passkey(idc, clock)  # the box has passkeys; this member holds none and no authenticator
    member = enrol(idc, "adult", "ana")
    clock.advance(STALE)
    r = member.post("/v1/auth/totp/setup", json={"password": PASSWORD}, headers=csrf(member))
    assert r.status_code == 200, r.text  # the current password is their proof
    r = member.post("/v1/auth/password", json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
                    headers=csrf(member))
    assert r.status_code == 204, r.text


def test_without_passkeys_setup_still_asks_for_the_current_password(idc):
    """The unlocked-screen case on a box with no passkey yet: no code gets added without the password."""
    setup_owner(idc)
    r = idc.post("/v1/auth/totp/setup", headers=csrf(idc))
    assert r.status_code == 401 and r.json()["reason"] == "password_required", r.text
    assert idc.post("/v1/auth/totp/setup", json={"password": PASSWORD}, headers=csrf(idc)).status_code == 200
