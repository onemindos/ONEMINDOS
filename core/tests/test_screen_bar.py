# SPDX-License-Identifier: Apache-2.0
"""The private line between OneMind's page and the bar on the box's own screen (routers/screen_bar.py).

Who gets an end, what each end may say, and what is left when the other one, or the seat, is gone."""
from __future__ import annotations

import json
import signal
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from starlette.websockets import WebSocketDisconnect

from onemind_core.identity.models import SessionRow, utc
from onemind_core.routers import screen_bar
from test_identity import audit_events
from test_screen_programs import AT_BOX, GATEWAY, SCREEN_UID, box, page, signed_in  # noqa: F401 - box is the fixture

WS = GATEWAY.replace("http", "ws") + screen_bar.PATH      # the end of the connection, as the kernel's table has it
ORIGIN = {"Origin": "http://localhost:8080"}
WORDS = {"look": "dark", "items": {"space": {"text": "Home"}, "notifications": {"text": "Thu, Dec 31 6:04 AM", "count": "2"},
                                   "stop": {"text": "STOP", "tone": "ok"}}}
EMPTY = {"page": False, "words": None}


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    """The seat is asked often, and an answer that never comes fails its test instead of holding the suite."""
    monkeypatch.setattr(screen_bar, "SEAT_CHECK_S", 0.02)

    def late(*_):
        raise TimeoutError("no answer came")
    before = signal.signal(signal.SIGALRM, late)
    signal.alarm(60)         # a sign-in alone takes seconds on a busy machine
    yield
    signal.alarm(0)
    signal.signal(signal.SIGALRM, before)


def bar(box, **headers):  # noqa: F811
    """The helper of the bar: a plain program of the screen's account."""
    c = TestClient(box.app, client=AT_BOX, base_url=GATEWAY)
    c.portal = box.lan.portal          # both ends in the gateway's one event loop, as in the running gateway
    return c.websocket_connect(WS, headers={"Host": "localhost:8080", **headers})


def dash(box, who, **headers):  # noqa: F811
    who.portal = box.lan.portal
    return who.websocket_connect(WS, headers={**ORIGIN, **headers})


def refused(connect):
    with pytest.raises(WebSocketDisconnect) as e, connect:
        pass
    assert e.value.code == 1008


def ended(end):
    with pytest.raises(WebSocketDisconnect):
        while True:
            end.receive_json()


def seen(end):
    """What the bar is told once the page has said its words."""
    for _ in range(4):
        if (said := end.receive_json())["words"]:
            return said
    raise AssertionError("no words came")


def hanging(monkeypatch):
    """A page is taken for hung within the time of a test."""
    monkeypatch.setattr(screen_bar, "ASK_S", 0.05)
    monkeypatch.setattr(screen_bar, "SILENT_S", 0.15)


# --- both ends there -----------------------------------------------------------------------------------------------

def test_the_bar_shows_what_the_page_says_and_a_press_opens_a_panel(box):  # noqa: F811
    who = signed_in(box)
    with bar(box) as strip:
        assert strip.receive_json() == EMPTY
        with dash(box, who) as shown:
            assert strip.receive_json() == {"page": True, "words": None}
            shown.send_json({"words": WORDS})
            said = seen(strip)["words"]
            assert said["look"] == "dark" and said["items"]["notifications"] == {"text": "Thu, Dec 31 6:04 AM", "count": "2", "open": False}
            before = time.time() * 1000
            strip.send_json({"press": "controls", "number": 7})
            asked = shown.receive_json()
            assert (asked["press"], asked["number"]) == ("controls", 7) and before - 1 <= asked["at"] <= time.time() * 1000 + 1
            assert set(asked) == {"press", "number", "at"}
            shown.send_json({"done": 7})
            assert strip.receive_json() == {"done": 7}
            shown.send_json({"front": True})              # a choice in the panel: OneMind comes to the front
            assert strip.receive_json() == {"front": True}
            shown.close()
            assert strip.receive_json() == EMPTY          # the page went: its words went with it


