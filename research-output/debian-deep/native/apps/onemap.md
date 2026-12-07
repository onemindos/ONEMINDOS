# OneMap (world and places): daily-use audit

Audited 2026-12-07 against the `research-debian-deep` checkout. Package facts come from the shared Debian 13 index (query tool `debidx/q.py`); licences from each package's Debian `copyright` file. This is not legal advice.

## The answer

**Daily-use ready: almost, for the box owner at home. No, as a general map you use all day.**
**Score: 4 / 10.**

Why: the part that is unusual works with real data. The box, its nodes, machines, devices and the owner's own placements show live on an offline street map, with ages and honest empty states. The part people expect from "a map" every day is missing: you cannot search a street or address, cannot get directions, cannot save or share a track or waypoint, and the phone map has no place names. The built-in map is only zoom 0 to 6 (about 45 MB, world overview), so street detail needs an owner to supply a planet source or a signed catalogue first, and the box ships no catalogue key.

Plain terms: a **tile pack** (PMTiles) is one file holding a cut-out of the map; **geocoding** is turning "12 Oak St" into a point; **routing** is working out a path; **GPX** is the standard file for tracks and waypoints; **MGRS/UTM** are the grid coordinates TAK and field users read aloud.

## How it works today (screen to effect)

Dashboard `/map` (`dashboard/src/screens/map/screen.ts:8-10`) loads `pages/map/MapScreen.tsx`. It reads sites (`GET /v1/sites`, `MapScreen.tsx:58`, route `core/onemind_core/routers/geo.py:45`), packs (`GET /v1/map/packs`, `MapScreen.tsx:69`, route `routers/map_packs.py:56`), the owner's twin (`GET /v1/map/twin`, `MapScreen.tsx:80`, `routers/map_twin.py:43`), the box GNSS fix (`GET /v1/system/position`, `MapScreen.tsx:81`, `routers/position.py:47`) and a live asset stream (`useAssetStream`, `MapScreen.tsx:71`). The street map is MapLibre reading the pack's bytes through the gateway (`StreetMap.tsx:4-18,130-149`). Phone: `mobile/src/screens/MapScreen.tsx` with MapLibre Native on a pack copied to the phone (`mobile/src/lib/mapPacks.ts:33-50`).

## Works today

| Feature | Status | Evidence |
|---|---|---|
| Street map from an installed pack, pan, zoom, scale bar | Works with real data | `StreetMap.tsx:143-149`; empty state "Draw your first place" / "Add map data" `MapScreen.tsx:99-107,155-162` |
| World overview built into the image (zoom 0-6, never blank) | Works | `os/rootfs/fetch-basemap.sh:4-10,48-52`; `map_packs.py:77-78` |
| Town and city search, fully offline (GeoNames, city centre only) | Works, narrow | `geo/places.py:1-8`; `routers/map_packs.py:45-54`; `GoToTown.tsx:12-35` |
| Pack list, free disk, "ask to take away" via Approvals | Works | `pages/OfflineMaps.tsx:34-83,110-115` |
| Add a region: signed catalogue, cut from owner's planet file, full planet, copy from a joined box, import a file | Works but needs owner set-up; every step waits in Approvals | `geo/map_packs.py:86-122,226-248`; `MapData.tsx:35-80`; CLI `cmd/onemind/cli/maps.go:52-74,218`, `maps_region.go:46-51`, `maps_tiers.go:34-77` |
| Box position from a USB GNSS receiver (gpsd), fix, satellites, accuracy | Works, read only; starts when a receiver is plugged in | `core/onemind_core/gps.py:77-106`; `pages/PositionCard.tsx:20-57`; udev `71-onemind-gnss.rules` |
| Live assets on the map, layers on/off, freshness filters, ages on every label | Works | `MapScreen.tsx:115-127`; `model.ts:403-408` |
| Device trails (where an integration device has been) | Works for integration devices only | `MapScreen.tsx:144`; `model.ts:176-181,374` |
| Map twin: owner places the box or machines by hand; saved Scenes (views) | Works | `Scenes.tsx`, `PlaceOnMap.tsx`, `routers/map_twin.py:49-60`; CLI `maps_twin.go:20-110` |
| Site plan (building, floors, areas) and asset positions on it | Works | `geo/sites.py`, `geo/positions.py`; CLI `map_position.go:20-32` |
| TAK overlay: team positions show as their own layer; pack exported as a TAK data package | Partly: layer works from the generic asset layers; the TAK file is unproven on a real ATAK/iTAK | `model.ts:355,403`; `mobile/src/lib/mapLayers.ts:18,66`; `geo/map_tak.py:1-8` ("UNVERIFIED on a device") |
| Phone map: offline pack download/remove, assets, TAK, Find pins, "me" dot, tag/geofence arrival | Works, thin | `MapLibreMap.tsx:15-79`; `MapAreas.tsx`; `places/arrival.ts:1-40` |
| Offline Maps app (k3s viewer + `pmtiles serve` tile API for other clients) | Works, separate from the dashboard map | `apps/offline-maps/README.md` |

