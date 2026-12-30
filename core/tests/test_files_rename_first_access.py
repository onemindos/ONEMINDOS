# SPDX-License-Identifier: Apache-2.0
"""F01: whoever looks first after an interrupted rename or Undo, a history stays with its own file or with none."""

import os
from hashlib import sha256
from tempfile import NamedTemporaryFile

import pytest
from sqlalchemy import event, select, text

from onemind_core.files import paths
from onemind_core.files.errors import FilesError
from onemind_core.files.index import IndexRow
from onemind_core.files.rename_undo import RenameRow, SHARED, SharedRenames
from onemind_core.files.service import FilesService
from onemind_core.files.transfer import Transfer, VersionRow

from files_support import ADULT, OWNER, files_root, files_settings, mkdir, ok, upload  # noqa: F401
from test_files_rename_recovery import UNCONFIRMED, fail_once
from test_files_rename_undo import box, file, move, person, renames, selected  # noqa: F401
from test_files_rename_undo_evidence import history, quiet, refusal, renamed, synced  # noqa: F401
from test_files_webdav import dav, new_password
from test_sync_transfer import sync_up

SAVED, STOPPED = "identity saved", "stopped before the identity was saved"
points = pytest.mark.parametrize("point", [SAVED, STOPPED])


class Stopped(BaseException):
    """The gateway process ends here."""


def interrupted(monkeypatch, quiet, point, call, *, moved=True):
    if point == SAVED:
        return fail_once(monkeypatch, quiet, "transaction", call)
    actual = paths.rename_noreplace

    def stop(*args):
        if moved:
            actual(*args)
        raise Stopped

    with monkeypatch.context() as patch, pytest.raises(Stopped):
        patch.setattr(paths, "rename_noreplace", stop)
        call()


def start(box, quiet, monkeypatch, point):
    """An interrupted before.txt -> after.txt that nothing has looked at. Returns (id and history, token, folder)."""
    original = synced(box, "/before.txt", b"file contents")
    token = selected(quiet)
    interrupted(monkeypatch, quiet, point, lambda: move(quiet, token))
    return original, token, quiet.files.settings.root / "shared"


def new_at(box, path, how):
    if how == "sync":
        ok(sync_up(box, OWNER, "shared", path, b"new file", None))
    elif how == "webdav":
        assert dav(box, "PUT", f"/dav/Shared{path}", new_password(box, OWNER), content=b"new file").status_code == 201
    else:
        ok(upload(box, OWNER, "shared", "/", path[1:], b"new file"), 204)


def assert_unrelated(box, path, original):
    file_id, versions = history(box, path)
    assert file_id != original[0] and not set(versions) & set(original[1])


def assert_committed_history(quiet, original, names, live_names, *, attached=None, pending=False):
    """Observe committed state through SQL only, before any lookup can reconcile it."""
    with quiet.db.session() as db:
        op = db.scalars(select(RenameRow)).one()
        assert op.pending == pending, "unexpected recovery pending state"
        assert op.undone is None
        if op.undo_key is None:
            assert op.renamed is None
        row = db.get(IndexRow, original[0])
        assert row is not None and row.deleted == (attached is None)
        if attached is None:
            assert op.observation["detached"] == original[0]
        else:
            assert row.path == attached
            assert (op.observation or {}).get("detached") is None
        rows = db.scalars(select(IndexRow).where(
            IndexRow.root == SHARED.id, IndexRow.deleted.is_(False), IndexRow.path.in_(names),
        ))
        ids = {entry.path: entry.file_id for entry in rows}
        assert set(ids) == live_names, "scan did not publish the expected live names"
        assert len(set(ids.values())) == len(ids)
        assert [name for name, file_id in ids.items() if file_id == original[0]] == (
            [attached] if attached else []
        )
        owners = db.execute(select(VersionRow.id, VersionRow.file_id).where(VersionRow.id.in_(original[1])))
        assert dict(owners.all()) == dict.fromkeys(original[1], original[0])
        return ids