def test_a_bar_that_comes_later_gets_the_words_at_once(box):  # noqa: F811
    who = signed_in(box)
    with bar(box) as first, dash(box, who) as shown:
        shown.send_json({"words": WORDS})
        seen(first)
        with bar(box) as second:
            assert second.receive_json()["words"]["items"]["space"]["text"] == "Home"


def test_a_page_that_was_loaded_again_takes_over(box):  # noqa: F811
    who = signed_in(box)
    with bar(box) as strip, dash(box, who) as old:
        old.send_json({"words": WORDS})
        seen(strip)
        with dash(box, who) as new:
            ended(old)
            assert strip.receive_json() == {"page": True, "words": None}
            strip.send_json({"press": "space", "number": 1})
            assert new.receive_json()["press"] == "space"


def test_a_second_bar_never_takes_the_place_of_the_first(box):  # noqa: F811
    who = signed_in(box)
    with bar(box) as real, bar(box) as other, dash(box, who) as shown:
        shown.send_json({"words": WORDS})
        assert seen(real) == seen(other)              # it reads what the bar shows: one account (the review says so)
        other.close()
        real.send_json({"press": "stop", "number": 3})
        assert shown.receive_json()["press"] == "stop"


def test_no_more_bars_than_screens(box):  # noqa: F811
    with bar(box), bar(box), bar(box), bar(box):
        refused(bar(box))


# --- who gets no end -----------------------------------------------------------------------------------------------

def test_another_account_the_network_and_a_forwarded_request_get_no_end(box):  # noqa: F811
    who = signed_in(box)
    refused(TestClient(box.app, client=("192.0.2.9", 5000), base_url=GATEWAY).websocket_connect(WS, headers={"Host": "localhost:8080"}))
    refused(page(box.app, who, peer=("192.0.2.9", 5000)).websocket_connect(WS, headers=ORIGIN))
    refused(bar(box, **{"X-Forwarded-For": "192.0.2.9"}))
    refused(bar(box, Host="box.example"))
    box.uid["value"] = SCREEN_UID + 1
    refused(bar(box))
    refused(dash(box, who))


@pytest.mark.parametrize("headers", [
    {"Origin": "http://evil.example"}, {"Origin": "http://localhost:9000"}, {"Origin": "null"},
    {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}, {"Host": "evil.example", "Origin": "http://evil.example"}])
def test_another_web_page_in_the_boxs_browser_gets_neither_end(box, headers):  # noqa: F811
    refused(dash(box, signed_in(box), **headers))


def test_a_page_with_no_session_or_not_the_one_at_the_screen_gets_no_end(box):  # noqa: F811
    who = signed_in(box)
    refused(dash(box, page(box.app)))                      # nobody signed in
    box.app.state.identity.screen.seat_session = "someone-else"
    refused(dash(box, who))


def test_a_locked_session_gets_no_end(box):  # noqa: F811
    who = signed_in(box)
    svc = box.app.state.identity
    svc.repo.update(SessionRow, [SessionRow.screen.is_(True)], {"locked_at": utc(box.clock())})
    refused(dash(box, who))


def test_refusals_are_in_the_log_once_a_minute_and_without_words(box):  # noqa: F811
    def denied():
        return [e for e in audit_events(box.settings) if e["event"] == "authz.denied"]
    before = len(denied())
    box.uid["value"] = SCREEN_UID + 1
    for _ in range(3):
        refused(bar(box))
    new = denied()[before:]
    assert [e["data"]["attempted"] for e in new] == ["the bar of the box's screen"]


# --- what an end may say ------------------------------------------------------------------------------------------

