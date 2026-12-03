# SPDX-License-Identifier: Apache-2.0
"""BAK-04 reads the built-in Snapper timeline and copies a version into a person's space."""

import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from onemind_core.files.access import Root
from onemind_core.files.settings import FilesSettings
from onemind_core.files.store import new_id

from files_support import ADULT, AGENT, GUEST, OWNER, audit_events, fc, files_root, mkdir, ok, upload  # noqa: F401


@pytest.fixture
def snapshots(tmp_path):
    return tmp_path / "snapshots"


@pytest.fixture
def files_settings(files_root, snapshots):
    return FilesSettings(root=files_root, min_free_bytes=0, snapshots_dir=snapshots)


def snapshot(files_root, snapshots, number=2, *, cleanup="timeline", include_files=True):
    entry = snapshots / str(number)
    entry.mkdir(parents=True)
    (entry / "info.xml").write_text(
        f"<snapshot><type>single</type><num>{number}</num><date>2026-11-21 03:00:00</date>"
        f"<cleanup>{cleanup}</cleanup></snapshot>"
    )
    copy = entry / "snapshot" / "files"
    if include_files:
        shutil.copytree(files_root, copy, symlinks=True)
    else:
        copy.parent.mkdir()
    return copy


def versions(c, root="shared", path="/notes.txt", headers=ADULT):
    return c.get("/v1/files/versions", params={"root": root, "path": path}, headers=headers)


def restore(c, version, root="shared", path="/notes.txt", headers=ADULT, **kw):
    return c.post("/v1/files/ops", headers=headers, json={"op": "restore_version", "root": root, "path": path,
                                                         "version": version, **kw})


def test_member_restores_an_earlier_version_without_overwriting(fc, files_root, snapshots, settings):
    root, path = "home:adult", "/notes.txt"
    ok(upload(fc, ADULT, root, "/", "notes.txt", b"old\n"), 204)
    snapshot(files_root, snapshots, 1)
    snapshot(files_root, snapshots, 2)
    ok(upload(fc, ADULT, root, "/", "notes.txt", b"new\n", overwrite=True), 204)

    stat = ok(fc.get("/v1/files/stat", params={"root": root, "path": path}, headers=ADULT))
    assert stat["versions_available"] is True
    history = ok(versions(fc, root, path))
    assert history["enabled"] and history["exists"]
    [prior] = history["versions"]  # identical earlier copies collapse to the newest point
    version = prior["version"]
    assert version.startswith("snapper-2-20261121T030000Z-")
    assert prior["cadence"] == "timeline" and prior["size"] == 4

    for headers in (OWNER, AGENT):
        assert versions(fc, root, path, headers).status_code == 403
        assert restore(fc, version, root, path, headers).status_code == 403
    copy = ok(restore(fc, version, root, path))
    assert copy["restored_from"] == version
    assert copy["name"] == "notes (version 2026-11-21 03.00 UTC).txt"
    home = next((files_root / "home").iterdir())
    assert (home / copy["name"]).read_bytes() == b"old\n"
    assert (home / "notes.txt").read_bytes() == b"new\n"
    assert restore(fc, version, root, path).status_code == 409
    assert restore(fc, version, root, path, to_path=path).status_code == 409

    ok(fc.post("/v1/files/ops", headers=ADULT, json={"op": "trash", "root": root, "path": path}))
    assert not ok(versions(fc, root, path))["exists"]
    assert ok(restore(fc, version, root, path))["path"] == path
    assert (home / "notes.txt").read_bytes() == b"old\n"
    assert len([e for e in audit_events(settings) if e["event"] == "files.version.restored"]) == 2


def test_only_timeline_copies_with_files_are_eligible(fc, files_root, snapshots):
    ok(upload(fc, OWNER, "shared", "/", "notes.txt", b"abc"), 204)
    snapshot(files_root, snapshots, 1, include_files=False)  # storage history before C1
    snapshot(files_root, snapshots, 2, cleanup="number")
    assert ok(versions(fc))["enabled"] is False
    assert restore(fc, "invalid").json()["reason"] == "invalid_version"
    assert restore(fc, "snapper-3-20260230T030000Z-0123456789abcdef").json()["reason"] == "invalid_version"

    capture = snapshot(files_root, snapshots, 3)
    (capture / "shared" / "link.txt").symlink_to(files_root / "shared" / "notes.txt")
    (files_root / "shared" / "notes.txt").write_bytes(b"xyz")
    [prior] = ok(versions(fc, headers=GUEST))["versions"]
    assert restore(fc, prior["version"], headers=GUEST).status_code == 403
    assert versions(fc, headers={}).status_code == 401
    assert ok(versions(fc, path="/link.txt"))["versions"] == []
    assert restore(fc, prior["version"], path="/link.txt").status_code in (403, 409)


