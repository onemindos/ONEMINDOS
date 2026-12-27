# SPDX-License-Identifier: Apache-2.0
"""Contract §12.6 identity: setup, sign-in, sessions + CSRF, TOTP, passkeys, step-up approvals,
users, API tokens, per-app sharing, /v1/me and the audit of each decision. Runs on SQLite and,
with ONEMIND_TEST_DB_URL, on PostgreSQL."""

from __future__ import annotations

import json
import os
import re
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import AGENT, GUEST, OWNER, action_body
from soft_authenticator import ORIGIN, RP_ID, SoftAuthenticator
from onemind_core.app import create_app
from onemind_core.identity import IdentitySettings
from onemind_core.identity.crypto import b64url, totp_code, unb64url
from onemind_core.netpath import LAN_NETS

PASSWORD = "correct horse battery"
LOCAL_PEER = (str(LAN_NETS[0].network_address + 7), 50000)


def id_settings(settings, **changes):
    # N-1 b: a box screen that shows confirmation codes (identity/presence.py); box_code() reads it, as a
    # person standing at the box does.
    changes.setdefault("box_code_file", settings.audit_path.parent / "box-code.json")
    cfg = IdentitySettings(rp_id=RP_ID, origins=(ORIGIN,), cookie_secure=False, **changes)
    return replace(settings, sections={**settings.sections, "identity": cfg})


def at_box(c: TestClient, opts: dict) -> dict:
    """{"box_code": ...} when approve-options or step-up options asked for it (N-1 b), as a person standing
    at the box adds it; otherwise nothing."""
    return {"box_code": box_code(c)} if opts.get("box_code_required") else {}


def box_code(c: TestClient) -> str:
    """The code the box's own screen shows now (what onemind-screen reads)."""
    import json as _json

    path = c.app.state.gateway.settings.section(IdentitySettings).box_code_file
    return _json.loads(path.read_text())["code"]


@pytest.fixture
def idc(settings, clock, executor):
    with TestClient(create_app(id_settings(settings), clock=clock, executor=executor), client=LOCAL_PEER) as c:
        yield c


def csrf(c: TestClient) -> dict:
    return {"OneMind-CSRF": c.cookies.get("onemind_csrf")}


def claim_owner(c: TestClient, *, install=OWNER, **account):
    if c.get("/v1/auth/setup/status").json()["screen"]:
        options = c.post("/v1/auth/setup/options")
        assert options.status_code == 200, options.text
        proof = {"challenge_id": options.json()["challenge_id"], "box_code": box_code(c)}
        return c.post("/v1/auth/setup", json={**account, **proof})
    return c.post("/v1/auth/setup", headers=install, json=account)


def setup_owner(c: TestClient, username="zeus") -> dict:
    r = claim_owner(c, username=username, display_name="Zeus", password=PASSWORD)
    assert r.status_code == 201, r.text
    confirm_setup_kit(c, csrf(c))
    return r.json()


def setup_owner_without_kit(c: TestClient, username="zeus") -> dict:
    """A box whose setup did not put the owner recovery key on its kit: one set up before that follow-up, or one with a
    backup destination before setup (BackupService.setup_owner_key mints nothing then). It starts with no emergency
    kit, the precondition of the kit hand-over and rescue console tests below."""
    onboarding = c.app.state.identity.onboarding
    saved, onboarding.backups = onboarding.backups, None
    try:
        return setup_owner(c, username)
    finally:
        onboarding.backups = saved


def confirm_setup_kit(c: TestClient, headers: dict) -> dict:
    kit = c.post("/v1/auth/setup/kit", headers=headers)
    assert kit.status_code == 200, kit.text
    result = c.post("/v1/auth/setup/finish", headers=headers, json={
        "saved": True, "method": "download", "recovery_code": kit.json()["recovery_code"]})
    assert result.status_code == 204, result.text
    return kit.json()


def setup_bearer_owner(c: TestClient) -> dict:
    account = claim_owner(c, username="zeus", password=PASSWORD, client="cli")
    assert account.status_code == 201, account.text
    headers = {"Authorization": f"Bearer {account.json()['access_token']}"}
    confirm_setup_kit(c, headers)
    return headers


def enable_bearer_totp(c: TestClient, headers: dict, clock) -> str:
    """Turn on the authenticator for a bearer (CLI) session; returns its secret."""
    pending = c.post("/v1/auth/totp/setup", headers=headers, json={"password": PASSWORD})
    assert pending.status_code == 200, pending.text
    secret = pending.json()["one_time"]["secret"]
    r = c.post("/v1/auth/totp/confirm", headers=headers, json={"code": totp_code(secret, int(clock.now.timestamp()) // 30)})
    assert r.status_code == 204, r.text
    clock.advance(30)
    return secret


def bearer_step_up(c: TestClient, headers: dict, clock, secret: str, op: str, body: dict, target: str = "") -> str:
    """A step-up grant for one exact change, made at the box with the password and an authenticator code, as
    `onemind users invite` does (D-034). Returns the OneMind-Step-Up value."""
    opts = c.post("/v1/auth/step-up/options", headers=headers,
                  json={"op": op, "target": target, "body": body, "method": "password+totp", "at_box": True})
    assert opts.status_code == 200, opts.text
    sent = {"password_totp": {"challenge": opts.json()["challenge"], "password": PASSWORD,
                              "totp": totp_code(secret, int(clock.now.timestamp()) // 30)}}
    if opts.json().get("box_code_required"):
        sent["box_code"] = box_code(c)
    r = c.post("/v1/auth/step-up", headers=headers, json=sent)
    assert r.status_code == 200, r.text
    clock.advance(30)  # each authenticator code is accepted once
    return r.json()["step_up"]


def audit_events(settings) -> list[dict]:
    return [json.loads(line) for line in Path(settings.audit_path).read_text().splitlines()]


def new_session_client(c: TestClient) -> TestClient:
    """A second browser on the same app (own cookie jar)."""
    return TestClient(c.app, client=LOCAL_PEER)


# ---- bootstrap and sign-in ------------------------------------------------------------------------
def test_headless_setup_needs_install_owner_token_and_runs_once(settings, clock, executor):
    cfg = id_settings(settings, box_code_file=None)
    with TestClient(create_app(cfg, clock=clock, executor=executor), client=LOCAL_PEER) as c:
        assert c.get("/v1/auth/setup/status").json()["screen"] is False
        bad = c.post("/v1/auth/setup", headers=GUEST, json={"username": "zeus", "password": PASSWORD})
        assert bad.status_code == 401
        body = setup_owner(c)
        assert body["principal"]["role"] == "owner" and body["session"]["id"].startswith("ses_")
        assert "onemind_session" in c.cookies and body["csrf_token"] == c.cookies.get("onemind_csrf")
        me = c.get("/v1/me").json()
        assert me["principal"]["username"] == "zeus" and me["session"]["auth_method"] == "setup"
        assert "can_approve" in me["capabilities"] and me["scopes"] == ["*"]
        again = c.post("/v1/auth/setup", headers=OWNER, json={"username": "other", "password": PASSWORD})
        assert again.status_code == 409 and again.json()["reason"] == "already_set_up"
        events = [e["event"] for e in audit_events(settings)]
        assert "auth.setup.rejected" in events and "auth.setup.completed" in events and "auth.login.succeeded" in events


def test_setup_accepts_first_boot_token_file(settings, clock, executor, tmp_path):
    f = tmp_path / "setup-token"
    f.write_text("first-boot-" + os.urandom(8).hex() + "\n")
    s = replace(settings, sections={"identity": IdentitySettings(rp_id=RP_ID, origins=(ORIGIN,), cookie_secure=False,
                                                                 setup_token_file=f)})
    with TestClient(create_app(s, clock=clock, executor=executor), client=LOCAL_PEER) as c:
        r = c.post("/v1/auth/setup", headers={"Authorization": "Bearer " + f.read_text().strip()},
                   json={"username": "zeus", "password": PASSWORD})
        assert r.status_code == 201


def test_cookie_session_needs_csrf_on_unsafe_methods(idc, settings):
    setup_owner(idc)
    register_passkey(idc, SoftAuthenticator())
    assert idc.get("/v1/users").status_code == 200  # GET needs no CSRF header
    r = idc.post("/v1/users", json={"display_name": "Ana", "role": "adult"})
    assert r.status_code == 403 and r.json()["reason"] == "csrf"
    r = idc.post("/v1/users", json={"display_name": "Ana", "role": "adult"}, headers={"OneMind-CSRF": "wrong"})
    assert r.status_code == 403
    r = stepped(idc, "POST", "/v1/users", json={"display_name": "Ana", "role": "adult"})
    assert r.status_code == 201
    assert any(e["event"] == "authz.denied" and e["data"]["payload"]["reason"] == "csrf" for e in audit_events(settings))


def test_password_login_failures_are_rate_limited(idc, settings):
    setup_owner(idc)
    other = new_session_client(idc)
    for _ in range(10):
        r = other.post("/v1/auth/login", json={"username": "zeus", "password": "wrong password!"})
        assert r.status_code == 401 and r.json()["reason"] == "bad_credentials"
    r = other.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD})
    assert r.status_code == 429 and r.json()["error"] == "rate_limited" and int(r.headers["retry-after"]) > 0
    assert sum(e["event"] == "auth.login.failed" for e in audit_events(settings)) == 10


def test_phone_password_sign_in_shares_the_dashboard_limits(idc, settings):
    """#1726: the phone signs in with the same POST /v1/auth/login (client "app"); its failures count toward the
    same per-account lockout as the dashboard's, and a locked account stays locked for both."""
    setup_owner(idc)
    phone = new_session_client(idc)
    ok = phone.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD, "client": "app"})
    assert ok.status_code == 200
    assert ok.json()["access_token"] and ok.json()["refresh_token"]
    for _ in range(10):
        r = phone.post("/v1/auth/login", json={"username": "zeus", "password": "wrong password!", "client": "app"})
        assert r.status_code == 401 and r.json()["reason"] == "bad_credentials"
    r = phone.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD, "client": "app"})
    assert r.status_code == 429 and r.json()["reason"] == "too_many_failures" and int(r.headers["retry-after"]) > 0
    browser = new_session_client(idc)
    r = browser.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD})
    assert r.status_code == 429 and r.json()["error"] == "rate_limited"
    assert sum(e["event"] == "auth.login.failed" for e in audit_events(settings)) == 10


