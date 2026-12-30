# SPDX-License-Identifier: Apache-2.0
"""F01: an index update that a protected Shared rename overlaps is walked again, never dropped or replayed."""

import hashlib
import threading

import pytest
from sqlalchemy import select

from onemind_core.files import index as index_module
from onemind_core.files.index import IndexRow
from onemind_core.files.rename_undo import RenameRow

from files_support import ADULT, OWNER, files_root, files_settings, mkdir, ok, upload  # noqa: F401
from test_files_rename_undo import box, file, move, person, renames, selected  # noqa: F401
from test_files_rename_undo_evidence import WAIT_S, history, quiet, refusal, renamed, synced  # noqa: F401


@pytest.fixture
def after_walks(quiet, monkeypatch):
    """Run one action after each following disk walk, before that walk is recorded. Returns the walk count."""
    index = quiet.files.index
    walk, state = index._walk, {"actions": [], "inside": False, "walks": 0}

    def hooked(*args, **kwargs):
        seen = walk(*args, **kwargs)
        if state["inside"] or not state["actions"]:
            return seen
        state["walks"] += 1
        action = state["actions"].pop(0)
        state["inside"] = True
        try:
            action()
        finally:
            state["inside"] = False
        return seen

    monkeypatch.setattr(index, "_walk", hooked)
    return state


def live(quiet):
    with quiet.db.session() as db:
        q = select(IndexRow).where(IndexRow.root == "shared", IndexRow.deleted.is_(False), IndexRow.type == "file")
        return {row.path: row for row in db.scalars(q)}


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def test_repeated_overlaps_are_bounded_and_a_moved_folder_keeps_every_identity(box, quiet, file, after_walks):
    files, p = quiet.files, person(quiet)
    mkdir(box, OWNER, "shared", "/a")
    originals = {name: synced(box, f"/a/{name}", name.encode()) for name in ("x", "y")}
    token = selected(quiet)
    changed, last = {}, []

    def rename():
        assert not index_module._LOCK._is_owned()
        changed.update(move(quiet, token))

    def undo():
        assert not index_module._LOCK._is_owned()
        quiet.undo(p, changed["undo_receipt"], "undo-1")

    def blocked():
        # The last walk holds the index lock, so a further rename has to wait instead of overlapping it.
        assert index_module._LOCK._is_owned()
        fresh = selected(quiet)
        waiter = threading.Thread(target=lambda: last.append(move(quiet, fresh, key="rename-2")))
        waiter.start()
        waiter.join(0.2)
        assert waiter.is_alive() and last == []
        last_thread.append(waiter)

    last_thread = []
    after_walks["actions"] = [rename, undo, blocked]
    files.move(p, "shared", "/a", "shared", "/b")
    last_thread[0].join(WAIT_S)
    assert last[0]["entry"]["path"] == "/after.txt" and after_walks["walks"] == 3

    files.list(p, "shared", "/b")
    files.list(p, "shared", "/")
    assert {name: history(box, f"/b/{name}") for name in originals} == originals
    assert sorted(live(quiet)) == ["/after.txt", "/b/x", "/b/y"]
    for name in originals:
        assert (file.parent / "b" / name).read_bytes() == name.encode()


def test_a_retry_leaves_a_newer_file_at_the_old_name_alone(box, quiet, file, after_walks):
    files, p = quiet.files, person(quiet)
    mkdir(box, OWNER, "shared", "/b")
    original = synced(box, "/x", b"original")
    token = selected(quiet)

    def overlap():
        move(quiet, token)
        ok(upload(box, OWNER, "shared", "/", "x", b"newer"), 204)

    after_walks["actions"] = [overlap]
    files.move(p, "shared", "/x", "shared", "/b/x")
    rows = live(quiet)
    print("OBSERVED", {"original": original, "newer": rows["/x"].file_id, "moved": rows["/b/x"].file_id})
    assert rows["/x"].hash == digest(b"newer") and rows["/b/x"].file_id != rows["/x"].file_id
    assert (file.parent / "x").read_bytes() == b"newer"
    assert (file.parent / "b" / "x").read_bytes() == b"original"


def test_a_retry_never_gives_an_uploaded_hash_to_a_newer_file(box, quiet, file, after_walks):
    p = person(quiet)

    def overlap():
        token = quiet.precondition(p, "shared", "/new")
        quiet.rename(p, "shared", "/new", "kept", token, "rename-1")
        (file.parent / "new").write_bytes(b"newer")

    after_walks["actions"] = [overlap]
    ok(upload(box, OWNER, "shared", "/", "new", b"uploaded"), 204)
    assert live(quiet)["/new"].hash in (None, digest(b"newer"))
    quiet.files.stat(p, "shared", "/kept")
    rows = live(quiet)
    assert rows["/new"].hash == digest(b"newer") and rows["/kept"].hash == digest(b"uploaded")
    assert rows["/new"].file_id != rows["/kept"].file_id


def test_a_retry_does_not_restore_a_path_the_file_has_left(box, quiet, file, after_walks):
    files, p = quiet.files, person(quiet)
    original = synced(box, "/x", b"contents")
    token = selected(quiet)

    def overlap():
        move(quiet, token)
        files.move(p, "shared", "/second", "shared", "/third")

    after_walks["actions"] = [overlap]
    files.move(p, "shared", "/x", "shared", "/second")
    rows = live(quiet)
    print("OBSERVED", {"original": original, "third": rows["/third"].file_id})
    assert sorted(rows) == ["/after.txt", "/third"]
    assert (file.parent / "third").read_bytes() == b"contents"


@pytest.mark.parametrize("selector, submitter", [("owner", "adult"), ("adult", "owner")])
def test_another_person_cannot_submit_a_selection(quiet, file, renamed, selector, submitter):
    """Both people keep their own full rights throughout: only the person differs, not a role."""
    chosen, other = person(quiet, selector), person(quiet, submitter)
    assert chosen.id != other.id
    token, inode = selected(quiet, chosen), file.stat().st_ino
    assert refusal(lambda: move(quiet, token, other)) == (409, None)
    with quiet.db.session() as db:
        assert db.scalars(select(RenameRow)).all() == []
    assert renamed == [] and file.stat().st_ino == inode and file.read_bytes() == b"file contents"
    assert not file.with_name("after.txt").exists()
    assert move(quiet, selected(quiet, other), other)["entry"]["path"] == "/after.txt"  # the other has the right
