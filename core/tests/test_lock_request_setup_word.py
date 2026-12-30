# SPDX-License-Identifier: Apache-2.0
"""The word "setup" of a request that stayed on disk is not handed to an owner's lock of a desktop that somebody
has by now. Without a seat it is still setup's own request, with setup's time.

The real gateway and the real watcher loop on a stand-in clock. In process and synthetic: no lock or compositor runs."""
import types

import pytest

from test_lock_request_answer import ask
from test_lock_request_exact import PATHS, Desktop, number, with_id
from test_screen_sign_in import box  # noqa: F401 - pytest fixture
from test_setup_lock_findings import fake_lock_boot, load_display


def setup_asks(box):    # noqa: F811
    screen = box.svc.screen
    with screen.transition:
        screen.request_setup_cover()
    return box.folder / "lock-request"


def word(request):
    return request.read_text().splitlines()[1].split()[0]


class Watched:
    """The watcher on a clock. `locked`: does the compositor say that this desktop is locked?"""

    def __init__(self, box, tmp_path, monkeypatch, disp):    # noqa: F811
        self.box, self.tmp_path, self.disp = box, tmp_path, disp
        self.now, self.locked, self.comes_up, self.starts, self.ends = 100.0, False, False, [], []
        monkeypatch.setattr(disp, "commands", lambda conf, **_: ([], []))
        monkeypatch.setattr(disp, "publish", lambda _env: None)
        monkeypatch.setattr(disp, "log", lambda _line: None)
        monkeypatch.setattr(disp, "end_session", self.end)
        fake_lock_boot(monkeypatch, disp, now=lambda: self.now)
        monkeypatch.setenv("LABWC_PID", "600")
        # A wall clock before the file's time: the watcher then counts from its own last look.
        monkeypatch.setattr(disp, "time", types.SimpleNamespace(monotonic=lambda: self.now, time=lambda: 0.0))

    def end(self, env):
        assert env["LABWC_PID"] == "600"
        self.ends.append(self.now)

    def watch(self, steps, rounds=30):
        steps = {self.now + at: step for at, step in steps.items()}

        def pause(seconds):
            until = self.now + seconds
            for at in sorted(at for at in steps if at <= until):
                self.now = max(self.now, at)
                steps.pop(at)()
            self.now = until

        def spawn(_argv, **_):
            self.starts.append(self.now)
            self.locked = self.comes_up
            return types.SimpleNamespace(poll=lambda: None)

        self.disp.serve(conf=str(self.box.folder), sleep=pause, spawn=spawn, rounds=rounds, running=lambda: [],
                        find=lambda: (str(self.tmp_path), "wayland-0"), screens=lambda _env: None,
                        cover_request=self.disp.RequestCover(covered=lambda _env: self.locked),
                        watch_seat=lambda _seat: None,
                        read_seat=lambda: self.box.screen.get("/v1/auth/screen/handoff/state").json())


@pytest.fixture
def signed_in(box, tmp_path, monkeypatch):    # noqa: F811
    """An old-format setup request is still there after a sign-in that sent no id."""
    request = setup_asks(box)
    request.write_text(f"2026-12-29T12:00:00Z\nsetup {number(request)}\n")
    assert word(request) == "setup"
    desktop = Desktop(box, tmp_path, monkeypatch)
    assert request.is_file() and word(request) == "setup"
    return Watched(box, tmp_path, monkeypatch, desktop.disp)


def test_an_owners_lock_of_a_desktop_that_somebody_has_is_an_owners(box, signed_in):    # noqa: F811
    old = number(box.folder / "lock-request")
    request = ask(box)
    assert word(request) == "owner" and number(request) != old


def test_it_has_the_owners_time(box, signed_in):    # noqa: F811
    signed_in.watch({10: lambda: ask(box)}, rounds=40)
    waited = signed_in.ends[0] - 110
    assert signed_in.disp.SIGN_IN_WAIT < waited <= signed_in.disp.WINDOW_WAIT + 0.5


def test_a_setup_request_that_a_look_saw_open_keeps_its_deadline(box, tmp_path, monkeypatch):    # noqa: F811
    """A password from elsewhere makes the desktop live, and an owner locks it: still nine seconds from setup."""
    watched = Watched(box, tmp_path, monkeypatch, load_display())

    def later():
        Desktop(box, tmp_path, monkeypatch, clock=False)
        assert word(ask(box)) == "owner"

    watched.watch({1: lambda: setup_asks(box), 5: later})
    assert watched.ends and watched.ends[0] - 101 <= watched.disp.SEAT_SHUT + 0.5


def test_control_without_a_seat_setup_keeps_its_word_and_its_time(box, tmp_path, monkeypatch):    # noqa: F811
    watched = Watched(box, tmp_path, monkeypatch, load_display())
    words = []
    watched.watch({1: lambda: setup_asks(box), 2: lambda: words.append(word(ask(box)))})
    assert words == ["setup"]
    assert watched.ends and watched.ends[0] - 101 <= watched.disp.SEAT_SHUT + 0.5


