# SPDX-License-Identifier: Apache-2.0
"""F01 evidence cases: each states the correct outcome, so a failure here is a gateway defect.

Synthetic files only. The background index scan is stopped so that every interleaving is chosen here.
"""

import errno
import os
import stat
import threading

import pytest
from sqlalchemy import select

from onemind_core.files import paths
from onemind_core.files.errors import FilesError
from onemind_core.files.index import IndexRow
from onemind_core.files.rename_undo import RenameRow

from files_support import ADULT, OWNER, files_root, files_settings, mkdir, ok, upload  # noqa: F401
from test_files_rename_undo import box, file, move, person, renames, selected  # noqa: F401
from test_sync_transfer import sync_up

WAIT_S = 20


@pytest.fixture
def quiet(box, renames):
    """The real gateway without its background scan, which could repair or disturb the index mid-test."""
    box.app.state.files_index_watcher.stop()
    return renames


@pytest.fixture
def renamed(quiet, monkeypatch):
    """Every filesystem rename the protected path performs, in order."""
    calls = []
    actual = paths.rename_noreplace

    def counted(parent, source, destination):
        actual(parent, source, destination)
        calls.append((source, destination))

    monkeypatch.setattr(paths, "rename_noreplace", counted)
    return calls


def history(box, path):
    got = ok(box.get("/v1/sync/versions", headers=OWNER, params={"root": "shared", "path": path}))
    return got["id"], [v["id"] for v in got["versions"]]


def synced(box, path, data):
    ok(sync_up(box, OWNER, "shared", path, data, None))
    file_id, versions = history(box, path)
    assert versions
    return file_id, versions


def refusal(call):
    with pytest.raises(FilesError) as raised:
        call()
    return raised.value.status, raised.value.reason


def test_a_move_overlapped_by_another_rename_keeps_its_id_and_history(box, quiet, monkeypatch):
    files, p = quiet.files, person(quiet)
    shared = files.settings.root / "shared"
    mkdir(box, OWNER, "shared", "/a")
    mkdir(box, OWNER, "shared", "/b")
    ok(upload(box, OWNER, "shared", "/", "before.txt", b"another file"), 204)

    # Control: the same move and listing with nothing overlapping.
    control = synced(box, "/a/control", b"control contents")
    files.move(p, "shared", "/a/control", "shared", "/b/control")
    files.list(p, "shared", "/b")
    assert history(box, "/b/control") == control

    original = synced(box, "/a/x", b"contents of x")
    walked, resume, errors = threading.Event(), threading.Event(), []
    real_walk = files.index._walk

    def paused(*args, **kwargs):
        seen = real_walk(*args, **kwargs)
        if threading.current_thread() is mover:
            walked.set()
            if not resume.wait(WAIT_S):
                raise TimeoutError("the overlapping rename did not finish")
        return seen

    def move_x():
        try:
            files.move(p, "shared", "/a/x", "shared", "/b/x")
        except Exception as exc:  # reported in the test's own thread
            errors.append(exc)

    mover = threading.Thread(target=move_x)
    monkeypatch.setattr(files.index, "_walk", paused)
    mover.start()
    try:
        assert walked.wait(WAIT_S)
        assert move(quiet, selected(quiet))["entry"]["path"] == "/after.txt"
    finally:
        resume.set()
        mover.join(WAIT_S)
    assert not mover.is_alive() and errors == []
    assert (shared / "b" / "x").read_bytes() == b"contents of x" and not (shared / "a" / "x").exists()
    assert (shared / "after.txt").read_bytes() == b"another file"

    files.list(p, "shared", "/b")
    found = history(box, "/b/x")
    files.list(p, "shared", "/a")
    with quiet.db.session() as db:
        old = db.get(IndexRow, original[0])
        print("OBSERVED", {"original": original, "after_listing_b": found,
                           "original_row": (old.path, "deleted" if old.deleted else "live")})
    assert found == original


