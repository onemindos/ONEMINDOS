# SPDX-License-Identifier: Apache-2.0
"""A browser sign-in opens installed apps, and a signed-in page can lock itself (WO-79's half on the hub).

The app cookie of a browser sign-in holds the session's id, sealed (appsession.py). Every use of it is checked again
by one function (IdentityService.app_session): the sign-in, the per-app sharing check, and connections already open."""

from __future__ import annotations

import asyncio
import json
import threading
import time

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from starlette.requests import Request
from starlette.websockets import WebSocketDisconnect

from conftest import OWNER
from onemind_core import proxy as proxy_module
from onemind_core.appsession import COOKIE, COOKIE_WITHOUT_TLS, PREFIX, SealedSession
from onemind_core.errors import ApiError
from onemind_core.identity.crypto import sha256_hex
from onemind_core.identity.models import SessionRow, UserRow, utc
from onemind_core.identity.screenlock import OPEN_WHEN_LOCKED
from onemind_core.proxy import AppRoute, is_identity_cookie
from test_events_live_recheck import Streaming, assert_revoked, wait_open
from test_identity import (  # noqa: F401 - idc is a pytest fixture
    LOCAL_PEER, PASSWORD, SoftAuthenticator, audit_events, csrf, enrol, idc, new_session_client, register_passkey,
    setup_owner, stepped,
)
from test_proxy import upstream_port  # noqa: F401 - pytest fixture
from test_screen_lock import BOX, owner_with_totp, screen, sign_in  # noqa: F401 - screen is a pytest fixture

APP = "whoami"
NEW_PASSWORD = "quite another passphrase"
LOCK = "/v1/auth/session/lock"


def wire(app, port: int) -> None:
    """Install the app for the proxy: its upstream is the real HTTP and WebSocket server of test_proxy.py."""
    app.state.app_proxy.route_for = lambda _: AppRoute(app_id=APP, host="127.0.0.1", port=port, access="signed_in", name="Who")


@pytest.fixture
def hub(idc, upstream_port, monkeypatch):  # noqa: F811
    monkeypatch.setattr(proxy_module, "SIGN_IN_CHECK_S", 0.05)
    setup_owner(idc)
    wire(idc.app, upstream_port)
    return idc


def box_domain(c: TestClient) -> str:
    return c.app.state.app_proxy.box_domains[0]


def app_host(c: TestClient) -> str:
    return f"{APP}.{box_domain(c)}"


def rows(c: TestClient):
    return c.app.state.identity.repo


def session_id(c: TestClient) -> str:
    me = c.get("/v1/me")
    assert me.status_code == 200, me.text
    return me.json()["session"]["id"]


def open_app(c: TestClient, headers: dict | None = None) -> str:
    """What the page does before it opens an app: ask for the app cookie. Returns the Cookie header for app hosts."""
    r = c.post("/v1/auth/app-session", headers={**(csrf(c) if headers is None else headers), "Host": box_domain(c)})
    assert r.status_code == 204, r.text
    set_cookie = r.headers["set-cookie"]
    assert "HttpOnly" in set_cookie and "Secure" in set_cookie and f"Domain={box_domain(c)}" in set_cookie
    return set_cookie.split(";", 1)[0]


def sealed_cookie(c: TestClient, sid: str) -> str:
    """The same cookie, made now, without a request that would count as use of the session."""
    sessions = c.app.state.app_sessions
    return f"{sessions.cookie}={sessions.mint(SealedSession(sid), box_domain(c))[0]}"


def ask(c: TestClient, cookie: str, method: str = "GET", path: str = "/page", peer=LOCAL_PEER, **headers):
    return TestClient(c.app, client=peer).request(method, path, headers={"Host": app_host(c), "Cookie": cookie, **headers})


def socket(c: TestClient, cookie: str):
    host = app_host(c)
    return TestClient(c.app, client=LOCAL_PEER).websocket_connect(
        "/ws", headers={"host": host, "Origin": f"http://{host}", "Cookie": cookie})


