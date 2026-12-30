# SPDX-License-Identifier: Apache-2.0
"""F01: who a file is after an unconfirmed rename or Undo, and after a save the index has not seen yet."""

import errno
import os
import stat

import pytest
from sqlalchemy import select

from onemind_core.files.rename_undo import RenameRow, SharedRenames

from files_support import ADULT, OWNER, files_root, files_settings, ok, upload  # noqa: F401
from test_files_rename_overlap import live
from test_files_rename_undo import box, file, move, person, renames, selected  # noqa: F401
from test_files_rename_undo_evidence import history, quiet, refusal, renamed, synced  # noqa: F401

UNCONFIRMED = (503, "rename_unconfirmed")


def fail_once(monkeypatch, quiet, failure, call):
    """Run `call` with one failure after the filesystem rename; it must report an unconfirmed result."""
    failed = []
    if failure == "transaction":
        def broken(*args):
            failed.append(1)
            raise RuntimeError("synthetic failure of the final transaction")
        patched = quiet.files.index, "record_shared_rename", broken
    else:
        fsync = os.fsync

        def broken(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                failed.append(1)
                raise OSError(errno.EIO, "synthetic fsync error")
            return fsync(fd)
        patched = os, "fsync", broken
    with monkeypatch.context() as patch:
        patch.setattr(*patched)
        assert refusal(call) == UNCONFIRMED
    assert failed == [1]


def restarted(quiet):
    """The same durable records with nothing remembered in memory."""
    quiet.files.index.settle = None
    return SharedRenames(quiet.files)


@pytest.mark.parametrize("read", ["stat", "list"])
@pytest.mark.parametrize("failure", ["transaction", "fsync"])
def test_the_first_read_after_an_unconfirmed_rename_keeps_the_identity(box, quiet, renamed, monkeypatch, failure, read):
    p = person(quiet)
    original = synced(box, "/before.txt", b"file contents")
    token = selected(quiet)
    fail_once(monkeypatch, quiet, failure, lambda: move(quiet, token))
    again = restarted(quiet)
    if read == "stat":
        assert again.files.stat(p, "shared", "/after.txt")["id"] == original[0]
    else:
        assert [e["id"] for e in again.files.list(p, "shared", "/")] == [original[0]]
    assert history(box, "/after.txt") == original and list(live(again)) == ["/after.txt"]
    # Knowing the file does not confirm the operation: no receipt, no result, no second rename.
    assert refusal(lambda: move(again, token)) == UNCONFIRMED and renamed == [("before.txt", "after.txt")]
    with again.db.session() as db:
        assert db.scalars(select(RenameRow)).one().renamed is None


@pytest.mark.parametrize("change", ["another file", "same inode, changed since"])
def test_a_different_file_at_the_new_name_gets_no_history(box, quiet, tmp_path, monkeypatch, change):
    original = synced(box, "/before.txt", b"file contents")
    token = selected(quiet)
    fail_once(monkeypatch, quiet, "transaction", lambda: move(quiet, token))
    after = quiet.files.settings.root / "shared" / "after.txt"
    if change == "another file":
        (tmp_path / "other").write_bytes(b"file contents")
        os.replace(tmp_path / "other", after)
    else:  # what a reused inode number looks like: the same number, another change time
        after.write_bytes(b"other content")
    quiet.files.stat(person(quiet), "shared", "/after.txt")
    file_id, versions = history(box, "/after.txt")
    assert file_id != original[0] and versions == []


def test_a_new_file_at_the_old_name_does_not_inherit_the_renamed_one(box, quiet, monkeypatch):
    original = synced(box, "/before.txt", b"file contents")
    token = selected(quiet)
    fail_once(monkeypatch, quiet, "transaction", lambda: move(quiet, token))
    ok(upload(box, OWNER, "shared", "/", "before.txt", b"new file"), 204)
    file_id, versions = history(box, "/before.txt")
    assert file_id != original[0] and versions == []
    assert history(box, "/after.txt") == original
    shared = quiet.files.settings.root / "shared"
    assert (shared / "before.txt").read_bytes() == b"new file" and (shared / "after.txt").read_bytes() == b"file contents"


@pytest.mark.parametrize("failure", ["transaction", "fsync"])
def test_an_unconfirmed_undo_keeps_the_identity_and_stays_unconfirmed(box, quiet, renamed, monkeypatch, failure):
    p = person(quiet)
    original = synced(box, "/before.txt", b"file contents")
    receipt = move(quiet, selected(quiet))["undo_receipt"]
    fail_once(monkeypatch, quiet, failure, lambda: quiet.undo(p, receipt, "undo-1"))
    again = restarted(quiet)
    assert again.files.stat(p, "shared", "/before.txt")["id"] == original[0]
    assert history(box, "/before.txt") == original and list(live(again)) == ["/before.txt"]
    assert refusal(lambda: again.undo(p, receipt, "undo-1")) == UNCONFIRMED
    assert refusal(lambda: again.undo(p, receipt, "undo-2")) == (409, "undo_used")
    assert renamed == [("before.txt", "after.txt"), ("after.txt", "before.txt")]


def test_a_new_rename_straight_after_an_unconfirmed_one_keeps_the_identity(box, quiet, monkeypatch):
    p = person(quiet)
    original = synced(box, "/before.txt", b"file contents")
    token = selected(quiet)
    fail_once(monkeypatch, quiet, "transaction", lambda: move(quiet, token))
    token = quiet.precondition(p, "shared", "/after.txt")
    entry = quiet.rename(p, "shared", "/after.txt", "third.txt", token, "rename-2")["entry"]
    assert entry["id"] == original[0] and history(box, "/third.txt") == original


def test_a_save_after_selection_is_refused_and_keeps_its_own_history(box, quiet, renamed, tmp_path):
    original = synced(box, "/before.txt", b"file contents")
    before = quiet.files.settings.root / "shared" / "before.txt"
    token = selected(quiet)
    (tmp_path / "staged").write_bytes(b"saved after selection")
    os.replace(tmp_path / "staged", before)
    revision = quiet.files.index.revision("shared")
    assert refusal(lambda: move(quiet, token)) == (409, None)
    with quiet.db.session() as db:
        assert db.scalars(select(RenameRow)).all() == []
    assert renamed == [] and quiet.files.index.revision("shared") == revision
    assert before.read_bytes() == b"saved after selection" and not before.with_name("after.txt").exists()
    quiet.files.stat(person(quiet), "shared", "/before.txt")
    assert history(box, "/before.txt") == original