def test_totp_second_factor(idc, clock):
    setup_owner(idc)
    secret = idc.post("/v1/auth/totp/setup", headers=csrf(idc), json={"password": PASSWORD}).json()["one_time"]["secret"]
    step = int(clock.now.timestamp() // 30)
    assert idc.post("/v1/auth/totp/confirm", json={"code": "000000" if totp_code(secret, step) != "000000" else "111111"},
                    headers=csrf(idc)).status_code == 422
    assert idc.post("/v1/auth/totp/confirm", json={"code": totp_code(secret, step)}, headers=csrf(idc)).status_code == 204
    other = new_session_client(idc)
    r = other.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD})
    assert r.status_code == 401 and r.json()["reason"] == "totp_required"
    r = other.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD, "totp": totp_code(secret, step)})
    assert r.status_code == 401 and r.json()["reason"] == "totp_invalid"  # the confirm used this step: replay
    clock.advance(30)
    r = other.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD, "totp": totp_code(secret, step + 1)})
    assert r.status_code == 200 and other.get("/v1/me").json()["session"]["auth_method"] == "password+totp"


def test_sign_in_methods_follow_password_totp_and_passkeys(idc, clock):
    """GET /v1/auth/methods (Settings > Account and security, the CLI's `account show`): the person's own facts."""
    setup_owner(idc)
    assert idc.get("/v1/auth/methods").json() == {"password": True, "totp": False, "passkeys": 0, "passkeys_active": False}
    setup = idc.post("/v1/auth/totp/setup", headers=csrf(idc), json={"password": PASSWORD})
    assert setup.status_code == 200 and set(setup.json()["one_time"]) == {"secret", "otpauth_uri"}
    secret = setup.json()["one_time"]["secret"]
    assert setup.json()["one_time"]["otpauth_uri"].startswith("otpauth://totp/")
    assert idc.get("/v1/auth/methods").json()["totp"] is False  # pending until a code confirms it
    code = totp_code(secret, int(clock.now.timestamp() // 30))
    assert idc.post("/v1/auth/totp/confirm", json={"code": code}, headers=csrf(idc)).status_code == 204
    assert idc.get("/v1/auth/methods").json()["totp"] is True
    assert idc.post("/v1/auth/totp/disable", json={"password": PASSWORD}, headers=csrf(idc)).status_code == 204
    assert idc.get("/v1/auth/methods").json()["totp"] is False
    # A person's API token may read its own methods (it still cannot change them, test below).
    reader = idc.post("/v1/tokens", json={"name": "r", "scopes": ["reader"]}, headers=csrf(idc)).json()["one_time"]["token"]
    assert idc.get("/v1/auth/methods", headers={"Authorization": f"Bearer {reader}"}).json()["password"] is True
    # A static-file token is no household person.
    assert idc.get("/v1/auth/methods", headers=OWNER).status_code == 403


def test_sign_in_methods_count_passkeys(idc):
    setup_owner(idc)
    key = SoftAuthenticator()
    opts = idc.post("/v1/auth/passkeys/register/options", headers=csrf(idc)).json()
    r = idc.post("/v1/auth/passkeys/register", json={"credential": key.register(opts), "label": "laptop"}, headers=csrf(idc))
    assert r.status_code == 201, r.text
    assert idc.get("/v1/auth/methods").json() == {"password": True, "totp": False, "passkeys": 1, "passkeys_active": True}


def test_bearer_session_for_cli_with_refresh(idc, clock):
    setup_owner(idc)
    cli = new_session_client(idc)
    body = cli.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD, "client": "cli"}).json()
    assert body["access_token"].startswith("om_ses_") and body["refresh_token"].startswith("om_ref_")
    assert "onemind_session" not in cli.cookies
    h = {"Authorization": "Bearer " + body["access_token"]}
    assert cli.patch("/v1/me", headers=h, json={"display_name": "My profile"}).status_code == 200  # no CSRF
    clock.advance(61 * 60)
    assert cli.get("/v1/me", headers=h).status_code == 401  # access token expired
    new = cli.post("/v1/auth/refresh", json={"refresh_token": body["refresh_token"]}).json()
    assert cli.get("/v1/me", headers={"Authorization": "Bearer " + new["access_token"]}).status_code == 200
    assert cli.post("/v1/auth/refresh", json={"refresh_token": body["refresh_token"]}).status_code == 401  # rotated


def test_sessions_list_revoke_and_logout(idc):
    setup_owner(idc)
    phone = new_session_client(idc)
    phone.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD}, headers={"User-Agent": "phone"})
    sessions = idc.get("/v1/auth/sessions").json()
    assert len(sessions) == 2 and sum(s["current"] for s in sessions) == 1
    phone_id = next(s["id"] for s in sessions if s["client"] == "phone")
    assert idc.delete(f"/v1/auth/sessions/{phone_id}", headers=csrf(idc)).status_code == 204
    assert phone.get("/v1/me").status_code == 401  # revoke is instant
    assert idc.post("/v1/auth/logout", headers=csrf(idc)).status_code == 204
    assert idc.get("/v1/me").status_code == 401


def test_idle_session_expires(idc, clock):
    setup_owner(idc)
    clock.advance(73 * 3600)
    assert idc.get("/v1/me").status_code == 401


# ---- users, roles and sharing ---------------------------------------------------------------------
def enrol(idc: TestClient, role: str, username: str) -> TestClient:
    if not getattr(idc, "passkey", None):
        register_passkey(idc, SoftAuthenticator())
    r = stepped(idc, "POST", "/v1/users", json={"display_name": username.title(), "role": role})
    assert r.status_code == 201, r.text
    one = r.json()["one_time"]
    assert one["enrolment_url"].endswith("/signin#enrol=" + one["enrolment_code"])
    c = new_session_client(idc)
    r = c.post("/v1/auth/enrol", json={"code": one["enrolment_code"], "username": username, "password": PASSWORD})
    assert r.status_code == 201, r.text
    assert c.post("/v1/auth/enrol", json={"code": one["enrolment_code"], "username": "x" + username,
                                          "password": PASSWORD}).status_code == 401  # single use
    return c


def test_household_roles_and_role_scopes(idc, clock):
    setup_owner(idc)
    adult, guest, child = enrol(idc, "adult", "ana"), enrol(idc, "guest", "gus"), enrol(idc, "child", "kid")
    assert adult.get("/v1/actions").status_code == 200
    assert guest.get("/v1/actions").status_code == 403  # H-21
    assert child.get("/v1/nodes").status_code == 403
    assert guest.get("/v1/me").json()["principal"]["role"] == "guest"
    # The scope lets an adult reach POST /v1/actions; the §3 action rules (owner or agent requests)
    # still refuse it until the actions stream adopts §12.5's "Ad" requester column.
    r = adult.post("/v1/actions", json=action_body(clock), headers=csrf(adult))
    assert r.status_code == 403 and r.json().get("reason") is None
    aid = idc.post("/v1/actions", json=action_body(clock), headers=OWNER).json()["id"]
    assert adult.post(f"/v1/actions/{aid}/approve", headers=csrf(adult)).status_code == 403  # never approve
    assert adult.get("/v1/users").status_code == 403
    users = idc.get("/v1/users").json()
    assert {u["role"] for u in users} == {"owner", "adult", "guest", "child"}


