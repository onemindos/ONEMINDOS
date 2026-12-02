<!-- SPDX-License-Identifier: Apache-2.0 -->
# Offline maps toolchain: making map packs (MAP-3, I4)

**What this is.** The recipe for turning a big OpenMapTiles (OMT) file, and later a fresh planet build, into the small
region packs OneMind boxes install from the signed catalogue. The kit lives in `tools/maps/`. Facts and measurements are
in the maps deep dive (`research/dive-maps.md`, 2026-12-02).

Words: **MBTiles** is one SQLite file of map tiles. **PMTiles** is one plain file of tiles with an index; a client reads
only the byte ranges it needs. A **pack** is one PMTiles file at `packs/<id>/archive.pmtiles` with a `pack.json`, which
is what the gateway serves. The **catalogue** (`regions.json` and `regions.json.sig`) is the signed list of packs a box
may download. **Schema** means the layer names inside the tiles (OMT: `transportation`, `building`; Protomaps: `roads`,
`buildings`). One schema per job: Protomaps for the dashboard, Offline Maps app and the signed catalogue; OMT for TAK.

## Where it runs
On the R530 build worker or a droplet, never on the Mac and never on the base image: `gdal-bin` pulls python3 and
python3-gdal, and a 75 GB conversion needs about 150 GB free (input, output, temp). Use `om-remote`.

## Step 1: check where the 75 GB file came from (do this first)
```sh
sqlite3 world.mbtiles "select name, substr(value,1,200) from metadata where name <> 'json'"
sqlite3 world.mbtiles "select type, name from sqlite_master"
```
Read `attribution`, `generator`, `name`, `version`. If it came from MapTiler's download portal, its redistribution terms
were not found (UNVERIFIED, dive risk R1): keep the pack box-local and never put it in the signed catalogue. `build-packs.sh`
saves this metadata to `source-metadata.txt` for you. Decision for Zeus: until the source and licence are checked, the
file stays box-local.

## Step 2: get the tools
```sh
sudo apt-get install --no-install-recommends gdal-bin sqlite3 openssl git      # Debian 13; gdal-bin 3.10.3
tools/maps/build-pmtiles.sh /usr/local/bin       # builds go-pmtiles v1.31.2 from source, checks our pinned sha256
```
go-pmtiles is not in Debian and its releases publish no checksums, so we build the pinned commit (`a3e4951e...`) with
Go 1.26 and compare against the hash in `os/versions.lock.yaml` (`map_builder.go_pmtiles`). Planetiler 0.10.2 and the
protomaps/basemaps commit are pinned in the same place.

## Step 3: build packs
```sh
tools/maps/build-packs.sh --source /scratch/world-omt-2024-10.mbtiles --out /scratch/maps \
  --base-url https://<storage OneMind controls>/packs --sign-key map-regions.key.pem \
  --overview --region monaco:Monaco:7.40,43.72,7.45,43.76 --region switzerland:Switzerland:5.9,45.8,10.5,47.9
```
It converts with `ogr2ogr -f PMTiles` (direct tile copy, removes duplicates; `pmtiles convert` is the fallback), runs
`pmtiles verify`, cuts the z0-8 world overview (about 565 MB for the Protomaps build; the OMT size is UNVERIFIED, measure
with `pmtiles extract --dry-run`) and each region, writes `pack.json` and `regions.json`, and signs it with Ed25519
(`regions.json.sig` is base64, the format `geo/map_packs.py` verifies). Ids must match `^[a-z0-9][a-z0-9-]{0,63}$` and
the base URL must be HTTPS.

The signing key is the map-regions key; use a dev key until the key ceremony. Never put a real key on a build droplet.

Check one region before publishing: `pmtiles show packs/monaco/archive.pmtiles`, then install it on the lab box through
the signed catalogue and open the Map screen (the street map now draws OMT and Protomaps packs).

## Step 4: refresh from a planet build (founder call 4: needs Zeus's OK, it costs money)
Size `c2-48vcpu-96gb` (48 vCPU, 96 GB RAM, 1200 GB local disk, $1.68/h). About 4 to 6 hours, so **about $7 to $10 per
schema per refresh** (UNVERIFIED estimate), roughly quarterly. Delete the droplet when done.
```sh
apt-get install -y --no-install-recommends openjdk-21-jre openjdk-21-jdk-headless maven git curl fontconfig fonts-dejavu-core
curl -fsSLo /scratch/planet.osm.pbf https://planet.openstreetmap.org/pbf/planet-latest.osm.pbf
# OMT schema (TAK): planetiler.jar v0.10.2, sha256 in os/versions.lock.yaml
echo "<planetiler sha256>  planetiler.jar" | sha256sum -c -
java -Xmx40g -jar planetiler.jar --osm-path=/scratch/planet.osm.pbf --download --output=/scratch/planet-omt.pmtiles \
  --nodemap-type=array --tmpdir=/scratch/tmp
# Protomaps schema (dashboard, app, catalogue): protomaps/basemaps at the pinned commit, tiles/ module
```
The full `openjdk-21-jre` (not `-headless`) is needed for the Protomaps build's font step. The Protomaps run also downloads
moving datasets (Natural Earth, water and land polygons, daylight landcover, qrank): record each file's sha256 next to the
output. Pass the finished `.pmtiles` to `build-packs.sh --source`. Put the OSM data date in the pack name.

## What is tested
`test/unit/test_map_builder.py` runs the script with stand-in `pmtiles` and `ogr2ogr` programs: pack layout, `pack.json`,
catalogue fields, SHA-256 and sizes, the Ed25519 signature (and that a changed catalogue fails), input checks, and that
the pins in `os/versions.lock.yaml` match `build-pmtiles.sh`. The real-tool check on a Monaco extract runs on the R530
(`om-remote`), not on the Mac: tile counts from `ogr2ogr` and `pmtiles convert` must match and `pmtiles verify` must pass.
