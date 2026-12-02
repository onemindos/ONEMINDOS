# SPDX-License-Identifier: Apache-2.0
"""Market 3.0 task 12: desired state, the reconciler and the fabric mirror.

Done when: an approved install, update, configure and remove write (and delete) the desired-state row; killing a
pod or moving it by hand is reported as "Needs attention" and nothing is fixed; and the `apps` KV bucket holds
current state that a rejoining machine reads. NATS is a small in-memory stand-in with the real nats-py KV calls
we use; a real JetStream server is UNVERIFIED here (core integration tests need Docker).
"""
from __future__ import annotations

import asyncio
import json

import pytest

from conftest import OWNER, make_client, write_scan
from onemind_core import jetstream
from onemind_core.appstore.desired import assess, digests_of
from onemind_core.appstore.store import Desired
from test_appstore import add_app, run
from test_box_scan import REF_A, with_image
from test_monitoring import FakeKube, pod

DIGEST = REF_A.split("@", 1)[1]
OTHER = "sha256:" + "b" * 64
HUB = {"node_id": "hub1", "hostname": "hub1"}
PI = {"node_id": "pi5", "hostname": "Pi-Garage"}


def desired(**kw):
    base = dict(app_id="uptime-kuma", revision=1, version="1.0.0", digests=(REF_A,), target_node=None,
                settings_hash="x", approval_id="act", risk="write", updated_at=None)
    return Desired(**{**base, **kw})


def running(node="hub1", image_id=REF_A, ready=True):
    p = pod("web-0", ready=ready)
    p.setdefault("spec", {})["nodeName"] = node
    p["status"]["containerStatuses"] = [{"name": "web", "imageID": "docker.io/lib/web@" + image_id.split("@", 1)[1]}]
    return p


# ---- pure ------------------------------------------------------------------------------------------

def test_digests_come_from_pinned_refs_only():
    assert digests_of([REF_A, "docker.io/lib/web:latest", ""]) == {DIGEST}


def test_a_clean_app_has_no_drift():
    drift, seen = assess(desired(target_node="pi5"), [running("pi-garage")], [HUB, PI])
    assert drift == [] and seen["ready"] and seen["nodes"] == ["pi5"]


def test_each_kind_of_drift_is_named():
    assert assess(desired(), [], [HUB])[0][0]["kind"] == "missing"
    moved, _ = assess(desired(target_node="pi5"), [running("hub1")], [HUB, PI])
    assert [d["kind"] for d in moved] == ["wrong_node"] and moved[0]["observed"] == ["hub1"]
    swapped, _ = assess(desired(), [running(image_id="x@" + OTHER)], [HUB])
    assert [d["kind"] for d in swapped] == ["wrong_digest"] and swapped[0]["observed"] == [OTHER]


def test_a_box_pick_is_not_checked_for_the_machine():
    assert assess(desired(target_node=None), [running("anywhere")], [HUB, PI])[0] == []


# ---- through the gateway ---------------------------------------------------------------------------

@pytest.fixture
def box(settings, clock, executor):
    with_image(settings.apps_dir / "uptime-kuma")
    write_scan(settings.apps_dir / "uptime-kuma", clock.now)
    add_app(settings, clock, "other")
    kube = FakeKube()
    with make_client(settings, clock, executor) as c:
        c.app.state.monitoring.kube = kube
        yield c, kube


def installed(c, clock, **params):
    r = run(c, clock, "app.install", {"app_id": "uptime-kuma", **params})
    assert r.status_code == 200 and r.json()["state"] == "succeeded", r.text
    return r.json()


def test_install_update_configure_and_remove_keep_the_desired_row(box, clock):
    c, _ = box
    repo = c.app.state.appstore.repo
    assert repo.get_desired("uptime-kuma") is None
    a = installed(c, clock)
    d = repo.get_desired("uptime-kuma")
    assert (d.revision, d.version, d.digests, d.target_node, d.approval_id) == (1, "2.0.2", (REF_A,), None, a["id"])
    assert d.risk == a["risk"]
    assert run(c, clock, "app.update", {"app_id": "uptime-kuma"}).status_code == 200
    assert repo.get_desired("uptime-kuma").revision == 2
    assert run(c, clock, "app.remove", {"app_id": "uptime-kuma"}).status_code == 200
    assert repo.get_desired("uptime-kuma") is None
    assert "app.desired.changed" in c.app.state.appstore.gw.settings.audit_path.read_text()


def test_nothing_is_recorded_for_a_refused_or_unapproved_action(box, clock):
    c, _ = box
    r = c.post("/v1/actions", json={"type": "app.install", "params": {"app_id": "uptime-kuma"},
                                    "idempotency_key": "k9", "expires_at": "2099-01-01T00:00:00Z"}, headers=OWNER)
    assert r.status_code in (201, 422)
    assert c.app.state.appstore.repo.get_desired("uptime-kuma") is None