def assert_detached(box, quiet, original, names):
    """Check both live names and the internal history they cannot expose."""
    ids = {}
    for path, content in names.items():
        params = {"root": SHARED.id, "path": path}
        if content is None:
            assert box.get("/v1/sync/versions", headers=OWNER, params=params).status_code == 404
        else:
            ids[path], versions = history(box, path)
            assert ids[path] != original[0] and not set(versions).intersection(original[1])
        download = box.get("/v1/files/download", headers=OWNER, params=params)
        if content is None:
            assert download.status_code == 404
        else:
            assert download.status_code == 200 and download.content == content
        for endpoint in ("/v1/sync/versions", "/v1/files/download"):
            assert box.get(endpoint, params=params).status_code == 401
    assert len(set(ids.values())) == len(ids)
    with quiet.db.session() as db:
        op = db.scalars(select(RenameRow)).one()
        assert db.get(IndexRow, original[0]).deleted
        assert op.observation["detached"] == original[0]
        query = select(VersionRow).where(VersionRow.root == SHARED.id, VersionRow.file_id == original[0])
        versions = db.scalars(query.order_by(VersionRow.revision.desc(), VersionRow.created_at.desc())).all()
        assert [version.id for version in versions] == original[1]
        transfer = Transfer(quiet.files)
        with transfer._chunks_dir(SHARED) as directory:
            for version in versions:
                pieces = []
                for digest, size in version.chunks:
                    data = transfer._read_chunk(directory, digest)
                    assert data is not None and len(data) == size
                    pieces.append(data)
                data = b"".join(pieces)
                assert data == b"file contents" and sha256(data).hexdigest() == version.sha256
    return ids


def assert_detachment_is_stable(box, quiet, original, names, *, pending=False):
    ids = assert_detached(box, quiet, original, names)
    # Give the rescan new work, so a no-op cannot pass merely by leaving an already settled index alone.
    with NamedTemporaryFile(dir=quiet.files.settings.root / "shared", prefix="rescan-witness-", delete=False) as file:
        witness = "/" + os.path.basename(file.name)
        file.write(b"rescan witness")
    observed_names = {*names, witness}
    assert assert_committed_history(quiet, original, observed_names, set(ids), pending=pending) == ids
    with quiet.files._space(SHARED) as space:
        quiet.files.index.reconcile(space, SHARED.id)
    committed = assert_committed_history(quiet, original, observed_names, {*ids, witness}, pending=pending)
    assert {name: committed[name] for name in ids} == ids
    assert assert_detached(box, quiet, original, names) == ids
    return ids


@points
@pytest.mark.parametrize("reader", ["sync", "another Files service", "background scan"])
def test_any_first_reader_of_the_new_name_keeps_the_identity(box, quiet, renamed, monkeypatch, point, reader):
    original, token, _ = start(box, quiet, monkeypatch, point)
    if reader == "another Files service":
        entry = FilesService(quiet.files.gw).stat(person(quiet), "shared", "/after.txt")
        assert (entry["id"] == original[0]) == (point == SAVED)
    elif reader == "background scan":
        names = {"/before.txt", "/after.txt"}
        attached = "/after.txt" if point == SAVED else None
        # At the same point with the scan omitted, this observation must fail without repairing the state.
        with pytest.raises(AssertionError, match="unexpected recovery pending state"):
            assert_committed_history(quiet, original, names, {"/after.txt"}, attached=attached)
        box.app.state.files_index_watcher.scan()
        assert_committed_history(quiet, original, names, {"/after.txt"}, attached=attached)
    if point == SAVED:
        assert history(box, "/after.txt") == original
    else:
        assert_detachment_is_stable(box, quiet, original, {"/after.txt": b"file contents", "/before.txt": None})
    assert refusal(lambda: move(SharedRenames(quiet.files), token)) == UNCONFIRMED
    assert renamed == [("before.txt", "after.txt")]


@points
def test_a_first_look_at_the_old_name_keeps_the_identity(box, quiet, renamed, monkeypatch, point):
    original, token, _ = start(box, quiet, monkeypatch, point)
    gone = box.get("/v1/sync/versions", headers=OWNER, params={"root": "shared", "path": "/before.txt"})
    assert gone.status_code == 404
    # The old-name read reconciles. Observe its effect before the first read of the new name.
    attached = "/after.txt" if point == SAVED else None
    assert_committed_history(
        quiet, original, {"/before.txt", "/after.txt"}, {attached} if attached else set(), attached=attached,
    )
    if point == SAVED:
        assert history(box, "/after.txt") == original
    else:
        assert_detachment_is_stable(box, quiet, original, {"/before.txt": None, "/after.txt": b"file contents"})
    assert refusal(lambda: move(quiet, token)) == UNCONFIRMED
    assert renamed == [("before.txt", "after.txt")]


@points
@pytest.mark.parametrize("how", ["sync", "webdav", "files"])
def test_any_first_writer_at_the_old_name_inherits_nothing(box, quiet, renamed, monkeypatch, point, how):
    original, token, shared = start(box, quiet, monkeypatch, point)
    new_at(box, "/before.txt", how)
    assert_unrelated(box, "/before.txt", original)
    if point == SAVED:
        assert history(box, "/after.txt") == original
    else:
        assert_detachment_is_stable(box, quiet, original, {"/before.txt": b"new file", "/after.txt": b"file contents"})
    assert (shared / "before.txt").read_bytes() == b"new file" and (shared / "after.txt").read_bytes() == b"file contents"
    assert refusal(lambda: move(quiet, token)) == UNCONFIRMED
    assert renamed == [("before.txt", "after.txt")]


