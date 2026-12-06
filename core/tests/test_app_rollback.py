# SPDX-License-Identifier: Apache-2.0
"""Rolling back one app (appstore/releases.py, app.rollback): kept releases, the plan, the run through the
executor with the kept copy, data snapshots through the backup agent, and the automatic-rollback watch."""

from __future__ import annotations

import json
import subprocess
from datetime import timedelta

import pytest
import yaml

from conftest import AGENT, OWNER, action_body, make_client
from onemind_core.executors import ExecResult, KubernetesExecutor, NoopExecutor
from onemind_core.lifecycle import ExecContext

APP = "uptime-kuma"


def file(c, clock, type_, key, who=OWNER, **params):
    body = action_body(clock, app_id=APP, type_=type_, key=key)
    body["params"].update(params)
    return c.post("/v1/actions", json=body, headers=who)


def run(c, clock, type_, key, **params):
    r = file(c, clock, type_, key, **params)
    assert r.status_code == 201, r.text
    ok = c.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER)
    assert ok.status_code == 200, ok.text
    return ok.json()


def bump(settings, version):
    path = settings.apps_dir / APP / "onemind.app.yaml"
    doc = yaml.safe_load(path.read_text())
    doc["metadata"]["version"] = version
    path.write_text(yaml.safe_dump(doc))


def releases(c):
    r = c.get(f"/v1/apps/{APP}/releases", headers=OWNER)
    assert r.status_code == 200, r.text
    return r.json()


def audit(settings):
    return [json.loads(x) for x in settings.audit_path.read_text().splitlines()]


class FakeAgent:
    """The backup agent's backup.volumes.* jobs, recorded."""

    def __init__(self, available=True, reason=None, fail=None):
        self.available, self.reason, self.fail = available, reason, fail
        self.calls: list[tuple[str, dict, str | None]] = []

    def job(self, kind, params, *, action_id=None, timeout=None):
        self.calls.append((kind, params, action_id))
        if self.fail == kind:
            raise RuntimeError("no space left on device")
        if kind == "backup.volumes.forget":
            return {"available": True, "forgotten": 1, "volumes": []}
        return {"available": self.available, "reason": self.reason, "volumes": []}

    def kinds(self):
        return [k for k, _, _ in self.calls]


class FakeKube:
    def pvcs(self, ns):
        return [{"claim": "data", "volume": "pvc-1", "storage_class": "local-path"}]


class FakeBackups:
    def __init__(self, agent):
        self.agent, self.kube = agent, FakeKube()


def with_agent(c, agent):
    c.app.state.app_releases._backups = lambda: FakeBackups(agent)
    c.app.state.app_releases._probes.clear()


class Recording(NoopExecutor):
    def __init__(self):
        self.seen: list[tuple[str, object, ExecContext]] = []

    def run(self, action_type, app, agent=None, ctx=None):
        self.seen.append((action_type, app, ctx))
        return super().run(action_type, app, agent, ctx)


# ---- kept releases and the plan -------------------------------------------------------------------


