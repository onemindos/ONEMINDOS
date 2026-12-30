# SPDX-License-Identifier: Apache-2.0
"""Network locations (item 303, #718): the gateway side against a fake of the NAS mount manager.

The fake answers GET, PUT and DELETE /v1/netmounts over a real Unix socket with the shapes of
internal/storage/netmount/http.go. Nothing is mounted, no NAS is contacted, every name is synthetic."""

from __future__ import annotations

import json
import shutil
import socketserver
import tempfile
import threading
from contextlib import contextmanager
from dataclasses import replace
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient

from onemind_core.app import create_app
from onemind_core.appsecrets.crypto import seal_values
from onemind_core.auth import Principal
from onemind_core.errors import ApiError
from onemind_core.netlocations import CONNECT, SEAL_CONTEXT, Credential, normal_host, normal_share
from onemind_core.storage import StorageService, StorageSettings, StorageTimeout, StorageUnavailable

from conftest import AGENT, GUEST
from test_identity import LOCAL_PEER, SoftAuthenticator, at_box, csrf, enrol, id_settings, register_passkey, setup_owner

BASE = "/v1/storage/network"
USER = "fixture-nas-user"
PASSWORD = "fixture-nas-passphrase"
SMB = {"protocol": "smb", "host": "NAS.Example.test.", "share": "/Family-Album-7/2026/"}
NFS = {"protocol": "nfs", "host": "192.0.2.10", "share": "/export/fixture-vault"}


class FakeManager:
    def __init__(self):
        self.mounts: dict[str, dict] = {}  # id -> status, what the service knows
        self.calls: list[tuple[str, str, dict | None]] = []
        self.refuse: tuple[int, str] | None = None
        self.stuck = False  # DELETE answers 200 but the mount stays
        self.unavailable = {"smb": None, "nfs": None}
        # The shipped manager says False: it cannot prove which server answers. Only this inert double says True.
        self.identity: dict[str, object] = {"smb": True, "nfs": True}

    def changes(self, method: str) -> list[tuple[str, str, dict | None]]:
        return [c for c in self.calls if c[0] == method]