def assert_closed(ws) -> None:
    with pytest.raises(WebSocketDisconnect) as closed:
        ws.receive_text()
    assert closed.value.code == 1008


def shared(c: TestClient, cookie: str, person, path: str = "lan") -> bool:
    return c.app.state.app_proxy.shared(person, APP, {"cookie": cookie}, path)


def decide(c: TestClient, cookie: str, path: str = "lan"):
    return c.app.state.app_proxy.decide({"host": app_host(c), "cookie": cookie}, APP, path)


# ---- opening an app ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("sign_in_as", ["browser", "token"])
def test_an_installed_app_opens_reloads_changes_and_keeps_a_socket(hub, sign_in_as):
    if sign_in_as == "browser":
        cookie = open_app(hub)
    else:
        r = new_session_client(hub).post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD, "client": "app"})
        cookie = open_app(hub, {"Authorization": f"Bearer {r.json()['access_token']}"})
    person = hub.get("/v1/me").json()["principal"]["id"]
    for _ in range(2):  # open, then reload
        r = ask(hub, f"{cookie}; theme=dark")
        assert r.status_code == 200, r.text
        assert r.json()["headers"]["x-onemind-principal"] == f"person:{person}"
        assert r.json()["headers"]["cookie"] == "theme=dark"  # the app never sees the sign-in
    change = ask(hub, cookie, "POST", "/save", Origin=f"http://{app_host(hub)}")
    assert change.status_code == 200 and change.json()["method"] == "POST"
    assert ask(hub, cookie, "POST", "/save", Origin="http://other.example").status_code == 403
    with socket(hub, cookie) as ws:
        assert ws.receive_json()["principal"] == f"person:{person}"
        time.sleep(0.2)  # checked again a few times, and still open
        ws.send_text("hi")
        assert ws.receive_text() == "echo:hi"


def test_without_the_csrf_header_or_a_sign_in_nothing_is_set(hub):
    for sent, status in ({}, 403), ({"OneMind-CSRF": "wrong"}, 403):
        r = hub.post("/v1/auth/app-session", headers={**sent, "Host": box_domain(hub)})
        assert r.status_code == status and r.json()["reason"] == "csrf" and "set-cookie" not in r.headers
    r = new_session_client(hub).post("/v1/auth/app-session", headers={**csrf(hub), "Host": box_domain(hub)})
    assert r.status_code == 401 and "set-cookie" not in r.headers


def test_an_empty_credential_cannot_be_made_or_opened(hub):
    sessions = hub.app.state.app_sessions
    for nothing in "", SealedSession(""):
        with pytest.raises(ValueError):
            sessions.mint(nothing, None)
    from onemind_core import appsession

    for body in ({"t": ""}, {"s": ""}, {}, {"t": "om_ses_x", "s": "ses_x"}):  # what this box never seals
        raw = json.dumps({**body, "d": None, "e": int(sessions._now()) + 60, "j": "1"}).encode()
        value = PREFIX + appsession._b64(b"0" * 12 + sessions._aead.encrypt(b"0" * 12, raw, appsession._AAD))
        assert sessions.credential(value) is None


def test_what_is_sealed_is_the_session_id_and_nothing_a_browser_holds(hub):
    name, _, value = open_app(hub).partition("=")
    assert name == hub.app.state.app_sessions.cookie
    body = hub.app.state.app_sessions._open(value)
    assert set(body) == {"s", "d", "e", "j"} and body["s"] == session_id(hub)
    row = rows(hub).get(SessionRow, body["s"])
    for secret in hub.cookies.get("onemind_session"), hub.cookies.get("onemind_csrf"), row.secret_hash, row.csrf_hash:
        assert secret and secret not in json.dumps(body)


