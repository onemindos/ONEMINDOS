# SPDX-License-Identifier: Apache-2.0
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event

from files_support import ADULT, AGENT, OWNER, fc, files_root, files_settings, ok, upload  # noqa: F401

import pytest

from media_support import FakeMedia
from onemind_core.files import paths
from onemind_core.files.media import MediaUnavailable

ROOT = "home:owner"
OPS = "/v1/files/ops"
PNG = b"\x89PNG\r\n\x1a\n"
JPEG = b"\xff\xd8\xffsynthetic protocol placeholder\xff\xd9"


def selected(fc, name, data=PNG):
    assert upload(fc, OWNER, ROOT, "/", name, data).status_code == 204
    path = f"/{name}"
    entry = ok(fc.get("/v1/files/stat", headers=OWNER, params={"root": ROOT, "path": path}))
    return {"path": path, "changed_at": entry["changed_at"]}


def prepare(fc, selection, headers=OWNER):
    return fc.post(OPS, headers=headers, json={"op": "prepare_smaller_copies", "root": ROOT,
                                              "folder": "/", "selection": selection})


def run(fc, plan, index=0, headers=OWNER):
    return fc.post(OPS, headers=headers, json={"op": "run_smaller_copy", "plan_id": plan["id"], "index": index})


def test_only_selected_inputs_and_idempotent_readback(fc, monkeypatch):
    files = [selected(fc, f"synthetic-{i}.png", PNG + bytes([i])) for i in range(4)]
    seen = []

    def copy(fd, size):
        seen.append(os.pread(fd, size, 0))
        return JPEG

    monkeypatch.setattr(fc.app.state.files_service.media, "smaller_copy", copy)
    plan = ok(prepare(fc, files[:3]))
    assert seen == []
    assert run(fc, plan, headers=ADULT).status_code == 404
    assert run(fc, plan, headers=AGENT).status_code == 403
    assert prepare(fc, files[:3], ADULT).status_code == 403
    assert prepare(fc, files[:3], AGENT).status_code == 403
    for index in range(3):
        result = ok(run(fc, plan, index))
        assert result["items"][index] == {"state": "copied", "source": f"/synthetic-{index}.png",
                                           "destination": f"/synthetic-{index}.png.small.jpg", "size": len(JPEG)}
        assert ok(run(fc, plan, index)) == result
    assert seen == [PNG + bytes([i]) for i in range(3)]
    for index in range(4):
        origin = {"root": ROOT, "path": f"/synthetic-{index}.png"}
        assert ok(fc.get("/v1/files/download", headers=OWNER, params=origin)).content == PNG + bytes([index])
        copy_params = origin | {"path": origin["path"] + ".small.jpg"}
        r = fc.get("/v1/files/download", headers=OWNER, params=copy_params)
        assert r.status_code == (200 if index < 3 else 404)
        if index < 3:
            assert r.content == JPEG


def test_refuses_conflict_changed_input_and_link(fc, monkeypatch):
    svc = fc.app.state.files_service
    a, b, c = [selected(fc, name) for name in ("a.png", "b.png", "c.png")]
    plan = ok(prepare(fc, [a, b, c]))
    assert upload(fc, OWNER, ROOT, "/", "a.png.small.jpg", b"existing").status_code == 204
    assert prepare(fc, [a]).status_code == 409
    home = svc.settings.root / "home" / svc.space_dir_name("owner")
    (home / "b.png").write_bytes(PNG + b"changed")
    (home / "c.png").rename(home / "other.png")
    (home / "c.png").symlink_to(home / "other.png")
    monkeypatch.setattr(svc.media, "smaller_copy", lambda *_: (_ for _ in ()).throw(AssertionError("image accessed")))
    for index, reason in enumerate(("already taken", "changed", "symbolic link")):
        entry = ok(run(fc, plan, index))["items"][index]
        assert entry["state"] == "failed" and reason in entry["message"]
    assert (home / "a.png.small.jpg").read_bytes() == b"existing"
    assert prepare(fc, [b]).json()["error"] == "stale_precondition"


def test_cancel_before_publish_and_retry_once(fc, monkeypatch):
    selection = [selected(fc, "cancel.png"), selected(fc, "retry.jpg", JPEG)]
    plan = ok(prepare(fc, selection))
    media = fc.app.state.files_service.media
    started, finish = Event(), Event()

    def wait_for_cancel(*_):
        started.set()
        assert finish.wait(5)
        return JPEG

    monkeypatch.setattr(media, "smaller_copy", wait_for_cancel)
    with ThreadPoolExecutor(max_workers=1) as thread:
        running = thread.submit(run, fc, plan)
        try:
            assert started.wait(5)
            assert run(fc, plan, 1).status_code == 503
            result = ok(fc.post(OPS, headers=OWNER, json={"op": "cancel_smaller_copies", "plan_id": plan["id"]}))
            assert result["cancelled"] and all(i["state"] == "pending" for i in result["items"])
        finally:
            finish.set()
        assert ok(running.result(timeout=5)) == result
    assert ok(run(fc, plan, 1)) == result

    retried = ok(prepare(fc, selection[1:]))
    attempts = iter((None, JPEG))

    def transient(*_):
        data = next(attempts)
        if data is None:
            raise MediaUnavailable("synthetic outage")
        return data

    monkeypatch.setattr(media, "smaller_copy", transient)
    assert ok(run(fc, retried))["items"][0]["retryable"]
    result = ok(run(fc, retried))
    assert result["items"][0]["state"] == "copied"
    assert ok(run(fc, retried)) == result


