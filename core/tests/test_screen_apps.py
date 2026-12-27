# SPDX-License-Identifier: Apache-2.0
"""WO-116 uses synthetic peers, a simulated app upstream and the real gateway policy."""

import asyncio
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.websockets import WebSocketDisconnect

from onemind_core import screenpeer
from onemind_core.identity.crypto import totp_code
from onemind_core.identity.models import SCHEMA, SessionRow
from onemind_core.ledger import make_engine
from onemind_core.proxy import AppProxyMiddleware, AppRoute
from onemind_core.screenapps import DASHBOARD_ORIGIN, REDEEM_PATH
from onemind_core.store import migrate
from test_identity import LOCAL_PEER, PASSWORD, csrf, enrol
from test_screen_lock import BOX, owner_with_totp, screen  # noqa: F401 - pytest fixture
from test_screen_sign_in import (ANA, HANDOFF, LOCAL_FORM, MARIA, issue_handoff, issue_switch, open_handoff,
                                 post_screen_unlock, start_box)

HOST = "localhost:8080"
APP = "memos.localhost:8080"
OTHER = "notes.localhost:8080"
ISSUE = "/v1/auth/app-session"
NAVIGATION = {"Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"}
SAME_ORIGIN = {"Origin": DASHBOARD_ORIGIN, "Sec-Fetch-Site": "same-origin"}
APP_ORIGIN = f"http://{APP}"


def browser(app, peer=BOX):
    return TestClient(app, client=peer, base_url="http://127.0.0.1:8080", headers={"Host": HOST})