def test_a_session_id_is_never_a_sign_in(hub):
    sid, raw = session_id(hub), hub.cookies.get("onemind_session")
    sealed = open_app(hub).partition("=")[2]
    name = hub.app.state.app_sessions.cookie
    nobody = new_session_client(hub)
    for value in sid, sealed:
        assert nobody.get("/v1/me", headers={"Authorization": f"Bearer {value}"}).status_code == 401
        assert nobody.get("/v1/me", headers={"Cookie": f"onemind_session={value}"}).status_code == 401
        assert nobody.get("/page", headers={"Host": app_host(hub), "Authorization": f"Bearer {value}"}).status_code == 401
    for value in sid, raw, PREFIX + sid:  # nor is the browser's own cookie an app cookie
        assert ask(hub, f"{name}={value}").status_code == 401
        assert ask(hub, f"onemind_session={value}").status_code == 401


# ---- what closes it, one line of the order each ---------------------------------------------------------------
def _signed_out(owner, person, clock):
    assert person.post("/v1/auth/logout", headers=csrf(person)).status_code == 204


def _revoked(owner, person, clock):
    assert owner.delete(f"/v1/auth/sessions/{session_id(person)}", headers=csrf(owner)).status_code == 204


def _idle_72_hours(owner, person, clock):
    clock.advance(72 * 3600)


def _older_than_30_days(owner, person, clock):
    for _ in range(14):
        clock.advance(2 * 24 * 3600)
        assert person.get("/v1/me").status_code == 200  # used every two days, so never idle
    clock.advance(2 * 24 * 3600 + 1)


def _account_disabled(owner, person, clock):
    uid = person.get("/v1/me").json()["principal"]["id"]
    assert owner.post(f"/v1/users/{uid}/disable", headers=csrf(owner)).status_code == 200


def _password_changed(owner, person, clock):
    other = new_session_client(person)
    assert other.post("/v1/auth/login", json={"username": "ana", "password": PASSWORD}).status_code == 200
    assert other.post("/v1/auth/password", headers=csrf(other),
                      json={"current_password": PASSWORD, "new_password": NEW_PASSWORD}).status_code == 204


def _credentials_changed(owner, person, clock):
    uid = person.get("/v1/me").json()["principal"]["id"]
    rows(owner).update(UserRow, [UserRow.id == uid], {"credential_revision": 99})


def _setup_not_finished(owner, person, clock):
    uid = person.get("/v1/me").json()["principal"]["id"]
    rows(owner).update(UserRow, [UserRow.id == uid], {"setup_pending": True})


@pytest.mark.parametrize("ends", [
    _signed_out, _revoked, _idle_72_hours, _older_than_30_days, _account_disabled, _password_changed,
    _credentials_changed, _setup_not_finished,
], ids=lambda f: f.__name__.strip("_"))
def test_what_ends_a_browser_sign_in_closes_its_apps(hub, clock, ends):
    ana = enrol(hub, "adult", "ana")
    sid = session_id(ana)
    who = hub.app.state.identity.principal_for(rows(hub).get(UserRow, rows(hub).get(SessionRow, sid).user_id))
    assert decide(hub, sealed_cookie(hub, sid))[0] == 204 and shared(hub, sealed_cookie(hub, sid), who)
    before = open_app(ana)
    ends(hub, ana, clock)
    # A credential whose own hour still runs, so that only the sign-in can be what closes the app.
    cookie = sealed_cookie(hub, sid)
    assert decide(hub, cookie)[0] == 401 and not shared(hub, cookie, who)
    for value in before, cookie:
        assert ask(hub, value).status_code == 401


def test_a_password_only_sign_in_opens_apps_at_home_only(hub):
    cookie, who = open_app(hub), hub.app.state.identity.principal_for(rows(hub).get(UserRow, hub.get("/v1/me").json()["principal"]["id"]))
    assert decide(hub, cookie, "lan")[0] == 204 and shared(hub, cookie, who, "lan")
    for path in "mesh", "public", "tor", "pod", "unknown":
        assert decide(hub, cookie, path)[0] == 401 and not shared(hub, cookie, who, path), path


