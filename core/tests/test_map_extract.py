# SPDX-License-Identifier: Apache-2.0
"""Region packs cut from a planet PMTiles source: bbox math, signed area catalogue, and real `pmtiles extract`.

The extract tests run the real go-pmtiles binary on the committed fixture (a local file, so no network is
used). They skip when neither `pmtiles` nor `go-pmtiles` is installed; the bbox and catalogue tests always run.
"""
import base64
import hashlib
import json
import shutil
from collections import namedtuple
from pathlib import Path

import pytest
from conftest import AGENT, OWNER, action_body, make_client
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from onemind_core.geo import map_extract, map_packs
from onemind_core.geo.map_packs import MapSettings

PLANET = Path(__file__).parent / "fixtures" / "roads.pmtiles"
PLANET_SHA = hashlib.sha256(PLANET.read_bytes()).hexdigest()
PMTILES = shutil.which("pmtiles") or shutil.which("go-pmtiles")
needs_pmtiles = pytest.mark.skipif(PMTILES is None, reason="go-pmtiles is not installed")
Disk = namedtuple("Disk", "total used free")


def test_bbox_math():
    assert map_extract.parse_bbox("-10,-5.5,10,5.5") == (-10.0, -5.5, 10.0, 5.5)
    assert map_extract.parse_bbox([6, 45.8, 10.5, 47.8]) == (6.0, 45.8, 10.5, 47.8)
    assert map_extract.bbox_arg((6.0, 45.8, 10.5, 47.80000001)) == "6,45.8,10.5,47.8"
    for bad in ("1,2,3", "a,b,c,d", "10,0,-10,5", "0,0,0,5", "0,10,5,10", "-181,0,5,5", "0,-91,5,5",
                "0,0,5,91", "nan,0,5,5", "0,0,inf,5", [1, 2, 3, 4, 5]):
        with pytest.raises(ValueError):
            map_extract.parse_bbox(bad)
    # The antimeridian is refused, not silently wrapped.
    with pytest.raises(ValueError, match="antimeridian"):
        map_extract.parse_bbox("170,-10,-170,10")
    a, b = (1, 2, 3, 4), (1, 2, 3, 4.5)
    assert map_extract.bbox_pack_id(a) == map_extract.bbox_pack_id([1.0, 2.0, 3.0, 4.0])
    assert map_extract.bbox_pack_id(a) != map_extract.bbox_pack_id(b)
    assert map_packs.PACK_ID_PATTERN and __import__("re").fullmatch(map_packs.PACK_ID_PATTERN, map_extract.bbox_pack_id(a))


def test_source_check(tmp_path):
    assert map_extract.check_source(str(PLANET)) == str(PLANET)
    assert map_extract.check_source("https://maps.example.test/planet.pmtiles")
    for bad in (None, "", "http://maps.example.test/p.pmtiles", "https://user:pw@maps.example.test/p",
                "https://maps.example.test/p#x", str(tmp_path / "missing.pmtiles"), str(tmp_path)):
        with pytest.raises(ValueError):
            map_extract.check_source(bad)
    link = tmp_path / "link.pmtiles"
    link.symlink_to(PLANET)
    with pytest.raises(ValueError):
        map_extract.check_source(str(link))


def _sign(tmp_path, key, body):
    public = tmp_path / "regions.pub"
    public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
                                                     serialization.PublicFormat.SubjectPublicKeyInfo))
    catalog = tmp_path / "regions.json"
    data = json.dumps(body).encode()
    catalog.write_bytes(data)
    catalog.with_suffix(".json.sig").write_bytes(base64.b64encode(key.sign(data)))
    return catalog, public


def catalogue(planet_sha=PLANET_SHA, planet_bytes=None):
    return {"schema": "onemind.map.regions/v1", "regions": [],
            "areas": [{"id": "middle", "region": "Middle", "bbox": [-10, -10, 10, 10]}],
            "planet": {"bytes": planet_bytes or PLANET.stat().st_size, "sha256": planet_sha}}


def start(settings, clock, tmp_path, monkeypatch, body, source, binary=PMTILES):
    root = tmp_path / "packs"
    root.mkdir()
    catalog, public = _sign(tmp_path, Ed25519PrivateKey.generate(), body)
    monkeypatch.setattr(map_packs.MapPacks, "_usage", staticmethod(lambda _: Disk(10**9, 0, 10**9)))
    monkeypatch.setattr(map_packs, "_open_download", lambda _: pytest.fail("extraction must not download"))
    cfg = MapSettings(root, catalog, public, planet_source=source, pmtiles_bin=binary or "pmtiles")
    return make_client(settings, clock, sections={**settings.sections, "map": cfg}), root, catalog


def extract(client, clock, params, key, headers=AGENT):
    body = action_body(clock, type_="map.pack.extract", key=key)
    body["params"] = params
    return client.post("/v1/actions", json=body, headers=headers)


def approve(client, response):
    assert response.status_code == 201, response.text
    action = f"/v1/actions/{response.json()['id']}/approve"
    assert client.post(action, headers=AGENT).status_code == 403
    return client.post(action, headers=OWNER).json()


