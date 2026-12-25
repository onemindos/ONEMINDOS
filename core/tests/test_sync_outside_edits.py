# SPDX-License-Identifier: Apache-2.0
"""A sync commit or delete never steps on an edit made another way: the Files app, WebDAV, a shared folder (#699).

No test sleeps to hit a moment: the step in between is patched, and the other writer acts inside it."""

from __future__ import annotations

import errno
import os
import threading

import pytest

from onemind_core.files import paths
from onemind_core.files import transfer as transfer_mod
from onemind_core.files import wopi as wopi_mod
from onemind_core.files.access import Root

from conftest import OWNER
from files_support import files_root, files_settings, mkdir, ok, upload  # noqa: F401
from test_files_sync_index import feed
from test_files_webdav import box, dav, new_password  # noqa: F401
from test_files_wopi import home, lock, office_settings, owner, put, put_doc, token, wc  # noqa: F401
from test_sync_delete import delete, digest, request_for, trash
from test_sync_transfer import blob, commit, send, sync_up

LAPTOP = blob(400_000, 1)


@pytest.fixture
def fc(box):  # noqa: F811 - the same gateway, reached over the LAN so WebDAV answers too
    return box


@pytest.fixture
def engine(fc):
    return fc.app.state.sync_transfer


@pytest.fixture
def plan(fc, files_root):  # noqa: F811
    """/plan.txt in Shared, committed once, and the chunks of the laptop's edit already sent."""
    base = ok(sync_up(fc, OWNER, "shared", "/plan.txt", b"first", None))
    send(fc, OWNER, "shared", LAPTOP)
    return base, files_root / "shared" / "plan.txt"


def once(monkeypatch, owner, name, act, before=True):  # noqa: F811
    """Run `act` once, right before (or after) the first call of `owner.name`. Returns a list that is empty once it ran."""
    real, todo = getattr(owner, name), [act]

    def step(*args, **kwargs):
        if before and todo:
            todo.pop()()
        out = real(*args, **kwargs)
        if not before and todo:
            todo.pop()()
        return out

    monkeypatch.setattr(owner, name, step)
    return todo


def in_place(path, data):
    """Write into the same open file, as a program on a shared folder does."""
    with open(path, "r+b") as f:
        f.truncate()
        f.write(data)


def replaced(path, data):
    """Write a new file and rename it over the old one, as most editors do."""
    other = path.with_name("editor.tmp")
    other.write_bytes(data)
    other.replace(path)


def same_size_and_time(path, data):
    st = path.stat()
    assert len(data) == st.st_size
    in_place(path, data)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
    after = path.stat()
    assert (after.st_size, after.st_mtime_ns, after.st_ino) == (st.st_size, st.st_mtime_ns, st.st_ino)


def no_leftovers(files_root):  # noqa: F811
    return not list((files_root / ".system" / "uploads").glob("sync-*"))


def restored(fc, files_root, row):  # noqa: F811
    ok(fc.post("/v1/files/ops", headers=OWNER, json={"op": "restore_trash", "trash_id": row["id"], "to_path": "/back"}))
    return (files_root / "shared" / "back").read_bytes()


# ---- a save while the commit joins its chunks ------------------------------------------------------
def files_app(fc, path, cred):
    ok(upload(fc, OWNER, "shared", "/", path.name, b"saved outside", overwrite=True), 204)


def webdav(fc, path, cred):
    assert dav(fc, "PUT", f"/dav/Shared/{path.name}", cred, content=b"saved outside").status_code == 204


@pytest.mark.parametrize("save", [files_app, webdav, lambda fc, path, cred: replaced(path, b"saved outside"),
                                  lambda fc, path, cred: in_place(path, b"saved outside")],
                         ids=["files_app", "webdav", "disk_new_file", "disk_same_file"])
