# SPDX-License-Identifier: Apache-2.0
"""WO-130: the hub never shuts out its own screen.

The briefing is put together from the hub's own reads. Those reads keep the place the real request proved, so a person
signed in with name and password at the box's screen is not refused by the hub's own reads, and the sign-in pause
(guard.py) never starts because of them. Wrong passwords, codes and tokens count as before.
"""

import json
from dataclasses import replace

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from onemind_core import screenpeer
from onemind_core.app import create_app
from onemind_core.errors import ApiError, ValidSignInRefused, install_handlers
from onemind_core.guard import GuardMiddleware, LimitSettings
from onemind_core.netconf import NetSettings
from onemind_core.netpath import LAN_NETS, MESH_NETS, POD_NETS, SCOPE_INNER_HOME_KEY, SCOPE_PATH_KEY
from onemind_core.serve import pinned_path_app
from test_identity import (
    LOCAL_PEER, PASSWORD, SoftAuthenticator, id_settings, new_session_client, register_passkey, setup_owner,
)
from test_identity_onion import ONION
from test_identity_signin import enable_totp, totp_code

BRIEF = "/v1/legacy/briefing"
SCREEN_UID = 965
SCREEN_PEER = ("127.0.0.1", 41000)
GATEWAY = "http://127.0.0.1:8080"
OUTSIDE = ("8.8.8.8", 50000)
HOME_PEER = (str(LAN_NETS[2].network_address + 7), 50000)
LOGIN = {"username": "zeus", "password": PASSWORD}


@pytest.fixture
def hub(settings, clock, executor, monkeypatch):
    """The real sign-in pause (more than 10 a minute, 15 minutes) and a kernel table with one row: the browser on the
    box's screen. The other limit on wrong sign-ins (identity's own) is opened wide, so that only the pause answers."""
    monkeypatch.setattr(screenpeer, "screen_uid", lambda: SCREEN_UID)
    monkeypatch.setattr(screenpeer, "peer_uid", lambda client, server: SCREEN_UID if client == SCREEN_PEER else None)
    s = id_settings(settings, login_failures_per_min=1000)
    s = replace(s, sections={**s.sections, "net": NetSettings(trusted_proxies="127.0.0.9"), "limits": LimitSettings(
        read_burst=100_000, request_burst=100_000, stop_burst=100_000)})
    app = create_app(s, clock=clock, executor=executor)
    with TestClient(app, client=LOCAL_PEER) as c:
        setup_owner(c)
        yield c


def at(hub, peer, base_url="http://testserver", app=None):
    return TestClient(app or hub.app, client=peer, base_url=base_url)


def at_screen(hub):
    return at(hub, SCREEN_PEER, GATEWAY)


def sign_in(browser, **more):
    r = browser.post("/v1/auth/login", json={**LOGIN, **more})
    assert r.status_code == 200, r.text
    return browser


def audit(hub):
    path = hub.app.state.gateway.settings.audit_path
    return [json.loads(line) for line in path.read_text().splitlines()]


def pauses(hub):
    return [e for e in audit(hub) if e["event"] == "auth.backoff"]


def inner_reads(hub):
    return [e["data"]["status"] for e in audit(hub) if e["event"] == "legacy.read"]


def ask_thirty_times(hub, browser):
    """The briefing thirty times: every answer and every one of the hub's own reads is a 200, and nothing is paused."""
    answers = [browser.get(BRIEF).status_code for _ in range(30)]
    reads = inner_reads(hub)
    assert (set(answers), set(reads), pauses(hub)) == ({200}, {200}, [])
    assert len(reads) >= 30


# ---- the briefing, from every place a person can sign in ------------------------------------------------------------
def test_the_briefing_at_the_boxs_own_screen_never_shuts_the_screen_out(hub):
    screen = sign_in(at_screen(hub))
    ask_thirty_times(hub, screen)
    # What the lock does next: the right password, from the same address, is still answered.
    assert sign_in(at_screen(hub)).get("/v1/me").status_code == 200


def test_the_briefing_on_a_phone_at_home(hub):
    ask_thirty_times(hub, sign_in(at(hub, LOCAL_PEER)))


def test_the_briefing_at_home_through_a_trusted_proxy(hub):
    # The proxy says where the request came from in a header, which the hub's own reads do not carry.
    browser = at(hub, ("127.0.0.9", 50000))
    browser.headers["X-OneMind-Path"] = "lan"
    ask_thirty_times(hub, sign_in(browser))


