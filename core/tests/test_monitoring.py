# SPDX-License-Identifier: Apache-2.0
"""Monitoring (contract §12.15): node status and metrics, thresholds, app health, logs."""

from __future__ import annotations

import json
import subprocess
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from conftest import ADULT, AGENT, GUEST, OWNER, action_body, write_scan
from onemind_core.app import create_app
from onemind_core.ledger import iso
from onemind_core.monitoring import KubeReader, MonitoringService, MonitoringSettings
from onemind_core.monitoring.kube import parse_cpu, parse_mem
from onemind_core.monitoring.redact import redact_lines
from onemind_core.notify import NotifySettings


class FakeKube:
    def __init__(self):
        self.pods_by_ns: dict[str, list[dict] | None] = {}
        self.log_lines = ["started", "password=hunter2 user ok", "GET / 200"]
        self.usage: dict | None = None
        self.nodes: dict | None = None
        self.calls: list[tuple] = []

    def pods(self, ns):
        return self.pods_by_ns.get(ns, [])

    def events(self, ns, limit=10):
        return []

    def logs(self, ns, pod, container, tail, since_s):
        self.calls.append(("logs", ns, pod, tail, since_s))
        return self.log_lines[-tail:]

    @contextmanager
    def follow(self, ns, pod, container, tail, max_s, guard=None):
        self.calls.append(("follow", ns, pod, tail, max_s))
        yield iter(self.log_lines)

    def pod_metrics(self, ns):
        return self.usage

    def node_metrics(self):
        return self.nodes


def pod(name, component="web", ready=True, restarts=0, reason=None, waiting=None, start="2026-11-11T21:50:00Z",
        finished="2026-11-11T21:59:00Z"):
    cs = {"name": "main", "restartCount": restarts, "state": {"waiting": {"reason": waiting}} if waiting else {"running": {}}}
    if reason:
        cs["lastState"] = {"terminated": {"reason": reason, "finishedAt": finished}}
    return {
        "metadata": {"name": name, "labels": {"app.kubernetes.io/component": component}},
        "status": {"startTime": start, "conditions": [{"type": "Ready", "status": "True" if ready else "False"}],
                   "containerStatuses": [cs]},
    }


def hb(node_id="n1", **extra):
    doc = {
        "schema": "onemind.node.status/v1", "node_id": node_id, "hostname": "beelink", "role": "hub",
        "board": "x86_64-efi", "arch": "amd64", "cpus": 4, "mem_total_mb": 8000, "mem_available_mb": 6000,
        "disk_total_gb": 100.0, "disk_free_gb": 60.0, "observed_at": "2026-11-11T22:00:00Z",
    }
    doc.update(extra)
    return json.dumps(doc).encode()


@pytest.fixture
def mclient(settings, clock, executor, tmp_path):
    s = replace(settings, sections={"notify": NotifySettings(worker=False, dir=tmp_path / "keys"),
                                    "monitoring": MonitoringSettings(enabled=False)})
    with TestClient(create_app(s, clock=clock, executor=executor)) as c:
        c.app.state.monitoring.kube = FakeKube()
        yield c


def mon(c) -> MonitoringService:
    return c.app.state.monitoring


def beat(c, node_id="n1", **extra):
    assert c.app.state.registry.ingest(f"onemind.node.{node_id}.status", hb(node_id, **extra))


def alerts(c, headers=OWNER):
    return {a["dedupe_key"]: a for a in c.get("/v1/alerts", headers=headers, params={"state": "open"}).json()}


def minute(c, clock, **extra):
    beat(c, **extra)
    mon(c).tick()
    clock.advance(60)


# ---- nodes --------------------------------------------------------------------------------

def test_node_stale_offline_online(mclient, clock):
    beat(mclient)
    mon(mclient).tick()
    clock.advance(40)
    mon(mclient).tick()
    inbox = mclient.get("/v1/notifications", headers=OWNER).json()
    assert [n["title"] for n in inbox] == ["beelink is late"]
    clock.advance(90)
    mon(mclient).tick()
    mon(mclient).tick()
    assert alerts(mclient)["node:n1:offline"]["occurrences"] == 1
    beat(mclient)
    mon(mclient).tick()
    assert "node:n1:offline" not in alerts(mclient)