def test_last_owner_cannot_be_demoted_or_disabled(idc):
    setup_owner(idc)
    me = idc.get("/v1/me").json()["principal"]["id"]
    r = idc.patch(f"/v1/users/{me}", json={"role": "adult"}, headers=csrf(idc))
    assert r.status_code == 409 and r.json()["reason"] == "last_owner"
    assert idc.post(f"/v1/users/{me}/disable", headers=csrf(idc)).status_code == 409


def test_disable_revokes_sessions_and_tokens(idc):
    setup_owner(idc)
    adult = enrol(idc, "adult", "ana")
    tok = adult.post("/v1/tokens", json={"name": "script"}, headers=csrf(adult)).json()["one_time"]["token"]
    uid = adult.get("/v1/me").json()["principal"]["id"]
    assert idc.post(f"/v1/users/{uid}/disable", headers=csrf(idc)).json()["disabled"] is True
    assert adult.get("/v1/me").status_code == 401
    assert idc.get("/v1/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401
    assert new_session_client(idc).post("/v1/auth/login", json={"username": "ana", "password": PASSWORD}).status_code == 401


def test_per_app_sharing(idc):
    setup_owner(idc)
    guest = enrol(idc, "guest", "gus")
    assert idc.get("/v1/apps").json()  # the owner sees every app
    assert guest.get("/v1/apps").json() == []  # nothing shared yet
    gid = guest.get("/v1/me").json()["principal"]["id"]
    r = stepped(idc, "PUT", "/v1/apps/whoami/access", json={"roles": ["adult"], "people": [gid]})
    assert r.status_code == 200 and r.json()["roles"] == ["owner", "adult"]  # owner always included
    assert [a["id"] for a in guest.get("/v1/apps").json()] == ["whoami"]
    mine = guest.get("/v1/apps/whoami/access").json()
    assert mine["allowed"] is True and mine["people"] == [{"id": gid, "display_name": "Gus"}] and mine["roles"] == []
    assert guest.put("/v1/apps/whoami/access", json={"roles": ["guest"]}, headers=csrf(guest)).status_code == 403
    assert stepped(idc, "PUT", "/v1/apps/whoami/access", json={"roles": [], "people": []}).status_code == 200
    assert guest.get("/v1/apps").json() == []  # removing access is instant
    assert idc.get("/v1/apps/nope/access").status_code == 404


def test_app_access_answers_match_the_documented_schema(idc):
    """The dashboard's sharing editor reads apps.access.get/set through the generated SDK types (#1214)."""
    from onemind_core.routers.identity import AppAccess

    setup_owner(idc)
    guest = enrol(idc, "guest", "gus")
    gid = guest.get("/v1/me").json()["principal"]["id"]
    spec = idc.get("/openapi.json").json()
    for method in ("get", "put"):
        ok = spec["paths"]["/v1/apps/{app_id}/access"][method]["responses"]["200"]["content"]["application/json"]["schema"]
        assert ok == {"$ref": "#/components/schemas/AppAccess"}
    put = stepped(idc, "PUT", "/v1/apps/whoami/access", json={"roles": ["adult"], "people": [gid]})
    assert AppAccess.model_validate(put.json()).people[0].id == gid
    assert AppAccess.model_validate(idc.get("/v1/apps/whoami/access").json()).allowed is None  # an owner sees all
    assert AppAccess.model_validate(guest.get("/v1/apps/whoami/access").json()).allowed is True


def test_users_list_matches_the_documented_schema(idc):
    """The sharing editor reads the people on the box through the generated SDK type (#1254 review)."""
    from onemind_core.routers.identity import UserInfo

    setup_owner(idc)
    enrol(idc, "guest", "gus")
    spec = idc.get("/openapi.json").json()
    ok = spec["paths"]["/v1/users"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    assert ok["type"] == "array" and ok["items"] == {"$ref": "#/components/schemas/UserInfo"}
    users = [UserInfo.model_validate(u) for u in idc.get("/v1/users").json()]
    assert {u.role for u in users} >= {"owner", "guest"}


def test_moving_an_app_to_its_own_sign_in_asks_for_the_step_up(idc):
    """Switching auth from OneMind's sign-in to the app's own counts as widening (#1254 review): OneMind stops
    checking who opens the app, so it is a security setting that needs the same step-up as sharing more."""
    setup_owner(idc)
    key = SoftAuthenticator()
    register_passkey(idc, key)
    path = "/v1/apps/whoami/access"
    r = idc.put(path, json={"roles": [], "people": [], "auth": "app"}, headers=csrf(idc))
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required"
    assert idc.get(path).json()["auth"] == "onemind"
    assert stepped(idc, "PUT", path, json={"roles": [], "people": [], "auth": "app"}).status_code == 200
    # Keeping the app's sign-in while taking people away, or going back to OneMind's sign-in, needs none.
    assert idc.put(path, json={"roles": [], "people": [], "auth": "app"}, headers=csrf(idc)).status_code == 200
    r = idc.put(path, json={"roles": [], "people": [], "auth": "onemind"}, headers=csrf(idc))
    assert r.status_code == 200 and r.json()["auth"] == "onemind"


def test_static_file_principals_keep_v0_behaviour(idc):
    setup_owner(idc)
    assert [a["id"] for a in idc.get("/v1/apps", headers=GUEST).json()]  # file guest: v0, sees the catalog
    me = idc.get("/v1/me", headers=AGENT).json()
    assert me["principal"] == {"id": "hermes", "kind": "agent", "role": "agent"} and me["token"]["source"] == "file"
    assert "can_approve" not in me["capabilities"]


# ---- API tokens (H-09) ---------------------------------------------------------------------------
def test_token_lifecycle(idc, clock):
    setup_owner(idc)
    r = idc.post("/v1/tokens", json={"name": "laptop", "scopes": ["instance:read", "nodes:read"],
                                     "expires_in_days": 30}, headers=csrf(idc))
    assert r.status_code == 201
    secret, tid = r.json()["one_time"]["token"], r.json()["id"]
    assert re.fullmatch(r"om_pat_[A-Za-z0-9_-]{43}", secret) and r.json()["prefix"] == secret[:11]
    listed = idc.get("/v1/tokens").json()
    assert secret not in json.dumps(listed)
    assert {t["source"] for t in listed} == {"api", "file"}
    h = {"Authorization": f"Bearer {secret}"}
    assert idc.get("/v1/nodes", headers=h).status_code == 200
    assert idc.get("/v1/actions", headers=h).status_code == 403  # outside its scopes
    assert next(t for t in idc.get("/v1/tokens").json() if t["id"] == tid)["last_used_at"] is not None
    rot = idc.post(f"/v1/tokens/{tid}/rotate", json={"grace_s": 60}, headers=csrf(idc)).json()
    new = {"Authorization": "Bearer " + rot["one_time"]["token"]}
    assert idc.get("/v1/nodes", headers=h).status_code == 200  # old secret inside the grace period
    clock.advance(61)
    assert idc.get("/v1/nodes", headers=h).status_code == 401
    assert idc.get("/v1/nodes", headers=new).status_code == 200
    assert idc.delete(f"/v1/tokens/{tid}", headers=csrf(idc)).status_code == 204
    assert idc.get("/v1/nodes", headers=new).status_code == 401  # revoked: fails on the next request


def test_token_expiry(idc, clock):
    setup_owner(idc)
    secret = idc.post("/v1/tokens", json={"name": "t", "expires_in_days": 1}, headers=csrf(idc)).json()["one_time"]["token"]
    clock.advance(86400 + 1)
    assert idc.get("/v1/me", headers={"Authorization": f"Bearer {secret}"}).status_code == 401


def test_personal_agent_tokens_default_reader_and_never_approve(idc, clock):
    setup_owner(idc)
    r = idc.post("/v1/tokens", json={"name": "hermes", "principal": {"kind": "agent", "id": "agent:hermes"}},
                 headers=csrf(idc))
    assert r.status_code == 201
    body = r.json()
    assert body["one_time"]["token"].startswith("om_agt_") and "actions:read:own" in body["scopes"]
    assert body["expires_at"] == (clock.now + timedelta(days=90)).isoformat().replace("+00:00", "Z")  # F-15
    h = {"Authorization": "Bearer " + body["one_time"]["token"]}
    assert idc.get("/v1/me", headers=h).json()["principal"] == {"id": "agent:hermes", "kind": "agent", "role": "agent"}
    assert idc.post("/v1/actions", json=action_body(clock), headers=h).status_code == 403  # reader cannot request
    for scope in ("actions:approve", "users:admin", "tokens:admin"):
        r = idc.post("/v1/tokens", json={"name": "x", "principal": {"kind": "agent", "id": "agent:x"},
                                         "scopes": [scope]}, headers=csrf(idc))
        assert r.status_code == 403, scope
    r = idc.post("/v1/tokens", json={"name": "x", "principal": {"kind": "agent", "id": "agent:x"},
                                     "expires_in_days": 91}, headers=csrf(idc))
    assert r.status_code == 422
    requester = idc.post("/v1/tokens", json={"name": "r", "principal": {"kind": "agent", "id": "agent:r"},
                                             "scopes": ["instance:read", "actions:request", "actions:read"]},
                         headers=csrf(idc)).json()["one_time"]["token"]
    rh = {"Authorization": f"Bearer {requester}"}
    aid = idc.post("/v1/actions", json=action_body(clock), headers=rh).json()["id"]
    assert idc.post(f"/v1/actions/{aid}/approve", headers=rh).status_code == 403
    assert idc.post("/v1/tokens", json={"name": "y"}, headers=rh).status_code == 403  # agents never mint


def test_adult_tokens_cannot_exceed_the_adult(idc):
    setup_owner(idc)
    adult = enrol(idc, "adult", "ana")
    r = adult.post("/v1/tokens", json={"name": "x", "scopes": ["users:admin"]}, headers=csrf(adult))
    assert r.status_code == 403
    r = adult.post("/v1/tokens", json={"name": "x", "scopes": ["nodes:read"]}, headers=csrf(adult))
    assert r.status_code == 201
    mine = adult.get("/v1/tokens").json()
    assert [t["name"] for t in mine] == ["x"]  # own tokens only, no file tokens


# ---- passkeys and step-up approvals (F-2) ---------------------------------------------------------
def register_passkey(c: TestClient, auth: SoftAuthenticator) -> dict:
    opts = c.post("/v1/auth/passkeys/register/options", headers=csrf(c)).json()
    assert opts["publicKey"]["authenticatorSelection"]["userVerification"] == "required"
    r = c.post("/v1/auth/passkeys/register", json={"credential": auth.register(opts), "label": "phone"}, headers=csrf(c))
    assert r.status_code == 201, r.text
    c.passkey = auth  # the session's own key, for stepped() below
    return r.json()


def stepped(c: TestClient, method: str, path: str, auth: SoftAuthenticator | None = None, **kw):
    """Send a change as the owner standing at the box (D-028, N-1 b): when the hub names a step-up, make it
    with this session's passkey, type the code the box's screen shows if it asks, and send it once more."""
    headers = {**csrf(c), **kw.pop("headers", {})}
    r = c.request(method, path, headers=headers, **kw)
    step = next((d["step_up"] for d in (r.json().get("details") or []) if "step_up" in d), None) \
        if r.status_code == 401 and r.headers.get("content-type", "").startswith("application/json") else None
    key = auth or getattr(c, "passkey", None)
    if step is None or key is None:
        return r
    opts = c.post("/v1/auth/step-up/options", json={k: step[k] for k in ("op", "target", "body")}, headers=csrf(c))
    assert opts.status_code == 200, opts.text
    sent = {"credential": key.assert_(opts.json()["publicKey"]["challenge"])}
    if opts.json()["box_code_required"]:
        sent["box_code"] = box_code(c)
    g = c.post("/v1/auth/step-up", json=sent, headers=csrf(c))
    assert g.status_code == 200, g.text
    return c.request(method, path, headers={**headers, "OneMind-Step-Up": g.json()["step_up"]}, **kw)


def test_passkey_register_and_login(idc, settings):
    setup_owner(idc)
    key = SoftAuthenticator()
    assert register_passkey(idc, key)["label"] == "phone"
    assert idc.get("/v1/auth/passkeys").json()[0]["credential_id"] == b64url(key.cred_id)
    other = new_session_client(idc)
    opts = other.post("/v1/auth/login/options").json()
    r = other.post("/v1/auth/login", json={"passkey": key.assert_(opts["publicKey"]["challenge"])})
    assert r.status_code == 200, r.text
    me = other.get("/v1/me").json()
    assert me["session"]["auth_method"] == "passkey" and me["passkeys"] == 1
    # the same challenge cannot be used twice
    r = new_session_client(idc).post("/v1/auth/login", json={"passkey": key.assert_(opts["publicKey"]["challenge"])})
    assert r.status_code == 401
    wrong_origin = SoftAuthenticator(origin="https://evil.example")
    wrong_origin.key, wrong_origin.cred_id = key.key, key.cred_id
    opts = other.post("/v1/auth/login/options").json()
    assert new_session_client(idc).post(
        "/v1/auth/login", json={"passkey": wrong_origin.assert_(opts["publicKey"]["challenge"])}).status_code == 401


def test_owner_approval_needs_passkey_once_registered(idc, clock, settings):
    setup_owner(idc)
    aid = idc.post("/v1/actions", json=action_body(clock), headers=OWNER).json()["id"]
    key = SoftAuthenticator()
    register_passkey(idc, key)
    # A static owner token and a cookie without an assertion can no longer approve.
    r = idc.post(f"/v1/actions/{aid}/approve", headers=OWNER)
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required"
    assert idc.post(f"/v1/actions/{aid}/approve", headers=csrf(idc)).status_code == 401
    opts = idc.post(f"/v1/actions/{aid}/approve-options", headers=csrf(idc)).json()
    assert opts["action_sha256"].startswith("sha256:")
    assert opts["publicKey"]["allowCredentials"][0]["id"] == b64url(key.cred_id)
    assertion = key.assert_(opts["challenge"], flat=True)
    r = idc.post(f"/v1/actions/{aid}/approve", json={"webauthn": assertion, "plan_sha256": opts["plan_sha256"]},
                 headers=csrf(idc))
    assert r.status_code == 200 and r.json()["state"] in ("succeeded", "dispatched", "accepted"), r.text
    events = audit_events(settings)
    assert any(e["event"] == "auth.step_up.succeeded" and e["data"]["payload"]["action_id"] == aid for e in events)
    # Replaying the same signed approval on another action fails.
    aid2 = idc.post("/v1/actions", json=action_body(clock, app_id="whoami", key="k2"), headers=OWNER).json()["id"]
    r = idc.post(f"/v1/actions/{aid2}/approve", json={"webauthn": assertion}, headers=csrf(idc))
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required"
    # A challenge for one action cannot approve another.
    opts1 = idc.post(f"/v1/actions/{aid2}/approve-options", headers=csrf(idc)).json()
    aid3 = idc.post("/v1/actions", json=action_body(clock, app_id="hermes-like", key="k3"), headers=OWNER).json()["id"]
    r = idc.post(f"/v1/actions/{aid3}/approve", json={"webauthn": key.assert_(opts1["challenge"])}, headers=csrf(idc))
    assert r.status_code == 401
    assert idc.get(f"/v1/actions/{aid3}").json()["state"] == "awaiting_approval"
    # The static owner token may approve with the owner's passkey assertion (break-glass + passkey).
    opts3 = idc.post(f"/v1/actions/{aid2}/approve-options", headers=OWNER).json()
    r = idc.post(f"/v1/actions/{aid2}/approve", json={"webauthn": key.assert_(opts3["challenge"])}, headers=OWNER)
    assert r.status_code == 200, r.text


def test_approval_challenge_expires(idc, clock):
    setup_owner(idc)
    key = SoftAuthenticator()
    register_passkey(idc, key)
    aid = idc.post("/v1/actions", json=action_body(clock), headers=OWNER).json()["id"]
    opts = idc.post(f"/v1/actions/{aid}/approve-options", headers=csrf(idc)).json()
    clock.advance(121)
    r = idc.post(f"/v1/actions/{aid}/approve", json={"webauthn": key.assert_(opts["challenge"])}, headers=csrf(idc))
    assert r.status_code == 401


def test_step_up_for_user_admin_and_last_passkey(idc, clock):
    setup_owner(idc)
    key = SoftAuthenticator()
    register_passkey(idc, key)  # registering counts as a fresh passkey proof on this session
    # Adding a person is an L2 row: during the grace that is the passkey plus the box's code (N-1 b), so
    # the fresh sign-in alone is not enough, and a step-up made at the box is.
    r = idc.post("/v1/users", json={"display_name": "A", "role": "adult"}, headers=csrf(idc))
    assert r.status_code == 401 and r.json()["details"][0]["step_up"]["box"] == "required"
    assert stepped(idc, "POST", "/v1/users", json={"display_name": "A", "role": "adult"}).status_code == 201
    clock.advance(301)
    r = idc.post("/v1/users", json={"display_name": "B", "role": "adult"}, headers=csrf(idc))
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required"
    # A password-only session cannot add another key, but may revoke an ordinary passkey it lost.
    assert idc.post("/v1/auth/passkeys/register/options", headers=csrf(idc)).status_code == 401
    pw = new_session_client(idc)
    assert pw.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD}).status_code == 200
    assert pw.delete(f"/v1/auth/passkeys/{b64url(key.cred_id)}", headers=csrf(pw)).status_code == 204
    pkc = new_session_client(idc)
    opts = pkc.post("/v1/auth/login/options").json()
    assert pkc.post("/v1/auth/login", json={"passkey": key.assert_(opts["publicKey"]["challenge"])}).status_code == 401
    assert pw.get("/v1/me").status_code == 200


