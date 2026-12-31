# SPDX-License-Identifier: Apache-2.0
"""The older version wrote only the time, for its own account alone (0640), and left the file there. The new screen program,
another account, cannot read it. It is still that old request.

The real gateway and the real RequestCover, with a stand-in seat, clock and lock. The tests run as one account, so
`other_account` stands in for the second: it refuses to open a file that others may not read, by the file's real mode.
test/unit/test_lock_request_older_version.py does it with a real second account."""
import errno
import os

import pytest

from test_deadline_receipt_review import Look
from test_lock_request_answer import ask
from test_lock_request_exact import with_id
from test_lock_single_password import opened_stays, restart
from test_screen_sign_in import UNLOCK, box  # noqa: F401 - pytest fixture

OLD = ["2026-12-28T08:47:35.123456Z\n", "2026-12-28T08:47:35Z\n"]


def other_account(look, monkeypatch, error=errno.EACCES):
    def opens(path, *args, **kwargs):
        if os.path.exists(path) and not os.stat(path).st_mode & 0o004:
            raise OSError(error, os.strerror(error), path)
        return open(path, *args, **kwargs)

    monkeypatch.setattr(look.clock.disp, "open", opens, raising=False)


def left_behind(box, tmp_path, monkeypatch, text=OLD[0], mode=0o640, error=errno.EACCES):
    look = Look(box, tmp_path, monkeypatch)
    look.request.parent.mkdir(exist_ok=True)
    look.request.write_text(text)
    look.request.chmod(mode)
    os.utime(look.request, ns=(0, 0))
    other_account(look, monkeypatch, error)
    return look


@pytest.mark.parametrize("text", OLD, ids=["microseconds", "whole-second"])
@pytest.mark.parametrize("first", ["hub", "screen"])
def test_the_password_after_the_update_keeps_the_session(box, tmp_path, monkeypatch, first, text):
    look = left_behind(box, tmp_path, monkeypatch, text)
    if first == "hub":
        restart(look, monkeypatch)
    else:
        with monkeypatch.context() as no_hub:    # the first look has no word from the hub yet
            real = look.sample
            no_hub.setattr(look, "sample", lambda at, _state: look.cover(
                look.env, look.clock.disp.lock_requested(look.conf), None, True))
            restart(look, monkeypatch)
        real(303, "waiting")
    look.at(310)
    body = {k: v for k, v in with_id(look.request).items() if k != "lock_request"}
    assert box.screen.post(UNLOCK, json=body).status_code == 200
    assert not look.request.exists()
    opened_stays(look, 310)
    look.at(400)
    ask(box)    # the next lock has its own full time
    look.sample(401)
    look.sample(449)
    assert look.clock.ends == []
    look.sample(450)
    assert look.clock.ends == [450]


@pytest.mark.parametrize("mode", [0o644, 0o640], ids=["readable", "unreadable"])
def test_an_old_request_that_is_still_open_gets_its_lock(box, tmp_path, monkeypatch, mode):
    look = left_behind(box, tmp_path, monkeypatch, mode=mode)
    look.at(300)
    look.begin()
    look.sample(300, "waiting")
    assert (look.started, look.clock.ends) == ([300], [])
    look.sample(308, "waiting")
    assert look.clock.ends == []
    look.sample(309, "waiting")    # no lock came
    assert look.clock.ends == [309]


@pytest.mark.parametrize("case", ["damaged", "new", "other-size", "other-mode", "read-error"])
def test_every_other_request_that_cannot_be_read_ends_the_session(box, tmp_path, monkeypatch, case):
    look = left_behind(box, tmp_path, monkeypatch, **{
        "damaged": {"text": "2026-12-28T08:47:35.12345xZ\n", "mode": 0o644},
        "other-size": {"text": OLD[0] + "x"},
        "other-mode": {"mode": 0o600},
        "read-error": {"error": errno.EIO},
    }.get(case, {}))
    look.at(300)
    if case == "new":
        ask(box)
        look.request.chmod(0o640)
    look.begin()
    look.sample(300)
    assert look.clock.ends == [300]
