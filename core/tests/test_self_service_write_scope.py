# SPDX-License-Identifier: Apache-2.0
"""Self-service write routes need a write scope on an API token (identity/scopes.py may_write_self).

Routes registered with scope None (/v1/auth/*, PATCH /v1/me, PUT /v1/me/*, ...) let the handler check the person.
An API token is also checked here: one holding only read scopes, or only the narrowed grants of the reader and
requester bundles, is refused on every write method of those routes. The person's own sessions (the dashboard
cookie, the phone and desktop apps' bearer session, `onemind login --username`) keep their role's rights.
"""
from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from onemind_core.identity import scopes as sc
from onemind_core.identity.service import SAFE_METHODS
from onemind_core.scope_rules import BASE_SCOPES, allowed_for_kind
from test_identity import PASSWORD, LOCAL_PEER, csrf, idc, setup_owner  # noqa: F401 - idc is a pytest fixture
from test_plugin_tools import tools  # noqa: F401 - pytest fixture
from test_plugin_workload import plugin_settings  # noqa: F401 - pytest fixture

# Every read scope a person's API token can hold: the nightly lab walk's token (test/lab-walk).
READ_ONLY = sorted(s for s in BASE_SCOPES if s.endswith(":read") and allowed_for_kind(s, "person"))
WRITE_METHODS = ("POST", "PUT", "PATCH", "DELETE")


def mint(c: TestClient, scopes: list[str] | None = None, principal: object = "self", name: str = "t") -> str:
    body: dict = {"name": name, "principal": principal, "expires_in_days": 30}
    if scopes is not None:
        body["scopes"] = scopes
    r = c.post("/v1/tokens", json=body, headers=csrf(c))
    assert r.status_code == 201, r.text
    return r.json()["one_time"]["token"]


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def concrete(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "x", path)


def self_service_writes(app) -> list[tuple[str, str]]:
    """(method, concrete path) of every mounted write route a read-only token passed the scope table on before the
    fix: those it leaves to the handler (scope None) and those a read scope opens. POST /mcp carries reads."""
    out = []
    for route in app.routes:
        for method in sorted((getattr(route, "methods", None) or set()) - SAFE_METHODS):
            path = concrete(route.path)
            need = sc.required_scopes(method, path)
            if not sc.handler_checked_write(method, path) and (need is None or any(map(sc.is_read_scope, need))):
                out.append((method, path))
    return out


def family(path: str) -> str:
    """A route family: /v1/auth/screen/lock -> /v1/auth/screen, /v1/me/map-scenes -> /v1/me/map-scenes."""
    parts = path.strip("/").split("/")
    return "/" + "/".join(parts[:3])


def anon(c: TestClient) -> TestClient:
    return TestClient(c.app, client=LOCAL_PEER)


def denied_for_scope(r) -> bool:
    return r.status_code == 403 and r.json().get("error") == "permission_denied"


# ---- the rule itself -------------------------------------------------------------------------------------

@pytest.mark.parametrize("granted, ok", [
    (["*"], True),
    (["notifications:write"], True),
    (["files:use"], True),
    (["instance:read", "data:write"], True),
    (READ_ONLY, False),
    (list(sc.BUNDLES["reader"]), False),
    (list(sc.expand(["requester"])), False),          # narrowed grants only: actions:request:<type>, ...:own
    (["events:write:own"], False),
    ([], False),
])
def test_may_write_self(granted, ok):
    assert sc.may_write_self(granted) is ok


# ---- read-only and narrowed tokens -----------------------------------------------------------------------

def test_no_write_route_opens_for_a_read_only_token(idc):
    """The lab walk's gap (GHSA-m356-822w-276x): every write route that refuses an anonymous caller also refuses
    a token holding every read scope. Was 45 routes before the fix."""
    setup_owner(idc)
    token = mint(idc, READ_ONLY)
    outsider = anon(idc)
    unlocked = []
    for route in idc.app.routes:
        for method in sorted((getattr(route, "methods", None) or set()) - SAFE_METHODS):
            path = concrete(route.path)
            if sc.handler_checked_write(method, path):
                continue  # checked per call by its handler (MCP tools, plugin read tools, signing out): see below
            if outsider.request(method, path, json={}).status_code not in (401, 403):
                continue  # open to anyone (sign-in, setup, rescue): not something the token adds
            if outsider.request(method, path, json={}, headers=bearer(token)).status_code not in (401, 403):
                unlocked.append(f"{method} {route.path}")
    assert unlocked == [], "\n".join(unlocked)