def test_install_and_update_keep_releases_and_the_plan_shows_what_returns(settings, clock):
    with make_client(settings, clock) as c:
        run(c, clock, "app.install", "i")
        view = releases(c)
        assert [r["version"] for r in view["releases"]] == ["2.0.2"] and view["can_roll_back"] is False
        assert "no earlier release" in view["reason"]
        bump(settings, "2.1.0")
        run(c, clock, "app.update", "u")
        view = releases(c)
        assert [r["version"] for r in view["releases"]] == ["2.1.0", "2.0.2"]
        assert view["current_revision"] == 2 and view["releases"][0]["current"] is True
        assert view["can_roll_back"] is True and view["rollback_to"]["version"] == "2.0.2"
        # no backup agent in this gateway: data rollback is not available, and the release says why
        assert view["releases"][1]["data_snapshot"] == {"available": False, "taken_at": None,
                                                        "reason": "the box's backup agent is not running; it keeps app data snapshots"}
        assert view["data_rollback"]["available"] is False
        assert view["auto_rollback"] == {"mode": "notify", "unhealthy_minutes": 10}

        plan = c.post("/v1/plans", json={"type": "app.rollback", "params": {"app_id": APP}}, headers=OWNER).json()
        assert plan["policy_verdict"] == "needs_approval" and plan["risk"] == "write"
        obj = plan["plan"]["objects"][0]
        assert (obj["from_version"], obj["to_version"], obj["to_revision"], obj["restore_data"]) == ("2.1.0", "2.0.2", 1, False)
        assert obj["bundle_sha256"] == view["rollback_to"]["bundle_sha256"]
        assert any("Data is not touched" in w for w in plan["plan"]["warnings"])
        assert "Roll Uptime Kuma back from 2.1.0 to 2.0.2" in plan["plan"]["summary"]
        # asking for the data back when there is no snapshot is refused before anything is filed
        refused = c.post("/v1/plans", json={"type": "app.rollback", "params": {"app_id": APP, "restore_data": True}},
                         headers=OWNER).json()
        assert refused["policy_verdict"] == "refused" and "cannot be restored" in refused["reason"]
        assert refused["risk"] == "sensitive"
        r = file(c, clock, "app.rollback", "rd", restore_data=True)
        assert r.status_code == 409 and r.json()["reason"] == "rollback_refused"


def test_rollback_runs_the_kept_copy_through_the_executor(settings, clock):
    ex = Recording()
    with make_client(settings, clock, ex) as c:
        run(c, clock, "app.install", "i")
        bump(settings, "2.1.0")
        run(c, clock, "app.update", "u")
        done = run(c, clock, "app.rollback", "rb")
        assert done["state"] == "succeeded" and done["risk"] == "write"
        kind, app, ctx = ex.seen[-1]
        assert kind == "app.rollback" and app.manifest["metadata"]["version"] == "2.0.2"
        assert "app-releases" in str(app.dir) and ctx.data_step is None  # code only: data untouched
        row = next(a for a in c.get("/v1/apps", headers=OWNER).json() if a["id"] == APP)
        assert row["status"] == "installed"
        view = releases(c)
        assert view["current_revision"] == 1 and view["can_roll_back"] is False
        assert view["releases"][0]["rolled_back_at"] is not None  # 2.1.0, rolled back away from
        # the catalog still offers 2.1.0, so updating again is an ordinary update from 2.0.2
        upd = c.post("/v1/plans", json={"type": "app.update", "params": {"app_id": APP}}, headers=OWNER).json()
        assert upd["plan"]["objects"][0]["from_version"] == "2.0.2"
    events = [e["event"] for e in audit(settings)]
    assert "app.rolled_back" in events and events.count("app.release.kept") == 2


def test_an_app_installed_before_releases_were_kept_cannot_roll_back(settings, clock):
    with make_client(settings, clock) as c:
        run(c, clock, "app.install", "i")
        c.app.state.app_releases.store.drop_app(APP)  # as if installed by an older gateway
        bump(settings, "2.1.0")
        plan = c.post("/v1/plans", json={"type": "app.update", "params": {"app_id": APP}}, headers=OWNER).json()
        assert any("installed before OneMind kept releases" in w for w in plan["plan"]["warnings"])
        run(c, clock, "app.update", "u")
        r = file(c, clock, "app.rollback", "rb")
        assert r.status_code == 409 and r.json()["reason"] == "no_release"
        assert releases(c)["can_roll_back"] is False


