# SPDX-License-Identifier: Apache-2.0
"""WO-75: the box's own screen asks what this box has, and opens the box's browser, terminal or files.

Each condition is tried by itself: everything else about the request is right, and one thing is wrong."""
from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import replace
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from conftest import ADULT, OWNER
from onemind_core import screenpeer, screenprograms
from onemind_core.app import create_app
from onemind_core.display import DisplaySettings
from onemind_core.hostnet import NetGateway, NetInterface, NetworkView
from onemind_core.identity.models import SessionRow, UserRow
from onemind_core.routers import screen_programs
from onemind_core.screenprograms import Programs, battery, network_word
from test_identity import LOCAL_PEER, audit_events, csrf, id_settings
from test_node_capabilities import profile
from test_nodes_catalog import heartbeat
from test_screen_lock import owner_with_totp, sign_in

ASK, OPEN = "/v1/instance/screen", "/v1/instance/screen/open"
AT_BOX = ("127.0.0.1", 41000)
URL = "http://localhost:8080"          # what the page is called in the browser
GATEWAY = "http://127.0.0.1:8080"      # the end of the connection
SCREEN_UID = os.getuid()  # the account that owns the session's files in these tests
NODE = "3f9c2a1b7d4e"
GENERATION = "a" * 32


class Session(threading.Thread):
    """Stands in for `onemind-desktop program-request`: answers what the gateway wrote. test/unit runs the real one."""

    def __init__(self, display, folder, says="opened"):
        super().__init__(daemon=True)
        self.file, self.answer, self.says = display / "program-request", folder / "program-answer", says
        self.lines: list[str] = []
        self.stop = threading.Event()

    def run(self):
        while not self.stop.wait(0.01):
            try:
                line = self.file.read_text()
            except OSError:
                continue
            if line not in self.lines:
                self.lines.append(line)
                if self.says:
                    self.answer.write_text(f"{line.split()[2]} {self.says}\n")


@pytest.fixture
def box(settings, clock, executor, tmp_path, monkeypatch):
    display, folder = tmp_path / "display", tmp_path / "session"
    folder.mkdir()
    (folder / "programs").write_text("browser\nterminal\nfiles\n")
    s = id_settings(settings)
    s = replace(s, node_id=NODE, sections={**s.sections, "display": DisplaySettings(
        dir=display, outputs_file=tmp_path / "outputs.json", session_dir=folder)})
    monkeypatch.setattr(screenpeer, "screen_uid", lambda: SCREEN_UID)
    uid = {"value": SCREEN_UID}
    monkeypatch.setattr(screenpeer, "peer_uid", lambda client, server: uid["value"])
    view = {"now": NetworkView(available=False)}
    monkeypatch.setattr(screen_programs, "read_view", lambda client: view["now"])
    app = create_app(s, clock=clock, executor=executor)
    session = Session(display, folder)
    session.start()
    with TestClient(app, client=LOCAL_PEER) as lan:
        app.state.test_clock = clock
        yield SimpleNamespace(settings=s, app=app, lan=lan, uid=uid, view=view, display=display, folder=folder, session=session,
                              clock=clock, page=lambda who=None: page(app, who))
    session.stop.set()
    session.join()


def page(app, who: TestClient | None = None, peer=AT_BOX) -> TestClient:
    """OneMind's page on the box's screen, with the cookies of `who`."""
    cookies = {"Cookie": "; ".join(f"{c.name}={c.value}" for c in who.cookies.jar)} if who else {}
    c = TestClient(app, client=peer, base_url=GATEWAY, headers={"Host": "localhost:8080", **cookies})
    c.proof = csrf(who) if who else {}
    return c


