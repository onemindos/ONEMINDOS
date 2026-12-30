# SPDX-License-Identifier: Apache-2.0
"""A lock request keeps its first deadline until its own password answers it.

The real gateway file writer and the real RequestCover, with a stand-in seat, clock and lock. No lock or compositor runs."""
import os
from pathlib import Path
import types

import pytest

from test_lock_request_answer import ask
from test_lock_request_exact import Desktop, number, with_id
from test_lock_request_setup_word import Watched
from test_screen_sign_in import UNLOCK, box  # noqa: F401 - pytest fixture
from test_setup_lock_findings import load_display

BOOT = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
OTHER_BOOT = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
WALL_HEADER = "2026-12-29T12:00:00Z"
FIRST = "1" * 32
WRONG = "2" * 32


class Look:
    def __init__(self, box, tmp_path, monkeypatch):
        self.clock = Watched(box, tmp_path, monkeypatch, load_display())
        self.conf = str(box.folder)
        self.request = box.folder / "lock-request"
        self.answer = box.folder / "lock-request-answer"
        self.env = {"LABWC_PID": "600", "WAYLAND_DISPLAY": "wayland-0"}
        self.started = []
        self.cover = self.clock.disp.RequestCover(covered=lambda _env: self.clock.locked)

    def at(self, time):
        self.clock.now = time

    def begin(self):
        self.cover.follow(self.spawn, lambda: [], self.conf)

    def spawn(self, _argv, env):
        assert env == self.env
        self.started.append(self.clock.now)
        return types.SimpleNamespace(poll=lambda: None)

    def sample(self, time, state="live"):
        self.at(time)
        self.cover(self.env, self.clock.disp.lock_requested(self.conf), {"state": state, "enrolled": True}, True)

    def accept(self):
        assert self.clock.box.screen.post(UNLOCK, json=with_id(self.request)).status_code == 200

    def legacy(self, kind):
        self.request.parent.mkdir(exist_ok=True)
        self.request.write_text(f"{WALL_HEADER}\n{kind} {FIRST}\n")
        os.utime(self.request, ns=(0, 0))  # Watched's wall clock is fixed at zero.


@pytest.mark.parametrize(("kind", "seat_live", "cover_once", "cutoff"), [
    ("setup", False, False, 113),
    ("setup", True, False, 113),
    ("setup", True, True, 113),
    ("owner", True, False, 154),
])
def test_observed_legacy_survives_first_durable_rewrite(box, tmp_path, monkeypatch, kind, seat_live, cover_once, cutoff):
    look = Look(box, tmp_path, monkeypatch)
    look.at(104)
    look.begin()
    look.legacy(kind)
    look.sample(104, "waiting")
    if cover_once:
        look.clock.locked = True
        look.sample(104, "waiting")
        look.clock.locked = False
    if seat_live:
        Desktop(box, tmp_path, monkeypatch, clock=False)
    look.at(105)
    ask(box)
    look.sample(105, "live" if seat_live else "waiting")
    look.sample(cutoff - 1)
    assert look.clock.ends == []
    look.sample(cutoff)
    assert look.clock.ends == [cutoff]


def test_exact_authenticated_legacy_unlock_allows_new_ordinary_window(box, tmp_path, monkeypatch):
    look = Look(box, tmp_path, monkeypatch)
    look.at(104)
    look.begin()
    look.legacy("setup")
    look.sample(104, "waiting")
    look.accept()
    look.sample(105)
    Desktop(box, tmp_path, monkeypatch, clock=False)
    ask(box)
    look.sample(106)
    look.sample(113)
    assert look.clock.ends == []
    look.sample(155)
    assert look.clock.ends == [155]


@pytest.mark.parametrize(("header", "body"), [
    (WALL_HEADER, "owner invalid\n"),
    (WALL_HEADER, f"owner {FIRST}\nextra\n"),
    ("2026-02-31T12:00:00Z", f"owner {FIRST}\n"),
])
@pytest.mark.parametrize("rewrite", [False, True])
def test_timestamp_looking_damage_is_not_a_stale_live_marker(box, tmp_path, monkeypatch, header, body, rewrite):
    look = Look(box, tmp_path, monkeypatch)
    look.legacy("owner")
    look.request.write_text(f"{header}\n{body}")
    look.at(106)
    if rewrite:
        ask(box)
    look.begin()
    look.sample(106)
    assert look.clock.ends == [106]


def test_durable_cutoff_cannot_move_later_after_a_lost_read(box, tmp_path, monkeypatch):
    look = Look(box, tmp_path, monkeypatch)
    look.at(104)
    ask(box)
    look.begin()
    look.sample(104)
    with monkeypatch.context() as patched:
        patched.setattr(look.clock.disp, "lock_requested", lambda _conf: None)
        look.sample(105)
    lines = look.request.read_text().splitlines()
    pending = lines[0].split()
    pending[2] = str(155_000_000_000)  # plausible 49 s left at the 106 look
    assert " ".join(pending) != lines[0]
    look.request.write_text(" ".join(pending) + "\n" + lines[1] + "\n")
    look.sample(106)
    look.sample(154)
    assert look.clock.ends == [154]