def test_an_app_the_owner_no_longer_shares_closes(hub):
    guest = enrol(hub, "guest", "gus")
    uid = guest.get("/v1/me").json()["principal"]["id"]
    assert ask(hub, open_app(guest)).status_code == 404  # not shared yet: as if it did not exist
    assert stepped(hub, "PUT", f"/v1/apps/{APP}/access", json={"people": [uid]}).status_code == 200
    cookie = open_app(guest)
    assert ask(hub, cookie).status_code == 200
    with socket(hub, cookie) as ws:
        ws.receive_json()
        assert stepped(hub, "PUT", f"/v1/apps/{APP}/access", json={"people": []}).status_code == 200
        assert_closed(ws)
    assert ask(hub, cookie).status_code == 404


def test_the_box_screens_lock_closes_the_apps_of_that_screen(screen, upstream_port):  # noqa: F811
    app, lan, _ = screen
    owner_with_totp(app, lan)
    wire(app, upstream_port)
    box = sign_in(app, BOX)
    cookie, elsewhere = open_app(box), open_app(lan)
    assert ask(lan, cookie).status_code == ask(lan, elsewhere).status_code == 200
    who = app.state.identity.principal_for(rows(lan).get(UserRow, lan.get("/v1/me").json()["principal"]["id"]))
    assert TestClient(app, client=BOX).post("/v1/auth/screen/lock").status_code == 200
    assert ask(lan, cookie).status_code == 401 and not shared(lan, cookie, who)
    assert ask(lan, elsewhere).status_code == 200  # another browser is not the screen's
    assert TestClient(app, client=BOX).post("/v1/auth/screen/unlock", json={"password": PASSWORD}).status_code == 200
    assert ask(lan, cookie).status_code == 200


# ---- connections that are already open --------------------------------------------------------------------------
@pytest.mark.parametrize("ends", [_signed_out, _revoked, _account_disabled, _password_changed],
                         ids=lambda f: f.__name__.strip("_"))
def test_an_open_socket_closes_when_the_sign_in_ends(hub, clock, ends):
    ana = enrol(hub, "adult", "ana")
    with socket(hub, open_app(ana)) as ws:
        ws.receive_json()
        ends(hub, ana, clock)
        assert_closed(ws)


def test_clearing_the_app_cookie_closes_its_socket(hub):
    cookie = open_app(hub)
    with socket(hub, cookie) as ws:
        ws.receive_json()
        r = new_session_client(hub).delete("/v1/auth/app-session", headers={"Host": box_domain(hub), "Cookie": cookie})
        assert r.status_code == 204
        assert_closed(ws)


def test_a_running_answer_stops_when_the_sign_in_ends(hub):
    cookie, got = open_app(hub), []
    assert "line39" in ask(hub, cookie, path="/feed").text  # to the end while signed in
    reader = threading.Thread(target=lambda: got.append(ask(hub, cookie, path="/feed").text))
    reader.start()
    time.sleep(0.4)
    assert hub.post("/v1/auth/logout", headers=csrf(hub)).status_code == 204
    reader.join(10)
    assert got and "line0" in got[0] and "line39" not in got[0]


def _exchange(c: TestClient, cookie: str, path: str, method: str = "GET", *, then, more=None) -> tuple[list[dict], float]:
    """One request straight to the app (ASGI), so the test decides when a byte moves. `then` runs once the request is on
    its way; `more` is the upload that never ends. Returns what the hub sent, and how long it took after `then`."""
    host, sent, clock = app_host(c), [], {}

    async def run():
        moving = asyncio.Event()
        fed = 0

        async def receive():
            nonlocal fed
            if more is None:
                fed += 1
                if fed > 1:
                    await asyncio.Event().wait()  # the client stays
                moving.set()
                return {"type": "http.request", "body": b"", "more_body": False}
            fed += 1
            if fed > 2:
                moving.set()
                await asyncio.Event().wait()  # the rest of the upload never comes
            return {"type": "http.request", "body": more, "more_body": True}

        async def send(message):
            sent.append(message)

        async def end():
            await moving.wait()
            await asyncio.sleep(0.2)
            clock["from"] = time.monotonic()
            await asyncio.to_thread(then)

        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "http",
                 "path": path, "raw_path": path.encode(), "query_string": b"", "client": LOCAL_PEER,
                 "server": ("testserver", 80), "state": {},
                 "headers": [(b"host", host.encode()), (b"cookie", cookie.encode()), (b"origin", f"http://{host}".encode()),
                             *([(b"transfer-encoding", b"chunked")] if more is not None else [])]}
        ending = asyncio.ensure_future(end())
        await asyncio.wait_for(c.app(scope, receive, send), 10)
        clock["to"] = time.monotonic()
        await ending

    asyncio.run(run())
    return sent, clock["to"] - clock["from"]


