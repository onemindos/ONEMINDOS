# SPDX-License-Identifier: Apache-2.0
"""FILES with household identity (§12.6): sessions reach files by role, identity API tokens need `*`
until files scopes exist, and owner approvals of files requests take the passkey step-up (F-2)."""

from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from files_support import OWNER, files_root, files_settings, ok  # noqa: F401
from onemind_core.app import create_app
from test_identity import SoftAuthenticator, csrf, enrol, id_settings, register_passkey, setup_owner

GRANT = {"subject": {"kind": "agent", "id": "hermes"}, "root": "shared", "path": "/Media", "access": "r"}


@pytest.fixture
def fid(settings, clock, executor, files_settings):
    """A gateway client with identity (cookie sessions on plain HTTP) and a temporary FILES root."""
    s = id_settings(settings)
    s = replace(s, sections={**s.sections, "files": files_settings})
    with TestClient(create_app(s, clock=clock, executor=executor)) as c:
        yield c


def me(c: TestClient) -> str:
    return c.get("/v1/me").json()["principal"]["id"]


def roots(c: TestClient, headers: dict | None = None) -> dict:
    return {r["root"]: r["access"] for r in ok(c.get("/v1/files/roots", headers=headers or {}))}


def test_household_sessions_reach_files_by_role(fid):
    setup_owner(fid)
    adult, child, guest = enrol(fid, "adult", "ana"), enrol(fid, "child", "kid"), enrol(fid, "guest", "gus")
    a, k, g = me(adult), me(child), me(guest)
    assert roots(adult) == {f"home:{a}": "rw", "shared": "rw"}
    assert roots(child) == {f"home:{k}": "rw", "shared": "r"}
    assert roots(guest) == {"shared": "r"}
    ok(adult.post("/v1/files/ops", headers=csrf(adult), json={"op": "mkdir", "root": f"home:{a}", "path": "/Docs"}))
    ok(adult.post("/v1/files/ops", headers=csrf(adult), json={"op": "mkdir", "root": "shared", "path": "/Media"}))
    r = child.post("/v1/files/ops", headers=csrf(child), json={"op": "mkdir", "root": "shared", "path": "/X"})
    assert r.status_code == 403
    assert [e["name"] for e in ok(child.get("/v1/files/list", params={"root": "shared", "path": "/"}))] == ["Media"]
    # A Home stays private: neither another person nor the owner's session reads it.
    assert child.get("/v1/files/list", params={"root": f"home:{a}", "path": "/"}).status_code == 403
    assert fid.get("/v1/files/list", params={"root": f"home:{a}", "path": "/"}).status_code == 403
    # The cookie session still needs its CSRF header on writes.
    r = adult.post("/v1/files/ops", json={"op": "mkdir", "root": f"home:{a}", "path": "/Y"})
    assert r.status_code == 403 and r.json()["reason"] == "csrf"


def test_identity_tokens_need_full_access_for_files(fid):
    setup_owner(fid)
    adult = enrol(fid, "adult", "ana")
    narrow = ok(adult.post("/v1/tokens", headers=csrf(adult), json={"name": "n", "scopes": ["nodes:read"]}), 201)
    r = fid.get("/v1/files/roots", headers={"Authorization": f"Bearer {narrow['one_time']['token']}"})
    assert r.status_code == 403 and r.json()["reason"] == "scope"
    full = ok(fid.post("/v1/tokens", headers=csrf(fid), json={"name": "f", "scopes": ["*"]}), 201)
    assert roots(fid, {"Authorization": f"Bearer {full['one_time']['token']}"}) == {f"home:{me(fid)}": "rw",
                                                                                   "shared": "rw"}
    # Static-file tokens keep v0 behaviour.
    assert "home:owner" in roots(fid, OWNER)


def test_files_approval_takes_the_passkey_step_up(fid, settings):
    setup_owner(fid)
    ok(fid.post("/v1/files/ops", headers=OWNER, json={"op": "mkdir", "root": "shared", "path": "/Media"}))
    first = ok(fid.post("/v1/files/grants", headers=OWNER, json=GRANT), 202)
    second = ok(fid.post("/v1/files/grants", headers=OWNER, json={**GRANT, "access": "rw"}), 202)
    key = SoftAuthenticator()
    register_passkey(fid, key)
    # Once an owner has a passkey, neither the static owner token nor a session approves without it.
    r = fid.post(f"/v1/files/requests/{first['id']}/approve", headers=OWNER)
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required"
    r = fid.post(f"/v1/files/requests/{first['id']}/approve", headers=csrf(fid))
    assert r.status_code == 401 and r.json()["reason"] == "step_up_required"
    opts = ok(fid.post(f"/v1/files/requests/{first['id']}/approve-options", headers=csrf(fid)))
    assert opts["plan_sha256"] == first["plan_sha256"]
    # A challenge issued for one request cannot approve another.
    r = fid.post(f"/v1/files/requests/{second['id']}/approve", headers=csrf(fid),
                 json={"webauthn": key.assert_(opts["challenge"], flat=True)})
    assert r.status_code == 401
    assert ok(fid.get(f"/v1/files/requests/{second['id']}", headers=OWNER))["state"] == "awaiting_approval"
    opts = ok(fid.post(f"/v1/files/requests/{first['id']}/approve-options", headers=csrf(fid)))
    done = ok(fid.post(f"/v1/files/requests/{first['id']}/approve", headers=csrf(fid),
                       json={"webauthn": key.assert_(opts["challenge"], flat=True), "plan_sha256": first["plan_sha256"]}))
    assert done["state"] == "succeeded" and done["approval"] == "passkey"
    # Only an owner gets a challenge; unknown requests are 404.
    adult = enrol(fid, "adult", "ana")
    assert adult.post(f"/v1/files/requests/{second['id']}/approve-options", headers=csrf(adult)).status_code == 403
    assert fid.post("/v1/files/requests/frq_NOPE/approve-options", headers=csrf(fid)).status_code == 404
