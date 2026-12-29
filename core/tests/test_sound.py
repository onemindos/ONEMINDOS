# SPDX-License-Identifier: Apache-2.0
"""WO-91 (point 2 and 6, the output only): GET /v1/system/sound and which session reports it believes.

Every report here is invented. No sound server, sound card or microphone is asked."""

import hashlib
import hmac
import json
import os

import pytest
from fastapi.testclient import TestClient

from conftest import ADULT, AGENT, GUEST, OWNER
from onemind_core import screenpeer, sound
from onemind_core.identity.scopes import required_scopes
from test_screen_programs import GENERATION, NODE, audit, box, signed_in  # noqa: F401 (box is a fixture)

ASK = "/v1/system/sound"
NOW = 5_000_000
READY = {"state": "ready", "kind": "speakers", "level": 40, "muted": False}


def signed(body: dict, key: str = GENERATION) -> str:
    text = json.dumps(body)
    return json.dumps({"report": text, "mac": hmac.new(key.encode(), sound.PURPOSE + text.encode(), hashlib.sha256).hexdigest()})


def body(at: int = NOW, **change) -> dict:
    return {"version": 1, "boot_ms": at, **READY, **change}


@pytest.fixture
def hub(box, monkeypatch):  # noqa: F811
    box.now = {"ms": NOW}
    monkeypatch.setattr(sound, "boot_ms", lambda: box.now["ms"])
    box.report = box.display.parent / "sound.json"      # beside outputs.json
    signed_in(box)
    box.ask = lambda headers=OWNER, **q: box.lan.get(ASK, headers=headers, params=q)
    box.why = lambda **q: box.ask(**q).json()["reason"]
    return box


def refused(answer: dict, reason: str) -> None:
    assert answer == {"available": False, "reason": reason, "kind": None, "level": None, "muted": None}


def test_the_owner_reads_the_chosen_output_and_nothing_else(hub):
    hub.report.write_text(signed(body()))
    r = hub.ask()
    assert r.status_code == 200, r.text
    assert r.json() == {"available": True, "reason": None, "kind": "speakers", "level": 40, "muted": False}
    assert r.headers["cache-control"] == "no-store"
    assert GENERATION not in hub.report.read_text() + r.text


def test_only_an_owner_reads_it_and_nobody_sets_it(hub):
    hub.report.write_text(signed(body()))
    for who in (ADULT, GUEST, AGENT):
        r = hub.ask(who)
        assert r.status_code == 403 and "kind" not in r.json()
        assert hub.ask(who, node="another").status_code == 403       # the same answer, whatever machine is named
    with TestClient(hub.app) as stranger:
        assert stranger.get(ASK).status_code == 401
    assert len(audit(hub, "authz.denied")) >= 6
    for method in ("PUT", "POST", "PATCH", "DELETE"):
        assert hub.lan.request(method, ASK, headers=OWNER, json={"level": 1}).status_code in (404, 405)
    assert required_scopes("GET", ASK) == ("instance:read",)


def test_only_the_hub_itself_can_answer(hub):
    hub.report.write_text(signed(body()))
    assert hub.ask(node=NODE).json()["available"] is True
    refused(hub.ask(node="another-machine").json(), "other_machine")
    assert hub.ask(node="../x").status_code == 422


def test_no_report_and_recovery(hub):
    refused(hub.ask().json(), "no_report")
    hub.report.write_text(signed(body()))
    assert hub.ask().json()["available"] is True
    hub.report.rename(hub.report.with_suffix(".gone"))
    assert hub.why() == "no_report"
    hub.report.write_text(signed(body(NOW + 1)))
    hub.now["ms"] += 1
    assert hub.ask().json()["available"] is True


def test_a_link_a_pipe_a_folder_a_large_or_a_foreign_file_is_no_report(hub, monkeypatch):
    real = hub.report.with_name("elsewhere.json")
    real.write_text(signed(body()))
    hub.report.symlink_to(real)
    assert hub.why() == "no_report"
    hub.report.unlink()
    os.mkfifo(hub.report)
    assert hub.why() == "no_report"
    hub.report.unlink()
    hub.report.mkdir()
    assert hub.why() == "no_report"
    hub.report.rmdir()
    hub.report.write_text(signed(body()) + " " * sound.MAX_REPORT)
    assert hub.why() == "no_report"
    hub.report.write_text(signed(body()))
    assert hub.ask().json()["available"] is True
    uid = screenpeer.screen_uid()
    monkeypatch.setattr(screenpeer, "screen_uid", lambda: uid + 1)    # now the file belongs to somebody else
    assert hub.why() == "no_report"
    monkeypatch.setattr(screenpeer, "screen_uid", lambda: None)
    assert hub.why() == "no_report"


