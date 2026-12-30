# SPDX-License-Identifier: Apache-2.0
"""The gateway's half of a lock request. A password that opens the screen answers it, and nothing else does.

The watcher's half is test/unit/test_lock_request_answer.py. In process and synthetic: no lock or compositor runs."""
import pytest
from fastapi.testclient import TestClient

from onemind_core.identity import screenlock
from test_identity import LOCAL_PEER, PASSWORD, claim_owner, confirm_setup_kit, csrf
from test_screen_sign_in import BOX, GATEWAY, HANDOFF, UNLOCK, box, issue_handoff  # noqa: F401 - pytest fixture
from test_setup_lock_findings import OWNER, fake_lock_boot, load_display, start


def ask(box):
    box.svc.screen.lock(None, by="owner")
    return box.folder / "lock-request"


def answers(folder, body=None):
    """What the box's own lock sends with a password: the id of the request that is there (test_lock_request_exact.py
    has the passwords that come without it)."""
    return {**(body or {"username": "zeus", "password": PASSWORD}),
            "lock_request": (folder / "lock-request").read_text().split()[-1]}


@pytest.mark.parametrize("handoff", [False, True])
def test_only_an_accepted_password_at_the_box_answers_the_request(box, handoff):
    request = ask(box)
    assert request.is_file()
    path, sent = f"{HANDOFF}/unlock" if handoff else UNLOCK, answers(box.folder)
    for client, password, status in ((box.screen, "not the password", 401),
                                     (box.client(LOCAL_PEER), PASSWORD, 401 if handoff else 403)):
        assert client.post(path, json={**sent, "password": password}).status_code == status
        assert request.is_file()
    assert box.screen.post(path, json=sent).status_code == 200
    assert not request.exists()
    assert box.screen.post(path, json=sent).status_code == 200    # nothing to remove


def test_a_request_after_the_password_stays_and_a_used_grant_does_not_answer_it(box):
    code = issue_handoff(box)["handoff"]
    request = ask(box)    # the lock that the password opened may still be closing
    assert box.screen.post(f"{HANDOFF}/open", data={"grant": code}).status_code != 204
    assert request.is_file()


def test_an_unlock_works_when_the_request_cannot_be_removed(box, monkeypatch):
    request = ask(box)

    def refuse(self, missing_ok=False):
        raise PermissionError("synthetic")

    with monkeypatch.context() as patched:
        patched.setattr(screenlock.Path, "unlink", refuse)
        assert box.screen.post(UNLOCK, json=answers(box.folder)).status_code == 200
    assert request.is_file()


def test_setup_finished_behind_a_closing_lock_covers_once_and_a_plain_password_ends_it(
    settings, clock, executor, tmp_path, monkeypatch,
):
    """The real gateway and the real watcher loop: the person's password is accepted, setup finishes elsewhere, and only
    then does the opened lock go away."""
    disp = load_display()
    fake_lock_boot(monkeypatch, disp)
    (tmp_path / "programs").write_text("browser terminal files\n")
    app = start(settings, clock, executor, tmp_path, monkeypatch)
    monkeypatch.setattr(disp, "commands", lambda conf, **_: ([], []))
    monkeypatch.setattr(disp, "publish", lambda _env: None)
    screen, starts = {"up": True}, []

    class Keeper:
        status = None

        def poll(self):
            return self.status

    keeper = Keeper()
    with (TestClient(app, client=BOX, base_url=GATEWAY) as program,
          TestClient(app, client=LOCAL_PEER) as lan):
        assert claim_owner(lan, **OWNER).status_code == 201

        def watch(steps, rounds):
            look = [0]

            def pause(_seconds):
                look[0] += 1
                steps.get(look[0], lambda: None)()

            def spawn(argv, **_):
                assert argv is disp.SWAYLOCK
                starts.append(look[0] + 1)
                screen["up"] = True
                return keeper

            disp.serve(conf=str(tmp_path / "display"), sleep=pause, spawn=spawn, rounds=rounds,
                       find=lambda: (str(tmp_path), "wayland-0"), screens=lambda _env: None,
                       running=lambda: [41] if screen["up"] else [], watch_seat=lambda _seat: None,
                       read_seat=lambda: program.get(f"{HANDOFF}/state").json())

        def password_then_setup():
            assert program.post(f"{HANDOFF}/unlock", json=OWNER).status_code == 200
            confirm_setup_kit(lan, csrf(lan))

        def plain_password():
            assert program.post(UNLOCK, json=answers(tmp_path / "display", OWNER)).status_code == 200
            screen["up"], keeper.status = False, 0

        watch({1: password_then_setup, 2: lambda: screen.update(up=False), 4: plain_password}, 7)
        assert starts == [3]
        assert program.get(f"{HANDOFF}/state").json()["state"] == "waiting"    # a plain password makes no desktop seat
        assert app.state.identity.screen.desktop_launch_generation() is None
        watch({}, 3)    # the watcher starts again
        assert starts == [3]
