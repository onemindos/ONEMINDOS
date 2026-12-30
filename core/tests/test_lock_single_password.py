# SPDX-License-Identifier: Apache-2.0
"""One accepted password opens the screen once, also when its receipt could not be written at the first try."""

import os
from pathlib import Path
from threading import Thread
from types import SimpleNamespace

import pytest

from onemind_core.identity import screenlock
from test_deadline_receipt_review import Look, OTHER_BOOT
from test_lock_request_answer import ask
from test_lock_request_exact import number, with_id
from test_lock_request_setup_word import setup_asks, word
from test_screen_sign_in import UNLOCK, box  # noqa: F401 - pytest fixture


def covered_owner(box, tmp_path, monkeypatch):
    look = Look(box, tmp_path, monkeypatch)
    look.at(99)
    ask(box)
    prior = number(look.request)
    look.accept()
    assert not look.request.exists()
    assert prior in look.answer.read_text()

    look.at(101)
    ask(box)
    look.keeper_status = None

    def spawn(argv, env):
        look.spawn(argv, env)
        return SimpleNamespace(poll=lambda: look.keeper_status)

    look.cover.follow(spawn, lambda: [], look.conf)
    look.sample(104)
    assert look.started == [104]
    assert look.cover.deadline == 151
    look.clock.locked = True
    return look, prior


def single_password(look, monkeypatch, fault):
    """Inject the selected gateway-only storage fault and send exactly one POST."""
    opened = []
    real_open, real_replace = Path.open, screenlock.os.replace

    def open_answer(path, *args, **kwargs):
        if path == look.answer and not opened:
            opened.append(path)
            raise OSError("synthetic one-shot receipt read")
        return real_open(path, *args, **kwargs)

    def publish_answer(source, destination):
        if Path(destination) == look.answer and not opened:
            opened.append(destination)
            raise OSError("synthetic one-shot receipt replace")
        return real_replace(source, destination)

    with monkeypatch.context() as patched:
        if fault == "read-once":
            patched.setattr(Path, "open", open_answer)
        elif fault == "replace-once":
            patched.setattr(screenlock.os, "replace", publish_answer)
        response = look.clock.box.screen.post(UNLOCK, json=with_id(look.request))
    assert response.status_code == 200
    if fault in ("read-once", "replace-once"):
        assert opened == [look.answer]


def lose_cover(look):
    look.clock.locked = False
    look.keeper_status = 0  # native departure is an observation, never a credential


@pytest.mark.parametrize(("fault", "accepted_at"), [
    ("none", 120),
    ("none", 160),
    ("read-once", 120),
    ("read-once", 160),
    ("replace-once", 160),
    ("malformed", 160),
    ("empty", 160),
])
def test_single_accepted_password_preserves_open_work(box, tmp_path, monkeypatch, fault, accepted_at):
    look, prior = covered_owner(box, tmp_path, monkeypatch)
    look.sample(accepted_at - 1)
    assert look.clock.ends == []  # even at 159 the native lock is still confirmed
    if fault == "malformed":
        look.answer.write_bytes(look.answer.read_bytes() + b"malformed trailing data\n")
    elif fault == "empty":
        look.answer.write_bytes(b"")

    look.at(accepted_at)
    single_password(look, monkeypatch, fault)
    lose_cover(look)
    look.sample(accepted_at + 1)  # first uncovered watcher look, with no second password
    assert look.clock.ends == []
    assert look.started == [104], "the accepted password must not provoke another lock prompt"
    look.sample(max(151, accepted_at + 4))
    assert look.clock.ends == []  # no delayed timeout on A and no freshly granted grace period
    assert look.started == [104]
    if fault in ("none", "read-once", "replace-once"):
        assert prior in look.answer.read_text()