NOT_A_PANEL = [
    {"press": "lock", "number": 1}, {"press": "sign-out", "number": 1}, {"press": "../stop", "number": 1}, {"press": "stop"},
    {"press": "stop", "number": 0}, {"press": "stop", "number": 1, "confirm": True}, {"press": ["stop"], "number": 1},
    {"stop": ["agents"]}, {"approve": "a1"}, {"password": "x"}, {"words": WORDS}, {"done": 1}, {"front": True}, [], "stop"]


def test_the_bar_can_only_name_a_panel(box):  # noqa: F811
    """No stop, no approval, no password and no word of the page can come from the bar: the line ends instead."""
    who = signed_in(box)
    with dash(box, who) as shown:
        for said in NOT_A_PANEL:
            with bar(box) as strip:
                strip.send_json(said)
                ended(strip)
        with bar(box) as next_one:
            next_one.send_json({"press": "health", "number": 9})
            assert shown.receive_json()["press"] == "health"        # nothing of the refused messages reached the page


def words(**item):
    return {"words": {"look": "dark", "items": {"space": item}}}


NOT_THE_BAR = [
    words(text="x" * 81), words(count="1000"), words(count="<b>"),
    words(tone="red"), words(picture="../../etc/passwd"), words(html="<b>"), words(text=1),
    {"words": {"look": "blue", "items": {}}}, {"words": {"look": "dark", "items": {"other": {}}}}, {"press": "stop", "number": 1},
    {"approve": "a1"}, {"password": "x"}, {"words": WORDS, "password": "x"}]


def test_the_page_can_only_say_what_the_bar_shows(box):  # noqa: F811
    who = signed_in(box)
    with bar(box) as strip:
        assert strip.receive_json() == EMPTY
        for said in NOT_THE_BAR:
            with dash(box, who) as shown:
                assert strip.receive_json() == {"page": True, "words": None}
                shown.send_json(said)
                assert strip.receive_json() == EMPTY, said
                ended(shown)


def test_only_what_can_be_seen_passes(box):  # noqa: F811
    who = signed_in(box)
    with bar(box) as strip, dash(box, who) as shown:
        shown.send_json(words(text="two\nlines \x07\u202e\u0000end"))
        assert seen(strip)["words"]["items"]["space"]["text"] == "twolines end"


def test_markup_stays_text(box):  # noqa: F811
    """The line carries it as it is; the bar escapes every text (os: onemind.conf, test/unit/test_desktop_pc.py)."""
    who = signed_in(box)
    with bar(box) as strip, dash(box, who) as shown:
        shown.send_json(words(text="<b>&amp;</b>"))
        assert seen(strip)["words"]["items"]["space"]["text"] == "<b>&amp;</b>"


@pytest.mark.parametrize("too_much", ["long", "fast", "bytes"])
def test_too_much_ends_the_line(box, too_much):  # noqa: F811
    with bar(box) as strip:
        strip.receive_json()
        if too_much == "long":
            strip.send_text(json.dumps({"press": "stop", "number": 1}) + " " * screen_bar.MAX_MESSAGE)
        elif too_much == "bytes":
            strip.send_bytes(b"\x00")
        else:
            for n in range(screen_bar.AT_ONCE + 5):
                strip.send_json({"press": "stop", "number": n + 1})
        ended(strip)


# --- one side gone, or the seat ------------------------------------------------------------------------------------

def test_a_press_with_no_page_is_answered_and_never_kept(box):  # noqa: F811
    who = signed_in(box)
    with bar(box) as strip:
        assert strip.receive_json() == EMPTY
        strip.send_json({"press": "stop", "number": 1})
        assert strip.receive_json() == EMPTY
        with dash(box, who) as shown:
            strip.send_json({"press": "space", "number": 2})
            assert shown.receive_json()["number"] == 2             # the press of before the page did not wait for it


def lock(svc):
    svc.repo.update(SessionRow, [SessionRow.screen.is_(True)], {"locked_at": utc(svc.now())})


def page_lock(svc):
    svc.repo.update(SessionRow, [SessionRow.screen.is_(True)], {"page_locked_at": utc(svc.now())})


