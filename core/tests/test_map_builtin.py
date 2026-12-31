# SPDX-License-Identifier: Apache-2.0
"""The built-in world map and the offline place index (founder 2026-12-06: the map is never blank, 100% offline).

The image ships a zoom 0-6 world pack and a GeoNames place index under /usr/lib/onemind/maps
(os/rootfs/fetch-basemap.sh). The map service lists the built-in pack after the owner's own packs and serves its
bytes like any pack; the place search turns a typed town or city into a position with no network.
"""
import hashlib
import importlib.util
import json
from collections import namedtuple
from pathlib import Path

import pytest

from conftest import OWNER, make_client
from onemind_core.geo import map_packs
from onemind_core.geo.map_packs import MapSettings
from onemind_core.geo.places import Places, place_key

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = (Path(__file__).parent / "fixtures" / "roads.pmtiles").read_bytes()
SHA256 = hashlib.sha256(ARCHIVE).hexdigest()
Disk = namedtuple("Disk", "total used free")


def write_pack(root: Path, pack_id: str, source: str, region="World overview (zoom 0-6)", data=ARCHIVE):
    folder = root / pack_id
    folder.mkdir(parents=True)
    (folder / "archive.pmtiles").write_bytes(data)
    (folder / "pack.json").write_text(json.dumps({
        "id": pack_id, "region": region, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
        "installed_at": "2026-08-11T04:00:00Z", "source": source,
    }))


@pytest.fixture
def image(tmp_path):
    builtin = tmp_path / "usr-lib-onemind-maps"
    write_pack(builtin, "world-overview", "builtin")
    (builtin / "places").mkdir()  # the place index folder has no pack.json and is never a pack
    return builtin


def client_for(settings, clock, map_settings):
    return make_client(settings, clock, sections={**settings.sections, "map": map_settings})


def test_a_box_without_offline_maps_still_lists_and_serves_the_builtin_world(settings, clock, image):
    with client_for(settings, clock, MapSettings(builtin_dir=image)) as client:
        listed = client.get("/v1/map/packs", headers=OWNER)
        assert listed.status_code == 200, listed.text
        assert listed.json()["packs"] == [{
            "id": "world-overview", "region": "World overview (zoom 0-6)", "bytes": len(ARCHIVE), "sha256": SHA256,
            "installed_at": "2026-08-11T04:00:00Z", "source": "builtin",
        }]
        part = client.get("/v1/map/packs/world-overview/archive", headers={**OWNER, "Range": "bytes=0-6"})
        assert part.status_code == 206, part.text
        assert part.content == ARCHIVE[:7] and part.headers["etag"] == f'"{SHA256}"'


def test_owner_packs_come_first_and_win_over_the_builtin_one(settings, clock, image, tmp_path, monkeypatch):
    owned = tmp_path / "packs"
    write_pack(owned, "home-region", "catalogue", region="Home region")
    monkeypatch.setattr(map_packs.MapPacks, "_usage", staticmethod(lambda _: Disk(1000, 0, 1000)))
    with client_for(settings, clock, MapSettings(owned, builtin_dir=image)) as client:
        rows = client.get("/v1/map/packs", headers=OWNER).json()["packs"]
        assert [(r["id"], r["source"]) for r in rows] == [("home-region", "catalogue"), ("world-overview", "builtin")]
    # An owner pack with the same id shadows the built-in one, in the list and in the bytes served.
    other = b"PMTiles" + bytes(range(64))
    write_pack(owned, "world-overview", "import", region="My own world", data=other)
    with client_for(settings, clock, MapSettings(owned, builtin_dir=image)) as client:
        rows = client.get("/v1/map/packs", headers=OWNER).json()["packs"]
        assert [(r["id"], r["source"]) for r in rows] == [("home-region", "catalogue"), ("world-overview", "import")]
        got = client.get("/v1/map/packs/world-overview/archive", headers={**OWNER, "Range": "bytes=0-9"})
        assert got.status_code == 206 and got.content == other[:10]


def test_only_records_marked_builtin_count_and_a_missing_image_folder_lists_nothing(settings, clock, tmp_path):
    builtin = tmp_path / "maps"
    write_pack(builtin, "stray", "catalogue")
    with client_for(settings, clock, MapSettings(builtin_dir=builtin)) as client:
        assert client.get("/v1/map/packs", headers=OWNER).json()["packs"] == []
        assert client.get("/v1/map/packs/stray/archive", headers=OWNER).status_code == 404
    with client_for(settings, clock, MapSettings(builtin_dir=tmp_path / "absent")) as client:
        assert client.get("/v1/map/packs", headers=OWNER).json()["packs"] == []


def test_the_builtin_pack_cannot_be_removed(settings, clock, image, tmp_path, monkeypatch):
    owned = tmp_path / "packs"
    owned.mkdir()
    monkeypatch.setattr(map_packs.MapPacks, "_usage", staticmethod(lambda _: Disk(1000, 0, 1000)))
    with client_for(settings, clock, MapSettings(owned, builtin_dir=image)) as client:
        service = client.app.state.map_packs
        with pytest.raises(Exception) as caught:
            service._remove_plan("world-overview")
        assert getattr(caught.value, "status", None) == 404
    assert (image / "world-overview" / "archive.pmtiles").read_bytes() == ARCHIVE


# ---------------------------------------------------------------- offline place lookup

