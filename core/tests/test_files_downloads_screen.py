# SPDX-License-Identifier: Apache-2.0
"""WO-98: a download at the box's screen belongs to the person who was signed in there when it was finished, and the hub
says where a download is now (files/downloads.py, identity/screenpeople.py, routers/downloads.py)."""

from __future__ import annotations

import os
import time
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from files_support import ADULT, AGENT, GUEST, OWNER, audit_events, files_root, files_settings, ok  # noqa: F401
from onemind_core.files.downloads import Downloads
from onemind_core.identity.crypto import new_id, totp_code
from onemind_core.identity.models import SessionRow
from test_files_downloads import PDF, alerts, client, drop, held, scanner  # noqa: F401
from test_identity import LOCAL_PEER, PASSWORD, csrf, id_settings
from test_screen_lock import BOX, owner_with_totp


@pytest.fixture
def intake(tmp_path):
    folder = tmp_path / "screen-downloads"
    folder.mkdir()
    return folder


@pytest.fixture
def sc(settings, clock, executor, tmp_path, files_settings, intake):
    """A hub without a scanner, on the real time: a finished file's time comes from the file system."""
    clock.now = datetime.now(UTC)
    with client(id_settings(settings), clock, executor, tmp_path, files_settings, screen_intake=intake,
                scanner=str(tmp_path / "no-such-clamdscan")) as c:
        yield c


def at_screen(c, user: str, start: datetime, end: datetime | None = None, **more) -> None:
    sid = new_id("ses")
    row = {"id": sid, "user_id": user, "transport": "cookie", "secret_hash": sid, "client": "screen", "screen": True,
           "auth_method": "password", "created_at": start, "last_seen_at": start, "expires_at": start + timedelta(days=30),
           "revoked_at": end, **more}
    with c.app.state.identity.repo.db.session.begin() as db:
        db.add(SessionRow(**row))


def finish(intake, name="report.pdf", data=PDF) -> datetime:
    """What Chromium does: write under a helper name, then rename. Returns the moment it was finished."""
    part = intake / f"{name}.crdownload"
    part.write_bytes(data)
    part.rename(intake / name)
    return datetime.fromtimestamp((intake / name).stat().st_ctime_ns / 1e9, UTC)


def files_of(c, person: str) -> list[str]:
    """What is on the disk in that person's Downloads (a guest and another person's Files cannot be read over the API)."""
    files = c.app.state.downloads.files
    folder = files.settings.root / "home" / files.space_dir_name(person) / "Downloads"
    return sorted(os.listdir(folder)) if folder.is_dir() else []


def events(settings, name: str) -> list[dict]:
    return [e["data"]["payload"] for e in audit_events(settings) if e["event"] == f"files.download.{name}"]


S = timedelta(seconds=1)


def test_a_file_finished_before_a_sign_out_goes_to_that_person_not_the_next(sc, settings, intake):
    t = finish(intake)
    at_screen(sc, "adult", t - 60 * S, t + S)   # signs out one second after the file was finished ...
    at_screen(sc, "guest", t + S)               # ... and somebody else signs in at once, before the hub looked
    assert sc.app.state.downloads.sweep() == 1
    assert files_of(sc, "adult") == ["report.pdf"] and files_of(sc, "guest") == [] and os.listdir(intake) == []
    assert events(settings, "received")[0]["person_id"] == "adult"


@pytest.mark.parametrize(("sessions", "reason"), [
    ([], "nobody_signed_in"),                                                       # never an owner by default
    ([("adult", -60, -1, {}), ("guest", 1, None, {})], "nobody_signed_in"),         # between two people
    ([("adult", -60, None, {"screen": False})], "nobody_signed_in"),                # signed in, but not at the screen
    ([("adult", -60, None, {"expires": -1})], "nobody_signed_in"),                  # that sign-in had run out
    ([("adult", -80 * 3600, None, {}), ("guest", 1, None, {})], "nobody_signed_in"),  # idle for longer than a session lives
    ([("adult", -60, None, {}), ("guest", -30, None, {})], "several_people_signed_in"),
    ([("adult", -60, None, {}), ("adult", -30, None, {}), ("guest", -20, None, {})], "several_people_signed_in"),
    ([("adult", -60, -1, {})], "nobody_signed_in"),                                 # signed out before it was finished
])
def test_without_proof_of_one_person_nobody_gets_the_file(sc, settings, intake, sessions, reason):
    t = finish(intake)
    for user, start, end, more in sessions:
        more = {("expires_at" if k == "expires" else k): (t + v * S if k == "expires" else v) for k, v in more.items()}
        at_screen(sc, user, t + start * S, None if end is None else t + end * S, **more)
    for _ in range(3):
        assert sc.app.state.downloads.sweep() == 0
    assert os.listdir(intake) == ["report.pdf"] and held(sc) == [] and events(settings, "received") == []
    assert not list(sc.app.state.downloads.files.settings.root.rglob("*.pdf"))  # in nobody's Files, an owner's included
    [e] = events(settings, "unclaimed")  # once, not at every look
    assert (e["name"], e["reason"]) == ("report.pdf", reason) and "person_id" not in e