def test_rollback_params_belong_to_rollback_only_and_agents_only_ask(settings, clock):
    with make_client(settings, clock) as c:
        assert file(c, clock, "app.install", "x", restore_data=True).status_code == 422
        assert file(c, clock, "app.update", "y", to_revision=1).status_code == 422
        assert file(c, clock, "app.rollback", "z").status_code == 409  # not installed
        run(c, clock, "app.install", "i")
        bump(settings, "2.1.0")
        run(c, clock, "app.update", "u")
        assert file(c, clock, "app.rollback", "bad", to_revision=2).status_code == 409  # not an earlier release
        asked = file(c, clock, "app.rollback", "a", who=AGENT)
        assert asked.status_code == 201 and asked.json()["state"] == "awaiting_approval"


# ---- data snapshots ----------------------------------------------------------------------------------


def test_update_snapshots_data_and_rollback_restores_it_keeping_the_replaced_data(settings, clock):
    agent = FakeAgent()
    with make_client(settings, clock) as c:
        with_agent(c, agent)
        run(c, clock, "app.install", "i")
        bump(settings, "2.1.0")
        plan = c.post("/v1/plans", json={"type": "app.update", "params": {"app_id": APP}}, headers=OWNER).json()
        assert any("copy-on-write snapshot" in w for w in plan["plan"]["warnings"])
        upd = run(c, clock, "app.update", "u")
        snap = next(p for k, p, _ in agent.calls if k == "backup.volumes.snapshot")
        assert snap["tag"].startswith("r1-pre-") and snap["volumes"] == [
            {"namespace": f"app-{APP}", "claim": "data", "volume": "pvc-1"}]
        assert next(a for k, _, a in agent.calls if k == "backup.volumes.snapshot") == upd["id"]
        view = releases(c)
        assert view["rollback_to"]["data_snapshot"]["available"] is True
        assert view["data_rollback"] == {"available": True, "reason": None}

        plan = c.post("/v1/plans", json={"type": "app.rollback", "params": {"app_id": APP, "restore_data": True}},
                      headers=OWNER).json()
        assert plan["risk"] == "sensitive" and plan["plan"]["objects"][0]["data_snapshot"] == snap["tag"]
        assert any(v.get("effect") == "restored" for v in plan["plan"]["volumes"])
        done = run(c, clock, "app.rollback", "rb", restore_data=True)
        assert done["state"] == "succeeded" and done["risk"] == "sensitive"
        restore = next(p for k, p, _ in agent.calls if k == "backup.volumes.restore")
        assert restore["tag"] == snap["tag"] and restore["keep_tag"].startswith("r2-replaced-")
    events = {e["event"] for e in audit(settings)}
    assert {"app.data.snapshot", "app.data.restored", "app.rolled_back"} <= events


def test_a_disk_that_cannot_snapshot_is_said_plainly_and_the_update_still_runs(settings, clock):
    agent = FakeAgent(available=False, reason="the data disk is not btrfs")
    with make_client(settings, clock) as c:
        with_agent(c, agent)
        run(c, clock, "app.install", "i")
        bump(settings, "2.1.0")
        plan = c.post("/v1/plans", json={"type": "app.update", "params": {"app_id": APP}}, headers=OWNER).json()
        assert any("no snapshot is taken (the data disk is not btrfs)" in w for w in plan["plan"]["warnings"])
        assert run(c, clock, "app.update", "u")["state"] == "succeeded"
        assert "backup.volumes.snapshot" not in agent.kinds()
        view = releases(c)
        assert view["rollback_to"]["data_snapshot"] == {"available": False, "taken_at": None,
                                                        "reason": "the data disk is not btrfs"}
        assert view["can_roll_back"] is True and view["data_rollback"]["available"] is False


def test_a_failed_snapshot_stops_the_update_before_anything_changes(settings, clock):
    agent = FakeAgent(fail="backup.volumes.snapshot")
    with make_client(settings, clock) as c:
        with_agent(c, agent)
        run(c, clock, "app.install", "i")
        bump(settings, "2.1.0")
        r = file(c, clock, "app.update", "u")
        out = c.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER).json()
        assert out["state"] == "failed" and "no space left" in out["result"]["message"]
        row = next(a for a in c.get("/v1/apps", headers=OWNER).json() if a["id"] == APP)
        assert row["status"] == "failed"
        assert [r["version"] for r in releases(c)["releases"]] == ["2.0.2"]  # nothing new was kept


