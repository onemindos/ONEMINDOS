# SPDX-License-Identifier: Apache-2.0
"""UMB-P07 (#144): /v1/me/home is one document per person, kept on the hub."""
import json

from fastapi.testclient import TestClient

from conftest import ADULT, AGENT, OWNER
from onemind_core.app import create_app

PATH = "/v1/me/home"


def put(client, headers, body, etag):
    return client.put(PATH, headers={**headers, "If-Match": etag}, json=body)


def test_defaults_then_save_survives_restart(client, settings, clock):
    first = client.get(PATH, headers=ADULT)
    assert first.status_code == 200
    doc = first.json()
    assert doc["layout"] == "desktop" and doc["appearance"]["theme"] == "system" and doc["updated_at"] is None
    assert first.headers["etag"].startswith('"') and first.headers["cache-control"] == "no-store"

    doc["appearance"].update(theme="dark", wallpaper="om-dusk-02", density="compact")
    saved = put(client, ADULT, doc, first.headers["etag"])
    assert saved.status_code == 200, saved.text
    assert saved.json()["appearance"]["theme"] == "dark" and saved.json()["updated_at"]
    assert saved.headers["etag"] != first.headers["etag"]

    # A "new browser" (new client) and a restarted gateway both see it: nothing lives in a browser.
    with TestClient(create_app(settings, clock=clock)) as restarted:
        again = restarted.get(PATH, headers=ADULT).json()
        assert again["appearance"] == saved.json()["appearance"]


def test_save_contract_requires_if_match(client):
    operation = client.app.openapi()["paths"][PATH]["put"]
    headers = {p["name"]: p for p in operation.get("parameters", []) if p["in"] == "header"}
    assert "If-Match" in headers
    assert headers["If-Match"]["required"] is True
    assert headers["If-Match"]["schema"]["type"] == "string"
    for status in ("412", "428"):
        assert operation["responses"][status]["content"]["application/json"]["schema"]["$ref"] == "#/components/schemas/ErrorBody"


def test_if_match_is_required_and_checked(client):
    etag = client.get(PATH, headers=ADULT).headers["etag"]
    body = client.get(PATH, headers=ADULT).json()
    missing = client.put(PATH, headers=ADULT, json=body)
    assert missing.status_code == 428 and missing.json()["reason"] == "precondition_required"
    stale = put(client, ADULT, body, '"0000"')
    assert stale.status_code == 412 and stale.json()["error"] == "stale_precondition"
    body["appearance"]["theme"] = "dark"
    assert put(client, ADULT, body, etag).status_code == 200
    # The same ETag again is now stale: the second writer must read first.
    body["appearance"]["theme"] = "light"
    assert put(client, ADULT, body, etag).status_code == 412


def test_each_person_has_their_own(client):
    adult = client.get(PATH, headers=ADULT)
    body = adult.json()
    body["appearance"]["theme"] = "dark"
    assert put(client, ADULT, body, adult.headers["etag"]).status_code == 200
    assert client.get(PATH, headers=OWNER).json()["appearance"]["theme"] == "system"


def test_agents_have_no_home(client):
    assert client.get(PATH, headers=AGENT).status_code == 403
    assert client.get(PATH).status_code == 401


def test_owner_dock_always_starts_with_approvals(client):
    got = client.get(PATH, headers=OWNER)
    body = got.json()
    assert body["dock"][0] == "sys:approvals"
    body["dock"] = ["sys:apps", "sys:settings"]
    saved = put(client, OWNER, body, got.headers["etag"])
    assert saved.json()["dock"] == ["sys:approvals", "sys:apps", "sys:settings"]
    adult = client.get(PATH, headers=ADULT).json()
    assert adult["dock"] == []  # only owners get Approvals forced