def test_a_report_of_another_session_or_a_changed_one_is_refused(hub):
    hub.report.write_text(signed(body(), key="0" * 32))
    refused(hub.ask().json(), "report_refused")
    good = json.loads(signed(body()))
    hub.report.write_text(json.dumps({**good, "report": good["report"].replace("40", "90")}))
    assert hub.why() == "report_refused"
    hub.report.write_text(json.dumps({"report": good["report"]}))
    assert hub.why() == "report_refused"
    hub.report.write_text(json.dumps(good))
    assert hub.ask().json()["available"] is True
    hub.app.state.identity.screen.launch_generation = "b" * 32          # the next person's session
    assert hub.why() == "report_refused"


def test_nothing_is_told_without_a_live_unlocked_seat(hub, monkeypatch):
    hub.report.write_text(signed(body()))
    screen = hub.app.state.identity.screen
    monkeypatch.setattr(screen, "launch_generation", None)
    refused(hub.ask().json(), "no_session")
    monkeypatch.setattr(screen, "launch_generation", GENERATION)
    assert hub.ask().json()["available"] is True
    with monkeypatch.context() as m:                                    # it ends while the file is being read
        answers = iter([GENERATION, None])
        m.setattr(screen, "desktop_launch_generation", lambda expected_session=None: next(answers))
        assert hub.why() == "no_session"
    assert hub.lan.post("/v1/auth/screen/lock", headers=OWNER).status_code == 200
    assert hub.why() == "no_session"


def test_old_future_and_late_reports(hub):
    hub.report.write_text(signed(body(NOW - sound.MAX_AGE_MS)))
    assert hub.ask().json()["available"] is True
    hub.now["ms"] += 1
    refused(hub.ask().json(), "stale")
    hub.report.write_text(signed(body(hub.now["ms"] + 1)))
    assert hub.why() == "stale"
    hub.report.write_text(signed(body(NOW)))
    assert hub.ask().json()["available"] is True
    hub.report.write_text(signed(body(NOW - 1, level=90)))              # an older one put back
    refused(hub.ask().json(), "out_of_order")
    hub.report.write_text(signed(body(NOW, level=90)))                  # the same moment, other contents
    assert hub.why() == "out_of_order"
    hub.report.write_text(signed(body(NOW + 1, level=50)))
    assert hub.ask().json()["level"] == 50


@pytest.mark.parametrize("state", ["no_output", "unconfirmed", "no_server", "unreadable"])
def test_unplugged_virtual_and_silent_say_why_and_recover(hub, state):
    hub.report.write_text(signed(body(state=state, kind=None, level=None, muted=None)))
    refused(hub.ask().json(), state)
    hub.now["ms"] += 1
    hub.report.write_text(signed(body(NOW + 1, kind="headphones", level=None, muted=True)))
    assert hub.ask().json() == {"available": True, "reason": None, "kind": "headphones", "level": None, "muted": True}


@pytest.mark.parametrize("change", [
    {"version": 2}, {"version": True}, {"boot_ms": "1"}, {"boot_ms": True}, {"boot_ms": -1}, {"kind": "Zeus's headset"}, {"kind": None}, {"level": 1000},
    {"level": -1}, {"level": 40.5}, {"level": "40"}, {"muted": None}, {"muted": 1}, {"state": "fine"}, {"microphone": "on"},
    {"state": "no_output"}, {"state": "other_machine", "kind": None, "level": None, "muted": None}])
def test_a_signed_report_that_does_not_fit_is_refused(hub, change):
    hub.report.write_text(signed(body(**change)))
    refused(hub.ask().json(), "report_refused")


@pytest.mark.parametrize("text", ["", "{", "[]", "null", '{"report": 1, "mac": 2}', "é", "[" * 3000])
def test_a_file_that_is_not_a_report_never_breaks_the_route(hub, text):
    hub.report.write_text(text)
    r = hub.ask()
    assert r.status_code == 200 and r.json()["reason"] in ("no_report", "report_refused")