def sign_in(app, username="zeus"):
    c = browser(app)
    clock = app.state.test_clock
    body = {"username": username, "password": PASSWORD}
    if username == "zeus":
        body["totp"] = totp_code(app.state.totp_secret, int(clock.now.timestamp()) // 30)
    r = c.post("/v1/auth/login", json=body)
    assert r.status_code == 200, r.text
    clock.advance(30)
    return c


@pytest.fixture
def box(screen, monkeypatch):
    app, lan, _ = screen
    monkeypatch.setattr(screenpeer, "screen_uid", lambda: 965)
    monkeypatch.setattr(screenpeer, "peer_uid", lambda client, server: 965 if client == BOX else 966)
    owner_with_totp(app, lan)
    simulate_apps(app, monkeypatch)
    return app, lan, sign_in(app)


def simulate_apps(app, monkeypatch):
    app.state.app_proxy.route_for = lambda app_id: (
        AppRoute(app_id=app_id, host="unused", port=1234, access="signed_in", name=app_id.title())
        if app_id in {"memos", "notes"} else None
    )

    async def simulated_app(self, scope, receive, send, principal, route, prefix, page, app_authorization, holds):
        observed = self.proxy.upstream_headers(scope, principal, route, prefix, websocket=False,
                                               app_authorization=app_authorization)
        await JSONResponse({"person": principal.id, "upstream_headers": dict(observed)})(scope, receive, send)

    monkeypatch.setattr(AppProxyMiddleware, "_http", simulated_app)


def issue(c, host=APP, origin=SAME_ORIGIN):
    return c.post(ISSUE, headers={**csrf(c), **origin, "X-OneMind-Screen-App": host})


def code(c, host=APP):
    r = issue(c, host)
    assert r.status_code == 204, r.text
    assert "set-cookie" not in r.headers
    assert r.headers["cache-control"] == "no-store"
    return r.headers["x-onemind-app-handoff"]


def redeem(c, value, host=APP, **headers):
    return c.post(REDEEM_PATH, data={"code": value}, headers={
        **NAVIGATION, "Host": host, "Origin": DASHBOARD_ORIGIN, **headers,
    })


def opened_window(app, c):
    value = code(c)
    window = browser(app)
    r = redeem(window, value)
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    assert value not in r.text and "location" not in r.headers
    raw = r.headers["set-cookie"]
    assert "Domain" not in raw and "HttpOnly" in raw and "SameSite=strict" in raw
    window.headers.update({"Host": APP, "Cookie": raw.split(";", 1)[0]})
    r = window.get("/")
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    assert "cookie" not in r.json()["upstream_headers"]
    return window, value


def test_one_use_exact_app_short_deadline_and_no_proxy(box, caplog):
    app, _, c = box
    relay = c.get("/.onemind/open-app/memos", headers={**NAVIGATION, "Sec-Fetch-Site": "same-origin"})
    assert relay.status_code == 200
    assert f"form-action {APP_ORIGIN}" in relay.headers["content-security-policy"]
    assert "notes.localhost" not in relay.text
    window, used = opened_window(app, c)
    assert redeem(window, used).status_code == 404
    assert window.get("/", headers={"Host": OTHER}).status_code == 401
    assert issue(c, "unknown.localhost:8080").status_code == 404
    assert issue(c, "more.memos.localhost:8080").status_code == 404
    untrusted = browser(app, LOCAL_PEER)
    other_uid = browser(app, ("127.0.0.1", BOX[1] + 1))
    value = code(c)
    for foreign in (untrusted, other_uid):
        assert foreign.get("/", headers={"Host": APP}).status_code == 404
        assert redeem(foreign, value).status_code == 404
    assert redeem(window, value, **{"X-Forwarded-For": "192.0.2.4"}).status_code == 404
    assert redeem(window, value, OTHER).status_code == 404
    untrusted.cookies.update(c.cookies)
    assert "x-onemind-app-handoff" not in issue(untrusted).headers
    app.state.test_clock.advance(30)
    assert redeem(window, value).status_code == 404
    assert used not in caplog.text and value not in caplog.text


@pytest.mark.parametrize("metadata", [
    {"Origin": APP_ORIGIN, "Sec-Fetch-Site": "same-site"},
    {"Sec-Fetch-Site": "same-site"},
    {"Sec-Fetch-Site": "cross-site"},
])
def test_app_pages_do_not_become_dashboard_or_native_program(box, metadata):
    _, _, c = box
    assert "x-onemind-app-handoff" not in issue(c, origin=metadata).headers
    assert c.get("/v1/me", headers=metadata).status_code == 404
    assert c.post("/v1/system/screen-keys", json={"key": "brighter", "level": 50}, headers=metadata).status_code == 404
    assert "x-onemind-app-handoff" not in issue(c, origin={}).headers
    scope = {"type": "http", "path": "/v1/system/screen-keys", "client": BOX, "server": ("127.0.0.1", 8080),
             "headers": [(b"host", HOST.encode()), *((k.lower().encode(), v.encode()) for k, v in metadata.items())]}
    assert not screenpeer.from_box_screen_program(Request(scope))
    assert screenpeer.from_box_screen_program(Request({**scope, "headers": [(b"host", HOST.encode())]}))
    assert issue(c).status_code == 204


@pytest.mark.parametrize("end", ["lock", "logout", "different_person"])
def test_open_window_and_unredeemed_code_lose_access(box, end):
    app, lan, c = box
    window, _ = opened_window(app, c)
    value = code(c)
    if end == "lock":
        assert browser(app).post("/v1/auth/screen/lock").status_code == 200
        assert "x-onemind-app-handoff" not in issue(c).headers
        assert window.get("/").status_code == 401
        assert browser(app).post("/v1/auth/screen/unlock", json={"password": PASSWORD}).status_code == 200
    elif end == "logout":
        assert c.post("/v1/auth/logout", headers=csrf(c)).status_code == 204
    else:
        enrol(lan, "adult", "jordan")
        next_person = sign_in(app, "jordan")
        assert "x-onemind-app-handoff" not in issue(c).headers
        next_window, _ = opened_window(app, next_person)
        assert next_window.get("/").json()["person"] == next_person.get("/v1/me").json()["principal"]["id"]
    # The exact same window still sends its old host cookie and gets no app response.
    assert window.get("/").status_code == 401
    assert redeem(window, value).status_code == 404


def test_guest_cannot_open_an_unshared_app(box):
    app, lan, _ = box
    enrol(lan, "guest", "casey")
    guest = sign_in(app, "casey")
    r = issue(guest)
    assert r.status_code == 404
    assert "x-onemind-app-handoff" not in r.headers


# ---- the box's own address: which requests of another page go on ------------------------------------------------

FILE = {"sec-fetch-site": "cross-site"}                       # a page on file://
PAGE = {"sec-fetch-mode": "navigate", "sec-fetch-dest": "document"}
FRAME = {"sec-fetch-mode": "navigate", "sec-fetch-dest": "iframe"}
FETCH = {"sec-fetch-mode": "cors", "sec-fetch-dest": "empty"}
NO_CORS = {"sec-fetch-mode": "no-cors", "sec-fetch-dest": "empty"}
IMAGE = {"sec-fetch-mode": "no-cors", "sec-fetch-dest": "image"}
OWN = {"sec-fetch-site": "same-origin", "referer": DASHBOARD_ORIGIN + "/apps"}
# Chromium calls <id>.localhost another site than localhost; a browser that calls it the same site is refused alike.
FROM_APP = {"sec-fetch-site": "cross-site", "referer": APP_ORIGIN + "/"}
SAME_SITE = {"sec-fetch-site": "same-site", "referer": APP_ORIGIN + "/"}
REDEEM = HANDOFF + "/redeem"


@pytest.mark.parametrize("method, path, headers, goes_on", [
    # OneMind's own page and its own programs
    ("GET", "/v1/me", {**OWN, **FETCH}, True),
    ("POST", "/v1/actions", {**OWN, **FETCH, "origin": DASHBOARD_ORIGIN}, True),
    ("WS", "/v1/feed", {"origin": DASHBOARD_ORIGIN}, True),
    ("GET", "/", {"sec-fetch-site": "none", **PAGE}, True),
    ("GET", "/v1/auth/screen/people", {}, True),
    ("POST", "/v1/auth/screen/lock", {}, True),
    # the starting page: its question, then the dashboard
    ("GET", "/healthz", {**FILE, **NO_CORS}, True),
    ("GET", "/", {**FILE, **PAGE}, True),
    # the hand-off after a sign-in at the lock: its form, then the redirect
    ("POST", REDEEM, {**FILE, **PAGE, "origin": "null"}, True),
    ("GET", "/", {**FILE, **PAGE, "origin": "null"}, True),
    # the same page may post to nothing else
    ("POST", HANDOFF + "/open", {**FILE, **PAGE, "origin": "null"}, False),
    ("POST", HANDOFF + "/factor", {**FILE, **PAGE, "origin": "null"}, False),
    ("POST", "/healthz", {**FILE, **PAGE, "origin": "null"}, False),
    ("GET", REDEEM, {**FILE, **PAGE}, False),
    # a page of an installed app: a link to the dashboard, and nothing that acts or can be read
    ("GET", "/spaces", {**FROM_APP, **PAGE}, True),
    ("GET", "/v1x", {**FROM_APP, **PAGE}, True),
    ("GET", "/v1/me", {**FROM_APP, **FETCH, "origin": APP_ORIGIN}, False),
    ("GET", "/v1/me", {**FROM_APP, **NO_CORS}, False),
    ("GET", "/v1/me", {**SAME_SITE, **NO_CORS}, False),
    ("GET", "/v1/me", {**FROM_APP, **PAGE}, False),
    ("GET", "/v1", {**FROM_APP, **PAGE}, False),
    ("GET", "/.onemind/open-app/notes", {**FROM_APP, **PAGE}, False),
    ("GET", "/", {**FROM_APP, **FETCH, "origin": APP_ORIGIN}, False),
    ("GET", "/", {**FROM_APP, **PAGE, "origin": APP_ORIGIN}, False),
    ("GET", "/", {**FROM_APP, **FRAME}, False),
    ("GET", "/favicon.ico", {**FROM_APP, **IMAGE}, False),
    ("HEAD", "/", {**FROM_APP, **PAGE}, False),
    ("POST", "/", {**FROM_APP, **PAGE, "origin": APP_ORIGIN}, False),
    ("POST", "/v1/auth/screen/lock", {**FROM_APP, **PAGE, "origin": APP_ORIGIN}, False),
    ("POST", "/v1/auth/screen/lock", {**SAME_SITE, **PAGE, "origin": "null"}, False),
    ("OPTIONS", "/v1/me", {**FROM_APP, **FETCH, "origin": APP_ORIGIN}, False),
    ("WS", "/v1/feed", {"origin": APP_ORIGIN}, False),
    ("WS", "/healthz", {"origin": APP_ORIGIN}, False),
    # another program's page on another port of this computer is not OneMind either
    ("GET", "/v1/me", {"sec-fetch-site": "same-site", **FETCH, "origin": "http://localhost:3000"}, False),
    ("POST", "/v1/actions", {"origin": "http://localhost:3000"}, False),
])
@pytest.mark.parametrize("host", ["localhost:8080", "127.0.0.1:8080", "[::1]:8080"])
def test_what_another_page_may_ask_of_the_boxs_own_address(host, method, path, headers, goes_on):
    if goes_on:  # a page's own origin is the address it was opened at
        headers = {k: v.replace(DASHBOARD_ORIGIN, "http://" + host) for k, v in headers.items()}
    reached, sent = [], []

    async def gateway(scope, receive, send):
        reached.append(scope["path"])

    async def send(message):
        sent.append(message)

    scope = {"type": "websocket" if method == "WS" else "http", "scheme": "ws" if method == "WS" else "http", "path": path,
             "client": BOX, "headers": [(k.encode(), v.encode()) for k, v in {"host": host, **headers}.items()]}
    if method != "WS":
        scope["method"] = method
    proxy = SimpleNamespace(match=lambda scope: None, public_domains=None)
    asyncio.run(AppProxyMiddleware(gateway, proxy, screen_handoffs=object())(scope, None, send))
    assert reached == ([path] if goes_on else [])
    if not goes_on:
        assert sent[0].get("code") == 1008 if method == "WS" else sent[0]["status"] == 404


# ---- the app's own Authorization header ---------------------------------------------------------------------------

def test_the_apps_own_sign_in_reaches_the_app_and_a_onemind_token_never_does(box):
    app, lan, c = box
    window, _ = opened_window(app, c)
    person = window.get("/").json()["person"]
    for own in ("Bearer the-apps-own", "Token abc123", "Basic bWVtb3M6bWVtb3M="):
        r = window.get("/", headers={"Authorization": own}).json()
        assert (r["person"], r["upstream_headers"]["authorization"]) == (person, own)
    enrol(lan, "adult", "jordan")
    r = TestClient(app, client=LOCAL_PEER).post("/v1/auth/login", json={"username": "jordan", "password": PASSWORD, "client": "cli"})
    token = f"Bearer {r.json()['access_token']}"
    assert token.startswith("Bearer om_ses_")
    r = window.get("/", headers={"Authorization": token}).json()
    assert r["person"] == person and "authorization" not in r["upstream_headers"]
    # Without the window's cookie, or with one that has ended, the token signs nobody in here.
    assert browser(app).get("/", headers={"Host": APP, "Authorization": token}).status_code == 401
    assert browser(app).post("/v1/auth/screen/lock").status_code == 200
    for header in (token, "Bearer the-apps-own"):
        assert window.get("/", headers={"Authorization": header}).status_code == 401


def test_a_windows_websocket_keeps_the_same_rule(box, monkeypatch):
    app, _, c = box
    window, _ = opened_window(app, c)
    seen = []

    async def simulated_socket(self, scope, receive, send, app_id, status, session, *rest):
        seen.append((status, session.principal is not None, session.app_authorization))
        await receive()
        await send({"type": "websocket.close", "code": 1000})

    monkeypatch.setattr(AppProxyMiddleware, "_websocket", simulated_socket)
    for header in ("Token abc123", "Bearer om_ses_somebody"):
        with pytest.raises(WebSocketDisconnect):
            with window.websocket_connect("ws://127.0.0.1:8080/live", headers={"Origin": APP_ORIGIN, "Authorization": header}):
                pass
    assert seen == [(204, True, "Token abc123"), (204, True, None)]


# ---- who may open apps after a lock or a change of person ---------------------------------------------------------

@pytest.fixture
def desktop(settings, clock, executor, tmp_path, monkeypatch):
    for b in start_box(settings, clock, executor, tmp_path, monkeypatch):
        simulate_apps(b.app, monkeypatch)
        yield b


def arrive(b, grant):
    """OneMind's window on the desktop, after the hand-off of a sign-in at the lock."""
    open_handoff(b, grant)
    c = browser(b.app)
    r = c.post(REDEEM, data={"grant": grant}, headers=LOCAL_FORM, follow_redirects=False)
    assert r.status_code == 303 and "set-cookie" in r.headers
    follow = c.get(r.headers["location"], headers={"Sec-Fetch-Site": "cross-site", **NAVIGATION})
    assert follow.text == c.get(r.headers["location"]).text  # the page itself, not a refusal
    assert c.get("/v1/me").status_code == 200
    return c


def switch(b, person, password, former):
    grant = issue_switch(b, person, password, former)["handoff"]
    assert b.screen.post(f"{HANDOFF}/cleanup", data={"grant": grant}).status_code == 204
    return arrive(b, grant)


def epochs(b) -> dict:
    rows = b.svc.repo.all(select(SessionRow).where(SessionRow.revoked_at.is_(None)))
    return {s.id: s.screen_app_epoch for s in rows if s.screen_app_epoch is not None}


def only_the_seat(b) -> str:
    assert list(epochs(b)) == [b.svc.screen.seat_session]
    return epochs(b)[b.svc.screen.seat_session]


def lock(b):
    assert b.screen.post("/v1/auth/screen/lock").status_code == 200


def test_the_same_person_after_a_lock_opens_a_new_window_and_the_old_one_is_refused(desktop):
    b, profile = desktop, "a" * 32
    c = arrive(b, issue_handoff(b, next_profile=profile)["handoff"])
    window, _ = opened_window(b.app, c)
    pending, first = code(c), only_the_seat(b)
    lock(b)
    locked = only_the_seat(b)
    assert window.get("/").status_code == 401 and "x-onemind-app-handoff" not in issue(c).headers
    assert issue_handoff(b, resume_profile=profile)["resumed"] is True
    assert len({first, locked, only_the_seat(b)}) == 3
    assert window.get("/").status_code == 401 and redeem(window, pending).status_code == 404
    again, _ = opened_window(b.app, c)
    assert again.get("/").status_code == 200


def test_two_people_in_turn_each_open_apps_and_never_through_the_others_window(desktop):
    b = desktop
    b.sign_in("maria", MARIA)  # an adult may open the screen while she has a session on it
    first = arrive(b, post_screen_unlock(b, b.maria, MARIA).json()["handoff"])
    only_the_seat(b)
    first_window, _ = opened_window(b.app, first)
    lock(b)
    second = switch(b, b.zeus, PASSWORD, b.maria)
    only_the_seat(b)
    second_window, _ = opened_window(b.app, second)
    assert second_window.get("/").json()["person"] == b.zeus
    assert first_window.get("/").status_code == 401 and "x-onemind-app-handoff" not in issue(first).headers
    lock(b)
    back = switch(b, b.maria, MARIA, b.zeus)
    only_the_seat(b)
    back_window, _ = opened_window(b.app, back)
    assert back_window.get("/").json()["person"] == b.maria
    for window, old in ((first_window, first), (second_window, second)):
        assert window.get("/").status_code == 401 and "x-onemind-app-handoff" not in issue(old).headers


def test_signing_out_at_the_desktop_ends_its_windows(desktop):
    b = desktop
    c = arrive(b, issue_handoff(b)["handoff"])
    window, _ = opened_window(b.app, c)
    pending = code(c)
    assert c.post("/v1/auth/logout", headers=csrf(c)).status_code == 204
    assert epochs(b) == {}
    assert window.get("/").status_code == 401 and redeem(window, pending).status_code == 404


def test_every_other_way_to_a_lock_gives_a_new_epoch(desktop):
    b, profile = desktop, "a" * 32
    c = arrive(b, issue_handoff(b, next_profile=profile)["handoff"])
    seen = [only_the_seat(b)]
    # nobody used it for the lock-after time, and no idle timer has the lease
    b.clock.advance(b.svc.screen.lock_after().total_seconds() + 1)
    assert c.get("/v1/me").json()["reason"] == "screen_locked"
    seen.append(only_the_seat(b))
    assert issue_handoff(b, resume_profile=profile)["resumed"] is True
    seen.append(only_the_seat(b))
    # so old that its cookie has no access any more, without a lock
    b.clock.advance(timedelta(hours=73).total_seconds())
    assert issue_handoff(b, resume_profile=profile)["resumed"] is True
    seen.append(only_the_seat(b))
    # the password was right, but the old window did not carry over: the hub locks its session itself
    held = issue_handoff(b, resume_profile="b" * 32)
    seen.append(only_the_seat(b))
    assert len(set(seen)) == len(seen)
    opened_window(b.app, arrive(b, held["handoff"]))
    only_the_seat(b)


def test_a_sign_in_in_another_window_does_not_take_the_apps_from_the_desktop(desktop):
    b = desktop
    c = arrive(b, issue_handoff(b)["handoff"])
    window, _ = opened_window(b.app, c)
    other = browser(b.app)
    assert other.post("/v1/auth/login", json={"username": "ana", "password": ANA}).status_code == 200
    only_the_seat(b)
    assert "x-onemind-app-handoff" not in issue(other).headers
    assert window.get("/").status_code == 200
    # The page locked itself, and its person signs in again in it: that session follows the desktop's.
    assert c.post("/v1/auth/session/lock", headers=csrf(c)).status_code == 204
    assert window.get("/").status_code == 401
    assert c.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD}).status_code == 200
    opened_window(b.app, c)
    assert window.get("/").status_code == 401 and len(epochs(b)) == 1