@pytest.mark.parametrize("path, method, more", [("/quiet", "GET", None), ("/slow", "GET", None), ("/save", "POST", b"x" * 1024)],
                         ids=["a quiet stream", "an app that has not answered", "a slow upload"])
def test_a_connection_with_no_traffic_ends_with_the_sign_in(hub, path, method, more):
    cookie = open_app(hub)

    def sign_out():
        assert hub.post("/v1/auth/logout", headers=csrf(hub)).status_code == 204

    sent, took = _exchange(hub, cookie, path, method, then=sign_out, more=more)
    assert took < 1.5  # /slow answers after two seconds, the others much later or never
    body = b"".join(m.get("body", b"") for m in sent)
    if path == "/quiet":
        assert sent[0]["status"] == 200 and b"line0" in body and b"late" not in body
        assert all(m.get("more_body") for m in sent[1:])  # never finished: the server closes the connection
    else:
        assert sent[0]["status"] == 401 and (b"connection", b"close") in sent[0]["headers"] and not sent[-1].get("more_body")


def test_a_check_that_fails_or_does_not_answer_closes_the_connection(hub, monkeypatch):
    monkeypatch.setattr(proxy_module, "SIGN_IN_ANSWER_S", 0.2)
    proxy, stuck = hub.app.state.app_proxy, threading.Event()

    def broken():
        raise RuntimeError("no database")

    for check in broken, lambda: stuck.wait(5):
        monkeypatch.setattr(proxy, "watch", lambda *_, check=check: check)
        sent, _ = _exchange(hub, open_app(hub), "/quiet", then=lambda: None)
        assert sent[0]["status"] == 200 and all(m.get("more_body") for m in sent[1:])
    stuck.set()


# ---- a credential that ends between two checks of one request ---------------------------------------------------------
def _hour_over(c, cookie, clock):
    clock.advance(3601)


def _cleared(c, cookie, clock):
    assert c.app.state.app_sessions.revoke(cookie.partition("=")[2])


@pytest.mark.parametrize("ends", [_hour_over, _cleared], ids=lambda f: f.__name__.strip("_"))
def test_a_browsers_request_is_never_taken_for_one_with_nothing_to_watch(hub, clock, ends):
    proxy, cookie = hub.app.state.app_proxy, open_app(hub)
    headers = {"host": app_host(hub), "cookie": cookie}
    session = proxy.session(headers, "lan")
    assert session.principal is not None
    ends(hub, cookie, clock)
    assert not proxy.shared(session.principal, APP, session.headers, "lan")
    still_open = proxy.watch(session.principal, APP, session.headers, "lan")
    assert still_open is not None
    # The hour does not cut off what was let in while it ran; a cleared credential does.
    assert still_open() is (ends is _hour_over)
    assert hub.post("/v1/auth/logout", headers=csrf(hub)).status_code == 204
    assert still_open() is False


@pytest.mark.parametrize("ends", [_hour_over, _cleared], ids=lambda f: f.__name__.strip("_"))
def test_ending_right_after_the_sign_in_check_refuses_the_request(hub, clock, monkeypatch, ends):
    proxy, cookie = hub.app.state.app_proxy, open_app(hub)
    real = proxy.resolve_session

    def then_it_ends(*args):
        who = real(*args)
        if who is not None:
            ends(hub, cookie, clock)
        return who

    monkeypatch.setattr(proxy, "resolve_session", then_it_ends)
    assert ask(hub, cookie).status_code == 404


