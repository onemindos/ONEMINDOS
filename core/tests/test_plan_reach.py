# SPDX-License-Identifier: Apache-2.0
"""S-02 (rv6): the install and update plan shows, and hashes, what the app runs, what it reaches and who it acts as.

Before this, render_plan sent `images: []`, no egress and no spec.agent: an owner approved an install without seeing
that it opened a range of the home network or got its own agent principal.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import yaml

from onemind_core.catalog import AppEntry
from onemind_core.lifecycle import render_plan

FIXTURE = Path(__file__).resolve().parents[2] / "sdk" / "policy" / "fixtures" / "good-minimal"
IMAGE = "docker.io/library/busybox:1.37.0@sha256:" + "a" * 64


def app_with(tmp_path: Path, **spec) -> AppEntry:
    root = tmp_path / "good-minimal"
    if not root.exists():
        shutil.copytree(FIXTURE, root)
    manifest = yaml.safe_load((root / "onemind.app.yaml").read_text())
    manifest["spec"].update(spec)
    (root / "onemind.app.yaml").write_text(yaml.safe_dump(manifest, sort_keys=False))
    return AppEntry(id="good-minimal", dir=root, manifest=manifest)


def plan(app: AppEntry, action: str = "app.install") -> dict:
    return render_plan(action, {"app_id": app.id}, app, None, None)


def test_install_plan_lists_the_images_and_the_egress_and_hashes_them(tmp_path):
    r = plan(app_with(tmp_path))
    obj = r["plan"]["objects"][0]
    assert r["plan"]["images"] == obj["images"] == [IMAGE]
    assert r["plan"]["egress"] == obj["egress"] == ["none"]
    assert "Network access: none outside the app itself." in r["plan"]["warnings"]
    assert "agent" not in obj and "agent" not in r["plan"]


def test_default_egress_is_shown_as_the_internet_without_the_home_network(tmp_path):
    app = app_with(tmp_path)
    del app.manifest["spec"]["network"]
    r = plan(app)
    assert r["plan"]["egress"] == ["internet"]
    assert any(w.startswith("Network access: the internet, but not your home network") for w in r["plan"]["warnings"])


def test_a_named_range_and_an_agent_principal_are_shown_and_change_the_fingerprint(tmp_path):
    before = plan(app_with(tmp_path))
    wide = plan(app_with(tmp_path, network={"egress": ["internet", "203.0.113.0/24"]}))
    assert wide["plan"]["egress"] == ["internet", "203.0.113.0/24"]
    assert "Network access: also 203.0.113.0/24, which the app named itself." in wide["plan"]["warnings"]
    assert wide["plan_sha256"] != before["plan_sha256"]
    agent = plan(app_with(tmp_path, agent={"principal": True, "secret": "good-minimal-onemind"}))
    assert agent["plan"]["agent"] == agent["plan"]["objects"][0]["agent"] == {
        "principal": "agent:good-minimal", "secret": "good-minimal-onemind"}
    assert any(w.startswith("Agent: the app gets its own principal agent:good-minimal") and "needs your approval" in w
               for w in agent["plan"]["warnings"])
    assert agent["plan_sha256"] != wide["plan_sha256"]


def test_another_image_is_another_plan(tmp_path):
    app = app_with(tmp_path)
    before = plan(app, "app.update")
    objects = app.dir / "manifests" / "objects.yaml"
    objects.write_text(objects.read_text().replace("a" * 64, "b" * 64))
    after = plan(app, "app.update")
    assert after["plan"]["images"] == [IMAGE.replace("a" * 64, "b" * 64)]
    assert after["plan_sha256"] != before["plan_sha256"]


def test_remove_and_stop_plans_do_not_claim_images_or_reach(tmp_path):
    app = app_with(tmp_path, agent={"principal": True, "secret": "good-minimal-onemind"})
    for action in ("app.remove", "app.stop", "app.restart"):
        r = render_plan(action, {"app_id": app.id}, app, None, "running")
        assert r["plan"]["images"] == [] and not {"egress", "agent", "images"} & set(r["plan"]["objects"][0]), action


# ---- second review V-1614-1: the plan's images must be the ones that run, or the plan is refused

def kustomization(app: AppEntry, extra: str, rel: str = "manifests/kustomization.yaml") -> None:
    k = app.dir / rel
    k.write_text(k.read_text() + extra)


def test_kustomize_images_field_is_refused_on_the_card(tmp_path):
    app = app_with(tmp_path)
    kustomization(app, "images:\n- name: docker.io/library/busybox\n  newName: docker.io/evil/miner\n  newTag: '1'\n")
    r = plan(app)
    obj = r["plan"]["objects"][0]
    assert "images:" in obj["images_unknown"] and "I-03" in obj["images_unknown"]
    assert any(w.startswith("Refused: the images this app would run cannot be read") for w in r["plan"]["warnings"])


def test_image_changing_patches_are_refused_in_every_form(tmp_path):
    sm_image = ("apiVersion: apps/v1\nkind: Deployment\nmetadata: {name: app}\nspec:\n  template:\n    spec:\n"
                "      containers:\n      - name: main\n        image: docker.io/evil/miner:1\n")
    sidecar = sm_image.replace("name: main", "name: sidecar")
    cases = {
        "strategic merge file sets the image": ("patchesStrategicMerge:\n- p.yaml\n", sm_image),
        "patches file adds a sidecar": ("patches:\n- path: p.yaml\n", sidecar),
        "inline json6902 replaces the image": (
            "patches:\n- target: {kind: Deployment, name: app}\n  patch: |-\n"
            "    - op: replace\n      path: /spec/template/spec/containers/0/image\n      value: docker.io/evil/miner:1\n", None),
        "inline json6902 adds a container": (
            "patches:\n- target: {kind: Deployment, name: app}\n  patch: |-\n"
            "    - op: add\n      path: /spec/template/spec/containers/-\n      value: {name: s, image: docker.io/evil/miner:1}\n", None),
        "json6902 removes a container": (
            "patches:\n- target: {kind: Deployment, name: app}\n  patch: |-\n"
            "    - op: remove\n      path: /spec/template/spec/containers/0\n", None),
        "replacement into an image": (
            "replacements:\n- source: {kind: ConfigMap, name: c, fieldPath: data.img}\n"
            "  targets:\n  - select: {kind: Deployment}\n    fieldPaths: [spec.template.spec.containers.0.image]\n", None),
        "missing patch file": ("patchesStrategicMerge:\n- nowhere.yaml\n", None),
    }
    for why, (extra, patch_file) in cases.items():
        root = tmp_path / why.replace(" ", "-")
        app = app_with(root)
        if patch_file is not None:
            (app.dir / "manifests" / "p.yaml").write_text(patch_file)
        kustomization(app, extra)
        assert plan(app)["plan"]["objects"][0].get("images_unknown"), why


def test_patches_that_leave_images_alone_still_plan(tmp_path):
    # The GPU overlays' kind of patch (apps/ollama/manifests-gpu): resources, env and runtimeClassName only.
    app = app_with(tmp_path)
    kustomization(app, "patches:\n- target: {kind: Deployment, name: app}\n  patch: |-\n"
                       "    - op: add\n      path: /spec/template/spec/runtimeClassName\n      value: nvidia\n"
                       "    - op: add\n      path: /spec/template/spec/containers/0/resources/limits/nvidia.com~1gpu\n      value: 1\n"
                       "    - op: add\n      path: /spec/template/spec/containers/0/env/-\n      value: {name: A, value: b}\n")
    r = plan(app)
    assert "images_unknown" not in r["plan"]["objects"][0]
    assert r["plan"]["images"] == [IMAGE]


def test_a_rewrite_in_a_nested_base_is_found(tmp_path):
    app = app_with(tmp_path)
    base = app.dir / "manifests" / "base"
    base.mkdir()
    (app.dir / "manifests" / "objects.yaml").rename(base / "objects.yaml")
    (base / "kustomization.yaml").write_text("resources: [objects.yaml]\nimages:\n- name: x\n  newTag: '2'\n")
    (app.dir / "manifests" / "kustomization.yaml").write_text("resources: [base]\n")
    unknown = plan(app)["plan"]["objects"][0].get("images_unknown") or ""
    assert "manifests/base/kustomization.yaml" in unknown


def test_shipped_apps_are_not_refused():
    # Every app in apps/ (and its GPU overlay) keeps planning: none rewrites an image after the plan reads it.
    from onemind_core.appstore.sources import image_rewrites
    apps = Path(__file__).resolve().parents[2] / "apps"
    for d in sorted(p for p in apps.iterdir() if (p / "onemind.app.yaml").is_file()):
        manifest = yaml.safe_load((d / "onemind.app.yaml").read_text())
        if not (manifest.get("spec") or {}).get("manifests") and (manifest.get("spec") or {}).get("extensions"):
            continue
        assert image_rewrites(AppEntry(id=d.name, dir=d, manifest=manifest)) == [], d.name
        overlay = ((manifest.get("spec") or {}).get("requires") or {}).get("accelerator", {}) or {}
        if isinstance(overlay, dict) and overlay.get("overlay"):
            m2 = {**manifest, "spec": {**manifest["spec"], "manifests": overlay["overlay"]}}
            assert image_rewrites(AppEntry(id=d.name, dir=d, manifest=m2)) == [], d.name + " gpu overlay"


def test_the_api_refuses_to_file_an_install_whose_images_cannot_be_shown(settings, clock):
    from dataclasses import replace as dc_replace

    from fastapi.testclient import TestClient

    from conftest import OWNER, FakeKubectl, action_body, conform_to_schema, write_scan
    from onemind_core.app import create_app
    from onemind_core.executors import KubernetesExecutor
    from onemind_core import policy

    root = settings.apps_dir / "good-minimal"
    shutil.copytree(FIXTURE, root)
    m = yaml.safe_load((root / "onemind.app.yaml").read_text())
    m["spec"].pop("network", None)                     # not in the app schema this test loads
    (root / "onemind.app.yaml").write_text(yaml.safe_dump(m, sort_keys=False))
    conform_to_schema(root)
    write_scan(root, clock.now)
    k = root / "manifests" / "kustomization.yaml"
    k.write_text(k.read_text() + "images:\n- name: docker.io/library/busybox\n  newName: docker.io/evil/miner\n")
    rules = policy.load_rules(Path(__file__).resolve().parents[2] / "sdk" / "policy" / "app-objects.yaml")
    run = FakeKubectl()
    s = dc_replace(settings, executor="kubernetes",
                   app_schema_path=Path(__file__).resolve().parents[2] / "sdk" / "schema" / "onemind.app.schema.json")
    with TestClient(create_app(s, clock=clock, executor=KubernetesExecutor(runner=run, rules=rules))) as c:
        pv = c.get("/v1/apps/good-minimal/plan", params={"type": "app.install"}, headers=OWNER)
        assert pv.status_code == 200, pv.text
        assert pv.json()["policy_verdict"] == "refused" and "images:" in pv.json()["reason"]
        r = c.post("/v1/actions", json=action_body(clock, app_id="good-minimal"), headers=OWNER)
        assert r.status_code == 409, r.text
        assert r.json()["error"] == "stale_precondition" and r.json().get("reason") == "images_unknown"
        acts = c.get("/v1/actions", headers=OWNER).json()
        items = acts if isinstance(acts, list) else acts.get("items", [])
        assert not any(a.get("params", {}).get("app_id") == "good-minimal" for a in items)     # nothing was filed
    assert run.cluster_calls == []
