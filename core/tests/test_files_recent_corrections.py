# SPDX-License-Identifier: Apache-2.0
"""Gate regressions for the personal Files views."""

import os

from files_support import OWNER, fc, files_root, files_settings, mkdir, ok, rename, upload  # noqa: F401
from test_files_recent import recent
from test_search import search


def test_recent_keeps_content_times_when_folders_or_files_move(fc, clock):
    mkdir(fc, OWNER, "shared", "/Old")
    mkdir(fc, OWNER, "shared", "/Destination")
    for i in range(6):
        ok(upload(fc, OWNER, "shared", "/Old", f"content-{i}.txt", b"old"), 204)
    clock.advance(100)
    ok(upload(fc, OWNER, "shared", "/", "today.txt", b"new"), 204)
    before = recent(fc)["files"]
    clock.advance(100)
    rename(fc, OWNER, "shared", "/Old", "Renamed")
    ok(fc.post("/v1/files/ops", headers=OWNER, json={
        "op": "move", "root": "shared", "path": "/Renamed/content-0.txt", "to_path": "/Destination/content-0.txt",
    }))
    after = recent(fc)["files"]
    assert [(f["id"], f["changed_at"]) for f in after] == [(f["id"], f["changed_at"]) for f in before]
    assert [f["name"] for f in after] == [f["name"] for f in before]
    paths = {f["name"]: f["path"] for f in after}
    assert paths["content-0.txt"] == "/Destination/content-0.txt"
    assert paths["content-1.txt"] == "/Renamed/content-1.txt"
    clock.advance(100)
    ok(upload(fc, OWNER, "shared", "/Renamed", "content-1.txt", b"updated", overwrite=True), 204)
    assert recent(fc)["files"][0]["path"] == "/Renamed/content-1.txt"


def test_recent_lists_and_paginates_preexisting_files_after_clock_moves_back(fc, clock):
    ok(upload(fc, OWNER, "shared", "/", "earlier.txt", b"a"), 204)
    clock.advance(24 * 60 * 60)
    ok(upload(fc, OWNER, "shared", "/", "made-ahead.txt", b"b"), 204)
    clock.advance(-2 * 24 * 60 * 60)
    top = recent(fc, limit=1)
    assert [row["name"] for row in top["files"]] == ["made-ahead.txt"]
    assert top["next_cursor"]
    bottom = recent(fc, limit=1, cursor=top["next_cursor"])
    assert [row["name"] for row in bottom["files"]] == ["earlier.txt"]
    assert bottom["next_cursor"] is None


def test_recent_and_search_omit_system_artifacts_but_folder_lists_keep_them(fc):
    hidden_artifacts = [".DS_Store", "._letter.txt", "Thumbs.db", "desktop.ini", ".~lock.letter.odt#", "~$letter.docx"]
    regular = {"letter.txt", ".personal-letter.txt"}
    for name in [*hidden_artifacts, *sorted(regular)]:
        ok(upload(fc, OWNER, "shared", "/", name, b"example"), 204)
    mkdir(fc, OWNER, "shared", "/.Trash-1000")
    ok(upload(fc, OWNER, "shared", "/.Trash-1000", "trashed-letter.txt", b"in trash"), 204)

    params = {"root": "shared", "path": "/"}
    files = ok(fc.get("/v1/files/list", headers=OWNER, params=params))
    assert {row["name"] for row in files if row["hidden"]} == {
        *hidden_artifacts, ".Trash-1000", ".personal-letter.txt",
    }
    assert {row["name"] for row in files if not row["hidden"]} == {"letter.txt"}
    assert fc.get("/v1/files/download", headers=OWNER, params={**params, "path": "/Thumbs.db"}).content == b"example"
    assert {row["name"] for row in recent(fc)["files"]} == regular
    assert {row["title"] for row in search(fc, OWNER, "letter", types="file")["hits"]} == regular
    for query in ("Thumbs", "desktop", "store", "Trash"):
        assert search(fc, OWNER, query, types="file")["hits"] == []


def test_files_views_use_the_same_integer_nanosecond_timestamp(fc, files_root):
    ok(upload(fc, OWNER, "shared", "/", "timing-report.txt", b"example"), 204)
    stamp = 1_800_000_000_000_001_999
    os.utime(files_root / "shared" / "timing-report.txt", ns=(stamp, stamp))
    params = {"root": "shared", "path": "/timing-report.txt"}
    entry = ok(fc.get("/v1/files/stat", headers=OWNER, params=params))
    [hit] = search(fc, OWNER, "timing-report", types="file")["hits"]
    [discovered] = recent(fc)["files"]
    assert entry["mtime"] == hit["modified_at"] == discovered["mtime"] == "2027-01-15T08:00:00.000001Z"
