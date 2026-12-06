# SPDX-License-Identifier: Apache-2.0
"""Market 2.0 task 7: a Compose file or a Helm chart is planned like a Git repo (same checks, scan, one approval)."""

import hashlib
import json

import pytest
import yaml

from conftest import ADULT, AGENT, OWNER
from onemind_core.appstore import bringany
from onemind_core.appstore.bringany import BoxToolError, KubeJobTools, Pinner, canonical, chart_problems, manifest_digest
from test_appstore import PassScanner, request

DIGEST = "sha256:" + "a" * 64
INDEX = json.dumps({"schemaVersion": 2, "mediaType": "application/vnd.oci.image.index.v1+json", "manifests": []})
INDEX_DIGEST = "sha256:" + hashlib.sha256(INDEX.encode()).hexdigest()
COMPOSE = """services:
  web:
    image: ghcr.io/example/web:1.4
    user: "1000"
    expose: [3000]
"""


class FakeTools:
    def __init__(self, rendered="", fail_resolve=False, fail_render=False):
        self.rendered, self.fail_resolve, self.fail_render = rendered, fail_resolve, fail_render
        self.resolved, self.renders = [], []

    def resolve(self, ref):
        self.resolved.append(ref)
        if self.fail_resolve:
            raise BoxToolError("registry not reachable")
        return INDEX_DIGEST, "application/vnd.oci.image.index.v1+json"

    def render(self, app_id, chart, version, repo):
        self.renders.append((app_id, chart, version, repo))
        if self.fail_render:
            raise BoxToolError("chart not found")
        return self.rendered


def deployment(name="web", image="ghcr.io/example/web:2.0", **pod):
    return {"apiVersion": "apps/v1", "kind": "Deployment", "metadata": {"name": name},
            "spec": {"selector": {"matchLabels": {"app": name}}, "template": {"metadata": {"labels": {"app": name}}, "spec": {
                "automountServiceAccountToken": False, "securityContext": {"runAsNonRoot": True},
                "containers": [{"name": name, "image": image, "securityContext": {"runAsNonRoot": True, "runAsUser": 1000}}],
                **pod}}}}


SERVICE = {"apiVersion": "v1", "kind": "Service", "metadata": {"name": "web"},
           "spec": {"selector": {"app": "web"}, "ports": [{"port": 8080}]}}


def rendered(*docs):
    return "---\n# Source: chart/templates/x.yaml\n" + "\n---\n".join(yaml.safe_dump(d) for d in docs)


@pytest.fixture
def store(client):
    s = client.app.state.appstore
    s.image_scanner = PassScanner()
    return s


def test_compose_plan_pins_tags_then_scans_and_waits_for_one_owner_approval(client, clock, executor, store, monkeypatch):
    for method in ("resolve_ref", "fetch"):
        monkeypatch.setattr(store.fetcher, method, lambda *a: pytest.fail("a Compose plan must not fetch Git"))
    tools = store.bring.tools = FakeTools()
    r = client.post("/v1/deploy/compose/plan", headers=OWNER, json={"app_id": "imported-web", "compose": COMPOSE})
    assert r.status_code == 200, r.text
    plan = r.json()
    assert (plan["source"], plan["verdict"], plan["revision"], plan["action_type"]) == ("compose", "ready", 1, "app.install")
    pinned = f"ghcr.io/example/web:1.4@{INDEX_DIGEST}"
    assert tools.resolved == ["ghcr.io/example/web:1.4"] and store.image_scanner.seen == [[pinned]]
    assert any("pinned to" in w for w in plan["warnings"])
    assert plan["facts"]["workloads"] == [{"kind": "Deployment", "name": "web", "container": "web", "image": pinned, "ports": [3000]}]
    assert plan["facts"]["services"] == [{"name": "web", "type": "ClusterIP", "ports": [3000]}] and plan["facts"]["storage"] == []
    root = store.fetcher.path(store.custom.key(plan["url"]), plan["commit"])
    image = yaml.safe_load((root / "manifests/web-deployment.yaml").read_text())["spec"]["template"]["spec"]["containers"][0]["image"]
    assert image == pinned and not executor.calls
    action = request(client, clock, "app.install", {"app_id": "imported-web"}, headers=AGENT)
    assert action.status_code == 201 and action.json()["state"] == "awaiting_approval"
    assert not executor.calls  # an agent may request it, never approve it
    aid = action.json()["id"]
    unconfirmed = client.post(f"/v1/actions/{aid}/approve", headers=OWNER)  # no licence named: the owner confirms it
    assert unconfirmed.status_code == 409 and unconfirmed.json()["reason"] == "licence_unconfirmed"
    approved = client.post(f"/v1/actions/{aid}/approve", headers=OWNER, json={"accept_licence": "imported-web"})
    assert approved.json()["state"] == "succeeded", approved.text
    assert executor.calls == [("app.install", "imported-web")]


