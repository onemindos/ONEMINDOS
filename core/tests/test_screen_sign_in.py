# SPDX-License-Identifier: Apache-2.0
"""WO-72, the hub's side of the box's one sign-in screen (identity/screenlock.py, screenpeer.py).

GET /v1/auth/screen/people gives the tiles to a program of the box screen's own account and to nobody else, and
POST /v1/auth/screen/unlock takes the chosen person or a typed sign-in name: then only that person's password counts."""
from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from conftest import OWNER
from files_support import audit_events
from onemind_core import screenpeer
from onemind_core.app import create_app
from onemind_core.display import DisplaySettings
from onemind_core.errors import ApiError
from onemind_core.guard import GuardMiddleware, LimitSettings
from onemind_core.identity import crypto, screenlock
from onemind_core.identity.crypto import hash_password, totp_code
from onemind_core.identity.models import SessionRow, UserRow
from onemind_core.identity.screenlock import FACTOR_COOKIE, ScreenLock
from test_identity import LOCAL_PEER, PASSWORD, claim_owner, confirm_setup_kit, csrf, id_settings, setup_owner

PEOPLE, UNLOCK = "/v1/auth/screen/people", "/v1/auth/screen/unlock"
HANDOFF = "/v1/auth/screen/handoff"
LOCAL_FORM = {"Origin": "null", "Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"}
BOX, GATEWAY = ("127.0.0.1", 40000), "http://127.0.0.1:8080"
ANA, MARIA = "ana's own password", "maria's own password"


class Box:
    """A box with two owners (Zeus, Ana) and an adult (Maria), each with their own password."""

    def __init__(self, app, clock, settings, folder, uid):
        self.app, self.clock, self.settings, self.folder, self.uid = app, clock, settings, folder, uid
        self.svc = app.state.identity
        self.zeus = self.svc.active_owner_ids()[0]
        self.ana = self.add("usr_ana", "ana", "Ana", "owner", ANA)
        self.maria = self.add("usr_maria", "maria", "Maria", "adult", MARIA)
        self.screen = self.client()

    def add(self, uid, username, name, role, password, **more) -> str:
        now = self.svc.now()
        self.svc.repo.add(UserRow(id=uid, username=username, display_name=name, role=role, created_at=now, updated_at=now,
                                  password_hash=hash_password(password) if password else None, **more))
        return uid

    def client(self, peer=BOX, base_url=GATEWAY, **headers) -> TestClient:
        return TestClient(self.app, client=peer, base_url=base_url, headers=headers)

    def sign_in(self, username, password) -> TestClient:
        """A sign-in in the browser on the box's screen: a screen session."""
        c = self.client()
        r = c.post("/v1/auth/login", json={"username": username, "password": password})
        assert r.status_code == 200, r.text
        return c

    def names(self) -> list[str]:
        r = self.screen.get(PEOPLE)
        assert r.status_code == 200, r.text
        return [p["name"] for p in r.json()["people"]]

    def unlock(self, password, **who):
        return self.screen.post(UNLOCK, json={"password": password, **who})

    def tries(self) -> list[dict]:
        return [e["data"]["payload"] for e in audit_events(self.settings) if e["event"] == "auth.screen.unlock_failed"]


@pytest.fixture
def box(settings, clock, executor, tmp_path, monkeypatch):
    yield from start_box(settings, clock, executor, tmp_path, monkeypatch)


@pytest.fixture
def strict_box(settings, clock, executor, tmp_path, monkeypatch):
    """The box with the real limits of the whole address (conftest.py turns them up), and that limit's own clock."""
    now = {"value": 1000.0}
    settings = replace(settings, sections={**settings.sections, "limits": LimitSettings()})
    for box in start_box(settings, clock, executor, tmp_path, monkeypatch):
        layer = box.app.middleware_stack
        while not isinstance(layer, GuardMiddleware):
            layer = layer.app
        monkeypatch.setattr(layer.auth, "now", lambda: now["value"])
        yield box, now


def start_box(settings, clock, executor, tmp_path, monkeypatch):
    uid = {"value": 965}
    monkeypatch.setattr(screenpeer, "screen_uid", lambda: 965)
    monkeypatch.setattr(screenpeer, "peer_uid", lambda client, server: uid["value"])
    folder = tmp_path / "display"
    s = id_settings(settings)
    s = replace(s, sections={**s.sections, "display": DisplaySettings(dir=folder, outputs_file=tmp_path / "outputs.json")})
    app = create_app(s, clock=clock, executor=executor)
    with TestClient(app, client=LOCAL_PEER) as lan:
        setup_owner(lan)
        yield Box(app, clock, settings, folder, uid)


def issue_handoff(box, **more):
    result = box.screen.post(f"{HANDOFF}/unlock", json={"username": "zeus", "password": PASSWORD, **more})
    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    return result.json()


def open_handoff(box, code):
    assert box.screen.post(f"{HANDOFF}/open", data={"grant": code}).status_code == 204


def redeem(client, code, headers=LOCAL_FORM):
    return client.post(f"{HANDOFF}/redeem", data={"grant": code}, headers=headers, follow_redirects=False)


@pytest.mark.parametrize("desktop", [False, True])
def test_first_owner_setup_needs_native_handoff_for_desktop_rights(settings, clock, executor, tmp_path, monkeypatch,
                                                                 desktop):
    monkeypatch.setattr(screenpeer, "screen_uid", os.geteuid)
    monkeypatch.setattr(screenpeer, "peer_uid", lambda client, server: os.geteuid())
    if desktop:
        (tmp_path / "programs").write_text("browser terminal files\n")
    settings = id_settings(settings)
    display = DisplaySettings(dir=tmp_path / "display", session_dir=tmp_path)
    settings = replace(settings, sections={**settings.sections, "display": display})
    app = create_app(settings, clock=clock, executor=executor)
    with (TestClient(app, client=BOX, base_url=GATEWAY) as program,
          TestClient(app, client=BOX, base_url=GATEWAY, headers={"Sec-Fetch-Site": "same-origin"}) as browser,
          TestClient(app, client=LOCAL_PEER) as lan):
        assert program.get(f"{HANDOFF}/state").json() == {"state": "waiting", "pending": False}
        response = claim_owner(browser, username="operator", password=PASSWORD)
        assert response.status_code == 201, response.text
        setup_id = response.json()["session"]["id"]
        assert program.get(f"{HANDOFF}/state").json() == {"state": "waiting", "pending": False}
        assert browser.get(f"{HANDOFF}/state").status_code == lan.get(f"{HANDOFF}/state").status_code == 404
        assert lan.post("/v1/auth/login", json={"username": "operator", "password": PASSWORD}).status_code == 200
        confirm_setup_kit(browser, csrf(browser))
        assert lan.get("/v1/me").status_code == 200
        assert browser.get("/v1/me").status_code == (401 if desktop else 200)
        assert program.get(f"{HANDOFF}/state").json() == {"state": "waiting", "pending": False, "enrolled": True}
        assert app.state.identity.screen.desktop_launch_generation(setup_id) is None

        if desktop:
            wrong = program.post(f"{HANDOFF}/unlock", json={"username": "operator", "password": "incorrect"})
            assert wrong.status_code == 401
            proof = program.post(f"{HANDOFF}/unlock", json={"username": "operator", "password": PASSWORD,
                                                            "next_profile": "a" * 32})
            code = proof.json()["handoff"]
            assert program.post(f"{HANDOFF}/open", data={"grant": code}).status_code == 204
            assert redeem(browser, code).status_code == 303
            seat = program.get(f"{HANDOFF}/state").json()
            assert seat["state"] == "live" and seat["owner"] is True and seat["launch_generation"]
            assert browser.post("/v1/auth/logout", headers=csrf(browser)).status_code == 204
            assert program.get(f"{HANDOFF}/state").json()["state"] == "ended"
            assert app.state.identity.screen.desktop_launch_generation() is None
            assert browser.get("/v1/me").status_code == 401
            assert lan.get("/v1/me").status_code == 200


