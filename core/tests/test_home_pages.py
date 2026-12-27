# SPDX-License-Identifier: Apache-2.0

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

from conftest import ADULT, AGENT, GUEST, OWNER, action_body
from files_support import audit_events, fc, files_root, files_settings, upload  # noqa: F401 (pytest fixtures)
from onemind_core.files.access import NONE
from onemind_core.home import HomeService
from onemind_core.home_pages import HomePagesDocument, HomePagesStore
from onemind_core.store import migrate, registered_schemas
from test_home import PATH as V3, put as put_v3
from test_identity import csrf, idc, setup_owner  # noqa: F401 (pytest fixture)
from test_self_service_write_scope import anon, bearer, mint

PATH = "/v1/me/home/pages"


def save(client, before, pages, headers=ADULT):
    return client.put(PATH, headers={**headers, "If-Match": before.headers["etag"]}, json=pages)


def card(card_id, x, y, **fields):
    return {"id": card_id, "x": x, "y": y, "width": 3, "height": 2, "size": "regular", **fields}


def text_card(card_id, x, y):
    return card(card_id, x, y, content={"kind": "text", "title": "Fixture note", "value": "Sample text"})


def set_v3_widgets(client, widgets, headers=ADULT):
    before = client.get(V3, headers=headers)
    return put_v3(client, headers, {**before.json(), "widgets": widgets}, before.headers["etag"])


