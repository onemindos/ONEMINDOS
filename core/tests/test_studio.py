# SPDX-License-Identifier: Apache-2.0
import json

import pytest
import yaml

from conftest import ADULT, AGENT, OWNER
from onemind_core.builtin_apps.studio.templates import HTTP_IMAGE
from test_appstore import PassScanner, request

PLAN = "/v1/studio/plan"
TEMPLATES = "/v1/studio/templates"
APP = {"template": "private-web", "app_id": "test-private-web", "name": "My private web service"}


def test_studio_uses_existing_custom_app_scan_catalog_and_approval(client, clock, executor, monkeypatch):
    store = client.app.state.appstore
    scanner = PassScanner()
    store.image_scanner = scanner
    for method in ("resolve_ref", "fetch"):
        monkeypatch.setattr(store.fetcher, method, lambda *a: pytest.fail("Studio must not fetch Git"))
    seen = []
    client.app.state.gateway.events.publish = lambda s, raw: seen.append((s, json.loads(raw)))
    assert client.get(TEMPLATES, headers=ADULT).json()["templates"][0]["image"] == HTTP_IMAGE
    response = client.post(PLAN, headers=OWNER, json=APP)
    assert response.status_code == 200, response.text
    plan = response.json()
    assert (plan["verdict"], plan["revision"], plan["action_type"]) == ("ready", 1, "app.install")
    assert scanner.seen == [[HTTP_IMAGE]]
    assert not executor.calls
    root = store.fetcher.path(store.custom.key(plan["url"]), plan["commit"])
    deployment = yaml.safe_load((root / "manifests/web-deployment.yaml").read_text())
    assert deployment["spec"]["template"]["spec"]["containers"][0]["securityContext"]["runAsUser"] == 101
    assert client.get("/v1/custom-apps/" + APP["app_id"], headers=OWNER).json()["current_revision"] == 1
    assert client.post(PLAN, headers=OWNER, json=APP).json()["revision"] == 1
    planned = next(event for subject, event in seen if subject == "onemind.event.studio.planned")
    assert planned["data"] == {"app_id": APP["app_id"], "revision": 1, "verdict": "ready"}
    action = request(client, clock, "app.install", {"app_id": APP["app_id"]}, headers=AGENT)
    assert action.status_code == 201 and action.json()["state"] == "awaiting_approval"
    assert not executor.calls
    approved = client.post(f"/v1/actions/{action.json()['id']}/approve", headers=OWNER)
    assert approved.status_code == 200 and approved.json()["state"] == "succeeded", approved.text
    assert executor.calls == [("app.install", APP["app_id"])]

    second = client.post(PLAN, headers=OWNER, json=APP | {"name": "Renamed web service"}).json()
    assert (second["verdict"], second["revision"], second["action_type"]) == ("ready", 2, "app.update")
    update = request(client, clock, "app.update", {"app_id": APP["app_id"]}, headers=OWNER)
    assert update.status_code == 201, update.text
    applied = client.post(f"/v1/actions/{update.json()['id']}/approve", headers=OWNER)
    assert applied.status_code == 200 and applied.json()["state"] == "succeeded", applied.text
    rollback = client.post(f"/v1/custom-apps/{APP['app_id']}/rollback", headers=OWNER, json={})
    assert rollback.status_code == 200 and rollback.json()["to_revision"] == 1, rollback.text


def test_studio_reports_real_scan_failure_and_restricts_plan_inputs(client):
    class Scanner:
        name = "test-blocked"

        def scan(self, images):
            assert images == [HTTP_IMAGE]
            return "fail", "scan refused the template image"

    client.app.state.appstore.image_scanner = Scanner()
    assert client.post(PLAN, headers=ADULT, json=APP).status_code == 403
    for changes in ({"url": "https://git.example.test/unexpected"}, {"template": "remote"}, {"app_id": "../bad"}):
        assert client.post(PLAN, headers=OWNER, json=APP | changes).status_code == 422
    assert client.post(PLAN, headers=OWNER, json=APP | {"app_id": "notes"}).status_code == 409
    plan = client.post(PLAN, headers=OWNER, json=APP).json()
    assert plan["verdict"] == "blocked" and plan["action_type"] is None
    assert "scan refused the template image" in plan["problems"][0]
    assert APP["app_id"] not in [app["id"] for app in client.get("/v1/apps", headers=OWNER).json()]
    out = client.post("/mcp", headers={**AGENT, "Accept": "application/json, text/event-stream"}, json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "list_studio_templates", "arguments": {}},
    }).json()
    assert out["result"]["structuredContent"]["templates"] == client.get(TEMPLATES, headers=OWNER).json()["templates"]
