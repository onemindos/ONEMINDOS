# SPDX-License-Identifier: Apache-2.0
"""Map distribution tiers 3-5: full planet pack, box-to-box pack sharing, TAK data package.

Real data: the committed roads.pmtiles fixture, the real go-pmtiles tool for the TAK conversion (skipped when it is
not installed). The peer's bytes come from a real installed pack; only the HTTPS transport is replaced, because a
test cannot reach a mesh box.
"""
import io
import shutil
import sqlite3
import zipfile

from conftest import OWNER, make_client
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from test_map_extract import (
    PLANET,
    PLANET_SHA,
    PMTILES,
    Disk,
    _sign,
    approve,
    catalogue,
    needs_pmtiles,
)

from onemind_core.geo import map_packs, map_tak
from onemind_core.geo.map_packs import MapSettings

PEER = "https://box-b.mesh.example.test"
SIZE = PLANET.stat().st_size


def boot(settings, clock, tmp_path, monkeypatch, body=None, **cfg):
    root = tmp_path / "packs"
    root.mkdir()
    catalog, public = _sign(tmp_path, Ed25519PrivateKey.generate(), body or catalogue())
    monkeypatch.setattr(map_packs.MapPacks, "_usage", staticmethod(lambda _: Disk(10**9, 0, 10**9)))
    section = MapSettings(root, catalog, public, planet_source=str(PLANET), pmtiles_bin=PMTILES or "pmtiles", **cfg)
    ctx = make_client(settings, clock, sections={**settings.sections, "map": section})
    return ctx, root


def file_action(client, clock, type_, params, key):
    from conftest import AGENT, action_body
    body = action_body(clock, type_=type_, key=key)
    body["params"] = params
    return client.post("/v1/actions", json=body, headers=AGENT)


PLANET_PARAMS = {"expected_bytes": SIZE, "expected_sha256": PLANET_SHA}


def test_planet_is_opt_in_and_checks_size_and_disk(settings, clock, tmp_path, monkeypatch):
    ctx, root = boot(settings, clock, tmp_path, monkeypatch)
    with ctx as client:
        off = file_action(client, clock, "map.pack.planet", PLANET_PARAMS, "off")
        assert off.status_code == 409 and off.json()["reason"] == "map_planet_not_enabled"
    (tmp_path / "on").mkdir()
    ctx, root = boot(settings, clock, tmp_path / "on", monkeypatch, planet_pack=True)
    with ctx as client:
        stale = file_action(client, clock, "map.pack.planet", {**PLANET_PARAMS, "expected_sha256": "0" * 64}, "stale")
        assert stale.status_code == 409 and stale.json()["reason"] == "map_region_changed"
        monkeypatch.setattr(map_packs.MapPacks, "_usage", staticmethod(lambda _: Disk(10**9, 0, SIZE)))
        full = file_action(client, clock, "map.pack.planet", PLANET_PARAMS, "full")
        assert full.status_code == 409 and full.json()["reason"] == "map_disk_reserve"
        assert list(root.iterdir()) == []


def test_planet_installs_only_after_owner_approval_and_hash_check(settings, clock, tmp_path, monkeypatch):
    ctx, root = boot(settings, clock, tmp_path, monkeypatch, planet_pack=True)
    with ctx as client:
        client.app.state.actions.spawn = lambda fn: fn()
        offered = file_action(client, clock, "map.pack.planet", PLANET_PARAMS, "ok")
        assert offered.status_code == 201
        assert list(root.iterdir()) == []
        done = approve(client, offered)
        assert done["state"] == "succeeded", done
        row = client.get("/v1/map/packs", headers=OWNER).json()["packs"][0]
        assert (row["id"], row["sha256"], row["bytes"]) == ("planet", PLANET_SHA, SIZE)
        assert (root / "planet" / "archive.pmtiles").read_bytes() == PLANET.read_bytes()
        again = file_action(client, clock, "map.pack.planet", PLANET_PARAMS, "again")
        assert again.status_code == 409 and again.json()["reason"] == "map_pack_exists"


def test_planet_file_that_is_not_the_signed_one_is_refused(settings, clock, tmp_path, monkeypatch):
    body = catalogue(planet_sha="1" * 64)
    ctx, root = boot(settings, clock, tmp_path, monkeypatch, body, planet_pack=True)
    with ctx as client:
        client.app.state.actions.spawn = lambda fn: fn()
        done = approve(client, file_action(client, clock, "map.pack.planet",
                                           {"expected_bytes": SIZE, "expected_sha256": "1" * 64}, "bad"))
        assert done["state"] == "failed" and "SHA-256" in done["result"]["message"], done
        assert list(root.iterdir()) == []


def serve_from(monkeypatch, data: bytes, seen: list):
    def opener(region, token=None):
        seen.append((region.url, token))
        return io.BytesIO(data)
    monkeypatch.setattr(map_packs, "_open_download", opener)


def peer_params(sha=PLANET_SHA, size=SIZE, pack_id="shared", peer=PEER):
    return {"peer": peer, "pack_id": pack_id, "expected_bytes": size, "expected_sha256": sha}