def test_compose_plan_keeps_every_sandbox_rule_and_records_nothing_refused(client, store):
    store.bring.tools = FakeTools(fail_resolve=True)
    text = COMPOSE + "    privileged: true\n"
    plan = client.post("/v1/deploy/compose/plan", headers=OWNER, json={"app_id": "bad-web", "compose": text}).json()
    assert plan["verdict"] == "blocked" and plan["revision"] is None and plan["action_type"] is None
    assert {x["rule"] for x in plan["refusals"]} == {"F-06", "I-01"}  # unpinnable image stays I-01
    assert any("could not be pinned" in w and "registry not reachable" in w for w in plan["warnings"])
    assert store.image_scanner.seen == []
    assert client.get("/v1/custom-apps/bad-web", headers=OWNER).status_code == 404


def test_without_a_job_runner_nothing_is_pinned_or_rendered(client, store):
    store.bring.tools = None  # built from the scanner: the test scanner is no Kubernetes Job runner
    plan = client.post("/v1/deploy/compose/plan", headers=OWNER, json={"app_id": "web2", "compose": COMPOSE}).json()
    assert plan["verdict"] == "blocked" and "I-01" in {x["rule"] for x in plan["refusals"]}
    helm = client.post("/v1/deploy/helm/plan", headers=OWNER, json={
        "app_id": "web3", "chart": "web", "version": "1.0.0", "repo": "https://charts.example.test"}).json()
    assert helm["verdict"] == "blocked" and "no on-box Job runner" in helm["problems"][0]


def test_helm_plan_renders_in_a_job_and_goes_through_the_same_checks(client, store):
    hook = {"apiVersion": "v1", "kind": "ConfigMap", "metadata": {"name": "t", "annotations": {"helm.sh/hook": "test"}}}
    tools = store.bring.tools = FakeTools(rendered(deployment(), SERVICE, hook))
    body = {"app_id": "chart-web", "name": "Chart web", "chart": "web", "version": "1.2.3", "repo": "https://charts.example.test"}
    plan = client.post("/v1/deploy/helm/plan", headers=OWNER, json=body).json()
    assert tools.renders == [("chart-web", "web", "1.2.3", "https://charts.example.test")]
    assert (plan["source"], plan["verdict"], plan["action_type"], plan["ref"]) == ("helm", "ready", "app.install", "web@1.2.3")
    assert tools.resolved == ["ghcr.io/example/web:2.0"] and any("Helm hook" in w for w in plan["warnings"])
    root = store.fetcher.path(store.custom.key(plan["url"]), plan["commit"])
    manifest = yaml.safe_load((root / "onemind.app.yaml").read_text())
    assert manifest["spec"]["web"] == {"port": 8080} and manifest["metadata"]["origin"] == "private"
    assert manifest["metadata"]["annotations"]["onemind.io/helm-chart"] == "https://charts.example.test/web@1.2.3"
    assert sorted(p.name for p in (root / "manifests").iterdir()) == [
        "000-deployment-web.yaml", "001-service-web.yaml", "kustomization.yaml"]


