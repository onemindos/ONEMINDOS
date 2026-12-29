# SPDX-License-Identifier: Apache-2.0
import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from conftest import ADULT, AGENT, GUEST, OWNER
from onemind_core.app import create_app
from onemind_core.auth import Principal
from onemind_core.spaces import SpacesRow, SpacesStore, default_spaces

PATH = "/v1/me/spaces"


def save(client, headers, document, etag):
    return client.put(PATH, headers={**headers, "If-Match": etag}, json=document)


def test_defaults_saved_per_person_and_reload(client, settings, clock):
    first = client.get(PATH, headers=ADULT)
    assert first.status_code == 200
    assert first.headers["cache-control"] == "no-store"
    doc = first.json()
    # Overview stays in the document so the rollback slot can read a saved copy.
    assert [space["id"] for space in doc["spaces"]] == ["desktop", "overview", "work", "system", "health", "apps"]
    assert doc["active_space_id"] == "desktop"
    assert doc["updated_at"] is None

    doc["active_space_id"] = "work"
    doc["spaces"][2]["name"] = "Personal workspace"
    doc["spaces"][2]["slots"][0]["active_tab"] = 1
    saved = save(client, ADULT, doc, first.headers["etag"])
    assert saved.status_code == 200, saved.text
    assert saved.headers["etag"] != first.headers["etag"]
    assert saved.json()["updated_at"]
    with TestClient(create_app(settings, clock=clock)) as restarted:
        restored = restarted.get(PATH, headers=ADULT)
        assert restored.json() == saved.json()
        assert restored.headers["etag"] == saved.headers["etag"]
        assert restarted.get(PATH, headers=OWNER).json()["active_space_id"] == "desktop"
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
    assert first.json()["spaces"][2]["saved_layouts"] == []
    assert first.json()["spaces"][2]["active_layout_id"] is None
    doc = first.json()
    doc["spaces"][2].update(saved_layouts=[layout(), layout("incident", name="Incident")],
                            active_layout_id="monitor", display_id="Connector:DP-1")
    saved = save(client, ADULT, doc, first.headers["etag"])
    assert saved.status_code == 200, saved.text
    restored = saved.json()["spaces"][2]
    assert restored["saved_layouts"] == doc["spaces"][2]["saved_layouts"]
    assert restored["active_layout_id"] == "monitor"

    # Legacy clients can still rename or reorder the Space without losing its new fields.
    old = saved.json()
    old["spaces"][2]["name"] = "Work renamed"
    for field in ("saved_layouts", "active_layout_id", "display_id"):
        del old["spaces"][2][field]
    old["spaces"][2], old["spaces"][3] = old["spaces"][3], old["spaces"][2]
    legacy_save = save(client, ADULT, old, saved.headers["etag"])
    assert legacy_save.status_code == 200, legacy_save.text

    with TestClient(create_app(settings, clock=clock)) as restarted:
        again = restarted.get(PATH, headers=ADULT)
        assert again.json()["spaces"][3] == {**restored, "name": "Work renamed"}
        assert restarted.get(PATH, headers=OWNER).json()["spaces"][2]["saved_layouts"] == []
        change = again.json()
        work = change["spaces"][3]
        del work["saved_layouts"]
        work.update(active_layout_id="incident", display_id=None)
        selected = save(restarted, ADULT, change, again.headers["etag"])
        assert selected.status_code == 200, selected.text
        assert selected.json()["spaces"][3]["active_layout_id"] == "incident"
        assert selected.json()["spaces"][3]["display_id"] is None
        change = selected.json()
        change["spaces"][3]["saved_layouts"] = []
        del change["spaces"][3]["active_layout_id"]
        cleared = save(restarted, ADULT, change, selected.headers["etag"])
        assert cleared.status_code == 200, cleared.text
        assert cleared.json()["spaces"][3]["saved_layouts"] == []
        assert cleared.json()["spaces"][3]["active_layout_id"] is None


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