def test_peer_pack_is_fetched_with_token_and_verified_on_receipt(settings, clock, tmp_path, monkeypatch):
    token = tmp_path / "peer.token"
    token.write_text("tok-abc\n")
    ctx, _ = boot(settings, clock, tmp_path, monkeypatch, peers=(PEER + "/",), peer_token_file=token)
    seen = []
    with ctx as client:
        client.app.state.actions.spawn = lambda fn: fn()
        serve_from(monkeypatch, PLANET.read_bytes(), seen)
        offered = file_action(client, clock, "map.pack.fetch_peer", peer_params(), "peer")
        assert offered.status_code == 201, offered.text
        plan = client.get(f"/v1/actions/{offered.json()['id']}", headers=OWNER).json()["plan"]
        assert "not signed" in plan["summary"]
        assert seen == []  # nothing is fetched until an owner approves
        done = approve(client, offered)
        assert done["state"] == "succeeded", done
        assert seen == [(f"{PEER}/v1/map/packs/shared/archive", "tok-abc")]
        row = client.get("/v1/map/packs", headers=OWNER).json()["packs"][0]
        assert (row["id"], row["provenance"], row["sha256"]) == ("shared", "peer", PLANET_SHA)


def test_corrupt_peer_bytes_are_rejected_and_nothing_is_installed(settings, clock, tmp_path, monkeypatch):
    token = tmp_path / "peer.token"
    token.write_text("tok-abc")
    ctx, root = boot(settings, clock, tmp_path, monkeypatch, peers=(PEER,), peer_token_file=token)
    with ctx as client:
        client.app.state.actions.spawn = lambda fn: fn()
        data = bytearray(PLANET.read_bytes())
        data[-1] ^= 1
        serve_from(monkeypatch, bytes(data), [])
        done = approve(client, file_action(client, clock, "map.pack.fetch_peer", peer_params(), "bad"))
        assert done["state"] == "failed" and "SHA-256" in done["result"]["message"], done
        serve_from(monkeypatch, PLANET.read_bytes() + b"x", [])
        done = approve(client, file_action(client, clock, "map.pack.fetch_peer", peer_params(), "long"))
        assert done["state"] == "failed", done
        assert list(root.iterdir()) == []


def test_peer_requests_are_checked_before_anything_runs(settings, clock, tmp_path, monkeypatch):
    token = tmp_path / "peer.token"
    token.write_text("tok-abc")
    body = catalogue()
    body["regions"] = [{"id": "signed", "region": "Signed", "bytes": SIZE, "sha256": "2" * 64,
                        "url": "https://maps.example.test/signed.pmtiles"}]
    ctx, _ = boot(settings, clock, tmp_path, monkeypatch, body, peers=(PEER,), peer_token_file=token)
    with ctx as client:
        other = file_action(client, clock, "map.pack.fetch_peer", peer_params(peer="https://evil.example.test"), "o")
        assert other.status_code == 409 and other.json()["reason"] == "map_peer_not_allowed"
        bad = file_action(client, clock, "map.pack.fetch_peer", peer_params(pack_id="signed"), "m")
        assert bad.status_code == 409 and bad.json()["reason"] == "map_peer_mismatch"
        good = file_action(client, clock, "map.pack.fetch_peer", peer_params(pack_id="signed", sha="2" * 64), "g")
        assert good.status_code == 201
        plan = client.get(f"/v1/actions/{good.json()['id']}", headers=OWNER).json()["plan"]
        assert "matches the signed catalogue" in plan["summary"]
    (tmp_path / "n").mkdir()
    ctx, _ = boot(settings, clock, tmp_path / "n", monkeypatch, peers=(PEER,))
    with ctx as client:
        out = file_action(client, clock, "map.pack.fetch_peer", peer_params(), "notoken")
        assert out.status_code == 409 and out.json()["reason"] == "map_peer_not_configured"


def test_listing_says_whether_this_box_shares(settings, clock, tmp_path, monkeypatch):
    ctx, _ = boot(settings, clock, tmp_path, monkeypatch, share_packs=True)
    with ctx as client:
        assert client.get("/v1/map/packs", headers=OWNER).json()["sharing"] is True


def test_tak_manifest_is_stable_and_escaped():
    one = map_tak.manifest("alps", 'Alps "<west>"', "a" * 64)
    assert one == map_tak.manifest("alps", 'Alps "<west>"', "a" * 64)
    assert one != map_tak.manifest("alps", "x", "b" * 64)
    assert "&lt;west&gt;" in one and 'zipEntry="alps/alps.mbtiles"' in one


@needs_pmtiles
def test_tak_package_is_built_from_the_pack_and_served(settings, clock, tmp_path, monkeypatch):
    ctx, root = boot(settings, clock, tmp_path, monkeypatch)
    with ctx as client:
        client.app.state.actions.spawn = lambda fn: fn()
        folder = root / "roads"
        folder.mkdir()
        shutil.copy(PLANET, folder / "archive.pmtiles")
        pack = map_packs.InstalledPack(id="roads", region="Roads", bytes=SIZE, sha256=PLANET_SHA,
                                       installed_at=clock())
        (folder / "pack.json").write_text(pack.model_dump_json())
        assert client.get("/v1/map/packs/roads/tak", headers=OWNER).status_code == 404
        done = approve(client, file_action(client, clock, "map.pack.tak_export", {"pack_id": "roads"}, "tak"))
        assert done["state"] == "succeeded", done["result"]
        data = client.get("/v1/map/packs/roads/tak", headers=OWNER).content
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            assert set(package.namelist()) == {"MANIFEST/manifest.xml", "roads/roads.mbtiles"}
            assert b'zipEntry="roads/roads.mbtiles"' in package.read("MANIFEST/manifest.xml")
            db = tmp_path / "out.mbtiles"
            db.write_bytes(package.read("roads/roads.mbtiles"))
        tiles = sqlite3.connect(db).execute("select count(*) from tiles").fetchone()[0]
        assert tiles > 0
        missing = file_action(client, clock, "map.pack.tak_export", {"pack_id": "nope"}, "nope")
        assert missing.status_code == 404 or missing.status_code == 409
