# SPDX-License-Identifier: Apache-2.0
"""The box's own lock opens when the page behind it is ready: the hub keeps the word for it (identity/screenlock.py,
ScreenOpening). The sign-in screen reads it, only the page behind that lock can give it, and any lock takes it away."""
from __future__ import annotations

import pytest

from files_support import audit_events
from onemind_core.identity import screenlock
from onemind_core.identity.models import SessionRow
from test_identity import LOCAL_PEER, PASSWORD
from test_screen_sign_in import (BOX, FACTOR_ORIGIN, HANDOFF, box, factor_browser, factor_code, issue_handoff,  # noqa: F401
                                 open_handoff, redeem, submit_factor)

STATE, SHOWN = f"{HANDOFF}/state?opening=1", f"{HANDOFF}/shown"
PROFILE = "a" * 32
PAGE = {"Origin": "http://127.0.0.1:8080", "Sec-Fetch-Site": "same-origin"}


def opening(box):
    return box.screen.get(STATE).json().get("opening")


def shown(box, browser, headers=PAGE):
    token = browser.cookies.get(box.svc.csrf_cookie)
    return browser.post(SHOWN, headers={**headers, **({"OneMind-CSRF": token} if token else {})}).status_code


def desktop(box):
    """A desktop that was signed in at the lock and shown: its browser and the answer to the password."""
    browser = box.client()
    answer = issue_handoff(box, next_profile=PROFILE)
    open_handoff(box, answer["handoff"])
    assert "set-cookie" in redeem(browser, answer["handoff"]).headers
    return browser, answer


def test_a_new_desktop_is_ready_only_when_its_own_page_says_so(box):
    browser = box.client()
    answer = issue_handoff(box, next_profile=PROFILE)
    assert opening(box)["number"] == answer["opening"] and opening(box)["shown"] is False
    assert shown(box, browser) == 404                       # nobody is signed in there yet
    open_handoff(box, answer["handoff"])
    redeem(browser, answer["handoff"])
    assert opening(box)["shown"] is False                   # signed in is not yet to be seen
    other = box.sign_in("ana", "ana's own password")
    assert shown(box, other) == 404
    assert opening(box)["shown"] is False
    assert shown(box, browser) == 204
    assert opening(box) == {"number": answer["opening"], "shown": True, "seconds": pytest.approx(0, abs=30)}


def test_the_page_that_waits_behind_the_lock_is_waited_for(box):
    browser, first = desktop(box)
    assert shown(box, browser) == 204
    box.screen.post("/v1/auth/screen/lock")
    assert opening(box) is None                             # the old password's word is gone with the lock
    assert browser.get("/v1/me").json()["reason"] == "screen_locked"
    answer = issue_handoff(box, resume_profile=PROFILE)
    assert answer["resumed"] is True and answer["opening"] != first["opening"]
    assert opening(box)["shown"] is False
    assert browser.get("/v1/me").status_code == 200
    assert shown(box, browser) == 204
    assert opening(box)["shown"] is True


@pytest.mark.parametrize("asked", [None, screenlock.PAGE_WAITS + 1])
def test_no_page_is_waited_for_when_none_waits(box, monkeypatch, asked):
    """The page never heard of the lock, so it still shows everything; or it was closed since."""
    browser, _ = desktop(box)
    box.screen.post("/v1/auth/screen/lock")
    if asked:
        now = screenlock._boot_time()
        assert browser.get("/v1/me").status_code == 401
        monkeypatch.setattr(screenlock, "_boot_time", lambda: now + asked)
    assert issue_handoff(box, resume_profile=PROFILE)["resumed"] is True
    assert opening(box)["shown"] is True


@pytest.mark.parametrize("end", ["lock", "page_lock", "sign_out", "new_password", "revoked", "locked_row"])
def test_whatever_shuts_the_desktop_takes_the_opening_away(box, end):
    browser, answer = desktop(box)
    token = {"OneMind-CSRF": browser.cookies[box.svc.csrf_cookie]}
    assert opening(box)["number"] == answer["opening"]
    if end == "lock":
        box.screen.post("/v1/auth/screen/lock")
    elif end == "page_lock":
        assert browser.post("/v1/auth/session/lock", headers=token).status_code == 204
    elif end == "sign_out":
        assert browser.post("/v1/auth/logout", headers=token).status_code == 204
    elif end == "revoked":
        box.svc.repo.update(SessionRow, [SessionRow.id == box.svc.screen.seat_session], {"revoked_at": box.svc.now()})
    elif end == "locked_row":
        box.svc.repo.update(SessionRow, [SessionRow.id == box.svc.screen.seat_session], {"locked_at": box.svc.now()})
    else:
        assert issue_handoff(box, resume_profile=PROFILE)["opening"] != answer["opening"]
    now = opening(box)
    assert now is None or (end == "new_password" and now["number"] != answer["opening"])
    if end != "new_password":
        assert shown(box, browser) in (401, 404)
        assert opening(box) is None


def test_a_wrong_password_has_no_opening(box):
    wrong = box.screen.post(f"{HANDOFF}/unlock", json={"username": "zeus", "password": "not " + PASSWORD})
    assert wrong.status_code == 401 and "opening" not in wrong.json()
    assert opening(box) is None


def test_the_question_for_the_phones_code_counts_as_shown_for_its_own_browser_only(box):
    browser = factor_browser(box, PROFILE)
    page = {**PAGE, "Origin": FACTOR_ORIGIN}
    assert opening(box)["shown"] is False
    assert shown(box, box.client(base_url=FACTOR_ORIGIN), page) == 404
    assert shown(box, browser, page) == 204
    assert opening(box)["shown"] is True
    assert submit_factor(browser, factor_code(box)).status_code == 303


def test_only_the_boxs_own_page_tells_and_only_its_sign_in_screen_reads(box):
    browser, _ = desktop(box)
    cookies = dict(browser.cookies)
    for headers in ({}, {**PAGE, "Sec-Fetch-Site": "cross-site"}, {**PAGE, "Origin": "https://example.invalid"},
                    {**PAGE, "X-Forwarded-For": "192.0.2.31"}):
        assert shown(box, browser, headers) in (401, 403, 404)
    away = box.client(peer=LOCAL_PEER)
    away.cookies.update(cookies)
    assert shown(box, away) in (401, 403, 404)
    assert away.get(STATE).status_code == 404
    box.uid["value"] = 1000                                 # a program of another account of the box
    assert box.client().get(STATE).status_code == 404
    box.uid["value"] = 965
    assert opening(box)["shown"] is False


def test_the_word_gives_nothing_and_is_not_in_the_log(box):
    browser, answer = desktop(box)
    before = len(audit_events(box.settings))
    assert shown(box, browser) == 204
    assert len(audit_events(box.settings)) == before
    assert answer["opening"] not in str(audit_events(box.settings))
    assert "opening" not in box.screen.get(f"{HANDOFF}/state").json()     # nobody else is told
    assert redeem(box.client(), answer["opening"]).headers.get("set-cookie") is None
