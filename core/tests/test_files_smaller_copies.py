# SPDX-License-Identifier: Apache-2.0
import json
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from dataclasses import replace
from datetime import timedelta
from threading import Event

from files_support import ADULT, AGENT, OWNER, fc, files_root, files_settings, ok, upload  # noqa: F401

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import InvalidRequestError, OperationalError

from media_support import FakeMedia
from test_identity import LOCAL_PEER, PASSWORD, csrf, enrol, id_settings, setup_owner, stepped
from onemind_core.app import create_app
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


# ---- access that ends between the check after conversion and the link ----------------------------
COPY = "race.png.small.jpg"


class Household:
    """A made-up owner and adult with real browser sessions, and one confirmed copy plan of the adult."""

    def __init__(self, client, monkeypatch, shared):
        self.owner, self.monkeypatch = client, monkeypatch
        setup_owner(client)
        self.ana = enrol(client, "adult", "ana")
        self.ana_id = self.ana.get("/v1/me").json()["principal"]["id"]
        self.svc = client.app.state.files_service
        self.root = "shared" if shared else f"home:{self.ana_id}"
        ok(self.ana.post(OPS, headers=csrf(self.ana), json={"op": "mkdir", "root": self.root, "path": "/album"}))
        assert upload(self.ana, csrf(self.ana), self.root, "/album", "race.png", PNG).status_code == 204
        base = self.svc.settings.root
        self.folder = (base / "shared" if shared else base / "home" / self.svc.space_dir_name(self.ana_id)) / "album"
        entry = ok(self.ana.get("/v1/files/stat", params={"root": self.root, "path": "/album/race.png"}))
        self.plan = ok(self.ana.post(OPS, headers=csrf(self.ana), json={
            "op": "prepare_smaller_copies", "root": self.root, "folder": "/album",
            "selection": [{"path": "/album/race.png", "changed_at": entry["changed_at"]}]}))
        self.converted = False
        monkeypatch.setattr(self.svc.media, "smaller_copy", self._convert)

    def _convert(self, *_):
        self.converted = True
        return JPEG

    def run(self):
        return run(self.ana, self.plan, headers=csrf(self.ana))

    def cancel(self):
        return self.ana.post(OPS, headers=csrf(self.ana), json={"op": "cancel_smaller_copies", "plan_id": self.plan["id"]})

    def sign_out(self):
        assert self.ana.post("/v1/auth/logout", headers=csrf(self.ana)).status_code == 204

    def disable(self):
        assert self.owner.post(f"/v1/users/{self.ana_id}/disable", headers=csrf(self.owner)).status_code == 200

    def demote(self):
        assert stepped(self.owner, "PATCH", f"/v1/users/{self.ana_id}", json={"role": "child"}).status_code == 200

    def move_folder(self):
        self.folder.rename(self.folder.with_name("moved"))
        self.folder.mkdir()

    def copies(self):
        return sorted(str(f.relative_to(self.svc.settings.root)) for f in self.svc.settings.root.rglob(COPY))

    def stages(self):
        return list((self.svc.settings.root / ".system").rglob("rst_*"))

    @contextmanager
    def frozen(self, boundary):
        """Run the copy in a thread and hold it once at `boundary`: before it takes the Files lock, when the private
        stage is on disk, or when the link exists."""
        reached, resume, armed = Event(), Event(), [True]

        def hold():
            if self.converted and armed:
                armed.clear()
                reached.set()
                assert resume.wait(20)

        real_lock, sync, link = self.svc._lock, os.fsync, os.link

        class Gate:
            def __enter__(self):
                hold()
                return real_lock.__enter__()

            def __exit__(self, *exc):
                return real_lock.__exit__(*exc)

        def staged(fd):
            sync(fd)
            if os.fstat(fd).st_size == len(JPEG):
                hold()

        def linked(*args, **kw):
            link(*args, **kw)
            hold()

        with self.monkeypatch.context() as gate, ThreadPoolExecutor(max_workers=1) as thread:
            obj, name, value = {"lock": (self.svc, "_lock", Gate()), "staged": (os, "fsync", staged),
                                "linked": (os, "link", linked)}[boundary]
            gate.setattr(obj, name, value)
            running = thread.submit(self.run)
            try:
                assert reached.wait(10)
                yield running
            finally:
                resume.set()
                running.exception(timeout=20)


