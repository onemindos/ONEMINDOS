# SPDX-License-Identifier: Apache-2.0
"""One accepted password answers one exact lock request: the one whose id the box's own lock sent with it.
Every other valid password unlocks as before and leaves the request, and then the screen's side locks the desktop.

The real gateway, and in the joined tests the real watcher loop. In process and synthetic: no lock or compositor runs."""
import re

import pytest

from onemind_core.identity.screenlock import ScreenLock
from test_identity import PASSWORD
from test_lock_request_answer import ask
from test_screen_sign_in import HANDOFF, UNLOCK, box, issue_handoff, open_handoff, redeem  # noqa: F401 - pytest fixture
from test_setup_lock_findings import fake_lock_boot, load_display

ZEUS = {"username": "zeus", "password": PASSWORD}
PATHS = [UNLOCK, f"{HANDOFF}/unlock"]


def number(request):
    """The id in the request: the last word of the file."""
    return request.read_text().split()[-1]


def with_id(request):
    return {**ZEUS, "lock_request": number(request)}


@pytest.mark.parametrize("path", PATHS)
def test_only_the_id_of_the_request_that_is_there_answers_it(box, path):
    request = ask(box)
    old = with_id(request)
    assert box.screen.post(path, json=ZEUS).status_code == 200    # another program of the screen's account
    assert request.is_file()
    request = ask(box)
    assert box.screen.post(path, json=old).status_code == 200    # late or sent again
    assert request.is_file()
    assert box.screen.post(path, json={**with_id(request), "password": "wrong"}).status_code == 401
    assert box.screen.post(path, json={**ZEUS, "lock_request": "x"}).status_code == 422
    assert request.is_file()
    right = with_id(request)
    assert box.screen.post(path, json=right).status_code == 200
    assert not request.exists()
    request = ask(box)
    assert box.screen.post(path, json=right).status_code == 200    # used once
    assert request.is_file()


def test_the_id_gives_nothing_to_another_account_or_a_web_page(box):
    request = ask(box)
    body = with_id(request)
    assert box.client(**{"Sec-Fetch-Site": "same-origin"}).post(UNLOCK, json=body).status_code == 200
    box.uid["value"] = 1000
    assert box.screen.post(UNLOCK, json=body).status_code == 200
    assert box.screen.post(f"{HANDOFF}/unlock", json=body).status_code == 401
    assert request.is_file()
    assert box.screen.get(f"{HANDOFF}/state").status_code == 404


def overtaken(box, monkeypatch, path, body):
    """An owner locks the screen again while the password is on its way: just before the gateway takes it, or during it."""
    screen, unlock = box.svc.screen, ScreenLock._unlock

    def late(self, *args, **kwargs):
        opened = unlock(self, *args, **kwargs)
        screen._request_screen_lock(box.svc.now())
        return opened

    with monkeypatch.context() as patched:
        patched.setattr(ScreenLock, "_unlock", late)
        assert box.screen.post(path, json=body).status_code == 200


@pytest.mark.parametrize("path", PATHS)
def test_a_request_that_replaced_it_during_the_answer_stays(box, monkeypatch, path):
    request = ask(box)
    first = number(request)
    overtaken(box, monkeypatch, path, with_id(request))
    assert number(request) != first


def test_the_request_file(box):
    request = ask(box)
    assert request.stat().st_mode & 0o777 == 0o644    # the screen's account reads it, whatever the gateway's umask
    lines = request.read_text().splitlines()
    assert len(lines) == 2 and re.fullmatch(r"owner [0-9a-f]{32}", lines[1])
    screen, now = box.svc.screen, box.svc.now()
    with screen.transition:
        assert screen._request_screen_lock(now, "setup")
    first = request.read_text().splitlines()[1]
    ask(box)    # an owner's lock does not give an open setup desktop more time
    second = request.read_text().splitlines()[1]
    assert first.startswith("setup ") and second.startswith("setup ") and first != second


