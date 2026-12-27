# SPDX-License-Identifier: Apache-2.0
"""A page that locked itself goes on asking in its other tabs. Those answers are no failed sign-ins: the right password,
the box's own lock and STOP go on working from the same address. Wrong passwords count as before."""

import pytest

from test_identity import PASSWORD, csrf
from test_own_screen_backoff import (  # noqa: F401
    GATEWAY, HOME_PEER, LOCK_PEER, SCREEN_PEER, at, hub, pauses, sign_in, unlock, wrong_password,
)

LOCKED = {"error": "unauthenticated", "message": "this page is locked: sign in again to go on", "reason": "session_locked"}
PLACES = pytest.mark.parametrize("peer", [SCREEN_PEER, HOME_PEER], ids=["screen", "home"])


def two_tabs(hub, peer):  # noqa: F811
    """One browser with two tabs: the same cookies."""
    first = sign_in(at(hub, peer, GATEWAY))
    second = at(hub, peer, GATEWAY)
    second.cookies.update(first.cookies)
    assert second.get("/v1/me").status_code == 200
    return first, second


def lock_page_and_read_twelve_times(tabs):
    assert tabs[0].post("/v1/auth/session/lock", headers=csrf(tabs[0])).status_code == 204
    for n in range(12):
        r = tabs[n % 2].get(("/v1/nodes", "/v1/actions", "/v1/me")[n % 3])
        assert (r.status_code, r.json()) == (401, LOCKED), n


def stop_everything(browser):
    return browser.post("/v1/stop", headers={**csrf(browser), "Idempotency-Key": "page-lock-stop"},
                        json={"scope": {"kind": "everything"}, "level": "pause", "duration": "until_resumed"})


@PLACES
def test_the_right_password_works_at_once_after_the_page_locked(hub, peer):  # noqa: F811
    tabs = two_tabs(hub, peer)
    lock_page_and_read_twelve_times(tabs)
    assert pauses(hub) == []
    assert sign_in(tabs[0]).get("/v1/me").status_code == 200


@PLACES
def test_stop_from_a_second_sign_in_works_after_the_page_locked(hub, peer):  # noqa: F811
    other = sign_in(at(hub, peer, GATEWAY))
    lock_page_and_read_twelve_times(two_tabs(hub, peer))
    r = stop_everything(other)
    assert r.status_code == 200 and r.json()["active"], r.text
    assert pauses(hub) == []


def test_the_boxs_own_screen_opens_at_once_after_the_page_locked(hub):  # noqa: F811
    tabs = two_tabs(hub, SCREEN_PEER)
    assert at(hub, LOCK_PEER, GATEWAY).post("/v1/auth/screen/lock").json()["locked_sessions"] == 1
    assert unlock(hub, PASSWORD).status_code == 200  # the lock opens before the page locks, too
    lock_page_and_read_twelve_times(tabs)
    assert at(hub, LOCK_PEER, GATEWAY).post("/v1/auth/screen/lock").json()["locked_sessions"] == 1
    opened = unlock(hub, PASSWORD)
    assert opened.status_code == 200 and opened.json()["unlocked_sessions"] == 1, opened.text
    assert tabs[1].get("/v1/me").json() == LOCKED  # the box's lock is open; the page's own lock holds
    assert pauses(hub) == []


@PLACES
def test_wrong_passwords_beside_a_locked_page_still_start_the_pause(hub, peer):  # noqa: F811
    tabs = two_tabs(hub, peer)
    lock_page_and_read_twelve_times(tabs)
    for n in range(11):
        assert tabs[1].get("/v1/me").json() == LOCKED
        assert pauses(hub) == [], n
        assert wrong_password(at(hub, peer, GATEWAY)).status_code == 401
    assert [e["data"]["source"] for e in pauses(hub)] == [peer[0]]
    r = at(hub, peer, GATEWAY).post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD})
    assert r.status_code == 429 and r.json()["reason"] == "auth_backoff"
