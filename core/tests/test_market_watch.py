# SPDX-License-Identifier: Apache-2.0
"""Market 2.0 task 6: the signed catalogue as upstream references, and app updates the box proposes from it."""

from datetime import timedelta

import yaml

from conftest import ADULT, AGENT, OWNER, write_scan
from onemind_core.appstore.upstream import MarketWatchSettings, split_ref
from test_appstore import run

APP = "uptime-kuma"
IMAGE = "docker.io/louislam/uptime-kuma:2.0.0@sha256:" + "b" * 64
DEPLOYMENT = {"apiVersion": "apps/v1", "kind": "Deployment", "metadata": {"name": "web"}, "spec": {"template": {"spec": {
    "containers": [{"name": "web", "image": IMAGE}]}}}}


def add_image(settings, app_id=APP):
    mdir = settings.apps_dir / app_id / "manifests"
    (mdir / "web.yaml").write_text(yaml.safe_dump(DEPLOYMENT))
    (mdir / "kustomization.yaml").write_text(yaml.safe_dump({"resources": ["web.yaml"]}))


def bump(settings, version="2.1.0", app_id=APP):
    path = settings.apps_dir / app_id / "onemind.app.yaml"
    doc = yaml.safe_load(path.read_text())
    doc["metadata"]["version"] = version
    path.write_text(yaml.safe_dump(doc))


def updates(client, headers=OWNER):
    r = client.get("/v1/market/updates", headers=headers)
    assert r.status_code == 200, r.text
    return {u["app_id"]: u for u in r.json()}


def test_catalogue_lists_only_signed_apps_with_their_upstream_references(client, settings):
    add_image(settings)
    rows = {r["id"]: r for r in client.get("/v1/market/catalogue", headers=ADULT).json()}
    kuma = rows[APP]
    assert kuma["signed_by"] == "image" and kuma["bundle_sha256"].startswith("sha256:")
    assert kuma["images"] == [{"ref": "docker.io/louislam/uptime-kuma", "tag": "2.0.0", "digest": "sha256:" + "b" * 64}]
    assert "broken" not in rows and "wrong-folder" not in rows  # invalid manifests never reach it


def test_an_update_in_the_signed_catalogue_is_proposed_and_waits_for_the_owner(client, clock, executor, settings):
    assert run(client, clock, "app.install", {"app_id": APP}).json()["state"] == "succeeded"
    assert APP not in updates(client)  # runs what the catalogue offers
    bump(settings)
    cand = updates(client)[APP]
    assert (cand["verdict"], cand["from_version"], cand["to_version"], cand["action_id"]) == ("ready", "2.0.2", "2.1.0", None)
    assert cand["from_bundle"] != cand["to_bundle"]
    executor.calls.clear()
    out = client.post("/v1/market/updates/propose", headers=OWNER).json()
    assert [f["app_id"] for f in out["filed"]] == [APP]
    action = client.get(f"/v1/actions/{out['filed'][0]['action_id']}", headers=OWNER).json()
    assert (action["type"], action["state"]) == ("app.update", "awaiting_approval")
    assert action["requested_by"]["id"] == "automation:market-watch" and not executor.calls  # requested, never approved
    assert updates(client)[APP]["action_id"] == action["id"]
    again = client.post("/v1/market/updates/propose", headers=OWNER).json()
    assert again["filed"] == [] and again["skipped"] == [{"app_id": APP, "reason": "already_requested"}]
    denied = client.post(f"/v1/actions/{action['id']}/deny", headers=OWNER)
    assert denied.status_code == 200, denied.text
    assert client.post("/v1/market/updates/propose", headers=OWNER).json()["skipped"] == [
        {"app_id": APP, "reason": "proposed_before"}]  # a denied update is not filed again for the same bytes


def test_an_app_without_a_fresh_passing_scan_is_listed_but_never_proposed(client, clock, settings):
    run(client, clock, "app.install", {"app_id": APP})
    bump(settings)
    write_scan(settings.apps_dir / APP, clock.now - timedelta(days=9))
    cand = updates(client)[APP]
    assert cand["verdict"] == "blocked" and cand["reason"]
    out = client.post("/v1/market/updates/propose", headers=OWNER).json()
    assert out["filed"] == [] and out["skipped"][0]["app_id"] == APP
    write_scan(settings.apps_dir / APP, clock.now - timedelta(days=1), result="fail")
    assert updates(client)[APP]["verdict"] == "blocked"
    write_scan(settings.apps_dir / APP, clock.now - timedelta(days=1))
    path = settings.apps_dir / APP / "onemind.app.yaml"
    doc = yaml.safe_load(path.read_text())
    doc["metadata"]["tier"] = "blocked"
    path.write_text(yaml.safe_dump(doc))
    assert "tier blocked" in updates(client)[APP]["reason"]


def test_only_the_owner_files_proposals_and_agents_read_through_mcp(client, clock, settings):
    run(client, clock, "app.install", {"app_id": APP})
    bump(settings)
    for headers in (ADULT, AGENT):
        assert client.post("/v1/market/updates/propose", headers=headers).status_code == 403
    out = client.post("/mcp", headers={**AGENT, "Accept": "application/json, text/event-stream"}, json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "market_updates", "arguments": {}}}).json()
    rows = out["result"]["structuredContent"]["updates"]
    assert [r["app_id"] for r in rows] == [APP] and rows[0]["verdict"] == "ready"
    out = client.post("/mcp", headers={**AGENT, "Accept": "application/json, text/event-stream"}, json={
        "jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "market_catalogue", "arguments": {}}}).json()
    assert APP in [r["id"] for r in out["result"]["structuredContent"]["apps"]]


def test_helpers_and_settings():
    assert split_ref(IMAGE) == {"ref": "docker.io/louislam/uptime-kuma", "tag": "2.0.0", "digest": "sha256:" + "b" * 64}
    assert split_ref("localhost:5000/a@sha256:" + "c" * 64)["tag"] is None
    MarketWatchSettings().validate()
    MarketWatchSettings(interval_s=0).validate()
    for bad in (MarketWatchSettings(interval_s=10), MarketWatchSettings(first_delay_s=-1)):
        try:
            bad.validate()
        except ValueError:
            continue
        raise AssertionError(f"{bad} accepted")
