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
from onemind_core.identity.crypto import new_id
from onemind_core.identity.models import SessionRow
from test_files_downloads import PDF, client, drop, held
from test_identity import LOCAL_PEER, PASSWORD, csrf, id_settings, setup_owner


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
    ([], "no_session_open"),                                                       # never an owner by default
    ([("adult", -60, -1, {}), ("guest", 1, None, {})], "no_session_open"),         # between two people
    ([("adult", -60, None, {"screen": False})], "no_session_open"),                # signed in, but not at the screen
    ([("adult", -60, None, {"expires": -1})], "no_session_open"),                  # that sign-in had run out
    ([("adult", -80 * 3600, None, {}), ("guest", 1, None, {})], "no_session_open"),  # idle for longer than a session lives
    ([("adult", -60, None, {}), ("guest", -30, None, {})], "several_sessions_open"),
    ([("adult", -60, None, {}), ("adult", -30, None, {})], "several_sessions_open"),  # one single session, or nobody
])
def test_without_one_single_session_nobody_gets_the_file(sc, settings, intake, sessions, reason):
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


def test_a_real_sign_out_after_the_file_was_finished_keeps_it_with_the_person(sc, clock, intake):
    app = sc.app
    with TestClient(app, client=LOCAL_PEER) as lan:
        owner = setup_owner(lan)["principal"]["id"]
        clock.now = datetime.now(UTC)
        r = lan.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD})
        assert r.status_code == 200, r.text
        svc = app.state.identity
        svc.repo.update(SessionRow, [SessionRow.id == r.json()["session"]["id"]], {"screen": True})  # as if at the box
        time.sleep(0.05)
        t = finish(intake)
        clock.now = t + S
        assert lan.post("/v1/auth/logout", headers=csrf(lan)).status_code == 204
    at_screen(sc, "guest", t + S)
    clock.advance(1)
    assert app.state.downloads.sweep() == 1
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
    assert set(got) == {"id", "name", "size", "sha256", "verdict", "reason", "received_at", "state", "person_id", "root", "path"}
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