@pytest.mark.parametrize("offer", ["present", "late", "missing"])
def test_first_owner_can_resume_setup_after_lock_without_granting_native_rights(
    settings, clock, executor, tmp_path, monkeypatch, offer,
):
    monkeypatch.setattr(screenpeer, "screen_uid", os.geteuid)
    monkeypatch.setattr(screenpeer, "peer_uid", lambda client, server: os.geteuid())
    programs = tmp_path / "programs"
    if offer == "present":
        programs.write_text("browser terminal files\n")
    settings = id_settings(settings)
    display = DisplaySettings(dir=tmp_path / "display", session_dir=tmp_path)
    settings = replace(settings, sections={**settings.sections, "display": display})
    app = create_app(settings, clock=clock, executor=executor)
    with (TestClient(app, client=BOX, base_url=GATEWAY) as program,
          TestClient(app, client=BOX, base_url=GATEWAY) as browser):
        assert claim_owner(browser, username="operator", password=PASSWORD).status_code == 201
        assert program.post("/v1/auth/screen/lock").json()["lock_screen"] is True
        password = {"username": "operator", "password": PASSWORD, "next_profile": "a" * 32}
        proof = program.post(f"{HANDOFF}/unlock", json=password).json()["handoff"]
        assert program.post(f"{HANDOFF}/open", data={"grant": proof}).status_code == 204
        assert "set-cookie" in redeem(browser, proof).headers
        assert browser.post("/v1/instance/screen/open", headers=csrf(browser),
                            json={"program": "terminal"}).status_code == 403
        setup_session = browser.get("/v1/me").json()["session"]["id"]
        assert app.state.identity.repo.get(SessionRow, setup_session).screen_app_epoch is None
        assert program.get(f"{HANDOFF}/state").json() == {"state": "waiting", "pending": False}
        assert app.state.identity.screen.desktop_launch_generation() is None
        if offer == "late":
            programs.write_text("browser terminal files\n")
        stale = program.post(f"{HANDOFF}/unlock", json=password).json()["handoff"]
        assert program.post(f"{HANDOFF}/open", data={"grant": stale}).status_code == 204
        confirm_setup_kit(browser, csrf(browser))
        assert program.get(f"{HANDOFF}/state").json() == {"state": "waiting", "pending": False, "enrolled": True}
        assert browser.get("/v1/me").status_code == (200 if offer == "missing" else 401)
        assert app.state.identity.screen.desktop_launch_generation() is None
        assert "set-cookie" not in redeem(browser, stale).headers
        proof = program.post(f"{HANDOFF}/unlock", json=password).json()["handoff"]
        assert program.post(f"{HANDOFF}/open", data={"grant": proof}).status_code == 204
        assert "set-cookie" in redeem(browser, proof).headers
        assert program.get(f"{HANDOFF}/state").json()["launch_generation"]


def test_handoff_only_once_and_for_the_verified_person(box):
    browser = box.client()
    code = issue_handoff(box)["handoff"]
    assert box.svc.screen.grant.digest != code
    assert "set-cookie" not in redeem(browser, code).headers  # lock has not opened
    open_handoff(box, code)
    result = redeem(browser, code)
    assert result.status_code == 303
    assert result.headers["location"] == "/?kiosk=1&desktop=1"
    assert code not in result.headers["set-cookie"]
    me = browser.get("/v1/me")
    assert me.status_code == 200
    assert me.json()["principal"]["id"] == box.zeus
    assert "set-cookie" not in redeem(box.client(), code).headers
    assert code not in str(audit_events(box.settings))


def test_handoff_concurrent_redemptions_only_create_one_session(box):
    code = issue_handoff(box)["handoff"]
    open_handoff(box, code)
    browsers = [box.client(), box.client()]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda browser: redeem(browser, code), browsers))
    assert sum("set-cookie" in result.headers for result in results) == 1


@pytest.mark.parametrize("elapsed,accepted", [(29.99, True), (30, False)])
def test_handoff_expiry_boundary(box, elapsed, accepted):
    code = issue_handoff(box)["handoff"]
    open_handoff(box, code)
    box.clock.advance(elapsed)
    assert ("set-cookie" in redeem(box.client(), code).headers) is accepted


def test_handoff_rejects_network_proxy_unrelated_origin_and_wrong_uid(box):
    code = issue_handoff(box)["handoff"]
    open_handoff(box, code)
    assert redeem(box.client(peer=LOCAL_PEER), code).status_code == 401
    assert redeem(box.client(**{"X-Forwarded-For": "192.0.2.31"}), code).status_code == 401
    ordinary = redeem(box.client(), code, LOCAL_FORM | {"Origin": "https://example.invalid"})
    assert "set-cookie" not in ordinary.headers
    null_origin_fetch = redeem(box.client(), code, LOCAL_FORM | {"Sec-Fetch-Mode": "cors"})
    assert "set-cookie" not in null_origin_fetch.headers
    box.uid["value"] = 123
    assert redeem(box.client(), code).status_code == 401
    box.uid["value"] = 965
    assert "set-cookie" in redeem(box.client(), code).headers


@pytest.mark.parametrize("invalidate", ["relock", "new_unlock", "disable", "restart"])
def test_handoff_invalidation(box, invalidate):
    code = issue_handoff(box)["handoff"]
    open_handoff(box, code)
    if invalidate == "relock":
        assert box.screen.post("/v1/auth/screen/lock").status_code == 200
    elif invalidate == "new_unlock":
        assert issue_handoff(box)["handoff"] != code
    elif invalidate == "disable":
        box.svc.disable_user(box.svc.principal_for(box.svc.repo.get(UserRow, box.ana)), box.zeus)
    else:
        box.svc.screen = ScreenLock(box.svc)  # fresh process-local state; identity rows are kept
    assert "set-cookie" not in redeem(box.client(), code).headers


def test_handoff_redeemed_session_locks_and_same_browser_resumes(box):
    browser = box.client()
    profile = "a" * 32
    code = issue_handoff(box, next_profile=profile)["handoff"]
    open_handoff(box, code)
    assert "set-cookie" in redeem(browser, code).headers
    seat_session = box.svc.screen.seat_session
    generation = box.screen.get(f"{HANDOFF}/state").json()["launch_generation"]
    assert generation != seat_session and generation != profile
    assert box.screen.post("/v1/auth/screen/lock").status_code == 200
    assert "launch_generation" not in box.screen.get(f"{HANDOFF}/state").json()
    assert browser.get("/v1/me").json()["reason"] == "screen_locked"
    box.svc.screen = ScreenLock(box.svc)
    resumed = issue_handoff(box, resume_profile=profile)
    assert resumed["resumed"] is True
    assert "handoff" not in resumed
    assert browser.get("/v1/me").status_code == 200
    assert box.svc.screen.seat_session == seat_session
    assert box.screen.get(f"{HANDOFF}/state").json()["launch_generation"] == generation


FACTOR_SEED = "JBSWY3DPEHPK3PXP"
# TestClient derives ASGI's server endpoint from the URL. Uvicorn supplies the numeric socket endpoint.
FACTOR_ORIGIN = "https://127.0.0.1:8080"


def factor_browser(box, profile=None):
    box.svc.repo.update(UserRow, [UserRow.id == box.zeus], {"totp_secret": FACTOR_SEED})
    code = issue_handoff(box, next_profile=profile)["handoff"]
    open_handoff(box, code)
    browser = box.client(base_url=FACTOR_ORIGIN)
    result = redeem(browser, code)
    assert result.status_code == 303
    assert result.headers["location"] == "/?screen-factor=1&kiosk=1"
    flags = result.headers["set-cookie"].lower()
    assert flags.startswith(FACTOR_COOKIE.lower())
    assert all(flag in flags for flag in ("httponly", "secure", "samesite=strict", "path=/", "max-age=300"))
    assert box.svc.cookie not in browser.cookies
    assert result.text == ""
    assert browser.get("/v1/me").status_code == 401
    return browser


