# SPDX-License-Identifier: Apache-2.0

import asyncio
import json
import shutil
import signal
import socket
import subprocess
import time
from dataclasses import replace
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from nats.errors import Error as NatsError

from conftest import ADULT, AGENT, OWNER, action_body, make_client
from onemind_core.app import create_app
from onemind_core.auth import Principal
from onemind_core.backups.kube import Kube
from onemind_core.bus import SeedClient
from onemind_core.machines.store import MachineRow
from onemind_core.natsconf import new_user_key
from onemind_core.netconf import FabricSettings
from onemind_core.stop import StopRow
from onemind_core.stop_apps import AppStop
from onemind_core.stop_machines import MachineStop
from stop_rollback_support import older_view
from test_agents_nats import PUB_A, PUB_B, accounts, hs, kube, nc, net_settings  # noqa: F401
from test_identity import LOCAL_PEER, csrf, id_settings, setup_owner
from test_physical_actions import _file, pump  # noqa: F401


PATH = "/v1/stop"


def apply(c, kind, id=None, level="pause", duration="until_resumed", key="stop-click", headers=OWNER):
    scope = {"kind": kind} if id is None else {"kind": kind, "id": id}
    return c.post(PATH, headers={**headers, "Idempotency-Key": key},
                  json={"scope": scope, "level": level, "duration": duration})


def resume(c, id, headers=OWNER):
    return c.delete(f"{PATH}/{id}", headers={**headers, "Idempotency-Key": "resume-click"})


def test_agent_scope_applies_and_expires_without_affecting_the_owner(client, clock):
    for headers in (ADULT, AGENT):
        assert apply(client, "everything", headers=headers).status_code == 403
    assert client.get(PATH, headers=OWNER).json() == []
    r = apply(client, "started_by", "hermes", duration="15m")
    assert r.status_code == 200, r.text
    result = r.json()
    assert result["active"] and {item["status"] for item in result["targets"]} == {"confirmed", "unconfirmed"}
    assert apply(client, "started_by", "hermes", duration="15m").json()["id"] == result["id"]
    assert apply(client, "everything").status_code == 409
    assert client.get("/v1/apps", headers=AGENT).json()["reason"] == "agents_stopped"
    assert client.get("/v1/apps", headers=OWNER).status_code == 200
    clock.advance(901)
    assert client.get("/v1/apps", headers=AGENT).status_code == 200
    assert client.get(PATH, headers=OWNER).json()[0]["active"] is False


def test_stop_everything_keeps_agents_held_through_restart_and_expiry(settings, clock):
    with make_client(settings, clock) as c:
        r = apply(c, "everything", duration="15m")
        assert r.status_code == 200, r.text
        stop_id = r.json()["id"]
    clock.advance(901)
    with make_client(settings, clock) as c:
        assert c.get("/v1/apps", headers=AGENT).json()["reason"] == "agents_stopped"
        assert resume(c, stop_id, AGENT).status_code == 403
        assert resume(c, stop_id).json()["active"] is False
        assert c.get("/v1/apps", headers=AGENT).status_code == 200
    events = [json.loads(line) for line in settings.audit_path.read_text().splitlines()]
    assert [e["data"]["payload"]["phase"] for e in events if e["event"] == "system.stop"] == ["applied", "resumed"]


def test_freeze_cancels_awaiting_actions_and_pause_only_holds_them(client, clock):
    request = client.post("/v1/actions", headers=OWNER, json=action_body(clock)).json()
    pause = apply(client, "category", "actions").json()
    assert pause["targets"][0]["id"] == request["id"] and pause["targets"][0]["status"] == "confirmed"
    aid = request["id"]
    assert client.post(f"/v1/actions/{aid}/approve", headers=OWNER).json()["reason"] == "stop_active"
    resume(client, pause["id"])
    freeze = apply(client, "category", "actions", key="freeze", level="freeze").json()
    assert freeze["targets"][0]["detail"] == "Action state is cancelled"
    resume(client, freeze["id"])
    assert client.get(f"/v1/actions/{aid}", headers=OWNER).json()["state"] == "cancelled"


