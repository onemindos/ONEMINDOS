# SPDX-License-Identifier: Apache-2.0
"""F01 Shared rename with synthetic files and the gateway's real database and access checks."""

import errno
import os
import sys
import threading

import pytest
from sqlalchemy import select

from onemind_core.auth import Principal
from onemind_core.files import paths
from onemind_core.files.errors import FilesError
from onemind_core.files.rename_undo import SHARED, RenameRow, SharedRenames

from files_support import ADULT, OWNER, audit_events, files_root, files_settings, mkdir, ok, rename, upload  # noqa: F401
from test_files_shares import make_share
from test_files_webdav import box, dav, new_password  # noqa: F401
from test_sync_transfer import sync_up


@pytest.fixture
def renames(box, monkeypatch):
    if sys.platform != "linux":
        # Exercise the gateway protocol locally. The actual Linux syscall has separate coverage.
        def simulated(parent, source, destination):
            if paths.exists_at(parent, destination):
                raise FileExistsError(errno.EEXIST, "destination exists")
            os.rename(source, destination, src_dir_fd=parent, dst_dir_fd=parent)

        monkeypatch.setattr(paths, "rename_noreplace", simulated)
    return SharedRenames(box.app.state.files_service)


@pytest.fixture
def file(box, renames):
    ok(upload(box, OWNER, "shared", "/", "before.txt", b"file contents"), 204)
    return renames.files.settings.root / "shared" / "before.txt"


def person(service, role="owner"):
    return next(p for p in service.files.gw.tokens.principals() if p.role == role)


def selected(service, p=None):
    return service.precondition(p or person(service), "shared", "/before.txt")


def move(service, token, p=None, *, key="rename-1", name="after.txt"):
    return service.rename(p or person(service), "shared", "/before.txt", name, token, key)


@pytest.mark.skipif(sys.platform != "linux", reason="Debian renameat2 semantics need a Linux filesystem")
@pytest.mark.parametrize("existing", [None, "file", "folder", "link"])
def test_kernel_never_replaces_a_destination(tmp_path, existing):
    src, dst = tmp_path / "a", tmp_path / "b"
    src.write_bytes(b"original")
    if existing == "file":
        dst.write_bytes(b"destination")
    elif existing == "folder":
        dst.mkdir()
    elif existing == "link":
        dst.symlink_to("missing")
    parent = os.open(tmp_path, paths.O_DIR)
    try:
        if existing is None:
            paths.rename_noreplace(parent, "a", "b")
            assert dst.read_bytes() == b"original" and not src.exists()
        else:
            before = dst.lstat().st_ino
            with pytest.raises(FileExistsError):
                paths.rename_noreplace(parent, "a", "b")
            assert src.read_bytes() == b"original" and dst.lstat().st_ino == before
    finally:
        os.close(parent)


def test_unsupported_kernel_leaves_everything_intact(renames, file, monkeypatch):
    def unsupported(*args):
        raise OSError(errno.EOPNOTSUPP, "unsupported")

    monkeypatch.setattr(paths, "rename_noreplace", unsupported)
    with pytest.raises(FilesError, match="does not support"):
        move(renames, selected(renames))
    assert file.read_bytes() == b"file contents" and not file.with_name("after.txt").exists()


def test_no_kernel_entry_point_has_no_fallback(tmp_path, monkeypatch):
    (tmp_path / "a").write_bytes(b"original")
    monkeypatch.setattr(paths, "_RENAMEAT2", None)
    parent = os.open(tmp_path, paths.O_DIR)
    try:
        with pytest.raises(OSError) as raised:
            paths.rename_noreplace(parent, "a", "b")
        assert raised.value.errno == errno.ENOSYS
        assert (tmp_path / "a").read_bytes() == b"original" and not (tmp_path / "b").exists()
    finally:
        os.close(parent)


def test_destination_that_arrives_after_the_last_look_stays_intact(renames, file, monkeypatch):
    actual = paths.rename_noreplace

    def arrival(parent, source, destination):
        file.with_name(destination).write_bytes(b"new destination")
        actual(parent, source, destination)

    monkeypatch.setattr(paths, "rename_noreplace", arrival)
    with pytest.raises(FilesError, match="already exists"):
        move(renames, selected(renames))
    assert file.read_bytes() == b"file contents" and file.with_name("after.txt").read_bytes() == b"new destination"