def test_a_save_while_a_commit_joins_its_chunks_stays(fc, files_root, engine, plan, monkeypatch, save):  # noqa: F811
    base, path = plan
    cred = new_password(fc, OWNER)
    todo = once(monkeypatch, engine, "_read_chunk", lambda: save(fc, path, cred))
    stale = ok(commit(fc, OWNER, "shared", "/plan.txt", LAPTOP, base["revision"], 412), 412)
    assert not todo and stale["reason"] == "stale_base"
    assert path.read_bytes() == b"saved outside" and no_leftovers(files_root)
    # The answer names what is there now, so the client can fetch it, merge and try again.
    now, = stale["details"]
    assert now["current_revision"] > base["revision"] and now["current_hash"] == digest(b"saved outside")
    ok(commit(fc, OWNER, "shared", "/plan.txt", LAPTOP, now["current_revision"], base_hash=now["current_hash"]))
    assert path.read_bytes() == LAPTOP and no_leftovers(files_root)
    listing = ok(fc.get("/v1/sync/versions", params={"root": "shared", "path": "/plan.txt"}, headers=OWNER))
    assert digest(b"saved outside") in ["sha256:" + v["sha256"] for v in listing["versions"]]


def test_a_new_file_never_replaces_one_that_appeared_meanwhile(fc, files_root, engine, monkeypatch):  # noqa: F811
    send(fc, OWNER, "shared", LAPTOP)
    path = files_root / "shared" / "new.bin"
    # The name is free at every look; the other file arrives as the commit takes the name.
    todo = once(monkeypatch, os, "link", lambda: path.write_bytes(b"theirs"))
    stale = ok(commit(fc, OWNER, "shared", "/new.bin", LAPTOP, None, 412), 412)
    assert not todo and path.read_bytes() == b"theirs" and no_leftovers(files_root)
    assert stale["details"][0]["current_hash"] == digest(b"theirs")


def test_a_file_that_went_away_meanwhile_is_not_made_again(fc, files_root, engine, plan, monkeypatch):  # noqa: F811
    base, path = plan
    once(monkeypatch, engine, "_read_chunk", path.unlink)
    stale = ok(commit(fc, OWNER, "shared", "/plan.txt", LAPTOP, base["revision"], 412), 412)
    assert stale["details"] == [{"current_revision": None, "current_hash": None}]
    assert not path.exists() and no_leftovers(files_root)


# ---- a save after the last look --------------------------------------------------------------------
@pytest.mark.parametrize("save", [in_place, replaced])
def test_a_save_after_the_last_look_goes_to_the_trash(fc, files_root, plan, monkeypatch, save):  # noqa: F811
    base, path = plan
    todo = once(monkeypatch, paths, "exchange", lambda: save(path, b"at the last instant"))
    done = ok(commit(fc, OWNER, "shared", "/plan.txt", LAPTOP, base["revision"]))
    assert not todo and path.read_bytes() == LAPTOP and no_leftovers(files_root)
    row, = trash(fc)
    assert (row["path"], row["type"], row["size"]) == ("/plan.txt", "file", len(b"at the last instant"))
    assert restored(fc, files_root, row) == b"at the last instant"
    entry = next(e for e in feed(fc, OWNER, "shared")["changes"] if e["path"] == "/plan.txt")
    assert (entry["revision"], entry["hash"]) == (done["revision"], digest(LAPTOP))


def test_a_folder_after_the_last_look_goes_to_the_trash_whole(fc, files_root, plan, monkeypatch):  # noqa: F811
    base, path = plan

    def swap():
        path.unlink()
        path.mkdir()
        (path / "inside").write_bytes(b"theirs")

    once(monkeypatch, paths, "exchange", swap)
    ok(commit(fc, OWNER, "shared", "/plan.txt", LAPTOP, base["revision"]))
    row, = trash(fc)
    assert row["type"] == "dir" and path.read_bytes() == LAPTOP
    ok(fc.post("/v1/files/ops", headers=OWNER, json={"op": "restore_trash", "trash_id": row["id"], "to_path": "/back"}))
    assert (files_root / "shared" / "back" / "inside").read_bytes() == b"theirs"


