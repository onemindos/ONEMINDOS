# SPDX-License-Identifier: Apache-2.0
"""I17: GET and PUT /v1/system/display, the owner's screen settings, and the files the screen session reads.

The monitor file is `wlr-randr --json` in the shape wlr-randr 0.4 prints (name, make, model, serial, modes with width,
height, refresh, preferred, current, transform). It is written here by the test; the session writes it on the box."""

import json
from dataclasses import replace

import pytest

from conftest import ADULT, AGENT, GUEST, OWNER, make_client
from onemind_core import display
from onemind_core.display import DisplayChange, DisplaySettings, OutputSetting
from onemind_core.identity.scopes import required_scopes

PANEL = [{"name": "eDP-1", "description": "Dell Inc. 0x4A2D (eDP-1)", "make": "Dell Inc.", "model": "0x4A2D", "serial": "", "enabled": True,
          "transform": "normal", "modes": [{"width": 1920, "height": 1080, "refresh": 60.001, "preferred": True, "current": True},
                                            {"width": 1280, "height": 720, "refresh": 60.0, "preferred": False, "current": False}]},
         {"name": "HDMI-A-1", "make": "LG Electronics", "model": "LG ULTRAWIDE", "serial": "406NTAB12345", "enabled": True,
          "transform": "90", "modes": [{"width": 2560, "height": 1080, "refresh": 74.991, "preferred": True, "current": True}]}]
DELL = "Dell Inc. 0x4A2D"
LG = "LG Electronics LG ULTRAWIDE 406NTAB12345"


def client(settings, clock, folder, outputs):
    sections = {**settings.sections, "display": DisplaySettings(dir=folder, outputs_file=outputs)}
    return make_client(replace(settings, sections=sections), clock)


@pytest.fixture
def box(settings, clock, tmp_path):
    (tmp_path / "outputs.json").write_text(json.dumps(PANEL))
    return client(settings, clock, tmp_path / "display", tmp_path / "outputs.json"), tmp_path


def put(c, **body):
    return c.put("/v1/system/display", json={"blank_after_minutes": 0, **body}, headers=OWNER)


def test_defaults_and_the_connected_monitors_with_their_modes(box):
    c, _ = box
    r = c.get("/v1/system/display", headers=OWNER)
    assert r.status_code == 200
    body = r.json()
    assert (body["blank_after_minutes"], body["brightness_percent"], body["outputs"], body["monitors_known"]) == (0, None, [], True)
    assert [(m["id"], m["connector"], m["rotation"]) for m in body["monitors"]] == [(DELL, "eDP-1", "normal"), (LG, "HDMI-A-1", "90")]
    assert [m["mode"] for m in body["monitors"][0]["modes"]] == ["1920x1080@60.001Hz", "1280x720@60Hz"]


def test_saving_writes_the_three_files_the_session_reads(box):
    c, tmp = box
    r = put(c, blank_after_minutes=15, brightness_percent=60,
            outputs=[{"output": DELL, "mode": "1280x720", "rotation": "180"}, {"output": LG, "rotation": "90"}])
    assert r.status_code == 200, r.text
    d = tmp / "display"
    assert (d / "swayidle.conf").read_text().splitlines()[-1] == """timeout 900 'wlopm --off "*"' resume 'wlopm --on "*"'"""
    assert (d / "brightness").read_text() == "60\n"
    kanshi = (d / "kanshi.conf").read_text()
    assert kanshi.index("profile onemind-all") < kanshi.index("profile onemind-0")
    assert f'    output "{DELL}" enable mode 1280x720 transform 180\n' in kanshi
    assert f'    output "{LG}" enable transform 90\n' in kanshi
    assert json.loads((d / "settings.json").read_text())["blank_after_minutes"] == 15
    assert c.get("/v1/system/display", headers=OWNER).json()["outputs"][0]["output"] == DELL
    assert not list(d.glob(".*.tmp"))


def test_never_blank_and_no_brightness_leave_the_session_nothing_to_run(box):
    c, tmp = box
    assert put(c, lock_after_minutes=0).status_code == 200  # never lock either (worklist 60 locks by default)
    d = tmp / "display"
    assert "timeout" not in (d / "swayidle.conf").read_text()
    assert "profile" not in (d / "kanshi.conf").read_text()
    assert (d / "brightness").read_text().strip() == ""


@pytest.mark.parametrize("bad", [
    {"blank_after_minutes": -1}, {"blank_after_minutes": 721}, {"brightness_percent": 0}, {"brightness_percent": 101},
    {"outputs": [{"output": 'x"; exec rm', "rotation": "normal"}]}, {"outputs": [{"output": DELL, "mode": "big"}]},
    {"outputs": [{"output": DELL, "rotation": "45"}]}, {"outputs": [{"output": DELL, "extra": 1}]}, {"outputs": [{"output": f"m{i}"} for i in range(9)]},
    {"blank_after_minutes": "5"}, {"blank_after_minutes": True},
    {"main_screen": 'x"; exec rm'}, {"main_screen": ""}, {"main_screen": "x" * 121}, {"main_screen": 1},
])
def test_bad_values_are_refused_and_change_nothing(box, bad):
    c, tmp = box
    assert c.put("/v1/system/display", json={"blank_after_minutes": 0, **bad}, headers=OWNER).status_code == 422
    assert not (tmp / "display").exists()