def factor_code(box):
    return totp_code(FACTOR_SEED, int(box.clock.now.timestamp()) // 30)


def submit_factor(browser, code, origin=FACTOR_ORIGIN):
    return browser.post(f"{HANDOFF}/factor", data={"code": code}, headers={"Origin": origin}, follow_redirects=False)


def test_handoff_factor_success_once_and_no_other_browser(box):
    browser = factor_browser(box)
    same_browser = box.client(base_url=FACTOR_ORIGIN)
    same_browser.cookies.update(browser.cookies)
    other_browser = box.client(base_url=FACTOR_ORIGIN)
    code = factor_code(box)
    challenge = browser.cookies[FACTOR_COOKIE]
    assert submit_factor(other_browser, code).status_code == 401
    # Another page is stopped before the route (proxy.py); the route itself refuses it as well.
    assert submit_factor(browser, code, "https://example.invalid").status_code == 404
    with pytest.raises(ApiError) as foreign:
        box.svc.screen.complete_factor(Request({
            "type": "http", "method": "POST", "scheme": "https", "path": f"{HANDOFF}/factor", "query_string": b"",
            "client": BOX, "server": ("127.0.0.1", 8080), "headers": [
                (b"host", b"127.0.0.1:8080"), (b"origin", b"https://example.invalid"),
                (b"cookie", f"{FACTOR_COOKIE}={browser.cookies[FACTOR_COOKIE]}".encode())]}), code)
    assert (foreign.value.status, foreign.value.reason) == (401, "screen_factor_refused")
    with ThreadPoolExecutor(max_workers=2) as pool:
        answers = list(pool.map(lambda client: submit_factor(client, code), [browser, same_browser]))
    assert sorted(answer.status_code for answer in answers) == [303, 401]
    winner = browser if answers[0].status_code == 303 else same_browser
    assert winner.get("/v1/me").json()["session"]["auth_method"] == "password+totp"
    events = [event for event in audit_events(box.settings) if event["event"].startswith("auth.screen.")]
    assert challenge not in str(events) and code not in str(events)


@pytest.mark.parametrize("change", ["expired", "relock", "new_unlock", "disable", "password", "second_factor", "restart"])
def test_handoff_factor_has_one_generic_refusal_after_invalidation(box, change):
    browser = factor_browser(box)
    if change == "expired":
        box.clock.advance(300)
    elif change == "relock":
        box.screen.post("/v1/auth/screen/lock")
    elif change == "new_unlock":
        issue_handoff(box)
    elif change == "disable":
        box.svc.disable_user(box.svc.principal_for(box.svc.repo.get(UserRow, box.ana)), box.zeus)
    elif change == "restart":
        box.svc.screen = ScreenLock(box.svc)
    else:
        user = box.svc.repo.get(UserRow, box.zeus)
        values = {"credential_revision": (user.credential_revision or 0) + 1,
                  **({"password_hash": hash_password(ANA)} if change == "password" else {"totp_secret": None})}
        box.svc.repo.update(UserRow, [UserRow.id == box.zeus], values)
    result = submit_factor(browser, factor_code(box))
    assert result.status_code == 401 and result.json()["reason"] == "screen_factor_refused"
    assert "set-cookie" not in result.headers


def test_handoff_factor_five_tries_per_challenge_without_screen_backoff(box):
    wrong = "000000" if factor_code(box) != "000000" else "111111"
    for _ in range(2):
        browser = factor_browser(box)
        for _ in range(5):
            assert submit_factor(browser, wrong).json()["reason"] == "screen_factor_refused"
        assert submit_factor(browser, factor_code(box)).json()["reason"] == "screen_factor_refused"
    browser = factor_browser(box)
    assert submit_factor(browser, factor_code(box)).json()["reason"] == "screen_factor_refused"
    assert box.unlock(ANA, username="ana").status_code == 200


def test_handoff_factor_rejects_an_authenticator_code_replayed_after_another_unlock(box):
    code = factor_code(box)
    assert submit_factor(factor_browser(box), code).status_code == 303
    assert submit_factor(factor_browser(box), code).json()["reason"] == "screen_factor_refused"


@pytest.mark.parametrize("factor", [True, False])
def test_handoff_logout_voids_factor_and_pending_grant(box, factor):
    remote = box.sign_in("zeus", PASSWORD)
    csrf = {"OneMind-CSRF": remote.cookies[box.svc.csrf_cookie]}
    if factor:
        browser = factor_browser(box)
    else:
        code = issue_handoff(box)["handoff"]
        open_handoff(box, code)
    assert remote.post("/v1/auth/logout", headers=csrf).status_code == 204
    if factor:
        assert submit_factor(browser, factor_code(box)).json()["reason"] == "screen_factor_refused"
    else:
        assert "set-cookie" not in redeem(box.client(), code).headers


def post_screen_unlock(box, person, password, **more):
    return box.screen.post(f"{HANDOFF}/unlock", json={"person_id": person, "password": password, **more})


def test_handoff_returning_member_keeps_eligibility_but_never_the_old_cookie(box):
    ordinary = box.sign_in("maria", MARIA)
    maria = box.client()
    proof = post_screen_unlock(box, box.maria, MARIA).json()["handoff"]
    open_handoff(box, proof)
    assert "set-cookie" in redeem(maria, proof).headers
    first_generation = box.screen.get(f"{HANDOFF}/state").json()["launch_generation"]
    assert ordinary.post("/v1/auth/logout", headers={"OneMind-CSRF": ordinary.cookies[box.svc.csrf_cookie]}).status_code == 204
    assert box.screen.post("/v1/auth/screen/lock").status_code == 200
    box.svc.screen = ScreenLock(box.svc)
    assert issue_switch(box, box.zeus, PASSWORD, box.maria).get("switch")
    assert maria.get("/v1/me").status_code == 401
    box.svc.screen = ScreenLock(box.svc)
    pending = box.screen.get(f"{HANDOFF}/state").json()
    assert pending["state"] == "switching" and "session_id" not in pending
    assert "launch_generation" not in pending
    retry = post_screen_unlock(box, box.zeus, PASSWORD).json()
    assert retry["switch"] == pending["switch"]
    proof = retry["handoff"]
    assert box.screen.post(f"{HANDOFF}/open", data={"grant": proof}).status_code == 401
    assert box.screen.post(f"{HANDOFF}/cleanup", data={"grant": proof}).status_code == 204
    open_handoff(box, proof)
    zeus = box.client()
    assert "set-cookie" in redeem(zeus, proof).headers
    second_generation = box.screen.get(f"{HANDOFF}/state").json()["launch_generation"]
    assert box.screen.post("/v1/auth/screen/lock").status_code == 200
    returning = issue_switch(box, box.maria, MARIA, box.zeus)
    assert box.screen.post(f"{HANDOFF}/cleanup", data={"grant": returning["handoff"]}).status_code == 204
    open_handoff(box, returning["handoff"])
    fresh = box.client()
    assert "set-cookie" in redeem(fresh, returning["handoff"]).headers
    last_generation = box.screen.get(f"{HANDOFF}/state").json()["launch_generation"]
    assert len({first_generation, second_generation, last_generation}) == 3
    assert fresh.get("/v1/me").json()["principal"]["id"] == box.maria
    assert maria.get("/v1/me").status_code == zeus.get("/v1/me").status_code == 401


def issue_switch(box, person, password, former):
    refused = post_screen_unlock(box, person, password)
    assert refused.status_code == 409
    assert "unsaved" in refused.json()["message"]
    accepted = post_screen_unlock(box, person, password, replace_person_id=former)
    assert accepted.status_code == 200
    return accepted.json()


@pytest.mark.parametrize("how", ["logout", "revoked"])
def test_only_the_end_of_the_seats_own_session_wakes_the_screen(box, how):
    note = box.folder / "seat-ended"
    browser, other = box.client(), box.client()
    code = issue_handoff(box, next_profile="a" * 32)["handoff"]
    open_handoff(box, code)
    assert "set-cookie" in redeem(browser, code).headers
    signed_in = other.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD})
    assert signed_in.status_code == 200, signed_in.text
    csrf = lambda client: {"OneMind-CSRF": client.cookies[box.svc.csrf_cookie]}
    extra = box.client()
    assert extra.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD}).status_code == 200
    assert extra.post("/v1/auth/logout", headers=csrf(extra)).status_code == 204
    assert not note.exists()
    if how == "logout":
        assert browser.post("/v1/auth/logout", headers=csrf(browser)).status_code == 204
    else:
        assert other.delete(f"/v1/auth/sessions/{box.svc.screen.seat_session}", headers=csrf(other)).status_code == 204
    assert box.screen.get(f"{HANDOFF}/state").json()["state"] == "ended"
    assert note.is_file() and not (box.folder / "lock-request").exists()


