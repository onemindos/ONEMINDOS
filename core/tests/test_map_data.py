# SPDX-License-Identifier: Apache-2.0
"""OneMap data flow: the catalogue the owner points the box at, the region list, and importing a map file."""
import base64
import hashlib
import io
import json
import struct
from collections import namedtuple
from pathlib import Path

import pytest
from conftest import AGENT, OWNER, action_body, make_client
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from onemind_core.geo import map_import, map_packs
from onemind_core.geo.map_packs import MapSettings

ARCHIVE = (Path(__file__).parent / "fixtures" / "roads.pmtiles").read_bytes()
SHA256 = hashlib.sha256(ARCHIVE).hexdigest()
Disk = namedtuple("Disk", "total used free")
URL = "https://maps.example.test/regions.json"


def pem(key):
    return key.public_key().public_bytes(serialization.Encoding.PEM,
                                         serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def catalogue_bytes(key, region_id="test-region"):
    body = json.dumps({"schema": "onemind.map.regions/v1", "regions": [{
        "id": region_id, "region": "Test Region", "url": "https://example.test/r.pmtiles",
        "sha256": SHA256, "bytes": len(ARCHIVE)}]}).encode()
    return body, base64.b64encode(key.sign(body))


@pytest.fixture
def fresh(settings, clock, tmp_path, monkeypatch):
    """A box as it ships: a packs volume, and no catalogue or key anywhere."""
    root = tmp_path / "packs"
    root.mkdir()
    monkeypatch.setattr(map_packs.MapPacks, "_usage", staticmethod(lambda _: Disk(1000, 0, 1000)))
    sections = {**settings.sections, "map": MapSettings(root, None, tmp_path / "absent.pub")}
    with make_client(settings, clock, sections=sections) as client:
        client.app.state.actions.spawn = lambda fn: fn()
        yield client, root


def file_action(client, clock, type_, params, key, headers=OWNER):
    body = action_body(clock, type_=type_, key=key)
    body["params"] = params
    return client.post("/v1/actions", json=body, headers=headers)


def approve(client, response, headers=OWNER):
    assert response.status_code == 201, response.text
    return client.post(f"/v1/actions/{response.json()['id']}/approve", headers=headers).json()


# ---- the region list on a fresh box

def test_fresh_box_says_not_configured_with_no_fake_catalogue(fresh):
    client, root = fresh
    got = client.get("/v1/map/regions", headers=OWNER)
    assert got.status_code == 200, got.text
    assert got.json() == {"state": "not_configured", "regions": []}
    assert not (root / ".catalogue").exists()


def test_owner_sets_catalogue_and_regions_list_with_installed_flag(fresh, clock, monkeypatch):
    client, _ = fresh
    key = Ed25519PrivateKey.generate()
    body, sig = catalogue_bytes(key)
    fetched = []

    def serve(url):
        fetched.append(url)
        return io.BytesIO(sig if url.endswith(".sig") else body)

    monkeypatch.setattr(map_packs, "_open_catalogue", serve)
    asked = file_action(client, clock, "map.catalogue.set", {"url": URL, "public_key": pem(key)}, "c1")
    assert asked.status_code == 201, asked.text
    assert URL in asked.json()["plan"]["summary"]
    assert fetched == [], "nothing is fetched until an owner approves"
    done = client.post(f"/v1/actions/{asked.json()['id']}/approve", headers=OWNER).json()
    assert done["state"] == "succeeded", done
    assert fetched == [URL, URL + ".sig"]
    got = client.get("/v1/map/regions", headers=OWNER).json()
    assert got["state"] == "ready" and got["url"] == URL
    assert got["key_sha256"] == map_packs._key_sha256(key.public_key())
    assert got["regions"] == [{"id": "test-region", "region": "Test Region", "bytes": len(ARCHIVE),
                               "sha256": SHA256, "installed": False}]
    # The stored catalogue now backs map.pack.add too.
    monkeypatch.setattr(map_packs, "_open_download", lambda _: io.BytesIO(ARCHIVE))
    added = approve(client, file_action(client, clock, "map.pack.add", {"region_id": "test-region"}, "a1"))
    assert added["state"] == "succeeded", added
    assert client.get("/v1/map/regions", headers=OWNER).json()["regions"][0]["installed"] is True
    # A refresh needs neither URL nor key.
    refreshed = approve(client, file_action(client, clock, "map.catalogue.set", {}, "c2"))
    assert refreshed["state"] == "succeeded", refreshed


def test_unsigned_or_wrongly_signed_catalogue_changes_nothing(fresh, clock, monkeypatch):
    client, root = fresh
    key, other = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    body, sig = catalogue_bytes(other)
    monkeypatch.setattr(map_packs, "_open_catalogue",
                        lambda url: io.BytesIO(sig if url.endswith(".sig") else body))
    done = approve(client, file_action(client, clock, "map.catalogue.set",
                                       {"url": URL, "public_key": pem(key)}, "bad"))
    assert done["state"] == "failed"
    assert client.get("/v1/map/regions", headers=OWNER).json()["state"] == "not_configured"
    assert not (root / ".catalogue").exists()


def test_catalogue_download_failure_is_reported_not_stored(fresh, clock, monkeypatch):
    client, root = fresh

    def offline(_):
        raise OSError("offline")

    monkeypatch.setattr(map_packs, "_open_catalogue", offline)
    done = approve(client, file_action(client, clock, "map.catalogue.set",
                                       {"url": URL, "public_key": pem(Ed25519PrivateKey.generate())}, "off"))
    assert done["state"] == "failed" and "could not be downloaded" in json.dumps(done)
    assert not (root / ".catalogue").exists()


def test_catalogue_request_validation(fresh, clock):
    client, _ = fresh
    key = pem(Ed25519PrivateKey.generate())
    # first time needs both
    assert file_action(client, clock, "map.catalogue.set", {"url": URL}, "v1").json()["reason"] == "map_catalogue_incomplete"
    # https only, and a real Ed25519 key
    assert file_action(client, clock, "map.catalogue.set",
                       {"url": "http://maps.example.test/r.json", "public_key": key}, "v2").status_code == 422
    assert file_action(client, clock, "map.catalogue.set",
                       {"url": URL, "public_key": "not a key"}, "v3").status_code == 422
    # an agent cannot point the box at a new trust root
    assert file_action(client, clock, "map.catalogue.set", {"url": URL, "public_key": key}, "v4",
                       headers=AGENT).status_code == 403


def test_regions_unavailable_when_installed_catalogue_does_not_verify(settings, clock, tmp_path):
    root = tmp_path / "packs"
    root.mkdir()
    key = Ed25519PrivateKey.generate()
    body, sig = catalogue_bytes(key)
    (tmp_path / "regions.json").write_bytes(body + b" ")  # tampered after signing
    (tmp_path / "regions.json.sig").write_bytes(sig)
    (tmp_path / "regions.pub").write_text(pem(key))
    sections = {**settings.sections, "map": MapSettings(root, tmp_path / "regions.json", tmp_path / "regions.pub")}
    with make_client(settings, clock, sections=sections) as client:
        got = client.get("/v1/map/regions", headers=OWNER).json()
        assert got["state"] == "unavailable" and got["regions"] == [] and got["problem"]


# ---- importing the owner's own map file

def drop(root, name, data=ARCHIVE):
    inbox = root / ".incoming"
    inbox.mkdir(exist_ok=True)
    (inbox / name).write_bytes(data)
    return inbox / name


def test_imports_list_checks_each_file_and_is_owner_only(fresh):
    client, root = fresh
    assert client.get("/v1/map/imports", headers=OWNER).json() == {"folder": ".incoming", "files": []}
    drop(root, "planet.pmtiles")
    drop(root, "planet.mbtiles", map_import.SQLITE_MAGIC + b"\0" * 200)
    drop(root, "notes.txt", b"hello")
    (root / ".incoming" / ".hidden").write_bytes(ARCHIVE)
    (root / ".incoming" / "link.pmtiles").symlink_to(root / ".incoming" / "planet.pmtiles")
    files = {f["name"]: f for f in client.get("/v1/map/imports", headers=OWNER).json()["files"]}
    assert set(files) == {"planet.pmtiles", "planet.mbtiles", "notes.txt"}
    assert files["planet.pmtiles"]["ok"] and files["planet.pmtiles"]["format"] == "pmtiles"
    assert not files["planet.mbtiles"]["ok"] and "convert" in files["planet.mbtiles"]["problem"]
    assert files["notes.txt"]["format"] == "unknown" and not files["notes.txt"]["ok"]
    assert client.get("/v1/map/imports", headers=AGENT).status_code == 403


def test_import_installs_the_file_without_a_second_copy(fresh, clock):
    client, root = fresh
    src = drop(root, "My_Planet 2026.pmtiles")
    inode = src.stat().st_ino
    asked = file_action(client, clock, "map.pack.import", {"file": "My_Planet 2026.pmtiles"}, "i1")
    assert asked.status_code == 201, asked.text
    plan = asked.json()["plan"]["import"]
    assert plan["id"] == "my-planet-2026" and plan["region"] == "My Planet 2026"
    assert src.exists(), "nothing moves until approval"
    done = client.post(f"/v1/actions/{asked.json()['id']}/approve", headers=OWNER).json()
    assert done["state"] == "succeeded", done
    packed = root / "my-planet-2026"
    assert (packed / "archive.pmtiles").read_bytes() == ARCHIVE
    assert (packed / "archive.pmtiles").stat().st_ino == inode, "hard-linked, not copied"
    assert not src.exists()
    rows = client.get("/v1/map/packs", headers=OWNER).json()["packs"]
    assert rows[0]["id"] == "my-planet-2026" and rows[0]["sha256"] == SHA256 and rows[0]["source"] == "import"
    assert client.get("/v1/map/packs/my-planet-2026/archive", headers={**OWNER, "Range": "bytes=0-6"}).content == b"PMTiles"
    assert client.get("/v1/map/imports", headers=OWNER).json()["files"] == []


def test_import_refusals_name_the_reason(fresh, clock):
    client, root = fresh
    drop(root, "a.mbtiles", map_import.SQLITE_MAGIC + b"\0" * 200)
    drop(root, "b.txt", b"nothing")
    raster = bytearray(ARCHIVE)
    raster[99] = 2
    drop(root, "c.pmtiles", bytes(raster))
    drop(root, "d.pmtiles", ARCHIVE[:200])  # copy still running
    drop(root, "good.pmtiles")
    for i, (name, reason) in enumerate([("a.mbtiles", "map_import_mbtiles"), ("b.txt", "map_import_unknown_format"),
                                         ("c.pmtiles", "map_import_not_vector"), ("d.pmtiles", "map_import_truncated"),
                                         ("gone.pmtiles", "map_import_missing")]):
        got = file_action(client, clock, "map.pack.import", {"file": name}, f"r{i}")
        assert got.json()["reason"] == reason, (name, got.text)
    assert file_action(client, clock, "map.pack.import", {"file": "../etc/passwd"}, "t").status_code == 422
    assert file_action(client, clock, "map.pack.import", {"file": "good.pmtiles", "id": "Bad Id"}, "id").status_code == 422
    approve(client, file_action(client, clock, "map.pack.import", {"file": "good.pmtiles"}, "g1"))
    drop(root, "good.pmtiles")
    dup = file_action(client, clock, "map.pack.import", {"file": "good.pmtiles"}, "g2")
    assert dup.status_code == 409 and dup.json()["reason"] == "map_pack_exists"


def test_import_refuses_a_file_that_changed_after_the_request(fresh, clock):
    client, root = fresh
    src = drop(root, "grow.pmtiles")
    asked = file_action(client, clock, "map.pack.import", {"file": "grow.pmtiles"}, "ch")
    assert asked.status_code == 201
    src.write_bytes(ARCHIVE + b"\0")  # replaced after the owner was shown the plan
    stale = client.post(f"/v1/actions/{asked.json()['id']}/approve", headers=OWNER)
    assert stale.status_code == 409, stale.text
    assert not (root / "grow").exists() and src.exists()


def test_import_will_not_follow_a_symlink_out_of_the_folder(fresh, clock, tmp_path):
    client, root = fresh
    outside = tmp_path / "outside.pmtiles"
    outside.write_bytes(ARCHIVE)
    (root / ".incoming").mkdir()
    (root / ".incoming" / "evil.pmtiles").symlink_to(outside)
    got = file_action(client, clock, "map.pack.import", {"file": "evil.pmtiles"}, "sym")
    assert got.status_code == 404 and got.json()["reason"] == "map_import_missing"


def test_pmtiles_header_inspection_bounds():
    info = map_import.inspect(ARCHIVE[:127], len(ARCHIVE))
    assert info.format == "pmtiles" and info.min_zoom <= info.max_zoom
    bad_bounds = bytearray(ARCHIVE[:127])
    struct.pack_into("<i", bad_bounds, 102, 2_000_000_000)
    with pytest.raises(map_import.ImportProblem) as err:
        map_import.inspect(bytes(bad_bounds), len(ARCHIVE))
    assert err.value.reason == "map_import_bad_header"
    assert map_import.slug("Planet (OSM) 2026!") == "planet-osm-2026"