def test_legacy_passkey_off_switch_does_not_skip_required_verification(settings, clock, executor):
    from test_identity_levels import approve

    s = id_settings(settings, require_passkey_approval=False)
    with TestClient(create_app(s, clock=clock, executor=executor), client=LOCAL_PEER) as c:
        setup_owner(c)
        key = SoftAuthenticator()
        register_passkey(c, key)
        aid = c.post("/v1/actions", json=action_body(clock), headers=OWNER).json()["id"]
        bare = c.post(f"/v1/actions/{aid}/approve", headers=OWNER)
        assert bare.status_code == 401 and bare.json()["reason"] == "step_up_required"
        assert approve(c, aid, key).status_code == 200


# ---- misc -----------------------------------------------------------------------------------------
def test_password_change_revokes_other_sessions(idc):
    setup_owner(idc)
    other = new_session_client(idc)
    other.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD})
    r = idc.post("/v1/auth/password", json={"current_password": PASSWORD, "new_password": "another long one"},
                 headers=csrf(idc))
    assert r.status_code == 204
    assert other.get("/v1/me").status_code == 401 and idc.get("/v1/me").status_code == 200


def test_secrets_never_reach_the_audit(idc, settings):
    setup_owner(idc)
    tok = idc.post("/v1/tokens", json={"name": "t"}, headers=csrf(idc)).json()["one_time"]["token"]
    text = Path(settings.audit_path).read_text()
    assert PASSWORD not in text and tok not in text and idc.cookies.get("onemind_session") not in text


