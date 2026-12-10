# SPDX-License-Identifier: Apache-2.0
import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from conftest import ADULT, AGENT, GUEST, OWNER
from onemind_core.app import create_app
from onemind_core.spaces import LEGACY_SPACES, MAX_SPACES, DisplayPinsRow, SpacesRow, SpacesStore

PATH = "/v1/me/spaces"


def save(client, headers, document, etag):
    return client.put(PATH, headers={**headers, "If-Match": etag}, json=document)


def test_defaults_saved_per_person_and_reload(client, settings, clock):
    first = client.get(PATH, headers=ADULT)
    assert first.status_code == 200
    assert first.headers["cache-control"] == "no-store"
    doc = first.json()
    assert [space["id"] for space in doc["spaces"]] == ["overview", "home", "work", "system", "health", "apps"]
    assert doc["active_space_id"] == "overview"
    assert doc["updated_at"] is None

    doc["active_space_id"] = "work"
    doc["spaces"][2]["name"] = "Personal workspace"
    doc["spaces"][2]["slots"][0]["active_tab"] = 1
    del doc["max_spaces"]
    for space in doc["spaces"]:
        del space["group"]
    saved = save(client, ADULT, doc, first.headers["etag"])
    assert saved.status_code == 200, saved.text
    assert saved.headers["etag"] != first.headers["etag"]
    assert saved.json()["updated_at"]
    with TestClient(create_app(settings, clock=clock)) as restarted:
        restored = restarted.get(PATH, headers=ADULT)
        assert restored.json() == saved.json()
        assert restored.headers["etag"] == saved.headers["etag"]
        assert restarted.get(PATH, headers=OWNER).json()["active_space_id"] == "overview"
    event = next(json.loads(line) for line in settings.audit_path.read_text().splitlines() if "spaces.updated" in line)
    assert event["data"] == {"revision": 1}


def test_person_auth_and_strong_precondition(client):
    first = client.get(PATH, headers=ADULT)
    doc, revision = first.json(), first.headers["etag"]
    assert client.get(PATH).status_code == 401
    assert client.get(PATH, headers=AGENT).status_code == 403
    assert save(client, AGENT, doc, revision).status_code == 403

    missing = client.put(PATH, headers=ADULT, json=doc)
    assert (missing.status_code, missing.json()["reason"]) == (428, "precondition_required")
    for match in ("*", f"W/{revision}", '"wrong"'):
        assert save(client, ADULT, doc, match).status_code == 412

    # Identical contents are still a new revision. An ambiguous retry must not write twice.
    assert save(client, ADULT, doc, revision).status_code == 200
    assert save(client, ADULT, doc, revision).status_code == 412


@pytest.mark.parametrize(("headers", "layout", "tabs"), [
    (OWNER, "main-two", [["control-hub", "settings"], ["updates", "backups", "activity"], ["machines"]]),
    (ADULT, "main-two", [["control-hub", "settings"], ["updates", "backups", "activity"], ["machines"]]),
    (GUEST, "one", [["activity", "settings"]]),
])
def test_system_space_uses_registered_panels_for_the_persons_role(client, headers, layout, tabs):
    response = client.get(PATH, headers=headers)
    assert response.status_code == 200
    system = next(space for space in response.json()["spaces"] if space["id"] == "system")
    assert system["layout"] == layout
    assert [slot["tabs"] for slot in system["slots"]] == tabs


def test_system_space_keeps_a_saved_layout(client):
    before = client.get(PATH, headers=OWNER)
    document = before.json()
    system = next(space for space in document["spaces"] if space["id"] == "system")
    system.update(name="My box", layout="one", slots=[{"tabs": ["backups", "activity"], "active_tab": 1}])
    saved = save(client, OWNER, document, before.headers["etag"])
    assert saved.status_code == 200, saved.text
    restored = next(space for space in client.get(PATH, headers=OWNER).json()["spaces"] if space["id"] == "system")
    assert restored == system


