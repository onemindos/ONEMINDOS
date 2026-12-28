# SPDX-License-Identifier: Apache-2.0
"""D-029 N7: the signed stop and revoke snapshot every machine keeps (fabric_policy.py).

Ported from #1210 onto main. internal/jobs/testdata/policy-vector.json is a snapshot signed here with
the test-only key of the job v2 vector; internal/jobs/policy_test.go verifies it byte for byte, and
internal/jobs/gate_test.go runs a machine's listener check against it (offline, stop, epoch).
internal/leaf/testdata/policy-stream.golden.json is ONEMIND_POLICY as made here; internal/leaf
policy_test.go loads it, with the accounts the gateway writes, into nats-server and reads one machine's
note over a real leaf link.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from conftest import OWNER, ScriptedExecutor
from onemind_core import fabric_policy as fp
from onemind_core.app import create_app

ROOT = Path(__file__).resolve().parents[2]
VECTOR = ROOT / "internal" / "jobs" / "testdata" / "policy-vector.json"
JOB_VECTOR = ROOT / "internal" / "backup" / "testdata" / "job-v2-vector.json"
STREAM_GOLDEN = ROOT / "internal" / "leaf" / "testdata" / "policy-stream.golden.json"
NOW = datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc)


def _key() -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(bytes.fromhex(json.loads(JOB_VECTOR.read_text())["seed_hex"]))


def _vector_env() -> dict:
    state = fp.PolicyState(motion_lockout=True, revoked_kids=("job-00000000deadbeef",), allowed_kinds=("host.check", "relay.set"))
    return fp.sign_snapshot(_key(), "nodea", 3, state, NOW)


def test_vector_for_the_go_verifier_is_current():
    assert json.loads(VECTOR.read_text()) == {
        "$comment": "SPDX-License-Identifier: Apache-2.0. TEST-ONLY: signed with the job v2 vector's test key "
                    "(seed bytes 1..32). core/tests/test_fabric_policy.py writes it; internal/jobs/policy_test.go verifies it.",
        "node_id": "nodea", "envelope": _vector_env()}


def test_snapshot_shape_and_refusals():
    env = _vector_env()
    assert env["schema"] == "onemind.policy/v1" and env["aud"] == "node:nodea" and env["epoch"] == 3
    assert env["stop"] == {"motion_lockout": True, "agents": False} and env["kid"].startswith("job-")
    assert env["allowed_kinds"] == ["host.check", "relay.set"] and env["issued_at"] == "2026-11-25T12:00:00Z"
    for bad in ({"node_id": "Bad.Id"}, {"epoch": 0}, {"epoch": True}):
        args = {"node_id": "nodea", "epoch": 1, **bad}
        with pytest.raises(ValueError):
            fp.sign_snapshot(_key(), args["node_id"], args["epoch"], fp.PolicyState(), NOW)
    assert fp.PolicyState().body()["allowed_kinds"] is None  # no list: every kind


def test_stream_golden():
    assert json.loads(STREAM_GOLDEN.read_text()) == fp.stream_json()
    cfg = fp.stream_config()
    assert cfg.max_msgs_per_subject == 1 and cfg.allow_direct and cfg.subjects == ["onemind.node.*.policy"]


def test_epoch_rises_only_when_the_answer_changes(tmp_path):
    store = fp.EpochStore(tmp_path / "policy-epoch.json")
    calm, stop = fp.PolicyState().digest(), fp.PolicyState(motion_lockout=True).digest()
    assert store.advance(calm) == 1 and store.advance(calm) == 1
    assert store.advance(stop) == 2 and store.advance(calm) == 3  # turning it off is a new answer too
    assert fp.EpochStore(tmp_path / "policy-epoch.json").read() == (3, calm)
    assert (tmp_path / "policy-epoch.json").stat().st_mode & 0o777 == 0o600


class FakeJS:
    def __init__(self):
        self.streams, self.sent = {}, []

    async def stream_info(self, name):
        from nats.js.errors import NotFoundError

        if name not in self.streams:
            raise NotFoundError()
        return SimpleNamespace(config=self.streams[name])

    async def add_stream(self, cfg):
        self.streams[cfg.name] = cfg

    async def update_stream(self, cfg):
        self.streams[cfg.name] = cfg

    async def publish(self, subject, data, headers=None):
        self.sent.append((subject, json.loads(data), headers))

    async def purge_stream(self, name, subject=None):
        self.purged = getattr(self, "purged", []) + [(name, subject)]
        return True


def test_publisher_republishes_every_machine_on_a_change(tmp_path):
    js, state = FakeJS(), {"s": fp.PolicyState()}
    pub = fp.PolicyPublisher(key=_key, store=fp.EpochStore(tmp_path / "e.json"), state=lambda: state["s"],
                             node_ids=lambda: ["nodea", "nodeb"], clock=lambda: NOW)
    nc = SimpleNamespace(jetstream=lambda: js)

    async def scenario():
        await pub.publish_on(nc, every=True)
        await pub.publish_on(nc)                       # nothing changed: nothing sent
        state["s"] = fp.PolicyState(agents_stopped=True)
        await pub.publish_on(nc)

    asyncio.run(scenario())
    assert "ONEMIND_POLICY" in js.streams
    assert [(s, e["epoch"], h["Nats-Msg-Id"]) for s, e, h in js.sent] == [
        ("onemind.node.nodea.policy", 1, "policy-nodea-1"), ("onemind.node.nodeb.policy", 1, "policy-nodeb-1"),
        ("onemind.node.nodea.policy", 2, "policy-nodea-2"), ("onemind.node.nodeb.policy", 2, "policy-nodeb-2")]
    assert js.sent[-1][1]["stop"] == {"motion_lockout": False, "agents": True}
    assert pub.published == {"nodea": 2, "nodeb": 2} and pub.epoch() == 2


# ------------------------------------------------------------------- #1210 review fixes
@pytest.mark.parametrize("body", ["{not json", '{"epoch": "7", "digest": "x"}', '{"epoch": 0, "digest": "x"}',
                                  '{"digest": "x"}', "[]"])
def test_a_corrupt_epoch_file_fails_loudly_and_is_never_reset(tmp_path, body):
    """#1210 review: a corrupt file used to read as epoch 1, so machines ignored every new note and
    refused every new job as stale_epoch, silently. Now it is an error everywhere, and nothing rewrites it."""
    path = tmp_path / "policy-epoch.json"
    path.write_text(body)
    store = fp.EpochStore(path)
    js = FakeJS()
    pub = fp.PolicyPublisher(key=_key, store=store, state=lambda: fp.PolicyState(motion_lockout=True),
                             node_ids=lambda: ["nodea"], clock=lambda: NOW)
    with pytest.raises(fp.EpochError):
        store.read()
    with pytest.raises(fp.EpochError):
        store.advance(fp.PolicyState().digest())
    with pytest.raises(fp.EpochError):
        pub.epoch()                                   # no job is signed with a guessed epoch
    asyncio.run(pub.publish_on(SimpleNamespace(jetstream=lambda: js), every=True))
    assert js.sent == [] and pub.error.startswith("EpochError")
    v = pub.view()
    assert v["epoch"] == 0 and v["error"].startswith("EpochError") and v["stop"]["motion_lockout"] is True
    assert path.read_text() == body                   # never reset behind the owner's back


def test_the_first_stop_on_a_fresh_box_is_epoch_2(tmp_path):
    """Jobs signed before any snapshot carry epoch 1 (backups/jobs.py POLICY_EPOCH): the very first stop
    must be a newer epoch, or those jobs would not be stale under it."""
    store = fp.EpochStore(tmp_path / "e.json")
    assert store.peek(fp.PolicyState(motion_lockout=True).digest()) == 2
    assert store.advance(fp.PolicyState(motion_lockout=True).digest()) == 2


def test_reading_the_policy_never_writes_the_epoch_file(tmp_path):
    """#1210 review: GET /v1/fabric/policy wrote the epoch file through epoch(). view() is read-only now
    and still shows the epoch a job signed now would carry."""
    path = tmp_path / "e.json"
    state = {"s": fp.PolicyState()}
    pub = fp.PolicyPublisher(key=_key, store=fp.EpochStore(path), state=lambda: state["s"],
                             node_ids=lambda: [], clock=lambda: NOW)
    assert pub.view()["epoch"] == 1 and not path.exists()
    state["s"] = fp.PolicyState(agents_stopped=True)
    assert pub.view()["epoch"] == 2 and not path.exists()
    assert pub.epoch() == 2 and path.exists()
    before = path.read_bytes()
    state["s"] = fp.PolicyState()
    assert pub.view()["epoch"] == 3 and path.read_bytes() == before
    assert pub.epoch() == 3


def test_a_stop_purges_queued_actuating_jobs_once_per_epoch(tmp_path):
    """#1210 review: a job queued before Stop must not wait in the queue for the note to win a race."""
    js, state = FakeJS(), {"s": fp.PolicyState()}
    pub = fp.PolicyPublisher(key=_key, store=fp.EpochStore(tmp_path / "e.json"), state=lambda: state["s"],
                             node_ids=lambda: ["nodea"], clock=lambda: NOW)
    nc = SimpleNamespace(jetstream=lambda: js)

    async def scenario():
        await pub.publish_on(nc, every=True)
        assert not getattr(js, "purged", [])           # no stop: nothing purged
        state["s"] = fp.PolicyState(motion_lockout=True)
        await pub.publish_on(nc)
        await pub.publish_on(nc)                      # same epoch: not purged again

    asyncio.run(scenario())
    assert js.purged == [("ONEMIND_JOBS", s) for s in fp.actuating_job_subjects()]
    assert "onemind.node.*.job.relay.>" in fp.actuating_job_subjects()
    assert "onemind.node.*.job.physical" in fp.actuating_job_subjects()