@pytest.fixture
def household(settings, clock, executor, files_settings, monkeypatch, request):
    s = id_settings(replace(settings, sections={**settings.sections, "files": files_settings}))
    with TestClient(create_app(s, clock=clock, executor=executor), client=LOCAL_PEER) as c:
        yield Household(c, monkeypatch, shared=getattr(request, "param", False))


@pytest.mark.parametrize("boundary", ["lock", "staged"])
@pytest.mark.parametrize("end_access", ["sign_out", "disable"])
def test_ended_session_publishes_nothing(household, boundary, end_access):
    with household.frozen(boundary) as running:
        getattr(household, end_access)()
        assert household.copies() == []
    assert running.result().status_code == 401
    assert household.copies() == [] and household.stages() == []


@pytest.mark.parametrize("household", [True], indirect=True)
@pytest.mark.parametrize("boundary", ["lock", "staged"])
def test_lost_write_access_publishes_nothing(household, boundary):
    with household.frozen(boundary) as running:
        household.demote()
    r = running.result()
    if r.status_code == 200:
        item = r.json()["items"][0]
        assert item["state"] == "failed" and "access changed" in item["message"]
    else:
        assert r.status_code == 401
    assert household.copies() == [] and household.stages() == []


@pytest.mark.parametrize("boundary", ["lock", "staged"])
def test_replaced_folder_publishes_nothing(household, boundary):
    with household.frozen(boundary) as running:
        household.move_folder()
    assert ok(running.result())["items"][0]["state"] == "failed"
    assert household.copies() == [] and household.stages() == []


def test_refused_publication_frees_the_worker_for_a_new_sign_in(household):
    with household.frozen("staged") as running:
        household.sign_out()
    assert running.result().status_code == 401
    assert household.ana.post("/v1/auth/login", json={"username": "ana", "password": PASSWORD}).status_code == 200
    result = ok(household.run())
    assert result["items"][0]["state"] == "copied"
    assert ok(household.run()) == result and len(household.copies()) == 1


def test_receipt_survives_cancel_and_sign_out_after_the_link(household):
    with ThreadPoolExecutor(max_workers=1) as other:
        with household.frozen("linked") as running:
            cancelling = other.submit(household.cancel)  # waits for the publication that already happened
            assert len(household.copies()) == 1
        cancelled = ok(cancelling.result(timeout=20))
    item = ok(running.result())["items"][0]
    assert item["state"] == "copied"
    assert cancelled["cancelled"] and cancelled["items"][0] == item
    household.sign_out()
    assert household.ana.post("/v1/auth/login", json={"username": "ana", "password": PASSWORD}).status_code == 200
    assert ok(household.run())["items"][0] == item and len(household.copies()) == 1