def test_their_save_goes_back_when_the_trash_entry_cannot_be_written(fc, files_root, engine, plan, monkeypatch):  # noqa: F811
    base, path = plan

    def refuse(row):
        raise OSError(errno.EIO, "no")

    with monkeypatch.context() as patch:
        once(patch, paths, "exchange", lambda: replaced(path, b"at the last instant"))
        patch.setattr(engine.files.repo, "add_trash", refuse)
        commit(fc, OWNER, "shared", "/plan.txt", LAPTOP, base["revision"], 503)
    assert path.read_bytes() == b"at the last instant" and not trash(fc) and no_leftovers(files_root)
    assert not list((files_root / ".system" / "trash" / "_shared").iterdir())


def test_a_disk_that_cannot_swap_names_replaces_nothing(fc, files_root, plan, monkeypatch):  # noqa: F811
    base, path = plan

    def refuse(*args):
        raise OSError(errno.EINVAL, "not here")

    monkeypatch.setattr(paths, "exchange", refuse)
    commit(fc, OWNER, "shared", "/plan.txt", LAPTOP, base["revision"], 503)
    assert path.read_bytes() == b"first" and no_leftovers(files_root)


def test_a_save_right_after_the_commit_gets_its_own_revision(fc, files_root, engine, plan, monkeypatch):  # noqa: F811
    """The index records the file the commit placed, so a save before it looked is not taken for the commit's bytes."""
    base, path = plan
    todo = once(monkeypatch, engine, "_place", lambda: in_place(path, b"right after"), before=False)
    done = ok(commit(fc, OWNER, "shared", "/plan.txt", LAPTOP, base["revision"]))
    assert not todo and path.read_bytes() == b"right after"
    entry = ok(fc.get("/v1/files/stat", params={"root": "shared", "path": "/plan.txt"}, headers=OWNER))
    assert entry["revision"] > done["revision"] and entry["hash"] == digest(b"right after")


# ---- naming the content ----------------------------------------------------------------------------
def test_base_hash_names_the_content_a_commit_replaces(fc, files_root, plan):  # noqa: F811
    base, path = plan
    stale = ok(commit(fc, OWNER, "shared", "/plan.txt", LAPTOP, base["revision"], 412, base_hash=digest(b"other")), 412)
    assert stale["details"] == [{"current_revision": base["revision"], "current_hash": digest(b"first")}]
    assert path.read_bytes() == b"first"
    # nothing there, but the client means to replace something
    commit(fc, OWNER, "shared", "/new.bin", LAPTOP, None, 412, base_hash=digest(b"first"))
    assert not (path.parent / "new.bin").exists()
    for bad in ("first", None, digest(b"first").upper(), digest(b"first")[7:]):
        commit(fc, OWNER, "shared", "/plan.txt", LAPTOP, base["revision"], 422, base_hash=bad)
    done = ok(commit(fc, OWNER, "shared", "/plan.txt", LAPTOP, base["revision"], base_hash=digest(b"first")))
    ok(sync_up(fc, OWNER, "shared", "/plan.txt", b"left out: as today", done["revision"]))


# ---- a save the index cannot see -------------------------------------------------------------------
@pytest.mark.parametrize("how", ["commit", "delete"])
def test_a_save_that_keeps_size_and_time_is_not_lost(fc, files_root, plan, how):  # noqa: F811
    base, path = plan
    cursor = feed(fc, OWNER, "shared")["next_cursor"]
    same_size_and_time(path, b"vault")
    assert feed(fc, OWNER, "shared", cursor)["changes"] == []  # the index did not notice
    if how == "commit":
        stale = ok(commit(fc, OWNER, "shared", "/plan.txt", LAPTOP, base["revision"], 412), 412)
    else:
        stale = delete(fc, request_for({**base, "path": "/plan.txt"}), 412)
    assert path.read_bytes() == b"vault" and not trash(fc)
    change, = feed(fc, OWNER, "shared", cursor)["changes"]
    assert change["path"] == "/plan.txt" and change["hash"] == digest(b"vault") and change["revision"] > base["revision"]
    assert stale["details"] == [{"current_revision": change["revision"], "current_hash": digest(b"vault")}]
    # With the revision and hash it was just told, the client gets through; it is not asked again in every round.
    if how == "commit":
        ok(commit(fc, OWNER, "shared", "/plan.txt", LAPTOP, change["revision"], base_hash=change["hash"]))
    else:
        delete(fc, request_for(change))