@pytest.mark.parametrize("last_read", ["accepted", "no-answer", "other-boot", "replaced", "unreadable"])
def test_a_password_accepted_at_the_last_moment_is_recognized(box, tmp_path, monkeypatch, last_read):
    """The password arrives while the watcher looks, after the deadline of a long lock. Without a readable exact answer the
    session ends at that same look."""
    look, _ = covered_owner(box, tmp_path, monkeypatch)
    look.sample(160)
    assert look.clock.ends == []
    current, happened = number(look.request), []

    def unreadable(path, *args, **kwargs):
        if str(path).startswith(str(look.answer)):
            raise OSError("synthetic answer read")
        return open(path, *args, **kwargs)

    def opens_during_the_look(_env):
        if not happened:
            happened.append(last_read)
            if last_read == "other-boot":
                look.answer.write_text(f"answered {OTHER_BOOT} 1\n{current} {current}\n")
            elif last_read != "no-answer":
                look.accept()
            if last_read == "replaced":
                ask(box)
            elif last_read == "unreadable":
                monkeypatch.setattr(look.clock.disp, "open", unreadable, raising=False)
        return False

    look.cover.covered = opens_during_the_look
    look.sample(163)
    assert happened == [last_read]
    assert look.clock.ends == ([] if last_read == "accepted" else [163])
    if last_read == "accepted":
        look.keeper_status = 0
        for later in (164, 212):
            look.sample(later)
        assert (look.clock.ends, look.started) == ([], [104])


@pytest.mark.parametrize("fault", ["none", "read-once"])
def test_genuinely_later_b_keeps_its_own_cutoff_as_a_completes(box, tmp_path, monkeypatch, fault):
    look, _ = covered_owner(box, tmp_path, monkeypatch)
    a = number(look.request)
    look.sample(159)
    look.at(160)
    single_password(look, monkeypatch, fault)
    lose_cover(look)

    look.at(162)
    ask(box)
    b = number(look.request)
    assert b != a
    look.sample(163)  # first uncovered look sees genuinely later, unanswered B
    assert look.clock.ends == []
    assert look.started == [104, 163]  # one legitimate B prompt, never an A retry
    assert look.cover.deadline == 212
    look.sample(211)
    assert look.clock.ends == []
    look.sample(212)
    assert look.clock.ends == [212]


@pytest.mark.parametrize("case", ["exit-only", "wrong-id", "rejected-password", "other-peer", "other-boot"])
def test_absence_of_current_native_completion_keeps_the_original_cutoff(box, tmp_path, monkeypatch, case):
    look, prior = covered_owner(box, tmp_path, monkeypatch)
    a = number(look.request)
    look.sample(150)
    request_before = look.request.read_bytes()
    previous_receipt = look.answer.read_bytes()
    body = with_id(look.request)
    if case == "wrong-id":
        assert box.screen.post(UNLOCK, json={**body, "lock_request": prior}).status_code == 200
    elif case == "rejected-password":
        assert box.screen.post(UNLOCK, json={**body, "password": "wrong"}).status_code == 401
    elif case == "other-peer":
        with box.client(**{"Sec-Fetch-Site": "same-origin"}) as peer:
            assert peer.post(UNLOCK, json=body).status_code == 200
    elif case == "other-boot":
        # A structurally exact receipt for the current id, but foreign boot authority.
        look.answer.write_text(f"answered {OTHER_BOOT} 1\n{a} {a}\n")
    assert look.request.read_bytes() == request_before
    if case != "other-boot":
        assert look.answer.read_bytes() == previous_receipt

    lose_cover(look)
    look.sample(151)
    assert look.clock.ends == [151]
    assert look.started == [104]


def test_unrelated_session_completion_does_not_discharge_a_cached_obligation(box, tmp_path, monkeypatch):
    """The password of a later request answers that request only."""
    look, _ = covered_owner(box, tmp_path, monkeypatch)
    a = number(look.request)
    look.sample(145)
    look.request.unlink()  # synthetic external loss, with no accepted password for A
    look.at(146)
    ask(box)
    b = number(look.request)
    assert b != a and look.request.read_text().splitlines()[0].split()[3] == b
    single_password(look, monkeypatch, "none")
    assert not look.request.exists()
    assert b in look.answer.read_text()
    lose_cover(look)
    look.sample(151)
    assert look.clock.ends == [151]
    assert look.started == [104]


