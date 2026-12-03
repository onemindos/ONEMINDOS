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