def test_deleting_an_apps_data_also_forgets_its_snapshots_and_releases(settings, clock):
    agent = FakeAgent()
    with make_client(settings, clock) as c:
        with_agent(c, agent)
        run(c, clock, "app.install", "i")
        bump(settings, "2.1.0")
        run(c, clock, "app.update", "u")
        run(c, clock, "app.remove", "rm")
        run(c, clock, "app.delete_data", "dd", confirm=APP)
        forget = [p for k, p, _ in agent.calls if k == "backup.volumes.forget"]
        assert forget == [{"app_id": APP, "all": True}]
        assert not (settings.audit_path.parent / "app-releases" / APP).exists()


def test_only_the_last_releases_are_kept_and_their_snapshots_forgotten(settings, clock):
    agent = FakeAgent()
    with make_client(settings, clock) as c:
        with_agent(c, agent)
        run(c, clock, "app.install", "i")
        for n, v in enumerate(("2.1.0", "2.2.0", "2.3.0")):
            bump(settings, v)
            run(c, clock, "app.update", f"u{n}")
        assert [r["revision"] for r in releases(c)["releases"]] == [4, 3, 2]
        forgotten = [p["tags"] for k, p, _ in agent.calls if k == "backup.volumes.forget"]
        assert any(t[0].startswith("r1-pre-") for t in forgotten)


# ---- automatic rollback ---------------------------------------------------------------------------------


class FakeMonitoring:
    def __init__(self):
        self.since = None

    def not_ready_since(self, app_id):
        return self.since


def _updated_and_unhealthy(c, clock, settings):
    run(c, clock, "app.install", "i")
    bump(settings, "2.1.0")
    run(c, clock, "app.update", "u")
    mon = FakeMonitoring()
    c.app.state.app_releases._monitoring = lambda: mon
    clock.advance(60)
    mon.since = clock.now
    return mon


def set_policy(c, **knobs):
    cur = c.get("/v1/update-policy", headers=OWNER).json()
    body = {k: cur[k] for k in ("window_id", "cool_off_hours", "same_major_only", "backoff_after_failures", "ai_schedule")}
    r = c.put("/v1/update-policy", json={**body, **knobs}, headers=OWNER)
    assert r.status_code == 200, r.text
    return r.json()


def test_unhealthy_after_update_notifies_by_default_and_files_nothing(settings, clock):
    with make_client(settings, clock) as c:
        _updated_and_unhealthy(c, clock, settings)
        svc = c.app.state.app_releases
        clock.advance(5 * 60)
        assert svc.check(APP) is None  # not yet the owner's 10 minutes
        clock.advance(6 * 60)
        assert svc.check(APP) == "notified"
        assert svc.check(APP) is None  # once per update
        assert not [a for a in c.get("/v1/actions", headers=OWNER).json() if a["type"] == "app.rollback"]
    sent = [e for e in audit(settings) if e["event"] == "app.rollback_suggested"]
    assert len(sent) == 1 and sent[0]["data"]["payload"]["to_version"] == "2.0.2"


def test_rollback_mode_files_a_code_only_request_that_waits_for_the_owner(settings, clock):
    with make_client(settings, clock) as c:
        _updated_and_unhealthy(c, clock, settings)
        assert set_policy(c, after_update_unhealthy="rollback", unhealthy_minutes=3)["after_update_unhealthy"] == "rollback"
        clock.advance(4 * 60)
        assert c.app.state.app_releases.check(APP) == "requested"
        filed = [a for a in c.get("/v1/actions", headers=OWNER).json() if a["type"] == "app.rollback"]
        assert len(filed) == 1 and filed[0]["state"] == "awaiting_approval"
        assert filed[0]["requested_by"]["id"] == "automation:app-health" and "restore_data" not in filed[0]["params"]