def test_metric_history_window_and_sources(mclient, clock):
    for i in range(5):
        minute(mclient, clock, metrics={"cpu_pct": 10.0 + i, "load1": 0.5, "temp_c": 50.0})
    r = mclient.get("/v1/nodes/n1/metrics", headers=GUEST, params={"window": "3m"})
    body = r.json()
    assert body["source"] == "heartbeat" and [s["cpu_pct"] for s in body["samples"]] == [12.0, 13.0, 14.0]
    s = body["samples"][-1]
    assert s["mem_used_mb"] == 2000 and s["disk_free_gb"] == 60.0 and s["temp_c"] == 50.0
    assert len(mclient.get("/v1/nodes/n1/metrics", headers=GUEST).json()["samples"]) == 5
    assert mclient.get("/v1/nodes/n1/metrics", headers=GUEST, params={"window": "25h"}).status_code == 422
    assert mclient.get("/v1/nodes/nope/metrics", headers=GUEST).status_code == 404
    beat(mclient)  # two heartbeats within a minute keep one sample
    mon(mclient).tick()
    mon(mclient).tick()
    assert len(mclient.get("/v1/nodes/n1/metrics", headers=GUEST).json()["samples"]) == 6


def test_metrics_server_fills_cpu(mclient, clock):
    mon(mclient).kube.nodes = {"beelink": 2000.0}
    minute(mclient, clock)
    body = mclient.get("/v1/nodes/n1/metrics", headers=OWNER).json()
    assert body["source"] == "metrics-server" and body["samples"][0]["cpu_pct"] == 50.0


def test_disk_threshold_with_hysteresis(mclient, clock):
    minute(mclient, clock, disk_free_gb=5.0)
    a = alerts(mclient)["node:n1:disk"]
    assert a["type"] == "disk.low" and a["topic"] == "storage" and "5.0% free" in a["body"]
    minute(mclient, clock, disk_free_gb=11.0)   # within 2 points: still low
    assert "node:n1:disk" in alerts(mclient)
    minute(mclient, clock, disk_free_gb=40.0)
    assert "node:n1:disk" not in alerts(mclient)


def images(used, warn=70.0, budget=80.0, **extra):
    return {"count": 12, "bytes": 9e9, "superseded_bytes": 0, "disk_used_pct": used, "budget_pct": budget,
            "warn_pct": warn, "last_cleanup_at": "2026-11-11T21:00:00Z", "last_result": "succeeded",
            "last_removed": 3, "last_freed_bytes": 2e9, **extra}


def test_disk_budget_warns_before_it_fills(mclient, clock):
    """NMD-08 (#133): the image cleaner's heartbeat object opens a warning at warn_pct, before the budget."""
    minute(mclient, clock, images=images(65.0))
    assert "node:n1:disk_budget" not in alerts(mclient)
    minute(mclient, clock, images=images(71.5))
    a = alerts(mclient)["node:n1:disk_budget"]
    assert a["type"] == "disk.budget_near" and a["topic"] == "storage" and a["severity"] == "warning"
    assert "71.5% used" in a["body"] and "budget is 80.0%" in a["body"]
    minute(mclient, clock, images=images(69.0))   # within 2 points: still near
    assert "node:n1:disk_budget" in alerts(mclient)
    minute(mclient, clock, images=images(60.0))   # the cleanup freed space
    assert "node:n1:disk_budget" not in alerts(mclient)


@pytest.mark.parametrize("obj", [None, "x", images(0), images("90"), images(90.0, warn=0), images(95.0, warn=90, budget=80)])
def test_disk_budget_ignores_missing_or_bad_figures(mclient, clock, obj):
    extra = {} if obj is None else {"images": obj}
    minute(mclient, clock, **extra)
    assert "node:n1:disk_budget" not in alerts(mclient)