def restart(look, monkeypatch, at=300):
    """The box starts again: another boot, a new watcher, and the boot lock is up before its first look."""
    monkeypatch.setattr(screenlock, "_lock_boot_id", lambda: OTHER_BOOT)
    monkeypatch.setattr(look.clock.disp, "lock_boot_clock", lambda: (OTHER_BOOT, round(look.clock.now * 1e9)))
    new_session(look, at)


def new_session(look, at):
    look.cover = look.clock.disp.RequestCover(covered=lambda _env: look.clock.locked)
    look.clock.locked = True
    look.at(at)
    look.begin()
    look.sample(at, "waiting")
    assert look.clock.ends == []


def opened_stays(look, at):
    look.clock.locked = False
    for later in (at + 1, at + 10, at + 60):
        look.sample(later)
    assert (look.clock.ends, look.started) == ([], [])


@pytest.mark.parametrize("asks", [setup_asks, ask], ids=["setup", "owner"])
def test_one_password_after_a_restart_answers_the_lock_from_before_it(box, tmp_path, monkeypatch, asks):
    look = Look(box, tmp_path, monkeypatch)
    look.at(101)
    asks(box)
    assert word(look.request) == ("setup" if asks is setup_asks else "owner")
    restart(look, monkeypatch)
    look.at(310)
    look.accept()
    assert not look.request.exists()
    opened_stays(look, 310)
    look.at(400)
    ask(box)    # a later lock is a new one, with its own time
    look.sample(401)
    look.sample(449)
    assert look.clock.ends == []
    look.sample(450)
    assert look.clock.ends == [450]


@pytest.mark.parametrize("case", ["nobody", "wrong-password", "no-id", "wrong-id", "other-account", "newer", "before-restart"])
def test_after_a_restart_nothing_else_answers_the_lock_from_before_it(box, tmp_path, monkeypatch, case):
    look = Look(box, tmp_path, monkeypatch)
    look.at(101)
    ask(box)
    body = with_id(look.request)
    if case == "before-restart":
        pending = look.request.read_bytes()
        look.accept()
        look.request.write_bytes(pending)    # its removal did not reach the disk
    restart(look, monkeypatch)
    look.at(310)
    if case == "wrong-password":
        assert box.screen.post(UNLOCK, json={**body, "password": "wrong"}).status_code == 401
    elif case == "no-id":
        assert box.screen.post(UNLOCK, json={k: v for k, v in body.items() if k != "lock_request"}).status_code == 200
    elif case == "wrong-id":
        assert box.screen.post(UNLOCK, json={**body, "lock_request": "2" * 32}).status_code == 200
    elif case == "other-account":
        box.uid["value"] = 1000
        assert box.screen.post(UNLOCK, json=body).status_code == 200
    elif case == "newer":
        ask(box)
        assert box.screen.post(UNLOCK, json=body).status_code == 200
    look.clock.locked = False
    look.sample(311)
    assert look.clock.ends == [311]
    assert look.request.exists()


def test_the_first_password_after_the_update_answers_a_lock_that_the_older_version_left(box, tmp_path, monkeypatch):
    """The older version wrote only the time, and never took the request away."""
    look = Look(box, tmp_path, monkeypatch)
    look.request.parent.mkdir(exist_ok=True)
    look.request.write_text("2026-12-29T12:00:00Z\n")
    restart(look, monkeypatch)
    look.at(310)
    body = {k: v for k, v in with_id(look.request).items() if k != "lock_request"}
    assert box.screen.post(UNLOCK, json=body).status_code == 200
    assert not look.request.exists()
    opened_stays(look, 310)
    look.at(400)
    ask(box)
    look.sample(401)
    look.sample(449)
    assert look.clock.ends == []
    look.sample(450)
    assert look.clock.ends == [450]


@pytest.mark.parametrize("restarted", [False, True], ids=["same-boot", "restarted"])
def test_an_answer_that_cannot_be_saved_does_not_end_the_next_session(box, tmp_path, monkeypatch, restarted):
    look = Look(box, tmp_path, monkeypatch)
    look.at(101)
    ask(box)
    look.begin()
    look.clock.locked = True
    look.sample(104)
    real_open = Path.open

    def no_new_file(path, mode="r", *args, **kwargs):
        if "w" in mode and path.parent == look.request.parent:
            raise OSError("synthetic full disk")
        return real_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", no_new_file)
    look.at(160)
    look.accept()
    look.clock.locked = False
    look.sample(161)
    assert look.clock.ends == [161]    # this session has no proof of the password
    look.clock.ends.clear()
    if restarted:
        restart(look, monkeypatch)
    else:
        new_session(look, 300)
    look.at(310)
    if look.request.exists():
        look.accept()
    opened_stays(look, 310)