@points
@pytest.mark.parametrize("change", ["moved", "trashed", "replaced", "replaced, same size and time", "gone", "edited"])
def test_the_old_name_inherits_nothing_when_the_new_one_changed(box, quiet, tmp_path, monkeypatch, point, change):
    original, _, shared = start(box, quiet, monkeypatch, point)
    p, after = person(quiet), shared / "after.txt"
    if change == "moved":
        quiet.files.move(p, "shared", "/after.txt", "shared", "/moved.txt")
    elif change == "trashed":
        quiet.files.trash(p, "shared", "/after.txt")
    elif change == "gone":
        os.rename(after, tmp_path / "elsewhere")
    elif change == "edited":
        after.write_bytes(b"edited in place")
    else:
        st, other = after.stat(), tmp_path / "other"
        other.write_bytes(b"other content")  # as long as b"file contents"
        if change != "replaced":
            os.utime(other, ns=(st.st_atime_ns, st.st_mtime_ns))
        os.replace(other, after)
    expected = {f.name: f.read_bytes() for f in shared.iterdir() if f.is_file()}
    new_at(box, "/before.txt", "files")
    assert_unrelated(box, "/before.txt", original)
    if change not in ("moved", "trashed", "gone"):
        assert_unrelated(box, "/after.txt", original)
    assert {f.name: f.read_bytes() for f in shared.iterdir() if f.is_file()} == {**expected, "before.txt": b"new file"}
    with quiet.db.session() as db:  # nothing was erased: the old id and its versions are still on record
        assert db.get(IndexRow, original[0]) is not None
        assert db.scalars(select(VersionRow.id).where(VersionRow.file_id == original[0])).all() == original[1]


@points
def test_a_reused_inode_number_at_the_old_name_inherits_nothing(box, quiet, monkeypatch, point):
    original, _, shared = start(box, quiet, monkeypatch, point)
    os.rename(shared / "after.txt", shared / "before.txt")
    (shared / "before.txt").write_bytes(b"another file that got the freed inode number")
    quiet.files.stat(person(quiet), "shared", "/before.txt")
    assert_unrelated(box, "/before.txt", original)


@points
def test_a_file_moved_back_by_hand_and_saved_later_keeps_history_detached(box, quiet, renamed, tmp_path, monkeypatch, point):
    original, token, shared = start(box, quiet, monkeypatch, point)
    os.rename(shared / "after.txt", shared / "before.txt")
    ids = assert_detachment_is_stable(box, quiet, original, {"/before.txt": b"file contents", "/after.txt": None})
    (tmp_path / "save").write_bytes(b"saved much later")
    os.replace(tmp_path / "save", shared / "before.txt")
    assert_detachment_is_stable(box, quiet, original, {"/before.txt": b"saved much later", "/after.txt": None})
    assert history(box, "/before.txt")[0] == ids["/before.txt"]
    assert (shared / "before.txt").read_bytes() == b"saved much later"
    assert refusal(lambda: move(quiet, token)) == UNCONFIRMED and renamed == [("before.txt", "after.txt")]


def test_protected_return_and_later_save_keep_proven_history(box, quiet, renamed, tmp_path, monkeypatch):
    p = person(quiet)
    original = synced(box, "/before.txt", b"file contents")
    receipt = move(quiet, selected(quiet))["undo_receipt"]
    interrupted(monkeypatch, quiet, SAVED, lambda: quiet.undo(p, receipt, "undo-1"))
    assert history(box, "/before.txt") == original
    before = quiet.files.settings.root / "shared" / "before.txt"
    (tmp_path / "save").write_bytes(b"saved much later")
    os.replace(tmp_path / "save", before)
    assert history(box, "/before.txt") == original and before.read_bytes() == b"saved much later"
    assert refusal(lambda: quiet.undo(p, receipt, "undo-1")) == UNCONFIRMED
    assert refusal(lambda: quiet.undo(p, receipt, "undo-2")) == (409, "undo_used")
    assert renamed == [("before.txt", "after.txt"), ("after.txt", "before.txt")]