def signed_in(box, role="owner") -> TestClient:
    """The person at the box's screen, signed in there. `role` changes who they are after the sign-in."""
    if not box.app.state.identity.repo.count(UserRow):
        owner_with_totp(box.app, box.lan)
    c = page(box.app, sign_in(box.app, AT_BOX))
    svc = box.app.state.identity
    repo = svc.repo
    mine = repo.one(select(SessionRow).where(SessionRow.screen.is_(True)))
    svc.screen.seat_session = mine.id
    svc.screen.launch_generation = GENERATION
    if role != "owner":
        repo.update(UserRow, [UserRow.id == mine.user_id], {"role": role})
    return c


def press(c: TestClient, program="browser", **headers):
    return c.post(OPEN, json={"program": program}, headers={**c.proof, **headers})


def audit(box, event: str) -> list[dict]:
    return [e for e in audit_events(box.settings) if e["event"] == event]


# ---- who gets an answer: the box's own screen, and OneMind's own page there --------------------------------------

def nobody_else(box, monkeypatch, case: str, who=None) -> TestClient:
    """The same request (`who`'s cookies and proof), wrong in one way."""
    c = page(box.app, who, LOCAL_PEER if case == "the network" else AT_BOX)
    if case == "the network":
        pass
    elif case == "a proxy":
        c.headers["X-Forwarded-For"] = "203.0.113.9"
    elif case == "another local account":
        box.uid["value"] = SCREEN_UID + 1
    elif case == "no socket row":
        box.uid["value"] = None
    elif case == "no screen account":
        monkeypatch.setattr(screenpeer, "screen_uid", lambda: None)
    elif case == "another web page":
        c.headers["Sec-Fetch-Site"] = "cross-site"
    elif case == "a page on another port of this box":
        c.headers["Sec-Fetch-Site"] = "same-site"
    elif case == "a foreign Origin":
        c.headers["Origin"] = "https://example.org"
    elif case == "an Origin on another port":
        c.headers["Origin"] = "http://localhost:3000"
    elif case == "an opaque Origin":
        c.headers["Origin"] = "null"
    elif case == "a name pointed at this box":
        c.headers["Host"] = "rebound.example:8080"
    else:
        raise AssertionError(case)
    return c


ELSEWHERE = ["the network", "a proxy", "another local account", "no socket row", "no screen account", "another web page",
             "a page on another port of this box", "a foreign Origin", "an Origin on another port", "an opaque Origin",
             "a name pointed at this box"]


@pytest.mark.parametrize("case", ELSEWHERE)
def test_everyone_but_onemind_at_the_box_gets_a_404(box, monkeypatch, case):
    assert box.page().get(ASK).status_code == 200
    r = nobody_else(box, monkeypatch, case).get(ASK)
    assert r.status_code == 404 and r.json() == {"error": "not_found", "message": "not found"}
    assert box.lan.get(ASK, headers=OWNER).status_code == 404  # an owner's token changes nothing


@pytest.mark.parametrize("case", ELSEWHERE)
def test_opening_is_refused_to_everyone_but_onemind_at_the_box(box, monkeypatch, case):
    owner_with_totp(box.app, box.lan)
    r = press(nobody_else(box, monkeypatch, case, sign_in(box.app, AT_BOX)))
    assert r.status_code == 404, r.text
    assert box.session.lines == [] and not (box.display / "program-request").exists()


@pytest.mark.parametrize("body", [b"{", b"[]", b'{"program": "shell"}', b""])
def test_a_body_that_does_not_fit_tells_nobody_elsewhere_anything(box, body):
    c = signed_in(box)
    away = page(box.app, box.lan, LOCAL_PEER)  # an owner, signed in from the home network
    r = away.post(OPEN, content=body, headers={"Content-Type": "application/json", **away.proof})
    assert r.status_code == 404 and r.json() == {"error": "not_found", "message": "not found"}
    assert c.post(OPEN, content=body, headers={"Content-Type": "application/json", **c.proof}).status_code == 422


def test_the_pages_own_requests_are_answered(box):
    c = signed_in(box)
    for headers in ({}, {"Sec-Fetch-Site": "same-origin", "Origin": URL}, {"Sec-Fetch-Site": "same-origin"}):
        assert c.get(ASK, headers=headers).status_code == 200
        assert press(c, **headers).status_code == 200