def test_desktop_first_view_is_stable_and_supports_legacy_writes(client):
    first = client.get(PATH, headers=GUEST)
    doc = first.json()
    desktop = doc["spaces"][0]
    assert (desktop["id"], desktop["kind"], desktop["name"], desktop["slots"]) == ("desktop", "desktop", "Desktop", [])
    again = client.get(PATH, headers=GUEST)
    assert (again.json(), again.headers["etag"]) == (doc, first.headers["etag"])
    with client.app.state.gateway.db.session() as session:
        assert session.query(SpacesRow).count() == 0
    desktop["saved_layouts"] = [layout(windows=[window(f"/market/app-{n}") for n in range(8)])]
    doc["display_pins"] = {"DP-1": "desktop"}
    saved = save(client, GUEST, doc, first.headers["etag"])
    assert saved.status_code == 200, saved.text
    assert saved.json()["spaces"] == doc["spaces"]
    assert saved.json()["display_pins"] == doc["display_pins"]
    assert saved.json()["active_space_id"] == "desktop"

    # The system before this one must still read what is stored: it wants Overview first and refuses a key it does not know.
    with client.app.state.gateway.db.session() as session:
        kept = session.query(SpacesRow).one().doc
    assert kept["spaces"] == [doc["spaces"][1], doc["spaces"][0], *doc["spaces"][2:]]
    assert set(kept) == {"version", "active_space_id", "spaces"}

    old = saved.json()
    old["spaces"][0], old["spaces"][1] = old["spaces"][1], old["spaces"][0]
    assert old["spaces"][0]["id"] == "overview"
    round_trip = save(client, GUEST, old, saved.headers["etag"])
    assert round_trip.status_code == 200, round_trip.text
    assert round_trip.json()["spaces"] == doc["spaces"]
    with client.app.state.gateway.db.session() as session:
        stored = session.query(SpacesRow).one()
        assert stored.doc["spaces"] == old["spaces"]

    invalid = round_trip.json()
    invalid["spaces"] = [space for space in invalid["spaces"] if space["id"] != "overview"]
    assert save(client, GUEST, invalid, round_trip.headers["etag"]).status_code == 422


def test_child_desktop_keeps_the_restricted_system_panels(client):
    gateway = client.app.state.gateway
    client.app.dependency_overrides[gateway.principal] = lambda: Principal("child-fixture", "person", "child")
    first = client.get(PATH)
    assert first.status_code == 200
    assert first.json()["active_space_id"] == "desktop"
    system = next(space for space in first.json()["spaces"] if space["id"] == "system")
    assert system["slots"] == [{"tabs": ["activity", "settings"], "active_tab": 0}]
    assert save(client, {}, first.json(), first.headers["etag"]).status_code == 200


@pytest.mark.parametrize("replaceable", [True, False])
def test_full_legacy_spaces_only_yield_an_untouched_unpinned_starter(client, clock, replaceable):
    store = SpacesStore(client.app.state.gateway.db)
    doc = default_spaces("adult")
    by_id = {space.id: space for space in doc.spaces}
    by_id["home"].name = "My own Home"
    by_id["system"].slots[0].active_tab = 1
    by_id["health"].name = "My health"
    by_id["work"].name = "My work"
    doc.active_space_id = "work"
    doc.display_pins = {} if replaceable else {"DP-1": "apps"}
    doc.spaces.extend(by_id["home"].model_copy(update={"id": f"custom-{n}"}) for n in range(4))
    stored = store.save("adult", doc, clock(), 0)
    result = client.get(PATH, headers=ADULT)
    ids = [space["id"] for space in result.json()["spaces"]]
    assert len(ids) == 10
    assert ids[0] == ("desktop" if replaceable else "overview")
    assert ("apps" in ids) is not replaceable
    assert result.json()["active_space_id"] == "work"
    assert result.json()["display_pins"] == doc.display_pins
    assert [space for space in result.json()["spaces"] if space["id"] != "desktop"] == [
        space.model_dump() for space in doc.spaces if not replaceable or space.id != "apps"
    ]
    assert store.get("adult") == (stored, 1)
    again = client.get(PATH, headers=ADULT)
    assert again.headers["etag"] == result.headers["etag"]
    assert again.json() == result.json()