Stub, hidden or mislabelled:

| Item | Status | Evidence |
|---|---|---|
| "World" screen | Not a map: a list of data bridges and their latest attributed items | `screens/world/screen.ts:5-8`; `pages/WorldSources.tsx:51-72` |
| Spatial / XR engine | Hidden diagnostics page (three.js), not a daily screen | `screens/spatial/screen.ts:5-9` |
| Position card | One reading every 15 s, no history, no heading arrow | `PositionCard.tsx:22`; `gps.py:77-106` |
| Phone "me" | One tap, one reading, foreground only; background location says "Not available" | `MapScreen.tsx:302-310`; `device/location.ts:14-15,23,28-33` |

## What people expect (reference products)

- **Organic Maps / CoMaps** (offline, open data): search by street and place type, routes for foot, bike and car, bookmarks, recorded tracks, GPX/KML import and export, elevation.
- **OsmAnd**: the same plus contours, map downloads by region with update checks, and a track recorder.
- **ATAK / CalTopo** (the field kit this app joins): MGRS and UTM grids, draw shapes and routes, measure, share a route as a file, offline imagery and terrain.

## Gaps

Sizes: S under a day, M a few days, L a week or more. Package lines are from the index; licence from Debian copyright.

| # | Gap | Why it matters daily | Size | Debian package or engine | Front-end work | Back-end work |
|---|---|---|---|---|---|---|
| 1 | No street or address search; only towns of 1,000+ people | First thing anyone does in a map is type a street | L | No geocoder server in Debian 13 (see "Not in Debian 13"). Build the index from the owner's OSM data with `osmium-tool` 1.18.0 (main, 2.3 MB, GPL-3+) into SQLite full-text search (`sqlite3`, already the pattern in `build-gazetteer.py`) | Search box on desktop and phone, results list, "go to" | Street index builder, `/v1/map/places` gains a street tier (`street_level` flag already exists, `places.py:46`) |
| 2 | Phone map draws no place or road names | A map with no labels is not usable to find anything | S | MapLibre style only; fonts already shipped to the dashboard | Add label layers, glyphs and sprite to `packStyle` | None |
| 3 | No tracks, waypoints, GPX or KML in or out | Hikers, TAK users and the Files app all swap GPX | M | `python3-gpxpy` 1.6.2 (main, 0.2 MB, Apache); `gpsbabel` 1.10.0 (main, 2.4 MB, GPL-2+, many formats); `python3-fastkml` 1.1.0 (main, KML) | Waypoint tool, track list, import and export buttons | Store, `GET/PUT /v1/map/waypoints`, `/v1/map/tracks`, GPX export |
| 4 | No record of where the box or phone has been | Needed for tracks, geofence history, "where did I park" | M | `gpsd` (in image, BSD-2-clause); `gpsd-clients` 3.25 (main, 1.9 MB) and `python3-gps` (0.6 MB) not yet in image | Track on/off, trail line | Gateway samples gpsd into a track table; phone needs a foreground service (background location is off today) |
| 5 | No directions or routing | The other first-day request | L | `routino` 3.4.3 (main, 1.5 MB, GPL-3+ with AGPL-3+ files: flag); `pgrouting` via `postgresql-17-pgrouting` 3.7.3 (needs PostGIS 3.5.2); `navit` (GPL-2, car navigation). `osrm-backend` is forky only | Route line, turn list, foot/bike/car | Routing service on the box, data prepared from the OSM extract |
| 6 | Getting a street-level region is hard | Out of the box the map stops at zoom 6 (about 45 MB); street detail needs the owner to supply a planet source or a signed catalogue, and the box ships no catalogue key | M | `pmtiles` is not in Debian; the image builds go-pmtiles (BSD-3-Clause) itself. `tilemaker` 3.0.0 (main, 4.4 MB, mixed MIT/BSD/GPL-2+) can build vector tiles from an OSM extract (output formats UNVERIFIED) | "Pick your area on the map" box-draw, size and time estimate, one approval | Ship a signed starter catalogue; draw-a-box wizard over `map.pack.extract` (`map_packs.py:92-99`) |
| 7 | Measure, draw shapes, geofences | Basic field and TAK use | M | `python3-shapely` 2.1.0 (1.6 MB), `python3-pyproj` 3.7.1 (1.9 MB), `python3-geographiclib` (0.2 MB), `proj-bin` | Draw and measure tools (MapLibre side) | Store shapes, area and length checks on the gateway |
| 8 | No MGRS or UTM display | TAK and military-style users read grids, not decimals | S | `python3-utm` 0.8.1 (main, 0.04 MB). MGRS: not found in the index | Coordinate-format switch on position card, map cursor | Small conversion helper (MGRS is custom on top of UTM) |
| 9 | No terrain: elevation, contours, hillshade | Hiking, line of sight, flood and fire planning | L | `gdal-bin` 3.10.3 (main, 4.6 MB, mostly Expat/BSD/Apache) for contours and hillshade; `python3-rasterio`; `terraintool` (SRTM) | Terrain layer toggle | Elevation data pack (SRTM/Copernicus, size and licence to check), tile build step |
| 10 | Pack freshness and phone download | OSM data ages; a 1 GB phone download restarts from zero and is not re-hashed | M | go-pmtiles `extract`; HTTP Range already supported by the archive route (`routers/map_packs.py:94-98`) | "Update available", resume | Pack age and newer-catalogue check; phone resume (`mapPacks.ts:38-50`) |
| 11 | Satellite imagery | Many people judge a place by imagery | L | `gdal-bin` `gdal2tiles` (tiling only; imagery data is the hard part) | Layer toggle | Needs an open imagery source with a usable licence; none chosen |
| 12 | Live air and sea traffic, radio positions | Situational awareness | L | `gnuais` 0.3.3 (AIS receiver), `gr-air-modes` (ADS-B). `readsb` and `dump1090` are not in the index | New layers | Receiver service and bridge; needs hardware, so later |
| 13 | Print, export map as image or PDF | Paper backup in a power cut | M | `gdal-bin`, `mapnik-utils` 4.0.7, `openstreetmap-carto` | Export button | Render job on the box |
| 14 | Sun, moon, satellite passes | Small but loved in field apps | S | `python3-astral` 3.2 (0.2 MB), `python3-ephem` 4.2, `gpredict` | Info chips | Tiny API |