def test_off_mode_and_old_updates_do_nothing(settings, clock):
    with make_client(settings, clock) as c:
        mon = _updated_and_unhealthy(c, clock, settings)
        set_policy(c, after_update_unhealthy="off")
        clock.advance(60 * 60)
        assert c.app.state.app_releases.check(APP) is None
        set_policy(c, after_update_unhealthy="notify")
        clock.advance(25 * 3600)  # past the 24 hour watch
        mon.since = clock.now - timedelta(hours=1)
        assert c.app.state.app_releases.check(APP) is None
        assert c.put("/v1/update-policy", json={"unhealthy_minutes": 1}, headers=OWNER).status_code == 422


# ---- the Kubernetes executor ------------------------------------------------------------------------------


class PodsGone:
    """kubectl stand-in: workloads listed, pods gone at once, everything else succeeds."""

    def __init__(self, renders):
        self.renders = renders
        self.calls: list[list[str]] = []

    def __call__(self, argv, **kw):
        self.calls.append(argv)
        out = "ok"
        if argv[1:2] == ["kustomize"]:
            out = self.renders
        elif argv[1:3] == ["get", "deployments,statefulsets"]:
            out = json.dumps({"items": [{"kind": "Deployment", "metadata": {"name": "web"}, "spec": {"replicas": 2}}]})
        elif argv[1:3] == ["get", "pods"]:
            out = ""
        return subprocess.CompletedProcess(argv, 0, stdout=out, stderr="")


def _k8s(settings, runner):
    return KubernetesExecutor(runner=runner, check_access=False, sleep=lambda s: None, health_timeout_s=4)


def _entry(settings):
    from onemind_core.catalog import Catalog
    return Catalog(settings.apps_dir).get(APP)


def test_kubernetes_rollback_stops_the_app_runs_the_data_step_then_starts_it(settings):
    from conftest import fake_kustomize
    app = _entry(settings)
    runner = PodsGone(fake_kustomize(app.manifests_dir))
    order = []

    def step(steps):
        order.append(("data", len(runner.calls)))
        return None
    res = _k8s(settings, runner).run("app.rollback", app, ctx=ExecContext(settings={"MODE": "x"}, data_step=step))
    assert res.outcome == "succeeded", res.message
    flat = [" ".join(a[1:4]) for a in runner.calls]
    stop = flat.index("scale deployment/web --replicas=0")
    assert order[0][1] > stop  # the data step ran after the app was stopped
    applied = max(i for i, a in enumerate(runner.calls) if a[1] == "apply")
    assert "scale deployment/web --replicas=2" in flat[applied:]  # started again after the release was applied


def test_kubernetes_data_step_failure_starts_the_app_again_and_fails(settings):
    from conftest import fake_kustomize
    app = _entry(settings)
    runner = PodsGone(fake_kustomize(app.manifests_dir))
    res = _k8s(settings, runner).run("app.update", app, ctx=ExecContext(data_step=lambda steps: "disk full"))
    assert res.outcome == "failed" and "disk full" in res.message and "started again" in res.message
    flat = [" ".join(a[1:4]) for a in runner.calls]
    assert flat[-1] == "scale deployment/web --replicas=2"
    assert "apply -n app-uptime-kuma" not in flat  # nothing of the new release was applied


def test_noop_rollback_reports_a_failed_data_step(settings):
    app = _entry(settings)
    res = NoopExecutor().run("app.rollback", app, ctx=ExecContext(data_step=lambda steps: "snapshot gone"))
    assert res.outcome == "failed" and "snapshot gone" in res.message
    assert isinstance(res, ExecResult)


@pytest.mark.parametrize("bad", [{"to_revision": 0}, {"restore_data": "maybe"}])
def test_rollback_params_are_typed(settings, clock, bad):
    with make_client(settings, clock) as c:
        assert file(c, clock, "app.rollback", "t", **bad).status_code == 422