def test_handoff_ended_seat_receipt_cannot_be_skipped_after_restart(box):
    browser = box.client()
    code = issue_handoff(box, next_profile="a" * 32)["handoff"]
    open_handoff(box, code)
    assert "set-cookie" in redeem(browser, code).headers
    old_generation = box.screen.get(f"{HANDOFF}/state").json()["launch_generation"]
    csrf = {"OneMind-CSRF": browser.cookies[box.svc.csrf_cookie]}
    assert browser.post("/v1/auth/logout", headers=csrf).status_code == 204
    ended = box.screen.get(f"{HANDOFF}/state").json()
    assert "launch_generation" not in ended
    box.svc.screen = ScreenLock(box.svc)
    assert box.screen.get(f"{HANDOFF}/state").json() == ended
    for fields in ({}, {"completed_end": "c" * 32}):
        refused = post_screen_unlock(box, box.zeus, PASSWORD, **fields)
        assert refused.status_code == 409 and refused.json()["reason"] == "desktop_ending"
    restarted = issue_handoff(box, completed_end=ended["end"], next_profile="b" * 32)
    assert restarted["prior_end"] == ended["end"]
    open_handoff(box, restarted["handoff"])
    again = box.client()
    assert "set-cookie" in redeem(again, restarted["handoff"]).headers
    assert box.screen.get(f"{HANDOFF}/state").json()["launch_generation"] != old_generation
    csrf = {"OneMind-CSRF": again.cookies[box.svc.csrf_cookie]}
    assert again.post("/v1/auth/logout", headers=csrf).status_code == 204
    assert box.screen.get(f"{HANDOFF}/state").json()["end"] != ended["end"]


def test_handoff_factor_refusal_off_the_screen_counts_toward_the_normal_guard(strict_box):
    box, _ = strict_box
    away = box.client(peer=LOCAL_PEER)
    for _ in range(11):
        r = away.post(f"{HANDOFF}/factor", data={"code": "234567"})
        assert r.status_code == 401 and r.json()["reason"] == "screen_factor_refused"
    r = away.post(f"{HANDOFF}/factor", data={"code": "234567"})
    assert r.status_code == 429 and r.json()["reason"] == "auth_backoff"
    assert issue_handoff(box)["handoff"]


@pytest.mark.parametrize("end", ["idle", "owner_revoke", "disable"])
def test_handoff_replaced_member_loses_eligibility_on_original_deadline_or_revocation(box, end):
    ordinary = box.sign_in("maria", MARIA)
    native = box.client()
    proof = post_screen_unlock(box, box.maria, MARIA).json()["handoff"]
    open_handoff(box, proof)
    assert "set-cookie" in redeem(native, proof).headers
    sid = box.svc.screen.seat_session
    assert ordinary.post("/v1/auth/logout", headers={"OneMind-CSRF": ordinary.cookies[box.svc.csrf_cookie]}).status_code == 204
    assert box.screen.post("/v1/auth/screen/lock").status_code == 200
    switch = issue_switch(box, box.ana, ANA, box.maria)
    assert box.screen.post(f"{HANDOFF}/cleanup", data={"grant": switch["handoff"]}).status_code == 204
    assert "Maria" in box.names()
    if end == "idle":
        box.clock.advance(72 * 3600)
    else:
        zeus = box.svc.principal_for(box.svc.repo.get(UserRow, box.zeus))
        if end == "owner_revoke":
            box.svc.revoke_session(None, zeus, sid)
        else:
            box.svc.disable_user(zeus, box.maria)
    box.svc.screen = ScreenLock(box.svc)
    assert "Maria" not in box.names()


# ---- the tiles --------------------------------------------------------------------------------------------------
def test_the_tiles_are_only_the_people_who_could_open_the_screen_now(box):
    box.add("usr_off", "otto", "Otto", "owner", "otto's password", disabled=True)
    box.add("usr_new", "nora", "Nora", "owner", None)
    r = box.screen.get(PEOPLE)
    assert r.json() == {"people": [{"id": box.ana, "name": "Ana"}, {"id": box.zeus, "name": "Zeus"}]}
    assert r.headers["cache-control"] == "no-store"
    # Maria can open it while she has a session on this screen, exactly as unlock() says.
    box.sign_in("maria", MARIA)
    assert sorted(box.names()) == ["Ana", "Maria", "Zeus"]
    assert box.unlock(MARIA, person_id=box.maria).status_code == 200


def test_the_person_who_used_the_screen_last_comes_first(box):
    assert box.unlock(PASSWORD, person_id=box.zeus).status_code == 200
    assert box.names() == ["Zeus", "Ana"]
    box.clock.advance(60)
    maria = box.sign_in("maria", MARIA)
    assert box.names() == ["Maria", "Ana", "Zeus"]
    box.clock.advance(60)
    assert box.unlock(ANA, person_id=box.ana).status_code == 200
    box.clock.advance(60)
    assert maria.get("/v1/me").status_code == 200    # an open dashboard keeps asking: that is not using the screen
    assert box.names() == ["Ana", "Maria", "Zeus"]
    kept = box.folder / "private-seat" / "last-person.json"
    assert kept.parent.stat().st_mode & 0o777 == 0o700
    assert kept.stat().st_mode & 0o777 == 0o600
    for broken in ("", "[]", '{"id": "usr_gone", "at": "2026-12-25T10:00:00Z"}', '{"id": "usr_ana", "at": "soon"}'):
        kept.write_text(broken)
        assert box.names() == ["Maria", "Ana", "Zeus"]


@pytest.mark.parametrize("headers", [
    {"Origin": "https://shop.example"}, {"Origin": "http://127.0.0.1:3000"}, {"Origin": "null"},
    {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}, {"Sec-Fetch-Site": "same-origin"},
    {"Host": "shop.example:8080"},                       # a page whose own name was pointed at 127.0.0.1
    {"X-Forwarded-For": "192.0.2.9"}, {"Forwarded": "for=192.0.2.9"}])
def test_a_web_page_or_a_proxy_on_the_box_never_reads_the_names(box, headers):
    r = box.client(**headers).get(PEOPLE)
    assert r.status_code == 404 and "Zeus" not in r.text


def test_the_refusal_is_word_for_word_the_answer_to_an_address_that_does_not_exist(box):
    lan = box.client(peer=LOCAL_PEER)
    refused, unknown = lan.get(PEOPLE), lan.get("/v1/auth/screen/nothing-here")
    assert (refused.status_code, refused.text) == (unknown.status_code, unknown.text) == (404, unknown.text)
    assert dict(refused.headers) == dict(unknown.headers)


def test_nobody_but_the_screens_own_account_reads_the_names(box):
    for uid in (0, 1000, None):
        box.uid["value"] = uid
        assert box.screen.get(PEOPLE).status_code == 404
    box.uid["value"] = 965
    assert box.screen.get(PEOPLE).status_code == 200
    # From the home network, also with the owner's own credential.
    assert box.client(peer=LOCAL_PEER).get(PEOPLE).status_code == 404
    assert box.client(peer=LOCAL_PEER, **OWNER).get(PEOPLE).status_code == 404


# ---- signing in as one person -----------------------------------------------------------------------------------
def test_only_the_chosen_persons_password_opens_the_screen(box):
    for who, wrong, right in (({"person_id": box.zeus}, ANA, PASSWORD), ({"username": "ana"}, PASSWORD, ANA)):
        r = box.unlock(wrong, **who)
        assert r.status_code == 401 and r.json()["reason"] == "bad_credentials"
        assert box.unlock(right, **who).status_code == 200
    assert box.unlock(ANA, username="  ANA ").json()["person"] == "Ana"
    # swaylock, the fallback, asks for no name: any owner's password opens it, as before.
    assert box.unlock(ANA).status_code == 200 and box.unlock(PASSWORD).status_code == 200
    assert box.unlock("wrong").status_code == 401
    both = box.unlock(ANA, person_id=box.ana, username="ana")
    assert both.status_code == 422 and ANA not in both.text


