# SPDX-License-Identifier: Apache-2.0
"""F-42: an app-install approval binds what the owner approved, not the live ranking inputs.

The plan of an install names the machine the app runs on (placement, CORE-FABRIC-4). That machine is
picked by ranking live heartbeat numbers (free memory, a busy or stale report). Before the fix, a
heartbeat that arrived between the request and the approval could flip the ranking to another machine,
the fresh render hashed differently and the owner's approval was refused with 409 plan_changed although
nothing they approved had changed. Now the approval keeps the machine the requested plan named while
that machine can still run the app; another machine, image or version is still 409 plan_changed.
"""
from __future__ import annotations

import pytest

from conftest import OWNER, make_client
from onemind_core import placement
from test_appstore import CtxSpyExecutor, add_app, request
from test_cpufit import ingest

BIG = {"gpu": False, "minMemoryMb": 4096}  # a "heavy" app for a 16 GB hub (placement.HUB_HEAVY_FRACTION)


def node(client, node_id: str, *, free: int, total: int = 64000, **extra) -> None:
    role = "hub" if node_id == "hub1" else "node"
    hb = {"node_id": node_id, "role": role, "hostname": node_id, "mem_total_mb": total, "mem_available_mb": free}
    if role != "hub":
        hb["fabric"] = {"role": "worker", "leaf_link": "up"}
    ingest(client, **{**hb, **extra})


@pytest.fixture
def spy():
    return CtxSpyExecutor()


@pytest.fixture
def client(settings, clock, spy):
    add_app(settings, clock, "ollama", requires=BIG)
    with make_client(settings, clock, spy) as c:
        yield c


def _request(client, clock) -> tuple[str, str, dict]:
    r = request(client, clock, "app.install", {"app_id": "ollama"})
    assert r.status_code == 201, r.text
    body = r.json()
    return body["id"], body["plan_sha256"], body["plan"]


def _approve(client, aid: str, plan_sha256: str):
    return client.post(f"/v1/actions/{aid}/approve", json={"plan_sha256": plan_sha256}, headers=OWNER)


def _placed(spy) -> dict | None:
    return [ctx for t, ctx in spy.ctxs if t == "app.install"][0].placement


# ---- (1) load, warnings and heartbeat times move: the approval still goes through --------------------

def test_load_and_warning_changes_between_request_and_approval_keep_the_approval(client, clock, spy):
    node(client, "hub1", free=11000, total=16000)
    node(client, "wk1", free=60000)
    node(client, "wk2", free=50000)
    aid, sha, plan = _request(client, clock)
    assert plan["nodes"] == [{"node_id": "wk1", "pinned": True, "gpu": None}]
    # wk1 gets busy (memory_busy: a warning, not a block) and wk2 frees up: re-ranked now, wk2 would win
    node(client, "wk1", free=2000, observed_at="2026-11-11T22:05:00Z")
    node(client, "wk2", free=63000, observed_at="2026-11-11T22:05:00Z")
    assert client.get("/v1/apps/ollama/plan", headers=OWNER).json()["plan"]["nodes"][0]["node_id"] == "wk2"
    r = _approve(client, aid, sha)
    assert r.status_code == 200 and r.json()["state"] == "succeeded", r.text
    # and the executor pins the pods to the machine the owner approved, not the one ranked best now
    assert _placed(spy) == {"node_id": "wk1", "hostname": "wk1", "pin": True, "gpu": None}


def test_an_approved_hub_placement_is_kept_when_a_worker_becomes_the_better_fit(client, clock, spy):
    node(client, "hub1", free=11000, total=16000)  # hub_heavy warning on the hub
    node(client, "wk1", free=3000)                  # memory_busy warning on the worker: the hub wins the tie
    aid, sha, plan = _request(client, clock)
    assert plan["nodes"] == []  # the hub, unpinned: no placement in the plan
    node(client, "wk1", free=60000)  # the worker's load drops: it would now fit cleanly and win
    assert client.get("/v1/apps/ollama/plan", headers=OWNER).json()["plan"]["nodes"][0]["node_id"] == "wk1"
    r = _approve(client, aid, sha)
    assert r.status_code == 200 and r.json()["state"] == "succeeded", r.text
    assert _placed(spy) is None  # nothing pinned: it runs on the hub as approved