@pytest.mark.parametrize("doc,rule", [
    ({"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "ClusterRole", "metadata": {"name": "all"}, "rules": []}, "K-01"),
    (deployment(volumes=[{"name": "root", "hostPath": {"path": "/"}}]), "F-04"),
    (deployment(hostNetwork=True), "F-01"),
    ({**SERVICE, "spec": {**SERVICE["spec"], "type": "NodePort"}}, "V-01"),
])
def test_helm_cluster_objects_and_host_access_are_refused_with_the_rule(client, store, doc, rule):
    store.bring.tools = FakeTools(rendered(deployment(name="ok"), doc))
    plan = client.post("/v1/deploy/helm/plan", headers=OWNER, json={
        "app_id": "risky", "chart": "oci://registry.example.test/charts/risky", "version": "0.1.0"}).json()
    assert plan["verdict"] == "blocked" and plan["action_type"] is None
    assert any(p.startswith(rule) for p in plan["problems"]), plan["problems"]
    assert "risky" not in [a["id"] for a in client.get("/v1/apps", headers=OWNER).json()]


def test_helm_output_that_cannot_be_read_is_refused(client, store):
    for text in ("not: [valid", "", "- a list\n- of strings\n", "x" * (bringany.MAX_RENDER_BYTES + 1)):
        store.bring.tools = FakeTools(text)
        plan = client.post("/v1/deploy/helm/plan", headers=OWNER, json={
            "app_id": "odd", "chart": "oci://registry.example.test/c/odd", "version": "1.0.0"}).json()
        assert plan["verdict"] == "blocked" and plan["revision"] is None, text[:20]
    store.bring.tools = FakeTools(fail_render=True)
    plan = client.post("/v1/deploy/helm/plan", headers=OWNER, json={
        "app_id": "odd", "chart": "oci://registry.example.test/c/odd", "version": "1.0.0"}).json()
    assert "chart not found" in plan["problems"][0]


def test_plans_are_owner_only_and_inputs_are_narrow(client, store):
    store.bring.tools = FakeTools(rendered(deployment()))
    helm = {"app_id": "h", "chart": "web", "version": "1.0.0", "repo": "https://charts.example.test"}
    for headers in (ADULT, AGENT):
        assert client.post("/v1/deploy/compose/plan", headers=headers, json={"app_id": "c", "compose": COMPOSE}).status_code == 403
        assert client.post("/v1/deploy/helm/plan", headers=headers, json=helm).status_code == 403
    for change in ({"version": "^1.0"}, {"repo": "http://charts.example.test"}, {"repo": "https://u:x" + "@charts.example.test"},
                   {"chart": "../web"}, {"repo": None}, {"values": "x: 1"}):
        assert client.post("/v1/deploy/helm/plan", headers=OWNER, json={**helm, **change}).status_code == 422, change
    assert client.post("/v1/deploy/helm/plan", headers=OWNER, json={**helm, "app_id": "notes"}).status_code == 409
    assert store.bring.tools.renders == []


def test_box_tool_helpers():
    assert manifest_digest(INDEX) == (INDEX_DIGEST, "application/vnd.oci.image.index.v1+json")
    for raw in ("time=... level=warning\n" + INDEX, "{}", json.dumps({"schemaVersion": 2, "mediaType": "text/html"})):
        with pytest.raises(BoxToolError):
            manifest_digest(raw)
    assert canonical("nginx") == "docker.io/library/nginx:latest"
    assert canonical("louislam/uptime-kuma:2") == "docker.io/louislam/uptime-kuma:2"
    assert canonical("ghcr.io/a/b:1.0") == "ghcr.io/a/b:1.0"
    pin = Pinner(FakeTools())
    assert pin("nginx:1") == (f"docker.io/library/nginx:1@{INDEX_DIGEST}", "")
    assert pin("nginx:1")[0] and pin.resolver.resolved == ["docker.io/library/nginx:1"]  # once per plan
    assert pin("$(id)")[0] is None and pin("a;b")[0] is None
    assert chart_problems("web", "1.0.0", "https://charts.example.test/stable") == []
    assert chart_problems("oci://ghcr.io/org/chart", "v2.0.0-rc.1", None) == []


def test_kube_job_tools_run_hardened_jobs_with_pinned_images():
    class Scanner:
        def __init__(self):
            self.docs = []

        def ensure_namespace(self):
            pass

        def _job_name(self, kind, key):
            return f"{kind}-x"

        def _run_job(self, doc, wait):
            self.docs.append(doc)
            c = doc["spec"]["template"]["spec"]["containers"][0]
            return True, INDEX if c["command"] == ["skopeo"] else rendered(deployment())

    sc = Scanner()
    tools = KubeJobTools(sc)
    assert tools.resolve("docker.io/library/nginx:1") == (INDEX_DIGEST, "application/vnd.oci.image.index.v1+json")
    assert "kind: Deployment" in tools.render("app1", "web", "1.0.0", "https://charts.example.test")
    with pytest.raises(BoxToolError):
        tools.resolve("--help")
    skopeo, helm = (d["spec"]["template"]["spec"] for d in sc.docs)
    assert skopeo["containers"][0]["image"] == bringany.SKOPEO_IMAGE and "@sha256:" in bringany.HELM_IMAGE
    assert skopeo["containers"][0]["args"][-1] == "docker://docker.io/library/nginx:1"
    assert helm["containers"][0]["args"] == ["template", "app1", "web", "--version", "1.0.0", "--namespace", "app-app1",
                                             "--repo", "https://charts.example.test"]
    for spec in (skopeo, helm):
        assert spec["automountServiceAccountToken"] is False and spec["hostNetwork"] is False
        sec = spec["containers"][0]["securityContext"]
        assert sec["runAsNonRoot"] and sec["readOnlyRootFilesystem"] and sec["capabilities"] == {"drop": ["ALL"]}


def test_plan_facts_name_what_runs_the_ports_and_the_storage():
    files = {
        "manifests/a.yaml": yaml.safe_dump(deployment("db", "ghcr.io/example/db@" + DIGEST)),
        "manifests/b.yaml": yaml.safe_dump({"apiVersion": "v1", "kind": "PersistentVolumeClaim", "metadata": {"name": "data"},
                                            "spec": {"resources": {"requests": {"storage": "5Gi"}}}}),
        "manifests/c.yaml": yaml.safe_dump({**SERVICE, "spec": {"type": "NodePort", "ports": [{"port": 5432}, {"port": "x"}]}}),
        "manifests/d.yaml": "{ not: [valid",
        "manifests/kustomization.yaml": yaml.safe_dump({"kind": "Kustomization"}),
        "onemind.app.yaml": yaml.safe_dump({"kind": "App"}),
    }
    facts = bringany.plan_facts(files)
    assert [(w["kind"], w["name"], w["image"].startswith("ghcr.io/example/db@")) for w in facts["workloads"]] == [("Deployment", "db", True)]
    assert facts["storage"] == [{"name": "data", "size": "5Gi"}]
    assert facts["services"] == [{"name": "web", "type": "NodePort", "ports": [5432]}]
    assert bringany.plan_facts({}) == {"workloads": [], "services": [], "storage": []}


def test_one_step_image_install_pins_scans_and_waits_for_one_owner_approval(client, clock, executor, store):
    """Founder 2026-12-06, "one-step image installs": paste an image name, get the plan, request the install."""
    tools = store.bring.tools = FakeTools()
    r = client.post("/v1/deploy/image/plan", headers=OWNER, json={"image": "ghcr.io/example/status_page:2.0", "port": 3001})
    assert r.status_code == 200, r.text
    plan = r.json()
    assert (plan["source"], plan["app_id"], plan["verdict"], plan["action_type"]) == ("image", "status-page", "ready", "app.install")
    pinned = f"ghcr.io/example/status_page:2.0@{INDEX_DIGEST}"
    assert tools.resolved == ["ghcr.io/example/status_page:2.0"] and store.image_scanner.seen == [[pinned]]
    assert plan["facts"]["workloads"][0]["image"] == pinned and plan["facts"]["workloads"][0]["ports"] == [3001]
    assert any("One-step install of the image" in n for n in plan["notes"])
    assert not executor.calls  # planning installs nothing
    action = request(client, clock, "app.install", {"app_id": "status-page"}, headers=OWNER)
    assert action.status_code == 201 and action.json()["state"] == "awaiting_approval" and not executor.calls


def test_one_step_image_install_keeps_the_owner_gate_and_refuses_odd_names(client, store):
    store.bring.tools = FakeTools()
    for headers in (ADULT, AGENT):
        assert client.post("/v1/deploy/image/plan", headers=headers, json={"image": "nginx:1.27"}).status_code == 403
    for bad in ({"image": "https://evil.example/x"}, {"image": "nginx 1.27"}, {"image": "../etc:1"},
                {"image": "nginx:1.27", "port": 0}, {"image": "nginx:1.27", "app_id": "Bad_Id"}, {"image": "nginx:1.27", "privileged": True}):
        assert client.post("/v1/deploy/image/plan", headers=OWNER, json=bad).status_code == 422, bad
    assert client.post("/v1/deploy/image/plan", headers=OWNER, json={"image": "nginx:1.27", "app_id": "notes"}).status_code == 409
    assert store.bring.tools.resolved == []
    # A box that cannot pin the tag never installs it unpinned: the plan is blocked with I-01.
    store.bring.tools = FakeTools(fail_resolve=True)
    plan = client.post("/v1/deploy/image/plan", headers=OWNER, json={"image": "nginx:1.27"}).json()
    assert plan["verdict"] == "blocked" and "I-01" in {x["rule"] for x in plan["refusals"]}


def test_image_app_ids_are_dns_labels():
    assert bringany.image_app_id("nginx") == "nginx"
    assert bringany.image_app_id("docker.io/library/nginx:1.27") == "nginx"
    assert bringany.image_app_id("ghcr.io/acme/Uptime_Kuma@sha256:" + "a" * 64) == "uptime-kuma"
    assert bringany.image_app_id("ghcr.io/acme/2fauth:1") == "fauth"
    assert bringany.image_app_id("ghcr.io/acme/123:1") == "app"