def test_a_wrong_name_and_a_wrong_password_get_the_same_answer(box):
    box.add("usr_off", "otto", "Otto", "owner", "otto's password", disabled=True)
    box.add("usr_new", "nora", "Nora", "owner", None)
    answers = [box.unlock("wrong", username="ana"), box.unlock("wrong", username="nobody"),
               box.unlock("wrong", person_id="usr_nobody"), box.unlock("otto's password", username="otto"),
               box.unlock("not-a-real-passwordx", username="nora"),
               box.unlock("wrong", username="ana\x00"), box.unlock("wrong", person_id="usr_ana\x00")]
    assert {(r.status_code, r.text) for r in answers} == {(401, answers[0].text)}


def test_a_name_nobody_has_costs_exactly_one_password_check_like_a_wrong_password(box, monkeypatch):
    """So the time an answer takes does not tell who has an account here. Counted is the expensive step itself (scrypt)."""
    box.unlock("wrong", username="nobody")   # the first such try in a process also makes the hash these are compared with
    spent, scrypt = [], crypto.hashlib.scrypt
    monkeypatch.setattr(crypto.hashlib, "scrypt", lambda *a, **kw: (spent.append((kw["n"], kw["r"], kw["p"])), scrypt(*a, **kw))[1])
    costs = {}
    for who in ({"username": "ana"}, {"person_id": box.ana}, {"username": "nobody"}, {"person_id": "usr_nobody"}):
        spent.clear()
        assert box.unlock("wrong", **who).status_code == 401
        costs[str(who)] = list(spent)
    assert set(map(tuple, costs.values())) == {((crypto.SCRYPT_N, crypto.SCRYPT_R, crypto.SCRYPT_P),)}, costs


def test_a_right_password_of_someone_who_may_not_open_the_screen_says_so(box):
    r = box.unlock(MARIA, username="maria")
    assert (r.status_code, r.json()["reason"]) == (403, "owner_only")
    assert r.json()["message"] == "Only an owner can open this screen after a restart."
    # Without her name nothing changes: her password is simply not one that opens this screen.
    assert box.unlock(MARIA).status_code == 401
    # With a session on the screen she may, and it opens her own session only.
    zeus, maria = box.sign_in("zeus", PASSWORD), box.sign_in("maria", MARIA)
    assert box.screen.post("/v1/auth/screen/lock").json()["locked_sessions"] == 2
    assert box.unlock(MARIA, person_id=box.maria).json() == {"unlocked_sessions": 1, "person": "Maria"}
    assert maria.get("/v1/me").status_code == 200
    assert zeus.get("/v1/me").json()["reason"] == "screen_locked"


def test_one_limit_for_the_whole_screen_whatever_names_are_tried(box):
    tries = [{"person_id": box.zeus}, {"person_id": box.ana}, {"username": "maria"}, {"username": "nobody"}, {}]
    for n in range(10):
        assert box.unlock("wrong", **tries[n % len(tries)]).status_code == 401
    for who in ({"person_id": box.ana}, {"username": "ana"}, {}):
        r = box.unlock(ANA, **who)
        assert r.status_code == 429 and 14 * 60 < r.json()["retry_after_s"] <= 15 * 60 + 1
    box.clock.advance(15 * 60 + 1)
    assert box.unlock(ANA, person_id=box.ana).status_code == 200


# ---- "Too many tries. Wait 12 minutes.": the real wait, for each of the two limits ---------------------------------
def wait_of(r, reason) -> int:
    """The seconds a refused try has to wait: the same number in Retry-After and in the body, and which limit it is."""
    assert (r.status_code, r.json()["error"], r.json()["reason"]) == (429, "rate_limited", reason), r.text
    assert int(r.headers["retry-after"]) == r.json()["retry_after_s"]
    return int(r.headers["retry-after"])


def test_the_screens_own_limit_says_how_long_the_wait_really_is(box):
    for _ in range(10):
        assert box.unlock("wrong", person_id=box.ana).status_code == 401
    first = wait_of(box.unlock(ANA, person_id=box.ana), "too_many_failures")
    assert 15 * 60 <= first <= 15 * 60 + 1
    box.clock.advance(200)
    assert wait_of(box.unlock(ANA, username="ana"), "too_many_failures") == first - 200
    assert wait_of(box.unlock(ANA), "too_many_failures") == first - 200    # the fallback lock hears the same
    tried = len(box.tries())
    box.clock.advance(first - 200)                                        # exactly as long as it said
    assert box.unlock(ANA, person_id=box.ana).status_code == 200 and len(box.tries()) == tried == 10


def test_the_limit_of_the_whole_address_says_how_long_too_and_no_password_was_checked(strict_box):
    box, now = strict_box
    for _ in range(11):      # wrong tokens from another program on the box, never a try at the screen
        assert box.client(Authorization="Bearer not-a-real-token").get("/v1/me").status_code == 401
    assert wait_of(box.unlock(ANA, person_id=box.ana), "auth_backoff") == 900
    now["value"] += 180.5
    for who in ({"username": "ana"}, {}):
        assert wait_of(box.unlock(ANA, **who), "auth_backoff") == 720      # 719.5 seconds left: rounded up, never down
    assert wait_of(box.screen.get(PEOPLE), "auth_backoff") == 720          # the tiles wait as well: the screen says why
    assert box.tries() == []                                               # not one of them was a wrong password
    now["value"] += 719.5
    assert box.unlock(ANA, person_id=box.ana).status_code == 200


def test_with_both_limits_running_the_wait_is_the_longer_one(strict_box):
    box, now = strict_box
    for _ in range(10):
        assert box.unlock("wrong", person_id=box.ana).status_code == 401
    box.clock.advance(30)
    now["value"] += 30
    assert box.client(Authorization="Bearer not-a-real-token").get("/v1/me").status_code == 401   # the 11th in a minute
    wait = wait_of(box.unlock(ANA, person_id=box.ana), "auth_backoff")
    assert wait == 900
    box.clock.advance(wait)
    now["value"] += wait
    assert box.unlock(ANA, person_id=box.ana).status_code == 200           # the screen's own limit was over before it


def test_every_try_is_in_the_audit_log_and_a_mistyped_name_is_not(box):
    box.unlock("wrong", person_id=box.ana)
    box.unlock("wrong", username="my secret, typed in the wrong field")
    box.unlock("wrong")
    box.unlock(MARIA, username="maria")
    assert box.tries() == [{"reason": "bad_credentials", "user_id": box.ana}, {"reason": "bad_credentials", "user_id": None},
                           {"reason": "bad_credentials"}, {"reason": "owner_only", "user_id": box.maria}]
    box.unlock(ANA, person_id=box.ana)
    log = box.settings.audit_path.read_text()
    assert audit_events(box.settings)[-1]["data"]["payload"] == {"session_ids": [], "user_id": box.ana}
    assert "typed in the wrong field" not in log and ANA not in log and MARIA not in log


def test_naming_a_person_does_not_open_the_screen_from_elsewhere(box):
    r = box.client(peer=LOCAL_PEER).post(UNLOCK, json={"password": ANA, "person_id": box.ana})
    assert r.status_code == 403 and r.json()["reason"] == "screen_not_at_box"