def test_every_self_service_write_family_refuses_a_read_only_token_and_audits_it(idc, settings):
    from test_identity import audit_events

    setup_owner(idc)
    token = mint(idc, READ_ONLY)
    outsider = anon(idc)
    writes = self_service_writes(idc.app)
    families: dict[str, tuple[str, str]] = {}
    for method, path in writes:
        families.setdefault(family(path), (method, path))
    assert len(families) >= 15, sorted(families)  # the families this covers; a new one is checked by the loop below
    for method, path in writes:
        if outsider.request(method, path, json={}).status_code not in (401, 403):
            continue  # open to anyone (sign-in, setup, rescue): not something the token adds
        r = outsider.request(method, path, json={}, headers=bearer(token))
        if r.status_code == 401:
            continue  # the route takes its own credential (invite, contact proof, WOPI token), never an API token
        assert denied_for_scope(r), f"{method} {path}: {r.status_code} {r.text[:200]}"
    reasons = [e for e in audit_events(settings) if e["event"] == "authz.denied"
               and e["data"].get("payload", {}).get("write_scope") == "missing"]
    assert {family(e["data"]["payload"]["attempted"].split(" ", 1)[1]) for e in reasons} >= {
        "/v1/me/map-scenes", "/v1/notifications/read-all", "/v1/auth/screen", "/v1/me", "/v1/auth/app-session"}


# The five that answered 2xx to an empty body before the fix, as a read-only token, its owner's PAT and session.
NAMED = [
    ("PUT", "/v1/me/map-scenes", {"scenes": []}),
    ("POST", "/v1/notifications/read-all", None),
    ("POST", "/v1/auth/screen/lock", None),
    ("PATCH", "/v1/me", {"display_name": "Zeus D"}),
    ("POST", "/v1/auth/app-session", None),
]


@pytest.mark.parametrize("method, path, body", NAMED, ids=[f"{m} {p}" for m, p, _ in NAMED])
def test_the_routes_that_answered_2xx_now_refuse_a_read_only_token(idc, method, path, body):
    setup_owner(idc)
    token = mint(idc, READ_ONLY)
    r = anon(idc).request(method, path, json=body if body is not None else {}, headers=bearer(token))
    assert denied_for_scope(r), r.text


@pytest.mark.parametrize("method, path, body", NAMED, ids=[f"{m} {p}" for m, p, _ in NAMED])
def test_an_owner_token_with_write_rights_still_reaches_them(idc, method, path, body):
    setup_owner(idc)
    token = mint(idc)  # no scopes: the owner's own (*)
    r = anon(idc).request(method, path, json=body if body is not None else {}, headers=bearer(token))
    assert r.status_code < 400, f"{r.status_code} {r.text[:200]}"


def test_a_reader_agent_token_cannot_write_through_self_service(idc):
    setup_owner(idc)
    token = mint(idc, principal={"kind": "agent", "id": "agent:helper"})  # default: the reader bundle (F-15)
    outsider = anon(idc)
    for method, path in self_service_writes(idc.app):
        if outsider.request(method, path, json={}).status_code not in (401, 403):
            continue  # open to anyone
        r = outsider.request(method, path, json={}, headers=bearer(token))
        assert r.status_code in (401, 403), f"{method} {path}: {r.status_code} {r.text[:200]}"


def test_a_token_with_one_write_scope_still_writes_self_service(idc):
    """The rule asks for any broad write scope, so a token made for one job keeps the self-service routes it used."""
    setup_owner(idc)
    token = mint(idc, ["instance:read", "notifications:read", "notifications:write"])
    r = anon(idc).post("/v1/notifications/read-all", headers=bearer(token))
    assert r.status_code < 400, r.text


def test_a_read_only_token_still_reads_self_service(idc):
    setup_owner(idc)
    token = mint(idc, READ_ONLY)
    outsider = anon(idc)
    assert outsider.get("/v1/me", headers=bearer(token)).status_code == 200
    assert outsider.get("/v1/me/map-scenes", headers=bearer(token)).status_code == 200


def test_the_handler_checked_writes_are_exactly_these_three(idc):
    """The only write-method routes a read-only token still enters, each checking every call itself."""
    entered = sorted({f"{m} {r.path}" for r in idc.app.routes
                      for m in (getattr(r, "methods", None) or set()) - SAFE_METHODS
                      if sc.handler_checked_write(m, concrete(r.path))})
    assert entered == ["DELETE /v1/auth/sessions/{session_id}", "POST /mcp",
                       "POST /v1/plugins/{plugin_id}/tools/{tool_name}"]


def test_self_service_refusal_tells_the_caller_to_sign_in(idc):
    setup_owner(idc)
    r = anon(idc).patch("/v1/me", json={"display_name": "x"}, headers=bearer(mint(idc, READ_ONLY)))
    assert r.status_code == 403 and r.json()["reason"] == "session_required", r.text