@pytest.mark.parametrize("collision", [False, True])
def test_legacy_starters_keep_their_content_and_a_personal_desktop_id(client, clock, collision):
    store = SpacesStore(client.app.state.gateway.db)
    document = default_spaces("adult")
    if collision:
        document.spaces.append(document.spaces[0].model_copy(update={"id": "desktop", "name": "Custom panels"}))
        document.active_space_id = "desktop"
    stored = store.save("adult", document, clock(), 0)
    got = client.get(PATH, headers=ADULT).json()
    assert got["active_space_id"] == "desktop"
    remaining = got["spaces"] if collision else got["spaces"][1:]
    assert remaining == [space.model_dump() for space in document.spaces]
    assert store.get("adult") == (stored, 1)


@pytest.mark.parametrize(("count", "status"), [(9, 200), (40, 200), (41, 500)])
def test_historical_reads_and_current_write_cap(client, clock, count, status):
    gateway = client.app.state.gateway
    store = SpacesStore(gateway.db)
    doc = default_spaces("adult")
    store.save("adult", doc, clock(), 0)
    first = client.get(PATH, headers=ADULT)
    submitted = first.json()
    windows = [window(f"/market/app-{n}") for n in range(count)]
    historical = layout(windows=windows)
    submitted["spaces"][2]["saved_layouts"] = [historical]
    assert save(client, ADULT, submitted, first.headers["etag"]).status_code == 422
    with gateway.db.session.begin() as session:
        row = session.get(SpacesRow, "adult")
        raw = doc.model_dump(exclude={"updated_at", "display_pins", "classic_desktop"})
        item = next(space for space in raw["spaces"] if space["id"] == submitted["spaces"][2]["id"])
        item["saved_layouts"] = [historical]
        row.doc = raw
    with TestClient(client.app, raise_server_exceptions=False) as guarded:
        restored = guarded.get(PATH, headers=ADULT)
        assert restored.status_code == status
    if status != 200:
        return

    base = restored.json()
    tag = restored.headers["etag"]
    assert base["active_space_id"] == "desktop"
    assert base["spaces"][2]["saved_layouts"] == [historical]
    for bad in ("edit-window", "copy-space", "rename-layout", "invalid-id", "displace-with-nine"):
        update = restored.json()
        space = update["spaces"][2]
        if bad == "edit-window":
            space["saved_layouts"][0]["windows"][0]["minimised"] = False
        elif bad == "copy-space":
            update["spaces"][3]["saved_layouts"] = [historical]
        elif bad == "rename-layout":
            space["saved_layouts"][0]["id"] = "another"
        elif bad == "invalid-id":
            space["saved_layouts"][0]["id"] = "../monitor"
        else:
            space["saved_layouts"] = [layout(f"other-{n}") for n in range(9)]
        assert save(client, ADULT, update, tag).status_code == 422, bad
        assert client.get(PATH, headers=ADULT).json() == base

    for mode in ("unchanged", "omitted-field", "omitted-layout"):
        update = restored.json()
        update["spaces"][2]["wallpaper"] = "signal"
        if mode == "omitted-field":
            del update["spaces"][2]["saved_layouts"]
        if mode == "omitted-layout":
            update["spaces"][2]["saved_layouts"] = [layout("other")]
        kept = save(client, ADULT, update, restored.headers["etag"])
        assert kept.status_code == 200, kept.text
        assert kept.json()["spaces"][2]["saved_layouts"][0] == historical
        assert kept.json()["spaces"][2]["wallpaper"] == "signal"
        assert save(client, ADULT, update, restored.headers["etag"]).status_code == 412
        restored = client.get(PATH, headers=ADULT)
        assert restored.json() == kept.json()