@pytest.mark.parametrize("case", ["unchanged", "changed_bytes", "replaced_source", "moved_folder", "revoked", "replaced_copy"])
def test_selected_copy_stage_boundary(household, monkeypatch, case):
    folder = household.folder
    session_headers = csrf(household.ana)
    assert folder.is_relative_to(household.svc.settings.root)
    source = folder / "race.png"
    original_inode = source.stat().st_ino
    moved = folder.with_name("moved")
    retained = folder / "retained.png"
    links = []
    stage_seen = []
    sync, link = os.fsync, os.link

    def observe_stage():
        stages = household.stages()
        assert len(stages) == 1 and stages[0].read_bytes() == JPEG
        assert household.copies() == []
        stage_seen.append(stages[0].name)

    def staged(fd):
        sync(fd)
        if not household.converted or stage_seen or os.fstat(fd).st_size != len(JPEG):
            return
        observe_stage()
        if case == "changed_bytes":
            with source.open("ab") as stream:
                stream.write(b"fixture change")
        elif case == "replaced_source":
            source.rename(retained)
            source.write_bytes(PNG)
            assert source.stat().st_ino != original_inode

    def at_link(*args, **kwargs):
        if args[1] == COPY:
            assert stage_seen
            if case == "moved_folder":
                household.move_folder()
                (folder / COPY).write_bytes(b"synthetic existing destination")
            links.append(args[1])
        link(*args, **kwargs)
        if args[1] == COPY and case == "revoked":
            household.sign_out()
        if args[1] == COPY and case == "replaced_copy":
            (folder / COPY).rename(folder / "relocated.jpg")
            (folder / COPY).write_bytes(b"synthetic replacement")

    with monkeypatch.context() as hooks:
        hooks.setattr(os, "fsync", staged)
        hooks.setattr(os, "link", at_link)
        first = ok(household.run())
        if case == "revoked":
            assert run(household.ana, household.plan, headers=session_headers).status_code == 401
            assert household.ana.post("/v1/auth/login", json={"username": "ana", "password": PASSWORD}).status_code == 200
        replay = ok(household.run())
    copies = household.copies()
    stages = household.stages()
    item = first["items"][0]
    print(f"case={case} stage_at_boundary={stage_seen} stages_after={len(stages)} links={len(links)}")
    print(f"receipt={first} replay_equal={replay == first} paths_on_disk={copies} "
          f"saved_count={sum(row['state'] == 'copied' for row in first['items'])}")
    assert len(stage_seen) == 1 and not stages
    assert replay == first
    if case == "unchanged":
        assert links == [COPY] and len(copies) == 1
        assert source.read_bytes() == PNG and source.stat().st_ino == original_inode
        assert (folder / COPY).read_bytes() == JPEG and item["state"] == "copied"
    elif case in {"changed_bytes", "replaced_source"}:
        assert links == [] and copies == []
        assert item["state"] == "failed" and "changed" in item["message"].lower()
        if case == "changed_bytes":
            assert source.read_bytes() == PNG + b"fixture change" and source.stat().st_ino == original_inode
        else:
            assert retained.read_bytes() == source.read_bytes() == PNG
            assert retained.stat().st_ino == original_inode
    elif case == "moved_folder":
        assert links == [COPY] and len(copies) == 2
        assert (moved / "race.png").read_bytes() == PNG
        assert (moved / "race.png").stat().st_ino == original_inode
        assert (folder / COPY).read_bytes() == b"synthetic existing destination"
        assert (moved / COPY).read_bytes() == JPEG
        assert item["state"] == "uncertain" and not item.get("retryable")
        assert item["destination"] == f"/album/{COPY}" and "moved" not in str(first)
    else:
        assert links == [COPY] and len(copies) == 1
        assert source.read_bytes() == PNG and source.stat().st_ino == original_inode
        assert item["state"] == "uncertain" and not item.get("retryable")
        if case == "revoked":
            assert (folder / COPY).read_bytes() == JPEG
        else:
            assert (folder / COPY).read_bytes() == b"synthetic replacement"
            assert (folder / "relocated.jpg").read_bytes() == JPEG