@pytest.mark.parametrize("bad", [
    {"active_space_id": "missing"},
    {"version": 2},
    {"person_id": "someone-else"},
    {"spaces": []},
])
def test_document_validation(client, bad):
    first = client.get(PATH, headers=OWNER)
    assert save(client, OWNER, {**first.json(), **bad}, first.headers["etag"]).status_code == 422


def test_grouped_spaces_extend_legacy_storage_without_breaking_rollback(client):
    first = client.get(PATH, headers=ADULT)
    doc = first.json()
    work = doc["spaces"][2]
    work["group"] = "  Workshop  "
    for i in range(len(doc["spaces"]), MAX_SPACES):
        doc["spaces"].append({**work, "id": f"space-{i}", "group": "Projects"})
    last = f"space-{MAX_SPACES - 1}"
    doc.update(active_space_id=last, display_pins={"expansion": last, "desk": "work"}, max_spaces=10)
    saved = save(client, ADULT, doc, first.headers["etag"])
    assert saved.status_code == 200, saved.text
    assert saved.json()["max_spaces"] == MAX_SPACES
    assert saved.json()["active_space_id"] == last
    assert saved.json()["spaces"][2]["group"] == "Workshop"
    reloaded = client.get(PATH, headers=ADULT)
    assert reloaded.json() == saved.json()
    assert reloaded.headers["etag"] == saved.headers["etag"]

    over = saved.json()
    over["spaces"].append({**work, "id": "over-limit"})
    assert save(client, ADULT, over, saved.headers["etag"]).status_code == 422

    old_editor = saved.json()
    del old_editor["spaces"][2]["group"]
    kept = save(client, ADULT, old_editor, saved.headers["etag"])
    assert kept.status_code == 200, kept.text
    assert kept.json()["spaces"][2]["group"] == "Workshop"

    # Simulate a previous slot editing the original JSON and leaving unknown tables alone.
    with client.app.state.gateway.db.session.begin() as session:
        row = session.query(SpacesRow).one()
        base = {**row.doc, "spaces": [dict(space) for space in row.doc["spaces"]]}
        assert len(base["spaces"]) == LEGACY_SPACES
        assert base["active_space_id"] == "overview"
        assert "max_spaces" not in base
        assert all("group" not in space for space in base["spaces"])
        assert session.query(DisplayPinsRow).one().pins == {"desk": "work"}
        base["active_space_id"] = "work"
        base["spaces"][2]["name"] = "Renamed during rollback"
        row.doc = base
        row.revision += 1

    restored = client.get(PATH, headers=ADULT).json()
    assert len(restored["spaces"]) == MAX_SPACES
    assert restored["spaces"][2]["name"] == "Renamed during rollback"
    assert restored["spaces"][2]["group"] == "Workshop"
    assert restored["spaces"][-1]["id"] == last
    assert restored["spaces"][-1]["group"] == "Projects"
    assert restored["display_pins"] == {"expansion": last, "desk": "work"}
    assert restored["active_space_id"] == "work"


@pytest.mark.parametrize("bad", [
    {"name": "\n"},
    {"split": 0.99},
    {"wallpaper": "https://example.org/image"},
    {"slots": [{"tabs": ["files"], "active_tab": 1}]},
    {"slots": [{"tabs": ["https://example.org"], "active_tab": 0}]},
    {"slots": [{"tabs": ["files"], "active_tab": 0}] * 2},
])
def test_space_layout_validation(client, bad):
    first = client.get(PATH, headers=OWNER)
    doc = first.json()
    doc["spaces"][2].update(bad)
    assert save(client, OWNER, doc, first.headers["etag"]).status_code == 422


def test_one_writer_wins_the_database_revision(client, clock):
    store = SpacesStore(client.app.state.gateway.db)
    with ThreadPoolExecutor(max_workers=2) as pool:
        for revision in (0, 1):
            current, observed = store.get("space-test-person")
            assert observed == revision
            outcomes = list(pool.map(lambda space: store.save(
                "space-test-person", current.model_copy(update={"active_space_id": space}), clock(), observed
            ), ("home", "system")))
            assert sum(outcome is not None for outcome in outcomes) == 1
            assert store.get("space-test-person") == (next(outcome for outcome in outcomes if outcome is not None), revision + 1)