def test_the_briefing_from_outside_with_a_second_factor(hub, clock):
    secret = enable_totp(hub, clock)
    code = totp_code(secret, int(clock.now.timestamp()) // 30)
    ask_thirty_times(hub, sign_in(at(hub, OUTSIDE), totp=code))


def test_the_briefing_from_outside_with_a_passkey(hub):
    key = SoftAuthenticator()
    register_passkey(hub, key)
    browser = at(hub, OUTSIDE)
    challenge = browser.post("/v1/auth/login/options").json()["publicKey"]["challenge"]
    assert browser.post("/v1/auth/login", json={"passkey": key.assert_(challenge)}).status_code == 200
    ask_thirty_times(hub, browser)


@pytest.mark.parametrize("how", ["listener", "address"])
def test_the_briefing_over_tor(hub, clock, how):
    """Tor stays Tor: a password session is refused there, one with a second factor is answered."""
    app = pinned_path_app(hub.app, "tor") if how == "listener" else hub.app
    home = sign_in(at(hub, LOCAL_PEER))
    tor = at(hub, LOCAL_PEER, f"http://{ONION}", app)
    tor.cookies.set("onemind_session", home.cookies["onemind_session"])
    assert_refused_for_the_place(tor.get(BRIEF))
    assert inner_reads(hub) == []
    secret = enable_totp(hub, clock)
    code = totp_code(secret, int(clock.now.timestamp()) // 30)
    ask_thirty_times(hub, sign_in(at(hub, LOCAL_PEER, f"http://{ONION}", app), totp=code))


# ---- a valid sign-in in the wrong place -----------------------------------------------------------------------------
def assert_refused_for_the_place(response):
    assert response.status_code == 401 and response.json()["reason"] == "remote_factor_required", response.text


def password_session(hub):
    """The bearer token of a session made at home with name and password only."""
    r = new_session_client(hub).post("/v1/auth/login", json={**LOGIN, "client": "cli"})
    assert r.status_code == 200, r.text
    return r.json()


def test_a_password_session_outside_is_refused_every_time_and_is_no_failed_guess(hub):
    session = password_session(hub)
    outside = at(hub, OUTSIDE)
    bearer = {"Authorization": f"Bearer {session['access_token']}"}
    for _ in range(30):
        assert_refused_for_the_place(outside.get(BRIEF, headers=bearer))
        assert_refused_for_the_place(outside.post("/v1/auth/refresh", json={"refresh_token": session["refresh_token"]}))
    assert inner_reads(hub) == [] and pauses(hub) == []


MARKS = ("onemind.path", "onemind.inner_home", "onemind.valid_sign_in_refused", "onemind.box_screen", "OneMind-Path",
         "OneMind-Inner-Home", "OneMind-Valid-Sign-In-Refused", "X-OneMind-Path", "X-OneMind-Inner-Home",
         "X-OneMind-Valid-Sign-In-Refused")


@pytest.mark.parametrize("value", ["lan", "true", "1"])
def test_a_header_or_query_that_looks_like_the_mark_gets_nothing(hub, value):
    marks = dict.fromkeys(MARKS, value)
    bearer = {"Authorization": f"Bearer {password_session(hub)['access_token']}"}
    outside = at(hub, OUTSIDE)
    assert_refused_for_the_place(outside.get(BRIEF, headers={**bearer, **marks}, params=marks))
    r = outside.post("/v1/auth/login", json=LOGIN, headers=marks, params=marks)
    assert_refused_for_the_place(r)
    # And a wrong token that carries them is a failed guess like any other. The refused sign-in above was one too:
    # the right password from outside has no session yet, so it still counts.
    for _ in range(10):
        r = outside.get(BRIEF, headers={**marks, "Authorization": "Bearer om_ses_wrong"}, params=marks)
        assert r.status_code == 401
    assert len(pauses(hub)) == 1
    assert outside.get(BRIEF, headers=bearer).json()["reason"] == "auth_backoff"


# ---- wrong guesses still start the pause ----------------------------------------------------------------------------
def wrong_password(browser):
    return browser.post("/v1/auth/login", json={**LOGIN, "password": "not the right password"})


def wrong_code(browser):
    return browser.post("/v1/auth/login", json={**LOGIN, "totp": "000000"})


def wrong_token(browser):
    return browser.get(BRIEF, headers={"Authorization": "Bearer om_ses_wrong"})


def wrong_refresh_token(browser):
    return browser.post("/v1/auth/refresh", json={"refresh_token": "om_ref_wrong"})


@pytest.mark.parametrize("guess", [wrong_password, wrong_code, wrong_token, wrong_refresh_token])
@pytest.mark.parametrize("place", ["screen", "home", "outside"])
def test_eleven_wrong_guesses_still_start_the_pause(hub, clock, guess, place):
    if guess is wrong_code:
        enable_totp(hub, clock)
    peer = {"screen": SCREEN_PEER, "home": HOME_PEER, "outside": OUTSIDE}[place]
    browser = at(hub, peer, GATEWAY)
    for n in range(11):
        assert pauses(hub) == [], n
        assert guess(browser).status_code == 401
    assert [e["data"]["source"] for e in pauses(hub)] == [peer[0]]
    r = browser.post("/v1/auth/login", json=LOGIN)
    assert r.status_code == 429 and r.json()["reason"] == "auth_backoff"


def test_refusals_for_the_place_neither_add_to_the_count_nor_clear_it(hub):
    bearer = {"Authorization": f"Bearer {password_session(hub)['access_token']}"}
    outside = at(hub, OUTSIDE)
    for _ in range(10):
        assert_refused_for_the_place(outside.get(BRIEF, headers=bearer))
    assert wrong_password(outside).status_code == 401
    assert pauses(hub) == []
    for _ in range(9):
        assert wrong_password(outside).status_code == 401
        assert_refused_for_the_place(outside.get(BRIEF, headers=bearer))
    assert pauses(hub) == []
    assert wrong_password(outside).status_code == 401  # the eleventh wrong password
    assert len(pauses(hub)) == 1


# ---- the page behind the lock ----------------------------------------------------------------------------------------
LOCK_PEER = ("127.0.0.1", 41002)  # the lock's own program: the box's address, another connection


def locked_screen(hub):
    """Signed in with name and password at the box's screen, then the screen locks."""
    page = sign_in(at_screen(hub))
    assert page.get("/v1/nodes").status_code == 200
    assert at(hub, LOCK_PEER, GATEWAY).post("/v1/auth/screen/lock").json()["locked_sessions"] == 1
    return page


def unlock(hub, password):
    return at(hub, LOCK_PEER, GATEWAY).post("/v1/auth/screen/unlock", json={"password": password})


def assert_locked(response):
    assert response.status_code == 401 and response.json()["reason"] == "screen_locked", response.text


def test_the_page_behind_the_lock_goes_on_asking_and_the_right_password_still_opens_it(hub):
    page = locked_screen(hub)
    for path in ("/v1/nodes", "/v1/actions", "/v1/me") * 6:
        assert_locked(page.get(path))
    assert pauses(hub) == []
    opened = unlock(hub, PASSWORD)
    assert opened.status_code == 200 and opened.json()["unlocked_sessions"] == 1, opened.text
    assert page.get("/v1/nodes").status_code == 200 and pauses(hub) == []


@pytest.mark.parametrize("asking", [False, True])
def test_eleven_wrong_passwords_at_the_lock_still_start_the_pause(hub, asking):
    page = locked_screen(hub)
    for n in range(11):
        if asking:
            assert_locked(page.get("/v1/nodes"))
        assert pauses(hub) == [], n
        r = unlock(hub, "not the right password")
        assert r.status_code == 401 and r.json()["reason"] == "bad_credentials"
    assert [e["data"]["source"] for e in pauses(hub)] == [LOCK_PEER[0]]
    r = unlock(hub, PASSWORD)
    assert r.status_code == 429 and r.json()["reason"] == "auth_backoff"


def test_only_the_refusal_that_is_the_answer_is_left_out_of_the_count():
    """A route may catch the refusal for the place (an optional sign-in) and then refuse a wrong password itself."""
    app, paused = FastAPI(), []
    install_handlers(app)
    app.add_middleware(GuardMiddleware, limits=LimitSettings(auth_failures_per_min=2), on_backoff=paused.append)

    @app.get("/{what}")
    def answer(what: str):
        try:
            raise ValidSignInRefused(401, "unauthenticated", "not from here", reason="remote_factor_required")
        except ValidSignInRefused:
            if what == "place":
                raise
        # The same words, without the server's mark.
        raise ApiError(401, "unauthenticated", "not from here", reason="remote_factor_required")

    with TestClient(app, client=OUTSIDE) as c:
        for _ in range(9):
            assert c.get("/place").status_code == 401
        assert paused == []
        for _ in range(3):
            assert c.get("/other").status_code == 401
        assert paused == [OUTSIDE[0]]


def test_an_answer_to_the_hubs_own_read_never_starts_the_pause():
    """The real request is counted by itself, once; a read the hub makes for it adds nothing, whatever it answers."""
    paused = []

    async def refuse(scope, receive, send):
        await send({"type": "http.response.start", "status": 401, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    guard = GuardMiddleware(refuse, limits=LimitSettings(auth_failures_per_min=2), on_backoff=paused.append)

    async def inner(scope, receive, send):
        await guard({**scope, SCOPE_INNER_HOME_KEY: True}, receive, send)

    for _ in range(9):
        assert TestClient(inner, client=OUTSIDE).get("/").status_code == 401
    assert paused == []
    for _ in range(3):
        assert TestClient(guard, client=OUTSIDE).get("/").status_code == 401
    assert paused == [OUTSIDE[0]]


def test_a_request_from_the_tor_listener_with_a_home_address_is_not_at_home(hub):
    """The listener's word wins over the address, also in what the hub hands to its own reads."""
    places = []

    async def noted(scope, receive, send):
        places.append(hub.app.state.identity.place_of(Request(scope)))
        await hub.app(scope, receive, send)

    assert at(hub, LOCAL_PEER, app=pinned_path_app(noted, "tor")).get("/healthz").status_code == 200
    assert at(hub, LOCAL_PEER, app=noted).get("/healthz").status_code == 200
    assert places == [{SCOPE_INNER_HOME_KEY: False, SCOPE_PATH_KEY: "tor"},
                      {SCOPE_INNER_HOME_KEY: True, SCOPE_PATH_KEY: "lan"}]


# ---- the hub's own reads have the place of the real request, never more ---------------------------------------------
@pytest.mark.parametrize("peer, base_url, headers, home", [
    (SCREEN_PEER, GATEWAY, {}, True),
    (("127.0.0.1", 41001), GATEWAY, {}, False),                       # another program on the box
    (SCREEN_PEER, GATEWAY, {"X-Forwarded-For": "8.8.8.8"}, False),    # forwarded by something on the box
    (LOCAL_PEER, "http://testserver", {}, True),
    (LOCAL_PEER, f"http://{ONION}", {}, False),
    (OUTSIDE, "http://testserver", {"X-OneMind-Path": "lan"}, False),
    ((str(MESH_NETS[0].network_address + 1), 50000), "http://testserver", {}, False),
    ((str(POD_NETS[0].network_address + 7), 50000), "http://testserver", {}, False),           # an app's pod
    (("127.0.0.9", 50000), "http://testserver", {"X-OneMind-Path": "lan"}, True),
    (("127.0.0.9", 50000), "http://testserver", {"X-OneMind-Path": "tor"}, False),
    (("127.0.0.9", 50000), "http://testserver", {}, False),
])
def test_the_hubs_own_reads_have_the_place_of_the_real_request(hub, monkeypatch, peer, base_url, headers, home):
    identity, seen = hub.app.state.identity, []
    is_home = identity.is_home

    def noted(request):
        result = is_home(request)
        path = request.scope.get(SCOPE_PATH_KEY) or identity.classify_path(request.client.host, request.headers)
        seen.append((request.url.path == BRIEF, result, path, request.url.path != BRIEF
                     and screenpeer.from_box_screen(request)))
        return result

    key = SoftAuthenticator()
    register_passkey(hub, key)
    challenge = hub.post("/v1/auth/login/options").json()["publicKey"]["challenge"]
    signed = hub.post("/v1/auth/login", json={"passkey": key.assert_(challenge), "client": "cli"})
    bearer = {"Authorization": f"Bearer {signed.json()['access_token']}"}
    monkeypatch.setattr(identity, "is_home", noted)
    assert at(hub, peer, base_url).get(BRIEF, headers={**bearer, **headers}).status_code == 200
    real = {row[1:3] for row in seen if row[0]}
    inner = {row[1:3] for row in seen if not row[0]}
    assert real == inner and {result for result, _ in real} == {home}
    assert not any(row[3] for row in seen)  # and none of them passes for the browser on the box's screen itself