ACTUATE_GOLDEN = ROOT / "internal" / "leaf" / "testdata" / "actuating-job-subjects.golden.json"


def test_actuating_subjects_golden():
    """A stop purges ONEMIND_JOBS with exactly these filters (internal/jobs ActuatePrefixes is the same list)."""
    assert json.loads(ACTUATE_GOLDEN.read_text()) == fp.actuating_job_subjects()


def test_push_now_puts_the_notes_on_the_hub_before_it_returns(tmp_path):
    """#1210 review: the stop switch call waits until the hub holds the new note (from a worker thread,
    as a sync FastAPI route runs), instead of the next 5 s tick."""
    import threading

    from onemind_core.bus import NatsBus

    js, state = FakeJS(), {"s": fp.PolicyState()}
    pub = fp.PolicyPublisher(key=_key, store=fp.EpochStore(tmp_path / "e.json"), state=lambda: state["s"],
                             node_ids=lambda: ["nodea"], clock=lambda: NOW)
    loop = asyncio.new_event_loop()
    t = threading.Thread(target=loop.run_forever, daemon=True)
    t.start()
    try:
        bus = NatsBus.__new__(NatsBus)
        bus.nc, bus._loop = SimpleNamespace(is_connected=True, jetstream=lambda: js), loop
        state["s"] = fp.PolicyState(agents_stopped=True)
        assert pub.push_now(bus) is True
        assert [(s, e["epoch"], e["stop"]["agents"]) for s, e, _ in js.sent] == [("onemind.node.nodea.policy", 2, True)]
        assert pub.published == {"nodea": 2} and js.purged
        bus.nc = SimpleNamespace(is_connected=False)
        assert pub.push_now(bus) is False             # NATS down: the caller reports it, the loop retries
    finally:
        loop.call_soon_threadsafe(loop.stop)
        t.join(5)


