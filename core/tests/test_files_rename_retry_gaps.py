# SPDX-License-Identifier: Apache-2.0
"""Recovery of a synthetic Shared rename or Undo when its parent cannot be opened."""

import errno
import os
from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from onemind_core.files.index import IndexRow
from onemind_core.files.rename_undo import RenameRow, SHARED
from onemind_core.files.transfer import Transfer, VersionRow

from files_support import OWNER
from test_files_rename_first_access import SAVED, points
from test_files_rename_strict_identity import Case, at_settlement, operations, unreadable
from test_files_rename_undo import box, renames  # noqa: F401
from test_files_rename_undo_evidence import history, quiet, refusal, renamed  # noqa: F401


def scan(case):
    files = case.quiet.files
    with files._space(SHARED) as space:
        files.index.reconcile(space, SHARED.id)


def recovery_state(case):
    with case.quiet.db.session() as db:
        op = db.scalars(select(RenameRow)).one()
        row = db.get(IndexRow, case.original[0])
        return op.pending, op.observation or {}, row.deleted


def check_return(case, point, renamed, done):
    scan(case)
    scan(case)
    if point == SAVED:
        assert history(case.box, case.new) == case.original
    else:
        case.assert_unrelated(case.new)
        case.assert_on_record()
    assert case.disk(case.new).read_bytes() == b"file contents"
    assert refusal(case.call) == (503, "rename_unconfirmed")
    with case.quiet.db.session() as db:
        op = db.scalars(select(RenameRow)).one()
        receipt = case.quiet._receipt(case.p, op) if op.undo_key else None
    if receipt is not None:
        assert refusal(lambda: case.quiet.undo(case.p, receipt, "undo-2")) == (409, "undo_used")
    assert renamed == done


@operations
@points
def test_scan_records_original_before_retirement(box, quiet, renamed, tmp_path, monkeypatch, operation, point):
    case = Case(box, quiet, monkeypatch, operation, point)
    done = list(renamed)
    folder = case.disk("/folder")
    away = tmp_path / "away"
    folder.rename(away)
    scan(case)
    pending, noted, retired = recovery_state(case)
    assert pending and retired
    assert case.original[0] in (noted.get("file_id"), noted.get("detached"))
    scan(case)
    assert recovery_state(case)[0]
    away.rename(folder)
    check_return(case, point, renamed, done)


@operations
@points
@pytest.mark.parametrize("unreadable_first", [False, True])
def test_parent_absence_keeps_detached_retry_open(
    box, quiet, renamed, tmp_path, monkeypatch, operation, point, unreadable_first,
):
    case = Case(box, quiet, monkeypatch, operation, point)
    done = list(renamed)
    case.disk(case.old).write_bytes(b"replacement")
    folder = case.disk("/folder")
    away = tmp_path / "away"
    if unreadable_first:
        with at_settlement(monkeypatch, unreadable(errno.EACCES)):
            scan(case)
        case.assert_on_record()
        folder.rename(away)
        scan(case)
    else:
        with at_settlement(monkeypatch, lambda patch: folder.rename(away)):
            scan(case)
    assert recovery_state(case)[0]
    case.assert_on_record()
    away.rename(folder)
    check_return(case, point, renamed, done)
    case.assert_unrelated(case.old)
    assert case.disk(case.old).read_bytes() == b"replacement"


@operations
@points
def test_raw_dup_limit_does_not_publish_original_at_replacement(
    box, quiet, renamed, monkeypatch, operation, point,
):
    case = Case(box, quiet, monkeypatch, operation, point)
    done = list(renamed)
    case.disk(case.old).write_bytes(b"replacement")

    def fail_dup(patch):
        def exhausted(fd):
            raise OSError(errno.EMFILE, os.strerror(errno.EMFILE))
        patch.setattr(os, "dup", exhausted)

    with at_settlement(monkeypatch, fail_dup):
        scan(case)
    case.assert_on_record()
    case.assert_unrelated(case.old)
    check_return(case, point, renamed, done)
    assert case.disk(case.old).read_bytes() == b"replacement"


@operations
def test_retirement_preserves_bytes_but_live_lookup_cannot_discover_them(box, quiet, clock, monkeypatch, operation):
    case = Case(box, quiet, monkeypatch, operation, SAVED)
    case.disk(case.new).write_bytes(b"newer edit")
    case.disk(case.old).write_bytes(b"replacement")
    with at_settlement(monkeypatch, unreadable(errno.EACCES)):
        scan(case)
    case.assert_on_record()
    clock.advance(40 * 86400)
    with quiet.db.session() as db:
        row = db.get(IndexRow, case.original[0])
        assert row.deleted and row.changed_at.replace(tzinfo=clock().tzinfo) < clock() - timedelta(days=30)

    # Model the expired index entry being absent, without deleting any rows or bytes.
    original_get = Session.get

    def after_retirement(session, entity, ident, *args, **kwargs):
        if entity is IndexRow and ident == case.original[0]:
            return None
        return original_get(session, entity, ident, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Session, "get", after_retirement)
        scan(case)
        with quiet.db.session() as db:
            assert not db.scalars(select(RenameRow)).one().pending
        for name in (case.old, case.new):
            data = box.get("/v1/sync/versions", headers=OWNER, params={"root": SHARED.id, "path": name})
            assert data.status_code == 200
            assert data.json()["id"] != case.original[0]
            assert not set(case.original[1]).intersection(version["id"] for version in data.json()["versions"])

    case.assert_on_record()
    assert case.owner() is None
    assert case.disk(case.old).read_bytes() == b"replacement"
    assert case.disk(case.new).read_bytes() == b"newer edit"
    transfer = Transfer(quiet.files)
    with quiet.db.session() as db, transfer._chunks_dir(SHARED) as directory:
        query = select(VersionRow).where(VersionRow.file_id == case.original[0])
        versions = list(db.scalars(query.order_by(VersionRow.revision.desc(), VersionRow.created_at.desc())))
        assert [version.id for version in versions] == case.original[1]
        for version in versions:
            chunks = [transfer._read_chunk(directory, digest) for digest, _ in version.chunks]
            assert b"".join(chunks) == b"file contents"