@pytest.mark.parametrize("how", ["commit", "delete"])
def test_a_save_that_keeps_size_and_time_while_the_file_is_read_is_not_lost(fc, files_root, plan, monkeypatch, how):  # noqa: F811
    base, path = plan
    todo = once(monkeypatch, transfer_mod, "hash_fd", lambda: same_size_and_time(path, b"vault"), before=False)
    if how == "commit":
        commit(fc, OWNER, "shared", "/plan.txt", LAPTOP, base["revision"], 412)
    else:
        delete(fc, request_for({**base, "path": "/plan.txt"}), 412)
    assert not todo and path.read_bytes() == b"vault" and not trash(fc)


# ---- one lock, held only for a moment --------------------------------------------------------------
def others_can_save(fc, done):
    """Somebody else makes a folder. On its own thread, so a lock held by this request would stop it."""
    t = threading.Thread(target=lambda: done.append(mkdir(fc, OWNER, "shared", f"/made-{len(done)}")), daemon=True)
    t.start()
    t.join(20)
    assert not t.is_alive(), "a save waits while a whole file is read"


@pytest.mark.parametrize("step", ["hash", "cut", "join", "delete"])
def test_nobody_waits_while_a_whole_file_is_read(fc, files_root, engine, plan, monkeypatch, step):  # noqa: F811
    base, path = plan
    done = []
    if step == "cut":  # an edit from outside is cut into a version before it is replaced
        in_place(path, blob(300_000, 2))
        base = ok(fc.get("/v1/files/stat", params={"root": "shared", "path": "/plan.txt"}, headers=OWNER))
    where = {"hash": (transfer_mod, "hash_fd"), "cut": (transfer_mod, "cut_point"), "join": (engine, "_read_chunk"),
             "delete": (transfer_mod, "hash_fd")}[step]
    once(monkeypatch, *where, lambda: others_can_save(fc, done))
    if step == "delete":
        delete(fc, request_for({**base, "path": "/plan.txt"}))
    else:
        ok(commit(fc, OWNER, "shared", "/plan.txt", LAPTOP, base["revision"]))
        assert path.read_bytes() == LAPTOP
    assert len(done) == 1


def test_nobody_waits_while_the_office_editor_reads_or_writes_a_document(wc, owner, monkeypatch):  # noqa: F811
    put_doc(wc, owner)
    t = token(wc, owner, home(owner))
    free, real = [], wopi_mod.WopiHost._version

    def version(self, target):
        got = threading.Thread(target=lambda: free.append(self.files._lock.acquire(blocking=False) and
                                                          not self.files._lock.release()))
        got.start()
        got.join()
        return real(self, target)

    monkeypatch.setattr(wopi_mod.WopiHost, "_version", version)
    assert lock(wc, t).status_code == 200 and put(wc, t, b"second draft").status_code == 200
    assert free == [True, True]


def test_the_office_editor_does_not_replace_a_save_made_while_it_writes(wc, owner, files_root, monkeypatch):  # noqa: F811
    put_doc(wc, owner)
    t = token(wc, owner, home(owner))
    assert lock(wc, t).status_code == 200
    path, = (files_root / "home").glob("*/budget.docx")
    real = wopi_mod.WopiHost._version

    def version(self, target):
        out = real(self, target)
        replaced(path, b"saved over Samba")
        return out

    with monkeypatch.context() as patch:
        patch.setattr(wopi_mod.WopiHost, "_version", version)
        r = put(wc, t, b"second draft")
    assert r.status_code == 409 and r.json()["reason"] == "stale_version"
    assert path.read_bytes() == b"saved over Samba" and not list((files_root / ".system" / "wopi").iterdir())