def test_a_screen_without_a_desktop_seat_gives_the_apps_to_who_unlocked_it(desktop):
    b = desktop
    first = browser(b.app)
    assert first.post("/v1/auth/login", json={"username": "maria", "password": MARIA}).status_code == 200
    second = browser(b.app)
    assert second.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD}).status_code == 200
    second_window, _ = opened_window(b.app, second)
    assert "x-onemind-app-handoff" not in issue(first).headers
    lock(b)
    assert b.unlock(MARIA, username="maria").status_code == 200
    window, _ = opened_window(b.app, first)
    assert window.get("/").json()["person"] == b.maria and len(epochs(b)) == 1
    lock(b)
    assert b.unlock(PASSWORD, username="zeus").status_code == 200
    opened_window(b.app, second)
    assert window.get("/").status_code == second_window.get("/").status_code == 401 and len(epochs(b)) == 1


def test_the_new_column_comes_to_a_database_of_step_11_and_twice_does_no_harm(tmp_path):
    engine = make_engine("sqlite:///" + str(tmp_path / "identity.db"))

    def columns():
        return [c["name"] for c in inspect(engine).get_columns("identity_sessions")]

    try:
        assert migrate(engine, schemas=[SCHEMA])["identity"] == SCHEMA.head == 12
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE identity_sessions DROP COLUMN screen_app_epoch"))
            conn.execute(text("UPDATE schema_versions SET version = 11 WHERE feature = 'identity'"))
            conn.execute(text("INSERT INTO identity_sessions (id, user_id, transport, secret_hash, client, created_at, "
                              "last_seen_at, expires_at, auth_method, screen) VALUES ('ses_old', 'usr_old', 'cookie', 'h', "
                              "'browser', '2026-12-01 10:00:00', '2026-12-01 10:00:00', '2026-12-31 10:00:00', 'password', 1)"))
        for _ in range(2):  # the second time the column is there already
            assert migrate(engine, schemas=[SCHEMA])["identity"] == 12
            assert columns().count("screen_app_epoch") == 1
            with engine.begin() as conn:
                assert conn.execute(text("SELECT id, screen_app_epoch FROM identity_sessions")).all() == [("ses_old", None)]
                conn.execute(text("UPDATE schema_versions SET version = 11 WHERE feature = 'identity'"))
    finally:
        engine.dispose()