def keep_what_a_power_loss_left(look, damage):
    if damage == "empty":
        look.request.write_bytes(b"")
    elif damage == "cut-off":
        look.request.write_bytes(look.request.read_bytes()[:60])
    else:
        look.request.write_bytes(b"\xff\x00")


@pytest.mark.parametrize("restarted", [False, True], ids=["same-boot", "restarted"])
@pytest.mark.parametrize("damage", ["empty", "cut-off", "not-text"])
def test_an_accepted_password_takes_a_damaged_request_away(box, tmp_path, monkeypatch, damage, restarted):
    look = Look(box, tmp_path, monkeypatch)
    look.at(101)
    ask(box)
    body = {k: v for k, v in with_id(look.request).items() if k != "lock_request"}    # no id can be read from it
    keep_what_a_power_loss_left(look, damage)
    new_session(look, 104)
    assert box.screen.post(UNLOCK, json=body).status_code == 200
    look.clock.locked = False
    look.sample(105)    # this session may end once
    look.clock.ends.clear()
    if restarted:
        restart(look, monkeypatch)
    else:
        new_session(look, 300)
    look.at(310)
    assert box.screen.post(UNLOCK, json=body).status_code == 200
    opened_stays(look, 310)


@pytest.mark.parametrize("who", ["wrong-password", "other-account", "web-page"])
@pytest.mark.parametrize("damage", ["empty", "cut-off", "not-text"])
def test_nobody_else_takes_a_damaged_request_away(box, damage, who):
    look = SimpleNamespace(request=ask(box))
    body = {k: v for k, v in with_id(look.request).items() if k != "lock_request"}
    keep_what_a_power_loss_left(look, damage)
    left = look.request.read_bytes()
    client, status = box.screen, 200
    if who == "wrong-password":
        body["password"], status = "wrong", 401
    elif who == "other-account":
        box.uid["value"] = 1000
    else:
        client = box.client(**{"Sec-Fetch-Site": "same-origin"})
    assert client.post(UNLOCK, json=body).status_code == status
    assert look.request.read_bytes() == left


def test_a_new_request_waits_for_the_removal_of_a_damaged_one(box, monkeypatch):
    """Both happen under the same lock, so the removal cannot take the new request."""
    request = ask(box)
    body = {k: v for k, v in with_id(request).items() if k != "lock_request"}
    request.write_bytes(b"")
    unlink, seen = Path.unlink, []

    def asked_during_the_removal(path, *args, **kwargs):
        if path == request:
            other = Thread(target=ask, args=(box,))
            other.start()
            other.join(0.3)
            seen.append((other, other.is_alive(), request.read_bytes()))
        return unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", asked_during_the_removal)
    assert box.screen.post(UNLOCK, json=body).status_code == 200
    (other, waited, before), = seen
    other.join(10)
    assert waited and before == b""
    assert not other.is_alive() and word(request) == "owner"


def test_a_request_is_on_the_disk_before_and_after_its_name(box, monkeypatch):
    request, order = ask(box), []
    sync, publish = screenlock.os.fsync, screenlock.os.replace

    def synced(fd):
        info = os.fstat(fd)
        for name, path in (("file", request.with_name(".lock-request.tmp")), ("folder", request.parent)):
            if path.exists() and os.path.samestat(info, path.stat()):
                order.append((name, info.st_size if name == "file" else None))
        return sync(fd)

    def published(source, destination):
        if Path(destination) == request:
            order.append(("name", None))
        return publish(source, destination)

    monkeypatch.setattr(screenlock.os, "fsync", synced)
    monkeypatch.setattr(screenlock.os, "replace", published)
    ask(box)
    assert order == [("file", request.stat().st_size), ("name", None), ("folder", None)]