def test_a_delete_reads_nothing_between_the_move_and_the_trash_entry(fc, files_root, plan, monkeypatch):  # noqa: F811
    base, path = plan
    real_hash, real_open = transfer_mod.hash_fd, paths.open_file_at

    def guard(real):
        def read(*args):
            assert path.exists(), "a read after the file left its folder"
            return real(*args)
        return read

    monkeypatch.setattr(transfer_mod, "hash_fd", guard(real_hash))
    monkeypatch.setattr(paths, "open_file_at", guard(real_open))
    result = delete(fc, request_for({**base, "path": "/plan.txt"}))
    monkeypatch.undo()
    row, = trash(fc)
    assert row["id"] == result["trash_id"] and restored(fc, files_root, row) == b"first"


def test_every_part_of_the_gateway_waits_for_the_same_lock(fc, files_root, engine, plan, monkeypatch):  # noqa: F811
    base, path = plan
    writers = {"files": fc.app.state.files_service, "webdav": fc.app.state.webdav.files, "sync": engine.files}
    assert len({id(w) for w in writers.values()}) == 3  # each part made its own service
    saved, taken = [], {}
    cred = new_password(fc, OWNER)
    late = threading.Thread(target=lambda: saved.append(
        dav(fc, "PUT", "/dav/Shared/plan.txt", cred, content=b"right behind")), daemon=True)

    def while_it_is_held():
        def try_all():
            for name, w in writers.items():
                taken[name] = w._lock.acquire(blocking=False)
        probe = threading.Thread(target=try_all)
        probe.start()
        probe.join()
        late.start()

    once(monkeypatch, paths, "exchange", while_it_is_held)
    ok(commit(fc, OWNER, "shared", "/plan.txt", LAPTOP, base["revision"]))
    late.join(20)
    assert taken == {"files": False, "webdav": False, "sync": False}
    # WebDAV replaced the committed file after the commit: it took the lock twice and did not lock itself out.
    assert not late.is_alive() and saved[0].status_code == 204
    assert path.read_bytes() == b"right behind"
    row, = trash(fc)
    assert restored(fc, files_root, row) == LAPTOP


# ---- the swap itself -------------------------------------------------------------------------------
def test_exchange_swaps_two_names_or_changes_nothing(tmp_path):
    (tmp_path / "a").write_bytes(b"A")
    (tmp_path / "b").write_bytes(b"B")
    fd = os.open(tmp_path, paths.O_DIR)
    try:
        paths.exchange(fd, "a", fd, "b")
        assert ((tmp_path / "a").read_bytes(), (tmp_path / "b").read_bytes()) == (b"B", b"A")
        with pytest.raises(FileNotFoundError):
            paths.exchange(fd, "a", fd, "gone")
        assert (tmp_path / "a").read_bytes() == b"B" and not (tmp_path / "gone").exists()
    finally:
        os.close(fd)


def test_a_quota_is_checked_before_the_chunks_are_joined(fc, files_root, engine, monkeypatch):  # noqa: F811
    ok(fc.put("/v1/files/quotas/owner", headers=OWNER, json={"limit_bytes": 200_000}))
    send(fc, OWNER, "home:owner", LAPTOP)
    reads = []
    monkeypatch.setattr(engine, "_read_chunk", lambda *a: reads.append(a))
    r = commit(fc, OWNER, "home:owner", "/big.bin", LAPTOP, None, 413)
    assert r.json()["reason"] == "quota_exceeded" and not reads
    assert engine.files.usage(Root("home", "owner")) == 0
