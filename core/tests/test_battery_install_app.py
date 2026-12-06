# SPDX-License-Identifier: Apache-2.0
"""The QEMU battery's test app (test/qemu/firstboot.py F42, CRITERIA-FIRSTBOOT.md section 39) passes every check the
gateway runs before an install, without a VM: the real app schema, the install sandbox rules, the scan gate, and the
request and approval API exactly as F42's guest script sends them. F42 on the booted image proves the rest (the cluster
apply, the pod, the proxy and the removal); this test makes a red F42 mean the box, not a manifest the gateway refuses.
"""

import importlib.util
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import yaml

from conftest import OWNER_BOUND, make_client
from onemind_core.catalog import Catalog
from onemind_core.lifecycle import plan_egress, plan_images, plan_images_problem
from onemind_core.policy import check_kustomization, check_objects, load_rules
from onemind_core.scan import scan_problem

REPO = Path(__file__).resolve().parents[2]
SCHEMA = REPO / "sdk" / "schema" / "onemind.app.schema.json"
RULES = REPO / "sdk" / "policy" / "app-objects.yaml"
# A busybox digest name as F42 makes it on the box (the digest differs per k3s release; the shape is what counts).
IMAGE = "docker.io/rancher/mirrored-library-busybox@sha256:" + "ab" * 32


def _firstboot():
    spec = importlib.util.spec_from_file_location("firstboot", REPO / "test" / "qemu" / "firstboot.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _release(fb, channel: Path, scanned_at: str) -> Path:
    """Lay the app out exactly as F42_PY does on the box: releases/<release>/apps/<id>/, current -> the release."""
    rel = channel / "releases" / fb.F42_RELEASE
    for name, text in fb.F42_RELEASE_FILES.items():
        p = rel / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text.replace("@IMAGE@", IMAGE).replace("@SCANNED_AT@", scanned_at))
    (channel / "current").symlink_to("releases/" + fb.F42_RELEASE)
    return rel / "apps" / fb.F42_APP_ID


def _iso(dt) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def test_the_battery_app_passes_the_schema_the_sandbox_and_the_scan_gate(tmp_path, clock):
    fb = _firstboot()
    app_dir = _release(fb, tmp_path / "catalog", _iso(clock.now - timedelta(minutes=1)))
    empty = tmp_path / "image-apps"
    empty.mkdir()
    catalog = Catalog(empty, SCHEMA, tmp_path / "catalog")
    apps = catalog.load()
    assert catalog.errors == {}
    entry = apps[fb.F42_APP_ID]
    assert entry.licence_class == "L2" and entry.manifest_tier == "community"
    assert scan_problem(entry.id, entry.scan, clock.now) is None
    rules = load_rules(RULES)
    assert check_kustomization(app_dir / "manifests", app_dir, rules) == []
    docs = [yaml.safe_load((app_dir / "manifests" / f).read_text()) for f in ("deployment.yaml", "service.yaml")]
    assert check_objects(docs, entry.id, entry.manifest, rules) == []
    assert plan_images(entry) == [IMAGE] and plan_images_problem(entry) is None
    assert plan_egress(entry) == ["internet"]   # the default; the pod opens no connection itself
    # The page F42 reads back through the proxy is the one the container writes.
    assert fb.F42_MARKER in docs[0]["spec"]["template"]["spec"]["containers"][0]["command"][-1]
    assert entry.manifest["spec"]["web"]["port"] == docs[1]["spec"]["ports"][0]["port"]


def test_the_requests_f42_sends_install_and_remove_the_app(settings, clock, tmp_path):
    """F42_PY's own request bodies, through the real routes with an owner who must bind the plan (no legacy client)."""
    fb = _firstboot()
    channel = tmp_path / "catalog"
    _release(fb, channel, _iso(clock.now - timedelta(minutes=1)))
    with make_client(replace(settings, catalog_dir=channel, app_schema_path=SCHEMA), clock) as client:
        rows = {r["id"]: r for r in client.get("/v1/apps", headers=OWNER_BOUND).json()}
        assert rows[fb.F42_APP_ID]["status"] == "not_installed"
        for kind, status in (("app.install", "installed"), ("app.remove", "not_installed")):
            body = fb.f42_action_body(kind, fb.F42_APP_ID, clock.now)
            r = client.post("/v1/actions", headers=OWNER_BOUND, json=body)
            assert r.status_code == 201, r.text
            a = r.json()
            assert a["state"] == "awaiting_approval"
            r = client.post(f"/v1/actions/{a['id']}/approve", headers=OWNER_BOUND, json={"plan_sha256": a["plan_sha256"]})
            assert r.status_code == 200, r.text
            assert client.get(f"/v1/actions/{a['id']}", headers=OWNER_BOUND).json()["state"] == "succeeded"
            rows = {r["id"]: r for r in client.get("/v1/apps", headers=OWNER_BOUND).json()}
            assert rows[fb.F42_APP_ID]["status"] == status
        assert client.get(f"/v1/apps/{fb.F42_APP_ID}", headers=OWNER_BOUND).json()["status"] == "not_installed"


def test_the_guest_script_sends_the_same_body():
    """F42_PY builds its request with f42_action_body's rule, inlined (the guest has only the gateway's Python)."""
    fb = _firstboot()
    assert '"idempotency_key": "f42-" + kind' in fb.F42_PY and '"expires_at":' in fb.F42_PY
    body = fb.f42_action_body("app.install", "x", datetime(2026, 12, 6, tzinfo=UTC))
    assert body["params"] == {"app_id": "x"} and body["idempotency_key"].startswith("f42-app.install")
    assert body["expires_at"] == "2026-12-06T01:00:00Z"
    json.dumps(body)


def test_the_cluster_executor_renders_checks_and_applies_it(tmp_path, clock):
    """The kubectl executor (what the box runs): render, sandbox check against the rule file, then the applies,
    with exactly the busybox image the plan shows (I-01, I-02). A fake kubectl stands in for the cluster."""
    from conftest import FakeKubectl
    from onemind_core.executors import KubernetesExecutor

    fb = _firstboot()
    _release(fb, tmp_path / "catalog", _iso(clock.now - timedelta(minutes=1)))
    empty = tmp_path / "image-apps"
    empty.mkdir()
    entry = Catalog(empty, SCHEMA, tmp_path / "catalog").get(fb.F42_APP_ID)
    run = FakeKubectl()
    res = KubernetesExecutor(runner=run, rules=load_rules(RULES)).run("app.install", entry)
    assert res.outcome == "succeeded", (res.message, res.steps)
    applied = "\n".join(i or "" for a, i in run.cluster_calls if a[1:2] == ["apply"])
    assert IMAGE in applied and fb.F42_MARKER in applied and '"name": "app-battery-hello"' in applied