# ---- the three handler-checked write routes refuse a limited token's writes ------------------------------

def test_mcp_refuses_a_write_tool_to_a_reader_token(idc):
    """POST /mcp stays open to a reader-bundle token for reads; a tool that files a request is refused and no
    action is created."""
    setup_owner(idc)
    token = mint(idc, principal={"kind": "agent", "id": "agent:reader"})  # the reader bundle
    h = {**bearer(token), "Accept": "application/json, text/event-stream"}
    out = anon(idc)
    listed = out.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, headers=h)
    assert listed.status_code == 200 and "request_action" not in {t["name"] for t in listed.json()["result"]["tools"]}
    r = out.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
        "name": "request_action", "arguments": {"type": "app.install", "app_id": "whoami", "reason": "x"}}}, headers=h)
    body = r.json()
    assert r.status_code in (200, 403), r.text
    assert "error" in body or body.get("result", {}).get("isError") is True, r.text
    assert idc.get("/v1/actions").json() == [], "a refused tool call must not file an action"


def test_plugin_write_tools_refuse_a_read_only_owner_token(tools):
    """POST /v1/plugins/{id}/tools/{tool} with the owner's read-only token: a read tool runs, a writing or
    destructive tool is refused and nothing is filed or sent to the plugin."""
    from test_plugin_tools import call as tool_call

    client, calls, _ = tools
    setup_owner(client)
    token = mint(client, READ_ONLY)
    h = bearer(token)
    out = anon(client)
    before = len(calls)
    assert tool_call(out, "status", headers=h).status_code == 200
    assert len(calls) == before + 1
    for name in ("change", "erase"):
        r = tool_call(out, name, headers=h)
        assert r.status_code == 403 and r.json()["error"] == "permission_denied", (name, r.text)
    assert len(calls) == before + 1
    assert not [a for a in client.get("/v1/actions", headers=csrf(client)).json() if a["type"] == "plugin.invoke"]


def test_a_limited_token_ends_none_of_its_persons_sessions(idc, settings):
    """A token has no sign-in of its own: a read-only token (and the reader bundle) ends no session, neither the
    owner's dashboard session nor the phone's, and cannot tell existing ids from made-up ones."""
    from test_identity import audit_events

    setup_owner(idc)
    phone = anon(idc)
    signed = phone.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD, "client": "app"})
    assert signed.status_code == 200, signed.text
    phone_h = bearer(signed.json()["access_token"])
    mine = idc.get("/v1/me").json()["session"]["id"]
    phone_sid = phone.get("/v1/me", headers=phone_h).json()["session"]["id"]
    out = anon(idc)
    for scopes in (READ_ONLY, ["reader"]):
        h = bearer(mint(idc, scopes))
        for sid in (mine, phone_sid, "ses_made_up"):
            r = out.delete(f"/v1/auth/sessions/{sid}", headers=h)
            assert r.status_code == 404, (scopes[:1], sid, r.text)
    assert idc.get("/v1/me").status_code == 200                        # the dashboard is still signed in
    assert phone.get("/v1/me", headers=phone_h).status_code == 200      # and so is the phone
    assert any(e["event"] == "authz.denied" and e["data"].get("payload", {}).get("attempted") == "revoke a session"
               for e in audit_events(settings))


def test_a_token_with_write_rights_still_ends_its_persons_session(idc):
    setup_owner(idc)
    phone = anon(idc)
    signed = phone.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD, "client": "app"})
    phone_h = bearer(signed.json()["access_token"])
    phone_sid = phone.get("/v1/me", headers=phone_h).json()["session"]["id"]
    r = anon(idc).delete(f"/v1/auth/sessions/{phone_sid}", headers=bearer(mint(idc)))  # the owner's own (*)
    assert r.status_code == 204, r.text
    assert phone.get("/v1/me", headers=phone_h).status_code == 401