def test_physical_actions_get_no_authority_from_safe_state_expiry_or_resume(client, clock, pump):  # noqa: F811
    action, _ = _file(client, clock)
    r = apply(client, "category", "physical", level="safe_state", duration="15m")
    assert r.status_code == 200, r.text
    assert any(t["kind"] == "physical" and t["status"] == "unconfirmed" for t in r.json()["targets"])
    assert pump.runs == []
    clock.advance(901)
    assert resume(client, r.json()["id"]).status_code == 200
    aid = action["id"]
    assert client.get(f"/v1/actions/{aid}", headers=OWNER).json()["state"] == "cancelled"
    fresh, _ = _file(client, clock, key="fresh")
    assert client.post(f"/v1/actions/{fresh['id']}/approve", headers=OWNER).status_code == 401
    assert pump.runs == []


def test_token_stop_revokes_a_managed_agent_token_and_cannot_be_resumed_without_proof(settings, clock, executor):
    with TestClient(create_app(id_settings(settings), clock=clock, executor=executor), client=LOCAL_PEER) as c:
        setup_owner(c)
        token = c.post("/v1/tokens", headers=csrf(c), json={"name": "agent", "principal": {"kind": "agent", "id": "agent:fixture"}}).json()
        auth = {"Authorization": f"Bearer {token['one_time']['token']}"}
        assert c.get("/v1/apps", headers=auth).status_code == 200
        r = apply(c, "category", "tokens", level="freeze", headers=csrf(c))
        assert r.status_code == 200, r.text
        assert any(t["id"] == token["id"] and t["status"] == "confirmed" for t in r.json()["targets"])
        assert c.get("/v1/apps", headers=auth).status_code == 401
        assert resume(c, r.json()["id"], csrf(c)).status_code == 401
        assert c.get("/v1/apps").status_code == 200


def test_app_stop_verifies_replicas_and_leaves_recovery_to_the_owner(client, clock):
    class KubeFixture:
        desired = 2
        patches: list[int] = []

        def get_json(self, kind, *_):
            obj = {"kind": "Deployment", "metadata": {"name": "server", "uid": "uid1", "resourceVersion": "1"},
                   "spec": {"replicas": self.desired}}
            if kind == "deployment,statefulset":
                return {"items": [obj]}
            if kind == "cronjobs,horizontalpodautoscalers":
                return {"items": []}
            return obj

        def run(self, argv):
            assert argv[:4] == ["patch", "deployment", "server", "-n"]
            self.desired = json.loads(argv[-1])["spec"]["replicas"]
            self.patches.append(self.desired)

        def wait_no_pods(self, namespace, deadline):
            assert namespace == "app-whoami" and deadline > 0 and self.desired == 0

    kube = KubeFixture()
    client.app.state.stop.apps = AppStop(kube)
    client.app.state.gateway.repo.set_app_state("whoami", "installed", clock.now)
    result = apply(client, "category", "apps", level="freeze", duration="15m").json()
    assert result["targets"][0]["status"] == "confirmed" and kube.patches == [0]
    clock.advance(901)
    assert client.get(PATH, headers=OWNER).json()[0]["active"] and kube.patches == [0]
    assert resume(client, result["id"]).json()["active"] is False
    assert kube.patches == [0, 2]


@pytest.fixture
def machine_vmi(client, clock):
    class VirtualMachineInstance:
        uid = "the-live-instance"
        devices: dict
        condition: dict | None = None
        replace_during_pause = False

        def __init__(self):
            self.devices = {}
            self.requests = []

        def run(self, argv, input, **_):
            command = argv[1:]
            if command[0] == "get":
                assert command == ["get", "virtualmachineinstances.kubevirt.io", "guest", "-n", "machines",
                                   "--ignore-not-found", "-o", "json"]
                vmi = {"metadata": {"uid": self.uid, "labels": {"onemind.io/machine": "guest"}},
                       "spec": {"domain": {"devices": self.devices}},
                       "status": {"phase": "Running", "conditions": [self.condition] if self.condition else []}}
                return subprocess.CompletedProcess(argv, 0, json.dumps(vmi))
            path = "/apis/subresources.kubevirt.io/v1/namespaces/machines/virtualmachineinstances/guest/"
            op = command[2].removeprefix(path)
            assert command == ["replace", "--raw", path + op, "-f", "-"]
            assert input == "{}" and op in {"pause", "unpause"}
            self.requests.append(op)
            if self.replace_during_pause:
                self.uid = "replacement-instance"
            self.condition = {"type": "Paused", "status": "True", "reason": "PausedByUser",
                              "lastTransitionTime": "2026-01-01T00:00:00Z"} if op == "pause" else None
            return subprocess.CompletedProcess(argv, 0, "")

    vmi = VirtualMachineInstance()
    state = client.app.state
    state.stop.machines = MachineStop(Kube(runner=vmi.run))
    state.machines.repo.add(MachineRow(name="guest", node_id="local-node", ram_mb=1024, cpus=1, disk_gb=10,
                                       state="running", created_at=clock.now, updated_at=clock.now))
    return vmi