def test_storage_object_wins_over_root_disk(mclient, clock):
    minute(mclient, clock, storage={"state": "protected", "mount": "/data", "used_bytes": 95e9, "free_bytes": 5e9})
    assert "node:n1:disk" in alerts(mclient)
    assert mclient.get("/v1/monitoring/summary", headers=GUEST).json()["storage"] == [{"node_id": "n1", "state": "protected"}]


def test_temperature_escalates_then_clears(mclient, clock):
    minute(mclient, clock, metrics={"temp_c": 88.0})
    assert alerts(mclient)["node:n1:temperature"]["severity"] == "warning"
    minute(mclient, clock, metrics={"temp_c": 97.0})
    assert alerts(mclient)["node:n1:temperature"]["severity"] == "critical"
    minute(mclient, clock, metrics={"temp_c": 60.0})
    assert "node:n1:temperature" not in alerts(mclient)


def test_hardware_readings_and_alerts_follow_each_nodes_heartbeat(mclient, clock):
    hardware = {"temp_c": 55, "fan_rpm": 1098, "edac_corrected": 1, "edac_uncorrected": 5}
    minute(mclient, clock, metrics={**hardware, "ups_on_battery": True})
    beat(mclient, "n2", metrics={"fan_rpm": 0, "edac_corrected": 0})
    mon(mclient).tick()

    sample = mclient.get("/v1/nodes/n1/metrics", headers=OWNER).json()["samples"][0]
    assert (sample["temp_c"], sample["fan_rpm"], sample["edac_corrected"], sample["edac_uncorrected"]) == (55, 1098, 1, 5)
    usage = {row["node_id"]: row for row in mclient.get("/v1/usage", headers=OWNER).json()["nodes"]}
    assert usage["n1"]["on_battery"] is True and usage["n1"]["fan_rpm"] == 1098
    assert usage["n2"]["on_battery"] is None and usage["n2"]["fan_rpm"] == 0
    assert 'onemind_node_fan_rpm{node="n1"} 1098' in mclient.get("/v1/metrics", headers=OWNER).text
    active = alerts(mclient)
    assert active["node:n1:edac:corrected"]["severity"] == "warning"
    assert active["node:n1:edac:uncorrected"]["severity"] == "critical"
    assert active["node:n1:on_battery"]["type"] == "power.on_battery"

    minute(mclient, clock, metrics={"edac_corrected": True, "edac_uncorrected": -1, "ups_on_battery": "unknown"})
    assert alerts(mclient).keys() == active.keys()
    minute(mclient, clock, metrics={"edac_corrected": 0, "edac_uncorrected": 0, "ups_on_battery": False})
    assert not active.keys() & alerts(mclient).keys()


def test_rasdaemon_counts_reach_usage_history_and_alerts(mclient, clock):
    minute(mclient, clock, metrics={"ras_pcie_errors": 2, "ras_machine_checks": 1})
    row = mclient.get("/v1/usage", headers=OWNER).json()["nodes"][0]
    assert (row["ras_pcie_errors"], row["ras_machine_checks"]) == (2, 1)
    sample = mclient.get("/v1/nodes/n1/metrics", headers=OWNER).json()["samples"][0]
    assert (sample["ras_pcie_errors"], sample["ras_machine_checks"]) == (2, 1)
    exposed = mclient.get("/v1/metrics", headers=OWNER).text
    assert 'onemind_node_ras_pcie_errors{node="n1"} 2' in exposed
    assert 'onemind_node_ras_machine_checks{node="n1"} 1' in exposed
    pcie, mce = "node:n1:ras:pcie_errors", "node:n1:ras:machine_checks"
    assert alerts(mclient)[pcie]["type"] == "hardware.pcie_errors"
    assert alerts(mclient)[mce]["type"] == "hardware.machine_checks"
    minute(mclient, clock, metrics={"ras_pcie_errors": 4097, "ras_machine_checks": True})
    assert {pcie, mce} <= alerts(mclient).keys()
    minute(mclient, clock, metrics={"ras_pcie_errors": 0, "ras_machine_checks": 0})
    assert not {pcie, mce} & alerts(mclient).keys()