def test_two_open_sessions_of_one_person_are_that_person(sc, intake):
    t = finish(intake)
    at_screen(sc, "adult", t - 60 * S)
    at_screen(sc, "adult", t - 30 * S)
    assert sc.app.state.downloads.sweep() == 1
    assert files_of(sc, "adult") == ["report.pdf"] and os.listdir(intake) == []


def test_a_session_that_ended_before_the_file_was_finished_does_not_count(sc, intake):
    t = finish(intake)
    at_screen(sc, "guest", t - 60 * S, t - S)
    at_screen(sc, "adult", t - S)
    assert sc.app.state.downloads.sweep() == 1
    assert files_of(sc, "adult") == ["report.pdf"] and held(sc) == []


LINE = "A download on the box's screen is waiting. The box could not tell whose it is."


def owner_lines(c, headers=OWNER) -> list[str]:
    return [t for t in (f"{n['title']} {n['body']}" for n in ok(c.get("/v1/notifications", headers=headers))) if "screen" in t]


def test_the_owners_hear_once_an_hour_at_most_that_a_file_waits_and_never_get_it(sc, settings, clock, intake, monkeypatch):
    dl = sc.app.state.downloads
    monkeypatch.setattr("onemind_core.files.downloads.paths.open_file_at", lambda *a: pytest.fail("the file was opened"))
    finish(intake, "secret-plan.pdf")
    before = (intake / "secret-plan.pdf").stat()
    for _ in range(3):
        assert dl.sweep() == 0
    assert owner_lines(sc) == [LINE] and owner_lines(sc, ADULT) == [] and owner_lines(sc, GUEST) == []
    assert "secret-plan" not in str(ok(sc.get("/v1/notifications", headers=OWNER)))
    [e] = events(settings, "ownerless")
    assert e == {"source": "screen"}
    # A second file within the hour adds no line; it gets its line when the hour is over.
    finish(intake, "second.pdf")
    clock.advance(3599)
    dl.sweep()
    assert owner_lines(sc) == [LINE]
    clock.advance(1)
    dl.sweep()
    assert owner_lines(sc) == [LINE, LINE]
    # Files the owners heard about are not brought up again.
    clock.advance(5 * 3600)
    dl.sweep()
    assert owner_lines(sc) == [LINE, LINE]
    # Untouched, unread, and in nobody's Files or quarantine.
    after = (intake / "secret-plan.pdf").stat()
    assert (after.st_ino, after.st_mtime_ns, after.st_ctime_ns, after.st_mode) == (
        before.st_ino, before.st_mtime_ns, before.st_ctime_ns, before.st_mode)
    assert (intake / "secret-plan.pdf").read_bytes() == PDF and held(sc) == []
    assert not list(dl.files.settings.root.rglob("*.pdf")) and not list(dl.files.settings.root.rglob("*.bin"))


def test_a_file_known_to_be_nobodys_is_asked_about_once_over_a_restart_too(sc, settings, clock, intake):
    dl = sc.app.state.downloads
    lookup, asked = dl.screen_person(), []
    dl.screen_person = lambda: lambda when: asked.append(when) or lookup(when)
    finish(intake, "first.pdf")
    for _ in range(5):
        dl.sweep()
    assert len(asked) == 1 and len(events(settings, "unclaimed")) == 1
    again = Downloads(dl.files, dl.cfg)  # the gateway starts again
    again.screen_person = dl.screen_person
    for _ in range(5):
        again.sweep()
    assert len(asked) == 1 and len(events(settings, "unclaimed")) == 1 and owner_lines(sc) == [LINE]
    # The hour holds over the restart as well.
    finish(intake, "second.pdf")
    clock.advance(1800)
    again.sweep()
    assert len(asked) == 2 and len(events(settings, "unclaimed")) == 2 and owner_lines(sc) == [LINE]
    clock.advance(1800)
    again.sweep()
    assert owner_lines(sc) == [LINE, LINE]
    # A file somebody took out of the folder is forgotten.
    (intake / "first.pdf").unlink()
    again.sweep()
    assert len(again._nobodys) == 1