def test_handoff_idle_ack_requires_live_exact_local_seat_and_expires(box, monkeypatch):
    import onemind_core.identity.screenlock as lock_module

    now = [100.0]
    monkeypatch.setattr(lock_module, "_boot_time", lambda: now[0])
    profile = "a" * 32
    grant = issue_handoff(box, next_profile=profile)["handoff"]
    open_handoff(box, grant)
    browser = box.client()
    assert "set-cookie" in redeem(browser, grant).headers
    preference, active = f"{HANDOFF}/idle", f"{HANDOFF}/idle-active"

    def choose(client, minutes):
        return client.post(preference, json={"minutes": minutes}, headers=csrf(client))

    assert choose(browser, 5).json() == {"lease_ms": 0, "covered": False}
    assert box.screen.get(f"{HANDOFF}/state").json()["idle_seconds"] == 300
    assert browser.post(preference, json={"minutes": 5}).status_code == 403
    assert choose(box.sign_in("zeus", PASSWORD), 5).status_code == 404
    body = {"profile": profile, "seconds": 300}
    assert box.client(peer=LOCAL_PEER).post(active, json=body).status_code == 404
    assert box.screen.post(active, json=body, headers={"Sec-Fetch-Site": "same-origin"}).status_code == 404
    assert box.screen.post(active, json={**body, "profile": "b" * 32}).status_code == 204
    assert choose(browser, 5).json() == {"lease_ms": 0, "covered": False}
    assert box.screen.post(active, json=body).status_code == 204
    assert choose(browser, 5).json() == {"lease_ms": 7000, "covered": False}
    now[0] += 7
    assert choose(browser, 5).json() == {"lease_ms": 0, "covered": False}
    assert choose(browser, 60).json() == {"lease_ms": 0, "covered": False}
    assert box.screen.get(f"{HANDOFF}/state").json()["idle_seconds"] == 600
    box.screen.post("/v1/auth/screen/lock")
    assert browser.get("/v1/me").status_code == 401
    assert box.screen.post(active, json={**body, "seconds": 600, "covered": True}).status_code == 204
    assert choose(browser, 5).json() == {"lease_ms": 7000, "covered": True}
    assert box.screen.get(f"{HANDOFF}/state").json()["idle_seconds"] == 600


def test_handoff_arrival_reports_only_the_live_local_native_idle_policy(box, monkeypatch):
    import onemind_core.identity.screenlock as lock_module

    clock = [120.0]
    monkeypatch.setattr(lock_module, "_boot_time", lambda: clock[0])
    profile = "a" * 32
    browser = box.client()
    grant = issue_handoff(box, next_profile=profile)["handoff"]
    open_handoff(box, grant)
    assert "set-cookie" in redeem(browser, grant).headers
    remote = box.client(peer=LOCAL_PEER)
    remote.cookies.update(browser.cookies)
    idle = f"{HANDOFF}/idle"
    params = {"minutes": 0, "arrival": True}

    def arrival(client=browser):
        return client.post(idle, json=params, headers=csrf(client))

    clock[0] += 30
    box.clock.advance(16 * 60)
    assert "idle_seconds" not in arrival().json()
    assert browser.post(idle, json={"minutes": 5}, headers=csrf(browser)).status_code == 200
    assert box.screen.post(f"{HANDOFF}/idle-active", json={"profile": profile, "seconds": 300}).status_code == 204
    assert browser.get("/v1/me").status_code == 200
    assert arrival().json() == {"lease_ms": 7000, "covered": False, "fresh": False, "idle_seconds": 300}
    assert arrival(remote).status_code == 404
    assert box.screen.get(f"{HANDOFF}/state").json()["idle_seconds"] == 300
    clock[0] += 7
    assert "idle_seconds" not in arrival().json()
    box.clock.advance(16 * 60)
    assert browser.get("/v1/me").json()["reason"] == "screen_locked"
    assert box.screen.post(f"{HANDOFF}/idle-active", json={
        "profile": profile, "seconds": 300, "covered": True,
    }).status_code == 204
    assert "idle_seconds" not in arrival().json()
    assert browser.post("/v1/auth/logout", headers=csrf(browser)).status_code == 204
    assert browser.post(idle, json=params).status_code == 401


def test_handoff_fallback_lock_only_accepts_box_page_and_issues_no_grant(box):
    path = f"{HANDOFF}/fallback-lock"
    good = {"Origin": GATEWAY, "Sec-Fetch-Site": "same-origin"}
    bad = [
        (box.client(peer=LOCAL_PEER), good),
        (box.client(), {"Origin": "http://unauthorized.invalid", "Sec-Fetch-Site": "cross-site"}),
        (box.client(), {"Origin": GATEWAY}),
        (box.client(), {**good, "X-Forwarded-For": "192.0.2.31"}),
    ]
    browser = box.sign_in("zeus", PASSWORD)
    for client, headers in bad:
        assert client.post(path, headers=headers).status_code == 404
        assert browser.get("/v1/me").status_code == 200
        assert not (box.folder / "lock-request").exists()
    assert box.client().post(path, headers=good).status_code == 404  # no failed handoff or authenticated lease
    issue_handoff(box)  # simulated delivery never opened
    box.clock.advance(30)
    assert box.client().get(path, headers={"Sec-Fetch-Site": "same-origin"}).status_code == 204
    assert box.client().post(path, headers=good).status_code == 204
    assert browser.get("/v1/me").status_code == 401
    assert box.svc.screen.grant is None and box.svc.screen.factor is None


def test_handoff_fallback_reports_only_current_expired_proof_and_audits_causes(box):
    grant = issue_handoff(box)["handoff"]
    assert "fallback" not in box.screen.get(f"{HANDOFF}/state").json()
    redeem(box.client(), grant)
    open_handoff(box, grant)
    box.clock.advance(30)
    assert box.screen.get(f"{HANDOFF}/state").json()["fallback"] is True
    assert redeem(box.client(), grant).headers["location"] == "/?kiosk=1&desktop-fallback=1"
    assert redeem(box.client(peer=LOCAL_PEER), grant).status_code == 401
    newer = issue_handoff(box)["handoff"]
    assert "fallback" not in box.screen.get(f"{HANDOFF}/state").json()
    open_handoff(box, newer)
    assert "set-cookie" in redeem(box.client(), newer).headers
    assert "set-cookie" not in redeem(box.client(), newer).headers
    events = audit_events(box.settings)
    reasons = {event["data"]["payload"]["reason"] for event in events if event["event"] == "auth.screen.handoff_refused"}
    assert {"not_opened", "expired", "not_box_window", "already_used"} <= reasons
    assert grant not in str(events) and newer not in str(events)


@pytest.mark.parametrize("profile_hint", [None, "c" * 32], ids=["missing", "different"])
def test_handoff_missing_profile_holds_old_row_without_granting_fallback_launches(box, profile_hint):
    first_profile, fresh_profile = "a" * 32, "b" * 32
    original = box.client()
    first = issue_handoff(box, next_profile=first_profile)["handoff"]
    open_handoff(box, first)
    assert "set-cookie" in redeem(original, first).headers
    old_session = box.svc.screen.seat_session
    path = f"{HANDOFF}/fallback-lock"
    ordinary_page = {"Sec-Fetch-Site": "same-origin"}
    assert box.screen.get(f"{HANDOFF}/state").json()["state"] == "live"
    assert original.get("/v1/me").status_code == 200

    fresh = issue_handoff(box, resume_profile=profile_hint, next_profile=fresh_profile)["handoff"]
    assert box.screen.get(f"{HANDOFF}/state").json()["state"] == "locked"
    assert "fallback" not in box.screen.get(f"{HANDOFF}/state").json()
    assert original.get("/v1/me").json()["reason"] == "screen_locked"
    assert box.client().get(path, headers=ordinary_page).status_code == 404
    open_handoff(box, fresh)
    box.clock.advance(30)

    state = box.screen.get(f"{HANDOFF}/state").json()
    assert state["state"] == "locked" and state["fallback"] is True and state["pending"] is False
    assert "set-cookie" not in redeem(box.client(), fresh).headers
    assert box.client(peer=LOCAL_PEER).get(path, headers=ordinary_page).status_code == 404
    assert box.client().get(path, headers=ordinary_page).status_code == 204
    ordinary = box.sign_in("ana", ANA)
    assert ordinary.get("/v1/me").json()["principal"]["id"] == box.ana
    assert box.svc.screen.seat_session == old_session
    assert original.get("/v1/me").json()["reason"] == "screen_locked"

    button = {**ordinary_page, "Origin": GATEWAY}
    assert box.client().post(path, headers=button).status_code == 204
    assert "fallback" not in box.screen.get(f"{HANDOFF}/state").json()
    assert box.client().get(path, headers=ordinary_page).status_code == 404
    assert original.get("/v1/me").json()["reason"] == "screen_locked"
    replacement = box.client()
    retry = issue_handoff(box, next_profile=fresh_profile)["handoff"]
    open_handoff(box, retry)
    assert "set-cookie" in redeem(replacement, retry).headers
    assert replacement.get("/v1/me").json()["principal"]["id"] == box.zeus
    assert original.get("/v1/me").status_code == 401