def test_a_failed_final_transaction_keeps_the_id_when_the_new_name_is_read_first(box, quiet, renamed, monkeypatch):
    index, p = quiet.files.index, person(quiet)
    original = synced(box, "/before.txt", b"file contents")
    token = selected(quiet)
    record = index.record_shared_rename
    failures = []

    def fail_once(*args):
        if not failures:
            failures.append(1)
            raise RuntimeError("synthetic failure of the final transaction")
        return record(*args)

    monkeypatch.setattr(index, "record_shared_rename", fail_once)
    assert refusal(lambda: move(quiet, token)) == (503, "rename_unconfirmed")
    assert failures == [1] and renamed == [("before.txt", "after.txt")]

    seen = quiet.files.stat(p, "shared", "/after.txt")["id"]
    found = history(box, "/after.txt")
    retry = refusal(lambda: move(quiet, token))
    after = quiet.files.settings.root / "shared" / "after.txt"
    print("OBSERVED", {"original": original, "stat_id": seen, "found": found, "retry": retry, "renames": renamed})
    assert retry == (503, "rename_unconfirmed") and renamed == [("before.txt", "after.txt")]
    assert after.read_bytes() == b"file contents" and not after.with_name("before.txt").exists()
    assert (seen, found) == (original[0], original)


def test_an_unindexed_save_before_selection_keeps_the_id_and_history(box, quiet, tmp_path):
    p, shared = person(quiet), quiet.files.settings.root / "shared"

    def save_without_index(name):
        # What a WebDAV, upload or office save leaves between publishing its new inode and indexing it.
        staged, target = tmp_path / f"staged-{name}", shared / name
        staged.write_bytes(b"newly saved contents")
        old = target.stat().st_ino
        os.replace(staged, target)
        assert target.stat().st_ino != old

    # Control: the same save, then the ordinary index update.
    control = synced(box, "/control.txt", b"control contents")
    save_without_index("control.txt")
    quiet.files.stat(p, "shared", "/control.txt")
    assert history(box, "/control.txt") == control

    original = synced(box, "/before.txt", b"file contents")
    save_without_index("before.txt")
    entry = move(quiet, selected(quiet))["entry"]
    found = history(box, "/after.txt")
    print("OBSERVED", {"original": original, "rename_id": entry["id"], "found": found})
    assert (shared / "after.txt").read_bytes() == b"newly saved contents" and not (shared / "before.txt").exists()
    assert (entry["id"], found) == (original[0], original)


def test_an_unconfirmed_undo_is_never_repeated_and_both_files_survive(quiet, file, renamed, monkeypatch):
    p, after = person(quiet), file.with_name("after.txt")
    receipt = move(quiet, selected(quiet))["undo_receipt"]
    fsync, failures = os.fsync, []

    def fail_directory_sync_once(fd):
        if not failures and stat.S_ISDIR(os.fstat(fd).st_mode):
            failures.append(1)
            raise OSError(errno.EIO, "synthetic fsync error")
        return fsync(fd)

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", fail_directory_sync_once)
        first = refusal(lambda: quiet.undo(p, receipt, "undo-1"))
    assert failures == [1] and first == (503, "rename_unconfirmed")
    assert file.read_bytes() == b"file contents" and not after.exists()

    after.write_bytes(b"different synthetic file")
    inodes = file.stat().st_ino, after.stat().st_ino
    same_key = refusal(lambda: quiet.undo(p, receipt, "undo-1"))
    fresh_key = refusal(lambda: quiet.undo(p, receipt, "undo-2"))
    print("OBSERVED", {"first": first, "same_key": same_key, "fresh_key": fresh_key, "renames": renamed})
    assert same_key == (503, "rename_unconfirmed") and fresh_key == (409, "undo_used")
    assert renamed == [("before.txt", "after.txt"), ("after.txt", "before.txt")]
    assert (file.stat().st_ino, after.stat().st_ino) == inodes
    assert file.read_bytes() == b"file contents" and after.read_bytes() == b"different synthetic file"


def test_becoming_a_guest_after_selection_refuses_the_submit(quiet, file, renamed, tmp_path):
    tokens = quiet.files.gw.tokens
    copy = tmp_path / "synthetic-tokens.yaml"
    before = tokens.path.read_text()
    demoted = before.replace("{id: adult, kind: person, role: adult}", "{id: adult, kind: person, role: guest}")
    assert demoted != before
    copy.write_text(before)
    tokens.path = copy  # this test's own copy; the example file is never written

    adult = person(quiet, "adult")
    token = selected(quiet, adult)
    inode = file.stat().st_ino
    copy.write_text(demoted)
    assert quiet.files.shares.current_role(adult.id) == "guest"

    refused = refusal(lambda: move(quiet, token, adult))
    with quiet.db.session() as db:
        rows = len(db.scalars(select(RenameRow)).all())
    print("OBSERVED", {"refused": refused, "reservations": rows, "renames": renamed})
    assert refused[0] == 403 and rows == 0 and renamed == []
    assert file.stat().st_ino == inode and file.read_bytes() == b"file contents"
    assert not file.with_name("after.txt").exists()