def test_cpu_must_be_sustained_and_memory_three_samples(mclient, clock):
    for _ in range(4):
        minute(mclient, clock, metrics={"cpu_pct": 99.0}, mem_available_mb=400)
    assert "node:n1:cpu" not in alerts(mclient)
    assert alerts(mclient)["node:n1:memory"]["type"] == "memory.high"
    minute(mclient, clock, metrics={"cpu_pct": 99.0})
    assert alerts(mclient)["node:n1:cpu"]["type"] == "cpu.high"
    minute(mclient, clock, metrics={"cpu_pct": 20.0})
    assert {"node:n1:cpu", "node:n1:memory"}.isdisjoint(alerts(mclient))


def test_heartbeat_update_and_backup_objects(mclient, clock):
    upd = {"channel": "security", "current_version": "1", "available_version": None, "state": "idle"}
    minute(mclient, clock, update=upd, backup={"running": False, "last_result": "failed"})
    assert alerts(mclient)["backup:node-n1"]["fix"] == {"type": "backup.run", "params": {"scope": "box"}}
    minute(mclient, clock, update={**upd, "available_version": "2"}, backup={"last_result": "succeeded"})
    a = alerts(mclient)
    assert a["os:n1:available"]["title"] == "Update 2 available for beelink" and "backup:node-n1" not in a
    minute(mclient, clock, update={**upd, "current_version": "2", "state": "committed"})
    assert "os:n1:available" not in alerts(mclient)
    minute(mclient, clock, update={**upd, "state": "rolled_back", "last_result": "health gate failed"})
    assert alerts(mclient)["os:n1:rollback"]["body"] == "health gate failed"


def test_state_survives_restart_through_open_alerts(mclient, clock):
    minute(mclient, clock, disk_free_gb=5.0)
    gw = mclient.app.state.gateway
    fresh = MonitoringService(gw, kube=FakeKube())        # a restarted gateway remembers nothing
    beat(mclient, disk_free_gb=50.0)
    fresh.tick()
    assert "node:n1:disk" not in alerts(mclient)


# ---- apps ---------------------------------------------------------------------------------

def install(c, clock, app_id="uptime-kuma"):
    a = c.post("/v1/actions", headers=OWNER, json=action_body(clock, app_id=app_id, key=f"i-{app_id}")).json()
    assert c.post(f"/v1/actions/{a['id']}/approve", headers=OWNER).json()["state"] == "succeeded"


def test_app_unhealthy_after_three_minutes_and_recovers(mclient, clock):
    install(mclient, clock)
    k = mon(mclient).kube
    k.pods_by_ns["app-uptime-kuma"] = [pod("web-1", ready=False, start=iso(clock.now - timedelta(seconds=60)))]
    mon(mclient).tick()
    body = mclient.get("/v1/apps/uptime-kuma", headers=GUEST).json()
    assert body["health"]["state"] == "starting" and body["installed"] is True
    # No field that is always null on every box (alpha truth batch): where it runs, its revision and its backup
    # were never filled, so they are not in the answer at all.
    assert not {"node_id", "current_revision", "backup"} & set(body)
    assert body["components"] == [{"name": "web", "ready": False, "restarts": 0, "last_restart_at": None,
                                   "last_exit_reason": None}]
    clock.advance(150)
    mon(mclient).tick()
    a = alerts(mclient, ADULT)["app:uptime-kuma:health"]   # adults are in the app audience
    assert a["fix"] == {"type": "app.restart", "params": {"app_id": "uptime-kuma"}}
    assert mclient.get("/v1/apps/uptime-kuma", headers=OWNER).json()["health"]["state"] == "unhealthy"
    assert mclient.get("/v1/monitoring/summary", headers=OWNER).json()["apps"]["unhealthy"] == 1
    k.pods_by_ns["app-uptime-kuma"] = [pod("web-1")]
    mon(mclient).tick()
    assert "app:uptime-kuma:health" not in alerts(mclient)
    assert mclient.get("/v1/apps/whoami", headers=OWNER).json()["health"]["state"] == "stopped"
    assert mclient.get("/v1/apps/nope", headers=OWNER).status_code == 404