# ---- what the answer says -----------------------------------------------------------------------------------------

def test_the_answer_names_programs_battery_and_one_word_for_the_network(box):
    box.view["now"] = NetworkView(available=True, gateways=[NetGateway(interface="wlp1s0", via="192.0.2.1", family="ipv4")],
                                  interfaces=[port("wlp1s0", "wifi", ["192.0.2.7/24"])])
    power = {"source": "battery", "battery_pct": 14, "undervoltage": None}
    assert box.app.state.registry.ingest(f"onemind.node.{NODE}.status", heartbeat(NODE, capabilities={**profile("x86efi"), "power": power}))
    r = box.page().get(ASK)
    assert r.json() == {"programs": ["browser", "terminal", "files"], "network": "wifi",
                        "battery": {"percent": 14, "charging": False}}
    assert r.headers["cache-control"] == "no-store"


def test_nothing_known_is_said_as_nothing(box):
    (box.folder / "programs").unlink()
    assert box.page().get(ASK).json() == {"programs": [], "battery": None, "network": None}


def port(name, kind="ethernet", addresses=(), state="up") -> NetInterface:
    return NetInterface(name=name, kind=kind, state=state, mtu=1500, addresses=list(addresses))


@pytest.mark.parametrize(("interfaces", "routed", "word"), [
    ([port("eno1", addresses=["192.0.2.5/24"]), port("wlp1s0", "wifi", ["192.0.2.7/24"])], ["wlp1s0", "eno1"], "wired"),
    ([port("eno1", state="down"), port("wlp1s0", "wifi", ["192.0.2.7/24"])], ["wlp1s0"], "wifi"),
    ([port("eno1", addresses=["169.254.3.4/16", "fe80::1/64"]), port("wlp1s0", "wifi", ["192.0.2.7/24"])], ["wlp1s0"], "wifi"),
    ([port("eno1"), port("br0", "bridge", ["192.0.2.5/24"])], ["br0"], "wired"),                 # the cable is in a bridge
    ([port("eno1", addresses=["192.0.2.5/24"])], [], "wired"),                                    # home network, no internet
    ([port("eno1", state="down"), port("wlp1s0", "wifi", state="down")], [], "offline"),
    ([port("eno1"), port("cni0", "bridge", ["192.0.2.193/28"]), port("lo", "loopback", ["127.0.0.1/8"], "unknown")], [], "offline"),
])
def test_the_network_in_one_word(interfaces, routed, word):
    gateways = [NetGateway(interface=n, via="192.0.2.1", family="ipv4") for n in routed]
    assert network_word(NetworkView(available=True, interfaces=interfaces, gateways=gateways)) == word


def test_a_battery_is_shown_only_from_a_fresh_and_whole_report():
    node = {"status": "online", "capabilities": {"power": {"source": "mains", "battery_pct": 80}}}
    assert battery(node) == (80, True)
    assert battery({**node, "status": "stale"}) is None
    for power in ({"source": "mains", "battery_pct": None}, {"source": None, "battery_pct": 80}, {}, None):
        assert battery({**node, "capabilities": {"power": power}}) is None
    assert battery({"status": "online"}) is None and battery(None) is None


@pytest.mark.parametrize("bad", ["another account", "a link", "too long", "not text", "unknown words"])
def test_what_the_session_says_is_read_as_a_strangers_text(tmp_path, monkeypatch, bad):
    monkeypatch.setattr(screenpeer, "screen_uid", lambda: SCREEN_UID + (bad == "another account"))
    said = tmp_path / "programs"
    said.write_bytes({"too long": b"browser " * 100, "not text": b"browser \xff\n"}.get(bad, b"browser\n"))
    if bad == "a link":
        said.rename(tmp_path / "real")
        said.symlink_to(tmp_path / "real")
    if bad == "unknown words":
        said.write_text("browser; shell ../files TERMINAL\n")
    assert Programs(tmp_path, tmp_path, time.time).offered() == []