### Not in Debian 13

`nominatim`, `photon`, `libpostal` (address geocoders), `valhalla`, `graphhopper`, `mbtileserver`, `go-pmtiles`/`pmtiles`, `maplibre` (native or web). `osrm-backend` exists only in forky 26.5.0. MGRS libraries and `readsb`/`dump1090` were not found in the index. `libsqlite3-mod-spatialite` 5.1.0 is in trixie (main, 7.9 MB) but its licence was not checked (UNVERIFIED). `python3-geopy` is only a client for outside geocoders, so it does not fit the offline rule.

### Licence flags

- **AGPL-3+**: files inside `routino` (Debian copyright). Run it as a separate service and keep its source offer, or choose pgRouting.
- **Mixed GPL**: `gpsbabel` (GPL-2+), `osmium-tool` (GPL-3+), `navit` (GPL-2): fine as separate tools the gateway calls, not as linked libraries in non-GPL code.
- **Data licences**: OpenStreetMap is ODbL (credit "© OpenStreetMap contributors", already shown); GeoNames is CC BY 4.0 (credit already in the API); Protomaps basemap tiles are an ODbL produced work. Imagery and elevation sets are undecided, so licence unchecked.
- `gpsd` is BSD-2-clause, `tippecanoe` and `tilemaker` are permissive mixes; check each file set before bundling.

## The five most valuable fixes (Codex tasks, in order)

**1. Phone map labels and live "follow me" (gap 2 and part of 4). Size S.**
- Goal: the phone map shows town, road and water names, and the "me" dot follows while the app is open.
- Files: `mobile/src/lib/mapPacks.ts` (`packStyle`), `mobile/src/screens/MapLibreMap.tsx`, `mobile/src/screens/MapScreen.tsx`, `mobile/src/device/location.ts`; reuse `placeLabelLayer` from `dashboard/src/pages/map/StreetMap.tsx` and the bundled glyphs.
- Done when: a phone with only a downloaded pack, in aeroplane mode, shows names at zoom 10+ and the dot moves on foot.
- Test: jest for the style (label layers present, glyph path local); a live check on the S24 with the `android-live-test` skill.