@pytest.mark.parametrize(("hosts", "duplicate", "waiting", "expected"), [
    (("beelink", "beelink"), False, None, "n1"),
    (("beelink", "elsewhere"), False, None, None),
    (("beelink", None), False, None, None),
    (("beelink",), True, None, None),
    (("beelink",), False, "CrashLoopBackOff", None),
])
def test_app_health_correlation_requires_unambiguous_runtime_placement(
    mclient, clock, hosts, duplicate, waiting, expected,
):
    install(mclient, clock)
    beat(mclient)
    if duplicate:
        beat(mclient, "n2")
    start = iso(clock.now - timedelta(minutes=4))
    mon(mclient).kube.pods_by_ns["app-uptime-kuma"] = [
        {**pod(f"web-{n}", ready=False, start=start, waiting=waiting), "spec": {"nodeName": host}}
        for n, host in enumerate(hosts)
    ]
    mon(mclient).tick()
    health = mclient.get("/v1/apps/uptime-kuma", headers=OWNER).json()["health"]
    assert health.get("observed_node_id") == ("n1" if hosts == ("beelink",) and waiting else expected)
    assert health["checked_at"] == iso(clock.now)
    a = alerts(mclient)["app:uptime-kuma:health"]
    assert a["subject"].get("node_id") == expected
    items = mclient.get("/v1/notifications", headers=OWNER).json()
    warning = next(item for item in items if item["alert_id"] == a["id"])
    assert warning["group_key"] == (f"node:{expected}:offline" if expected else None)


def test_live_app_health_drops_prior_ready_placement_when_pods_are_unobservable(mclient, clock):
    install(mclient, clock)
    beat(mclient)
    kube = mon(mclient).kube
    namespace = "app-uptime-kuma"
    kube.pods_by_ns[namespace] = [{**pod("web-1"), "spec": {"nodeName": "beelink"}}]
    mon(mclient).tick()
    path = "/v1/apps/uptime-kuma"
    assert mclient.get(path, headers=OWNER).json()["health"]["observed_node_id"] == "n1"
    kube.pods_by_ns[namespace] = None
    clock.advance(30)
    health = mclient.get(path, headers=OWNER).json()["health"]
    assert health["state"] == "unknown"
    assert "observed_node_id" not in health
    assert health["checked_at"] == iso(clock.now)


def test_crashloop_backoff_is_unhealthy_at_once(mclient, clock):
    install(mclient, clock)
    mon(mclient).kube.pods_by_ns["app-uptime-kuma"] = [pod("web-1", ready=False, waiting="CrashLoopBackOff",
                                                           restarts=2, reason="Error")]
    mon(mclient).tick()
    assert "CrashLoopBackOff" in alerts(mclient)["app:uptime-kuma:health"]["body"]


def test_restarts_oom_and_crashloop(mclient, clock):
    install(mclient, clock)
    k = mon(mclient).kube
    k.pods_by_ns["app-uptime-kuma"] = [pod("web-1", restarts=0)]
    mon(mclient).tick()
    k.pods_by_ns["app-uptime-kuma"] = [pod("web-1", restarts=1, reason="OOMKilled")]
    mon(mclient).tick()
    titles = [n["title"] for n in mclient.get("/v1/notifications", headers=OWNER).json()]
    assert "uptime-kuma ran out of memory" in titles and "uptime-kuma restarted" in titles
    k.pods_by_ns["app-uptime-kuma"] = [pod("web-1", restarts=3, reason="Error")]
    clock.advance(60)
    mon(mclient).tick()
    a = alerts(mclient)["app:uptime-kuma:crashloop"]
    assert a["body"] == "3 restarts in 10 minutes. Last exit: Error."
    clock.advance(11 * 60)
    mon(mclient).tick()
    assert "app:uptime-kuma:crashloop" not in alerts(mclient)


