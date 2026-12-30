# SPDX-License-Identifier: Apache-2.0
"""WO-98, second half: the person who downloads a file hears about it. The Inbox leads to the file, says why a file is
held or waits, and a name cannot hide what it is (files/downloads.py, files/displayname.py, notify/catalogue.py)."""

from __future__ import annotations

import sys

import pytest

from files_support import ADULT, GUEST, OWNER, audit_events, files_root, files_settings, ok  # noqa: F401
from onemind_core.files.displayname import display_name
from onemind_core.files.downloads import Downloads, Held
from test_files_downloads import EICAR, PDF, _zip, alerts, client, dc, drop, held, scanner  # noqa: F401

TURNED = "report\u202efdp.exe"
LONG = "a" * 246 + ".exe"
BOTH = "\u202e" + "b" * 200 + "\u202efdp.exe"


def lines(c, headers) -> list[dict]:
    return ok(c.get("/v1/notifications", headers=headers))


def place(c, download_id, headers=ADULT) -> dict:
    return ok(c.get(f"/v1/files/downloads/{download_id}", headers=headers))


def test_the_inbox_line_leads_to_the_download_and_not_to_all_files(dc):
    drop(dc, "adult", "report.pdf", PDF)
    dc.app.state.downloads.sweep()
    [n] = lines(dc, ADULT)
    prefix, _, did = n["link"].rpartition("/")
    assert n["title"] == "Downloaded: report.pdf" and prefix == "/files/downloads"
    p = place(dc, did)
    assert (p["state"], p["root"], p["path"]) == ("in_files", "home:adult", "/Downloads/report.pdf")
    assert p["message"] == "report.pdf is in your Files, under Downloads."
    assert place(dc, did, OWNER)["message"] == "report.pdf is in their Files, under Downloads."
    refused = dc.get(f"/v1/files/downloads/{did}", headers=GUEST)  # not theirs: refused, without the name
    assert refused.status_code == 404 and "report" not in refused.text
    ok(dc.post("/v1/files/ops", headers=ADULT, json={"op": "trash", "root": "home:adult", "path": "/Downloads/report.pdf"}))
    gone = place(dc, did)
    assert (gone["state"], gone["path"], gone["message"]) == ("gone", None, "This file is no longer there.")


@pytest.mark.parametrize("name, data, sentence", [
    ("setup.exe", b"MZ\x90\x00", "setup.exe is a program from the web. OneMind does not run it. It is held."),
    # The ZIP bytes include a timestamp, so they cannot supply the xdist case ID.
    pytest.param(
        "photos.zip",
        _zip({"a.jpg": b"1"}),
        "photos.zip is a packed file. OneMind cannot see whether a program is in it. It is held.",
        id="photos-zip-held",
    ),
    ("report.pdf", EICAR, "report.pdf carries a virus. It is held."),
    ("bad\x01name.txt", b"hello", "The name of this file is not allowed in Files. It is held."),
])
def test_the_person_is_told_at_once_why_a_file_is_held(dc, name, data, sentence):
    drop(dc, "adult", name, data)
    dc.app.state.downloads.sweep()
    [h] = held(dc, ADULT)
    [n] = lines(dc, ADULT)
    assert (n["title"], n["body"], n["link"]) == (sentence, "", f"/files/downloads/{h['id']}")
    assert h["message"] == sentence
    [a] = alerts(dc)  # the owners keep their alert, with its button, and it leads to the same card
    assert a["link"] == n["link"] and a["fix"]["type"] == "files.download.release"
    assert [x["title"] for x in lines(dc, OWNER)] == [a["title"]]


def test_a_check_that_did_not_finish_is_said_so(settings, clock, executor, tmp_path, files_settings):
    broken = tmp_path / "clamdscan"
    broken.write_text(f"#!{sys.executable}\nimport sys\nsys.exit(2)\n")
    broken.chmod(0o755)
    with client(settings, clock, executor, tmp_path, files_settings, scanner=str(broken)) as c:
        drop(c, "adult", "report.pdf", PDF)
        c.app.state.downloads.sweep()
        assert [n["title"] for n in lines(c, ADULT)] == ["The virus check of report.pdf did not finish. It is held."]


def test_a_guest_is_told_that_an_owner_decides(dc):
    drop(dc, "guest", "report.pdf", PDF)
    dc.app.state.downloads.sweep()
    assert [n["title"] for n in lines(dc, GUEST)] == [
        "report.pdf is held. A guest has no Files of their own. An owner decides about this file."]