def sign_out(svc):
    svc.repo.update(SessionRow, [SessionRow.screen.is_(True)], {"revoked_at": utc(svc.now())})


def another_person(svc):
    svc.screen.seat_session = "someone-else"


def opened_again(svc):
    svc.screen.launch_generation = "b" * 32


def switching(svc):
    svc.screen.switch_pending = "c" * 32


@pytest.mark.parametrize("change", [lock, page_lock, sign_out, another_person, opened_again, switching])
def test_when_the_seat_changes_the_words_are_gone_and_the_page_is_cut_off(box, change):  # noqa: F811
    who = signed_in(box)
    with bar(box) as strip, dash(box, who) as shown:
        shown.send_json({"words": WORDS})
        seen(strip)
        change(box.app.state.identity)
        assert strip.receive_json() == EMPTY                        # nobody pressed anything
        ended(shown)
        with bar(box) as later:
            assert later.receive_json() == EMPTY


def test_a_press_after_the_lock_opens_nothing_even_before_the_next_check(box, monkeypatch):  # noqa: F811
    monkeypatch.setattr(screen_bar, "SEAT_CHECK_S", 60)
    who = signed_in(box)
    with bar(box) as strip, dash(box, who) as shown:
        shown.send_json({"words": WORDS})
        seen(strip)
        lock(box.app.state.identity)
        strip.send_json({"press": "stop", "number": 1})
        assert strip.receive_json() == EMPTY
        shown.send_json({"words": WORDS})                           # nor do new words pass
        assert strip.receive_json() == EMPTY
        ended(shown)


def test_watching_the_seat_does_not_keep_a_session_awake(box):  # noqa: F811
    who = signed_in(box)
    repo = box.app.state.identity.repo
    with bar(box) as strip, dash(box, who):
        strip.receive_json()
        before = repo.one(select(SessionRow).where(SessionRow.screen.is_(True))).last_seen_at
        box.clock.advance(120)
        time.sleep(0.2)
        assert repo.one(select(SessionRow).where(SessionRow.screen.is_(True))).last_seen_at == before


# --- a page that hangs: its connection is open, and it says nothing ---------------------------------------------------

def test_the_words_of_a_page_that_hangs_are_taken_away_and_come_back_with_it(box, monkeypatch):  # noqa: F811
    hanging(monkeypatch)
    who = signed_in(box)
    with bar(box) as strip, dash(box, who) as shown:
        shown.send_json({"words": WORDS})
        words = seen(strip)
        assert shown.receive_json() == {"here": True}
        assert strip.receive_json() == EMPTY                  # an old value never looks like a current one
        strip.send_json({"press": "stop", "number": 4})
        assert strip.receive_json() == EMPTY                  # the bar opens STOP's own window at once
        with bar(box) as later:
            assert later.receive_json() == EMPTY
        shown.send_json({"here": True})
        assert strip.receive_json() == words
        assert shown.receive_json() == {"here": True}         # one question waited, not one for each try, and no old press


def test_a_page_that_answers_is_never_taken_for_hung(box, monkeypatch):  # noqa: F811
    hanging(monkeypatch)
    who = signed_in(box)
    with bar(box) as strip, dash(box, who) as shown:
        shown.send_json({"words": WORDS})
        seen(strip)
        for _ in range(8):
            assert shown.receive_json() == {"here": True}
            shown.send_json({"here": True})
        shown.send_json({"done": 1})
        assert strip.receive_json() == {"done": 1}            # nothing came between


def test_the_words_of_a_hanging_page_do_not_come_back_after_a_lock(box, monkeypatch):  # noqa: F811
    hanging(monkeypatch)
    who = signed_in(box)
    with bar(box) as strip, dash(box, who) as shown:
        shown.send_json({"words": WORDS})
        seen(strip)
        assert strip.receive_json() == EMPTY
        lock(box.app.state.identity)
        assert strip.receive_json() == EMPTY
        ended(shown)