def test_scan_conditions_for_installed_apps(mclient, clock, settings):
    install(mclient, clock)
    mon(mclient).kube.pods_by_ns["app-uptime-kuma"] = [pod("web-1")]  # its pods run: only the scan is in question
    write_scan(settings.apps_dir / "uptime-kuma", clock.now, result="fail")
    mon(mclient).tick()
    assert alerts(mclient)["app:uptime-kuma:scan"]["severity"] == "critical"
    write_scan(settings.apps_dir / "uptime-kuma", clock.now - timedelta(days=9))
    mon(mclient).tick()
    a = alerts(mclient)
    assert "app:uptime-kuma:scan" not in a and "app:uptime-kuma:scan_stale" in a
    write_scan(settings.apps_dir / "uptime-kuma", clock.now)
    mon(mclient).tick()
    assert alerts(mclient) == {}


def test_removed_app_conditions_resolve(mclient, clock):
    install(mclient, clock)
    mon(mclient).kube.pods_by_ns["app-uptime-kuma"] = [pod("web-1", ready=False, waiting="ImagePullBackOff")]
    mon(mclient).tick()
    assert "app:uptime-kuma:health" in alerts(mclient)
    a = mclient.post("/v1/actions", headers=OWNER,
                     json=action_body(clock, type_="app.remove", key="rm")).json()
    mclient.post(f"/v1/actions/{a['id']}/approve", headers=OWNER)
    mon(mclient).tick()
    assert "app:uptime-kuma:health" not in alerts(mclient)


def test_app_metrics(mclient, clock):
    install(mclient, clock)
    k = mon(mclient).kube
    k.pods_by_ns["app-uptime-kuma"] = [pod("web-1", restarts=2), pod("db-0", component="db")]
    body = mclient.get("/v1/apps/uptime-kuma/metrics", headers=GUEST).json()
    assert body["components"][0] == {"name": "db", "cpu_millicores": None, "mem_mb": None, "restarts": 0}
    assert "metrics-server did not answer" in body["reason"]
    k.usage = {"web-1": {"main": (12.5, 100.0)}, "db-0": {"main": (3.0, 50.0)}}
    web = mclient.get("/v1/apps/uptime-kuma/metrics", headers=GUEST).json()["components"][1]
    assert web == {"name": "web", "cpu_millicores": 12.5, "mem_mb": 100.0, "restarts": 2}
    assert mclient.get("/v1/apps/uptime-kuma/metrics", headers=GUEST).json()["reason"] is None


def test_app_metrics_says_why_a_figure_is_missing(mclient, clock):
    install(mclient, clock)
    k = mon(mclient).kube
    # the runtime cannot list the pods at all
    k.pods_by_ns["app-uptime-kuma"] = None
    body = mclient.get("/v1/apps/uptime-kuma/metrics", headers=GUEST).json()
    assert body["components"] == [] and "could not read this app's pods" in body["reason"]
    # metrics-server answers but has no reading for one pod: that part is null, never 0
    k.pods_by_ns["app-uptime-kuma"] = [pod("web-1"), pod("db-0", component="db")]
    k.usage = {"web-1": {"main": (12.5, 100.0)}}
    comps = {c["name"]: c for c in mclient.get("/v1/apps/uptime-kuma/metrics", headers=GUEST).json()["components"]}
    assert comps["db"]["cpu_millicores"] is None and comps["db"]["mem_mb"] is None
    assert comps["web"]["cpu_millicores"] == 12.5
    assert "no reading yet for some parts" in mclient.get("/v1/apps/uptime-kuma/metrics", headers=GUEST).json()["reason"]


def test_app_metrics_partial_container_reading_gets_a_reason(mclient, clock):
    install(mclient, clock)
    k = mon(mclient).kube
    k.pods_by_ns["app-uptime-kuma"] = [pod("web-1")]
    k.usage = {"web-1": {"main": (12.5, 100.0), "side": (None, None)}}
    body = mclient.get("/v1/apps/uptime-kuma/metrics", headers=GUEST).json()
    assert body["components"][0]["cpu_millicores"] == 12.5
    assert "no reading yet for some parts" in body["reason"]