# ---- opening ------------------------------------------------------------------------------------------------------

def test_an_owner_opens_each_program_and_the_audit_log_names_them(box):
    c = signed_in(box)
    for name in ("browser", "terminal", "files"):
        r = press(c, name)
        assert r.status_code == 200 and r.json() == {"program": name, "came_forward": False}, r.text
        box.clock.advance(1)
    parts = [line.rstrip("\n").split("\t") for line in box.session.lines]
    assert [p[0] for p in parts] == ["browser", "terminal", "files"]
    assert len({p[2] for p in parts}) == 3 and all(p[2].isdigit() for p in parts)
    assert {p[3] for p in parts} == {GENERATION}
    assert (box.display / "program-request").stat().st_mode & 0o777 == 0o644  # the session is another account
    opened = audit(box, "screen.program_open")
    assert sorted(e["data"]["program"] for e in opened) == ["browser", "files", "terminal"]
    assert all(e["principal"]["kind"] == "person" and e["principal"]["role"] == "owner" for e in opened)


def test_a_program_that_was_open_came_forward(box):
    box.session.says = "front"
    assert press(signed_in(box)).json() == {"program": "browser", "came_forward": True}


@pytest.mark.parametrize("peer", [AT_BOX, LOCAL_PEER])
def test_opening_needs_a_session(box, peer):
    r = page(box.app, peer=peer).post(OPEN, json={"program": "browser"})
    assert r.status_code == 401 and box.session.lines == []


@pytest.mark.parametrize("who", [OWNER, ADULT])
def test_a_token_is_not_a_session_on_this_screen(box, who):
    r = box.page().post(OPEN, json={"program": "browser"}, headers=who)
    assert r.status_code == 403 and r.json()["reason"] == "not_signed_in_here" and box.session.lines == []
    assert audit(box, "authz.denied")


def test_a_session_from_elsewhere_does_not_count_at_the_screen(box):
    owner_with_totp(box.app, box.lan)
    r = press(box.page(box.lan))
    assert r.status_code == 403 and r.json()["reason"] == "not_signed_in_here" and box.session.lines == []


def test_the_page_must_send_its_own_proof(box):
    r = signed_in(box).post(OPEN, json={"program": "browser"})
    assert r.status_code == 403 and r.json()["reason"] == "csrf" and box.session.lines == []