@pytest.mark.parametrize("ends", [_hour_over, _cleared], ids=lambda f: f.__name__.strip("_"))
def test_ending_right_after_the_sharing_check_leaves_a_watched_connection(hub, clock, monkeypatch, ends):
    proxy, cookie = hub.app.state.app_proxy, open_app(hub)
    real = proxy.shared

    def then_it_ends(*args):
        yes = real(*args)
        ends(hub, cookie, clock)
        return yes

    monkeypatch.setattr(proxy, "shared", then_it_ends)
    with socket(hub, cookie) as ws:
        ws.receive_json()
        if ends is _hour_over:  # let in within the hour, so it goes on, and it still ends with the sign-in
            time.sleep(0.2)
            ws.send_text("hi")
            assert ws.receive_text() == "echo:hi"
            assert hub.post("/v1/auth/logout", headers=csrf(hub)).status_code == 204
        assert_closed(ws)


def test_a_token_sign_in_is_asked_what_it_always_was(hub, clock):
    r = new_session_client(hub).post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD, "client": "app"})
    bearer = {"Authorization": f"Bearer {r.json()['access_token']}"}
    proxy, cookie = hub.app.state.app_proxy, open_app(hub, bearer)
    by_cookie = proxy.session({"host": app_host(hub), "cookie": cookie}, "lan")
    # A bearer that signs in beside a browser cookie that no longer does is a token sign-in too.
    old = open_app(hub)
    _cleared(hub, old, clock)
    by_header = proxy.session({"host": app_host(hub), "cookie": old, "authorization": bearer["Authorization"]}, "lan")
    for session in by_cookie, by_header:
        assert session.principal is not None
        assert proxy.shared(session.principal, APP, session.headers, "lan")
        assert proxy.watch(session.principal, APP, session.headers, "lan") is None


# ---- app traffic is no use of the session -------------------------------------------------------------------------
def test_app_traffic_does_not_keep_a_sign_in_alive(hub, clock):
    sid, cookie = session_id(hub), open_app(hub)
    uid = rows(hub).get(SessionRow, sid).user_id

    def seen():
        return utc(rows(hub).get(SessionRow, sid).last_seen_at), utc(rows(hub).get(UserRow, uid).last_seen_at)

    before = seen()
    clock.advance(1800)
    assert ask(hub, cookie).status_code == 200
    with socket(hub, cookie) as ws:
        ws.receive_json()
        time.sleep(0.2)
    assert seen() == before
    for _ in range(8):  # an app that asks around the clock
        clock.advance(9 * 3600)
        ask(hub, sealed_cookie(hub, sid))
    assert seen() == before and hub.get("/v1/me").status_code == 401  # idle, 72 hours after the person's last use


def test_the_app_cookie_lasts_its_hour(hub, clock):
    cookie = open_app(hub)
    clock.advance(3599)
    assert ask(hub, cookie).status_code == 200
    with socket(hub, cookie) as ws:
        ws.receive_json()
        clock.advance(2)
        assert ask(hub, cookie).status_code == 401
        time.sleep(0.2)
        ws.send_text("hi")  # still signed in: the hour does not cut off what is open
        assert ws.receive_text() == "echo:hi"


# ---- a page locks its own session -------------------------------------------------------------------------------------
def lock(c: TestClient) -> None:
    r = c.post(LOCK, headers=csrf(c))
    assert r.status_code == 204, r.text