def test_app_metrics_pod_without_reading_beside_one_with_gets_a_reason(mclient, clock):
    install(mclient, clock)
    k = mon(mclient).kube
    k.pods_by_ns["app-uptime-kuma"] = [pod("web-1"), pod("web-2")]
    k.usage = {"web-1": {"main": (12.5, 100.0)}}
    body = mclient.get("/v1/apps/uptime-kuma/metrics", headers=GUEST).json()
    assert body["components"][0]["cpu_millicores"] == 12.5
    assert "no reading yet for some parts" in body["reason"]


# ---- logs ---------------------------------------------------------------------------------

def test_logs_permissions_redaction_and_audit(mclient, clock, settings):
    install(mclient, clock)
    k = mon(mclient).kube
    k.pods_by_ns["app-uptime-kuma"] = [pod("web-1"), pod("db-0", component="db")]
    for h in (GUEST, AGENT):
        assert mclient.get("/v1/apps/uptime-kuma/logs", headers=h).status_code == 403
    r = mclient.get("/v1/apps/uptime-kuma/logs", headers=ADULT, params={"tail": 2, "component": "web", "since": "5m"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
    assert r.text == "password=[redacted] user ok\nGET / 200\n"
    assert k.calls[-1] == ("logs", "app-uptime-kuma", "web-1", 2, 300)
    assert mclient.get("/v1/apps/uptime-kuma/logs", headers=OWNER, params={"tail": 2001}).status_code == 422
    assert mclient.get("/v1/apps/uptime-kuma/logs", headers=OWNER, params={"component": "nope"}).status_code == 404
    assert mclient.get("/v1/apps/whoami/logs", headers=OWNER).status_code == 404
    audit = [json.loads(x) for x in settings.audit_path.read_text().splitlines()]
    opened = [x for x in audit if x["event"] == "logs.opened"]
    assert opened[0]["principal"]["id"] == "adult" and opened[0]["data"]["payload"]["app_id"] == "uptime-kuma"


def test_logs_follow_is_sse_and_bounded(mclient, clock):
    install(mclient, clock)
    k = mon(mclient).kube
    k.pods_by_ns["app-uptime-kuma"] = [pod("web-1")]
    r = mclient.get("/v1/apps/uptime-kuma/logs", headers=OWNER, params={"follow": 1})
    assert r.headers["content-type"].startswith("text/event-stream")
    assert "data: password=[redacted] user ok\n\n" in r.text and r.text.endswith("event: end\ndata: stream closed\n\n")
    assert k.calls[-1][-1] == 15 * 60


def test_logs_without_kubernetes(settings, clock, executor, tmp_path):
    s = replace(settings, sections={"notify": NotifySettings(worker=False, dir=tmp_path / "k"),
                                    "monitoring": MonitoringSettings(enabled=False)})
    with TestClient(create_app(s, clock=clock, executor=executor)) as c:
        install(c, clock)
        assert mon(c).kube is None  # noop executor, kube=auto
        assert c.get("/v1/apps/uptime-kuma/logs", headers=OWNER).status_code == 404
        assert c.get("/v1/apps/uptime-kuma", headers=OWNER).json()["health"]["state"] == "unknown"
        body = c.get("/v1/apps/uptime-kuma/metrics", headers=OWNER).json()
        assert body["components"] == [] and "no Kubernetes runtime" in body["reason"]


def test_redactor():
    lines = [
        "Authorization: Bearer abcdefghijklmnop",
        '{"api_key": "sk-123456", "user": "x"}',
        "connect postgres://app:s3cret@db:5432/app",
        "token " + "eyJ" + "hbGciOiJIUzI1NiJ9" + "." + "eyJzdWIiOiIxMjMifQ" + ".abcdefghijk",  # test values, split for scanners
        "issued " + "om_pat_" + "ABCDEFGHIJKLMNOP and " + "AKIA" + "ABCDEFGHIJKLMNOP",
        "mail from " + "alice" + "@" + "example.org" + " at 203.0.113.9",
        "-----BEGIN OPENSSH " + "PRIVATE KEY-----", "fake-key-body-line", "-----END OPENSSH " + "PRIVATE KEY-----",
        "plain line " + "x" * 5000,
    ]
    out = redact_lines(lines)
    assert out[0] == "Authorization: Bearer [redacted]"
    assert out[1] == '{"api_key": "[redacted]", "user": "x"}'
    assert out[2] == "connect postgres://[redacted]@db:5432/app"
    assert out[3] == "token [redacted]"
    assert out[4] == "issued [redacted] and [redacted]"
    assert out[5] == "mail from [email] at [ip]"
    assert out[6:9] == ["[redacted]"] * 3
    assert len(out[9]) == 4096 and len(out) == len(lines)


# ---- the Kubernetes reader ----------------------------------------------------------------

def test_kube_reader_uses_read_only_verbs():
    seen = []

    def runner(argv, **kw):
        seen.append(argv)
        if argv[1:3] == ["get", "pods"]:
            return subprocess.CompletedProcess(argv, 0, json.dumps({"items": [pod("a")]}), "")
        if argv[1:3] == ["get", "--raw"]:
            doc = {"items": [{"metadata": {"name": "a"}, "containers": [{"name": "main", "usage": {"cpu": "250000000n", "memory": "2048Ki"}}]}]}
            return subprocess.CompletedProcess(argv, 0, json.dumps(doc), "")
        if argv[1] == "logs":
            return subprocess.CompletedProcess(argv, 0, "one\ntwo\nthree\n", "")
        return subprocess.CompletedProcess(argv, 1, "", "boom")

    k = KubeReader("kubectl", runner=runner)
    assert len(k.pods("app-x")) == 1
    assert k.pod_metrics("app-x") == {"a": {"main": (250.0, 2.0)}}
    assert k.logs("app-x", "a", None, 2, 60) == ["two", "three"]
    assert k.events("app-x") is None
    verbs = {a[1] for a in seen}
    assert verbs <= {"get", "logs"}
    assert ["kubectl", "logs", "a", "-n", "app-x", "--tail=2", "--limit-bytes=2097152", "--all-containers=true",
            "--prefix=true", "--since=60s"] in seen

    def missing(argv, **kw):
        raise FileNotFoundError("kubectl")
    assert KubeReader(runner=missing).pods("app-x") is None


def test_quantities():
    assert parse_cpu("250m") == 250 and parse_cpu("2") == 2000 and parse_cpu("1500000n") == 1.5
    assert parse_mem("512Mi") == 512 and parse_mem("1Gi") == 1024 and parse_cpu("x") is None


def test_settings_validation():
    with pytest.raises(ValueError):
        MonitoringSettings(kube="maybe").validate()


# ---- Prometheus /v1/metrics ---------------------------------------------------------------

def test_prometheus_metrics_text(mclient, clock):
    install(mclient, clock)
    minute(mclient, clock, metrics={"cpu_pct": 12.5, "load1": 0.5, "temp_c": 50.0})
    beat(mclient)  # minute() moved the clock on: a fresh heartbeat makes the node online again
    r = mclient.get("/v1/metrics", headers=GUEST)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain; version=0.0.4")
    t = r.text
    assert 'onemind_nodes{status="online"} 1' in t
    assert 'onemind_node_cpu_percent{node="n1"} 12.5' in t
    assert 'onemind_node_memory_used_bytes{node="n1"} 2097152000' in t
    assert 'onemind_node_disk_free_bytes{node="n1"} 60000000000' in t
    assert 'onemind_alerts_open{severity="critical"} 0' in t
    assert '# TYPE onemind_node_temperature_celsius gauge' in t
    assert 'onemind_app_health{app="uptime-kuma",state="' in t


def test_prometheus_metrics_needs_a_token(mclient):
    assert mclient.get("/v1/metrics").status_code == 401


def test_prometheus_render_escapes_and_skips_unknowns():
    from onemind_core.monitoring import prometheus as prom
    out = prom.render([{"node_id": 'a"b', "status": "online"}], {'a"b': {"cpu_pct": None}}, {"kuma": "healthy"}, {})
    assert 'onemind_node_cpu_percent' not in out
    assert 'onemind_app_health{app="kuma",state="healthy"} 1' in out
    assert 'onemind_app_health{app="kuma",state="unknown"} 0' in out
