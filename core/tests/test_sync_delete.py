# SPDX-License-Identifier: Apache-2.0
"""A sync delete names exactly the entry seen by the client (#699, #700)."""

import errno
import hashlib
import os

import pytest

from onemind_core.files.index import INLINE_HASH_BYTES
from onemind_core.files.transfer import Transfer

from files_support import AGENT, OWNER, audit_events, fc, files_root, files_settings, mkdir, ok  # noqa: F401
from test_family_files_photos import box, people  # noqa: F401
from test_files_sync_index import feed
from test_sync_transfer import sync_up


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def request_for(entry):
    body = {"root": "shared", "path": entry["path"], "type": entry.get("type", "file"),
            "base_revision": entry["revision"]}
    if body["type"] == "file":
        body["base_hash"] = entry["hash"]
    return body


def delete(client, body, status=200, headers=OWNER):
    return ok(client.post("/v1/sync/delete", headers=headers, json=body), status)


def trash(client):
    return ok(client.get("/v1/files/trash", params={"trash": "shared"}, headers=OWNER))


def test_delete_feed_retry_and_restore(fc, files_root, settings):
    data = b"the original bytes"
    entry = ok(sync_up(fc, OWNER, "shared", "/notes", data, None))
    cursor = feed(fc, OWNER, "shared")["next_cursor"]
    body = request_for(entry)
    result = delete(fc, body)
    assert not (files_root / "shared" / "notes").exists()
    page = feed(fc, OWNER, "shared", cursor)
    assert [(e["id"], e["deleted"]) for e in page["changes"]] == [(entry["id"], True)]
    assert result == {"root": "shared", "path": "/notes", "id": entry["id"],
                      "revision": page["revision"], "trash_id": trash(fc)[0]["id"]}
    delete(fc, body, 404)
    assert feed(fc, OWNER, "shared", page["next_cursor"])["changes"] == []
    assert [row["id"] for row in trash(fc)] == [result["trash_id"]]
    events = [e["data"]["payload"] for e in audit_events(settings) if e["event"] == "files.sync.deleted"]
    assert len(events) == 1
    assert events[0].items() >= {**result, "base_revision": entry["revision"]}.items()
    ok(fc.post("/v1/files/ops", headers=OWNER, json={"op": "restore_trash", "trash_id": result["trash_id"]}))
    assert (files_root / "shared" / "notes").read_bytes() == data
    delete(fc, body, 412)  # even identical bytes have a new revision after restore


@pytest.mark.parametrize("writer", ["sync", "disk", "same_metadata"])
def test_a_newer_edit_survives(fc, files_root, writer):
    base = ok(sync_up(fc, OWNER, "shared", "/notes", b"first", None))
    path = files_root / "shared" / "notes"
    if writer == "sync":
        current = ok(sync_up(fc, OWNER, "shared", "/notes", b"saved", base["revision"]))
    else:
        st = path.stat()
        path.write_bytes(b"saved")
        if writer == "same_metadata":
            os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
    response = fc.post("/v1/sync/delete", headers=OWNER, json=request_for(base))
    stale = ok(response, 412)
    assert stale["error"] == "stale_precondition" and stale["reason"] == "stale_base"
    details, = stale["details"]
    assert details["current_hash"] == digest(b"saved")
    assert response.headers["ETag"] == f'"{details["current_revision"]}"'
    if writer == "sync":
        assert details["current_revision"] == current["revision"]
    assert path.read_bytes() == b"saved" and not trash(fc)


@pytest.mark.parametrize("size", [8, INLINE_HASH_BYTES + 1])
def test_hash_is_required_even_when_the_index_has_none(fc, files_root, size):
    folder = files_root / "shared"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "data"
    data = b"x" * size
    path.write_bytes(data)
    entry = ok(fc.get("/v1/files/stat", params={"root": "shared", "path": "/data"}, headers=OWNER))
    if size > INLINE_HASH_BYTES:
        assert entry["hash"] is None
    body = request_for(entry)
    stale = delete(fc, {**body, "base_hash": digest(b"wrong")}, 412)
    assert stale["details"] == [{"current_revision": entry["revision"], "current_hash": digest(data)}]
    assert path.read_bytes() == data
    delete(fc, {**body, "base_hash": digest(data)})
    assert not path.exists()


@pytest.mark.parametrize("reoccupied", [False, True])
def test_swap_during_rename_never_overwrites_a_later_save(fc, files_root, monkeypatch, reoccupied):
    base = ok(sync_up(fc, OWNER, "shared", "/notes", b"seen", None))
    path = files_root / "shared" / "notes"
    other = path.with_name("other")
    other.write_bytes(b"swapped")
    rename = os.rename

    def swap(src, dst, **kwargs):
        if src == "notes":
            other.replace(path)
        rename(src, dst, **kwargs)
        if src == "notes" and reoccupied:
            path.write_bytes(b"later")

    with monkeypatch.context() as patch:
        patch.setattr(os, "rename", swap)
        stale = delete(fc, request_for(base), 412)
    expected = b"later" if reoccupied else b"swapped"
    assert path.read_bytes() == expected
    assert stale["details"][0]["current_hash"] == digest(expected)
    if reoccupied:
        row, = trash(fc)
        assert row["size"] == len(b"swapped")
        ok(fc.post("/v1/files/ops", headers=OWNER, json={"op": "restore_trash", "trash_id": row["id"],
                                                         "to_path": "/recovered"}))
        assert path.with_name("recovered").read_bytes() == b"swapped"
    else:
        assert not trash(fc)