def test_a_requester_agent_token_still_files_its_own_types_over_mcp(idc, settings):
    """The requester bundle's narrowed grants (actions:request:app.install, actions:request:app.remove) still file
    their own request types through MCP request_action, at this fix; another type is refused. REST POST
    /v1/actions names only the broad actions:request, so a narrowed token was already refused there before this
    fix (scope table, reason "scope"), and still is, not by the new write check."""
    from test_identity import audit_events

    setup_owner(idc)
    token = mint(idc, ["requester"], principal={"kind": "agent", "id": "agent:asker"})
    h = {**bearer(token), "Accept": "application/json, text/event-stream"}
    out = anon(idc)

    def ask(typ: str, n: int):
        return out.post("/mcp", json={"jsonrpc": "2.0", "id": n, "method": "tools/call", "params": {
            "name": "request_action", "arguments": {"type": typ, "app_id": "whoami", "reason": "asked"}}}, headers=h)

    r = ask("app.install", 1)
    assert r.status_code == 200 and not r.json().get("result", {}).get("isError"), r.text
    filed = [a for a in idc.get("/v1/actions").json() if a["type"] == "app.install"]
    assert len(filed) == 1 and filed[0]["state"] == "awaiting_approval", filed
    assert filed[0]["requested_by"]["id"] == "agent:asker"
    r = ask("app.start", 2)
    assert "error" in r.json() or r.json().get("result", {}).get("isError") is True, r.text
    assert [a["type"] for a in idc.get("/v1/actions").json()] == ["app.install"]
    rest = out.post("/v1/actions", json={"type": "app.install", "params": {"app_id": "whoami"},
                                          "idempotency_key": "k-rest"}, headers=bearer(token))
    assert rest.status_code == 403, rest.text
    denied = [e["data"].get("payload", {}) for e in audit_events(settings) if e["event"] == "authz.denied"]
    denied = [d for d in denied if d.get("attempted") == "POST /v1/actions"]
    assert denied and denied[-1].get("reason") == "scope" and "write_scope" not in denied[-1], denied


# ---- the person's own sessions keep working --------------------------------------------------------------

def test_the_owners_dashboard_session_still_uses_every_named_route(idc):
    setup_owner(idc)
    for method, path, body in NAMED:
        r = idc.request(method, path, json=body if body is not None else {}, headers=csrf(idc))
        assert r.status_code < 400, f"{method} {path}: {r.status_code} {r.text[:200]}"


def test_the_phone_app_session_still_writes_self_service(idc):
    """#1726: the phone signs in with POST /v1/auth/login, client "app", and uses the bearer session it gets."""
    setup_owner(idc)
    phone = anon(idc)
    r = phone.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD, "client": "app"},
                   headers={"OneMind-Install-Id": "ins_phone_1"})
    assert r.status_code == 200, r.text
    h = bearer(r.json()["access_token"])
    assert phone.patch("/v1/me", json={"display_name": "Zeus P"}, headers=h).status_code == 200
    assert phone.post("/v1/notifications/read-all", headers=h).status_code < 400
    assert phone.put("/v1/me/map-scenes", json={"scenes": []}, headers=h).status_code < 400
    assert phone.post("/v1/auth/app-session", headers=h).status_code < 400
    refreshed = phone.post("/v1/auth/refresh", json={"refresh_token": r.json()["refresh_token"]})
    assert refreshed.status_code == 200, refreshed.text
    assert phone.patch("/v1/me", json={"display_name": "Zeus Q"},
                       headers=bearer(refreshed.json()["access_token"])).status_code == 200


def test_an_adults_own_default_token_keeps_self_service(idc):
    """A person token minted without scopes holds the person's role scopes; an adult's include writes."""
    from test_identity import enrol

    setup_owner(idc)
    adult = enrol(idc, "adult", "ana")
    made = adult.post("/v1/tokens", json={"name": "laptop", "principal": "self"}, headers=csrf(adult))
    assert made.status_code == 201, made.text
    tok = made.json()["one_time"]["token"]
    out = anon(idc)
    assert out.patch("/v1/me", json={"display_name": "Ana B"}, headers=bearer(tok)).status_code == 200
    assert out.post("/v1/notifications/read-all", headers=bearer(tok)).status_code < 400


def test_a_narrowed_write_the_route_names_still_counts(idc):
    """POST /v1/plugins/{id}/tools/{tool} asks for apps:read or actions:request:plugin.invoke: a token narrowed to
    that one request type passes the write check (the handler then checks the plugin and tool)."""
    setup_owner(idc)
    token = mint(idc, ["apps:read", "actions:request:plugin.invoke"], principal={"kind": "agent", "id": "agent:tool"})
    r = anon(idc).post("/v1/plugins/x/tools/y", json={}, headers=bearer(token))
    assert not (r.status_code == 403 and r.json().get("error") == "permission_denied"), r.text


def test_mcp_reads_over_post_are_not_writes(idc):
    """JSON-RPC rides POST /mcp; a read-only agent keeps listing and calling its read tools."""
    setup_owner(idc)
    token = mint(idc, principal={"kind": "agent", "id": "agent:reader"})  # the reader bundle
    r = anon(idc).post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                       headers={**bearer(token), "Accept": "application/json, text/event-stream"})
    assert r.status_code == 200, r.text