def test_handoff_restart_loses_only_the_failed_proof_and_allows_fresh_native_reacquisition(box):
    first_profile, next_profile = "a" * 32, "b" * 32
    original = box.client()
    grant = issue_handoff(box, next_profile=first_profile)["handoff"]
    open_handoff(box, grant)
    assert "set-cookie" in redeem(original, grant).headers
    previous = box.svc.screen.seat_session
    lost = issue_handoff(box, next_profile=next_profile)["handoff"]
    box.clock.advance(30)
    assert box.screen.get(f"{HANDOFF}/state").json()["fallback"] is True

    box.svc.screen = ScreenLock(box.svc)
    state = box.screen.get(f"{HANDOFF}/state").json()
    assert state["state"] == "locked" and "fallback" not in state
    assert not ({"grant", "handoff", "held_session", "session_id", "cookie"} & state.keys())
    assert box.svc.screen.seat_session == previous
    assert original.get("/v1/me").json()["reason"] == "screen_locked"
    assert "set-cookie" not in redeem(box.client(), lost).headers

    fresh = box.client()
    grant = issue_handoff(box, next_profile=next_profile)["handoff"]
    open_handoff(box, grant)
    assert "set-cookie" in redeem(fresh, grant).headers
    assert fresh.get("/v1/me").json()["principal"]["id"] == box.zeus
    assert original.get("/v1/me").status_code == 401


def test_handoff_actual_profile_resume_has_no_fallback_and_preserves_exact_cookie(box):
    profile = "a" * 32
    browser = box.client()
    code = issue_handoff(box, next_profile=profile)["handoff"]
    open_handoff(box, code)
    assert "set-cookie" in redeem(browser, code).headers
    assert box.screen.post("/v1/auth/screen/lock").status_code == 200
    assert "fallback" not in box.screen.get(f"{HANDOFF}/state").json()
    assert issue_handoff(box, resume_profile=profile)["resumed"] is True
    box.clock.advance(30)
    assert "fallback" not in box.screen.get(f"{HANDOFF}/state").json()
    assert browser.get("/v1/me").json()["principal"]["id"] == box.zeus


def test_handoff_fresh_dashboard_arrival_requires_its_current_local_cookie(box, monkeypatch):
    import onemind_core.identity.screenlock as lock_module

    clock = [120.0]
    monkeypatch.setattr(lock_module, "_boot_time", lambda: clock[0])
    window = box.client()
    grant = issue_handoff(box, next_profile="a" * 32)["handoff"]
    open_handoff(box, grant)
    assert "set-cookie" in redeem(window, grant).headers
    url = f"{HANDOFF}/idle"
    params = {"minutes": 0, "arrival": True}
    assert box.client().post(url, json=params).status_code == 401
    ordinary = box.sign_in("zeus", PASSWORD)
    assert ordinary.post(url, json=params, headers=csrf(ordinary)).status_code == 404
    assert window.post(url, json=params).status_code == 403
    assert window.get("/v1/me").status_code == 200
    assert window.post(url, json=params, headers=csrf(window)).json() == {
        "lease_ms": 0, "covered": False, "fresh": True,
    }
    clock[0] += 30
    assert window.post(url, json=params, headers=csrf(window)).json()["fresh"] is False
    assert box.screen.post("/v1/auth/screen/lock").status_code == 200
    assert window.post(url, json=params, headers=csrf(window)).json()["fresh"] is False


@pytest.mark.parametrize("hours, renew", [(73, False), (31 * 24, True)])
def test_handoff_age_keeps_the_old_desktop_and_denies_the_cookie_until_actual_unlock(box, hours, renew):
    profile, next_profile = "a" * 32, "b" * 32
    old_browser = box.client()
    grant = issue_handoff(box, next_profile=profile)["handoff"]
    open_handoff(box, grant)
    assert "set-cookie" in redeem(old_browser, grant).headers
    if renew:
        for _ in range(29):
            box.clock.advance(24 * 3600)
            assert box.screen.post("/v1/auth/screen/lock").status_code == 200
            assert issue_handoff(box, resume_profile=profile)["resumed"] is True
            assert old_browser.get("/v1/me").status_code == 200
        box.clock.advance((hours - 29 * 24) * 3600)
    else:
        box.clock.advance(hours * 3600)
    old_seat = box.svc.screen.seat_session
    box.svc.screen = ScreenLock(box.svc)
    before = box.screen.get(f"{HANDOFF}/state").json()
    assert before["state"] == "locked" and before["age_locked"] is True and before["person_id"] == box.zeus
    assert "end" not in before and "launch_generation" not in before
    assert old_browser.get("/v1/me").json()["reason"] == "screen_locked"
    assert box.svc.screen.seat_session == old_seat

    result = issue_handoff(box, resume_profile=profile, next_profile=next_profile)
    if renew:
        assert "handoff" in result and "switch" not in result and "prior_end" not in result
        assert old_browser.get("/v1/me").status_code == 401
        open_handoff(box, result["handoff"])
        replacement = box.client()
        assert "set-cookie" in redeem(replacement, result["handoff"]).headers
        active = replacement.get("/v1/me")
        assert active.status_code == 200 and active.json()["principal"]["id"] == box.zeus
        assert old_browser.get("/v1/me").status_code == 401
    else:
        assert result["resumed"] is True and "handoff" not in result
        assert old_browser.get("/v1/me").status_code == 200
        assert box.svc.screen.seat_session == old_seat
    assert box.screen.get(f"{HANDOFF}/state").json()["state"] == "live"


def test_handoff_aged_seat_still_requires_switch_confirmation(box):
    old = box.client()
    grant = issue_handoff(box, next_profile="a" * 32)["handoff"]
    open_handoff(box, grant)
    assert "set-cookie" in redeem(old, grant).headers
    box.clock.advance(73 * 3600)
    reply = box.screen.post(f"{HANDOFF}/unlock", json={"username": "ana", "password": ANA, "next_profile": "b" * 32})
    assert reply.status_code == 409 and reply.json()["reason"] == "screen_switch_confirmation"
    assert box.unlock(ANA, username="ana").json()["reason"] == "screen_switch_confirmation"
    assert box.screen.get(f"{HANDOFF}/state").json()["person_id"] == box.zeus


def test_handoff_aged_authenticator_seat_requires_new_code_and_keeps_the_desktop(box):
    original = factor_browser(box, profile="a" * 32)
    assert submit_factor(original, factor_code(box)).status_code == 303
    box.clock.advance(73 * 3600)
    offer = issue_handoff(box, resume_profile="a" * 32, next_profile="b" * 32)
    assert "handoff" in offer and "switch" not in offer
    open_handoff(box, offer["handoff"])
    current = box.client(base_url=FACTOR_ORIGIN)
    assert redeem(current, offer["handoff"]).headers["location"] == "/?screen-factor=1&kiosk=1"
    assert current.get("/v1/me").status_code == 401
    assert box.screen.get(f"{HANDOFF}/state").json()["state"] == "locked"
    assert submit_factor(current, factor_code(box)).status_code == 303
    assert current.get("/v1/me").status_code == 200
    assert original.get("/v1/me").status_code == 401


@pytest.mark.parametrize("restart", [False, True], ids=["existing-gateway", "restarted-gateway"])
def test_handoff_plain_pam_unlock_after_sign_out_needs_matching_native_receipt(box, restart):
    browser = box.client()
    grant = issue_handoff(box, next_profile="a" * 32)["handoff"]
    open_handoff(box, grant)
    assert "set-cookie" in redeem(browser, grant).headers
    assert browser.post("/v1/auth/logout", headers=csrf(browser)).status_code == 204
    if restart:
        box.svc.screen = ScreenLock(box.svc)
    nonce = box.screen.get(f"{HANDOFF}/state").json()["end"]
    assert box.unlock("wrong password", completed_end=nonce).status_code == 401
    assert box.unlock(PASSWORD).status_code == 409
    assert box.unlock(PASSWORD, completed_end="c" * 32).status_code == 409
    assert box.client(**{"Sec-Fetch-Site": "same-origin"}).post(
        UNLOCK, json={"password": PASSWORD, "completed_end": nonce},
    ).status_code == 409
    assert box.unlock(PASSWORD, completed_end=nonce).status_code == 200
    assert browser.get("/v1/me").status_code == 401
    box.svc.screen = ScreenLock(box.svc)
    assert box.screen.get(f"{HANDOFF}/state").json()["state"] == "waiting"