def tick(c):
    c.app.state.monitoring.tick()


def alerts(c):
    lines = c.app.state.appstore.gw.settings.audit_path.read_text().splitlines()
    return [e for e in (json.loads(l)["event"] for l in lines) if e in ("app.needs_attention", "app.attention_ended")]


def test_drift_is_reported_and_never_fixed(box, clock, executor):
    c, kube = box
    installed(c, clock)
    calls, row = list(executor.calls), c.app.state.appstore.repo.get_desired("uptime-kuma")
    kube.pods_by_ns["app-uptime-kuma"] = [running()]
    tick(c)
    assert alerts(c) == []
    kube.pods_by_ns["app-uptime-kuma"] = []  # the pod was killed by hand and nothing replaced it
    tick(c)
    tick(c)  # one alert, however many passes see it
    assert alerts(c) == ["app.needs_attention"]
    assert c.app.state.appstore.mirror.records()["uptime-kuma"]["state"] == "needs_attention"
    assert c.app.state.appstore.mirror.records()["uptime-kuma"]["drift"] == ["missing"]
    assert executor.calls == calls and c.app.state.appstore.repo.get_desired("uptime-kuma") == row  # reported only
    kube.pods_by_ns["app-uptime-kuma"] = [running()]
    tick(c)
    assert alerts(c) == ["app.needs_attention", "app.attention_ended"]
    assert c.app.state.appstore.mirror.records()["uptime-kuma"]["state"] == "running"


def test_an_unreadable_kubernetes_api_neither_opens_nor_closes_the_alert(box, clock):
    c, kube = box
    installed(c, clock)
    kube.pods_by_ns["app-uptime-kuma"] = None
    tick(c)
    assert alerts(c) == [] and c.app.state.appstore.mirror.records()["uptime-kuma"]["state"] == "unknown"


# ---- the fabric mirror -----------------------------------------------------------------------------

class Entry:
    def __init__(self, value):
        self.value = value


class FakeKV:
    def __init__(self):
        self.d: dict[str, bytes] = {}

    async def put(self, k, v):
        self.d[k] = v

    async def delete(self, k):
        self.d.pop(k, None)

    async def keys(self):
        from nats.js.errors import NoKeysError

        if not self.d:
            raise NoKeysError
        return list(self.d)

    async def get(self, k):
        return Entry(self.d[k])


class FakeNC:
    def __init__(self, kv):
        self.kv = kv

    def jetstream(self):
        return self

    async def key_value(self, bucket):
        assert bucket == "apps"
        return self.kv


def test_the_bucket_is_in_the_core_plan_inside_the_budget():
    p = jetstream.plan(jetstream.CAP_MIN_BYTES)
    b = next(b for b in p.buckets if b.bucket == "apps")
    assert b.stream_name == "KV_apps" and 0 < b.max_bytes <= jetstream.APPS_BUCKET_BYTES
    assert p.reserved_bytes <= p.budget_bytes
    assert jetstream.plan(jetstream.GIB).to_json()["buckets"][-1]["bucket"] == "apps"


def test_the_bucket_follows_changes_and_a_rejoining_reader_sees_current_state(box, clock):
    c, kube = box
    mirror = c.app.state.appstore.mirror
    kv = FakeKV()
    nc = FakeNC(kv)
    installed(c, clock)
    kube.pods_by_ns["app-uptime-kuma"] = [running()]
    tick(c)
    asyncio.run(mirror.sync(nc, full=True))
    [row] = asyncio.run(mirror.read(nc))
    assert row["app"] == "uptime-kuma" and row["state"] == "running" and row["version"] == "2.0.2"
    assert row["node"] == "hub1" and row["update_available"] is False and row["drift"] == []
    kube.pods_by_ns["app-uptime-kuma"] = []
    tick(c)
    asyncio.run(mirror.sync(nc))
    assert asyncio.run(mirror.read(nc))[0]["state"] == "needs_attention"
    # a new gateway process (or a reconnect) writes everything again and clears keys that are gone
    kv.d["ghost"] = b"{}"
    run(c, clock, "app.remove", {"app_id": "uptime-kuma"})
    asyncio.run(mirror.sync(nc, full=True))
    assert kv.d == {}


def test_the_route_reads_from_the_database_and_says_so_when_nats_is_down(box, clock):
    c, kube = box
    installed(c, clock)
    r = c.get("/v1/app-state", headers=OWNER)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "local" and body["reason"] == "NATS is not connected"
    assert [i["app"] for i in body["items"]] == ["uptime-kuma"] and body["items"][0]["state"] == "unknown"
    assert c.get("/v1/app-state").status_code == 401