def test_a_hub_that_cannot_say_yet_remembers_nothing_about_the_file(sc, settings, intake):
    dl = sc.app.state.downloads
    lookup = dl.screen_person
    t = finish(intake)
    at_screen(sc, "adult", t - 60 * S)
    dl.screen_person = lambda: None  # the accounts service is not there yet
    assert dl.sweep() == 0 and events(settings, "unclaimed") == [] and owner_lines(sc) == []
    dl.screen_person = lookup
    assert dl.sweep() == 1 and files_of(sc, "adult") == ["report.pdf"]


def test_the_moment_is_the_last_change_not_the_date_the_file_carries(sc, intake):
    t = finish(intake)
    at_screen(sc, "guest", t - 60 * S, t - 10 * S)
    at_screen(sc, "adult", t - 5 * S)
    os.utime(intake / "report.pdf", ((t - 30 * S).timestamp(),) * 2)  # the date says: while the guest was there
    assert sc.app.state.downloads.sweep() == 1
    assert files_of(sc, "adult") == ["report.pdf"] and held(sc) == []


def test_a_file_swapped_between_the_look_and_the_opening_waits_for_the_next_look(sc, settings, intake):
    dl = sc.app.state.downloads
    finish(intake, data=b"%PDF-1.7 the first one")
    people = iter(["guest", "adult"])

    def swap(_when):
        who = next(people)
        if who == "guest":  # the look is done, the file is not open yet: another one takes its name
            finish(intake, data=PDF)
        return {who}

    dl.screen_person = lambda: swap
    assert dl.sweep() == 0 and os.listdir(intake) == ["report.pdf"] and events(settings, "received") == []
    assert dl.sweep() == 1
    assert files_of(sc, "adult") == ["report.pdf"] and held(sc) == []


# ---- somebody whose role has no Home (files/access.py) -----------------------------------------------------------------
NO_FILES = "A guest has no Files of their own. An owner decides about this file."


def roles(c, monkeypatch, **changed: str) -> None:
    real = c.app.state.downloads.files.shares.current_role
    monkeypatch.setattr(c.app.state.downloads.files.shares, "current_role", lambda pid: changed.get(pid) or real(pid))


@pytest.mark.parametrize("with_scanner", [False, True])
def test_a_guests_document_is_held_and_never_lands_where_they_cannot_open_it(
        settings, clock, executor, tmp_path, files_settings, scanner, monkeypatch, with_scanner):
    with client(settings, clock, executor, tmp_path, files_settings,
                scanner=scanner if with_scanner else str(tmp_path / "no-such-clamdscan")) as c:
        drop(c, "guest", "report.pdf", PDF)
        drop(c, "adult", "report.pdf", PDF)
        c.app.state.downloads.sweep()
        c.app.state.downloads.sweep()
        assert files_of(c, "adult") == ["report.pdf"]  # nothing changes for the adult beside them
        home = files_settings.root / "home" / c.app.state.downloads.files.space_dir_name("guest")
        assert not home.exists() or list(home.rglob("*.pdf")) == []
        [h] = held(c)
        assert (h["person_id"], h["verdict"], h["state"], h["reason"]) == ("guest", "no_home", "held", NO_FILES)
        [a] = alerts(c)  # the owners' alert, as for any held file, once
        assert a["title"] == "Download held: report.pdf" and a["body"].startswith(NO_FILES)
        assert [e["person_id"] for e in events(settings, "delivered")] == ["adult"]
        # A release is refused, also when it was asked through the alert.
        url = f"/v1/files/downloads/{h['id']}"
        r = c.post(f"{url}/release", headers=OWNER)
        assert r.status_code == 409 and r.json()["message"] == (
            "This person has no Files of their own, so the file cannot be moved there. It stays held.")
        fix = ok(c.post(f"/v1/alerts/{a['id']}/fix", headers=OWNER, json={}), 202)
        assert c.post(f"/v1/actions/{fix['id']}/approve", headers=OWNER, json={}).status_code == 409
        assert [x["id"] for x in held(c)] == [h["id"]]
        # The guest becomes an adult: the release works, and what the check said counts again.
        roles(c, monkeypatch, guest="adult")
        c.app.state.downloads.sweep()
        assert [x["id"] for x in held(c)] == [h["id"]]  # not by itself: an owner decides
        action = ok(c.post(f"{url}/release", headers=OWNER), 202)
        assert ok(c.post(f"/v1/actions/{action['id']}/approve", headers=OWNER, json={}))["state"] == "succeeded"
        assert files_of(c, "guest") == ["report.pdf"] and held(c) == []
        d = events(settings, "delivered")[-1]
        assert d["verdict"] == ("clean" if with_scanner else "unscanned")
        assert d["message"].endswith("Not checked for viruses.") is not with_scanner