def test_handoff_plain_pam_unlock_does_not_treat_age_as_an_end(box):
    browser = box.client()
    grant = issue_handoff(box, next_profile="a" * 32)["handoff"]
    open_handoff(box, grant)
    assert "set-cookie" in redeem(browser, grant).headers
    box.clock.advance(31 * 24 * 3600)
    assert box.unlock(PASSWORD).status_code == 200
    covered = box.screen.get(f"{HANDOFF}/state").json()
    assert covered["state"] == "locked" and "age_locked" not in covered and "launch_generation" not in covered
    assert browser.get("/v1/me").status_code == 401
    assert box.screen.post("/v1/auth/screen/lock").status_code == 200
    assert box.screen.get(f"{HANDOFF}/state").json()["age_locked"] is True


@pytest.mark.parametrize("change", ["disabled", "credentials", "revoked"])
def test_handoff_aged_seat_reports_real_ends_without_resurrecting_the_cookie(box, change):
    browser = box.client()
    grant = issue_handoff(box, next_profile="a" * 32)["handoff"]
    open_handoff(box, grant)
    assert "set-cookie" in redeem(browser, grant).headers
    box.clock.advance(73 * 3600)
    assert box.screen.get(f"{HANDOFF}/state").json()["age_locked"] is True
    if change == "disabled":
        box.svc.repo.update(UserRow, [UserRow.id == box.zeus], {"disabled": True})
    elif change == "credentials":
        user = box.svc.repo.get(UserRow, box.zeus)
        box.svc.repo.update(UserRow, [UserRow.id == box.zeus], {"credential_revision": (user.credential_revision or 0) + 1})
    else:
        from onemind_core.identity.models import SessionRow

        box.svc.repo.update(SessionRow, [SessionRow.id == box.svc.screen.seat_session], {"revoked_at": box.svc.now()})
    state = box.screen.get(f"{HANDOFF}/state").json()
    assert state["state"] == "ended" and "end" in state and "person_id" not in state
    assert browser.get("/v1/me").status_code == 401


@pytest.mark.parametrize("phase", ["ended", "switching"])
@pytest.mark.parametrize("legacy", [False, True])
def test_handoff_restart_signals_only_the_current_native_close_once(box, monkeypatch, phase, legacy):
    boot_id = box.folder.parent / "boot-id"
    boot_id.write_text("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa\n")
    monkeypatch.setattr(screenlock, "BOOT_ID_PATH", boot_id)
    directory = box.folder.parent / "kiosk"
    directory.mkdir()
    enabled = directory / "enabled"
    enabled.write_text("original")
    signal = directory / "restart"
    monkeypatch.setenv("ONEMIND_KIOSK_FLAG", str(enabled))
    browser = box.client()
    grant = issue_handoff(box, next_profile="a" * 32)["handoff"]
    open_handoff(box, grant)
    assert "set-cookie" in redeem(browser, grant).headers
    path = f"{HANDOFF}/restart"
    assert box.screen.post(path, json={"nonce": "d" * 32}).status_code == 404
    if phase == "ended":
        assert browser.post("/v1/auth/logout", headers=csrf(browser)).status_code == 204
    else:
        accepted = box.screen.post(f"{HANDOFF}/unlock", json={
            "username": "ana", "password": ANA, "next_profile": "b" * 32, "replace_person_id": box.zeus,
        })
        assert accepted.status_code == 200
    state = box.screen.get(f"{HANDOFF}/state").json()
    assert state["state"] == phase
    nonce = state["end" if phase == "ended" else "switch"]
    assert box.screen.post(path, json={"nonce": "d" * 32}).status_code == 404
    assert box.client(**{"Sec-Fetch-Site": "same-origin"}).post(path, json={"nonce": nonce}).status_code == 404
    assert not signal.exists()
    assert box.screen.post(path, json={"nonce": nonce}).status_code == 409
    assert not signal.exists()
    stage = directory / ".restart-stage"
    stage.mkdir(mode=0o700)
    assert box.screen.post(path, json={"nonce": nonce}).status_code == 204
    assert signal.read_text().strip() == nonce and enabled.read_text() == "original"
    assert not list(stage.iterdir())
    if phase == "switching":
        delayed = accepted.json()["handoff"]
        assert box.screen.post(f"{HANDOFF}/cleanup", data={"grant": delayed}).status_code != 204
        assert "set-cookie" not in redeem(box.client(), delayed).headers
        assert box.screen.get(f"{HANDOFF}/state").json()["switch"] == nonce
    first = signal.stat().st_ino
    if legacy:
        saved = box.svc.screen._private_folder() / screenlock.LAST_PERSON
        document = json.loads(saved.read_text())
        document.pop("restart_boot")
        saved.write_text(json.dumps(document))
    box.svc.screen = ScreenLock(box.svc)
    assert box.screen.post(path, json={"nonce": nonce}).status_code == 208
    assert signal.stat().st_ino == first
    assert len([e for e in audit_events(box.settings) if e["event"] == "auth.screen.restart_requested"]) == 1
    boot_id.write_text("unavailable")
    assert box.screen.post(path, json={"nonce": nonce}).status_code == 409
    assert signal.stat().st_ino == first
    boot_id.write_text("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb\n")
    box.svc.screen = ScreenLock(box.svc)
    with ThreadPoolExecutor(max_workers=2) as pool:
        requests = pool.map(lambda caller: caller.post(path, json={"nonce": nonce}).status_code,
                            [box.client(), box.client()])
        assert sorted(requests) == [204, 208]
    first = signal.stat().st_ino
    assert signal.read_text().strip() == nonce
    assert box.screen.post(path, json={"nonce": nonce}).status_code == 208
    assert len([e for e in audit_events(box.settings) if e["event"] == "auth.screen.restart_requested"]) == 2
    if phase == "switching":
        fresh = issue_handoff(box, username="ana", password=ANA, next_profile="e" * 32)
        assert fresh["switch"] == nonce
        assert box.screen.post(f"{HANDOFF}/cleanup", data={"grant": fresh["handoff"]}).status_code == 204
        open_handoff(box, fresh["handoff"])
        assert "set-cookie" in redeem(box.client(), fresh["handoff"]).headers
        assert box.screen.post(path, json={"nonce": nonce}).status_code == 404
        assert signal.stat().st_ino == first
    else:
        without_receipt = box.screen.post(f"{HANDOFF}/unlock", json={"username": "zeus", "password": PASSWORD})
        assert without_receipt.status_code == 409
        fresh = issue_handoff(box, completed_end=nonce, next_profile="e" * 32)
        open_handoff(box, fresh["handoff"])
        assert "set-cookie" in redeem(box.client(), fresh["handoff"]).headers
        assert box.screen.post(path, json={"nonce": nonce}).status_code == 404


def test_handoff_completed_switch_refuses_a_stale_restart_without_a_signal(box, monkeypatch):
    directory = box.folder.parent / "kiosk"
    directory.mkdir()
    monkeypatch.setenv("ONEMIND_KIOSK_FLAG", str(directory / "enabled"))
    code = issue_handoff(box, next_profile="a" * 32)["handoff"]
    open_handoff(box, code)
    assert "set-cookie" in redeem(box.client(), code).headers
    switch = issue_switch(box, box.ana, ANA, box.zeus)
    assert box.screen.post(f"{HANDOFF}/cleanup", data={"grant": switch["handoff"]}).status_code == 204
    assert box.screen.post(f"{HANDOFF}/restart", json={"nonce": switch["switch"]}).status_code == 404
    assert not (directory / "restart").exists()
    open_handoff(box, switch["handoff"])
    assert "set-cookie" in redeem(box.client(), switch["handoff"]).headers