def test_a_locked_session_is_refused_everywhere_but_sign_out_and_the_locks(hub, clock):
    lock(hub)
    r = hub.get("/v1/me")
    assert r.status_code == 401 and r.json()["reason"] == "session_locked"
    r = hub.post("/v1/auth/app-session", headers={**csrf(hub), "Host": box_domain(hub)})
    assert r.status_code == 401 and r.json()["reason"] == "session_locked" and "set-cookie" not in r.headers
    # Every route the app serves, also those /openapi.json does not list, asked of the one dependency that signs people in.
    routes = {(method, route.path_format) for route in hub.app.routes if isinstance(route, APIRoute) for method in route.methods}
    listed = {(method.upper(), path) for path, methods in hub.get("/openapi.json").json()["paths"].items() for method in methods}
    assert listed < routes
    raw, token = hub.cookies.get("onemind_session"), hub.cookies.get("onemind_csrf")
    principal, still_open, refused = hub.app.state.gateway.principal, set(), 0
    for method, path in sorted(routes):
        request = Request({"type": "http", "method": method, "path": path, "raw_path": path.encode(), "scheme": "http",
                           "query_string": b"", "client": LOCAL_PEER, "server": ("testserver", 80),
                           "headers": [(b"host", b"testserver"), (b"cookie", f"onemind_session={raw}".encode()),
                                       (b"onemind-csrf", token.encode())]})
        try:
            principal(request)
            still_open.add((method, path))
        except ApiError as exc:
            assert (exc.status, exc.reason) == (401, "session_locked"), (method, path)
            refused += 1
    assert still_open == OPEN_WHEN_LOCKED and refused > 100
    lock(hub)  # again is the same as once
    assert hub.post("/v1/auth/logout", headers=csrf(hub)).status_code == 204