def test_old_exact_receipt_does_not_answer_a_newer_cached_revision(box, tmp_path, monkeypatch):
    look = Look(box, tmp_path, monkeypatch)
    look.at(101)
    ask(box)
    original = number(look.request)
    unlink = Path.unlink
    with monkeypatch.context() as patched:
        def refuse_request_unlink(path, *args, **kwargs):
            if path == look.request:
                raise PermissionError("synthetic request unlink")
            return unlink(path, *args, **kwargs)

        patched.setattr(Path, "unlink", refuse_request_unlink)
        look.accept()
    assert look.request.exists()
    assert original in look.answer.read_text()
    look.at(104)
    open_path = Path.open
    with monkeypatch.context() as patched:
        def lose_receipt_read(path, *args, **kwargs):
            if path == look.answer:
                raise OSError("synthetic lost receipt read on replacement")
            return open_path(path, *args, **kwargs)

        patched.setattr(Path, "open", lose_receipt_read)
        ask(box)
    assert number(look.request) != original
    look.begin()
    look.sample(104)
    look.request.unlink()  # test-only fault, in this fixture's temporary directory
    look.sample(151)
    assert look.clock.ends == [151]


@pytest.mark.parametrize("replacement", [False, True], ids=["same-record", "rapid-replace-and-answer"])
def test_authenticated_answer_between_looks_clears_completed_obligation(box, tmp_path, monkeypatch, replacement):
    look = Look(box, tmp_path, monkeypatch)
    look.at(101)
    ask(box)
    old = number(look.request)
    look.begin()
    look.sample(103)
    look.at(104)
    if replacement:
        ask(box)
        assert number(look.request) != old
    look.accept()
    assert not look.request.exists()
    look.sample(106)
    look.sample(151)
    assert look.clock.ends == []
    assert look.started == [103]


@pytest.mark.parametrize("damage", ["wrong-id", "bad-header", "extra-tail", "other-boot"])
def test_wrong_or_malformed_receipt_cannot_discharge_cached_request(box, tmp_path, monkeypatch, damage):
    look = Look(box, tmp_path, monkeypatch)
    look.at(101)
    ask(box)
    current = number(look.request)
    look.begin()
    look.sample(104)
    look.accept()
    receipt = look.answer.read_text()
    if damage == "wrong-id":
        receipt = receipt.replace(f" {current}\n", f" {WRONG}\n")
    elif damage == "bad-header":
        receipt = "invalid\n" + receipt.partition("\n")[2]
    elif damage == "extra-tail":
        receipt += "extra\n"
    else:
        receipt = f"answered {OTHER_BOOT} 1\n" + receipt.partition("\n")[2]
    look.answer.write_text(receipt)
    look.sample(106)
    look.sample(151)
    assert look.clock.ends == [151]


def test_unanswered_other_boot_expires_on_genuinely_live_first_sample(box, tmp_path, monkeypatch):
    look = Look(box, tmp_path, monkeypatch)
    look.at(101)
    ask(box)
    look.request.write_text(look.request.read_text().replace(BOOT, OTHER_BOOT))
    look.at(106)
    look.begin()
    look.sample(106, "live")
    assert look.clock.ends == [106]


def test_valid_pending_ordinary_gets_its_own_time_on_genuinely_live_first_sample(box, tmp_path, monkeypatch):
    look = Look(box, tmp_path, monkeypatch)
    look.at(101)
    ask(box)
    look.at(106)
    look.begin()
    look.sample(106, "live")
    look.sample(150)
    assert look.clock.ends == []
    look.sample(151)
    assert look.clock.ends == [151]


def test_valid_stale_legacy_marker_stays_ignored_on_a_live_first_sample(box, tmp_path, monkeypatch):
    look = Look(box, tmp_path, monkeypatch)
    look.legacy("setup")
    look.at(106)
    look.begin()
    look.sample(106, "live")
    look.sample(156)
    assert (look.started, look.clock.ends) == ([], [])


def test_cold_live_watcher_ignores_exact_completed_request_left_on_disk(box, tmp_path, monkeypatch):
    look = Look(box, tmp_path, monkeypatch)
    look.at(101)
    ask(box)
    unlink = Path.unlink
    with monkeypatch.context() as patched:
        def keep_request(path, *args, **kwargs):
            if path == look.request:
                raise PermissionError("synthetic request unlink")
            return unlink(path, *args, **kwargs)

        patched.setattr(Path, "unlink", keep_request)
        look.accept()
    assert look.request.exists()
    look.at(106)
    look.begin()
    look.sample(106)
    look.sample(151)
    assert (look.started, look.clock.ends) == ([], [])