def _signin(settings, clock, dist, path="/signin"):
    with TestClient(create_app(replace(id_settings(settings), dashboard_dist=dist), clock=clock), client=LOCAL_PEER) as c:
        return c.get(path, follow_redirects=False)


def test_signin_page_is_served_with_a_strict_csp(settings, clock, tmp_path):
    """A hub with no dashboard to serve: none is set, the folder is missing, or nothing was built into it."""
    (tmp_path / "empty").mkdir()
    for dist in (None, tmp_path / "missing", tmp_path / "empty"):
        r = _signin(settings, clock, dist)
        assert r.status_code == 200 and "frame-ancestors 'none'" in r.headers["content-security-policy"]
        assert "/v1/auth/passkeys/register/options" in r.text


def test_signin_leads_to_the_dashboard_when_there_is_one(settings, clock):
    """WO-77: the address the hub and the CLI hand out opens the dashboard's sign-in page. The invite code is in the
    part after #, which a browser keeps when Location has none of its own, and which no server ever sees."""
    # A query is not passed on, and the way does not depend on what the request says about its host.
    for path in ("/signin", "/signin?next=https://elsewhere.example/"):
        r = _signin(settings, clock, settings.dashboard_dist, path)
        assert r.status_code == 302 and r.headers["location"] == "/"
        assert r.headers["cache-control"] == "no-store" and "set-cookie" not in r.headers
    with TestClient(create_app(id_settings(settings), clock=clock), client=LOCAL_PEER) as c:
        assert "onemind-test-dist" in c.get("/signin").text


def test_only_identity_reads_cookies():
    """H-16: no cookie auth without CSRF defence. Only the identity module reads cookies."""
    root = Path(__file__).resolve().parent.parent / "onemind_core"
    readers = sorted(str(p.relative_to(root)) for p in root.rglob("*.py") if "request.cookies" in p.read_text())
    assert readers == ["identity/service.py"]


def test_openapi_lists_identity_routes(idc):
    paths = idc.get("/openapi.json").json()["paths"]
    for p in ("/v1/me", "/v1/auth/login", "/v1/auth/login/options", "/v1/auth/passkeys/register/options",
              "/v1/auth/sessions", "/v1/users", "/v1/tokens", "/v1/tokens/{token_id}/rotate",
              "/v1/apps/{app_id}/access", "/v1/actions/{action_id}/approve-options"):
        assert p in paths, p
    assert "/signin" not in paths


def test_unb64url_roundtrip():
    assert unb64url(b64url(b"\x00\xffabc")) == b"\x00\xffabc"


# ---- review fixes ---------------------------------------------------------------------------------
def test_api_tokens_cannot_change_sign_in_credentials(idc):
    setup_owner(idc)
    reader = idc.post("/v1/tokens", json={"name": "r", "scopes": ["reader"]}, headers=csrf(idc)).json()["one_time"]["token"]
    h = {"Authorization": f"Bearer {reader}"}
    for path, body in (("/v1/auth/passkeys/register/options", None), ("/v1/auth/totp/setup", None),
                       ("/v1/auth/password", {"current_password": PASSWORD, "new_password": "x" * 12}),
                       ("/v1/auth/totp/disable", {"password": PASSWORD})):
        r = idc.post(path, json=body, headers=h)
        assert r.status_code == 403, (path, r.text)
        # The reason reaches the caller, so the CLI and the dashboard can say "sign in, a token cannot do this".
        assert r.json()["error"] == "permission_denied" and r.json()["reason"] == "session_required", (path, r.text)
    assert idc.get("/v1/auth/passkeys", headers=h).status_code == 200  # reading own list is fine
    # A narrowed owner PAT sees and revokes only its own person's sessions, not everyone's.
    adult = enrol(idc, "adult", "ana")
    adult_sid = adult.get("/v1/me").json()["session"]["id"]
    assert all(s["principal_id"] != adult.get("/v1/me").json()["principal"]["id"]
               for s in idc.get("/v1/auth/sessions", headers=h).json())
    assert idc.delete(f"/v1/auth/sessions/{adult_sid}", headers=h).status_code == 404
    assert adult.get("/v1/me").status_code == 200
    assert idc.delete(f"/v1/auth/sessions/{adult_sid}", headers=csrf(idc)).status_code == 204  # full session


def test_personal_agent_ids_cannot_impersonate(idc):
    setup_owner(idc)
    adult = enrol(idc, "adult", "ana")
    for agent_id in ("agent:uptime-kuma",):  # an app's §11.2 agent principal
        r = adult.post("/v1/tokens", json={"name": "x", "principal": {"kind": "agent", "id": agent_id}},
                       headers=csrf(adult))
        assert r.status_code == 409 and r.json()["reason"] == "agent_id_taken"
    assert idc.post("/v1/tokens", json={"name": "a", "principal": {"kind": "agent", "id": "agent:mine"}},
                    headers=csrf(idc)).status_code == 201
    r = adult.post("/v1/tokens", json={"name": "b", "principal": {"kind": "agent", "id": "agent:mine"}},
                   headers=csrf(adult))
    assert r.status_code == 409  # another person's agent
    assert idc.post("/v1/tokens", json={"name": "c", "principal": {"kind": "agent", "id": "agent:mine"}},
                    headers=csrf(idc)).status_code == 201  # the same person may hold several


def test_owner_cannot_rotate_another_persons_token(idc):
    setup_owner(idc)
    adult = enrol(idc, "adult", "ana")
    tid = adult.post("/v1/tokens", json={"name": "x", "scopes": ["nodes:read"]}, headers=csrf(adult)).json()["id"]
    assert idc.post(f"/v1/tokens/{tid}/rotate", json={}, headers=csrf(idc)).status_code == 403
    assert adult.post(f"/v1/tokens/{tid}/rotate", json={}, headers=csrf(adult)).status_code == 201
    assert idc.delete(f"/v1/tokens/{tid}", headers=csrf(idc)).status_code == 204  # revoking is removing power