@pytest.mark.parametrize(("db_error", "audit_mode", "sqlite_code", "invalidated", "unexpected_fault"), [
    pytest.param(OperationalError, "writable", None, True, False, id="operational-writable"),
    pytest.param(OperationalError, "rejected", None, True, False, id="operational-rejected"),
    pytest.param(InvalidRequestError, "writable", None, False, True, id="invalid-request-writable"),
    pytest.param(InvalidRequestError, "interrupted", None, False, True, id="invalid-request-interrupted"),
    pytest.param(OperationalError, "writable", sqlite3.SQLITE_ERROR, False, True, id="sqlite-missing-column"),
    pytest.param(OperationalError, "writable", sqlite3.SQLITE_BUSY, False, False, id="sqlite-busy"),
    pytest.param(OperationalError, "writable", None, False, True, id="operational-unclassified"),
])
def test_post_link_session_db_error_returns_uncertain_receipt(
    household, monkeypatch, caplog, tmp_path, db_error, audit_mode, sqlite_code, invalidated, unexpected_fault,
):
    identity = household.ana.app.state.identity
    svc = household.svc
    source = household.folder / "race.png"
    copy = household.folder / COPY
    relocated = household.folder / "synthetic-relocated.jpg"
    existing = household.folder / "existing.jpg"
    existing.write_bytes(b"existing synthetic file")
    private_detail = "synthetic private lookup detail"
    statement = "SELECT synthetic_private_field WHERE ?"
    busy_statement = "SELECT name FROM sqlite_schema WHERE name = ?"
    sqlite_path = tmp_path / "synthetic-readback-lock.db"
    parameter = "synthetic bound parameter"
    audit_detail = "synthetic audit storage unavailable"
    diagnostic = "Unexpected database error verifying a linked smaller copy"
    audit_warning = "Could not confirm the audit write for an unverified smaller copy"
    writes = []
    failures = []
    reindexed = []
    audit_attempts = []
    link, one, reindex = os.link, identity.repo.one, svc.reindex
    audit = svc.gw.audit
    append = audit.append
    event = "files.smaller_copy.publication_uncertain"

    def record_link(*args, **kwargs):
        link(*args, **kwargs)
        if args[1] == COPY:
            writes.append(args[1])

    def raise_sqlite_error():
        query = statement
        with pytest.raises(sqlite3.OperationalError) as raised:
            if sqlite_code == sqlite3.SQLITE_BUSY:
                query = busy_statement
                with closing(sqlite3.connect(sqlite_path, timeout=0)) as writer:
                    writer.execute("CREATE TABLE synthetic_lock (id INTEGER)")
                    writer.commit()
                    writer.execute("BEGIN EXCLUSIVE")
                    with closing(sqlite3.connect(sqlite_path, timeout=0)) as reader:
                        reader.execute(query, (parameter,)).fetchall()
            else:
                with closing(sqlite3.connect(":memory:")) as reader:
                    reader.execute(query, (parameter,)).fetchall()
        assert raised.value.sqlite_errorcode == sqlite_code
        raise OperationalError(query, (parameter,), raised.value) from raised.value

    def fail_readback_once(*args, **kwargs):
        if writes and not failures:
            assert copy.read_bytes() == JPEG
            failures.append(True)
            if unexpected_fault:
                copy.rename(relocated)
                copy.write_bytes(b"synthetic replacement")
            if sqlite_code is not None:
                raise_sqlite_error()
            if db_error is OperationalError:
                # True models a dialect-confirmed disconnect. False leaves the driver fault unclassified.
                raise OperationalError(statement, (parameter,), RuntimeError(private_detail),
                                       connection_invalidated=invalidated)
            raise InvalidRequestError(f"{statement} {parameter} {private_detail} {household.folder}")
        return one(*args, **kwargs)

    def record_reindex(root, parts, **kwargs):
        reindexed.append(parts)
        reindex(root, parts, **kwargs)

    def interrupt_sync(_):
        raise OSError(audit_detail)

    def write_audit(name, principal=None, action_id=None, data=None):
        if name != event:
            return append(name, principal, action_id, data)
        audit_attempts.append(data["payload"])
        if audit_mode == "rejected":
            raise OSError(audit_detail)
        with monkeypatch.context() as interrupted:
            if audit_mode == "interrupted":
                interrupted.setattr(audit, "_sync_to", interrupt_sync)
            return append(name, principal, action_id, data)

    monkeypatch.setattr(os, "link", record_link)
    monkeypatch.setattr(identity.repo, "one", fail_readback_once)
    monkeypatch.setattr(svc, "reindex", record_reindex)
    monkeypatch.setattr(audit, "append", write_audit)
    with closing(TestClient(household.ana.app, base_url=str(household.ana.base_url), client=LOCAL_PEER,
                            cookies=household.ana.cookies, raise_server_exceptions=False)) as client:
        reply = run(client, household.plan, headers=csrf(client))
        assert writes == [COPY] and failures == [True]
        assert source.read_bytes() == PNG
        if unexpected_fault:
            assert copy.read_bytes() == b"synthetic replacement"
            assert relocated.read_bytes() == JPEG
        else:
            assert copy.read_bytes() == JPEG
        assert existing.read_bytes() == b"existing synthetic file"
        assert reply.status_code == 200
        result = reply.json()
        assert not any(item["state"] == "copied" for item in result["items"])
        item = result["items"][0]
        assert item["state"] == "uncertain" and "could not be verified" in item["message"]
        assert item["destination"] == f"/album/{COPY}" and not item.get("retryable")
        assert ok(run(client, household.plan, headers=csrf(client))) == result
    assert reindexed == [("album", COPY)]
    assert writes == [COPY] and household.stages() == []
    payload = {"request_id": household.plan["id"], "index": 0, "size": len(JPEG)}
    assert audit_attempts == [payload]
    rows = [json.loads(line) for line in audit.path.read_text().splitlines()]
    rows = [row for row in rows if row["event"] == event]
    # The interrupted append reached the file before sync failed. A readable line leaves durability unknown.
    assert [row["data"]["payload"] for row in rows] == ([] if audit_mode == "rejected" else [payload])
    messages = [record.getMessage() for record in caplog.records
                if record.name == "onemind_core.files.smaller_copies"]
    assert messages.count(audit_warning) == int(audit_mode != "writable")
    for detail in (statement, busy_statement, "synthetic_private_field", parameter, private_detail, audit_detail,
                   str(household.folder), str(sqlite_path), relocated.name):
        assert detail not in reply.text and detail not in caplog.text and detail not in json.dumps(rows)
    assert messages.count(diagnostic) == int(unexpected_fault)
    assert ("internal error" in item["message"]) == unexpected_fault