def test_display_pins_are_personal_validated_and_compatible_with_old_writes(client):
    before = client.get(PATH, headers=ADULT)
    pins = {"DP-1": "health", "wall-hdmi": "work"}
    doc = {**before.json(), "display_pins": pins}
    saved = save(client, ADULT, doc, before.headers["etag"])
    assert saved.status_code == 200, saved.text
    assert client.get(PATH, headers=ADULT).json()["display_pins"] == pins
    assert client.get(PATH, headers=OWNER).json()["display_pins"] == {}
    with client.app.state.gateway.db.session() as session:
        rows = session.query(SpacesRow).all()
        assert len(rows) == 1
        assert "display_pins" not in rows[0].doc

    for bad in ({"desk": "missing"}, {"../desk": "home"}, {f"display-{i}": "home" for i in range(17)}):
        assert save(client, ADULT, {**doc, "display_pins": bad}, saved.headers["etag"]).status_code == 422

    older = {k: v for k, v in saved.json().items() if k != "display_pins"}
    older["spaces"] = [space for space in older["spaces"] if space["id"] != "work"]
    revised = save(client, ADULT, older, saved.headers["etag"])
    assert revised.status_code == 200, revised.text
    assert revised.json()["display_pins"] == {"DP-1": "health"}
    assert save(client, ADULT, older, saved.headers["etag"]).status_code == 412

    editor = revised.json()
    editor["spaces"] = [space for space in editor["spaces"] if space["id"] != "health"]
    removed = save(client, ADULT, editor, revised.headers["etag"])
    assert removed.status_code == 200
    assert removed.json()["display_pins"] == {}


def window(path="/market/example-app", **rect):
    return {"path": path, "rect": {"x": 20, "y": 10, "width": 60, "height": 80, **rect},
            "minimised": True, "maximised": False}


def layout(id="monitor", **changes):
    return {"id": id, "name": "Monitor", "kind": "panels", "layout": "main-side", "split": .66,
            "wallpaper": "tide", "slots": [{"tabs": ["map", "files"], "active_tab": 1}],
            "display_id": "Connector:DP-1", "windows": [window()], **changes}


def test_saved_layouts_persist_and_old_clients_preserve_them(client, settings, clock):
    first = client.get(PATH, headers=ADULT)
    assert first.json()["spaces"][1]["saved_layouts"] == []
    assert first.json()["spaces"][1]["active_layout_id"] is None
    doc = first.json()
    doc["spaces"][1].update(saved_layouts=[layout(), layout("incident", name="Incident")],
                            active_layout_id="monitor", display_id="Connector:DP-1")
    saved = save(client, ADULT, doc, first.headers["etag"])
    assert saved.status_code == 200, saved.text
    restored = saved.json()["spaces"][1]
    assert restored["saved_layouts"] == doc["spaces"][1]["saved_layouts"]
    assert restored["active_layout_id"] == "monitor"

    # Legacy clients can still rename or reorder the Space without losing its new fields.
    old = saved.json()
    old["spaces"][1]["name"] = "Home renamed"
    for field in ("saved_layouts", "active_layout_id", "display_id"):
        del old["spaces"][1][field]
    old["spaces"][1], old["spaces"][2] = old["spaces"][2], old["spaces"][1]
    legacy_save = save(client, ADULT, old, saved.headers["etag"])
    assert legacy_save.status_code == 200, legacy_save.text

    with TestClient(create_app(settings, clock=clock)) as restarted:
        again = restarted.get(PATH, headers=ADULT)
        assert again.json()["spaces"][2] == {**restored, "name": "Home renamed"}
        assert restarted.get(PATH, headers=OWNER).json()["spaces"][1]["saved_layouts"] == []
        change = again.json()
        home = change["spaces"][2]
        del home["saved_layouts"]
        home.update(active_layout_id="incident", display_id=None)
        selected = save(restarted, ADULT, change, again.headers["etag"])
        assert selected.status_code == 200, selected.text
        assert selected.json()["spaces"][2]["active_layout_id"] == "incident"
        assert selected.json()["spaces"][2]["display_id"] is None
        change = selected.json()
        change["spaces"][2]["saved_layouts"] = []
        del change["spaces"][2]["active_layout_id"]
        cleared = save(restarted, ADULT, change, selected.headers["etag"])
        assert cleared.status_code == 200, cleared.text
        assert cleared.json()["spaces"][2]["saved_layouts"] == []
        assert cleared.json()["spaces"][2]["active_layout_id"] is None


