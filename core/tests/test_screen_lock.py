# SPDX-License-Identifier: Apache-2.0
"""Worklist 60: the box screen's lock on the gateway's side (identity/screenlock.py).

A session the box's own screen opened is locked by the screen's idle timer (loopback, no credential), by an owner
from anywhere, or by the gateway when nobody used it for the lock-after time; while locked it is refused until an
owner, or the person it belongs to, types their password at the box."""
from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from conftest import ADULT, OWNER
from onemind_core.app import create_app
from onemind_core.display import DisplaySettings
from onemind_core.identity.crypto import totp_code
from test_identity import LOCAL_PEER, PASSWORD, csrf, id_settings, setup_owner
from test_identity_signin import enable_totp

BOX = ("127.0.0.1", 40000)


@pytest.fixture
def screen(settings, clock, executor, tmp_path):
    s = id_settings(settings)
    s = replace(s, sections={**s.sections, "display": DisplaySettings(dir=tmp_path / "display", outputs_file=tmp_path / "outputs.json")})
    app = create_app(s, clock=clock, executor=executor)
    with TestClient(app, client=LOCAL_PEER) as lan:
        app.state.test_clock = clock
        yield app, lan, tmp_path / "display"


def owner_with_totp(app, lan) -> dict:
    """The owner, with an authenticator: loopback is not the home network (a Tor daemon also connects from it), so a
    sign-in on the box's screen takes password + code or a passkey, as it does today."""
    owner = setup_owner(lan)
    app.state.totp_secret = enable_totp(lan, app.state.test_clock)
    return owner


def sign_in(app, peer, headers=None) -> TestClient:
    clock = app.state.test_clock
    c = TestClient(app, client=peer, headers=headers or {})
    code = totp_code(app.state.totp_secret, int(clock.now.timestamp()) // 30)
    r = c.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD, "totp": code})
    assert r.status_code == 200, r.text
    clock.advance(30)  # each code once
    return c


def mine(c: TestClient) -> dict:
    r = c.get("/v1/auth/sessions")
    assert r.status_code == 200, r.text
    return next(s for s in r.json() if s["current"])


def test_only_the_box_screen_opens_a_screen_session(screen):
    app, lan, _ = screen
    owner_with_totp(app, lan)
    assert mine(lan)["screen"] is False
    box = sign_in(app, BOX)
    assert mine(box)["screen"] is True and mine(box)["locked"] is False
    # A request that came through a proxy on the box is not the screen, even from loopback.
    proxied = sign_in(app, BOX, {"X-Forwarded-For": "192.0.2.9"})
    assert mine(proxied)["screen"] is False


def test_the_screen_timer_locks_and_only_a_password_at_the_box_unlocks(screen):
    app, lan, _ = screen
    owner_with_totp(app, lan)
    box = sign_in(app, BOX)
    # The idle timer on the screen (onemind-display lock) calls in over loopback with no credential.
    r = TestClient(app, client=BOX).post("/v1/auth/screen/lock")
    assert r.status_code == 200 and r.json()["locked_sessions"] == 1 and r.json()["lock_screen"] is True
    refused = box.get("/v1/auth/sessions")
    assert refused.status_code == 401 and refused.json()["reason"] == "screen_locked"
    assert lan.get("/v1/auth/sessions").status_code == 200  # a session elsewhere is not the screen's
    # Unlocking is at the box only, with a real password, rate limited like sign-in.
    away = lan.post("/v1/auth/screen/unlock", json={"password": PASSWORD})
    assert away.status_code == 403 and away.json()["reason"] == "screen_not_at_box"
    pam = TestClient(app, client=BOX)
    assert pam.post("/v1/auth/screen/unlock", json={"password": "wrong"}).status_code == 401
    ok = pam.post("/v1/auth/screen/unlock", json={"password": PASSWORD})
    assert ok.status_code == 200 and ok.json()["unlocked_sessions"] == 1
    assert box.get("/v1/auth/sessions").status_code == 200


def test_the_screen_timers_late_lock_asks_for_no_second_lock(screen):
    """Issue #2384: the idle lock shows swaylock first and its gateway call may arrive late (a gateway restart). That
    call locks the sessions, again harmlessly if already locked, and writes no lock-request, so the screen loop never
    shows a second swaylock."""
    app, lan, display = screen
    owner_with_totp(app, lan)
    box = sign_in(app, BOX)
    for _ in range(2):
        r = TestClient(app, client=BOX).post("/v1/auth/screen/lock")
        assert r.status_code == 200 and r.json()["lock_screen"] is True
    assert not (display / "lock-request").exists()
    assert box.get("/v1/auth/sessions").json()["reason"] == "screen_locked"
    ok = TestClient(app, client=BOX).post("/v1/auth/screen/unlock", json={"password": PASSWORD})
    assert ok.status_code == 200 and ok.json()["unlocked_sessions"] == 1
    assert box.get("/v1/auth/sessions").status_code == 200


def test_a_screen_session_nobody_used_locks_itself(screen, clock):
    app, lan, _ = screen
    owner_with_totp(app, lan)
    box = sign_in(app, BOX)
    clock.advance(9 * 60)
    assert box.get("/v1/auth/sessions").status_code == 200
    clock.advance(10 * 60 + 1)  # the default lock-after is 10 minutes since the last request
    r = box.get("/v1/auth/sessions")
    assert r.status_code == 401 and r.json()["reason"] == "screen_locked"
    clock.advance(60)
    assert box.get("/v1/auth/sessions").json()["reason"] == "screen_locked"  # stays locked
    # Signing out still works on a locked screen.
    assert box.post("/v1/auth/logout", headers=csrf(box)).status_code == 204


def test_an_owner_locks_the_screen_from_anywhere_and_others_cannot(screen):
    app, lan, display = screen
    owner_with_totp(app, lan)
    box = sign_in(app, BOX)
    assert TestClient(app, client=LOCAL_PEER).post("/v1/auth/screen/lock").status_code == 401  # no credential, not the box
    assert lan.post("/v1/auth/screen/lock", headers=ADULT).status_code == 403
    r = lan.post("/v1/auth/screen/lock", headers=csrf(lan))
    assert r.status_code == 200 and r.json()["locked_sessions"] == 1
    assert (display / "lock-request").is_file()  # the screen shows swaylock within seconds
    assert box.get("/v1/auth/sessions").json()["reason"] == "screen_locked"
    assert lan.post("/v1/auth/screen/lock", headers=OWNER).status_code == 200


def test_before_anyone_has_a_password_the_screen_never_locks_for_good(screen):
    app, _, display = screen
    r = TestClient(app, client=BOX).post("/v1/auth/screen/lock")
    assert r.status_code == 200 and r.json()["lock_screen"] is False


def test_the_screen_belongs_to_the_person_signed_in_on_it(screen):
    app, lan, _ = screen
    owner = owner_with_totp(app, lan)
    svc = app.state.identity
    assert svc.screen.person_id() == owner["principal"]["id"]  # no screen session: the first owner
    sign_in(app, BOX)
    assert svc.screen.person_id() == owner["principal"]["id"]
