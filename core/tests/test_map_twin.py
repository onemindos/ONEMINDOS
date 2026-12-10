# SPDX-License-Identifier: Apache-2.0
"""The map twin: the owner's placements of the box and joined machines, and each person's saved Map scenes."""
import json

from fastapi.testclient import TestClient

from conftest import ADULT, AGENT, OWNER
from onemind_core.app import create_app

TWIN = "/v1/map/twin"
SCENES = "/v1/me/map-scenes"
SCENE = {"id": "garage-live", "name": "Garage, live only", "view": "street", "site_id": "home", "floor_id": None,
         "pack_id": None, "hidden_layers": ["machine"], "states": ["live"], "show_sites": False}


def test_owner_places_the_box_and_everyone_who_reads_nodes_sees_it(client, settings, clock):
    assert client.get(TWIN, headers=OWNER).json() == {"places": []}
    put = client.put(f"{TWIN}/places/box", headers=OWNER, json={"lat": 40.7128, "lon": -74.006})
    assert put.status_code == 200, put.text
    assert put.json()["key"] == "box" and put.json()["source"] == "owner"
    assert client.put(f"{TWIN}/places/node:nuc-1", headers=OWNER, json={"lat": 40.7129, "lon": -74.0061}).status_code == 200
    # Placing again replaces; reading is allowed to an adult, and it survives a restart.
    assert client.put(f"{TWIN}/places/box", headers=OWNER, json={"lat": 40.7, "lon": -74.0}).status_code == 200
    assert [(p["key"], p["lat"]) for p in client.get(TWIN, headers=ADULT).json()["places"]] == [("box", 40.7), ("node:nuc-1", 40.7129)]
    with TestClient(create_app(settings, clock=clock)) as restarted:
        assert len(restarted.get(TWIN, headers=OWNER).json()["places"]) == 2
    audit = [json.loads(line) for line in settings.audit_path.read_text().splitlines() if "map.twin_placed" in line]
    assert audit and all("lat" not in json.dumps(e["data"]) for e in audit)  # the position stays out of the log
    assert client.delete(f"{TWIN}/places/node:nuc-1", headers=OWNER).status_code == 204
    assert client.delete(f"{TWIN}/places/node:nuc-1", headers=OWNER).status_code == 404


def test_create_only_placement_preserves_the_position_chosen_first(client):
    url = f"{TWIN}/places/box"
    first = {"lat": 40.7128, "lon": -74.006, "create_only": True}
    saved = client.put(url, headers=OWNER, json=first)
    assert saved.status_code == 200, saved.text
    duplicate = client.put(url, headers=OWNER, json={**first, "lat": 48.86, "lon": 2.35})
    assert duplicate.status_code == 409
    assert duplicate.json()["reason"] == "map_position_exists"
    assert client.get(TWIN, headers=OWNER).json() == {"places": [saved.json()]}


def test_only_the_owner_places_and_only_real_positions_are_taken(client):
    body = {"lat": 40.7, "lon": -74.0}
    assert client.put(f"{TWIN}/places/box", json=body).status_code == 401
    for who in (ADULT, AGENT):
        assert client.put(f"{TWIN}/places/box", headers=who, json=body).status_code == 403
        assert client.delete(f"{TWIN}/places/box", headers=who).status_code == 403
    for bad in ({"lat": 91, "lon": 0}, {"lat": 0, "lon": 181}, {"lat": 0}, {"lat": 0, "lon": 0, "x": 1}, {"lat": "40", "lon": "1"}):
        assert client.put(f"{TWIN}/places/box", headers=OWNER, json=bad).status_code == 422
    assert client.put(f"{TWIN}/places/the-moon", headers=OWNER, json=body).status_code == 422
    assert client.get(TWIN, headers=OWNER).json() == {"places": []}


def test_scenes_belong_to_one_person_and_are_validated(client):
    assert client.get(SCENES, headers=ADULT).json() == {"scenes": []}
    saved = client.put(SCENES, headers=ADULT, json={"scenes": [SCENE]})
    assert saved.status_code == 200, saved.text
    assert client.get(SCENES, headers=ADULT).json() == {"scenes": [SCENE]}
    assert client.get(SCENES, headers=OWNER).json() == {"scenes": []}
    assert client.get(SCENES).status_code == 401
    assert client.get(SCENES, headers=AGENT).status_code == 403
    assert client.put(SCENES, headers=AGENT, json={"scenes": []}).status_code == 403
    for bad in ({"scenes": [SCENE, SCENE]}, {"scenes": [{**SCENE, "view": "globe"}]}, {"scenes": [{**SCENE, "name": " "}]},
                {"scenes": [{**SCENE, "id": "Bad Id"}]}, {"scenes": [{**SCENE, "id": f"s{i}"} for i in range(25)]}, {"scenes": [], "x": 1}):
        assert client.put(SCENES, headers=ADULT, json=bad).status_code == 422
    assert client.put(SCENES, headers=ADULT, json={"scenes": []}).json() == {"scenes": []}