def test_machine_stop_verifies_pause_and_overlapping_holds_leave_recovery_to_owner(client, clock, machine_vmi):
    first = apply(client, "category", "machines", duration="15m").json()
    assert first["targets"] == [{"kind": "machine", "id": "guest", "status": "confirmed",
                                  "detail": "KubeVirt reports the live instance paused"}]
    second = apply(client, "category", "machines", duration="1h", key="another-stop").json()
    assert any(t["kind"] == "machine" and t["status"] == "confirmed" for t in second["targets"])
    clock.advance(901)
    assert resume(client, first["id"], ADULT).status_code == 403
    assert resume(client, first["id"]).status_code == 200
    assert machine_vmi.requests == ["pause"]
    clock.advance(3601)
    assert next(s for s in client.get(PATH, headers=OWNER).json() if s["id"] == second["id"])["active"]
    assert resume(client, second["id"]).json()["active"] is False
    assert machine_vmi.requests == ["pause", "unpause"]


@pytest.fixture
def scoped_apps(client, clock):
    class AppAdapter:
        def __init__(self):
            self.replicas = {"whoami": 2, "uptime-kuma": 1}
            self.requests = []

        def freeze(self, name, checkpoint):
            replicas = self.replicas[name]
            if replicas:
                checkpoint([{"app": name, "uid": name, "kind": "deployment", "name": "service", "replicas": replicas}])
            self.replicas[name] = 0
            self.requests.append(("freeze", name))
            return True, "Synthetic adapter confirmed zero replicas"

        def resume(self, plan):
            self.replicas[plan["app"]] = plan["replicas"]
            self.requests.append(("resume", plan["app"]))
            return True

    state = client.app.state
    adapter = state.stop.apps = AppAdapter()
    for name in adapter.replicas:
        state.gateway.repo.set_app_state(name, "installed", clock.now)
    return adapter


def assert_old_scoped_row(client, clock, stop_id, kind, name, category, label, *, active):
    with client.app.state.gateway.db.session() as session:
        row = session.get(StopRow, stop_id)
        old = older_view(row, clock())
        assert row.targets[0] == {
            "kind": "scope", "id": f"other {label}", "status": "unconfirmed",
            "detail": f"Only {name} was stopped. Other {label} keep running.",
            "exact": {"kind": kind, "id": name},
        }
    assert old.scope.model_dump() == {"kind": "category", "id": category}
    assert old.active is active
    assert old.targets[0].id == f"other {label}" and old.targets[0].status == "unconfirmed"
    assert "exact" not in old.targets[0].model_dump()
    sibling = SimpleNamespace(type="app.restart" if kind == "app" else "machine.start",
                              params={"app_id": "sibling"} if kind == "app" else {"name": "sibling"})
    stop = client.app.state.stop
    assert stop._action_matches(old.scope.model_dump(), sibling)
    assert not stop._action_matches({"kind": kind, "id": name}, sibling)
    return old