def test_a_mode_the_monitor_does_not_list_is_refused_in_words(box):
    c, tmp = box
    r = put(c, outputs=[{"output": DELL, "mode": "3840x2160"}])
    assert r.status_code == 422 and r.json()["reason"] == "invalid_display" and "no mode 3840x2160" in r.json()["message"]
    assert "is not connected" in put(c, outputs=[{"output": "Acme Unplugged 1", "mode": "1280x720"}]).json()["message"]
    assert "listed twice" in put(c, outputs=[{"output": DELL}, {"output": DELL}]).json()["message"]
    assert not (tmp / "display").exists()


def test_without_a_session_modes_cannot_be_checked_but_rotation_still_saves(box):
    c, tmp = box
    (tmp / "outputs.json").unlink()
    assert c.get("/v1/system/display", headers=OWNER).json()["monitors_known"] is False
    assert put(c, outputs=[{"output": DELL, "mode": "1280x720"}]).status_code == 422
    assert put(c, outputs=[{"output": DELL, "rotation": "270"}]).status_code == 200


def test_only_the_owner_may_read_or_change_it(box):
    c, tmp = box
    for h in (ADULT, GUEST, AGENT):
        assert c.get("/v1/system/display", headers=h).status_code == 403
        assert c.put("/v1/system/display", json={"blank_after_minutes": 5}, headers=h).status_code == 403
    assert c.put("/v1/system/display", json={"blank_after_minutes": 5}).status_code == 401
    assert not (tmp / "display").exists()
    assert required_scopes("PUT", "/v1/system/display") == ("users:admin",)