CITIES = [
    # geonameid, name, asciiname, alternates, lat, lon, class, code, cc, cc2, admin1, admin2, admin3, admin4, population
    (4250542, "Springfield", "Springfield", "", 39.80172, -89.64371, "P", "PPLA", "US", "", "IL", "", "", "", 114394),
    (4409896, "Springfield", "Springfield", "", 37.21533, -93.29824, "P", "PPL", "US", "", "MO", "", "", "", 169176),
    (4951788, "Springfield", "Springfield", "", 42.10148, -72.58981, "P", "PPL", "US", "", "MA", "", "", "", 155929),
    (2988507, "Paris", "Paris", "", 48.85341, 2.3488, "P", "PPLC", "FR", "", "11", "", "", "", 2138551),
    (4717560, "Paris", "Paris", "", 33.66094, -95.55551, "P", "PPLA2", "US", "", "TX", "", "", "", 24782),
    (3448439, "São Paulo", "Sao Paulo", "", -23.5475, -46.63611, "P", "PPLA", "BR", "", "27", "", "", "", 10021295),
    (5128581, "New York City", "New York City", "", 40.71427, -74.00597, "P", "PPL", "US", "", "NY", "", "", "", 8804190),
    (2633352, "York", "York", "", 53.95763, -1.08271, "P", "PPL", "GB", "", "ENG", "", "", "", 153717),
]
ADMIN1 = ["US.IL\tIllinois\tIllinois\t1", "US.MO\tMissouri\tMissouri\t2", "US.MA\tMassachusetts\tMassachusetts\t3",
          "FR.11\tÎle-de-France\tIle-de-France\t4", "US.TX\tTexas\tTexas\t5", "BR.27\tSão Paulo\tSao Paulo\t6",
          "US.NY\tNew York\tNew York\t7", "GB.ENG\tEngland\tEngland\t8"]


@pytest.fixture(scope="module")
def index(tmp_path_factory):
    """Built with the image's own builder, so the test proves the builder and the search agree on the format."""
    spec = importlib.util.spec_from_file_location("build_gazetteer", ROOT / "os" / "rootfs" / "build-gazetteer.py")
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    work = tmp_path_factory.mktemp("places")
    cities, admin1 = work / "cities1000.txt", work / "admin1.txt"
    cities.write_text("".join("\t".join(map(str, row)) + "\t\t0\tEtc/UTC\t2026-11-01\n" for row in CITIES), encoding="utf-8")
    admin1.write_text("\n".join(ADMIN1) + "\n", encoding="utf-8")
    out = work / "cities.sqlite"
    assert builder.build(cities, admin1, out) == len(CITIES)
    assert all(builder.place_key(s) == place_key(s) for s in ("São Paulo", "Île-de-France", "New  York-City", "Köln"))
    return out


def test_a_typed_address_finds_its_city_offline(index):
    found = Places(index).search("12 Orchard Lane, Springfield, IL")
    assert found.state == "ready" and found.precision == "city" and found.street_level is False
    top = found.places[0]
    assert (top.label, top.lat, top.lon) == ("Springfield, Illinois, US", 39.80172, -89.64371)
    assert Places(index).search("Springfield, Missouri").places[0].admin1 == "Missouri"
    assert "GeoNames" in found.attribution


def test_without_a_qualifier_the_biggest_place_comes_first(index):
    assert Places(index).search("Paris").places[0].country == "FR"
    assert Places(index).search("Paris, TX").places[0].admin1 == "Texas"
    assert Places(index).search("sao paulo").places[0].name == "São Paulo"
    assert Places(index).search("New York City").places[0].name == "New York City"


def test_a_name_being_typed_offers_places_that_start_with_it(index):
    names = [p.name for p in Places(index).search("Spring").places]
    assert names and set(names) == {"Springfield"}


def test_multiword_place_search_keeps_the_whole_name(index):
    places = Places(index)
    for query in ("New York", "New York, NY", "New York, US"):
        assert [p.name for p in places.search(query).places] == ["New York City"]
    assert places.search("Atlantis York").places == []
    assert places.search("York").places[0].country == "GB"


def test_numbered_addresses_still_find_the_city_without_commas(index):
    assert Places(index).search("12 Orchard Lane Springfield").places[0].name == "Springfield"


def test_nothing_found_and_no_index_are_honest(index, tmp_path):
    assert Places(index).search("Atlantis Lane 7").places == []
    assert Places(index).search("12, 34").places == []
    missing = Places(tmp_path / "none.sqlite").search("Paris")
    assert missing.state == "not_installed" and missing.places == []


def test_the_route_searches_the_index(settings, clock, index):
    with client_for(settings, clock, MapSettings(places_index=index)) as client:
        got = client.get("/v1/map/places", params={"q": "Springfield, MA", "max": 2}, headers=OWNER)
        assert got.status_code == 200, got.text
        body = got.json()
        assert body["state"] == "ready" and body["precision"] == "city"
        assert body["places"][0]["label"] == "Springfield, Massachusetts, US" and len(body["places"]) == 2
        new_york = client.get("/v1/map/places", params={"q": "New York"}, headers=OWNER)
        assert new_york.status_code == 200
        assert [place["name"] for place in new_york.json()["places"]] == ["New York City"]
        assert client.get("/v1/map/places", headers=OWNER).status_code == 422
        assert client.get("/v1/map/places", params={"q": "Paris"}).status_code == 401