def test_a_rename_that_never_reached_the_disk_leaves_the_file_as_it_was(box, quiet, renamed, tmp_path, monkeypatch):
    original = synced(box, "/before.txt", b"file contents")
    token, before = selected(quiet), quiet.files.settings.root / "shared" / "before.txt"
    interrupted(monkeypatch, quiet, STOPPED, lambda: move(quiet, token), moved=False)
    assert history(box, "/before.txt") == original
    (tmp_path / "save").write_bytes(b"saved much later")
    os.replace(tmp_path / "save", before)
    assert history(box, "/before.txt") == original and before.read_bytes() == b"saved much later"
    assert refusal(lambda: move(quiet, token)) == UNCONFIRMED and renamed == []


@points
def test_renaming_the_folder_before_the_first_look_keeps_the_identity(box, quiet, renamed, monkeypatch, point):
    p = person(quiet)
    mkdir(box, OWNER, "shared", "/folder")
    original = synced(box, "/folder/before.txt", b"file contents")
    token = quiet.precondition(p, "shared", "/folder/before.txt")
    def call():
        return quiet.rename(p, "shared", "/folder/before.txt", "after.txt", token, "rename-1")

    interrupted(monkeypatch, quiet, point, call)
    quiet.files.move(p, "shared", "/folder", "shared", "/elsewhere")
    if point == SAVED:
        assert history(box, "/elsewhere/after.txt") == original
    else:
        assert_detachment_is_stable(
            box, quiet, original, {
                "/folder/before.txt": None, "/folder/after.txt": None,
                "/elsewhere/before.txt": None, "/elsewhere/after.txt": b"file contents",
            }, pending=True,
        )
    assert refusal(call) == UNCONFIRMED
    assert renamed == [("before.txt", "after.txt")]


@points
def test_an_interrupted_undo_keeps_each_history_with_its_own_file(box, quiet, renamed, monkeypatch, point):
    p = person(quiet)
    original = synced(box, "/before.txt", b"file contents")
    receipt = move(quiet, selected(quiet))["undo_receipt"]
    interrupted(monkeypatch, quiet, point, lambda: quiet.undo(p, receipt, "undo-1"))
    new_at(box, "/after.txt", "sync")
    assert_unrelated(box, "/after.txt", original)
    if point == SAVED:
        assert history(box, "/before.txt") == original
    else:
        assert_detachment_is_stable(box, quiet, original, {"/before.txt": b"file contents", "/after.txt": b"new file"})
    with pytest.raises(FilesError) as denied:
        quiet.undo(person(quiet, "adult"), receipt, "undo-1")
    assert (denied.value.status, denied.value.error) == (404, "not_found")
    assert refusal(lambda: quiet.undo(p, receipt, "undo-1")) == UNCONFIRMED
    assert refusal(lambda: quiet.undo(p, receipt, "undo-2")) == (409, "undo_used")
    assert renamed == [("before.txt", "after.txt"), ("after.txt", "before.txt")]


def test_confirmed_and_settled_operations_cost_an_index_update_nothing(box, quiet, monkeypatch):
    p = person(quiet)
    original, _, _ = start(box, quiet, monkeypatch, SAVED)
    with quiet.db.session.begin() as db:
        template = db.scalars(select(RenameRow)).one()
        db.add_all(RenameRow(id=f"frn_old{n}", person_id=p.id, request_key=f"old-{n}", body_digest="0" * 64,
                             original=template.original, observation=template.observation, renamed={"entry": {}},
                             expires_at=template.expires_at, pending=False) for n in range(3000))
    asked, loaded = [], []

    def statement(conn, cursor, sql, parameters, context, many):
        if "FROM files_renames" in sql:
            asked.append((sql, parameters))

    engine = quiet.db.engine
    event.listen(engine, "before_cursor_execute", statement)
    event.listen(RenameRow, "load", on_load := lambda *_: loaded.append(1))
    try:
        assert quiet.files.stat(p, "shared", "/after.txt")["id"] == original[0]
        first = len(loaded)
        quiet.files.stat(p, "shared", "/after.txt")
    finally:
        event.remove(engine, "before_cursor_execute", statement)
        event.remove(RenameRow, "load", on_load)
    assert first == 1 and len(loaded) == 1  # settled once, then never read again
    if engine.dialect.name == "sqlite":
        with engine.connect() as conn:
            plan = conn.exec_driver_sql("EXPLAIN QUERY PLAN " + asked[0][0], asked[0][1]).all()
        print("PLAN", [step[-1] for step in plan])
        assert all("ix_files_renames_pending" in step[-1] for step in plan if "files_renames" in step[-1])
    with quiet.db.session() as db:
        assert db.scalar(select(text("count(*)")).select_from(RenameRow)) == 3001  # nothing pruned
