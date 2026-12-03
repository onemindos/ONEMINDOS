# SPDX-License-Identifier: Apache-2.0
from pathlib import Path

from conftest import ADULT, OWNER

from onemind_core.spaces import SpacesDocument, default_spaces
from onemind_core.starter_kit import load_kit

REPO = Path(__file__).resolve().parents[2]
PATH = "/v1/starter-kit"


def test_kit_names_only_real_market_apps():
    kit = load_kit()
    assert kit.apps
    for app in kit.apps:
        assert (REPO / "apps" / app.id / "onemind.app.yaml").is_file(), app.id


def test_kit_layouts_fit_the_default_spaces_and_hold_no_records():
    kit = load_kit()
    document = default_spaces().model_dump()
    document["spaces"] += [space.model_dump() for space in kit.spaces]
    SpacesDocument.model_validate(document)  # unique ids, within the 10 Space limit
    assert all(not space.saved_layouts for space in kit.spaces)
    assert {tab for space in kit.spaces for slot in space.slots for tab in slot.tabs} <= {
        "installed", "files", "approvals", "market", "activity"}


def test_kit_lists_only_apps_the_catalog_offers_and_installs_nothing(client):
    got = client.get(PATH, headers=OWNER)
    assert got.status_code == 200, got.text
    body = got.json()
    catalog = {a["id"]: a for a in client.get("/v1/apps", headers=OWNER).json()}
    assert body["apps"], "the fixture catalog carries uptime-kuma, which the kit offers"
    for app in body["apps"]:
        assert app["id"] in catalog
        assert app["status"] == catalog[app["id"]]["status"] == "not_installed"
        assert app["installed"] is False
    assert {a["id"] for a in body["apps"]} < {a.id for a in load_kit().apps}
    assert client.get("/v1/actions", headers=OWNER).json() == []


def test_kit_needs_a_sign_in_and_never_saves_spaces(client):
    assert client.get(PATH).status_code == 401
    assert client.get(PATH, headers=ADULT).status_code == 200
    assert client.get("/v1/me/spaces", headers=ADULT).json()["updated_at"] is None