**2. Waypoints, tracks and GPX in and out (gap 3, with the gateway half of gap 4). Size M.**
- Goal: owner can drop a waypoint, record the box's GNSS track, and import or export GPX.
- Files: new `core/onemind_core/geo/tracks.py`, `routers/map_tracks.py`, `cmd/onemind/cli/maps_tracks.go`, `dashboard/src/pages/map/Tracks.tsx`; add `python3-gpxpy` to `os/rootfs/packages/debian-common.txt`.
- Done when: a GPX file imports, shows as a line, exports byte-valid GPX; recording survives a gateway restart.
- Test: gateway unit tests with a sample GPX, `make -C sdk check-stale`, a dashboard test for the screen; tracks never leave the box (no outside call).

**3. Street and address search from the box's own map data (gap 1). Size L.**
- Goal: typing a street finds it offline inside installed regions, with a clear "street level" label.
- Files: a builder next to `os/rootfs/build-gazetteer.py` (reads an OSM extract via `osmium-tool`, writes SQLite FTS), `core/onemind_core/geo/places.py` (street tier), `GoToTown.tsx` rename to a general Search, mobile search box.
- Done when: a regional pack plus its street index answers "Main St" with a position and `street_level: true`; with no street index the old town search still works.
- Test: `core` tests on a tiny fixture extract; ranking and accent tests like the existing place tests; licence note (ODbL) added to the notice file.

**4. "Pick your area" region wizard with a signed starter catalogue (gap 6). Size M.**
- Goal: a non-technical owner draws a box (or picks a named area), sees size and time, approves once, and has street maps, without supplying keys or URLs.
- Files: `dashboard/src/pages/map/MapData.tsx` (new `RegionPicker.tsx`), `geo/map_packs.py` (size estimate), the catalogue and key procedure (founder decision first, see questions).
- Done when: on a fresh box with a planet source set, a drawn box produces an Approvals card with bytes and time, and the pack appears on the Map after approval.
- Test: `maps_region_test.go` style tests, `MapData.test.tsx` cases, one lab run on the R530 VM.

**5. Measure, draw and MGRS/UTM readout (gaps 7 and 8). Size M.**
- Goal: measure distance and area, draw a shape or geofence, and switch coordinates to decimal, UTM or MGRS.
- Files: `dashboard/src/pages/map/StreetMap.tsx` plus a new tools module, `PositionCard.tsx`, gateway shapes storage; `python3-utm`, `python3-shapely`, `python3-pyproj` added to the image.
- Done when: a 2-point measure matches `python3-geographiclib` to the metre in tests, and a saved shape survives reload; the human approval rule is kept (shapes are data, they actuate nothing).
- Test: unit tests with known coordinate pairs; a TAK-user check of MGRS on a real device.

Directions (gap 5) is next after these: it is large and needs the founder's engine choice.

## Open questions for the founder

1. **Starter map data.** Should the image carry a bigger built-in map (for example one country at street level, hundreds of MB) or keep the 45 MB world overview and make the first region download a guided step? This decides how real "works offline out of the box" is.
2. **Who signs the region catalogue?** The box ships no key today (`MapData.tsx:64`), so no one can add a region without setting up their own. The signing key belongs in the ceremony or a release key; your call.
3. **Directions engine and licence.** Routino carries AGPL files, pgRouting needs a database, OSRM is not in Debian 13, Valhalla is not in Debian. Which matters more: Debian-native (routino or pgRouting) or best quality (build Valhalla ourselves)?
4. **Tracking and privacy.** Is a recorded track of the box or phone acceptable as local-only data, with an explicit start and stop, given the rule that personal tracking stays out?
5. **Imagery and terrain sources.** Is there an open, offline-friendly imagery or elevation set you want, or do we skip both for 1.0?
6. **TAK on a real device.** The MBTiles TAK package is untested on ATAK and iTAK. Do you want that test before more map-to-TAK work?
7. **Naming.** The "World" screen is a data-bridge list, not a map. Rename it, or fold it into Map as a "Sources" tab?
8. **Robotics.** Robot positions would arrive as another asset layer through the one-door SDK; the work stays parked, but the layer needs no map change.
