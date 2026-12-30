# SPDX-License-Identifier: Apache-2.0
"""Which accepted password answers a lock request: one from the box's own lock, for the request there was when
it came. Every other valid password still does what it did. In process and synthetic: no lock or compositor runs."""
import pytest

from test_identity import PASSWORD
from test_lock_request_answer import answers, ask
from test_screen_sign_in import HANDOFF, UNLOCK, box  # noqa: F401 - pytest fixture

ZEUS = {"username": "zeus", "password": PASSWORD}


def test_a_valid_password_from_another_account_opens_but_leaves_the_request(box):
    browser = box.sign_in("zeus", PASSWORD)
    request = ask(box)
    assert browser.get("/v1/me").json()["reason"] == "screen_locked"
    box.uid["value"] = 1000
    assert box.screen.post(UNLOCK, json=ZEUS).status_code == 200
    assert request.is_file()
    assert box.screen.post(f"{HANDOFF}/unlock", json=ZEUS).status_code == 401    # no hand-off for it either
    assert request.is_file()
    box.uid["value"] = 965
    assert browser.get("/v1/me").status_code == 200    # the password did unlock the session
    assert box.screen.post(UNLOCK, json=answers(box.folder)).status_code == 200
    assert not request.exists()


def test_a_valid_password_from_a_web_page_leaves_the_request(box):
    request = ask(box)
    page = box.client(**{"Sec-Fetch-Site": "same-origin"})
    assert page.post(UNLOCK, json=ZEUS).status_code == 200
    assert request.is_file()


@pytest.mark.parametrize("body", [{"password": PASSWORD}, ZEUS])
def test_the_password_of_the_boxs_own_lock_answers_it(box, body):
    request = ask(box)
    assert box.screen.post(UNLOCK, json=answers(box.folder, body)).status_code == 200
    assert not request.exists()


@pytest.mark.parametrize("path", [UNLOCK, f"{HANDOFF}/unlock"])
def test_a_password_that_came_before_a_newer_request_does_not_answer_it(box, monkeypatch, path):
    """The password is on its way when an owner locks the screen again; the gateway takes them one after the other."""
    request, screen = ask(box), box.svc.screen
    sent = answers(box.folder)

    class Late:
        def __init__(self, lock):
            self.lock, self.first = lock, True

        def __enter__(self):
            if self.first:
                self.first = False
                screen.lock(None, by="owner")
            return self.lock.__enter__()

        def __exit__(self, *error):
            return self.lock.__exit__(*error)

    with monkeypatch.context() as patched:
        patched.setattr(screen, "transition", Late(screen.transition))
        assert box.screen.post(path, json=sent).status_code == 200
    assert request.is_file()
    assert box.screen.post(path, json=answers(box.folder)).status_code == 200
    assert not request.exists()