@pytest.mark.parametrize("name, data", [("setup.exe", b"MZ\x90\x00"), ("report.pdf", EICAR)])
def test_an_owner_who_downloads_gets_one_line_not_two(dc, name, data):
    drop(dc, "owner", name, data)
    dc.app.state.downloads.sweep()
    [n] = lines(dc, OWNER)
    [h] = held(dc)
    assert n["title"] == f"Download held: {name}" and n["link"] == f"/files/downloads/{h['id']}" and n["alert_id"]


def test_an_owner_who_was_not_paged_for_a_virus_is_still_told(dc, monkeypatch):
    # A critical alert goes to one owner first. The owner who downloaded the file may be another one.
    monkeypatch.setattr(dc.app.state.notify, "people", lambda: {"another": "owner", "owner": "owner"})
    drop(dc, "owner", "report.pdf", EICAR)
    dc.app.state.downloads.sweep()
    assert [n["title"] for n in lines(dc, OWNER)] == ["report.pdf carries a virus. It is held."]


def test_files_is_full_is_said_once_also_after_a_restart(dc, settings):
    ok(dc.put("/v1/files/quotas/adult", headers=OWNER, json={"limit_bytes": 10}))
    dl = dc.app.state.downloads
    drop(dc, "adult", "report.pdf", PDF)
    dl.sweep()
    dl.sweep()
    again = Downloads(dl.files, dl.cfg)  # the gateway starts again
    again.sweep()
    drop(dc, "adult", "second.pdf", PDF)  # Files is still full: a second download has its own line
    again.sweep()
    again.sweep()
    full = [n for n in lines(dc, ADULT) if n["title"].startswith("Files is full.")]
    assert sorted(n["title"] for n in full) == ["Files is full. report.pdf waits until there is room.",
                                               "Files is full. second.pdf waits until there is room."]
    assert {n["link"] for n in full} == {f"/files/downloads/{h['id']}" for h in held(dc, ADULT)}
    assert lines(dc, OWNER) == []
    ok(dc.put("/v1/files/quotas/adult", headers=OWNER, json={"limit_bytes": None}))
    again.sweep()
    assert held(dc) == [] and "Downloaded: report.pdf" in [n["title"] for n in lines(dc, ADULT)]


@pytest.mark.parametrize("name, shown", [
    ("report.pdf", "report.pdf"),
    (TURNED, "report[mark]fdp.exe"),
    (LONG, "a" * 40 + "…" + "a" * 36 + ".exe"),
    (BOTH, "[mark]" + "b" * 34 + "…" + "b" * 27 + "[mark]fdp.exe"),
    ("a\u200fb\u2067c\u2028d.txt", "a[mark]b[mark]c[mark]d.txt"),
    ("x" * 81, "x" * 81),
    ("تقرير.pdf", "تقرير.pdf"),  # a name in a language that runs the other way is left as it is
])
def test_a_shown_name_never_hides_its_ending_or_its_direction(name, shown):
    assert display_name(name) == shown


def test_a_mark_is_never_cut_in_two():
    for n in range(80):
        out = display_name("z" * n + "\u202e" * 85)
        assert out.replace("[mark]", "").strip("z") in ("", "…"), out


@pytest.mark.parametrize("name", [TURNED, LONG, BOTH])
def test_every_line_shows_the_display_name_and_the_records_keep_the_real_one(dc, settings, name):
    drop(dc, "adult", name, b"MZ\x90\x00")
    dc.app.state.downloads.sweep()
    shown = display_name(name)
    [n], [a], [h] = lines(dc, ADULT), alerts(dc), held(dc)
    assert n["title"] == f"{shown} is a program from the web. OneMind does not run it. It is held."
    assert a["title"] == f"Download held: {shown}" == lines(dc, OWNER)[0]["title"]  # the push carries this title too
    assert (h["name"], h["display_name"]) == (name, shown)
    [e] = [e["data"]["payload"] for e in audit_events(settings) if e["event"] == "files.download.quarantined"]
    assert (e["name"], e["display_name"]) == (name, shown)
    action = ok(dc.post(f"/v1/files/downloads/{h['id']}/release", headers=OWNER), 202)
    ok(dc.post(f"/v1/actions/{action['id']}/approve", headers=OWNER, json={}))
    [done] = [x for x in lines(dc, ADULT) if x["title"].startswith("Downloaded: ")]
    assert done["title"] == f"Downloaded: {shown}" and shown in done["body"] and name not in done["body"]
    [listed] = ok(dc.get("/v1/files/list", headers=ADULT, params={"root": "home:adult", "path": "/Downloads"}))
    assert listed["name"] == name


def test_a_record_from_before_this_change_still_reads(dc):
    old = Held(id="dl_x", person_id="adult", name="a.zip", size=1, sha256="", verdict="archive", reason="", received_at="")
    assert old.told_full is False and old.message.startswith("a.zip is a packed file.")
