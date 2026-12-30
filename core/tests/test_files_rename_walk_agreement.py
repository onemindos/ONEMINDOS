# SPDX-License-Identifier: Apache-2.0
"""F01: a walk that no longer matches the disk never decides an interrupted Shared rename or Undo.

The walk runs before the index transaction and the proof of the file's identity runs inside it. Only folders
move in between here; the renamed file itself is never touched, so its saved identity stays true throughout."""

import errno

import pytest
from sqlalchemy import select

from onemind_core.files import index as file_index
from onemind_core.files.index import IndexRow
from onemind_core.files.rename_undo import RenameRow
from test_files_rename_first_access import SAVED
from test_files_rename_recovery import UNCONFIRMED
from test_files_rename_retry_gaps import scan
from test_files_rename_strict_identity import Case, at_settlement, operations, unreadable
from test_files_rename_undo import box, renames  # noqa: F401
from test_files_rename_undo_evidence import history, quiet, refusal, renamed  # noqa: F401


@operations
@pytest.mark.parametrize("before", ["live row", "detached row"])
@pytest.mark.parametrize("walk_saw", ["another file", "no file", "no folder"])
def test_an_outdated_walk_never_decides_whose_history_it_is(box, quiet, renamed, tmp_path, monkeypatch, operation,
                                                            before, walk_saw):
    case = Case(box, quiet, monkeypatch, operation, SAVED)
    done, folder, file = list(renamed), case.disk("/folder"), case.disk(case.new)
    if before == "detached row":
        with at_settlement(monkeypatch, unreadable(errno.EACCES)):
            scan(case)
        case.assert_on_record()
    saved = file.stat()
    parked, alternate = tmp_path / "parked", tmp_path / "alternate"
    folder.rename(parked)
    if walk_saw != "no folder":
        folder.mkdir()
    if walk_saw == "another file":
        file.write_bytes(b"another file")

    def back(_patch):
        if folder.exists():
            folder.rename(alternate)
        parked.rename(folder)

    with at_settlement(monkeypatch, back):
        scan(case)
    # What that one update committed, before anything else looks: the row is the file's own, or it is retired
    # and the operation is still open.
    with quiet.db.session() as db:
        row, op = db.get(IndexRow, case.original[0]), db.scalars(select(RenameRow)).one()
        own = (row.path, row.ino) == (case.new, f"{saved.st_dev}:{saved.st_ino}")
        assert (own and not row.deleted) or (row.deleted and op.pending)
    scan(case)
    assert history(box, case.new) == case.original
    with quiet.db.session() as db:
        assert not db.scalars(select(RenameRow)).one().pending
    assert file.read_bytes() == b"file contents" and refusal(case.call) == UNCONFIRMED and renamed == done


def test_a_walk_knows_which_names_it_looked_at():
    whole, one, listing = (file_index.Seen(*args) for args in (((), None), (("a", "b"), 0), (("a",), 1)))
    assert whole.covers(("a", "b", "c"))
    assert one.covers(("a", "b")) and not one.covers(("a", "c")) and not one.covers(("a", "b", "c"))
    assert listing.covers(("a", "b")) and not listing.covers(("a", "b", "c")) and not listing.covers(("b",))
