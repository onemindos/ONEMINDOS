# SPDX-License-Identifier: Apache-2.0
"""Samba-recycled Home files use the existing Files Trash operations."""

import os
from datetime import UTC, datetime, timedelta

from onemind_core.files.access import Root

from files_support import ADULT, OWNER, approve_request, audit_events, fc, files_root, files_settings, mkdir, ok, upload  # noqa: F401


def recycled(fc, files_root, person, name, content=b"deleted"):
    service = fc.app.state.files_service
    home = service.share_folder("home", person).split("/")[1]
    path = files_root / ".system" / "trash" / ".smb" / home / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def listed(fc, person=OWNER):
    return ok(fc.get("/v1/files/trash", headers=person))


def restore(fc, trash_id, person=OWNER, **params):
    return fc.post("/v1/files/ops", headers=person, json={"op": "restore_trash", "trash_id": trash_id, **params})


def test_recycle_list_merges_normal_trash_and_restores_only_own_home(fc, files_root, settings):
    mkdir(fc, OWNER, "home:owner", "/notes")
    retained = recycled(fc, files_root, "owner", "notes/meeting.txt", b"previous")
    duplicate = recycled(fc, files_root, "owner", "notes/Copy #1 of meeting.txt", b"another version")
    recycled(fc, files_root, "adult", "private.txt")
    ok(upload(fc, OWNER, "home:owner", "/notes", "meeting.txt", b"current"), 204)
    ok(upload(fc, OWNER, "home:owner", "/", "ordinary.txt", b"ordinary"), 204)
    ordinary = ok(fc.post("/v1/files/ops", headers=OWNER, json={"op": "trash", "root": "home:owner", "path": "/ordinary.txt"}))

    items = {row["name"]: row for row in listed(fc)}
    assert set(items) == {"meeting.txt", "Copy #1 of meeting.txt", "ordinary.txt"}
    assert items["ordinary.txt"] == ordinary
    smb = items["meeting.txt"]
    assert smb["root"] == "home:owner" and smb["path"] == "/notes/meeting.txt" and smb["size"] == 8
    assert fc.app.state.files_service.repo.trash_item(smb["id"]) is None
    assert [item["name"] for item in listed(fc, ADULT)] == ["private.txt"]
    assert restore(fc, smb["id"], ADULT).status_code == 404
    assert restore(fc, smb["id"], to_root="home:adult").status_code == 403
    assert restore(fc, smb["id"]).status_code == 409
    assert retained.exists()

    restored = ok(restore(fc, smb["id"], to_path="/notes/recovered.txt"))
    assert restored["path"] == "/notes/recovered.txt" and restored["size"] == 8
    assert (files_root / "home" / "owner" / "notes" / "recovered.txt").read_bytes() == b"previous"
    assert (files_root / "home" / "owner" / "notes" / "meeting.txt").read_bytes() == b"current"
    assert not retained.exists() and duplicate.exists()
    assert restore(fc, smb["id"]).status_code == 404
    [restored_event] = [event for event in audit_events(settings) if event["event"] == "files.restored"]
    assert restored_event["data"]["payload"] == {"trash_id": smb["id"], "source": "smb"}


def test_symlinks_and_replaced_handles_are_refused(fc, files_root, tmp_path):
    retained = recycled(fc, files_root, "owner", "old.txt")
    secret = tmp_path / "outside"
    secret.mkdir()
    (secret / "secret.txt").write_text("private")
    (retained.parent / "escape-folder").symlink_to(secret)
    (retained.parent / "escape-file").symlink_to(secret / "secret.txt")
    [row] = listed(fc)
    assert row["name"] == "old.txt"
    retained.unlink()
    retained.write_bytes(b"different data")
    assert restore(fc, row["id"]).status_code == 404
    [new] = listed(fc)
    assert new["id"] != row["id"]


def test_restore_keeps_a_concurrent_replacement(fc, files_root, monkeypatch):
    retained = recycled(fc, files_root, "owner", "race.txt")
    dest = files_root / "home" / "owner" / "race.txt"
    [row] = listed(fc)
    link = os.link

    def replace_destination(*args, **kwargs):
        link(*args, **kwargs)
        dest.unlink()
        dest.write_bytes(b"new live file")

    monkeypatch.setattr(os, "link", replace_destination)
    assert restore(fc, row["id"]).status_code == 409
    assert retained.read_bytes() == b"deleted"
    assert dest.read_bytes() == b"new live file"


def test_smb_quota_retention_and_approved_empty_use_the_private_tree(fc, files_root, clock):
    retained = recycled(fc, files_root, "owner", "old.txt", b"old")
    other = recycled(fc, files_root, "adult", "other.txt")
    clock.now = datetime.fromtimestamp(retained.stat().st_ctime, UTC) + timedelta(microseconds=1)
    service = fc.app.state.files_service
    assert service.usage(Root("home", "owner")) == 3
    quota = ok(fc.put("/v1/files/quotas/owner", headers=OWNER, json={"limit_bytes": 64}))
    assert quota["used_bytes"] == 3
    pending = ok(fc.post("/v1/files/trash/empty", headers=OWNER, json={"trash": "home"}), 202)
    assert pending["plan"]["items"] == 1 and pending["plan"]["bytes"] == 3
    later = recycled(fc, files_root, "owner", "later.txt", b"later")
    assert datetime.fromtimestamp(later.stat().st_ctime, UTC) > clock()
    assert approve_request(fc, pending) == {"items": 1, "bytes": 3}
    assert not retained.exists() and later.exists() and other.exists()
    assert service.usage(Root("home", "owner")) == 5

    clock.now = datetime.fromtimestamp(later.stat().st_ctime, UTC) + timedelta(days=31)
    assert listed(fc) == [] and not later.exists()
    assert other.exists()  # listing Home never probes someone else's SMB trash
    assert listed(fc, ADULT) == [] and not other.exists()