def test_old_twelve_widgets_join_twelve_typed_cards_without_moving_them(client):
    first = client.get(PATH, headers=ADULT)
    assert first.status_code == 200 and first.json()["initialised"] is False
    typed = [text_card(f"typed-{n}", n % 4 * 3, 30 + n // 4 * 2) for n in range(12)]
    draft = first.json()
    draft["pages"][0]["cards"] = typed
    modern = save(client, first, draft)
    assert modern.status_code == 200, modern.text
    before = modern.json()["pages"][0]["cards"]

    widgets = [{"id": f"sys:legacy-{n:02}", "size": "regular"} for n in range(12)]
    assert set_v3_widgets(client, widgets).status_code == 200
    merged = client.get(PATH, headers=ADULT)
    assert merged.status_code == 200
    cards = merged.json()["pages"][0]["cards"]
    assert cards[:12] == before
    assert [entry["id"] for entry in cards[12:]] == [entry["id"] for entry in widgets]
    assert [(entry["x"], entry["y"], entry["width"], entry["height"]) for entry in cards[12:]] == [
        (n % 3 * 4, n // 3 * 3, 4, 3) for n in range(12)
    ]
    assert save(client, modern, draft).status_code == 412

    resized = [{**widget, "size": "large"} for widget in reversed(widgets)]
    assert set_v3_widgets(client, resized).status_code == 200
    same = client.get(PATH, headers=ADULT)
    assert same.json() == merged.json()
    assert same.headers["etag"] == merged.headers["etag"]

    assert set_v3_widgets(client, resized[:-1]).status_code == 200
    after_removal = client.get(PATH, headers=ADULT).json()["pages"][0]["cards"]
    assert after_removal[:12] == before
    assert widgets[0]["id"] not in {entry["id"] for entry in after_removal}


def test_modern_positions_and_sizes_do_not_write_v3_without_membership_changes(client):
    first = client.get(PATH, headers=ADULT)
    payload = first.json()
    payload["pages"][0]["cards"] = [card("sys:activity", 3, 9), card("sys:settings", 8, 30)]
    created = save(client, first, payload)
    assert created.status_code == 200, created.text
    original_v3 = client.get(V3, headers=ADULT)
    assert [w["id"] for w in original_v3.json()["widgets"]] == ["sys:activity", "sys:settings"]
    raw_before = HomeService(client.app.state.gateway.db).stored("adult")
    payload = created.json()
    payload["pages"][0]["cards"][0].update(x=0, width=6, size="large")
    moved = save(client, created, payload)
    assert moved.status_code == 200, moved.text
    assert moved.json()["pages"][0]["cards"][0]["width"] == 6
    assert HomeService(client.app.state.gateway.db).stored("adult") == raw_before
    assert client.get(V3, headers=ADULT).headers["etag"] == original_v3.headers["etag"]


def test_stale_page_writes_reapply_independent_edits_and_same_card_change(client):
    first = client.get(PATH, headers=ADULT)
    pages = first.json()
    pages["pages"][0]["cards"] = [text_card("one", 0, 0), text_card("two", 6, 0)]
    initial = save(client, first, pages)
    assert initial.status_code == 200
    alice, bob = initial.json(), initial.json()
    alice["pages"][0]["cards"][0]["y"] = 3
    bob["pages"][0]["cards"][1]["y"] = 9
    saved = save(client, initial, alice)
    assert saved.status_code == 200
    assert save(client, initial, bob).status_code == 412
    latest = client.get(PATH, headers=ADULT)
    reapplied = latest.json()
    reapplied["pages"][0]["cards"][1]["y"] = 9
    assert save(client, latest, reapplied).status_code == 200

    next_view = client.get(PATH, headers=ADULT)
    latest_edit = next_view.json()
    latest_edit["pages"][0]["cards"][0]["y"] = 7
    assert save(client, next_view, latest_edit).status_code == 200
    assert save(client, next_view, reapplied).status_code == 412
    fresh = client.get(PATH, headers=ADULT)
    next_edit = fresh.json()
    next_edit["pages"][0]["cards"][0]["y"] = 8
    result = save(client, fresh, next_edit)
    assert [entry["y"] for entry in result.json()["pages"][0]["cards"]] == [8, 9]


def test_only_one_store_writer_can_commit_pages_and_widget_membership(client, clock):
    store = HomePagesStore(client.app.state.gateway.db)
    doc, revision, widgets, _ = store.get("adult")
    candidates = []
    for suffix in ("one", "two"):
        payload = doc.model_dump()
        payload["pages"][0]["cards"] = [
            card(f"sys:{suffix}", 0, 0), text_card(f"typed-{suffix}", 6, 0),
        ]
        candidates.append(HomePagesDocument.model_validate(payload))

    with ThreadPoolExecutor(max_workers=2) as pool:
        won = list(pool.map(lambda candidate: store.save("adult", candidate, revision, widgets, clock()), candidates))
    assert sum(won) == 1
    pages, next_revision, actual_widgets, _ = store.get("adult")
    assert (pages, next_revision) == (candidates[won.index(True)], revision + 1)
    assert [widget.id for widget in actual_widgets] == [pages.pages[0].cards[0].id]


def test_pages_keep_gaps_and_validate_geometry_person_and_etag(client):
    first = client.get(PATH, headers=ADULT)
    assert client.get(PATH, headers=AGENT).status_code == 403
    assert client.get(PATH).status_code == 401
    assert client.put(PATH, headers=ADULT, json=first.json()).status_code == 428
    assert save(client, first, first.json(), GUEST).status_code == 412
    draft = first.json()
    personal = {"id": "family", "name": "Family", "cards": [text_card("last", 9, 512)]}
    draft["pages"].append(personal)
    for field, bad in (("x", 10), ("y", 513), ("width", 2), ("height", 13), ("x", True), ("y", 2.5)):
        invalid = deepcopy(draft)
        invalid["pages"][1]["cards"][0][field] = bad
        assert save(client, first, invalid).status_code == 422
    overlapping = deepcopy(draft)
    overlapping["pages"][1]["cards"].append(text_card("overlap", 8, 512))
    assert save(client, first, overlapping).status_code == 422
    saved = save(client, first, draft)
    assert saved.status_code == 200, saved.text
    assert saved.json()["pages"][1]["cards"][0]["y"] == 512
    assert client.get(PATH, headers=OWNER).json()["pages"] == [{"id": "home", "name": "Home", "cards": []}]
    emptied = saved.json()
    emptied["pages"][1]["cards"] = []
    assert save(client, saved, emptied).status_code == 200
    after = client.get(PATH, headers=ADULT).json()
    assert after["initialised"] is True and after["pages"][1]["cards"] == []


def test_offline_widget_is_kept_in_v3_and_hidden_target_cannot_be_added(client, clock):
    install = client.post("/v1/actions", headers=OWNER, json=action_body(clock, app_id="whoami"))
    assert client.post(f"/v1/actions/{install.json()['id']}/approve", headers=OWNER).json()["state"] == "succeeded"
    seeded = set_v3_widgets(client, [{"id": "app:whoami", "size": "large"}])
    assert seeded.status_code == 200
    first = client.get(PATH, headers=ADULT)
    draft = first.json()
    assert (draft["pages"][0]["cards"][0]["width"], draft["pages"][0]["cards"][0]["height"]) == (8, 5)
    draft["pages"][0]["cards"].append(card("known-app", 8, 5, reference={"kind": "app", "id": "whoami"}))
    live = save(client, first, draft)
    assert live.status_code == 200, live.text

    gateway = client.app.state.gateway
    original = gateway.disabled_apps
    gateway.disabled_apps = lambda: set(original()) | {"whoami"}
    empty = client.get(PATH, headers=ADULT)
    offline, reference = empty.json()["pages"][0]["cards"]
    assert offline["id"] == "app:whoami" and offline["unavailable"] is True
    assert reference["unavailable"] is True and reference["reference"] is None
    kept = save(client, empty, empty.json())
    assert kept.status_code == 200, kept.text
    assert kept.json()["pages"][0]["cards"][0] == offline
    assert HomeService(gateway.db).stored("adult")["widgets"] == [{"id": "app:whoami", "size": "large"}]
    update = kept.json()
    update["pages"][0]["cards"].append(card("new-hidden", 8, 8, reference={"kind": "app", "id": "whoami"}))
    assert save(client, kept, update).status_code == 422
    assert not any(entry["unavailable"] for entry in HomePagesStore(gateway.db).get("adult")[0].model_dump()["pages"][0]["cards"])
    replacement = kept.json()
    replacement["pages"][0]["cards"][0] = text_card("replacement", 0, 0)
    removed = save(client, kept, replacement)
    assert removed.status_code == 200, removed.text
    assert [entry["id"] for entry in removed.json()["pages"][0]["cards"]] == ["replacement", "known-app"]
    assert HomeService(gateway.db).stored("adult")["widgets"] == []


def test_personal_page_accepts_twenty_four_cards_and_rejects_an_extra_one(client):
    first = client.get(PATH, headers=ADULT)
    draft = first.json()
    draft["pages"].append({"id": "work", "name": "Work", "cards": [
        text_card(f"item-{n}", n % 4 * 3, n // 4 * 2) for n in range(24)
    ]})
    saved = save(client, first, draft)
    assert saved.status_code == 200, saved.text
    too_many = saved.json()
    too_many["pages"][1]["cards"].append(text_card("extra", 0, 20))
    assert save(client, saved, too_many).status_code == 422
    assert client.get(PATH, headers=ADULT).json() == saved.json()


def test_older_database_schema_leaves_pages_and_current_v3_membership_intact(client, clock):
    initial = client.get(PATH, headers=ADULT)
    draft = initial.json()
    draft["pages"][0]["cards"] = [card("sys:activity", 3, 9), text_card("plain", 6, 20)]
    saved = save(client, initial, draft)
    assert saved.status_code == 200, saved.text
    store = HomePagesStore(client.app.state.gateway.db)
    doc, revision, _, _ = store.get("adult")
    known_to_old = [schema for schema in registered_schemas() if schema.feature != "home_pages"]
    migrate(store.db.engine, schemas=known_to_old, now=clock())
    assert set_v3_widgets(client, [{"id": "sys:settings", "size": "regular"}]).status_code == 200
    assert store.get("adult")[:2] == (doc, revision)
    cards = client.get(PATH, headers=ADULT).json()["pages"][0]["cards"]
    assert [entry["id"] for entry in cards] == ["plain", "sys:settings"]
    assert (cards[0]["x"], cards[0]["y"]) == (6, 20)
    assert (cards[1]["x"], cards[1]["y"]) == (0, 0)


def test_file_cards_check_the_existing_person_scope_on_write_and_open(fc):
    location = {"root": "home:adult", "path": "/example.txt"}
    assert upload(fc, ADULT, location["root"], "/", "example.txt", b"synthetic fixture").status_code == 204
    first = fc.get(PATH, headers=ADULT)
    draft = first.json()
    draft["pages"][0]["cards"] = [card(
        "private-file", 0, 0, reference={"kind": "file", "location": location}
    )]
    assert save(fc, first, draft).status_code == 200
    assert fc.get("/v1/files/download", headers=ADULT, params=location).status_code == 200
    assert fc.get("/v1/files/download", headers=GUEST, params=location).status_code == 403
    before = fc.get(PATH, headers=GUEST)
    assert before.json()["pages"][0]["cards"] == []
    error = save(fc, before, draft, GUEST)
    assert error.status_code == 422 and error.json()["reason"] == "unknown_item"
    assert fc.get(PATH, headers=GUEST).json() == before.json()


def test_unavailable_file_card_get_does_not_emit_a_denial(fc, settings, monkeypatch):
    location = {"root": "home:adult", "path": "/example.txt"}
    assert upload(fc, ADULT, location["root"], "/", "example.txt", b"synthetic fixture").status_code == 204
    first = fc.get(PATH, headers=ADULT)
    draft = first.json()
    draft["pages"][0]["cards"] = [card("private-file", 0, 0, reference={"kind": "file", "location": location})]
    assert save(fc, first, draft).status_code == 200
    service = fc.app.state.files_service
    monkeypatch.setattr(service, "access", lambda *_args, **_kwargs: NONE)
    before = settings.audit_path.read_bytes()
    latest = fc.get(PATH, headers=ADULT)
    item = latest.json()["pages"][0]["cards"][0]
    assert item["unavailable"] is True and item["reference"] is None
    assert settings.audit_path.read_bytes() == before
    count = len(audit_events(settings))
    for _ in range(2):
        latest = save(fc, latest, latest.json())
        assert latest.status_code == 200, latest.text
        assert latest.json()["pages"][0]["cards"][0] == item
    assert [event["event"] for event in audit_events(settings)[count:]] == ["home.pages.updated"] * 2
    before = settings.audit_path.read_bytes()
    assert fc.get("/v1/files/download", headers=ADULT, params=location).status_code == 403
    assert settings.audit_path.read_bytes() != before


def test_known_settings_and_screens_keep_scope_and_builtin_availability(client):
    first = client.get(PATH, headers=OWNER)
    draft = first.json()
    draft["pages"][0]["cards"] = [card(f"entry-{ident}", x, 0, reference={"kind": kind, "id": ident})
                                  for x, kind, ident in [(0, "settings", "users"), (3, "screen", "network"),
                                                          (6, "settings", "backups"), (9, "screen", "another-screen")]]
    saved = save(client, first, draft, OWNER)
    assert saved.status_code == 200, saved.text
    assert all(not entry["unavailable"] for entry in saved.json()["pages"][0]["cards"])

    adult = client.get(PATH, headers=ADULT)
    users = adult.json()
    users["pages"][0]["cards"] = [card("users-ref", 0, 0, reference={"kind": "settings", "id": "users"})]
    assert save(client, adult, users).status_code == 422

    gateway = client.app.state.gateway
    before = gateway.disabled_apps
    gateway.disabled_apps = lambda: set(before()) | {"notes"}
    notes = saved.json()
    notes["pages"][0]["cards"] = [card("notes-ref", 0, 0, reference={"kind": "screen", "id": "notes"})]
    assert save(client, saved, notes, OWNER).status_code == 422


def test_only_a_persons_own_sign_in_or_a_full_token_opens_the_pages(idc):  # noqa: F811
    """The contract names the scope "*": a token for some things reads and writes no personal pages."""
    setup_owner(idc)
    limited = mint(idc, ["instance:read", "nodes:read", "notifications:write"], name="limited")
    full = mint(idc, ["*"], name="full")
    own = idc.get(PATH)
    assert own.status_code == 200
    etag = {"If-Match": own.headers["etag"]}

    outside = anon(idc)
    for answer in (outside.get(PATH, headers=bearer(limited)),
                   outside.put(PATH, headers={**bearer(limited), **etag}, json=own.json())):
        assert answer.status_code == 403 and answer.json()["reason"] == "session_required"
    assert idc.get(PATH).headers["etag"] == own.headers["etag"]  # nothing was written

    assert outside.get(PATH, headers=bearer(full)).status_code == 200
    assert idc.put(PATH, headers={**csrf(idc), **etag}, json=own.json()).status_code == 200


def test_the_same_save_sent_twice_writes_once(client):
    """Why PUT takes no Idempotency-Key: the first save uses up the If-Match, so a repeat changes nothing."""
    before = client.get(PATH, headers=ADULT)
    pages = {"pages": [{**before.json()["pages"][0], "cards": [text_card("text:once", 0, 0)]}]}
    first = save(client, before, pages)
    assert first.status_code == 200
    again = save(client, before, pages)
    assert again.status_code == 412 and again.json()["reason"] == "etag_mismatch"
    after = client.get(PATH, headers=ADULT)
    assert after.headers["etag"] == first.headers["etag"] and after.json() == first.json()
