# SPDX-License-Identifier: Apache-2.0
"""F01: only a proven identity keeps a history after an interrupted rename or Undo; anything else is detached."""

import errno
import os
from contextlib import contextmanager
from datetime import timedelta

import pytest
from sqlalchemy import select

from onemind_core.files import index as file_index
from onemind_core.files.errors import FilesError
from onemind_core.files.index import IndexRow
from onemind_core.files.rename_undo import RenameRow
from onemind_core.files.service import FilesService
from onemind_core.files.transfer import VersionRow

from files_support import ADULT, OWNER, files_root, files_settings, mkdir  # noqa: F401
from test_files_rename_first_access import SAVED, STOPPED, interrupted, points
from test_files_rename_overlap import live
from test_files_rename_undo import box, file, person, renames  # noqa: F401
from test_files_rename_undo_evidence import history, quiet, refusal, renamed, synced  # noqa: F401

operations = pytest.mark.parametrize("operation", ["rename", "undo"])
errors = pytest.mark.parametrize("error", [errno.EACCES, errno.EMFILE], ids=["EACCES", "EMFILE"])


class Case:
    """An interrupted rename or Undo inside /folder that nothing has looked at. `old` and `new` are its two names."""

    def __init__(self, box, quiet, monkeypatch, operation, point, moved=True):
        self.box, self.quiet, self.p = box, quiet, person(quiet)
        mkdir(box, OWNER, "shared", "/folder")
        self.original = synced(box, "/folder/before.txt", b"file contents")
        token = quiet.precondition(self.p, "shared", "/folder/before.txt")
        self.old, self.new = "/folder/before.txt", "/folder/after.txt"

        def call():
            return quiet.rename(self.p, "shared", "/folder/before.txt", "after.txt", token, "rename-1")

        if operation == "undo":
            receipt = call()["undo_receipt"]
            self.old, self.new = self.new, self.old

            def call():
                return quiet.undo(self.p, receipt, "undo-1")
        self.call = call
        interrupted(monkeypatch, quiet, point, call, moved=moved)

    def disk(self, path):
        return self.quiet.files.settings.root / "shared" / path[1:]

    def scan(self, reader="background scan"):
        if reader == "background scan":
            self.box.app.state.files_index_watcher.scan()
        else:
            FilesService(self.quiet.files.gw).list(self.p, "shared", "/folder")

    def owner(self):
        """The path that has the original id now, or None."""
        return next((path for path, row in live(self.quiet).items() if row.file_id == self.original[0]), None)

    def assert_on_record(self):
        with self.quiet.db.session() as db:
            assert db.scalars(select(VersionRow.id).where(VersionRow.file_id == self.original[0])).all() == self.original[1]
            assert db.scalars(select(RenameRow)).one().observation["detached"] == self.original[0]

    def assert_unrelated(self, path):
        file_id, versions = history(self.box, path)
        assert file_id != self.original[0] and not set(versions) & set(self.original[1])


@contextmanager
def at_settlement(monkeypatch, action):
    """Run `action(patch)` after the walk, just before the interrupted operation is judged."""
    step, calls = file_index._SETTLE_SHARED, []

    def settle(*args):
        with monkeypatch.context() as patch:
            calls.append(1)
            action(patch)
            return step(*args)

    with monkeypatch.context() as outer:
        outer.setattr(file_index, "_SETTLE_SHARED", settle)
        yield
    assert calls


def unreadable(error):
    def action(patch):
        actual = os.open

        def refuse(path, *args, **kwargs):
            if path == "folder":
                raise OSError(error, os.strerror(error))
            return actual(path, *args, **kwargs)
        patch.setattr(os, "open", refuse)
    return action


@points
@operations
@errors
@pytest.mark.parametrize("reader", ["background scan", "another Files service"])
def test_an_unreadable_folder_never_gives_the_history_to_a_new_file(box, quiet, renamed, monkeypatch, point, operation,
                                                                    error, reader):
    case = Case(box, quiet, monkeypatch, operation, point)
    done = list(renamed)
    case.disk(case.old).write_bytes(b"new file")
    with at_settlement(monkeypatch, unreadable(error)):
        case.scan(reader)
    assert case.owner() is None
    case.assert_on_record()
    # Later, with the folder readable again: the saved identity proves the renamed file, and nothing else does.
    case.scan(reader)
    assert case.owner() == (case.new if point == SAVED else None)
    case.assert_unrelated(case.old)
    if point == SAVED:
        assert history(box, case.new) == case.original
    else:
        case.assert_unrelated(case.new)
        case.assert_on_record()
    case.scan()
    assert case.owner() == (case.new if point == SAVED else None)
    assert case.disk(case.old).read_bytes() == b"new file" and case.disk(case.new).read_bytes() == b"file contents"
    assert refusal(case.call) == (503, "rename_unconfirmed") and renamed == done