def test_only_the_page_itself_locks_its_session(hub, settings):
    other = new_session_client(hub)
    assert other.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD}).status_code == 200
    assert hub.post(LOCK).json()["reason"] == "csrf"
    assert new_session_client(hub).post(LOCK).status_code == 401
    r = new_session_client(hub).post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD, "client": "cli"})
    r = new_session_client(hub).post(LOCK, headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert r.status_code == 409 and r.json()["reason"] == "not_a_browser_session"
    assert hub.get("/v1/me").status_code == 200
    lock(hub)
    listed = {s["id"]: s["locked"] for s in other.get("/v1/auth/sessions").json()}
    assert sorted(listed.values()) == [False, False, True] and listed[session_id(other)] is False
    assert sum(e["event"] == "auth.session.locked" for e in audit_events(settings)) == 1


def test_locking_ends_the_pages_live_feed(hub):
    stream = Streaming(hub, "/v1/events?types=audit.*")
    wait_open(hub)
    lock(hub)
    assert_revoked(stream.ended())


def test_apps_opened_before_the_lock_go_on_until_their_hour_is_over(hub, clock):
    cookie = open_app(hub)
    with socket(hub, cookie) as ws:
        ws.receive_json()
        lock(hub)
        time.sleep(0.2)
        ws.send_text("hi")
        assert ws.receive_text() == "echo:hi" and ask(hub, cookie).status_code == 200
        clock.advance(3601)
        assert_closed(ws)
    assert ask(hub, cookie).status_code == 401


@pytest.mark.parametrize("ends", [_signed_out, _account_disabled, _password_changed], ids=lambda f: f.__name__.strip("_"))
def test_ending_a_locked_session_closes_its_apps_at_once(hub, clock, ends):
    ana = enrol(hub, "adult", "ana")
    cookie, uid = open_app(ana), ana.get("/v1/me").json()["principal"]["id"]
    lock(ana)
    assert ask(hub, cookie).status_code == 200
    if ends is _account_disabled:
        assert hub.post(f"/v1/users/{uid}/disable", headers=csrf(hub)).status_code == 200
    else:
        ends(hub, ana, clock)
    assert ask(hub, cookie).status_code == 401


def test_on_the_box_screen_a_locked_page_closes_its_apps_and_the_screen_unlock_does_not_open_it(screen, upstream_port):  # noqa: F811
    app, lan, _ = screen
    owner_with_totp(app, lan)
    wire(app, upstream_port)
    box = sign_in(app, BOX)
    cookie = open_app(box)
    assert ask(lan, cookie).status_code == 200
    lock(box)
    assert ask(lan, cookie).status_code == 401
    at_box = TestClient(app, client=BOX)
    assert at_box.post("/v1/auth/screen/lock").status_code == 200
    assert box.get("/v1/me").json()["reason"] == "screen_locked"  # the two locks say which one it is
    lock(box)  # the page may still ask while the screen is locked
    assert at_box.post("/v1/auth/screen/unlock", json={"password": PASSWORD}).status_code == 200
    assert box.get("/v1/me").json()["reason"] == "session_locked"
    assert ask(lan, cookie).status_code == 401


@pytest.mark.parametrize("way", ["password", "passkey"])
def test_signing_in_again_in_that_browser_ends_the_locked_session(hub, settings, way):
    key = SoftAuthenticator()
    register_passkey(hub, key)
    sid, cookie = session_id(hub), open_app(hub)
    old = {"onemind_session": hub.cookies.get("onemind_session")}
    lock(hub)
    if way == "password":
        body = {"username": "zeus", "password": PASSWORD}
    else:
        body = {"passkey": key.assert_(hub.post("/v1/auth/login/options").json()["publicKey"]["challenge"])}
    r = hub.post("/v1/auth/login", json=body)
    assert r.status_code == 200, r.text
    assert session_id(hub) != sid and rows(hub).get(SessionRow, sid).revoked_at is not None
    r = new_session_client(hub).get("/v1/me", headers={"Cookie": f"onemind_session={old['onemind_session']}"})
    assert r.status_code == 401 and r.json().get("reason") != "session_locked"
    assert ask(hub, cookie).status_code == 401 and ask(hub, open_app(hub)).status_code == 200
    ended = [e for e in audit_events(settings) if e["event"] == "auth.session.revoked"]
    assert [(e["data"]["payload"]["session_id"], e["data"]["payload"]["reason"]) for e in ended] == [(sid, "signed_in_again")]


def test_only_the_same_person_in_the_same_browser_ends_it(hub):
    enrol(hub, "adult", "ana")
    sid, raw = session_id(hub), hub.cookies.get("onemind_session")

    def alive() -> bool:
        return rows(hub).get(SessionRow, sid).revoked_at is None

    mine, ana = {"username": "zeus", "password": PASSWORD}, {"username": "ana", "password": PASSWORD}
    here = {"Cookie": f"onemind_session={raw}"}
    assert new_session_client(hub).post("/v1/auth/login", json=mine, headers=here).status_code == 200 and alive()  # not locked
    lock(hub)
    assert new_session_client(hub).post("/v1/auth/login", json=mine).status_code == 200 and alive()  # another browser
    assert new_session_client(hub).post("/v1/auth/login", json=ana, headers=here).status_code == 200 and alive()
    assert new_session_client(hub).post("/v1/auth/login", json={**mine, "client": "cli"}, headers=here).status_code == 200 and alive()
    assert new_session_client(hub).post("/v1/auth/login", json=mine, headers=here).status_code == 200 and not alive()


def test_a_wrong_password_on_a_locked_page_counts_against_the_rate_limit(hub, settings):
    lock(hub)
    for _ in range(10):
        r = hub.post("/v1/auth/login", json={"username": "zeus", "password": "wrong password!"})
        assert r.status_code == 401 and r.json()["reason"] == "bad_credentials"
    assert hub.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD}).status_code == 429
    assert hub.get("/v1/me").json()["reason"] == "session_locked"
    assert sum(e["event"] == "auth.login.failed" for e in audit_events(settings)) == 10


# ---- the two cookies ------------------------------------------------------------------------------------------------------
def test_without_tls_the_app_cookie_does_not_replace_the_sign_in(hub):
    """On one host name (localhost, where a browser keeps Secure cookies without TLS) one name would be one cookie."""
    r = hub.post("/v1/auth/app-session", headers={**csrf(hub), "Host": "localhost:8080"})
    name = r.headers["set-cookie"].partition("=")[0]
    assert r.status_code == 204 and "Domain=" not in r.headers["set-cookie"]
    assert name == COOKIE_WITHOUT_TLS != hub.app.state.identity.cookie
    assert is_identity_cookie(COOKIE_WITHOUT_TLS)  # so an app neither sees it nor sets it


def test_with_tls_the_two_names_differ_already(client):
    assert client.app.state.app_sessions.cookie == COOKIE != client.app.state.identity.cookie
    assert "onemind_session=" in client.post("/v1/auth/app-session", headers=OWNER).headers["set-cookie"]