def test_webdav_writer_and_rename_share_the_lock(box, renames, file, monkeypatch):
    cred = new_password(box, OWNER)
    inspected = threading.Event()
    original = paths.lstat_at

    def inspect(parent, name):
        if name == "dav-note":
            def try_rename_lock():
                if renames.files._lock.acquire(blocking=False):
                    renames.files._lock.release()
                else:
                    inspected.set()

            probe = threading.Thread(target=try_rename_lock)
            probe.start()
            probe.join(5)
        return original(parent, name)

    # Force WebDAV into the existing-file branch, inside its FilesService's lock.
    file.with_name("dav-note").write_bytes(b"first")
    monkeypatch.setattr(paths, "lstat_at", inspect)
    ok(dav(box, "PUT", "/dav/Shared/dav-note", cred, content=b"second"), 204)
    assert inspected.is_set()
    assert move(renames, selected(renames))["entry"]["path"] == "/after.txt"


def test_stale_walk_and_source_name_reuse_keep_the_original_versions(box, renames, monkeypatch):
    index = renames.files.index
    ok(sync_up(box, OWNER, "shared", "/before.txt", b"first version", None))
    old_id = index.rows("shared", ["/before.txt"])["/before.txt"].file_id
    old_versions = ok(box.get("/v1/sync/versions", headers=OWNER,
                              params={"root": "shared", "path": "/before.txt"}))["versions"]
    assert old_versions
    old_walk = index._walk
    selection = selected(renames)

    def overlap(*args, **kwargs):
        seen = old_walk(*args, **kwargs)
        monkeypatch.setattr(index, "_walk", old_walk)
        assert move(renames, selection)["entry"]["id"] == old_id
        ok(upload(box, OWNER, "shared", "/", "before.txt", b"different file"), 204)
        return seen

    monkeypatch.setattr(index, "_walk", overlap)
    with renames.files._space(SHARED) as folder:
        assert index.reconcile(folder, "shared", hash_max=0) == 0
    rows = index.rows("shared", ["/after.txt", "/before.txt"])
    assert rows["/after.txt"].file_id == old_id
    assert rows["/before.txt"].file_id != old_id
    versions = ok(box.get("/v1/sync/versions", headers=OWNER, params={"root": "shared", "path": "/after.txt"}))
    assert [v["id"] for v in versions["versions"]] == [v["id"] for v in old_versions]
    replacement = ok(box.get("/v1/sync/versions", headers=OWNER,
                             params={"root": "shared", "path": "/before.txt"}))
    assert replacement["versions"] == []


@pytest.mark.parametrize("role", ["owner", "adult"])
def test_undo_and_lost_replies_use_the_same_record(renames, file, role):
    p = person(renames, role)
    token = selected(renames, p)
    first = move(renames, token, p)
    assert move(renames, token, p) == first
    with pytest.raises(FilesError, match="different rename"):
        move(renames, token, p, name="different.txt")
    receipt = first["undo_receipt"]
    assert not file.exists() and file.with_name("after.txt").read_bytes() == b"file contents"
    restored = renames.undo(p, receipt, "undo-1")
    assert renames.undo(p, receipt, "undo-1") == restored
    assert restored["entry"]["id"] == first["entry"]["id"]
    with pytest.raises(FilesError, match="already been used"):
        renames.undo(p, receipt, "different-key")
    assert file.read_bytes() == b"file contents" and not file.with_name("after.txt").exists()


@pytest.mark.parametrize("change", ["edit", "replace", "reuse", "foreign", "expired", "revoked"])
def test_undo_refuses_a_receipt_that_no_longer_authorizes_this_operation(renames, file, change, clock, monkeypatch):
    p = person(renames)
    receipt = move(renames, selected(renames))["undo_receipt"]
    after = file.with_name("after.txt")
    if change == "edit":
        after.write_bytes(b"edited")
    elif change == "replace":
        after.rename(file.with_name("elsewhere.txt"))
        after.write_bytes(b"replacement")
    elif change == "reuse":
        file.write_bytes(b"different file")
    elif change == "foreign":
        p = person(renames, "adult")
    elif change == "expired":
        clock.advance(301)
    elif change == "revoked":
        monkeypatch.setattr(renames.files.shares, "current_role", lambda _: "guest")
    before = sorted((f.name, f.read_bytes()) for f in file.parent.iterdir())
    with pytest.raises(FilesError):
        renames.undo(p, receipt, "undo-1")
    assert sorted((f.name, f.read_bytes()) for f in file.parent.iterdir()) == before