@needs_pmtiles
def test_custom_box_from_local_planet_needs_owner_and_no_network(settings, clock, tmp_path, monkeypatch):
    ctx, root, _ = start(settings, clock, tmp_path, monkeypatch, catalogue(), str(PLANET))
    with ctx as client:
        client.app.state.actions.spawn = lambda fn: fn()
        offered = extract(client, clock, {"bbox": [-5, -5, 5, 5]}, "box")
        plan = client.get(f"/v1/actions/{offered.json()['id']}", headers=OWNER).json()["plan"]
        assert "checked, not signed" in plan["summary"] and "local planet file" in plan["summary"]
        assert str(PLANET) not in json.dumps(plan)
        assert list(root.iterdir()) == []
        done = approve(client, offered)
        assert done["state"] == "succeeded", done
        pack_id = map_extract.bbox_pack_id([-5, -5, 5, 5])
        archive = root / pack_id / "archive.pmtiles"
        rows = client.get("/v1/map/packs", headers=OWNER).json()["packs"]
        assert [(r["id"], r["provenance"], r["bbox"]) for r in rows] == [(pack_id, "extracted", [-5, -5, 5, 5])]
        assert rows[0]["sha256"] == hashlib.sha256(archive.read_bytes()).hexdigest()
        assert client.get(f"/v1/map/packs/{pack_id}/archive", headers=OWNER).content == archive.read_bytes()
        again = extract(client, clock, {"bbox": [-5, -5, 5, 5]}, "box2")
        assert again.status_code == 409 and again.json()["reason"] == "map_pack_exists"


@needs_pmtiles
def test_named_area_from_hash_checked_planet(settings, clock, tmp_path, monkeypatch):
    ctx, _, _ = start(settings, clock, tmp_path, monkeypatch, catalogue(), str(PLANET))
    with ctx as client:
        client.app.state.actions.spawn = lambda fn: fn()
        done = approve(client, extract(client, clock, {"name": "middle", "verify_source": True}, "named"))
        assert done["state"] == "succeeded", done
        row = client.get("/v1/map/packs", headers=OWNER).json()["packs"][0]
        assert (row["id"], row["region"], row["provenance"]) == ("middle", "Middle", "extracted-verified")


@needs_pmtiles
def test_planet_that_does_not_match_the_signed_hash_is_refused(settings, clock, tmp_path, monkeypatch):
    ctx, root, _ = start(settings, clock, tmp_path, monkeypatch, catalogue(planet_sha="0" * 64), str(PLANET))
    with ctx as client:
        client.app.state.actions.spawn = lambda fn: fn()
        done = approve(client, extract(client, clock, {"name": "middle", "verify_source": True}, "bad"))
        assert done["state"] == "failed" and "signed hash" in done["result"]["message"], done
        assert list(root.iterdir()) == []


def test_requests_are_checked_before_anything_runs(settings, clock, tmp_path, monkeypatch):
    ctx, root, catalog = start(settings, clock, tmp_path, monkeypatch, catalogue(), str(PLANET), "no-such-pmtiles")
    with ctx as client:
        cases = [
            ({"name": "middle", "bbox": [0, 0, 1, 1]}, 422), ({}, 422), ({"bbox": [5, 0, 1, 1]}, 422),
            ({"bbox": [170, 0, -170, 1]}, 422), ({"name": "nowhere"}, 404),
        ]
        for i, (params, status) in enumerate(cases):
            assert extract(client, clock, params, f"c{i}").status_code == status, params
        # A tampered catalogue is unavailable, never trusted.
        catalog.write_bytes(catalog.read_bytes().replace(b"Middle", b"Muddle"))
        bad = extract(client, clock, {"name": "middle"}, "tamper")
        assert bad.status_code == 503 and bad.json()["reason"] == "map_catalog_unavailable"
        # A custom box needs no catalogue, so a box with a local planet works with no signed file at all.
        assert extract(client, clock, {"bbox": [0, 0, 1, 1]}, "ok").status_code == 201
        # A missing tool fails the approved job and leaves nothing behind.
        client.app.state.actions.spawn = lambda fn: fn()
        done = approve(client, extract(client, clock, {"bbox": [0, 0, 2, 2]}, "notool"))
        assert done["state"] == "failed" and "not installed" in done["result"]["message"], done
        assert list(root.iterdir()) == []


def test_source_must_be_configured_and_remote_cannot_be_hash_checked(settings, clock, tmp_path, monkeypatch):
    ctx, _, _ = start(settings, clock, tmp_path, monkeypatch, catalogue(), None)
    with ctx as client:
        out = extract(client, clock, {"bbox": [0, 0, 1, 1]}, "unset")
        assert out.status_code == 409 and out.json()["reason"] == "map_source_not_configured"
    (tmp_path / "r").mkdir()
    ctx, _, _ = start(settings, clock, tmp_path / "r", monkeypatch, catalogue(), "https://maps.example.test/p.pmtiles")
    with ctx as client:
        ok = extract(client, clock, {"bbox": [0, 0, 1, 1]}, "remote")
        assert ok.status_code == 201
        plan = client.get(f"/v1/actions/{ok.json()['id']}", headers=OWNER).json()["plan"]
        assert "remote planet source" in plan["summary"] and "maps.example.test" not in json.dumps(plan)
        bad = extract(client, clock, {"bbox": [0, 0, 2, 2], "verify_source": True}, "remote-verify")
        assert bad.status_code == 409 and bad.json()["reason"] == "map_source_unverifiable"
