# SPDX-License-Identifier: Apache-2.0
"""The nightly lab walk's token (test/lab-walk, decision 2026-12-13): least privilege, enforced by the gateway.

The walk runs with an API token holding only the read scopes in lab_walk.WALK_SCOPES, 30 days, named
nightly-walk. The walk's own guard sends GET only; these tests prove the gateway also refuses every write
the token could try, and that GET /v1/me reports what the walk's start-up check needs.
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import pytest

from test_identity import csrf, idc, setup_owner  # noqa: F401 - idc is a pytest fixture

_SPEC = importlib.util.spec_from_file_location("lab_walk", Path(__file__).resolve().parents[2] / "test" / "lab-walk" / "lab_walk.py")
lab_walk = importlib.util.module_from_spec(_SPEC)
sys.modules["lab_walk"] = lab_walk
_SPEC.loader.exec_module(lab_walk)

# Writes a read-only token must never get through: the scope-gated ones across the gateway's areas.
WRITES = [
    ("POST", "/v1/tokens", {"name": "more"}),                        # mint a stronger token
    ("DELETE", "/v1/tokens/tok_x", None),
    ("POST", "/v1/actions", {"type": "app.install", "params": {"app": "notes"}}),
    ("POST", "/v1/actions/act_x/approve", {}),                       # approve anything
    ("PUT", "/v1/agents/kill-switch", {"on": True}),
    ("POST", "/v1/users", {"username": "x", "role": "adult"}),
    ("PUT", "/v1/instance/mode", {"mode": "console"}),
    ("PUT", "/v1/instance/name", {"name": "x"}),
    ("POST", "/v1/backups/runs", {}),
    ("POST", "/v1/automation/resume", {}),
]


def walk_token(c) -> tuple[dict, str]:
    setup_owner(c)
    r = c.post("/v1/tokens", json={"name": lab_walk.TOKEN_NAME, "principal": "self",
                                   "scopes": list(lab_walk.WALK_SCOPES), "expires_in_days": 30}, headers=csrf(c))
    assert r.status_code == 201, r.text
    return r.json(), r.json()["one_time"]["token"]


def test_the_walk_scopes_can_be_minted_and_are_exactly_the_read_scopes(idc):
    from onemind_core.scope_rules import BASE_SCOPES

    assert set(lab_walk.WALK_SCOPES) == {s for s in BASE_SCOPES if s.endswith(":read")}
    made, _ = walk_token(idc)
    assert sorted(made["scopes"]) == sorted(lab_walk.WALK_SCOPES)


def test_a_write_call_with_the_walk_token_is_refused(idc):
    _, token = walk_token(idc)
    bearer = {"Authorization": f"Bearer {token}"}
    idc.cookies.clear()  # only the token speaks, never the owner's session cookie
    for method, path, body in WRITES:
        r = idc.request(method, path, headers=bearer, **({} if body is None else {"json": body}))
        assert r.status_code in (401, 403), f"{method} {path} answered {r.status_code}: {r.text[:200]}"
    assert idc.get("/v1/instance", headers=bearer).status_code == 200  # and it still reads


def test_me_tells_the_walk_it_is_least_privilege(idc):
    _, token = walk_token(idc)
    idc.cookies.clear()
    me = idc.get("/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200, me.text
    lab_walk.check_least_privilege(me.json())  # does not raise


def test_an_owner_token_with_full_rights_stops_the_walk(idc):
    setup_owner(idc)
    r = idc.post("/v1/tokens", json={"name": lab_walk.TOKEN_NAME, "expires_in_days": 30}, headers=csrf(idc))
    assert r.status_code == 201, r.text
    idc.cookies.clear()
    me = idc.get("/v1/me", headers={"Authorization": f"Bearer {r.json()['one_time']['token']}"}).json()
    try:
        lab_walk.check_least_privilege(me)
    except lab_walk.NotLeastPrivilege as e:
        assert "can do more than read" in str(e)
    else:
        raise AssertionError("a full owner token must stop the walk")


@pytest.mark.xfail(strict=True, reason=(
    "Known gap (lab walk review, 2026-12-13): self-service routes (scope None in identity/scopes.py, e.g. "
    "/v1/auth/*, PATCH /v1/me, PUT /v1/me/*, notifications read/ack) check who the person is, not the token's "
    "scopes, so a read-only API token still reaches about 45 write handlers. The walk's own GET-only guard covers "
    "it today. When the gateway refuses these for a token without a write scope, this test passes: remove xfail."))
def test_no_write_route_opens_for_a_read_only_token(idc):
    _, token = walk_token(idc)
    idc.cookies.clear()
    bearer = {"Authorization": f"Bearer {token}"}
    unlocked = []
    for route in idc.app.routes:
        for method in sorted((getattr(route, "methods", None) or set()) - {"GET", "HEAD", "OPTIONS"}):
            path = re.sub(r"\{[^}]+\}", "x", route.path)
            if idc.request(method, path, json={}).status_code not in (401, 403):
                continue  # open to anyone (sign-in, setup, rescue): not something the token adds
            if idc.request(method, path, json={}, headers=bearer).status_code not in (401, 403):
                unlocked.append(f"{method} {route.path}")
    assert unlocked == []