def test_stop_switch_pushes_and_a_failed_push_is_audited(settings, clock):
    from dataclasses import replace

    with TestClient(create_app(replace(settings, nats_url="nats://127.0.0.1:1"), clock=clock,
                               executor=ScriptedExecutor())) as c:
        gw = c.app.state.gateway
        calls = []
        gw.policy.push_now = lambda bus, *a, **k: calls.append("push") or False
        assert c.put("/v1/physical/lockout", json={"locked": True}, headers=OWNER).status_code == 200
        assert c.put("/v1/agents/kill-switch", json={"on": True}, headers=OWNER).status_code == 200
        assert calls == ["push", "push"]
    events = [json.loads(line).get("event") for line in settings.audit_path.read_text().splitlines() if line.strip()]
    assert events.count("fabric.policy.push_failed") == 2


def test_route_lockout_raises_the_epoch_jobs_carry(settings, clock):
    with TestClient(create_app(settings, clock=clock, executor=ScriptedExecutor())) as c:
        r = c.get("/v1/fabric/policy", headers=OWNER)
        assert r.status_code == 200, r.text
        assert r.json()["schema"] == "onemind.policy/v1" and r.json()["stop"] == {"motion_lockout": False, "agents": False}
        first = r.json()["epoch"]
        assert c.put("/v1/physical/lockout", json={"locked": True}, headers=OWNER).status_code == 200
        r = c.get("/v1/fabric/policy", headers=OWNER)
        assert r.json()["stop"]["motion_lockout"] is True
        assert r.json()["epoch"] == first + 1 == c.app.state.gateway.policy.epoch()  # what a job signed now carries
        assert c.get("/v1/fabric/policy").status_code == 401


