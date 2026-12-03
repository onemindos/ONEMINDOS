# OneMap map data: how a box gets its maps (and how you bring your own)

**Why this exists.** OneMap draws from map files that live on your box, so it works with no internet. A fresh box ships with no map data, no catalogue and no signing key on purpose: the box never trusts a key or a server you did not choose (sovereign ownership). This page explains the three ways to get maps onto it. Tied to gap 6 in `docs-map/OS-MAP.md` (MF-4) and to issue #1280.

Terms. A **pack** is one map file (PMTiles, a single file you can read in pieces over the network, or here from the box's own disk). A **catalogue** is a signed list of packs you can download. An **Ed25519 public key** is the short text that proves the list came from whoever holds the matching private key.

## 1. Your own file (works with no internet, no catalogue)
1. Make or download a PMTiles file with OpenStreetMap vector tiles. Both layer layouts draw: Protomaps and OpenMapTiles. A whole-planet file is fine if the disk has room.
2. Copy it into the `.incoming` folder inside the box's map packs folder (`maps/packs/.incoming`). The Map screen creates the folder the first time you open Map data.
3. Map > Map data > Import (or `onemind map import` to list, `onemind map import planet.pmtiles` to request). An owner approves it in Approvals.
4. The box checks the header (version 3, vector tiles, sane zoom and bounds, nothing cut short), hashes the file, then hard-links it into place and removes the `.incoming` name. There is no second copy, so a planet file does not need double the disk. A failure only removes the link, never your file.

MBTiles files are refused with a clear message: convert first with `pmtiles convert planet.mbtiles planet.pmtiles`.

## 2. A catalogue you choose (adds regions in one click)
1. Publish `regions.json` (schema `onemind.map.regions/v1`) and `regions.json.sig` (base64 Ed25519 signature of the exact bytes) at the same address plus `.sig`.
2. Map > Map data > Regions you can add > set the address and paste the public key, or run
   `onemind map catalogue set --url https://example.org/regions.json --public-key-file regions.pub`.
3. An owner approves. The box downloads both files and stores them only if the signature verifies against that key. Anything else changes nothing.
4. Each region then has an **Add region** button (the existing `map.pack.add`: size and SHA-256 are shown and checked, 10% of the disk is kept free). `Refresh` re-fetches the same address.

An agent can never change the catalogue address or key: only a person requests `map.catalogue.set`.

## 3. Shipped with the image
`ONEMIND_MAP_REGION_CATALOG` and `ONEMIND_MAP_REGION_KEY_FILE` still work for an image that ships a catalogue and its key. An owner-set catalogue takes precedence over them. No fake key is shipped for the lab: use `map catalogue set` with a lab key you made.

## What is not built yet
A world overview that ships inside every image (needs a built pack, a size decision and the build kit: `tools/maps` in dive-maps MAP-3). Labels and glyphs (MAP-2). Phone offline areas (lane G).