def test_dashboard_layout_and_dock_round_trip_without_changing_the_legacy_widgets(client):
    initial = client.get(PATH, headers=OWNER)
    doc = initial.json()
    doc["widgets"] = [{"id": "sys:activity", "size": "regular"}]
    doc["dashboard_layout"] = {"version": 1, "widgets": [{"id": "w-backups", "kind": "backups", "size": "S"}], "pinned": []}
    doc["dock"] = ["sys:files"]
    doc["dock_customized"] = True
    saved = put(client, OWNER, doc, initial.headers["etag"])
    assert saved.status_code == 200, saved.text
    assert saved.json()["dock"] == ["sys:approvals", "sys:files"]
    assert saved.json()["dashboard_layout"]["widgets"][0]["size"] == "S"
    assert put(client, OWNER, doc, initial.headers["etag"]).status_code == 412

    older_client = saved.json()
    del older_client["dashboard_layout"], older_client["dock_customized"]
    older_client["appearance"]["theme"] = "dark"
    updated = put(client, OWNER, older_client, saved.headers["etag"])
    assert updated.status_code == 200, updated.text
    assert updated.json()["dashboard_layout"] == saved.json()["dashboard_layout"]
    assert updated.json()["dock_customized"] is True
    assert updated.json()["widgets"] == doc["widgets"]
    assert client.get(PATH, headers=ADULT).json()["dashboard_layout"] is None


def test_dashboard_layout_rejects_invalid_tiles_and_hidden_app_targets(client):
    initial = client.get(PATH, headers=ADULT)
    doc = initial.json()
    doc["dashboard_layout"] = {
        "widgets": [{"id": "example", "kind": "app", "size": "L", "appId": "no-such-app", "widgetId": "example"}],
        "pinned": [],
    }
    assert put(client, ADULT, doc, initial.headers["etag"]).json()["reason"] == "unknown_item"
    doc["dashboard_layout"]["widgets"][0]["size"] = "wide"
    assert put(client, ADULT, doc, initial.headers["etag"]).status_code == 422


def test_older_home_write_keeps_tiles_and_pins_for_a_temporarily_hidden_app(client):
    initial = client.get(PATH, headers=ADULT)
    app_id = client.get("/v1/apps", headers=ADULT).json()[0]["id"]
    layout = {"version": 1, "widgets": [
        {"id": "app-tile", "kind": "app", "size": "M", "appId": app_id, "widgetId": "status"},
    ], "pinned": [app_id]}
    saved = put(client, ADULT, {**initial.json(), "dashboard_layout": layout}, initial.headers["etag"])
    assert saved.status_code == 200, saved.text
    filters = client.app.state.gateway.app_filters

    def hidden(request, principal, item):
        return item != app_id

    filters.append(hidden)
    try:
        filtered = client.get(PATH, headers=ADULT)
        assert filtered.json()["dashboard_layout"] == {"version": 1, "widgets": [], "pinned": []}
        old_client = filtered.json()
        old_client.pop("dashboard_layout")
        old_client["appearance"]["theme"] = "dark"
        written = put(client, ADULT, old_client, filtered.headers["etag"])
        assert written.status_code == 200, written.text
        assert written.json()["dashboard_layout"] == filtered.json()["dashboard_layout"]
        # Today's client also sends an unrelated change with the filtered layout it read.
        echoed = written.json()
        echoed["appearance"]["theme"] = "light"
        assert put(client, ADULT, echoed, written.headers["etag"]).status_code == 200
    finally:
        filters.remove(hidden)
    again = client.get(PATH, headers=ADULT).json()
    assert again["dashboard_layout"] == saved.json()["dashboard_layout"]
    assert again["appearance"]["theme"] == "light"


def test_unknown_app_is_refused_and_limits_hold(client):
    got = client.get(PATH, headers=ADULT)
    etag = got.headers["etag"]
    base = got.json()
    bad = put(client, ADULT, {**base, "dock": ["app:no-such-app"]}, etag)
    assert bad.status_code == 422 and bad.json()["reason"] == "unknown_item"
    assert put(client, ADULT, {**base, "dock": [f"sys:s{i}" for i in range(9)]}, etag).status_code == 422
    assert put(client, ADULT, {**base, "widgets": [{"id": f"sys:w{i}"} for i in range(13)]}, etag).status_code == 422
    assert put(client, ADULT, {**base, "dock": ["javascript:alert(1)"]}, etag).status_code == 422
    assert put(client, ADULT, {**base, "shortcuts": []}, etag).status_code == 422  # not supported yet
    assert put(client, ADULT, {**base, "appearance": {**base["appearance"], "wallpaper": "../x"}}, etag).status_code == 422