def test_same_second_snapshot_number_reuse_rejects_stale_version(fc, files_root, snapshots):
    ok(upload(fc, ADULT, "shared", "/", "notes.txt", b"old"), 204)
    snapshot(files_root, snapshots)
    live = files_root / "shared" / "notes.txt"
    stamp = live.stat().st_mtime_ns
    live.write_bytes(b"new")
    os.utime(live, ns=(stamp, stamp))  # equal mtimes and sizes must not hide changed bytes
    [prior] = ok(versions(fc))["versions"]
    (snapshots / "2").rename(snapshots / "removed")
    snapshot(files_root, snapshots)  # same number and timestamp, different snapshot
    live.write_bytes(b"now")
    assert restore(fc, prior["version"]).status_code == 404
    [current] = ok(versions(fc))["versions"]
    assert current["version"] != prior["version"]
    copy = ok(restore(fc, current["version"]))
    assert (files_root / "shared" / copy["name"]).read_bytes() == b"new"


def test_restore_can_use_an_existing_folder_when_the_original_is_gone(fc, files_root, snapshots):
    mkdir(fc, ADULT, "shared", "/gone")
    ok(upload(fc, ADULT, "shared", "/gone", "notes.txt", b"old"), 204)
    snapshot(files_root, snapshots)
    ok(fc.post("/v1/files/ops", headers=ADULT, json={"op": "trash", "root": "shared", "path": "/gone"}))
    [prior] = ok(versions(fc, path="/gone/notes.txt"))["versions"]
    assert restore(fc, prior["version"], path="/gone/notes.txt").status_code == 404
    copy = ok(restore(fc, prior["version"], path="/gone/notes.txt", to_path="/restored.txt"))
    assert (files_root / "shared" / copy["name"]).read_bytes() == b"old"


def test_startup_with_unmounted_files_root_does_not_create_a_stage(fc, files_root, settings):
    assert not files_root.exists()
    assert all(e["event"] != "files.housekeeping.skipped" for e in audit_events(settings))


@pytest.fixture
def abandoned_stages(files_root):
    work = files_root / ".system" / "restore"
    work.mkdir(parents=True)
    stage = work / new_id("rst")
    stage.write_bytes(b"published")
    live = files_root / "shared" / "notes.txt"
    live.parent.mkdir()
    live.hardlink_to(stage)
    (work / new_id("rst")).write_bytes(b"abandoned")
    (work / new_id("rst")).symlink_to(live)
    return work, live


def test_startup_reaps_regular_stages_and_preserves_published_file(abandoned_stages, fc):
    work, live = abandoned_stages
    [untouched] = work.iterdir()
    assert untouched.is_symlink()
    assert live.read_bytes() == b"published"


@pytest.mark.parametrize(("race", "status", "reason"), [("name", 409, "exists"), ("quota", 413, "quota_exceeded"),
                                                      ("space", 413, "insufficient_space")])
def test_restore_rechecks_destination_and_reserves_space(fc, files_root, snapshots, monkeypatch, race, status, reason):
    svc = fc.app.state.files_service
    ok(upload(fc, ADULT, "shared", "/", "notes.txt", b"old"), 204)
    snapshot(files_root, snapshots)
    ok(upload(fc, ADULT, "shared", "/", "notes.txt", b"now", overwrite=True), 204)
    [prior] = ok(versions(fc))["versions"]
    version = prior["version"]
    if race == "quota":
        limit = svc.usage(Root("shared", None)) + 3  # exactly one more three-byte file fits
        monkeypatch.setattr(svc, "limit", lambda root: limit)
    if race == "space":
        monkeypatch.setattr(svc, "free_bytes", lambda: svc.settings.min_free_bytes + 5)
    copying, release = Event(), Event()
    copy = svc.versions._copy

    def pause_copy(*args):
        if race != "space":
            copy(*args)
        copying.set()
        assert release.wait(10)
        if race == "space":
            copy(*args)

    monkeypatch.setattr(svc.versions, "_copy", pause_copy)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(restore, fc, version, to_path="/restored.txt")
        try:
            assert copying.wait(5)
            if race == "name":
                mkdir(fc, ADULT, "shared", "/restored.txt")
            elif race == "quota":
                ok(upload(fc, ADULT, "shared", "/", "extra.txt", b"new"), 204)
            else:
                rejected = restore(fc, version, to_path="/second.txt")
        finally:
            release.set()
        result = pending.result(timeout=5)
    if race == "space":
        ok(result)
        result = rejected
    assert result.status_code == status and result.json()["reason"] == reason
    assert list((files_root / ".system" / "restore").iterdir()) == []