def test_stop_one_app_transfers_only_its_recovery_from_a_broader_hold(client, clock, scoped_apps):
    adapter = scoped_apps
    assert apply(client, "app", "whoami", headers=ADULT).status_code == 403
    assert apply(client, "app", "../whoami").status_code == 422
    assert apply(client, "app", "not-an-app").status_code == 404
    assert adapter.requests == []

    pending = client.post("/v1/actions", headers=OWNER, json=action_body(clock, app_id="whoami", type_="app.restart"))
    assert pending.status_code == 201, pending.text
    scoped = apply(client, "app", "whoami", key="one-app")
    assert scoped.status_code == 200, scoped.text
    stop_id = scoped.json()["id"]
    assert scoped.json()["scope"] == {"kind": "app", "id": "whoami"}
    old = assert_old_scoped_row(client, clock, stop_id, "app", "whoami", "apps", "apps", active=True)
    assert len(old.targets) == len(scoped.json()["targets"]) + 1
    assert adapter.requests == [("freeze", "whoami")]
    assert adapter.replicas == {"whoami": 0, "uptime-kuma": 1}
    denied = client.post(f"/v1/actions/{pending.json()['id']}/approve", headers=OWNER)
    assert denied.json()["reason"] == "stop_active"
    assert apply(client, "app", "whoami", key="one-app").json() == scoped.json()
    assert apply(client, "category", "apps", key="one-app").status_code == 409
    assert adapter.requests == [("freeze", "whoami")]

    broad = apply(client, "category", "apps", key="all-apps")
    assert broad.status_code == 200, broad.text
    assert adapter.replicas == {"whoami": 0, "uptime-kuma": 0}
    assert resume(client, scoped.json()["id"]).status_code == 200
    assert_old_scoped_row(client, clock, stop_id, "app", "whoami", "apps", "apps", active=False)
    assert adapter.replicas == {"whoami": 0, "uptime-kuma": 0}

    still_one = apply(client, "app", "whoami", key="one-app-again")
    assert still_one.status_code == 200
    assert resume(client, broad.json()["id"]).status_code == 200
    assert adapter.replicas == {"whoami": 0, "uptime-kuma": 1}
    assert resume(client, still_one.json()["id"]).status_code == 200
    assert adapter.replicas == {"whoami": 2, "uptime-kuma": 1}
    events = [json.loads(line) for line in client.app.state.gateway.settings.audit_path.read_text().splitlines()]
    scoped_events = [event["data"]["payload"] for event in events if event["event"] == "system.stop"
                     and event["data"]["payload"]["stop_id"] == stop_id]
    assert [event["phase"] for event in scoped_events] == ["applied", "resumed"]
    assert all(event["scope"] == {"kind": "app", "id": "whoami"} for event in scoped_events)


def test_stop_one_vm_keeps_other_managed_machines_out_of_scope(client, clock, machine_vmi):
    service = client.app.state
    service.machines.repo.add(MachineRow(name="other-vm", node_id="local-node", ram_mb=1024, cpus=1, disk_gb=10,
                                        state="running", created_at=clock.now, updated_at=clock.now))
    assert apply(client, "machine", "unknown-vm").status_code == 404
    assert apply(client, "machine", "../guest").status_code == 422
    assert apply(client, "machine", "guest", headers=AGENT).status_code == 403
    assert machine_vmi.requests == []

    stopped = apply(client, "machine", "guest")
    assert stopped.status_code == 200, stopped.text
    stop_id = stopped.json()["id"]
    assert stopped.json()["scope"] == {"kind": "machine", "id": "guest"}
    assert stopped.json()["targets"] == [{"kind": "machine", "id": "guest", "status": "confirmed",
                                          "detail": "KubeVirt reports the live instance paused"}]
    assert_old_scoped_row(client, clock, stop_id, "machine", "guest", "machines", "virtual machines", active=True)
    assert machine_vmi.requests == ["pause"]
    assert resume(client, stopped.json()["id"], ADULT).status_code == 403
    assert resume(client, stopped.json()["id"]).status_code == 200
    assert_old_scoped_row(client, clock, stop_id, "machine", "guest", "machines", "virtual machines", active=False)
    assert machine_vmi.requests == ["pause", "unpause"]