def test_a_real_app_can_be_pinned(client):
    got = client.get(PATH, headers=ADULT)
    ids = [a["id"] for a in client.get("/v1/apps", headers=ADULT).json()]
    assert ids
    body = {**got.json(), "dock": [f"app:{ids[0]}"]}
    saved = put(client, ADULT, body, got.headers["etag"])
    assert saved.status_code == 200 and saved.json()["dock"] == [f"app:{ids[0]}"]


def test_write_is_audited_with_field_names_only(client, settings):
    got = client.get(PATH, headers=ADULT)
    body = got.json()
    body["appearance"]["wallpaper"] = "om-secret-name"
    assert put(client, ADULT, body, got.headers["etag"]).status_code == 200
    records = [json.loads(line) for line in settings.audit_path.read_text().splitlines()]
    event = next(e for e in records if e["event"] == "home.updated")
    assert event["principal"]["id"] == "adult" and event["data"] == {"changed": ["appearance"]}
    assert "om-secret-name" not in settings.audit_path.read_text()


def test_personal_links_are_saved_pinned_and_audited_without_values(client, settings):
    got = client.get(PATH, headers=ADULT)
    assert got.json()["links"] == []
    link = {"id": "docs", "name": "Family wiki", "url": "https://wiki.example.org/start?x=1", "icon": "book"}
    body = {**got.json(), "links": [link], "dock": ["link:docs"], "grid": {"order": ["link:docs"], "hidden": []}}
    saved = put(client, ADULT, body, got.headers["etag"])
    assert saved.status_code == 200, saved.text
    assert saved.json()["links"] == [link] and saved.json()["dock"] == ["link:docs"]
    assert client.get(PATH, headers=ADULT).json()["grid"]["order"] == ["link:docs"]
    # Links are per person: another person neither sees it nor can pin it.
    other = client.get(PATH, headers=OWNER)
    assert other.json()["links"] == []
    refused = put(client, OWNER, {**other.json(), "dock": ["link:docs"]}, other.headers["etag"])
    assert refused.status_code == 422 and refused.json()["reason"] == "unknown_item"
    log = settings.audit_path.read_text()
    assert "Family wiki" not in log and "wiki.example.org" not in log
    event = [json.loads(x) for x in log.splitlines() if "home.updated" in x][-1]
    assert "links" in event["data"]["changed"]


def test_link_addresses_must_be_plain_https(client):
    got = client.get(PATH, headers=ADULT)
    etag, base = got.headers["etag"], got.json()
    for url in ["http://example.org", "javascript:alert(1)", "JAVASCRIPT:alert(1)", "data:text/html,x", "//example.org",
                "https://", "ftp://example.org", "https://name:secret" + chr(64) + "example.org", "https://exa mple.org",
                "https://example.org/\nx", "https://example.org:99999", "https:example.org", "https://" + "a" * 2050]:
        r = put(client, ADULT, {**base, "links": [{"id": "x", "name": "X", "url": url}]}, etag)
        assert r.status_code == 422, url
    ok = put(client, ADULT, {**base, "links": [{"id": "x", "name": "X", "url": "https://example.org"}]}, etag)
    assert ok.status_code == 200 and ok.json()["links"][0]["icon"] is None


