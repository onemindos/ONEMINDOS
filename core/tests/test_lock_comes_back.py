# SPDX-License-Identifier: Apache-2.0
"""A confirmed lock whose window dies comes back: its keeper has time for a new window, and a lock request whose own time
is over does not end the session meanwhile.

The real gateway file writer, RequestCover and lock_keeper on one stand-in clock. The windows and the compositor are
stand-ins; no lock runs."""
from types import SimpleNamespace

import pytest

from onemind_core.identity import screenlock
from test_deadline_receipt_review import Look, OTHER_BOOT
from test_lock_request_answer import ask
from test_lock_request_exact import with_id
from test_screen_sign_in import UNLOCK, box  # noqa: F401 - pytest fixture

FOREVER = 100_000


class Kept(Look):
    """The boot lock's keeper runs, and the watcher looks every POLL seconds while the keeper waits. `windows`: for each
    window, the seconds until it has locked the screen and how long it lives then."""

    def __init__(self, box, tmp_path, monkeypatch):    # noqa: F811
        super().__init__(box, tmp_path, monkeypatch)
        self.alive, self.open_for, self.longest, self.kinds = False, 0, 0, []
        self.cover = self.watcher()

    def watcher(self):
        return self.clock.disp.RequestCover(covered=lambda _env: self.clock.locked, relocks=lambda _env: self.alive)

    def pass_time(self, seconds):
        until = self.clock.now + seconds
        while self.clock.now < until and not self.clock.ends:
            step = min(1, until - self.clock.now)
            self.at(self.clock.now + step)
            self.open_for = 0 if self.clock.locked else self.open_for + step
            self.longest = max(self.longest, self.open_for)
            if self.clock.now >= self.next_look:
                self.sample(self.clock.now)
                self.next_look = self.clock.now + max(1, round(self.cover.pause()))

    def keep(self, windows, password=None):
        """Run the real keeper until its last window is there for good, or the session ended."""
        disp, windows, self.alive, self.next_look = self.clock.disp, iter(windows), True, self.clock.now

        def window(kind):
            def start(_env):
                self.kinds.append(kind)
                takes, lives = next(windows)
                self.pass_time(takes)

                def wait():
                    self.pass_time(min(lives, 300))
                    if lives == FOREVER and password and not self.clock.ends:
                        password()
                        self.clock.locked = False
                        return disp.UNLOCKED if kind == "sign-in" else 0
                    self.clock.locked = False
                    return -9
                locked = not self.clock.ends
                self.clock.locked = locked
                return SimpleNamespace(pid=1, wait=wait), locked
            return start

        code = disp.lock_keeper(self.env, lambda: None, start=window("swaylock"), sign_in=window("sign-in"),
                                note=lambda *_: None, there=lambda _env: not self.clock.ends, end=self.clock.end,
                                sleep=self.pass_time, now=lambda: self.clock.now)
        self.alive = False
        return code


def asked(box, tmp_path, monkeypatch, restarted):    # noqa: F811
    look = Kept(box, tmp_path, monkeypatch)
    look.at(101)
    ask(box)
    if restarted:
        monkeypatch.setattr(screenlock, "_lock_boot_id", lambda: OTHER_BOOT)
        monkeypatch.setattr(look.clock.disp, "lock_boot_clock", lambda: (OTHER_BOOT, round(look.clock.now * 1e9)))
    look.clock.locked = True
    look.begin()
    return look


@pytest.mark.parametrize("restarted", [False, True], ids=["same-boot", "restarted"])
def test_a_lock_that_dies_comes_back_and_its_password_opens_the_screen(box, tmp_path, monkeypatch, restarted):
    look = asked(box, tmp_path, monkeypatch, restarted)

    def password():
        wrong = {**with_id(look.request), "password": "wrong"}
        assert box.screen.post(UNLOCK, json=wrong).status_code == 401
        assert look.request.exists()
        look.accept()

    assert look.keep([(1, 60), (4, FOREVER)], password) == 0
    assert look.kinds == ["sign-in", "sign-in"]
    assert look.longest <= 10
    look.pass_time(120)
    assert (look.clock.ends, look.started) == ([], [])    # the session stays, and no second lock was started


def test_after_three_dead_sign_in_windows_swaylock_keeps_the_session(box, tmp_path, monkeypatch):
    look = asked(box, tmp_path, monkeypatch, True)
    assert look.keep([(1, 60), (4, 9), (4, 9), (4, FOREVER)], look.accept) == 0
    assert look.kinds == ["sign-in", "sign-in", "sign-in", "swaylock"]
    look.pass_time(120)
    assert (look.clock.ends, look.started) == ([], [])


@pytest.mark.parametrize("lives", [5, 40])
def test_a_lock_that_keeps_dying_ends_the_session(box, tmp_path, monkeypatch, lives):
    look = asked(box, tmp_path, monkeypatch, True)
    look.keep([(4, lives)] * 20)
    assert len(look.clock.ends) == 1
    assert len(look.kinds) == look.clock.disp.RELOCKS + 1    # the window after that is not waited for
    assert look.started == []


def test_a_window_that_does_not_come_back_ends_the_session_in_one_window_time(box, tmp_path, monkeypatch):
    look = asked(box, tmp_path, monkeypatch, True)
    look.keep([(1, 60), (1000, FOREVER)])
    assert len(look.clock.ends) == 1
    assert look.clock.disp.WINDOW_WAIT - look.clock.disp.POLL <= look.longest <= look.clock.disp.WINDOW_WAIT
    assert look.started == []


@pytest.mark.parametrize(("restarted", "end"), [(False, 151), (True, 104)])
def test_a_keeper_gives_no_time_to_a_request_that_no_lock_met(box, tmp_path, monkeypatch, restarted, end):
    look = asked(box, tmp_path, monkeypatch, restarted)
    look.clock.locked, look.alive = False, True
    for now in range(104, 160, 1):
        if not look.clock.ends:
            look.sample(now)
    assert look.clock.ends == [end]


def test_without_its_keeper_the_lock_has_no_new_time(box, tmp_path, monkeypatch):
    look = asked(box, tmp_path, monkeypatch, False)
    look.alive = True
    look.sample(200)
    look.clock.locked = look.alive = False
    look.sample(203)
    assert look.clock.ends == [203]


def test_a_newer_request_keeps_its_own_clock_while_the_lock_is_away(box, tmp_path, monkeypatch):
    look = asked(box, tmp_path, monkeypatch, False)
    look.alive = True
    look.sample(200)
    look.clock.locked = False
    look.sample(203)
    assert look.clock.ends == []
    look.at(204)
    ask(box)
    look.sample(206)
    assert look.clock.ends == [206]


@pytest.mark.parametrize(("compositor", "runs", "there"), [
    (["wayland-0", "600", 50], True, True),
    (["wayland-0", "600", 50], False, False),
    (["wayland-0", "500", 5], True, False),
])
def test_only_the_running_keeper_of_this_compositor_counts(box, tmp_path, monkeypatch, compositor, runs, there):
    disp = Kept(box, tmp_path, monkeypatch).clock.disp
    monkeypatch.setattr(disp, "process", lambda pid, *_: ("labwc", {"500": 5, "600": 50}[str(pid)], 965))
    monkeypatch.setattr(disp, "read_note", lambda _env: {"compositor": compositor, "keeper": [700, 7]})
    monkeypatch.setattr(disp, "still_runs", lambda entry, *_: runs and entry == [700, 7])
    assert disp.keeper_there({"LABWC_PID": "600", "WAYLAND_DISPLAY": "wayland-0"}) is there
