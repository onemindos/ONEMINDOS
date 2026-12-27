# SPDX-License-Identifier: Apache-2.0
"""WO-116 uses synthetic peers, a simulated app upstream and the real gateway policy."""

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request
from starlette.responses import JSONResponse

from onemind_core import screenpeer
from onemind_core.identity.crypto import totp_code
from onemind_core.proxy import AppProxyMiddleware, AppRoute
from onemind_core.screenapps import DASHBOARD_ORIGIN, REDEEM_PATH
from test_identity import LOCAL_PEER, PASSWORD, csrf, enrol
from test_screen_lock import BOX, owner_with_totp, screen  # noqa: F401 - pytest fixture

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
    app.state.app_proxy.route_for = lambda app_id: (
        AppRoute(app_id=app_id, host="unused", port=1234, access="signed_in", name=app_id.title())
        if app_id in {"memos", "notes"} else None
    )

    async def simulated_app(self, scope, receive, send, principal, route, prefix, *args):
        observed = self.proxy.upstream_headers(scope, principal, route, prefix, websocket=False)
        await JSONResponse({"person": principal.id, "upstream_headers": dict(observed)})(scope, receive, send)

    monkeypatch.setattr(AppProxyMiddleware, "_http", simulated_app)
    return app, lan, sign_in(app)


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