@pytest.fixture
def manager():
    d = tempfile.mkdtemp(prefix="om-net-")  # keep TMPDIR short for the Unix socket
    m = FakeManager()
    m.sock = Path(d) / "s.sock"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _handle(self):
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            body = json.loads(raw) if raw else None
            m.calls.append((self.command, self.path, body))
            if self.path == "/v1/netmounts":
                return self._send(200, {"available": True, "smb_unavailable": m.unavailable["smb"],
                                        "nfs_unavailable": m.unavailable["nfs"],
                                        **{f"{k}_server_identity": v for k, v in m.identity.items()}, "mounts": list(m.mounts.values())})
            if not self.path.startswith("/v1/netmounts/"):
                return self._send(404, {"error": "not_found"})
            mid = self.path.rsplit("/", 1)[1]
            if self.command == "PUT":
                if m.refuse:
                    return self._send(m.refuse[0], {"error": "refused", "reason": m.refuse[1], "message": f"echo {raw!r}"})
                m.mounts[mid] = {"id": mid, "state": "mounted", "protocol": body["protocol"], "access": body["access"]}
            elif self.command == "DELETE" and not m.stuck:
                m.mounts.pop(mid, None)
            return self._send(200, m.mounts.get(mid) or {"id": mid, "state": "unmounted"})

        do_GET = do_PUT = do_DELETE = _handle

    class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
        daemon_threads = True

    srv = Server(str(m.sock), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield m
    srv.shutdown()
    srv.server_close()
    shutil.rmtree(d, ignore_errors=True)


@contextmanager
def box(settings, clock, manager):
    base = id_settings(settings)
    base = replace(base, sections={**base.sections, "storage": StorageSettings(enabled=True, socket=manager.sock, timeout_s=5)})
    with TestClient(create_app(base, clock=clock), client=LOCAL_PEER) as c:
        setup_owner(c)
        register_passkey(c, SoftAuthenticator())
        yield c


@pytest.fixture
def c(settings, clock, manager, monkeypatch):
    monkeypatch.setattr(StorageService, "start", lambda self: None)
    with box(settings, clock, manager) as client:
        yield client


def body_for(c, target, user=USER, password=PASSWORD):
    if target["protocol"] == "nfs":
        return dict(target)
    pk = c.get("/v1/secrets/public-key", headers=csrf(c)).json()
    return {**target, "sealed": seal_values(pk, SEAL_CONTEXT, {"smb": {"user": user, "password": password}})}


def ask(c, target, key="network-request-1", **kw):
    return c.post(BASE, headers={**csrf(c), "Idempotency-Key": key}, json=body_for(c, target, **kw))


def look(c, action):
    """The owner opens the request and reads the exact target."""
    return c.get(f"{BASE}/requests/{action['id']}", headers=csrf(c))


def approve(c, action, plan=None, *, read=True):
    if read:
        look(c, action)
    route = f"/v1/actions/{action['id']}/approve"
    opts = c.post(route + "-options", headers=csrf(c)).json()
    return c.post(route, headers=csrf(c), json={
        "webauthn": c.passkey.assert_(opts["challenge"]), "plan_sha256": plan or action["plan_sha256"], **at_box(c, opts)})


def settled(c, action):
    limit = monotonic() + 5
    while monotonic() < limit:
        now = c.get(f"/v1/actions/{action['id']}", headers=csrf(c)).json()
        if now["state"] in ("succeeded", "failed", "outcome_unknown"):
            return now
        sleep(0.02)
    pytest.fail("the connect action never ended")


def connect(c, target, key="network-request-1"):
    r = ask(c, target, key)
    assert r.status_code == 202, r.text
    ok = approve(c, r.json())
    assert ok.status_code == 200, ok.text
    return settled(c, r.json())


def locations(c):
    r = c.get(BASE, headers=csrf(c))
    assert r.status_code == 200, r.text
    return r.json()["locations"]


def drop(c, location, generation=None):
    return c.post(f"{BASE}/{location['id']}/disconnect", headers=csrf(c), json={"generation": generation or location["generation"]})


def test_smb_connects_only_after_approval_and_keeps_no_sign_in(c, settings, manager):
    r = ask(c, SMB)
    assert r.status_code == 202, r.text
    action = r.json()
    target = {"protocol": "smb", "host": "nas.example.test", "share": "Family-Album-7/2026", "access": "ro"}
    assert set(action["params"]) == {"target"} and action["params"]["target"].startswith("fp_")
    preview = look(c, action)
    assert preview.json() == {"action_id": action["id"], "plan_sha256": action["plan_sha256"], **target}
    assert preview.headers["cache-control"] == "no-store"
    assert manager.changes("PUT") == [] and locations(c) == []  # nothing before approval

    assert c.post(f"/v1/actions/{action['id']}/approve", headers=csrf(c), json={"plan_sha256": action["plan_sha256"]}).status_code == 401
    assert approve(c, action, "sha256:" + "0" * 64).status_code == 409
    assert manager.changes("PUT") == []
    assert approve(c, action).status_code == 200
    assert settled(c, action)["state"] == "succeeded"
    seen = locations(c)
    location_id = seen[0]["id"]
    assert manager.changes("PUT") == [("PUT", f"/v1/netmounts/{location_id}", {**target, "user": USER, "password": PASSWORD})]
    assert [(x["id"], x["state"], x["generation"], x["access"]) for x in seen] == [(location_id, "connected", action["plan_sha256"], "ro")]
    svc = c.app.state.network_locations
    assert svc._held == {}
    db = b"".join(p.read_bytes() for p in Path(settings.audit_path).parent.rglob("*") if p.is_file())
    shown = json.dumps([seen, c.get(f"/v1/actions/{action['id']}", headers=csrf(c)).json()])
    for secret in (USER, PASSWORD):
        assert secret.encode() not in db and secret not in shown


def test_replay_files_nothing_new_and_never_swaps_the_sign_in(c, manager):
    first = ask(c, SMB)
    again = ask(c, SMB)
    assert again.status_code == 200 and again.json()["id"] == first.json()["id"]
    assert ask(c, SMB, password="another-fixture").status_code == 409
    assert ask(c, {**SMB, "share": "Other"}).status_code == 409
    assert manager.changes("PUT") == []


def test_deny_forgets_the_sign_in(c, manager):
    action = ask(c, SMB).json()
    svc = c.app.state.network_locations
    assert len(svc._held) == 1
    assert c.post(f"/v1/actions/{action['id']}/deny", headers=csrf(c)).status_code == 200
    assert svc._held == {} and manager.changes("PUT") == []
    assert look(c, action).status_code == 404  # a decided request shows its target to nobody


def test_a_restart_before_approval_needs_the_password_again(c, manager):
    action = ask(c, SMB).json()
    c.app.state.network_locations._held.clear()  # what a gateway restart leaves
    r = approve(c, action)
    assert r.status_code == 409 and "connect again" in r.json()["message"]
    assert manager.changes("PUT") == []


def test_owner_removed_between_approval_and_run_connects_nothing(c, manager, monkeypatch):
    svc = c.app.state.network_locations
    action = ask(c, NFS).json()
    answers = iter([True, False])  # an owner at approval, no longer when it runs
    look(c, action)
    monkeypatch.setattr(svc, "_is_owner_now", lambda _: next(answers))
    assert approve(c, action, read=False).status_code == 200
    done = settled(c, action)
    assert done["state"] == "failed" and "no longer an owner" in done["result"]["message"]
    assert manager.changes("PUT") == [] and locations(c) == []


def test_only_owners_see_ask_or_disconnect(c, manager):
    connect(c, NFS)
    location = locations(c)[0]
    adult = enrol(c, "adult", "ana")
    for headers, client in ((AGENT, c), (GUEST, c), (csrf(adult), adult)):
        fresh = TestClient(c.app, client=LOCAL_PEER) if client is c else client  # no owner cookie beside the token
        assert fresh.get(BASE, headers=headers).status_code == 403
        assert fresh.post(BASE, headers={**headers, "Idempotency-Key": "not-an-owner"}, json=NFS).status_code == 403
        assert fresh.post(f"{BASE}/{location['id']}/disconnect", headers=headers,
                          json={"generation": location["generation"]}).status_code == 403
        generic = fresh.post("/v1/actions", headers=headers, json={"type": CONNECT, "params": NFS, "idempotency_key": "generic-1",
                                                                  "expires_at": "2099-01-01T00:00:00Z"})
        assert generic.status_code in (403, 422)
    assert manager.changes("DELETE") == [] and len(manager.changes("PUT")) == 1


def test_loss_is_shown_and_never_replaced_by_a_local_folder(c, manager):
    connect(c, NFS)
    location = locations(c)[0]
    status = manager.mounts[location["id"]]
    status.update(state="failing", reason="unreachable")
    lost = locations(c)[0]
    assert lost["state"] == "lost" and "does not use a folder on the box" in lost["message"]
    status.update(state="mounted", reason="")
    assert locations(c)[0]["state"] == "connected"
    del manager.mounts[location["id"]]  # the box restarted: nothing is mounted
    gone = locations(c)[0]
    assert (gone["state"], gone["reason"]) == ("lost", "not_mounted")
    assert len(manager.changes("PUT")) == 1  # reading never mounts again


def test_a_mount_the_manager_cannot_name_is_unproven(c, manager):
    connect(c, NFS)
    location = locations(c)[0]
    manager.mounts[location["id"]] = {"id": location["id"], "state": "mounted"}  # after its restart: no protocol
    now = locations(c)[0]
    assert now["state"] == "unproven" and now["can_disconnect"] is True
    manager.mounts[location["id"]] = {"id": "net-someone-else", "state": "mounted", "protocol": "nfs", "access": "ro"}
    assert locations(c)[0]["state"] == "unknown"


def test_a_lost_receipt_is_uncertain_until_read_back(c, manager, monkeypatch):
    svc = c.app.state.network_locations
    real = svc.changer.call

    def lost_receipt(*a):
        real(*a)
        raise StorageTimeout("TimeoutError")

    monkeypatch.setattr(svc.changer, "call", lost_receipt)
    assert connect(c, NFS)["state"] == "outcome_unknown"
    assert locations(c)[0]["state"] == "connected"  # the box confirms this one-time id
    assert ask(c, NFS, "network-request-2").status_code == 409  # no second mount of the same share
    location = locations(c)[0]
    manager.stuck = True
    unsure = drop(c, location).json()
    assert unsure["state"] == "connected"  # still mounted, and said so
    monkeypatch.setattr(svc.changer, "call", real)
    manager.stuck = False
    assert drop(c, location).json()["state"] == "disconnected"


@pytest.mark.parametrize(("code", "reason", "state", "row"), [
    (409, "auth_failed", "failed", "failed"),
    (409, "test_failed", "outcome_unknown", "uncertain"),
    (500, "netmount", "outcome_unknown", "uncertain"),
])
def test_refusals_use_our_words_and_allow_a_new_try(c, manager, code, reason, state, row):
    manager.refuse = (code, reason)
    done = connect(c, SMB)
    assert done["state"] == state and "echo" not in json.dumps(done) and PASSWORD not in json.dumps(done)
    assert locations(c)[0]["state"] == row
    manager.refuse = None
    again = ask(c, SMB, "network-request-2")
    assert again.status_code == (202 if row == "failed" else 409)  # an uncertain one is disconnected first


def test_disconnect_names_one_exact_generation(c, manager):
    connect(c, NFS)
    old = locations(c)[0]
    assert drop(c, old, "sha256:" + "0" * 64).status_code == 409
    assert manager.changes("DELETE") == []
    assert drop(c, old).json()["state"] == "disconnected"
    assert drop(c, old).json()["state"] == "disconnected"  # a repeat changes nothing
    assert len(manager.changes("DELETE")) == 1
    connect(c, NFS, "network-request-2")
    new = locations(c)
    assert len(new) == 1 and new[0]["id"] != old["id"] and new[0]["generation"] != old["generation"]
    assert drop(c, old).status_code == 404  # an old page can never disconnect the new connection
    assert new[0]["id"] in manager.mounts


def test_an_unusable_client_or_socket_is_said_and_refused(c, manager, monkeypatch):
    manager.unavailable["nfs"] = "nfs-common is not installed on this hub"
    view = c.get(BASE, headers=csrf(c)).json()
    assert {p["protocol"]: p["available"] for p in view["protocols"]} == {"smb": True, "nfs": False}
    assert ask(c, NFS).status_code == 409
    svc = c.app.state.network_locations
    monkeypatch.setattr(svc.client, "path", str(manager.sock) + ".gone")
    view = c.get(BASE, headers=csrf(c)).json()
    assert view["available"] is False and "does not answer" in view["message"]


def test_smb_needs_its_own_sealed_sign_in(c, manager):
    headers = {**csrf(c), "Idempotency-Key": "network-request-1"}
    assert c.post(BASE, headers=headers, json=SMB).status_code == 422
    plain = c.post(BASE, headers=headers, json={**SMB, "password": PASSWORD})
    assert plain.status_code == 422 and PASSWORD not in plain.text
    assert ask(c, SMB, user="guest").status_code == 422
    bad = ask(c, SMB, password=PASSWORD + "\ndomain=x")
    assert bad.status_code == 422 and PASSWORD not in bad.text
    assert repr(Credential(USER, PASSWORD)) == "Credential()"


@pytest.mark.parametrize("host", ["", "localhost", "a.localhost", "127.0.0.1", "0.0.0.0", "169.254.1.1", "224.0.0.1", "::1", "fd00::1",
                                  "2130706433", "0x7f.1", "nas/share", "nas:445", "user@nas", "-nas", "nas..test", "nas,vers=1", "nas test"])
def test_hosts_that_are_not_a_nas_are_refused(host):
    with pytest.raises(ApiError):
        normal_host(host)


@pytest.mark.parametrize(("protocol", "share"), [
    ("smb", ""), ("smb", "C$"), ("smb", "ADMIN$/x"), ("smb", "a/../b"), ("smb", "a//b"), ("smb", "a,vers=1"), ("smb", "\\\\nas\\a"),
    ("smb", "a\u202eb"), ("nfs", "/"), ("nfs", "export"), ("nfs", "/etc"), ("nfs", "/proc/x"), ("nfs", "/a/../etc"), ("nfs", "//etc"),
    ("nfs", "/a\nb"),
])
def test_shares_that_could_mean_something_else_are_refused(protocol, share):
    with pytest.raises(ApiError):
        normal_share(protocol, share)


def test_targets_are_normalized_once():
    assert normal_host(" NAS.Example.test. ") == "nas.example.test"
    assert normal_share("smb", "/Photos/2026/") == "Photos/2026"
    assert normal_share("nfs", "/export/photos/") == "/export/photos"


# ---- the independent review's findings (H7zmvT) --------------------------------------------------------------
NAMES = ("nas.example.test", "Family-Album-7", "192.0.2.10", "/export/fixture-vault")


def kept(settings) -> bytes:
    """Everything the gateway wrote: the database with its journal, the audit log and any staged file."""
    return b"".join(p.read_bytes() for p in Path(settings.audit_path).parent.rglob("*") if p.is_file())


@pytest.mark.parametrize("target", [SMB, NFS])
def test_names_never_reach_shared_views_events_or_the_audit_log(c, settings, manager, caplog, target):
    told: list[dict] = []
    for subject in ("action.>", "storage.>", "notification.>", "auth.>"):
        c.app.state.gateway.events.subscribe(subject, told.append)
    action = ask(c, target).json()
    assert look(c, action).status_code == 200
    for name in (*NAMES, USER, PASSWORD):
        assert name.encode() not in kept(settings), name  # before approval the target is in memory only
    assert approve(c, action).status_code == 200
    done = settled(c, action)
    location = locations(c)[0]
    assert drop(c, location).json()["state"] == "disconnected"

    adult = enrol(c, "adult", "ana")
    for headers, client in ((AGENT, None), (GUEST, None), (csrf(adult), adult), (csrf(c), c)):
        client = client or TestClient(c.app, client=LOCAL_PEER)
        one = client.get(f"/v1/actions/{action['id']}", headers=headers)
        every = client.get("/v1/actions", headers=headers)
        assert one.status_code == every.status_code == 200
        assert action["id"] in every.text
        for name in (*NAMES, USER, location["id"]):
            assert name not in one.text and name not in every.text, name
    audit = Path(settings.audit_path).read_text()
    shared = audit + json.dumps([told, done], default=str) + caplog.text
    for name in (*NAMES, USER, PASSWORD, location["id"]):
        assert name not in shared, name
    assert "storage.network.disconnected" in audit


def test_the_target_tag_cannot_be_guessed_from_the_names(c, manager):
    first = ask(c, NFS).json()
    assert c.post(f"/v1/actions/{first['id']}/deny", headers=csrf(c)).status_code == 200
    second = ask(c, NFS, "network-request-2").json()
    assert first["params"] != second["params"] and first["plan_sha256"] != second["plan_sha256"]


def test_only_the_owner_who_asked_reads_the_exact_target(c, manager):
    action = ask(c, SMB).json()
    adult = enrol(c, "adult", "ana")
    for headers, client in ((AGENT, None), (GUEST, None), (csrf(adult), adult)):
        client = client or TestClient(c.app, client=LOCAL_PEER)
        r = client.get(f"{BASE}/requests/{action['id']}", headers=headers)
        assert r.status_code == 403 and "nas.example.test" not in r.text
    svc = c.app.state.network_locations
    with pytest.raises(ApiError) as refused:
        svc.preview(Principal(id="another-owner", kind="person", role="owner"), action["id"])
    assert refused.value.status == 404


def test_approval_needs_the_exact_target_to_have_been_read(c, manager):
    action = ask(c, NFS).json()
    r = approve(c, action, read=False)
    assert r.status_code == 409 and "read the exact" in r.json()["message"]
    assert manager.changes("PUT") == []
    assert approve(c, action).status_code == 200


def test_a_target_changed_after_the_request_is_never_shown_or_connected(c, manager):
    action = ask(c, SMB).json()
    look(c, action)
    svc = c.app.state.network_locations
    tag = action["params"]["target"]
    svc._held[tag] = replace(svc._held[tag], host="other.example.test")
    assert look(c, action).status_code == 409
    assert approve(c, action).status_code == 409
    assert manager.changes("PUT") == []


@pytest.mark.parametrize("said", [False, None, "true"])
def test_no_sign_in_or_mount_without_proof_of_the_server(c, manager, said, monkeypatch):
    svc = c.app.state.network_locations
    opened = []
    real = type(svc.key).open_sealed

    def track_open(key, *args):
        opened.append(True)
        return real(key, *args)

    monkeypatch.setattr(type(svc.key), "open_sealed", track_open)
    before = c.get("/v1/actions", headers=csrf(c)).json()
    manager.identity = {"smb": said, "nfs": said} if said is not None else {}
    view = c.get(BASE, headers=csrf(c)).json()
    assert view["available"] is False
    assert all("cannot prove which machine answers" in p["message"] for p in view["protocols"])
    for target in (SMB, NFS):
        r = ask(c, target)
        assert r.status_code == 409 and "cannot prove which machine answers" in r.json()["message"]
    assert c.app.state.network_locations._held == {} and manager.changes("PUT") == []
    assert opened == []
    assert c.get("/v1/actions", headers=csrf(c)).json() == before


@pytest.mark.parametrize("changed", ["owner", "capability"])
@pytest.mark.parametrize("stage", ["preflight", "reservation"])
def test_connect_checks_current_authority_after_waiting(c, manager, monkeypatch, changed, stage):
    svc = c.app.state.network_locations
    action = ask(c, SMB).json()
    entered, resume = threading.Event(), threading.Event()
    called = svc._probe if stage == "preflight" else svc.repo.add

    def paused(*args):
        entered.set()
        if not resume.wait(5):
            raise RuntimeError("fixture was not released")
        return called(*args)

    if stage == "preflight":
        monkeypatch.setattr(svc, "_probe", paused)
    else:
        monkeypatch.setattr(svc.repo, "add", paused)
    try:
        assert approve(c, action).status_code == 200
        assert entered.wait(5)
        if changed == "owner":
            monkeypatch.setattr(svc, "_is_owner_now", lambda _: False)
        else:
            manager.identity["smb"] = False
    finally:
        resume.set()
    assert settled(c, action)["state"] == "failed"
    assert manager.changes("PUT") == []


def test_disconnect_with_an_unreadable_mount_table_stays_unknown(c, manager, monkeypatch):
    connect(c, NFS)
    location = locations(c)[0]
    svc = c.app.state.network_locations
    real = svc.client.call

    def unreadable(method, path, body=None):
        if path.endswith(location["id"]):
            return 200, {"id": location["id"], "state": "failing", "reason": "mount_state_unknown"}
        return real(method, path, body)

    monkeypatch.setattr(svc.client, "call", unreadable)
    result = drop(c, location).json()
    assert result["state"] == "unknown" and result["checked_at"] is None
    assert result["can_disconnect"]


def test_proof_of_the_server_is_asked_again_at_approval(c, manager):
    action = ask(c, SMB).json()
    manager.identity["smb"] = False
    assert approve(c, action).status_code == 409
    assert manager.changes("PUT") == []


def test_one_waiting_request_for_one_share(c, manager):
    first = ask(c, SMB).json()
    twin = ask(c, {**SMB, "share": "family-album-7/2026"}, "network-request-2")  # SMB names ignore case
    assert twin.status_code == 409 and twin.json()["reason"] == "already_waiting"
    assert "amily" not in twin.text
    assert c.post(f"/v1/actions/{first['id']}/deny", headers=csrf(c)).status_code == 200
    assert ask(c, SMB, "network-request-3").status_code == 202


def test_a_repeat_after_the_request_is_gone_says_so(c, manager):
    ask(c, SMB)
    c.app.state.network_locations._held.clear()  # what a gateway restart leaves
    again = ask(c, SMB)
    assert again.status_code == 409 and again.json()["reason"] == "request_over"


def test_expiry_forgets_the_target_and_the_sign_in(c, clock, manager):
    action = ask(c, SMB).json()
    clock.advance(3601)
    c.app.state.gateway.actions.sweep_expired()
    assert c.app.state.network_locations._held == {}
    with pytest.raises(ApiError) as gone:
        c.app.state.network_locations.preview(Principal(**action["requested_by"], role="owner"), action["id"])
    assert gone.value.status == 404 and manager.changes("PUT") == []


def test_a_gateway_restart_during_a_connect_is_settled_by_the_box(c, manager):
    connect(c, NFS)
    svc = c.app.state.network_locations
    location = locations(c)[0]
    assert svc.repo.move(location["id"], ("active",), "connecting")
    status = manager.mounts.pop(location["id"])
    assert locations(c)[0]["state"] == "uncertain"
    manager.mounts[location["id"]] = status
    assert locations(c)[0]["state"] == "connected"
    assert len(manager.changes("PUT")) == 1


def test_an_unreachable_service_is_never_reported_as_a_change(c, manager, monkeypatch):
    svc = c.app.state.network_locations
    real = svc.changer.call

    def nobody(*_):
        raise StorageUnavailable("ConnectionRefusedError")

    monkeypatch.setattr(svc.changer, "call", nobody)
    done = connect(c, NFS)
    assert done["state"] == "failed" and "Nothing was sent" in done["result"]["message"]
    monkeypatch.setattr(svc.changer, "call", real)
    connect(c, NFS, "network-request-2")
    location = locations(c)[0]
    monkeypatch.setattr(svc.changer, "call", nobody)
    r = drop(c, location)
    assert r.status_code == 409 and "Nothing was changed" in r.json()["message"]
    assert locations(c)[0]["state"] == "connected"


def test_a_slow_answer_is_not_known_rather_than_lost(c, manager, monkeypatch):
    connect(c, NFS)
    svc = c.app.state.network_locations
    real = svc.client.call

    def slow(method, path, body=None):
        if path != "/v1/netmounts":
            raise StorageTimeout("TimeoutError")
        return real(method, path, body)

    monkeypatch.setattr(svc.client, "call", slow)
    now = locations(c)[0]
    assert now["state"] == "unknown" and now["checked_at"] is None


@pytest.mark.parametrize("reason", ["box_blocked", "name_not_found", "client_missing"])
def test_a_fault_of_the_box_is_not_blamed_on_the_nas(c, manager, reason):
    manager.refuse = (409, reason)
    done = connect(c, NFS)
    assert done["state"] == "failed"
    message = done["result"]["message"]
    assert "box" in message and not message.startswith("The NAS")
    assert locations(c)[0]["reason"] == reason


@pytest.mark.parametrize(("said", "state", "reason"), [
    ("unreachable", "lost", "unreachable"), ("read_refused", "lost", "read_refused"), ("box_busy", "unknown", "box_busy"),
])
def test_a_failing_read_keeps_its_own_reason(c, manager, said, state, reason):
    connect(c, NFS)
    manager.mounts[locations(c)[0]["id"]].update(state="failing", reason=said)
    now = locations(c)[0]
    assert (now["state"], now["reason"]) == (state, reason)