def test_only_empty_folders_can_go(fc, files_root):
    mkdir(fc, OWNER, "shared", "/folder")
    entry, = feed(fc, OWNER, "shared")["changes"]
    body = request_for(entry)
    path = files_root / "shared" / "folder"
    delete(fc, {**body, "base_revision": 0}, 412)
    (path / "unseen").write_bytes(b"new")
    assert delete(fc, body, 409)["reason"] == "not_empty"
    assert (path / "unseen").read_bytes() == b"new"
    (path / "unseen").rename(path.parent / "saved")
    result = delete(fc, body)
    assert not path.exists() and result["trash_id"] is None and not trash(fc)
    assert result["id"] == entry["id"] and result["revision"] > entry["revision"]


def test_wrong_kind_links_and_invalid_bodies_are_refused(fc, files_root):
    base = ok(sync_up(fc, OWNER, "shared", "/notes", b"seen", None))
    directory = {"root": "shared", "type": "dir", "path": "/notes", "base_revision": base["revision"]}
    file = request_for(base)
    for body in (directory | {"base_hash": file["base_hash"]}, directory | {"base_hash": None},
                 directory | {"type": "file"}, file | {"base_hash": None}, file | {"base_hash": "bad"},
                 file | {"base_revision": True}, file | {"extra": True}, file | {"type": "link"},
                 {k: v for k, v in file.items() if k != "base_revision"}, directory | {"path": "/"}):
        delete(fc, body, 422)
    delete(fc, directory, 409)
    folder = files_root / "shared"
    (folder / "link").symlink_to("notes")
    delete(fc, file | {"path": "/link"}, 409)
    mkdir(fc, OWNER, "shared", "/dir")
    delete(fc, file | {"path": "/dir"}, 409)
    assert (folder / "link").is_symlink() and (folder / "notes").read_bytes() == b"seen"
    assert (folder / "dir").is_dir() and not trash(fc)


def test_family_sessions_cannot_delete_even_with_shared_write_access(box, people, files_root):
    owner = people["owner"]["headers"]
    base = ok(sync_up(box, owner, "shared", "/notes", b"seen", None))
    for role in ("guest", "child", "teen", "adult"):
        assert delete(box, request_for(base), 403, people[role]["headers"])["error"] == "permission_denied"
    assert (files_root / "shared" / "notes").read_bytes() == b"seen"
    delete(box, request_for(base), headers=owner)


def test_an_agent_needs_a_whole_space_grant(fc, files_root):
    mkdir(fc, OWNER, "shared", "/Inbox")
    base = ok(sync_up(fc, OWNER, "shared", "/Inbox/notes", b"seen", None))
    grant = {"subject": {"kind": "agent", "id": "hermes"}, "root": "shared", "path": "/Inbox",
             "access": "rw", "approve": True}
    ok(fc.post("/v1/files/grants", headers=OWNER, json=grant), 202)
    assert delete(fc, request_for(base), 403, AGENT)["reason"] == "no_grant"
    assert (files_root / "shared" / "Inbox" / "notes").read_bytes() == b"seen" and not trash(fc)


def test_a_whole_space_grant_lets_an_agent_delete(fc, files_root):
    base = ok(sync_up(fc, OWNER, "shared", "/notes", b"seen", None))
    grant = {"subject": {"kind": "agent", "id": "hermes"}, "root": "shared", "path": "/",
             "access": "rw", "approve": True}
    ok(fc.post("/v1/files/grants", headers=OWNER, json=grant), 202)
    delete(fc, request_for(base), headers=AGENT)
    assert not (files_root / "shared" / "notes").exists() and len(trash(fc)) == 1


def test_a_swapped_file_that_cannot_go_back_is_listed_in_the_trash(fc, files_root, monkeypatch):
    base = ok(sync_up(fc, OWNER, "shared", "/notes", b"seen", None))
    path = files_root / "shared" / "notes"
    other = path.with_name("other")
    other.write_bytes(b"swapped")
    rename = os.rename

    def swap(src, dst, **kwargs):
        if src == "notes":
            other.replace(path)
        rename(src, dst, **kwargs)

    def refuse(*args, **kwargs):
        raise PermissionError(errno.EPERM, "links are not allowed here")

    with monkeypatch.context() as patch:
        patch.setattr(os, "rename", swap)
        patch.setattr(os, "link", refuse)
        delete(fc, request_for(base), 412)
    row, = trash(fc)
    ok(fc.post("/v1/files/ops", headers=OWNER, json={"op": "restore_trash", "trash_id": row["id"]}))
    assert path.read_bytes() == b"swapped"


def test_a_folder_swapped_in_stays_whole(fc, files_root, monkeypatch):
    base = ok(sync_up(fc, OWNER, "shared", "/notes", b"seen", None))
    path = files_root / "shared" / "notes"
    rename = os.rename

    def swap(src, dst, **kwargs):
        if src == "notes":
            path.unlink()
            path.mkdir()
            (path / "unseen").write_bytes(b"new")
        rename(src, dst, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(os, "rename", swap)
        delete(fc, request_for(base), 412)
    assert (path / "unseen").read_bytes() == b"new" and not trash(fc)


def test_404_is_only_said_when_the_disk_says_so(fc, files_root, monkeypatch):
    """A sync client reads 404 as "already gone", so an index that lags or fails must not answer it."""
    base = ok(sync_up(fc, OWNER, "shared", "/notes", b"seen", None))
    folder = files_root / "shared"
    os.mkfifo(folder / "pipe")
    assert delete(fc, request_for(base) | {"path": "/pipe"}, 409)["reason"] == "type_mismatch"
    with monkeypatch.context() as patch:
        patch.setattr(Transfer, "_current", lambda *args: None)
        assert delete(fc, request_for(base), 409)["reason"] == "raced"
    assert (folder / "notes").read_bytes() == b"seen" and not trash(fc)