def test_an_unwritable_folder_is_unavailable_not_a_crash(settings, clock, tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    r = put(client(settings, clock, blocker / "display", tmp_path / "none.json"))
    assert r.status_code == 503 and r.json()["error"] == "unavailable"


def test_the_audit_names_what_changed_without_the_monitor_names(box, settings):
    c, _ = box
    put(c, blank_after_minutes=5, outputs=[{"output": LG}])
    events = [json.loads(line) for line in settings.audit_path.read_text().splitlines()]
    row = next(e for e in events if e["event"] == "display.set")
    assert row["data"] == {"blank_after_minutes": 5, "brightness_percent": None, "monitors": 1, "main_screen": "automatic"}
    put(c, main_screen=LG)
    row = [e for e in (json.loads(line) for line in settings.audit_path.read_text().splitlines()) if e["event"] == "display.set"][-1]
    assert row["data"]["main_screen"] == "chosen" and LG not in json.dumps(row)    # never the monitor's name or serial


def test_a_hostile_monitor_file_never_reaches_a_config(tmp_path):
    f = tmp_path / "o.json"
    f.write_text(json.dumps([{"name": "eDP-1", "make": 'Evil"\n}\nprofile x {', "model": "M", "serial": "1", "modes": [{"width": True, "height": 1}, "x", {"width": 800, "height": 600}]}, "junk", {"name": "../x"}]))
    mons = display.monitors(f)
    assert [m.id for m in mons] == ["Evilprofile x M 1"]      # quotes, braces and newlines are dropped, not escaped
    assert all(x.mode == "800x600" for m in mons for x in m.modes)
    f.write_text("{not json")
    assert display.monitors(f) is None


def test_configs_for_a_single_monitor_have_one_profile():
    text = display.kanshi_conf(DisplayChange(blank_after_minutes=0, outputs=[OutputSetting(output=DELL, rotation="90")]))
    assert text.count("profile ") == 1 and "onemind-all" not in text


def test_the_screen_locks_by_default_and_the_owner_can_change_or_turn_it_off(box):
    """Worklist 60: a screen left signed in locks after 10 minutes unless the owner says otherwise."""
    c, tmp = box
    assert c.get("/v1/system/display", headers=OWNER).json()["lock_after_minutes"] == 10
    assert put(c).status_code == 200
    conf = (tmp / "display" / "swayidle.conf").read_text()
    assert "timeout 600 '/usr/lib/onemind/onemind-display lock'\n" in conf
    assert put(c, lock_after_minutes=3, blank_after_minutes=15).status_code == 200
    lines = (tmp / "display" / "swayidle.conf").read_text().splitlines()
    assert "timeout 180 '/usr/lib/onemind/onemind-display lock'" in lines and lines[-1].startswith("timeout 900 'wlopm")
    assert c.get("/v1/system/display", headers=OWNER).json()["lock_after_minutes"] == 3
    assert put(c, lock_after_minutes=0).status_code == 200
    assert "onemind-display lock" not in (tmp / "display" / "swayidle.conf").read_text()
    assert put(c, lock_after_minutes=721).status_code == 422


# Issue #2347: the dashboard always opens on one main screen; the owner may pick it. The session decides by the rule
# (os/rootfs/layers/onemind/usr/lib/onemind/onemind_display.py) and reports the main screen now in main.json.

def main_box(settings, clock, tmp_path, now=None):
    (tmp_path / "outputs.json").write_text(json.dumps(PANEL))
    if now is not None:
        (tmp_path / "main.json").write_text(now)
    sections = {**settings.sections, "display": DisplaySettings(dir=tmp_path / "display", outputs_file=tmp_path / "outputs.json",
                                                                main_file=tmp_path / "main.json")}
    return make_client(replace(settings, sections=sections), clock)


def test_the_main_screen_is_automatic_until_the_owner_picks_one(settings, clock, tmp_path):
    c = main_box(settings, clock, tmp_path, json.dumps({"connector": "eDP-1", "id": DELL, "lid_closed": False}))
    body = c.get("/v1/system/display", headers=OWNER).json()
    assert (body["main_screen"], body["main_now"]) == (None, "eDP-1")
    assert put(c).status_code == 200
    assert (tmp_path / "display" / "main-screen").read_text() == "\n"          # empty: the session decides by the rule
    r = put(c, main_screen=LG)
    assert r.status_code == 200, r.text
    assert (tmp_path / "display" / "main-screen").read_text() == LG + "\n"
    assert json.loads((tmp_path / "display" / "settings.json").read_text())["main_screen"] == LG
    assert c.get("/v1/system/display", headers=OWNER).json()["main_screen"] == LG
    assert put(c, main_screen="HDMI-A-1").status_code == 200                    # by connector, as the CLI may say it
    assert put(c, main_screen=None).status_code == 200
    assert (tmp_path / "display" / "main-screen").read_text() == "\n"


def test_only_a_connected_monitor_can_become_the_main_screen(settings, clock, tmp_path):
    c = main_box(settings, clock, tmp_path)
    r = put(c, main_screen="Acme Unplugged 1")
    assert r.status_code == 422 and r.json()["reason"] == "invalid_display"
    assert "is not connected, so it cannot be the main screen" in r.json()["message"]
    assert not (tmp_path / "display").exists()
    # The saved choice stays while its monitor is unplugged: the other settings still save, and it comes back with it.
    assert put(c, main_screen=LG).status_code == 200
    (tmp_path / "outputs.json").write_text(json.dumps(PANEL[:1]))
    assert put(c, main_screen=LG, blank_after_minutes=5).status_code == 200
    assert (tmp_path / "display" / "main-screen").read_text() == LG + "\n"
    assert put(c, main_screen="HDMI-A-1").status_code == 422                     # a new pick must be connected now
    # Without the session's monitor list a new pick cannot be checked; the saved one still saves.
    (tmp_path / "outputs.json").unlink()
    assert "has not reported its monitors" in put(c, main_screen=DELL).json()["message"]
    assert put(c, main_screen=LG).status_code == 200


def test_twin_monitors_without_serials_are_told_apart_by_their_connectors(settings, clock, tmp_path):
    # Two monitors of one model and no serial (QEMU's two heads, two office screens) report the same make and model:
    # each is listed by its connector, so the owner's pick names one screen, not whichever comes first.
    twin = {"make": "Red Hat, Inc.", "model": "QEMU Monitor", "serial": "", "enabled": True, "modes": []}
    c = main_box(settings, clock, tmp_path)
    (tmp_path / "outputs.json").write_text(json.dumps([PANEL[0], {"name": "Virtual-1", **twin}, {"name": "Virtual-2", **twin}]))
    body = c.get("/v1/system/display", headers=OWNER).json()
    assert [(m["id"], m["connector"]) for m in body["monitors"]] == [(DELL, "eDP-1"), ("Virtual-1", "Virtual-1"), ("Virtual-2", "Virtual-2")]
    assert put(c, main_screen="Virtual-2").status_code == 200
    assert (tmp_path / "display" / "main-screen").read_text() == "Virtual-2\n"


def test_the_main_screen_now_comes_only_from_a_sane_session_file(tmp_path):
    f = tmp_path / "main.json"
    assert display.main_now(f) is None
    for text, want in ((json.dumps({"connector": "HDMI-A-1"}), "HDMI-A-1"), (json.dumps({"connector": "../etc"}), None),
                       (json.dumps({"connector": 1}), None), (json.dumps(["HDMI-A-1"]), None), ("{", None),
                       (json.dumps({"connector": "DP-1", "pad": "x" * 5000}), None)):
        f.write_text(text)
        assert display.main_now(f) == want, text