def test_a_request_from_an_older_version_has_no_id_and_goes_as_before(box):
    request = ask(box)
    request.write_text("2026-12-29T12:00:00Z\n")
    box.uid["value"] = 1000
    assert box.screen.post(UNLOCK, json=ZEUS).status_code == 200
    assert request.is_file()
    box.uid["value"] = 965
    assert box.screen.post(UNLOCK, json=ZEUS).status_code == 200
    assert not request.exists()


# ---- joined with the watcher
class Desktop:
    """A signed-in desktop, its watcher and a stand-in for the lock."""

    def __init__(self, box, tmp_path, monkeypatch, *, clock=True):
        self.box, self.disp, self.tmp_path = box, load_display(), tmp_path
        if clock:
            fake_lock_boot(monkeypatch, self.disp)
        self.locked, self.starts, self.look = False, [], 0
        monkeypatch.setattr(self.disp, "commands", lambda conf, **_: ([], []))
        monkeypatch.setattr(self.disp, "publish", lambda _env: None)
        monkeypatch.setattr(self.disp, "confirmed_lock", lambda _env: self.locked)
        self.browser = box.client()
        code = issue_handoff(box, next_profile="a" * 32)["handoff"]
        open_handoff(box, code)
        assert redeem(self.browser, code).status_code == 303
        assert self.state() == "live"

    def state(self):
        return self.box.screen.get(f"{HANDOFF}/state").json()["state"]

    def watch(self, steps, rounds=6):
        def pause(_seconds):
            self.look += 1
            steps.get(self.look, lambda: None)()

        def spawn(argv, **_):
            assert argv is self.disp.SWAYLOCK
            self.starts.append(self.look + 1)
            self.locked = True

        self.disp.serve(conf=str(self.box.folder), sleep=pause, spawn=spawn, rounds=rounds,
                        find=lambda: (str(self.tmp_path), "wayland-0"), screens=lambda _env: None, running=lambda: [],
                        cover_request=self.disp.RequestCover(covered=lambda _env: self.locked),
                        watch_seat=lambda _seat: None, read_seat=lambda: self.box.screen.get(f"{HANDOFF}/state").json())


@pytest.fixture
def desktop(box, tmp_path, monkeypatch):    # noqa: F811
    return Desktop(box, tmp_path, monkeypatch)


@pytest.mark.parametrize("who", ["web page", "another account", "another program"])
@pytest.mark.parametrize("closing", [False, True], ids=["unseen", "seen behind a closing lock"])
def test_a_password_that_is_not_the_locks_own_leaves_a_request_that_is_locked(box, desktop, who, closing):
    client = box.client(**{"Sec-Fetch-Site": "same-origin"}) if who == "web page" else box.screen

    def password():
        box.uid["value"] = 1000 if who == "another account" else 965
        assert client.post(UNLOCK, json=ZEUS).status_code == 200
        box.uid["value"] = 965
        desktop.locked = False    # the older lock is gone now, if there was one
        assert desktop.state() == "live"

    if closing:
        desktop.locked = True
        steps = {1: lambda: ask(box), 3: password}
    else:
        steps = {1: lambda: (ask(box), password())}
    desktop.watch(steps)
    assert (desktop.locked, len(desktop.starts)) == (True, 1)
    assert (box.folder / "lock-request").is_file()


@pytest.mark.parametrize("path", PATHS)
def test_a_password_overtaken_by_a_newer_request_is_followed_by_a_lock(box, desktop, monkeypatch, path):
    def password():
        overtaken(box, monkeypatch, path, {**with_id(ask(box)), "resume_profile": "a" * 32}
                  if path != UNLOCK else with_id(ask(box)))
        desktop.locked = False
        assert desktop.state() == "live"

    desktop.watch({1: password})
    assert (desktop.locked, len(desktop.starts)) == (True, 1)


@pytest.mark.parametrize("path", PATHS)
def test_control_the_locks_own_password_opens_a_desktop_that_stays_open(box, desktop, path):
    def password():
        body = with_id(box.folder / "lock-request")
        if path != UNLOCK:
            body["resume_profile"] = "a" * 32
        assert box.screen.post(path, json=body).status_code == 200
        desktop.locked = False

    desktop.watch({1: lambda: ask(box), 4: password}, rounds=9)
    assert (desktop.state(), desktop.locked, desktop.starts) == ("live", False, [2])