@pytest.mark.parametrize(("kind", "name", "category", "label"), [
    ("app", "whoami", "apps", "apps"), ("machine", "guest", "machines", "virtual machines"),
])
def test_scoped_stop_initial_write_is_readable_by_the_older_gateway(
    client, clock, scoped_apps, machine_vmi, monkeypatch, kind, name, category, label,
):
    def interrupted(*_):
        raise RuntimeError("synthetic interruption")

    stop = client.app.state.stop
    monkeypatch.setattr(stop, "_apply", interrupted)
    scope = {"kind": kind, "id": name}
    with pytest.raises(RuntimeError, match="synthetic interruption"):
        stop.activate(Principal("owner", "person", "owner"), None,
                      {"scope": scope, "level": "pause", "duration": "until_resumed"}, "interrupted")
    [entry] = client.get(PATH, headers=OWNER).json()
    old = assert_old_scoped_row(client, clock, entry["id"], kind, name, category, label, active=True)
    assert len(old.targets) == 1
    assert entry["scope"] == scope
    assert [target["status"] for target in entry["targets"]] == ["unconfirmed"]
    assert scoped_apps.requests == [] and machine_vmi.requests == []


@pytest.mark.parametrize(("level", "held"), [("pause", False), ("freeze", True)])
def test_everything_pause_leaves_scoped_recovery_to_resume_but_freeze_holds_it(client, scoped_apps, level, held):
    one = apply(client, "app", "whoami", key="named")
    broad = apply(client, "everything", level=level, key="whole")
    assert one.status_code == broad.status_code == 200
    assert resume(client, one.json()["id"]).status_code == 200
    assert scoped_apps.replicas["whoami"] == (0 if held else 2)
    assert resume(client, broad.json()["id"]).status_code == 200
    assert scoped_apps.replicas == {"whoami": 2, "uptime-kuma": 1}


def test_scoped_stop_switches_a_busy_app_off_and_reports_unconfirmed(client, scoped_apps, monkeypatch):
    repo = client.app.state.gateway.repo
    listing = repo.list
    busy = SimpleNamespace(id="synthetic-action", type="app.restart", params={"app_id": "whoami"}, state="dispatched",
                           requested_by={"kind": "person"})

    def list_with_busy(*args, **kwargs):
        found = listing(*args, **kwargs)
        return [*found, busy] if "dispatched" in (kwargs.get("states") or set()) else found

    monkeypatch.setattr(repo, "list", list_with_busy)
    result = apply(client, "app", "whoami")
    assert result.status_code == 200, result.text
    assert scoped_apps.replicas == {"whoami": 0, "uptime-kuma": 1}
    assert {"kind": "app", "id": "whoami", "status": "unconfirmed",
            "detail": "Switched off, but an app action is still running and can start it again."} in result.json()["targets"]


def test_node_stop_does_not_assume_the_machine_runs_on_its_ledger_node(client, machine_vmi):
    result = apply(client, "node", "local-node").json()
    assert any(t["kind"] == "machine" and t["status"] == "unconfirmed" for t in result["targets"])
    assert machine_vmi.requests == []


@pytest.mark.parametrize("devices", [
    {"hostDevices": [{"name": "usb0", "deviceName": "onemind.io/usb"}]},
    {"gpus": [{"name": "gpu0", "deviceName": "onemind.io/gpu"}]},
    {"clientPassthrough": {}},
])
def test_machine_stop_skips_instances_with_host_passthrough(client, machine_vmi, devices):
    machine_vmi.devices = devices
    result = apply(client, "category", "machines").json()
    assert result["targets"][0]["status"] == "unconfirmed"
    assert resume(client, result["id"]).status_code == 200
    assert machine_vmi.requests == []


def test_machine_stop_does_not_confirm_or_unpause_a_replacement_instance(client, machine_vmi):
    machine_vmi.replace_during_pause = True
    result = apply(client, "category", "machines").json()
    assert result["targets"][0]["status"] == "unconfirmed"
    assert resume(client, result["id"]).status_code == 200
    assert machine_vmi.requests == ["pause"]


def test_machine_stop_refuses_to_undo_an_unrelated_pause(client, machine_vmi):
    result = apply(client, "category", "machines").json()
    assert result["targets"][0]["status"] == "confirmed"
    machine_vmi.condition["reason"] = "PausedIOError"
    assert client.delete(f"{PATH}/{result['id']}", headers=OWNER).status_code == 422
    assert resume(client, result["id"]).status_code == 409
    assert client.get(PATH, headers=OWNER).json()[0]["active"]
    assert machine_vmi.requests == ["pause"]


