# SPDX-License-Identifier: Apache-2.0
"""WO-71: POST /v1/system/screen-keys, the gateway's word on a press of a brightness key at the box's own screen.

Only OneMind's program on that screen gets an answer; the gateway checks the key and the level, writes one audit line for
one hold of a key and changes nothing."""

import json
from dataclasses import replace
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from conftest import AGENT, OWNER
from onemind_core import screenpeer
from onemind_core.app import create_app
from onemind_core.display import DisplaySettings

URL = "/v1/system/screen-keys"
SCREEN_UID = 965
SCREEN = ("127.0.0.1", 41000)
GATEWAY = "http://127.0.0.1:8080"
PRESS = {"key": "brighter", "level": 55}
BAD = [{"key": "louder", "level": 50}, {"key": "", "level": 50}, {"level": 50}, {"key": "brighter"},
       {"key": "brighter", "level": 4}, {"key": "brighter", "level": 101}, {"key": "brighter", "level": "50"},
       {"key": "brighter", "level": True}, {"key": "brighter", "level": 50.5}, {"key": "brighter", "level": None},
       {**PRESS, "command": "x"}, [], "brighter"]


@pytest.fixture
def screen(settings, clock, executor, tmp_path, monkeypatch):
    """A gateway whose loopback caller is the box screen's account, unless a test says otherwise."""
    folder = tmp_path / "display"
    folder.mkdir()
    (folder / "brightness").write_text("70\n")
    sections = {**settings.sections, "display": DisplaySettings(dir=folder, outputs_file=tmp_path / "outputs.json")}
    uid = {"value": SCREEN_UID}
    monkeypatch.setattr(screenpeer, "screen_uid", lambda: SCREEN_UID)
    monkeypatch.setattr(screenpeer, "peer_uid", lambda client, server: uid["value"])
    app = create_app(replace(settings, sections=sections), clock=clock, executor=executor)
    with TestClient(app, client=SCREEN, base_url=GATEWAY) as c:
        yield c, uid, folder


def lines(c):
    path = c.app.state.gateway.audit.path
    found = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    return [e["data"] for e in found if e["event"] == "display.key"]


def state(folder):
    return {p.name: (p.read_bytes(), p.stat().st_mtime_ns, p.stat().st_ino) for p in folder.rglob("*")}


def test_the_box_screen_gets_a_yes_and_nothing_on_disk_changes(screen):
    c, _, folder = screen
    before = state(folder)
    for key, level in (("brighter", 100), ("dimmer", 5)):
        r = c.post(URL, json={"key": key, "level": level})
        assert (r.status_code, r.json()) == (200, {"allowed": True})
    assert state(folder) == before and before
    assert lines(c) == [{"key": "brighter", "level": 100, "from": "box screen"},
                        {"key": "dimmer", "level": 5, "from": "box screen"}]


def test_another_word_or_level_is_refused_and_not_logged(screen):
    c, _, folder = screen
    before = state(folder)
    for body in BAD:
        assert c.post(URL, json=body).status_code == 422, body
    assert c.post(URL, content=b"{", headers={"Content-Type": "application/json"}).status_code == 422
    assert lines(c) == [] and state(folder) == before


def test_a_held_key_is_one_line_and_two_presses_are_two(screen, clock):
    c, _, _ = screen

    def press(key="brighter", after=0.0):
        clock.now += timedelta(seconds=after)
        assert c.post(URL, json={"key": key, "level": 50}).status_code == 200
        return len(lines(c))
    assert press() == 1
    assert [press(after=0.04) for _ in range(100)] == [1] * 100       # held for four seconds: still the same hold
    assert press(after=2.0) == 1                                      # within two seconds of the last one
    assert press(after=2.01) == 2                                     # a separate press
    assert press("dimmer", after=0.1) == 3                            # the other key is another hold
    assert press("dimmer", after=0.1) == 3
    assert press("dimmer", after=-3600) == 4                          # the box's clock was set back: never silent


def test_a_log_that_cannot_be_written_is_a_no_until_it_can(screen, monkeypatch):
    c, _, _ = screen
    audit = c.app.state.gateway.audit

    def full(*_args, **_kw):
        raise OSError(28, "No space left on device")
    with TestClient(c.app, client=SCREEN, base_url=GATEWAY, raise_server_exceptions=False) as box:
        with monkeypatch.context() as m:
            m.setattr(audit, "append", full)
            assert [box.post(URL, json=PRESS).status_code for _ in range(3)] == [500] * 3   # a repeat is no way past it
        assert box.post(URL, json=PRESS).status_code == 200                # the same hold, now logged
        assert box.post(URL, json=PRESS).status_code == 200
    assert lines(c) == [{"key": "brighter", "level": 55, "from": "box screen"}]


def refused(c, **kw):
    """The same 404 for a press that fits and for one that does not."""
    answers = [c.post(URL, json=PRESS, **kw), c.post(URL, json={"key": "louder", "level": 0}, **kw),
               c.post(URL, content=b"{", headers={**kw.pop("headers", {}), "Content-Type": "application/json"}, **kw)]
    assert [a.status_code for a in answers] == [404] * 3
    assert len({a.text for a in answers}) == 1 and "level" not in answers[0].text


def test_everyone_else_gets_the_same_404(screen, monkeypatch):
    c, uid, folder = screen
    before = state(folder)
    with TestClient(c.app, client=("192.0.2.7", 50000), base_url="http://192.0.2.1:8080") as lan:
        refused(lan)
        for token in (OWNER, AGENT):
            refused(lan, headers={"Authorization": f"Bearer {token}"})    # a token opens nothing here
    for header in ("X-Forwarded-For", "Forwarded", "X-Forwarded-Host", "X-Real-IP"):
        refused(c, headers={header: "192.0.2.7"})
    with TestClient(c.app, client=SCREEN, base_url="https://box.local") as named:
        refused(named)
    # A web page in the box's own browser, which runs as the same account.
    refused(c, headers={"Origin": "https://elsewhere.example"})
    refused(c, headers={"Sec-Fetch-Site": "same-origin"})
    refused(c, headers={"Host": "rebound.example:8080"})
    for other in (0, 1000, None):                                         # another account on the box, or none found
        uid["value"] = other
        refused(c)
        refused(c, headers={"Authorization": f"Bearer {OWNER}"})
    uid["value"] = SCREEN_UID
    monkeypatch.setattr(screenpeer, "screen_uid", lambda: None)           # an install without a screen
    refused(c)
    assert lines(c) == [] and state(folder) == before