@pytest.mark.parametrize("path", PATHS)
def test_control_a_late_answer_to_setups_request_leaves_the_owners(box, signed_in, path):    # noqa: F811
    late = with_id(box.folder / "lock-request")
    request = ask(box)
    if path != PATHS[0]:
        late["resume_profile"] = "a" * 32
    assert box.screen.post(path, json=late).status_code == 200
    assert request.is_file() and word(request) == "owner"


@pytest.mark.parametrize("path", PATHS)
def test_control_the_locks_own_password_opens_it_and_a_confirmed_lock_is_kept(box, signed_in, path):    # noqa: F811
    signed_in.comes_up = True

    def opens():
        body = with_id(box.folder / "lock-request")
        if path != PATHS[0]:
            body["resume_profile"] = "a" * 32
        assert box.screen.post(path, json=body).status_code == 200
        signed_in.locked = False

    signed_in.watch({1: lambda: ask(box), 70: opens}, rounds=40)
    assert (len(signed_in.starts), signed_in.ends) == (1, [])
    assert not (box.folder / "lock-request").exists()


def test_unseen_setup_is_carried_through_a_replacement_on_a_live_seat(box, tmp_path, monkeypatch):
    watched = Watched(box, tmp_path, monkeypatch, load_display())
    watched.now = 104
    first = number(setup_asks(box))
    Desktop(box, tmp_path, monkeypatch, clock=False)
    watched.now = 105
    request = ask(box)
    assert word(request) == "owner" and number(request) != first
    watched.now = 106
    watched.watch({}, rounds=5)
    assert watched.ends[0] == 113


@pytest.mark.parametrize("live", [False, True])
def test_ordinary_clock_survives_a_successor_start_five_seconds_later(box, tmp_path, monkeypatch, live):
    watched = Watched(box, tmp_path, monkeypatch, load_display())
    if live:
        Desktop(box, tmp_path, monkeypatch, clock=False)
    watched.now = 101
    ask(box)
    watched.now = 106
    watched.watch({}, rounds=20)
    assert watched.ends[0] == 151


def test_keeper_departure_cannot_answer_an_outstanding_request(box, tmp_path, monkeypatch):
    watched = Watched(box, tmp_path, monkeypatch, load_display())
    watched.now = 101
    ask(box)
    watched.now = 106
    observed = []

    def spawn(_argv, env):
        assert env["LABWC_PID"] == "600"
        observed.append(watched.now)
        return types.SimpleNamespace(poll=lambda: 0 if len(observed) == 1 else None)

    disp = watched.disp
    cover = disp.RequestCover(covered=lambda _env: False)
    cover.follow(spawn, lambda: [], str(box.folder))
    env = {"LABWC_PID": "600"}
    for now in (106, 109, 151):
        watched.now = now
        cover(env, disp.lock_requested(str(box.folder)), {"state": "live"}, True)
    assert observed == [106, 109]
    assert watched.ends == [151]


def test_answered_setup_left_on_disk_does_not_shorten_an_owner_lock(box, tmp_path, monkeypatch):
    watched = Watched(box, tmp_path, monkeypatch, load_display())
    watched.now = 101
    request = setup_asks(box)
    watched.now = 104
    with monkeypatch.context() as patched:
        def refuse_unlink(path, *args, **kwargs):
            assert path == request
            raise PermissionError("synthetic")

        patched.setattr(type(request), "unlink", refuse_unlink)
        assert box.screen.post(PATHS[0], json=with_id(request)).status_code == 200
    assert request.is_file()
    Desktop(box, tmp_path, monkeypatch, clock=False)
    watched.now = 105
    assert word(ask(box)) == "owner"
    watched.watch({}, rounds=22)
    assert watched.ends[0] == 155


@pytest.mark.parametrize("ready_for", ["500", "600"])
def test_replacement_requires_its_own_compositor_readiness(box, tmp_path, monkeypatch, ready_for):
    watched = Watched(box, tmp_path, monkeypatch, load_display())
    watched.now = 101
    ask(box)
    watched.now = 106
    disp = watched.disp
    starts = {"500": 5, "600": 50}
    monkeypatch.setattr(disp, "process", lambda pid, *_: ("labwc", starts[str(pid)], 965))
    monkeypatch.setattr(disp, "read_note", lambda _env: {
        "compositor": ["wayland-0", ready_for, starts[ready_for]],
    })
    monkeypatch.setattr(disp, "desktop_idle_covered", lambda _env: True)
    cover = disp.RequestCover(covered=disp.confirmed_lock)
    cover.follow(lambda *_args, **_kwargs: None, lambda: [], str(box.folder))
    env = {"LABWC_PID": "600", "WAYLAND_DISPLAY": "wayland-0"}
    watched.now = 151
    cover(env, disp.lock_requested(str(box.folder)), {"state": "live"}, True)
    assert watched.ends == ([151] if ready_for == "500" else [])


@pytest.mark.parametrize("replaced", [False, True])
def test_corrupt_deadline_cannot_buy_a_replacement_more_time(box, tmp_path, monkeypatch, replaced):
    watched = Watched(box, tmp_path, monkeypatch, load_display())
    watched.now = 101
    request = ask(box)
    request.write_text(f"unreadable deadline\nowner {number(request)}\n")
    watched.now = 106
    if replaced:
        ask(box)
    watched.watch({}, rounds=1)
    assert watched.ends == [106]
