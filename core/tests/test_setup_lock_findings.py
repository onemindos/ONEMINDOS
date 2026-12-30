# SPDX-License-Identifier: Apache-2.0
"""The first owner's setup on the box's screen: the desktop returns to its lock, and the kiosk goes on.

Everything is in process: synthetic accounts, a stand-in compositor session and recorded program starts. A recorded start
of the lock is a request only. It does not show that a real compositor covered the screen."""
from __future__ import annotations

import importlib.util
import os
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from onemind_core import screenpeer
from onemind_core.app import create_app
from onemind_core.display import DisplaySettings
from onemind_core.identity import screenlock
from onemind_core.identity.models import SessionRow
from onemind_core.identity.screenlock import ScreenLock
from test_identity import LOCAL_PEER, PASSWORD, claim_owner, confirm_setup_kit, csrf, id_settings
from test_screen_apps import browser as screen_browser
from test_screen_apps import issue, opened_window, simulate_apps
from test_screen_sign_in import BOX, GATEWAY, HANDOFF, redeem

DISPLAY = (Path(__file__).resolve().parents[2]
           / "os/rootfs/layers/onemind/usr/lib/onemind/onemind_display.py")
OWNER = {"username": "operator", "password": PASSWORD}


def load_display():
    spec = importlib.util.spec_from_file_location("onemind_display_setup_findings", DISPLAY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fake_lock_boot(monkeypatch, disp, now=time.monotonic):
    """Give the gateway and watcher the same synthetic kernel boot on any host. On the box both read Debian's boot id and
    CLOCK_BOOTTIME; a host without them (macOS) has no clock to compare, and the watcher then ends the session at once."""
    boot = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
    monkeypatch.setattr(screenlock, "_lock_boot_id", lambda: boot)
    monkeypatch.setattr(screenlock, "_boot_time", now)
    monkeypatch.setattr(disp, "lock_boot_clock", lambda: (boot, round(now() * 1e9)))


def start(settings, clock, executor, tmp_path, monkeypatch):
    """The gateway of a box where only the connection BOX belongs to the screen's own account."""
    screen = os.geteuid()   # the offer of desktop programs counts only in a file of the screen's own account
    monkeypatch.setattr(screenpeer, "screen_uid", lambda: screen)
    monkeypatch.setattr(screenpeer, "peer_uid", lambda client, server: screen if client == BOX else screen + 1)
    settings = id_settings(settings)
    display = DisplaySettings(dir=tmp_path / "display", session_dir=tmp_path)
    return create_app(replace(settings, sections={**settings.sections, "display": display}),
                      clock=clock, executor=executor)


def row(app, session_id):
    return app.state.identity.repo.get(SessionRow, session_id)


def epochs(app) -> dict:
    rows = app.state.identity.repo.all(select(SessionRow).where(SessionRow.revoked_at.is_(None)))
    return {s.id: s.screen_app_epoch for s in rows if s.screen_app_epoch is not None}


@pytest.mark.parametrize("restarted", [False, True], ids=["marker-kept", "marker-lost-by-restart"])
def test_the_desktop_asks_for_its_lock_when_a_resumed_setup_finishes(
    settings, clock, executor, tmp_path, monkeypatch, restarted,
):
    """marker-kept is the control: the same watcher loop and the same owner, in the session that opened for setup."""
    disp = load_display()
    fake_lock_boot(monkeypatch, disp)
    (tmp_path / "programs").write_text("browser terminal files\n")
    app = start(settings, clock, executor, tmp_path, monkeypatch)
    env = {"ONEMIND_SCREEN_READY": str(tmp_path / "ready"), "ONEMIND_DESKTOP_MODE": "desktop",
           "WAYLAND_DISPLAY": "wayland-0", "XDG_RUNTIME_DIR": str(tmp_path)}
    assert app.state.identity.screen.desktop_programs_offered() is True
    with (TestClient(app, client=BOX, base_url=GATEWAY) as program,
          TestClient(app, client=BOX, base_url=GATEWAY) as browser):
        # The first compositor session: no role yet, so it opens for setup and the marker says so.
        assert disp.boot_lock(env, is_configured=lambda: False) == 0
        assert disp.setup_marker(env).is_file()
        assert claim_owner(browser, **OWNER).status_code == 201

        def ask(path, body, **_):
            answer = program.post(path, json=body)
            return answer.status_code, answer.json()

        if restarted:
            app.state.identity.screen = ScreenLock(app.state.identity)
            booted = []

            def boot_lock_starts(argv, **_):
                booted.append(argv)
                return SimpleNamespace(returncode=0)

            assert disp.boot_lock(env, run=boot_lock_starts, is_configured=lambda: True) == 0
            assert booted == [disp.SWAYLOCK]
            # An account has a password by now, so the start-up lock stays until that person signs in at it.
            assert disp.boot_open(post=ask, sleep=lambda _: None, is_configured=lambda: True, find=lambda: [41],
                                  kill=lambda *_: pytest.fail("the start-up lock was lifted"), tries=1, env=env) is False
        else:
            assert ask("/v1/auth/screen/lock", {})[1]["lock_screen"] is True
        assert disp.setup_marker(env).exists() is not restarted

        grant = program.post(f"{HANDOFF}/unlock", json={**OWNER, "next_profile": "a" * 32}).json()["handoff"]
        assert program.post(f"{HANDOFF}/open", data={"grant": grant}).status_code == 204
        assert "set-cookie" in redeem(browser, grant).headers
        me = browser.get("/v1/me").json()
        assert me["setup_pending"] is True
        resumed = me["session"]["id"]

        # From here the screen is open: no lock runs. The real watcher loop follows the real gateway answers.
        requests, seats, passes, ended = [], [], [], []

        def cover(_env):
            requests.append("setup cover")
            return True

        def spawn(argv, **_):
            assert argv == disp.SWAYLOCK
            requests.append("lock request")
            return SimpleNamespace(poll=lambda: None)

        def read_seat():
            seats.append(program.get(f"{HANDOFF}/state").json())
            return seats[-1]

        def between_looks(_seconds):
            passes.append(list(requests))
            if len(passes) == 1:
                confirm_setup_kit(browser, csrf(browser))

        monkeypatch.setattr(disp, "commands", lambda conf, **_: ([], []))
        monkeypatch.setattr(disp, "publish", lambda _env: None)
        monkeypatch.setattr(disp, "end_session", ended.append)
        disp.serve(conf=str(tmp_path / "display"), sleep=between_looks, spawn=spawn, rounds=4,
                   find=lambda: (str(tmp_path), "wayland-0"), screens=lambda _env: None, running=lambda: [],
                   read_seat=read_seat, watch_seat=lambda seat: disp.finish_setup_cover(env, seat, cover))

        # What the gateway itself proves, with or without a covered screen.
        assert passes[0] == [] and seats[0] == {"state": "waiting", "pending": False}
        assert seats[1:] == [{"state": "waiting", "pending": False, "enrolled": True}] * 3
        assert row(app, resumed).locked_at is not None and row(app, resumed).page_locked_at is not None
        refused = browser.get("/v1/me")
        assert refused.status_code == 401 and refused.json()["reason"] in ("screen_locked", "session_locked")
        assert browser.post("/v1/instance/screen/open", headers=csrf(browser),
                            json={"program": "terminal"}).status_code == 401
        assert epochs(app) == {}
        assert app.state.identity.screen.desktop_launch_generation() is None

        # What the screen needs besides: one of the two existing paths asks the compositor to lock.
        assert requests, ("after the kit is saved the desktop asks for its lock; "
                          f"marker={disp.setup_marker(env).exists()}, "
                          f"lock-request file={(tmp_path / 'display' / disp.LOCK_REQUEST).exists()}, session ends={len(ended)}")
        assert ended == []


@pytest.mark.parametrize("again", [True, False], ids=["signed-in-again", "setup-session"])
def test_the_kiosk_owner_opens_an_app_after_setup_and_nobody_else_gets_the_screens_grant(
    settings, clock, executor, tmp_path, monkeypatch, again,
):
    """signed-in-again is the control: the same browser and app, after a new sign-in on the same screen."""
    app = start(settings, clock, executor, tmp_path, monkeypatch)
    simulate_apps(app, monkeypatch)
    handoff = "x-onemind-app-handoff"
    with TestClient(app, client=LOCAL_PEER) as lan:
        kiosk = screen_browser(app)
        other_account = screen_browser(app, ("127.0.0.1", BOX[1] + 1))
        assert app.state.identity.screen.desktop_programs_offered() is False
        assert claim_owner(kiosk, **OWNER).status_code == 201
        assert lan.post("/v1/auth/login", json=OWNER).status_code == 200
        # A program of another account on the box: no password sign-in there, and the kiosk's own cookie is no help.
        refused = other_account.post("/v1/auth/login", json=OWNER)
        assert refused.status_code == 401 and refused.json()["reason"] == "remote_factor_required"
        other_account.cookies.update(kiosk.cookies)
        eligible = kiosk.get("/v1/me").json()["session"]["id"]

        # Before the kit is saved nobody has the screen's grant, and no code for an app window is given out.
        assert epochs(app) == {}
        assert all(handoff not in issue(client).headers for client in (kiosk, lan, other_account))

        confirm_setup_kit(kiosk, csrf(kiosk))
        assert kiosk.get("/v1/me").status_code == 200   # a kiosk has no native lock to return to
        if again:
            assert kiosk.post("/v1/auth/logout", headers=csrf(kiosk)).status_code == 204
            assert kiosk.post("/v1/auth/login", json=OWNER).status_code == 200
            eligible = kiosk.get("/v1/me").json()["session"]["id"]
            other_account.cookies.update(kiosk.cookies)

        # Never wider than this one session, whatever the kiosk itself gets.
        assert set(epochs(app)) <= {eligible}
        assert all(handoff not in issue(client).headers for client in (lan, other_account))
        assert app.state.identity.screen.desktop_launch_generation() is None

        answer = issue(kiosk)
        assert (answer.status_code, set(epochs(app))) == (204, {eligible}), answer.text
        window, _ = opened_window(app, kiosk)
        assert window.get("/").json()["person"] == row(app, eligible).user_id