def test_a_guests_held_file_can_be_deleted(sc, intake):
    t = finish(intake)
    at_screen(sc, "guest", t - S)
    sc.app.state.downloads.sweep()
    [h] = held(sc)
    assert h["person_id"] == "guest" and os.listdir(intake) == []
    assert ok(sc.delete(f"/v1/files/downloads/{h['id']}", headers=OWNER))["state"] == "discarded"
    assert held(sc) == [] and alerts(sc) == []


def test_a_file_that_waits_for_room_is_held_when_its_person_becomes_a_guest(sc, monkeypatch):
    ok(sc.put("/v1/files/quotas/adult", headers=OWNER, json={"limit_bytes": 10}))
    drop(sc, "adult", "report.pdf", PDF)
    sc.app.state.downloads.sweep()
    assert held(sc)[0]["state"] == "waiting_for_space" and alerts(sc) == []
    roles(sc, monkeypatch, adult="guest")
    ok(sc.put("/v1/files/quotas/adult", headers=OWNER, json={"limit_bytes": None}))
    sc.app.state.downloads.sweep()
    [h] = held(sc)
    assert (h["verdict"], h["state"]) == ("no_home", "held") and files_of(sc, "adult") == [] and len(alerts(sc)) == 1


# ---- a real sign-in by the box's own browser ---------------------------------------------------------------------------
def browser_sign_in(app, lan, clock) -> tuple[TestClient, str]:
    """The owner signs in at the box's screen as its browser does: over 127.0.0.1, for a cookie. Nothing is set by hand."""
    app.state.test_clock = clock
    clock.now = datetime.now(UTC) - 120 * S  # the sign-in is over before the file is finished
    owner = owner_with_totp(app, lan)["principal"]["id"]
    clock.advance(30)  # each code once
    box = TestClient(app, client=BOX)
    r = box.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD, "client": "browser",
                                         "totp": totp_code(app.state.totp_secret, int(clock.now.timestamp()) // 30)})
    assert r.status_code == 200, r.text
    return box, owner


def test_a_download_after_a_real_browser_sign_in_at_the_box_reaches_that_person(sc, clock, intake):
    with TestClient(sc.app, client=LOCAL_PEER) as lan:
        _, owner = browser_sign_in(sc.app, lan, clock)
        clock.now = finish(intake) + S
        assert sc.app.state.downloads.sweep() == 1
    assert files_of(sc, owner) == ["report.pdf"] and os.listdir(intake) == []


def test_a_real_sign_out_after_the_file_was_finished_keeps_it_with_the_person(sc, clock, intake):
    with TestClient(sc.app, client=LOCAL_PEER) as lan:
        box, owner = browser_sign_in(sc.app, lan, clock)
        t = finish(intake)
        clock.now = t + S
        assert box.post("/v1/auth/logout", headers=csrf(box)).status_code == 204
        at_screen(sc, "guest", t + S)
        clock.advance(1)
        assert sc.app.state.downloads.sweep() == 1
    assert files_of(sc, owner) == ["report.pdf"] and files_of(sc, "guest") == []


def test_a_growing_download_and_helper_files_are_left_alone(sc, intake):
    at_screen(sc, "adult", datetime.now(UTC) - 60 * S)
    (intake / ".org.chromium.Chromium.a1b2").write_bytes(b"helper")
    part = intake / "film.mp4.crdownload"
    for _ in range(60):  # a minute of looks while it grows
        with part.open("ab") as f:
            f.write(b"x" * 1000)
        assert sc.app.state.downloads.sweep() == 0
    part.rename(intake / "film.mp4")
    assert sc.app.state.downloads.sweep() == 1
    assert files_of(sc, "adult") == ["film.mp4"] and os.listdir(intake) == [".org.chromium.Chromium.a1b2"]


def test_the_worker_brings_a_file_from_the_screen_within_five_seconds(settings, clock, executor, tmp_path, files_settings, intake):
    clock.now = datetime.now(UTC)
    with client(settings, clock, executor, tmp_path, files_settings, screen_intake=intake, worker=True, settle_s=3.0,
                scanner=str(tmp_path / "no-such-clamdscan")) as c:  # the shipped timing
        at_screen(c, "adult", clock.now - 60 * S)
        finish(intake)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and files_of(c, "adult") != ["report.pdf"]:
            time.sleep(0.1)
        assert files_of(c, "adult") == ["report.pdf"]


# ---- GET /v1/files/downloads/{id}: where a download is now -------------------------------------------------------------
def place(c, did: str, headers=ADULT) -> dict:
    return ok(c.get(f"/v1/files/downloads/{did}", headers=headers))


def test_the_hub_says_where_a_download_is(sc, settings, clock):
    dl = sc.app.state.downloads
    drop(sc, "adult", "report.pdf", PDF)
    drop(sc, "adult", "setup.exe", b"MZ\x90\x00")
    dl.sweep()
    [h] = held(sc)
    got = place(sc, h["id"])
    assert (got["state"], got["verdict"], got["path"], got["person_id"]) == ("held", "executable", None, None)
    did = events(settings, "delivered")[0]["download_id"]
    got = place(sc, did)
    assert (got["state"], got["root"], got["path"], got["verdict"]) == ("in_files", "home:adult", "/Downloads/report.pdf", "unscanned")
    assert set(got) == {"id", "name", "size", "sha256", "verdict", "reason", "received_at", "display_name", "message", "state", "person_id", "root", "path"}
    assert place(sc, did, OWNER)["person_id"] == "adult"
    assert sc.get(f"/v1/files/downloads/{did}", headers=GUEST).status_code == 404
    assert sc.get(f"/v1/files/downloads/{did}", headers=AGENT).status_code == 403
    assert sc.get("/v1/files/downloads/dl_nope", headers=ADULT).status_code == 404
    # Discarded: gone, not unknown.
    ok(sc.delete(f"/v1/files/downloads/{h['id']}", headers=ADULT))
    assert place(sc, h["id"])["state"] == "gone"
    # Deleted, and another download takes the same name: the first is gone, the second is there.
    ok(sc.post("/v1/files/ops", headers=ADULT, json={"op": "trash", "root": "home:adult", "path": "/Downloads/report.pdf"}))
    assert (place(sc, did)["state"], place(sc, did)["path"]) == ("gone", None)
    drop(sc, "adult", "report.pdf", PDF + b"%v2\n")
    dl.sweep()
    second = events(settings, "delivered")[1]["download_id"]
    assert (place(sc, did)["state"], place(sc, second)["state"]) == ("gone", "in_files")
    # Remembered for a day, then forgotten.
    clock.advance(24 * 3600 - 1)
    assert place(sc, second)["state"] == "in_files"
    clock.advance(1)
    assert sc.get(f"/v1/files/downloads/{second}", headers=ADULT).status_code == 404
    drop(sc, "adult", "later.pdf", PDF)
    dl.sweep()
    left = [p.name for p in dl.files.settings.root.rglob("left/*.json")]  # ... on the disk too, at the next delivery
    assert left == [events(settings, "delivered")[2]["download_id"] + ".json"]


def test_a_copy_that_got_another_name_is_found_under_it(sc, settings):
    for data in (PDF, PDF + b"%v2\n"):
        drop(sc, "adult", "report.pdf", data)
        sc.app.state.downloads.sweep()
    got = [place(sc, e["download_id"]) for e in events(settings, "delivered")]
    assert [(g["name"], g["path"], g["state"]) for g in got] == [
        ("report.pdf", "/Downloads/report.pdf", "in_files"), ("report (1).pdf", "/Downloads/report (1).pdf", "in_files")]


def test_a_failing_index_does_not_stop_a_delivery(sc, settings, monkeypatch):
    dl = sc.app.state.downloads
    monkeypatch.setattr(dl.files.index, "rows", lambda *a: 1 / 0)
    drop(sc, "adult", "report.pdf", PDF)
    dl.sweep()
    assert files_of(sc, "adult") == ["report.pdf"] and len(events(settings, "delivered")) == 1 and held(sc) == []


def test_a_download_that_was_moved_is_no_longer_there(sc, settings):
    drop(sc, "adult", "report.pdf", PDF)
    sc.app.state.downloads.sweep()
    did = events(settings, "delivered")[0]["download_id"]
    folder = sc.app.state.downloads.files.settings.root
    [path] = list(folder.rglob("Downloads/report.pdf"))
    path.rename(path.with_name("kept.pdf"))  # as a computer in the home does it, over file sharing
    assert place(sc, did)["state"] == "gone"