def test_an_owner_stop_of_physical_things_is_the_motion_lockout_in_the_note(settings, clock):
    """main's owner Stop (stop.py): Stop everything, or of physical things, counts as the motion lockout,
    and Stop of agents is the agents stop (AgentStop.on); each raises the epoch and pushes the notes."""
    from dataclasses import replace

    with TestClient(create_app(replace(settings, nats_url="nats://127.0.0.1:1"), clock=clock,
                               executor=ScriptedExecutor())) as c:
        app = c.app
        calls = []
        app.state.gateway.policy.push_now = lambda bus, *a, **k: calls.append("push") or True
        before = c.get("/v1/fabric/policy", headers=OWNER).json()["epoch"]
        app.state.stop.physical_held = lambda: True  # a live Stop of physical things
        r = c.get("/v1/fabric/policy", headers=OWNER).json()
        assert r["stop"]["motion_lockout"] is True and r["epoch"] == before + 1
        assert app.state.stop.listeners, "Stop must notify the policy publisher"
        app.state.stop._emit(SimpleNamespace(as_dict=lambda: {"kind": "user", "id": "owner", "role": "owner"}), {"id": "stop_1", "scope": {"kind": "everything", "id": "all"},
                                               "level": "stop", "targets": []}, "applied")
        assert calls == ["push"]


def test_machine_jobs_carry_the_live_epoch(settings, clock):
    """Every machine job signer asks the publisher (job_epoch); a corrupt epoch file signs nothing."""
    with TestClient(create_app(settings, clock=clock, executor=ScriptedExecutor())) as c:
        gw = c.app.state.gateway
        assert fp.job_epoch(gw) == gw.policy.epoch() == 1
        assert c.put("/v1/physical/lockout", json={"locked": True}, headers=OWNER).status_code == 200
        assert fp.job_epoch(gw) == 2
        gw.policy.store.path.write_text("{")
        with pytest.raises(fp.EpochError):
            fp.job_epoch(gw)
    assert fp.job_epoch(SimpleNamespace(policy=None)) == fp.POLICY_EPOCH


def test_each_node_account_imports_only_its_own_note():
    from onemind_core.natsconf import NodeAccount, policy_get_subject, policy_service, render_accounts

    a, b = NodeAccount("aaa111", NA_PUB_A), NodeAccount("bbb222", NA_PUB_B)
    text = render_accounts([a, b], jetstream_max_bytes=1 << 30)
    assert f'{{service: "{policy_service("aaa111")}", accounts: ["NODE_aaa111"]}}' in text
    assert (f'{{service: {{account: "ONEMIND", subject: "{policy_service("aaa111")}"}}, '
            f'to: "{policy_get_subject("aaa111")}"}}') in text
    assert f'{{service: "{policy_service("aaa111")}", accounts: ["NODE_bbb222"]}}' not in text
    assert "policy" not in render_accounts([a, b])  # no JetStream on the hub: no snapshot service


NA_PUB_A = "UBBUEVU3RVFLTSYWTDDLUC2TLY3YDZKKYWVTUOW4UFVUY6BICGH55O2Y"  # public keys only (internal/leaf goldens)
NA_PUB_B = "UC3WGTQV7ERIG2GOPKU7CXZ6B6DPY4S2DC4ZIUZ4XVZENDHGM3RRMZF3"


def test_physical_held_counts_stop_everything_and_a_running_physical_stop():
    from datetime import timedelta

    from onemind_core.stop import StopService

    svc = StopService.__new__(StopService)
    svc.gw = SimpleNamespace(clock=lambda: NOW)

    def row(kind, ident, minutes, targets=()):
        return SimpleNamespace(request={"scope": {"kind": kind, "id": ident}}, targets=list(targets),
                               expires_at=None if minutes is None else NOW + timedelta(minutes=minutes))

    # A Stop of one app is saved as a Stop of all apps, with the app itself in a private marker.
    # This app has the id "physical", which must not be taken for the physical things.
    saved, marker = StopService._stored_request({"scope": {"kind": "app", "id": "physical"}})
    one_app = row(saved["scope"]["kind"], saved["scope"]["id"], 15, marker)
    assert svc._effective_scope(one_app) == {"kind": "app", "id": "physical"}

    for rows, held in (([], False), ([row("category", "agents", None)], False), ([one_app], False),
                       ([row("category", "physical", 15)], True), ([row("category", "physical", -1)], False),
                       ([row("everything", "all", -1)], True)):
        svc.live = lambda rows=rows: rows
        assert svc.physical_held() is held, rows