def test_link_shape_and_limits(client):
    got = client.get(PATH, headers=ADULT)
    etag, base = got.headers["etag"], got.json()
    good = {"id": "a", "name": "A", "url": "https://example.org"}
    assert put(client, ADULT, {**base, "links": [good, good]}, etag).status_code == 422  # duplicate id
    assert put(client, ADULT, {**base, "links": [{**good, "name": ""}]}, etag).status_code == 422
    assert put(client, ADULT, {**base, "links": [{**good, "name": "x" * 61}]}, etag).status_code == 422
    assert put(client, ADULT, {**base, "links": [{**good, "id": "../x"}]}, etag).status_code == 422
    assert put(client, ADULT, {**base, "links": [{**good, "icon": "<b>"}]}, etag).status_code == 422
    assert put(client, ADULT, {**base, "links": [{**good, "extra": 1}]}, etag).status_code == 422
    many = [{**good, "id": f"l{i}"} for i in range(51)]
    assert put(client, ADULT, {**base, "links": many}, etag).status_code == 422
    # A pinned link that the same save removes is refused, not silently kept.
    assert put(client, ADULT, {**base, "links": [], "dock": ["link:a"]}, etag).status_code == 422


def test_removing_a_link_drops_it_from_a_stored_dock(client):
    got = client.get(PATH, headers=ADULT)
    link = {"id": "a", "name": "A", "url": "https://example.org"}
    one = put(client, ADULT, {**got.json(), "links": [link], "dock": ["link:a"]}, got.headers["etag"])
    assert one.status_code == 200
    two = put(client, ADULT, {**one.json(), "links": [], "dock": []}, one.headers["etag"])
    assert two.status_code == 200 and two.json()["links"] == [] and two.json()["dock"] == []


def test_recent_is_shared_only_by_the_same_person_and_survives_old_clients(client, settings, clock):
    old = client.get(PATH, headers=ADULT).json()
    old.pop("recent", None)  # A client built before FD-03 knows nothing about that field.
    first = client.get(PATH, headers=ADULT)
    assert first.json()["recent"] == []
    app_id = client.get("/v1/apps", headers=ADULT).json()[0]["id"]
    recent = [f"app:{app_id}", "sys:files"]
    saved = put(client, ADULT, {**old, "recent": recent + recent}, first.headers["etag"])
    assert saved.status_code == 200, saved.text
    assert saved.json()["recent"] == recent
    assert put(client, ADULT, old, first.headers["etag"]).status_code == 412
    with TestClient(create_app(settings, clock=clock)) as other:
        latest = other.get(PATH, headers=ADULT)
        assert latest.json()["recent"] == recent
        assert other.get(PATH, headers=OWNER).json()["recent"] == []
        old["appearance"]["theme"] = "dark"
        rewritten = put(other, ADULT, old, latest.headers["etag"])
        assert rewritten.status_code == 200 and rewritten.json()["recent"] == recent
        bad = put(other, ADULT, {**rewritten.json(), "recent": ["app:no-such-app"]}, rewritten.headers["etag"])
        assert bad.status_code == 422 and bad.json()["reason"] == "unknown_item"
        other.app.state.gateway.app_filters.append(lambda request, principal, item: item != app_id)
        filtered = other.get(PATH, headers=ADULT)
        assert filtered.json()["recent"] == ["sys:files"]
        refused = put(other, ADULT, {**filtered.json(), "recent": recent}, filtered.headers["etag"])
        assert refused.status_code == 422 and refused.json()["reason"] == "unknown_item"


def test_home_accepts_twelve_widgets_and_rejects_thirteen(client):
    first = client.get(PATH, headers=ADULT)
    widgets = [{"id": f"sys:widget{i}", "size": "regular"} for i in range(13)]
    saved = put(client, ADULT, {**first.json(), "widgets": widgets[:12]}, first.headers["etag"])
    assert saved.status_code == 200 and saved.json()["widgets"] == widgets[:12]
    assert put(client, ADULT, {**saved.json(), "widgets": widgets}, saved.headers["etag"]).status_code == 422


def test_two_devices_cannot_commit_different_edits_to_one_home_revision(client, clock):
    service = client.app.state.home
    home = client.get(PATH, headers=ADULT).json()
    assert service.save("two-devices", home, clock(), None)
    revision = service.stored("two-devices")["updated_at"]
    first = service.save("two-devices", {**home, "recent": ["sys:files"]}, clock(), revision)
    assert first is not None
    # Both handlers passed their initial HTTP precondition before either committed.
    assert service.save("two-devices", home, clock(), revision) is None
    assert service.stored("two-devices")["recent"] == ["sys:files"]