@points
@operations
@pytest.mark.parametrize("where", ["old", "new"])
def test_a_recycled_inode_with_equal_size_and_time_is_not_the_file(box, quiet, monkeypatch, point, operation, where):
    case = Case(box, quiet, monkeypatch, operation, point)
    path, new = getattr(case, where), case.disk(case.new)
    st = new.stat()
    if where == "old":
        os.rename(new, case.disk(case.old))
    disk = case.disk(path)
    disk.write_bytes(b"other content")  # as long as b"file contents", under the same inode number
    os.utime(disk, ns=(st.st_atime_ns, st.st_mtime_ns))
    now = disk.stat()
    assert (now.st_ino, now.st_size, now.st_mtime_ns) == (st.st_ino, st.st_size, st.st_mtime_ns)
    assert now.st_ctime_ns != st.st_ctime_ns
    FilesService(quiet.files.gw).stat(case.p, "shared", path)
    assert case.owner() is None
    for reader in ("another Files service", "background scan"):  # ordinary matching does not bring it back
        case.scan(reader)
        assert case.owner() is None
    case.assert_unrelated(path)
    case.assert_on_record()
    assert disk.read_bytes() == b"other content"


@operations
@errors
@pytest.mark.parametrize("first", ["the folder", "the other name"])
def test_a_file_that_never_moved_keeps_its_history_through_an_unreadable_folder(box, quiet, renamed, tmp_path, monkeypatch,
                                                                                operation, error, first):
    case = Case(box, quiet, monkeypatch, operation, STOPPED, moved=False)
    done = list(renamed)
    with at_settlement(monkeypatch, unreadable(error)):
        if first == "the folder":
            case.scan()
        else:
            with pytest.raises(FilesError):
                quiet.files.stat(case.p, "shared", case.new)
    case.scan()
    assert history(box, case.old) == case.original
    (tmp_path / "save").write_bytes(b"saved later")
    os.replace(tmp_path / "save", case.disk(case.old))
    assert history(box, case.old) == case.original and case.disk(case.old).read_bytes() == b"saved later"
    assert renamed == done


@points
@operations
def test_a_folder_that_leaves_after_the_walk_gives_nothing_away(box, quiet, tmp_path, monkeypatch, point, operation):
    case = Case(box, quiet, monkeypatch, operation, point)
    case.disk(case.old).write_bytes(b"new file")
    folder = case.disk("/folder")
    with at_settlement(monkeypatch, lambda patch: folder.exists() and os.rename(folder, tmp_path / "away")):
        assert refusal(lambda: case.scan("another Files service"))[0] == 404  # the listing; its index update is done
    assert case.owner() is None
    case.assert_on_record()
    os.rename(tmp_path / "away", folder)
    case.scan()
    case.assert_unrelated(case.old)


@points
@operations
def test_a_recycled_inode_in_a_moved_folder_is_not_the_file(box, quiet, monkeypatch, point, operation):
    case = Case(box, quiet, monkeypatch, operation, point)
    disk = case.disk(case.new)
    st = disk.stat()
    disk.write_bytes(b"other content")
    os.utime(disk, ns=(st.st_atime_ns, st.st_mtime_ns))
    quiet.files.move(case.p, "shared", "/folder", "shared", "/elsewhere")
    assert case.owner() is None
    case.assert_unrelated("/elsewhere" + case.new.removeprefix("/folder"))
    case.assert_on_record()


@points
def test_detached_history_stays_on_record_after_the_index_is_pruned(box, quiet, clock, monkeypatch, point):
    case = Case(box, quiet, monkeypatch, "rename", point)
    case.disk(case.new).write_bytes(b"edited before the first look")
    case.scan()
    clock.advance(40 * 86400)
    quiet.files.index.prune("shared", timedelta(days=30))
    with quiet.db.session() as db:
        assert db.get(IndexRow, case.original[0]) is None
    case.assert_on_record()