def test_replacing_the_selected_source_before_submit_does_not_rename_it(renames, file):
    token = selected(renames)
    file.rename(file.with_name("elsewhere.txt"))
    file.write_bytes(b"different file")
    with pytest.raises(FilesError, match="has changed"):
        move(renames, token)
    assert file.read_bytes() == b"different file" and not file.with_name("after.txt").exists()


def test_a_share_link_stays_invalid_when_undo_restores_the_name(box, renames, file, clock, settings):
    p = person(renames)
    link = make_share(box, OWNER, clock, [{"root": "shared", "path": "/before.txt"}])
    download = f"{link['one_time']['path']}/items/0"
    assert box.get(download).content == b"file contents"
    change = move(renames, selected(renames))
    assert box.get(download).status_code == 404
    renames.undo(p, change["undo_receipt"], "undo-1")
    assert file.read_bytes() == b"file contents" and box.get(download).status_code == 404
    events = [e for e in audit_events(settings) if change["operation_id"] in repr(e)]
    assert events and not any(secret in repr(events) for secret in (
        "before.txt", "after.txt", change["undo_receipt"], str(file.parent),
    ))


def test_post_commit_error_preserves_the_reserved_operation(renames, file, monkeypatch):
    token = selected(renames)

    def fail(*args):
        raise OSError(errno.EIO, "synthetic fsync error")

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", fail)
        with pytest.raises(FilesError, match="could not be confirmed"):
            move(renames, token)
    file.write_bytes(b"different file")
    with pytest.raises(FilesError, match="could not be confirmed"):
        move(renames, token)
    assert file.read_bytes() == b"different file" and file.with_name("after.txt").read_bytes() == b"file contents"
    with renames.db.session() as db:
        row = db.scalars(select(RenameRow)).one()
        assert row.original["destination"] == "/after.txt"
        assert row.observation["operation"] == "rename" and row.renamed is None


def test_existing_approval_paths_and_people_without_rights(box, renames, file, monkeypatch):
    p = person(renames)
    home = f"home:{p.id}"
    with pytest.raises(FilesError, match="write access to Shared"):
        renames.precondition(p, home, "/before.txt")
    with pytest.raises(FilesError, match="write access to Shared"):
        selected(renames, Principal(id=p.id, kind="agent", role="agent"))
    for role in ("child", "teen", "guest"):
        with monkeypatch.context() as patch:
            patch.setattr(renames.files.shares, "current_role", lambda _: role)
            with pytest.raises(FilesError, match="may not change"):
                selected(renames)
    ok(upload(box, OWNER, home, "/", "before.txt", b"private file"), 204)
    ok(box.post("/v1/files/ops", headers=OWNER,
                json={"op": "rename", "root": home, "path": "/before.txt", "name": "after.txt"}), 202)
    mkdir(box, ADULT, "shared", "/folder")
    ok(upload(box, ADULT, "shared", "/folder", "inside.txt", b"inside"), 204)
    old = renames.files.index.rows("shared", ["/folder/inside.txt"])["/folder/inside.txt"].file_id
    with pytest.raises(FilesError, match="select a regular file"):
        renames.precondition(p, "shared", "/folder")
    with pytest.raises(FilesError, match="invalid path"):
        move(renames, selected(renames), name="folder/after.txt")
    old_walk = renames.files.index._walk

    def walk(*args, **kwargs):
        if args[1] == ("renamed-folder",):
            assert not renames.files._lock._is_owned()
        return old_walk(*args, **kwargs)

    monkeypatch.setattr(renames.files.index, "_walk", walk)
    rename(box, ADULT, "shared", "/folder", "renamed-folder")
    assert renames.files.index.rows("shared", ["/renamed-folder/inside.txt"])["/renamed-folder/inside.txt"].file_id == old