def test_saved_window_paths_must_be_inert_dashboard_paths(client):
    first = client.get(PATH, headers=OWNER)
    doc = first.json()
    for path in ("/", "//example.invalid", "https://example.invalid", "/files\\unsafe", "/files//unsafe",
                 "/files\n", "/files/..", "/files/%2E%2E", "/files?do=delete", "/files#delete",
                 "/v1/actions/act-example/approve", "/actions/approve", "/AUTH/revoke"):
        doc["spaces"][1]["saved_layouts"] = [layout(windows=[window(path)])]
        denied = save(client, OWNER, doc, first.headers["etag"])
        assert denied.status_code == 422, (path, denied.text)


def test_saved_layout_limits_rectangles_and_references(client):
    first = client.get(PATH, headers=OWNER)
    doc = first.json()
    for saved_layouts in (
        [layout(), layout()],
        [layout(f"layout-{n}") for n in range(10)],
        [layout(layout="one", slots=[{"tabs": ["files"], "active_tab": 0}] * 2)],
        [layout(windows=[window(), window("/market/example-app/")])],
        [layout(windows=[window(f"/market/app-{n}") for n in range(9)])],
        [layout(windows=[window(width=5)])],
        [layout(windows=[window(y=90)])],
        [layout(windows=[window(x=-1)])],
    ):
        doc["spaces"][1]["saved_layouts"] = saved_layouts
        assert save(client, OWNER, doc, first.headers["etag"]).status_code == 422
    doc["spaces"][1].update(saved_layouts=[layout()], active_layout_id="wrong")
    assert save(client, OWNER, doc, first.headers["etag"]).status_code == 422
    del doc["spaces"][1]["saved_layouts"]
    missing = save(client, OWNER, doc, first.headers["etag"])
    assert missing.status_code == 422 and missing.json()["reason"] == "invalid_saved_layout"


def test_spaces_desktop_is_the_default_and_the_classic_choice_is_personal_and_kept_by_old_writers(client, settings, clock):
    first = client.get(PATH, headers=ADULT)
    doc = first.json()
    assert doc["classic_desktop"] is False

    doc["classic_desktop"] = True
    saved = save(client, ADULT, doc, first.headers["etag"])
    assert saved.status_code == 200, saved.text
    assert saved.json()["classic_desktop"] is True
    with TestClient(create_app(settings, clock=clock)) as restarted:
        assert restarted.get(PATH, headers=ADULT).json()["classic_desktop"] is True
        # The choice belongs to the person, not the hub.
        assert restarted.get(PATH, headers=OWNER).json()["classic_desktop"] is False

    # An older client does not send the field: the saved choice stays.
    again = client.get(PATH, headers=ADULT)
    old = {key: value for key, value in again.json().items() if key != "classic_desktop"}
    old["active_space_id"] = "work"
    kept = save(client, ADULT, old, again.headers["etag"])
    assert kept.status_code == 200, kept.text
    assert kept.json()["classic_desktop"] is True

    back = client.get(PATH, headers=ADULT)
    back_doc = {**back.json(), "classic_desktop": False}
    assert save(client, ADULT, back_doc, back.headers["etag"]).json()["classic_desktop"] is False


def test_classic_desktop_takes_only_a_json_boolean(client):
    first = client.get(PATH, headers=ADULT)
    for wrong in ("true", "false", 1, 0, "yes"):
        refused = save(client, ADULT, {**first.json(), "classic_desktop": wrong}, first.headers["etag"])
        assert refused.status_code == 422, wrong
    assert client.get(PATH, headers=ADULT).json()["classic_desktop"] is False