def test_own_screen_fallback_is_distinct_from_role_denial_and_stale_gestures(box, monkeypatch):
    member = signed_in(box, "adult")
    screen = box.app.state.identity.screen
    monkeypatch.setattr(screen, "seat_session", None)
    monkeypatch.setattr(screen, "desktop_fallback_pending", lambda: True, raising=False)
    assert press(member, "terminal").json()["reason"] == "owner_only"
    assert press(member, "browser").json()["reason"] == "native_unlock_required"
    assert box.session.lines == []
    direct = member.get(ASK)
    assert "recovery_gesture" not in direct.json()
    gesture = box.folder / "program-recovery-gesture"
    stale = int(box.clock().timestamp() - 31) * 1_000_000_000
    gesture.write_text(f"person {stale}\n")
    assert "recovery_gesture" not in member.get(ASK).json()
    box.clock.advance(2)
    current = int(box.clock().timestamp()) * 1_000_000_000
    gesture.write_text(f"person {current}\n")
    assert member.get(ASK).json()["recovery_gesture"] == str(current)
    assert member.get(ASK, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 404
    assert box.lan.get(ASK).status_code == 404
    monkeypatch.setattr(screen, "seat_session", "tracked")
    assert "recovery_gesture" not in member.get(ASK).json()
    monkeypatch.setattr(screen, "seat_session", None)
    monkeypatch.setattr(screen, "desktop_fallback_pending", lambda: False)
    assert "recovery_gesture" not in member.get(ASK).json()
    assert box.session.lines == []


def test_an_untracked_browser_cookie_cannot_borrow_the_native_seat(box):
    tracked = signed_in(box)
    current = box.app.state.identity.screen
    old = current.seat_session
    ordinary = page(box.app, sign_in(box.app, AT_BOX))
    assert press(ordinary).json()["reason"] == "not_signed_in_here"
    current.svc.repo.update(SessionRow, [SessionRow.id == old], {"locked_at": current.svc.now()})
    assert press(tracked).json()["reason"] == "screen_locked"
    assert press(ordinary).json()["reason"] == "not_signed_in_here"
    assert box.session.lines == []


def test_program_count_is_on_demand_and_bound_to_the_signed_in_screen(box):
    tracked = signed_in(box)
    path = f"{ASK}?count_programs=true"
    box.session.says = "count:4"
    ordinary = page(box.app, sign_in(box.app, AT_BOX))
    assert "open_program_count" not in tracked.get(ASK).json()
    assert ordinary.get(path).status_code == 404
    assert box.lan.get(path).status_code == 404
    assert box.page().get(path).status_code == 401
    assert tracked.get(path, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 404
    assert box.session.lines == []
    assert tracked.get(path).json() == {"programs": [], "battery": None, "network": None, "open_program_count": 4}
    assert box.session.lines[0].split()[0::3] == ["count", GENERATION]
    assert TestClient(box.app, client=AT_BOX).post("/v1/auth/screen/lock").status_code == 200
    assert "open_program_count" not in tracked.get(path).json()


def test_program_count_discards_failed_readback_and_a_seat_change(box, monkeypatch):
    browser = signed_in(box)
    path = f"{ASK}?count_programs=true"
    box.session.says = "failed"
    assert "open_program_count" not in browser.get(path).json()

    def switched(_programs, generation):
        assert generation == GENERATION
        box.app.state.identity.screen.launch_generation = "b" * 32
        return 7

    monkeypatch.setattr(Programs, "count", switched)
    assert "open_program_count" not in browser.get(path).json()


def test_a_locked_session_opens_nothing(box):
    c = signed_in(box)
    assert TestClient(box.app, client=AT_BOX).post("/v1/auth/screen/lock").json()["locked_sessions"] == 1
    r = press(c)
    assert r.status_code == 401 and r.json()["reason"] == "screen_locked" and box.session.lines == []


def offer_debian_app(box):
    app = {"id": "xarchiver", "name": "Archive Manager", "icon_png": None}
    (box.folder / "native-apps").write_text(json.dumps([app]))
    return app


def test_debian_apps_use_the_same_screen_gate_and_audit(box):
    app = offer_debian_app(box)
    owner = signed_in(box)
    assert "desktop_apps" not in box.page().get(ASK).json()
    assert owner.get(ASK).json()["desktop_apps"] == [app]
    assert press(owner, "desktop:unlisted").status_code == 409
    assert press(owner, "desktop:../bin/bash").status_code == 422
    assert box.session.lines == []
    assert press(owner, "desktop:xarchiver").status_code == 200
    assert audit(box, "screen.program_open")[-1]["data"]["program"] == "desktop:xarchiver"
    assert TestClient(box.app, client=AT_BOX).post("/v1/auth/screen/lock").json()["locked_sessions"] == 1
    assert "desktop_apps" not in owner.get(ASK).json()
    assert press(owner, "desktop:xarchiver").status_code == 401
    assert len(box.session.lines) == 1


def test_native_entries_stay_off_lan_and_away_from_non_owners(box):
    offer_debian_app(box)
    member = signed_in(box, "adult")
    assert "desktop_apps" not in member.get(ASK).json()
    assert press(member, "desktop:xarchiver").status_code == 403
    away = page(box.app, peer=LOCAL_PEER)
    away.headers["Cookie"] = member.headers["Cookie"]
    away.proof = member.proof
    assert away.get(ASK).status_code == 404
    assert press(away, "desktop:xarchiver").status_code == 404
    assert box.session.lines == []


@pytest.mark.parametrize("role", ["adult", "teen", "guest"])
def test_a_household_member_opens_the_browser_and_files_but_not_the_terminal(box, role):
    c = signed_in(box, role)
    assert press(c, "browser").status_code == 200 and press(c, "files").status_code == 200
    r = press(c, "terminal")
    assert r.status_code == 403 and r.json()["reason"] == "owner_only"
    assert [line.split("\t")[0] for line in box.session.lines] == ["browser", "files"]


@pytest.mark.parametrize("name", ["shell", "", "Browser", "browser ", "files /etc", "../terminal", "browser\t1\t2", None, 1])
def test_an_unknown_name_opens_nothing(box, name):
    c = signed_in(box)
    assert c.post(OPEN, json={"program": name}, headers=c.proof).status_code == 422
    assert c.post(OPEN, json={"program": "browser", "args": ["x"]}, headers=c.proof).status_code == 422
    assert box.session.lines == []
    with pytest.raises(ValueError):
        Programs(box.display, box.folder, box.clock).open(name, GENERATION)


def test_a_program_this_screen_does_not_offer_is_not_asked_for(box):
    (box.folder / "programs").write_text("browser\n")
    r = press(signed_in(box), "files")
    assert r.status_code == 409 and r.json()["reason"] == "not_offered" and box.session.lines == []


def test_more_than_a_few_a_second_are_refused(box):
    c = signed_in(box)
    assert [press(c).status_code for _ in range(4)] == [200, 200, 200, 429]
    box.clock.advance(1)
    assert press(c).status_code == 200 and len(box.session.lines) == 4


# ---- when the screen does not do it ---------------------------------------------------------------------------------

@pytest.mark.parametrize("says", ["failed", None])
def test_the_person_reads_within_five_seconds_that_it_did_not_open(box, monkeypatch, says):
    assert screenprograms.WAIT_S < 5
    monkeypatch.setattr(screenprograms, "WAIT_S", 0.3)
    c = signed_in(box)
    box.session.says = says
    r = press(c, "terminal")
    assert r.status_code == 503 and r.json()["reason"] == "did_not_open"
    assert r.json()["message"] == "The terminal did not open. Try again."
    assert audit(box, "screen.program_open") and audit(box, "screen.program_failed")
    if says is None:
        assert not (box.display / "program-request").exists()  # told it did not open: it does not open later


def test_an_unanswered_request_is_written_again_with_the_same_number(tmp_path, monkeypatch, clock):
    monkeypatch.setattr(screenpeer, "screen_uid", lambda: SCREEN_UID)
    monkeypatch.setattr(screenprograms, "WAIT_S", 0.25)
    monkeypatch.setattr(screenprograms, "AGAIN_S", 0.05)
    door, wrote = Programs(tmp_path, tmp_path, clock), []
    monkeypatch.setattr(door, "_write", wrote.append)
    assert door.open("files", GENERATION) == "failed"
    assert len(wrote) > 1 and len(set(wrote)) == 1


def test_an_answer_to_another_request_is_not_taken_for_this_one(tmp_path, monkeypatch, clock):
    monkeypatch.setattr(screenpeer, "screen_uid", lambda: SCREEN_UID)
    monkeypatch.setattr(screenprograms, "WAIT_S", 0.1)
    (tmp_path / "program-answer").write_text("1700000000000000000 opened\n")
    assert Programs(tmp_path, tmp_path, clock).open("browser", GENERATION) == "failed"


def test_one_program_opens_at_a_time(tmp_path, monkeypatch, clock):
    monkeypatch.setattr(screenprograms, "TURN_S", 0.05)
    door = Programs(tmp_path, tmp_path, clock)
    with door._turn:
        assert door.open("browser", GENERATION) == "busy"
    assert not (tmp_path / "program-request").exists()