def test_broker_write_without_live_readback_is_unconfirmed_and_persists(nc):  # noqa: F811
    for name, pub in (("aaa", PUB_A), ("bbb", PUB_B)):
        assert nc.put(f"/v1/agents/agent:{name}/nats-key", headers=OWNER, json={"nkey": pub}).status_code == 200
    nc.app.state.stop.monitor_url = "http://127.0.0.1:1"
    r = apply(nc, "everything")
    assert r.status_code == 200, r.text
    assert "AGENTS" not in accounts(nc) and PUB_A not in accounts(nc) and PUB_B not in accounts(nc)
    assert next(t for t in r.json()["targets"] if t["kind"] == "nats")["status"] == "unconfirmed"
    assert resume(nc, r.json()["id"]).status_code == 200
    assert PUB_A in accounts(nc) and PUB_B in accounts(nc)


@pytest.mark.skipif(shutil.which("nats-server") is None, reason="nats-server is needed for live broker readback")
def test_live_nats_removes_account_disconnects_agent_and_rejects_reconnect(nc, tmp_path, monkeypatch):  # noqa: F811
    seed, public = new_user_key()
    seed_file = tmp_path / "nats-agent.nk"
    seed_file.write_text(seed)
    gw = nc.app.state.gateway
    fabric = gw.actions.handlers["node.join"]
    strict_keys = tmp_path / "service-keys"
    strict_keys.mkdir()
    _, gateway_key = new_user_key()
    (strict_keys / "gateway.pub").write_text(gateway_key)
    fabric.d.fabric = replace(fabric.d.fabric, nats_service_keys=strict_keys)
    assert nc.put("/v1/agents/agent:aaa/nats-key", headers=OWNER, json={"nkey": public}).status_code == 200
    accounts_file = gw.settings.section(FabricSettings).nats_accounts_file
    with socket.socket() as bus_port_reservation, socket.socket() as monitor_port_reservation:
        for s in (bus_port_reservation, monitor_port_reservation):
            s.bind(("127.0.0.1", 0))
        bus_port = bus_port_reservation.getsockname()[1]
        monitor_port = monitor_port_reservation.getsockname()[1]
    config = tmp_path / "broker.conf"
    include = accounts_file.relative_to(tmp_path)
    config.write_text(f'listen: "127.0.0.1:{bus_port}"\nhttp: "127.0.0.1:{monitor_port}"\ninclude "{include}"\n')
    monitor_url = f"http://127.0.0.1:{monitor_port}"
    nc.app.state.stop.monitor_url = monitor_url
    broker = subprocess.Popen(["nats-server", "-c", str(config)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    original = fabric.write_accounts

    def reload_on_write():
        changed = original()
        if changed:
            broker.send_signal(signal.SIGHUP)  # what the image's path unit does
        return changed

    monkeypatch.setattr(fabric, "write_accounts", reload_on_write)

    async def verify():
        agent = SeedClient()
        closed = asyncio.Event()

        async def disconnected():
            closed.set()

        async def discard(_error):
            pass

        settings = dict(servers=[f"nats://127.0.0.1:{bus_port}"], nkeys_seed=str(seed_file),
                        allow_reconnect=False, connect_timeout=0.5, error_cb=discard)
        await agent.connect(**settings, closed_cb=disconnected)
        await agent.flush()
        assert agent.is_connected
        r = await asyncio.to_thread(apply, nc, "everything")
        assert r.status_code == 200, r.text
        nats_target = next(t for t in r.json()["targets"] if t["kind"] == "nats")
        assert nats_target["status"] == "confirmed", nats_target
        await asyncio.wait_for(closed.wait(), timeout=3)
        assert not agent.is_connected
        with pytest.raises(NatsError, match="Authorization Violation"):
            await SeedClient().connect(**settings)

    try:
        end = time.monotonic() + 5
        while True:
            try:
                httpx.get(f"{monitor_url}/varz", timeout=0.2, trust_env=False).raise_for_status()
                break
            except httpx.HTTPError:
                if time.monotonic() >= end or broker.poll() is not None:
                    pytest.fail("The isolated NATS broker did not start")
                time.sleep(0.05)
        asyncio.run(verify())
    finally:
        broker.terminate()
        broker.wait(timeout=5)