def test_a_token_never_mints_a_longer_lived_token(idc, clock):
    setup_owner(idc)
    short = idc.post("/v1/tokens", json={"name": "s", "expires_in_days": 1}, headers=csrf(idc)).json()
    h = {"Authorization": "Bearer " + short["one_time"]["token"]}
    r = idc.post("/v1/tokens", json={"name": "long", "expires_in_days": 365}, headers=h)
    assert r.status_code == 201 and r.json()["expires_at"] == short["expires_at"]


def test_approval_is_bound_to_the_plan_hash(idc, clock):
    setup_owner(idc)
    key = SoftAuthenticator()
    register_passkey(idc, key)
    aid = idc.post("/v1/actions", json=action_body(clock), headers=OWNER).json()["id"]
    opts = idc.post(f"/v1/actions/{aid}/approve-options", headers=csrf(idc)).json()
    r = idc.post(f"/v1/actions/{aid}/approve", headers=csrf(idc),
                 json={"webauthn": key.assert_(opts["challenge"]), "plan_sha256": "sha256:" + "0" * 64})
    assert r.status_code == 409 and r.json()["reason"] == "plan_changed"
    assert idc.get(f"/v1/actions/{aid}").json()["state"] == "awaiting_approval"


def test_open_login_challenges_are_capped(idc, monkeypatch):
    from onemind_core.identity import service

    monkeypatch.setattr(service, "MAX_OPEN_LOGIN_CHALLENGES", 3)
    for _ in range(3):
        assert idc.post("/v1/auth/login/options").status_code == 200
    r = idc.post("/v1/auth/login/options")
    assert r.status_code == 429 and r.json()["error"] == "rate_limited"


# ---- rescue console step-up (SEC-TERM-01, D-014) --------------------------------------------------
def _rescue_ready(idc):
    setup_owner(idc)
    key = SoftAuthenticator()
    register_passkey(idc, key)
    return key


def test_rescue_stepup_needs_a_passkey_and_an_owner(idc, settings):
    setup_owner_without_kit(idc)
    # No passkey registered yet. Under D-046 the password-only owner's password stands in (test_password_bootstrap);
    # with that policy off there is nothing to step up with, so the console must refuse (409).
    ident = idc.app.state.identity
    assert idc.post("/v1/auth/rescue/options", headers=OWNER).json() == {"methods": ["password"], "kit": False}
    ident.cfg = replace(ident.cfg, password_bootstrap=False)
    assert idc.post("/v1/auth/rescue/options", headers=OWNER).status_code == 409
    ident.cfg = replace(ident.cfg, password_bootstrap=True)
    key = SoftAuthenticator()
    register_passkey(idc, key)
    assert new_session_client(idc).post("/v1/auth/rescue/options").status_code == 401  # no credential at all
    agent = idc.post("/v1/auth/rescue/options", headers=AGENT)
    assert agent.status_code in (401, 403)
    opts = idc.post("/v1/auth/rescue/options", headers=OWNER).json()
    assert opts["publicKey"]["allowCredentials"][0]["id"] == b64url(key.cred_id)
    assert opts["publicKey"]["userVerification"] == "required"
    r = idc.post("/v1/auth/rescue/verify", json={"credential": key.assert_(opts["publicKey"]["challenge"])}, headers=OWNER)
    assert r.status_code == 200, r.text
    assert r.json()["credential_id"] == b64url(key.cred_id)
    ev = [e for e in audit_events(settings) if e["event"] == "auth.step_up.succeeded"
          and e["data"]["payload"].get("attempted") == "rescue session"]
    assert len(ev) == 1 and ev[0]["data"]["payload"]["credential_id"] == b64url(key.cred_id)


def test_rescue_challenge_is_single_use_short_lived_and_purpose_bound(idc, clock, settings):
    key = _rescue_ready(idc)
    opts = idc.post("/v1/auth/rescue/options", headers=OWNER).json()
    good = key.assert_(opts["publicKey"]["challenge"])
    assert idc.post("/v1/auth/rescue/verify", json={"credential": good}, headers=OWNER).status_code == 200
    replay = idc.post("/v1/auth/rescue/verify", json={"credential": key.assert_(opts["publicKey"]["challenge"])}, headers=OWNER)
    assert replay.status_code == 401  # a used challenge is never fresh again
    stale = idc.post("/v1/auth/rescue/options", headers=OWNER).json()
    clock.advance(121)
    r = idc.post("/v1/auth/rescue/verify", json={"credential": key.assert_(stale["publicKey"]["challenge"])}, headers=OWNER)
    assert r.status_code == 401
    # A sign-in challenge cannot open a rescue session, and the reverse.
    login = idc.post("/v1/auth/login/options").json()
    r = idc.post("/v1/auth/rescue/verify", json={"credential": key.assert_(login["publicKey"]["challenge"])}, headers=OWNER)
    assert r.status_code == 401
    rescue = idc.post("/v1/auth/rescue/options", headers=OWNER).json()
    r = new_session_client(idc).post("/v1/auth/login", json={"passkey": key.assert_(rescue["publicKey"]["challenge"])})
    assert r.status_code == 401
    fails = [e for e in audit_events(settings) if e["event"] == "auth.step_up.failed"]
    assert len(fails) >= 3


def test_rescue_verify_refuses_the_wrong_origin_and_a_bare_token(idc):
    key = _rescue_ready(idc)
    opts = idc.post("/v1/auth/rescue/options", headers=OWNER).json()
    evil = SoftAuthenticator(origin="https://evil.example")
    evil.key, evil.cred_id = key.key, key.cred_id
    r = idc.post("/v1/auth/rescue/verify", json={"credential": evil.assert_(opts["publicKey"]["challenge"])}, headers=OWNER)
    assert r.status_code == 401
    r = idc.post("/v1/auth/rescue/verify", json={"credential": {"id": "nope"}}, headers=OWNER)
    assert r.status_code == 401  # the owner token alone proves nothing here


def test_rescue_stepup_is_not_in_the_published_api(idc):
    spec = idc.get("/openapi.json").json()
    assert not [p for p in spec["paths"] if "rescue" in p]


def test_static_adult_cannot_mint_an_unowned_agent_token(idc):
    """A static-file adult has no account: an agent token would be owned by no one and outlive them."""
    from conftest import ADULT

    setup_owner(idc)
    body = {"name": "mine", "principal": {"kind": "agent", "id": "agent:mine"}, "scopes": ["actions:request"]}
    r = idc.post("/v1/tokens", json=body, headers=ADULT)
    assert r.status_code == 403 and r.json()["error"] == "permission_denied"
    assert idc.post("/v1/tokens", json={"name": "x", "principal": "self"}, headers=ADULT).status_code == 403
    assert not [t for t in idc.get("/v1/tokens").json() if t["source"] == "api"]


# ---- optional display name on /v1/me (so Home can greet a person by name) -------------------------
def test_display_name_is_null_until_set_then_reads_back(idc):
    setup_owner(idc)
    assert idc.get("/v1/me").json()["display_name"] is None
    r = idc.patch("/v1/me", json={"display_name": "  Zeus D  "}, headers=csrf(idc))
    assert r.status_code == 200 and r.json() == {"display_name": "Zeus D"}
    me = idc.get("/v1/me").json()
    assert me["display_name"] == "Zeus D" and me["principal"]["role"] == "owner"
    assert idc.patch("/v1/me", json={"display_name": None}, headers=csrf(idc)).status_code == 200
    assert idc.get("/v1/me").json()["display_name"] is None


@pytest.mark.parametrize("bad", ["", "   ", "x" * 61, "a\x00b", "a\nb", "a‮b", "<b>hi</b>", "x​z"])
def test_display_name_refuses_bad_text(idc, bad):
    setup_owner(idc)
    r = idc.patch("/v1/me", json={"display_name": bad}, headers=csrf(idc))
    assert r.status_code == 422, bad
    assert idc.get("/v1/me").json()["display_name"] is None
    assert idc.patch("/v1/me", json={"display_name": "x" * 60}, headers=csrf(idc)).status_code == 200


def test_a_person_sets_only_their_own_display_name(idc):
    setup_owner(idc)
    child, adult = enrol(idc, "child", "kid"), enrol(idc, "adult", "ana")
    owner_id = idc.get("/v1/me").json()["principal"]["id"]
    assert child.patch("/v1/me", json={"display_name": "Kiddo"}, headers=csrf(child)).status_code == 200
    # A child has no way to name someone else: the people-management path is owner only.
    r = child.patch(f"/v1/users/{owner_id}", json={"display_name": "Hacked"}, headers=csrf(child))
    assert r.status_code == 403
    assert idc.get("/v1/me").json()["display_name"] is None
    assert adult.get("/v1/me").json()["display_name"] is None
    assert child.get("/v1/me").json()["display_name"] == "Kiddo"
    # An API-less agent or static token is not a person and has no name to set.
    assert idc.patch("/v1/me", json={"display_name": "Bot"}, headers=AGENT).status_code == 403