def test_expiry_input_limits_and_retry_limit(fc, monkeypatch):
    selection = [selected(fc, "retry.png"), selected(fc, "wrong.png", b"text")]
    assert prepare(fc, selection).json()["reason"] == "unsupported_image"
    assert prepare(fc, selection * 3).status_code == 422
    plan = ok(prepare(fc, selection[:1]))
    svc = fc.app.state.files_service

    def unavailable(*_):
        raise MediaUnavailable("synthetic outage")

    monkeypatch.setattr(svc.media, "smaller_copy", unavailable)
    assert ok(run(fc, plan))["items"][0]["retryable"]
    result = ok(run(fc, plan))
    assert not result["items"][0]["retryable"]
    assert ok(run(fc, plan)) == result
    later = svc.clock() + timedelta(minutes=11)
    monkeypatch.setattr(svc, "clock", lambda: later)
    assert run(fc, plan).json()["error"] == "expired"

    fresh = ok(prepare(fc, selection[:1]))

    def expires_during_resize(*_):
        monkeypatch.setattr(svc, "clock", lambda: later + timedelta(minutes=11))
        return JPEG

    monkeypatch.setattr(svc.media, "smaller_copy", expires_during_resize)
    result = ok(run(fc, fresh))["items"][0]
    assert result["state"] == "failed" and "expired" in result["message"]
    assert fc.get("/v1/files/stat", headers=OWNER, params={"root": ROOT, "path": "/retry.png.small.jpg"}).status_code == 404


def test_smaller_copy_socket_retries_disconnect_and_rejects_bad_frames(fc, monkeypatch):
    media = FakeMedia()
    try:
        media.smaller_copy_answers = [None, b"OK\n" + JPEG, b"ERR\n", b"OK\n" + JPEG[:-2]]
        monkeypatch.setattr(fc.app.state.files_service.media, "socket_path", media.path)
        files = [selected(fc, f"socket-{i}.png") for i in range(4)]
        plan = ok(prepare(fc, files[:3]))
        assert ok(run(fc, plan))["items"][0]["retryable"]
        assert ok(run(fc, plan))["items"][0]["state"] == "copied"
        for index in (1, 2):
            result = ok(run(fc, plan, index))["items"][index]
            assert result["state"] == "failed" and not result["retryable"]
            assert ok(run(fc, plan, index))["items"][index] == result
        assert media.requests == [("smaller-copy", len(PNG))] * 3
        rows = ok(fc.get("/v1/files/list", headers=OWNER, params={"root": ROOT, "path": "/"}))
        assert [row["name"] for row in rows if row["name"].endswith(".small.jpg")] == ["socket-0.png.small.jpg"]
    finally:
        media.stop()


@pytest.mark.parametrize("boundary, state", [("sync", "copied"), ("readback", "uncertain"), ("cleanup", "copied")])
def test_publication_receipt_survives_post_link_error(fc, monkeypatch, boundary, state):
    source = selected(fc, "publish.png")
    plan = ok(prepare(fc, [source]))
    svc = fc.app.state.files_service
    home = svc.settings.root / "home" / svc.space_dir_name("owner")
    calls = []
    monkeypatch.setattr(svc.media, "smaller_copy", lambda *_: calls.append("convert") or JPEG)
    event = svc.event
    monkeypatch.setattr(svc, "event", lambda name, *args, **kw: calls.append(name) or event(name, *args, **kw))
    reindex = svc.reindex
    monkeypatch.setattr(svc, "reindex", lambda *args, **kw: calls.append("reindex") or reindex(*args, **kw))
    sync, stat, unlink = os.fsync, paths.lstat_at, os.unlink

    def broken_sync(fd):
        if os.path.samestat(os.fstat(fd), home.stat()):
            raise OSError("injected directory sync error")
        sync(fd)

    def broken_readback(fd, name):
        if name == "publish.png.small.jpg":
            raise OSError("injected readback error")
        return stat(fd, name)

    def broken_cleanup(name, *args, **kw):
        if str(name).startswith("rst_"):
            raise OSError("injected private-stage cleanup error")
        unlink(name, *args, **kw)

    with monkeypatch.context() as injected:
        obj, attr, change = {"sync": (os, "fsync", broken_sync), "readback": (paths, "lstat_at", broken_readback),
                             "cleanup": (os, "unlink", broken_cleanup)}[boundary]
        injected.setattr(obj, attr, change)
        result = ok(run(fc, plan))
    item = result["items"][0]
    assert item["state"] == state and item["message"] and not item.get("retryable")
    assert ok(run(fc, plan)) == result
    assert calls == ["convert", "reindex", "smaller_copy.created" if state == "copied" else "smaller_copy.publication_uncertain"]
    assert (home / "publish.png.small.jpg").read_bytes() == JPEG
    assert (home / "publish.png").read_bytes() == PNG
    assert prepare(fc, [source]).status_code == 409
