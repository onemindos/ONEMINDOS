# SPDX-License-Identifier: Apache-2.0
"""nas-root-scan (#720): poll-based change detection and safe rules for `net:` roots.

A local fixture tree stands in for a mounted NAS share (the real-NAS check is device proof, see
the issue). Covered: mtime+size compare with hashing only on change, the rate cap, NAS system
folders ignored, name problems listed (never renamed), database and app-data folders refused,
writes refused while the mount is not there, OneMind's own writes indexed at once, and the routes.
"""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import ADULT, AGENT, OWNER
from onemind_core.app import create_app
from onemind_core.files.errors import FilesError
from onemind_core.files.netscan import MARKER, NetScans, RateCap, scan_tree
from onemind_core.files.settings import FilesSettings


def write(p: Path, data: bytes = b"x") -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


@pytest.fixture
def base(tmp_path: Path) -> Path:
    b = tmp_path / "net"
    write(b / "nas1" / "Photos" / "a.jpg", b"aaa")
    write(b / "nas1" / "Docs" / "b.txt", b"bbb")
    return b


def scans(base: Path, tmp_path: Path, **kw) -> NetScans:
    return NetScans(base, interval_s=600, ops_per_s=0, state_dir=tmp_path / "state", **kw)


def test_unchanged_files_are_not_hashed_again_and_changes_are_reported(base, tmp_path):
    ns = scans(base, tmp_path)
    first = ns.scan("nas1")
    assert first["added"] == ["Docs/b.txt", "Photos/a.jpg"] and first["hashed"] == 2 and first["files"] == 2
    again = ns.scan("nas1")
    assert again["hashed"] == 0 and again["added"] == again["changed"] == again["removed"] == []

    write(base / "nas1" / "Docs" / "b.txt", b"bbb, edited from a Mac")
    st = (base / "nas1" / "Photos" / "a.jpg").stat()
    os.utime(base / "nas1" / "Photos" / "a.jpg", ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
    second = ns.scan("nas1")
    # both were hashed (mtime moved), but only the one whose content changed is reported
    assert second["changed"] == ["Docs/b.txt"] and second["hashed"] == 2 and second["added"] == []

    write(base / "nas1" / "Docs" / "gone.txt", b"")
    assert ns.scan("nas1")["added"] == ["Docs/gone.txt"]
    (base / "nas1" / "Docs" / "gone.txt").unlink()
    third = ns.scan("nas1")
    assert third["removed"] == ["Docs/gone.txt"] and third["changed"] == [] and third["hashed"] == 0


def test_a_restart_keeps_the_snapshot_so_nothing_is_hashed_again(base, tmp_path):
    scans(base, tmp_path).scan("nas1")
    later = scans(base, tmp_path).scan("nas1")
    assert later["hashed"] == 0 and later["added"] == []


def test_nas_system_folders_are_ignored(base, tmp_path):
    for junk in ("#recycle/old.txt", "@eaDir/a.jpg/SYNOPHOTO_THUMB_M.jpg", ".snapshot/hourly.0/b.txt",
                 "Photos/@eaDir/thumb.jpg", ".Trash-1000/files/x", "$RECYCLE.BIN/y"):
        write(base / "nas1" / junk)
    out = scans(base, tmp_path).scan("nas1")
    assert out["added"] == ["Docs/b.txt", "Photos/a.jpg"]


def test_name_problems_are_warnings_and_nothing_is_renamed(base, tmp_path):
    root = base / "nas1"
    write(root / "Docs" / 'what?.txt')
    write(root / "Docs" / "trailing. ")
    os.symlink("/etc", root / "Docs" / "elsewhere")
    write(root / "Docs" / "Report.txt")
    clash = not (root / "Docs" / "report.txt").exists()  # macOS test folders ignore case
    if clash:
        write(root / "Docs" / "report.txt")
    out = scans(base, tmp_path).scan("nas1")
    kinds = {(w["kind"], w["path"]) for w in out["warnings"]}
    assert ("illegal_name", "Docs/what?.txt") in kinds and ("illegal_name", "Docs/trailing. ") in kinds
    assert ("symlink", "Docs/elsewhere") in kinds
    assert not any(p.startswith("Docs/elsewhere/") for p in out["added"])  # never followed
    if clash:
        assert ("case_clash", "Docs/Report.txt") in kinds or ("case_clash", "Docs/report.txt") in kinds
    assert (root / "Docs" / "what?.txt").exists()  # listed, not renamed


def test_database_and_app_data_folders_are_refused(base, tmp_path):
    write(base / "pg" / "PG_VERSION", b"16\n")
    write(base / "appdata" / "x")
    ns = scans(base, tmp_path)
    for rid, reason in (("pg", "database_folder"), ("appdata", "app_data_folder")):
        with pytest.raises(FilesError) as e:
            ns.scan(rid)
        assert e.value.status == 409 and e.value.reason == reason
    # inside a root: skipped and listed, never indexed
    write(base / "nas1" / "Backups" / "db" / "app.sqlite-wal")
    write(base / "nas1" / "@appstore" / "pkg" / "conf")
    out = ns.scan("nas1")
    assert not any(p.startswith(("Backups/db/", "@appstore/")) for p in out["added"])
    kinds = {(w["kind"], w["path"]) for w in out["warnings"]}
    assert ("database_folder", "Backups/db") in kinds and ("app_data_folder", "@appstore") in kinds


def test_no_scan_or_write_while_the_mount_is_not_there(base, tmp_path, monkeypatch):
    ns = scans(base, tmp_path)
    ns.scan("nas1")
    write(base / "down" / MARKER)
    assert ns.mount_state("down") == "not_mounted"
    for call in (lambda: ns.scan("down"), lambda: ns.require_writable("down")):
        with pytest.raises(FilesError) as e:
            call()
        assert e.value.status == 409 and e.value.reason == "not_mounted"

    real = os.scandir

    def dead(path="."):
        if str(path).startswith(str(base / "nas1")):
            raise OSError(116, "Stale file handle")
        return real(path)

    monkeypatch.setattr(os, "scandir", dead)
    assert ns.mount_state("nas1") == "failing"
    with pytest.raises(FilesError) as e:
        ns.require_writable("nas1")
    assert e.value.reason == "mount_failing"
    st = ns.status("nas1")
    assert st["state"] == "failing" and st["files"] == 2  # the last good scan is still shown


def test_a_onemind_write_shows_at_once_and_is_not_a_change_on_the_next_scan(base, tmp_path):
    ns = scans(base, tmp_path)
    ns.scan("nas1")
    write(base / "nas1" / "Docs" / "new.txt", b"made in OneMind")
    entry = ns.record_write("nas1", "Docs/new.txt")
    assert entry["path"] == "Docs/new.txt" and len(entry["sha256"]) == 64
    assert ns.status("nas1")["files"] == 3
    nxt = ns.scan("nas1")
    assert nxt["added"] == [] and nxt["hashed"] == 0
    with pytest.raises(FilesError):
        ns.record_write("nas1", "../outside.txt")


def test_the_rate_cap_spaces_out_requests_to_the_nas():
    t = [0.0]
    slept: list[float] = []

    def sleep(s: float) -> None:
        slept.append(s)
        t[0] += s

    cap = RateCap(10, clock=lambda: t[0], sleep=sleep)
    for _ in range(31):
        cap.tick()
    assert sum(slept) == pytest.approx(3.0, abs=0.11)


def test_scan_tree_counts_rate_capped_operations(base):
    ticks = []

    class Count:
        def tick(self):
            ticks.append(1)

    _, out = scan_tree(base / "nas1", {}, Count())
    assert out["files"] == 2 and len(ticks) >= 5  # 3 folder listings + 2 hash reads at least


# ---- routes ------------------------------------------------------------------------------------

@pytest.fixture
def nc(settings, clock, executor, tmp_path, base):
    fs = FilesSettings(root=tmp_path / "files", min_free_bytes=0, net_base=base, net_scan_interval_s=0)
    s = replace(settings, sections={**settings.sections, "files": fs})
    with TestClient(create_app(s, clock=clock, executor=executor)) as c:
        yield c


def test_routes_list_scan_now_and_status(nc, base):
    write(base / "down" / MARKER)
    roots = nc.get("/v1/files/net", headers=ADULT).json()["roots"]
    assert [(r["id"], r["root"], r["state"]) for r in roots] == [("down", "net:down", "not_mounted"),
                                                                ("nas1", "net:nas1", "mounted")]
    assert roots[1]["last_scan_at"] is None and roots[1]["freshness"] == "up to 10 minutes old"
    r = nc.post("/v1/files/net/nas1/scan", headers=OWNER)
    assert r.status_code == 200, r.text
    assert r.json()["added"] == ["Docs/b.txt", "Photos/a.jpg"]
    st = nc.get("/v1/files/net/nas1/scan", headers=ADULT).json()
    assert st["files"] == 2 and st["last_scan_at"] and st["max_age_minutes"] == 10
    assert nc.post("/v1/files/net/down/scan", headers=OWNER).json()["reason"] == "not_mounted"
    assert nc.get("/v1/files/net/missing/scan", headers=OWNER).status_code == 404
    assert nc.get("/v1/files/net/..%2Fetc/scan", headers=OWNER).status_code == 404
    assert nc.get("/v1/files/net", headers=AGENT).status_code == 403