def test_display_name_never_changes_the_stable_identity_and_the_change_is_audited(idc, settings):
    setup_owner(idc)
    before = idc.get("/v1/me").json()["principal"]
    idc.patch("/v1/me", json={"display_name": "Totally Not Admin"}, headers=csrf(idc))
    after = idc.get("/v1/me").json()["principal"]
    assert (after["id"], after["role"]) == (before["id"], before["role"])
    records = [e for e in audit_events(settings) if e["event"] == "user.profile_name.changed"]
    assert len(records) == 1
    assert records[0]["principal"]["id"] == before["id"] and records[0]["principal"]["role"] == "owner"
    assert "Totally Not Admin" not in Path(settings.audit_path).read_text()


# ---- the printed kit at the rescue console: no dead end for an owner who lost every passkey (D-028) ----------
def box_client(idc) -> TestClient:
    """A caller on the box itself (the rescue console connects from loopback)."""
    return TestClient(idc.app, client=("127.0.0.1", 40000))


def _approve_signed(c: TestClient, clock, aid: str) -> dict:
    """Approve from this owner session with the password and an authenticator code, at the box (D-034: once
    the household has an account, approvals need a fresh proof). Turns the authenticator on the first time."""
    from test_identity_signin import enable_totp

    if not hasattr(c, "totp_secret"):
        c.totp_secret = enable_totp(c, clock)
    approve = f"/v1/actions/{aid}/approve"
    opts = c.post(approve + "-options", headers=csrf(c), json={"method": "password+totp", "at_box": True})
    assert opts.status_code == 200, opts.text
    proof = {"challenge": opts.json()["challenge"], "password": PASSWORD,
             "totp": totp_code(c.totp_secret, int(clock.now.timestamp()) // 30)}
    done = c.post(approve, headers=csrf(c), json={"password_totp": proof, **at_box(c, opts.json())})
    assert done.status_code == 200 and done.json()["state"] == "succeeded", done.text
    clock.advance(30)  # each authenticator code is accepted once
    return done.json()


def _signed_kit(c: TestClient, clock, *, claim: bool = True) -> dict:
    """Issue the emergency kit the one way a household box allows (option A): request, approve from this
    session, and (unless claim=False) claim the page with the same session."""
    filed = c.post("/v1/backups/kit/request", headers=csrf(c))
    assert filed.status_code == 202, filed.text
    aid = filed.json()["id"]
    _approve_signed(c, clock, aid)
    if not claim:
        return {"action_id": aid}
    page = c.post(f"/v1/backups/kit/{aid}/claim", headers=csrf(c))
    assert page.status_code == 200, page.text
    return page.json()


def _issue_kit(idc, clock):
    return _signed_kit(idc, clock)["one_time"]


def test_rescue_console_with_no_passkey_offers_the_kit_not_a_dead_end(idc, settings, clock):
    # D-046's password stand-in off, so the owner has no proof but the kit (test_password_bootstrap covers it on).
    idc.app.state.identity.cfg = replace(idc.app.state.identity.cfg, password_bootstrap=False)
    setup_owner_without_kit(idc)
    # nothing to step up with and no kit: still 409 (standing at the box is never enough)
    assert idc.post("/v1/auth/rescue/options", headers=OWNER).status_code == 409
    box = box_client(idc)
    assert box.post("/v1/auth/rescue/kit", headers=OWNER, json={"kit_key": "A" * 52}).status_code == 409
    kit = _issue_kit(idc, clock)
    opts = idc.post("/v1/auth/rescue/options", headers=OWNER)
    assert opts.status_code == 200 and opts.json() == {"methods": ["kit"], "kit": True}
    assert box.post("/v1/auth/rescue/kit", headers=AGENT, json={"kit_key": kit["owner_key"]}).status_code in (401, 403)
    assert box_client(idc).post("/v1/auth/rescue/kit", json={"kit_key": kit["owner_key"]}).status_code == 401
    wrong = box.post("/v1/auth/rescue/kit", headers=OWNER, json={"kit_key": "-".join(["ABCD"] * 13)})
    assert wrong.status_code == 401 and wrong.json()["reason"] == "kit_key_wrong"
    ok = box.post("/v1/auth/rescue/kit", headers=OWNER, json={"kit_key": kit["owner_key"]})
    assert ok.status_code == 200 and ok.headers["cache-control"] == "no-store", ok.text
    assert ok.json()["credential_id"].startswith("kit:") and ok.json()["user_id"]
    assert kit["owner_key"] not in ok.text
    ev = [e for e in audit_events(settings) if (e.get("data") or {}).get("payload", {}).get("attempted") == "rescue session"]
    assert [e["event"] for e in ev] == ["auth.step_up.failed"] * 2 + ["auth.step_up.succeeded"]
    assert all(kit["owner_key"] not in json.dumps(e) for e in ev)


def test_rescue_options_with_a_passkey_also_offers_the_kit_once_issued(idc, clock):
    setup_owner(idc)
    _issue_kit(idc, clock)  # before the first passkey: from then on approvals need one
    key = SoftAuthenticator()
    register_passkey(idc, key)
    opts = idc.post("/v1/auth/rescue/options", headers=OWNER).json()
    assert opts["methods"] == ["passkey", "kit"] and opts["publicKey"]["allowCredentials"][0]["id"] == b64url(key.cred_id)


def _approve_kit_with_passkey(c: TestClient, key: SoftAuthenticator, aid: str) -> dict:
    """Approve a kit request from this session with its passkey, at the box when the level asks for it (D-034)."""
    approve = f"/v1/actions/{aid}/approve"
    opts = c.post(approve + "-options", headers=csrf(c), json={"at_box": True})
    assert opts.status_code == 200, opts.text
    proof = {"webauthn": key.assert_(opts.json()["challenge"]), **at_box(c, opts.json())}
    approved = c.post(approve, headers=csrf(c), json=proof)
    assert approved.status_code == 200 and approved.json()["state"] == "succeeded", approved.text
    return approved.json()


def _file_kit(c: TestClient, key: str) -> str:
    filed = c.post("/v1/backups/kit/request", headers={**csrf(c), "Idempotency-Key": key})
    assert filed.status_code == 202 and filed.json()["state"] == "awaiting_approval", filed.text
    assert "one_time" not in filed.json()
    return filed.json()["id"]


def _passkey_session(c: TestClient, key: SoftAuthenticator) -> TestClient:
    other = new_session_client(c)
    opts = other.post("/v1/auth/login/options").json()
    assert other.post("/v1/auth/login", json={"passkey": key.assert_(opts["publicKey"]["challenge"])}).status_code == 200
    return other


def test_approved_kit_is_delivered_once_on_a_box_with_passkeys(idc, settings):
    """Option A (founder, 2026-11-28): one hand-over flow. Only the owner session that approved the kit
    claims its page, once. There is no token-only fetch path."""
    setup_owner_without_kit(idc)
    key = SoftAuthenticator()
    register_passkey(idc, key)
    path = "/v1/backups/kit"
    aid = _file_kit(idc, "issue-kit-with-passkey")
    claim = f"{path}/{aid}/claim"
    assert idc.post(f"/v1/actions/{aid}/approve", headers=csrf(idc)).json()["reason"] == "step_up_required"
    assert idc.post(claim, headers=csrf(idc)).status_code == 409  # not approved yet
    assert idc.get(path).json()["state"] == "missing"

    approved = _approve_kit_with_passkey(idc, key, aid)
    assert "one_time" not in approved and "owner_key" not in json.dumps(approved)

    page = idc.post(claim, headers=csrf(idc))
    assert page.status_code == 200 and page.headers["cache-control"] == "no-store", page.text
    assert page.json()["action"]["id"] == aid
    owner_key = page.json()["one_time"]["owner_key"]
    assert owner_key in page.json()["one_time"]["text"]
    replay = idc.post(claim, headers=csrf(idc))
    assert replay.status_code == 409 and owner_key not in replay.text
    for readback in (idc.get(path).text, idc.get(f"/v1/actions/{aid}").text, settings.audit_path.read_text()):
        assert owner_key not in readback


def test_kit_claim_is_refused_to_everyone_but_the_approving_session(idc, clock):
    """Another session of the same owner, a static owner (API) token, an agent and an adult never get the page,
    and the old delivery-token path cannot release it. The approving session still can, afterwards."""
    setup_owner(idc)
    key = SoftAuthenticator()
    register_passkey(idc, key)
    adult = enrol(idc, "adult", "ana")
    aid = _file_kit(idc, "kit-others")
    _approve_kit_with_passkey(idc, key, aid)
    claim = f"/v1/backups/kit/{aid}/claim"

    other = _passkey_session(idc, key)  # the same owner, signed in in another browser
    r = other.post(claim, headers=csrf(other))
    assert r.status_code == 409 and r.json()["reason"] == "kit_unavailable", r.text
    assert other.post("/v1/backups/kit/request", headers=csrf(other)).json()["id"] != aid  # no resume elsewhere
    r = idc.post(claim, headers=OWNER)  # a static owner token: no session at all
    assert r.status_code == 403 and "owner_key" not in r.text
    assert idc.post(claim, headers=AGENT).status_code == 403
    assert adult.post(claim, headers=csrf(adult)).status_code == 403
    # The train's private delivery token (#1323) no longer exists: refused, and a repeat never delivers.
    old = idc.post("/v1/backups/kit", headers={**csrf(idc), "Idempotency-Key": "kit-others"},
                   json={"approve": False, "delivery_token": os.urandom(32).hex()})
    assert old.status_code == 422 and "owner_key" not in old.text
    again = idc.post("/v1/backups/kit", headers={**csrf(idc), "Idempotency-Key": "kit-others"}, json={"approve": False})
    assert again.status_code == 409 and "owner_key" not in again.text
    # None of that used the page up: the approving session claims it.
    page = idc.post(claim, headers=csrf(idc))
    assert page.status_code == 200 and page.json()["one_time"]["owner_key"], page.text


def test_kit_claim_refuses_an_old_or_expired_approval(idc, clock):
    """A replayed claim for an older kit, or one past its ten minutes, never delivers."""
    setup_owner(idc)
    key = SoftAuthenticator()
    register_passkey(idc, key)
    first = _file_kit(idc, "kit-old-1")
    _approve_kit_with_passkey(idc, key, first)
    second = _file_kit(idc, "kit-old-2")
    _approve_kit_with_passkey(idc, key, second)
    r = idc.post(f"/v1/backups/kit/{first}/claim", headers=csrf(idc))  # superseded by the newer kit
    assert r.status_code == 409 and "owner_key" not in r.text
    clock.advance(11 * 60)
    r = idc.post(f"/v1/backups/kit/{second}/claim", headers=csrf(idc))
    assert r.status_code == 409 and "owner_key" not in r.text


def test_kit_approved_by_a_token_is_never_claimable(idc):
    """An approval made without a signed-in session (a static owner token or the owner's own API token, with the
    owner's passkey) binds the page to no session, so no session and no token can claim it."""
    setup_owner(idc)
    key = SoftAuthenticator()
    register_passkey(idc, key)
    made = idc.post("/v1/tokens", headers=csrf(idc), json={"name": "laptop", "scopes": ["*"]})
    assert made.status_code == 201, made.text
    pat = {"Authorization": f"Bearer {made.json()['one_time']['token']}"}  # the owner's own API token
    for who, headers in (("static", OWNER), ("pat", pat)):
        aid = _file_kit(idc, f"kit-token-approved-{who}")
        approve = f"/v1/actions/{aid}/approve"
        opts = idc.post(approve + "-options", headers=headers, json={"at_box": True})
        assert opts.status_code == 200, opts.text
        proof = {"webauthn": key.assert_(opts.json()["challenge"]), **at_box(idc, opts.json())}
        done = idc.post(approve, headers=headers, json=proof)
        assert done.status_code == 200 and done.json()["state"] == "succeeded", done.text
        claim = f"/v1/backups/kit/{aid}/claim"
        assert idc.post(claim, headers=headers).status_code == 403  # a token has no session
        r = idc.post(claim, headers=csrf(idc))
        if who == "pat":  # the same person, but the approval bound no session
            assert r.status_code == 409 and r.json()["reason"] == "approved_without_session", r.text
        else:  # a static token is another principal altogether
            assert r.status_code == 403, r.text
        assert "owner_key" not in r.text


def test_on_a_household_box_the_kit_shortcut_needs_proof_and_the_request_stays_waiting(idc):
    """POST /v1/backups/kit with no body is the file-and-approve shortcut. Once a household account exists it
    carries no proof, so a static owner token and the owner's own API token both get 401 step_up_required, and
    what was filed stays waiting for the normal approval."""
    setup_owner_without_kit(idc)
    made = idc.post("/v1/tokens", headers=csrf(idc), json={"name": "laptop", "scopes": ["*"]})
    assert made.status_code == 201, made.text
    pat = {"Authorization": f"Bearer {made.json()['one_time']['token']}"}  # the owner's own API token
    for headers in (OWNER, pat):
        r = idc.post("/v1/backups/kit", headers=headers)
        assert r.status_code == 401 and r.json()["reason"] == "step_up_required", r.text
        assert "owner_key" not in r.text
    kits = [a for a in idc.get("/v1/actions", headers=OWNER).json() if a["type"] == "backup.kit.issue"]
    assert kits and all(a["state"] == "awaiting_approval" for a in kits), kits
    assert idc.get("/v1/backups/kit", headers=OWNER).json()["state"] == "missing"

def test_interrupted_reissue_retains_confirmed_console_key_across_restart(settings, clock, executor):
    s = id_settings(settings)
    path = "/v1/backups/kit"

    def confirm(c, page, *, fingerprint=None):
        state = page["kit"]
        answers = {str(pos): page["one_time"]["groups"][pos - 1] for pos in state["positions"]}
        return c.post(path + "/confirm", headers=OWNER,
                      json={"answers": answers, "fingerprint": fingerprint or state["fingerprint"]})

    with TestClient(create_app(s, clock=clock, executor=executor), client=LOCAL_PEER) as c:
        setup_owner(c)
        original = _signed_kit(c, clock)
        assert confirm(c, original).json()["state"] == "confirmed"
        # The gateway approved the replacement, but its page was never collected.
        interrupted = _signed_kit(c, clock, claim=False)["action_id"]
        assert c.get(path, headers=OWNER).json()["state"] == "issued"
        cookies, secret = dict(c.cookies), c.totp_secret

    with TestClient(create_app(s, clock=clock, executor=executor), client=LOCAL_PEER) as c:
        box = box_client(c)
        c.cookies.update(cookies)  # the same signed-in browser after the gateway restarted
        c.totp_secret = secret

        def rescue(page):
            return box.post("/v1/auth/rescue/kit", headers=OWNER, json={"kit_key": page["one_time"]["owner_key"]})

        assert rescue(original).status_code == 200
        # The page of the interrupted issue lived only in the old process's memory: it is gone for good.
        assert c.post(f"{path}/{interrupted}/claim", headers=csrf(c)).status_code == 409
        replacement = _signed_kit(c, clock)
        assert rescue(original).status_code == 200  # a second unconfirmed issue still preserves the original
        assert rescue(replacement).json()["reason"] == "kit_key_wrong"
        rejected = confirm(c, replacement, fingerprint=original["kit"]["fingerprint"])
        assert rejected.status_code == 409 and rejected.json()["error"] == "stale_precondition"
        assert rescue(original).status_code == 200
        assert confirm(c, replacement).json()["state"] == "confirmed"
        assert rescue(original).json()["reason"] == "kit_key_wrong"
        assert rescue(replacement).status_code == 200


def test_rescue_kit_is_refused_from_any_network_source_and_costs_no_try(idc, clock):
    """Design 3.13 path 2: with the owner token and the right key, a LAN source (or a proxy on the box) is
    refused before the key is looked at: it cannot test keys and cannot use up the shared lockout."""
    setup_owner_without_kit(idc)
    kit = _issue_kit(idc, clock)
    body = {"kit_key": kit["owner_key"]}
    lan = TestClient(idc.app, client=("192.0.2.10", 40000))
    for caller, extra in ((idc, {}), (lan, {}), (box_client(idc), {"X-Forwarded-For": "192.0.2.10"}),
                          (box_client(idc), {"Forwarded": "for=192.0.2.10"})):
        r = caller.post("/v1/auth/rescue/kit", headers={**OWNER, **extra}, json=body)
        assert r.status_code == 403 and r.json()["reason"] == "kit_not_at_box", r.text
    for _ in range(6):  # wrong keys from the LAN never reach the lockout
        assert lan.post("/v1/auth/rescue/kit", headers=OWNER, json={"kit_key": "-".join(["ABCD"] * 13)}).status_code == 403
    assert idc.app.state.backups.repo.kit_lock() is None
    assert box_client(idc).post("/v1/auth/rescue/kit", headers=OWNER, json=body).status_code == 200
