# SPDX-License-Identifier: Apache-2.0
"""The lab side copy of an app (onemind_core.labdev_app, scripts/lab-dev.sh app): same sandbox, own namespace."""

from __future__ import annotations

import json
import stat
import sys
from pathlib import Path

import pytest
import yaml

from onemind_core import labdev_app as la
from onemind_core.policy import load_rules

REPO = Path(__file__).resolve().parents[2]
RULES = load_rules(REPO / "sdk" / "policy" / "app-objects.yaml")
DIGEST = "@sha256:" + "a" * 64


def deployment(image: str, **pod) -> dict:
    return {
        "apiVersion": "apps/v1", "kind": "Deployment", "metadata": {"name": "web"},
        "spec": {"selector": {"matchLabels": {"app": "web"}}, "template": {
            "metadata": {"labels": {"app": "web"}},
            "spec": {"automountServiceAccountToken": False,
                     "securityContext": {"runAsNonRoot": True, "runAsUser": 1000, "seccompProfile": {"type": "RuntimeDefault"}},
                     "containers": [{"name": "web", "image": image, "securityContext": {
                         "allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]}}}], **pod}}},
    }


def make_app(tmp: Path, docs: list[dict], spec: dict | None = None, app_id: str = "demo") -> Path:
    d = tmp / app_id
    (d / "manifests").mkdir(parents=True)
    (d / "onemind.app.yaml").write_text(yaml.safe_dump({"metadata": {"id": app_id}, "spec": spec or {}}))
    (d / "manifests" / "kustomization.yaml").write_text("resources:\n- all.yaml\n")
    (d / "manifests" / "all.yaml").write_text(yaml.safe_dump_all(docs))
    return d


def test_a_sandboxed_app_moves_into_its_own_lab_namespace(tmp_path):
    app = la.load_app(make_app(tmp_path, [deployment("ghcr.io/x/web:1" + DIGEST)]))
    docs, violations = la.check(app, (app.dir / "manifests" / "all.yaml").read_text(), RULES, set())
    assert violations == []
    ns, objects = la.side_copy(app, docs, RULES)
    assert ns["metadata"]["name"] == "labdev-demo"
    assert ns["metadata"]["labels"]["onemind.io/lab-dev"] == "true"
    assert ns["metadata"]["labels"]["pod-security.kubernetes.io/enforce"] == "restricted"
    assert "onemind.io/app" not in ns["metadata"]["labels"]  # never mistaken for the real install
    assert {o["metadata"]["namespace"] for o in objects} == {"labdev-demo"}
    kinds = [o["kind"] for o in objects]
    assert kinds[:2] == ["NetworkPolicy", "NetworkPolicy"] and "Deployment" in kinds  # default deny first


def test_the_install_sandbox_still_refuses_what_a_real_install_refuses(tmp_path):
    bad = deployment("ghcr.io/x/web:1" + DIGEST, hostNetwork=True)
    app = la.load_app(make_app(tmp_path, [bad]))
    _, violations = la.check(app, yaml.safe_dump(bad), RULES, set())
    assert violations, "hostNetwork must stay refused for the side copy"


def test_digest_pinning_is_relaxed_only_for_images_this_push_imported(tmp_path):
    doc = deployment("myapp:dev")
    app = la.load_app(make_app(tmp_path, [doc]))
    rendered = yaml.safe_dump(doc)
    _, plain = la.check(app, rendered, RULES, set())
    assert [v.rule for v in plain] == ["I-01"]
    _, other = la.check(app, rendered, RULES, {"docker.io/library/other:dev"})
    assert [v.rule for v in other] == ["I-01"]
    _, mine = la.check(app, rendered, RULES, {"docker.io/library/myapp:dev"})  # as `ctr images ls -q` names it
    assert mine == []


@pytest.mark.parametrize("ref,want", [
    ("myapp", "docker.io/library/myapp:latest"),
    ("me/myapp:dev", "docker.io/me/myapp:dev"),
    ("localhost/myapp:dev", "localhost/myapp:dev"),
    ("ghcr.io/me/myapp", "ghcr.io/me/myapp:latest"),
    ("registry:5000/a:1", "registry:5000/a:1"),
])
def test_image_refs_are_compared_the_way_containerd_names_them(ref, want):
    assert la.normalize_ref(ref) == want


def test_apps_that_need_what_only_the_gateway_makes_are_refused(tmp_path):
    app = la.load_app(make_app(tmp_path, [], spec={"agent": {"principal": True, "secret": "tok"}}))
    assert la.unsupported(app)


def test_main_renders_checks_and_writes_the_plan(tmp_path):
    d = make_app(tmp_path, [deployment("ghcr.io/x/web:1" + DIGEST)])
    kubectl = tmp_path / "kubectl"  # renders the way `kubectl kustomize` would: the resources, as YAML
    kubectl.write_text(f"#!{sys.executable}\nimport sys\nprint(open(sys.argv[-1] + '/all.yaml').read())\n")
    kubectl.chmod(kubectl.stat().st_mode | stat.S_IXUSR)
    out = tmp_path / "out"
    rc = la.main([str(d), "--rules", str(REPO / "sdk/policy/app-objects.yaml"), "--kubectl", str(kubectl),
                  "--out", str(out)])
    assert rc == 0
    assert (out / "app-id").read_text() == "demo\n"
    assert json.loads((out / "namespace.json").read_text())["metadata"]["name"] == "labdev-demo"
    objs = [json.loads(x) for x in (out / "objects.yaml").read_text().split("\n---\n")]
    assert all(o["metadata"]["namespace"] == "labdev-demo" for o in objs)


def test_main_never_renders_a_remote_base(tmp_path, capsys):
    d = make_app(tmp_path, [])
    (d / "manifests" / "kustomization.yaml").write_text("resources:\n- https://example.com/evil.yaml\n")
    kubectl = tmp_path / "kubectl"
    kubectl.write_text("#!/bin/sh\necho rendered > \"$0.ran\"\n")
    kubectl.chmod(0o755)
    rc = la.main([str(d), "--rules", str(REPO / "sdk/policy/app-objects.yaml"), "--kubectl", str(kubectl),
                  "--out", str(tmp_path / "out")])
    assert rc == 5
    assert not (tmp_path / "kubectl.ran").exists()
    assert "Z-01" in capsys.readouterr().err