# ---- (2) the substance changes: still 409 plan_changed ---------------------------------------------

def test_the_approved_machine_can_no_longer_run_the_app_so_another_machine_is_refused(client, clock, spy):
    node(client, "hub1", free=11000, total=16000)
    node(client, "wk1", free=60000)
    node(client, "wk2", free=50000)
    aid, sha, _ = _request(client, clock)
    node(client, "wk1", free=60000, k3s={"present": False})  # wk1 left the cluster: blocking, wk2 is chosen
    r = _approve(client, aid, sha)
    assert r.status_code == 409 and r.json()["reason"] == "plan_changed", r.text
    assert client.get(f"/v1/actions/{aid}", headers=OWNER).json()["state"] == "awaiting_approval"
    assert spy.calls == []


def test_a_changed_pin_on_the_same_machine_is_refused(client, clock, spy):
    node(client, "hub1", free=11000, total=16000)
    node(client, "wk1", free=60000)
    aid, sha, _ = _request(client, clock)
    node(client, "wk1", free=60000, hostname="other-host")  # same id, the pods would be pinned elsewhere
    r = _approve(client, aid, sha)
    assert r.status_code == 409 and r.json()["reason"] == "plan_changed", r.text
    assert spy.calls == []


IMAGE = "ghcr.io/example/ollama@sha256:" + "a" * 64
OTHER_IMAGE = "ghcr.io/example/ollama@sha256:" + "b" * 64


def _deployment(image: str) -> str:
    return ("apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: ollama\nspec:\n  template:\n"
            f"    spec:\n      containers:\n        - name: ollama\n          image: {image}\n")


def test_a_changed_image_digest_is_refused_even_while_the_machine_stays(settings, clock, spy):
    d = add_app(settings, clock, "ollama", requires=BIG)
    (d / "manifests" / "kustomization.yaml").write_text("resources:\n  - deployment.yaml\n")
    (d / "manifests" / "deployment.yaml").write_text(_deployment(IMAGE))
    with make_client(settings, clock, spy) as c:
        node(c, "hub1", free=11000, total=16000)
        node(c, "wk1", free=60000)
        aid, sha, plan = _request(c, clock)
        assert IMAGE in plan["images"]
        node(c, "wk1", free=55000)  # load moves too; that alone would be fine
        (d / "manifests" / "deployment.yaml").write_text(_deployment(OTHER_IMAGE))
        r = _approve(c, aid, sha)
        assert r.status_code == 409 and r.json()["reason"] == "plan_changed", r.text
        assert spy.calls == []


# ---- the pure rule ------------------------------------------------------------------------------------

HUB = {"node_id": "hub1", "hostname": "hub1", "role": "hub", "status": "online", "arch": "amd64",
       "mem_total_mb": 16000, "mem_available_mb": 11000, "k3s": {"present": True, "ready": True}}
W1 = {**HUB, "node_id": "wk1", "hostname": "wk1", "role": "node", "mem_total_mb": 64000, "mem_available_mb": 2000}
W2 = {**W1, "node_id": "wk2", "hostname": "wk2", "mem_available_mb": 63000}
APP = {"metadata": {"id": "ollama", "name": "Ollama"}, "spec": {"archs": ["amd64"], "requires": BIG}}


def test_prefer_keeps_an_eligible_machine_and_never_a_blocked_one():
    assert placement.schedule(APP, [HUB, W1, W2])["node_id"] == "wk2"  # live ranking unchanged
    assert placement.schedule(APP, [HUB, W1, W2], prefer="wk1")["node_id"] == "wk1"
    assert placement.schedule(APP, [HUB, W1, W2], prefer=placement.HUB_CHOICE) is None  # hub, unpinned
    gone = {**W1, "k3s": {"present": False}}
    assert placement.schedule(APP, [HUB, gone, W2], prefer="wk1")["node_id"] == "wk2"
    assert placement.schedule(APP, [HUB, W1, W2], prefer="nope")["node_id"] == "wk2"
