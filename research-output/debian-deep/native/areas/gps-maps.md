# GPS, time and maps: what Debian 13 gives OneMind natively

Area: gpsd, chrony/ntpsec/PTP, rtklib, gpsbabel, the GIS blend (gdal, proj, postgis, qgis, grass), OSM tools, tile tools, offline routing and geocoding, mapnik, weather.
Method: every name, version, section and size below comes from the shared Debian index (trixie, trixie-backports, forky). Licences come from each source package's `debian/copyright` on sources.debian.org (fetched 2026-12-07). Sizes are the packages' Installed-Size, **direct packages only, not their dependencies**, so real installs are bigger (qgis especially). This is not legal advice.

Words used once: **GNSS** = satellite positioning (GPS, Galileo, GLONASS, BeiDou). **NMEA** = the text lines a GPS receiver prints. **PPS** = a once-a-second electrical pulse from a GPS receiver that sets the clock very precisely. **PTP** = a way for machines on one LAN to share a very exact clock. **RTK** = a correction method that turns metre-level GPS into centimetre-level. **PMTiles / MBTiles** = one file holding all map tiles. **Vector tile** = map data sent as shapes the screen draws, not as pictures. **sysext** = a signed add-on layer systemd mounts over a read-only image.

## (a) Answer first: what Debian 13 gives us here

1. **Position and time are fully native.** `gpsd` 3.25, `chrony` 4.6.1, `linuxptp` 4.2, `pps-tools` and `rtklib` are all in `main`. We already ship `gpsd` and `chrony`; the gaps are PPS and PTP tools, which cost under 3 MB.
2. **Map making is native.** `tilemaker` 3.0.0, `tippecanoe` 2.53.0, `osmium-tool` 1.18.0, `osm2pgsql` 2.1.1, `gdal-bin` 3.10.3 and `mapnik` 4.0.7 can turn OpenStreetMap data into vector tiles on a OneMind box, with no outside service.
3. **A whole GIS workstation is native.** `qgis` 3.40.6, `grass` 8.4.1, `postgis` 3.5.2 (for PostgreSQL 17, which we already run) and `postgresql-17-pgrouting` 3.7.3 are all `main`, all free software.
4. **Offline routing and address search are NOT in Debian 13.** `osrm-backend` only arrives in forky (Debian 14); Valhalla, GraphHopper, Nominatim, Photon, Pelias and libpostal are in no Debian suite. This is the real gap; the native fallback is `pgrouting` on PostGIS (routing) and a custom address table (search).
5. **Our current map path is mostly not Debian, on purpose.** Packs are PMTiles served by our gateway and drawn by MapLibre. Debian has no `pmtiles`, `planetiler`, `maplibre` or MBTiles server; `tilemaker` and `ogr2ogr` (in `gdal-bin`) are the native build tools around them.

## (b) Add to the base image (small, universally useful)

Already in our image (direct): `gpsd`, `chrony`, `tzdata`. Index says our image lacks everything below. Budget idea: about 3 MB direct.

| Package | Version | Component | Size MB | Licence | What it gives a OneMind box |
|---|---|---|---|---|---|
| gpsd-tools | 3.25-5+deb13u2 | main | 1.05 | BSD-2-Clause (ISC parts) | `gpsctl`, `gpspipe`, `gpsmon`: set receiver speed/mode, read the raw feed, diagnose "no fix" without Python. Index lists no python3 dependency for this package; our `debian-common.txt` comment says it pulls python3. **Check the real closure in a built image** |
| pps-tools | 1.0.2-2 | main | 0.09 | GPL-2+ (checked) | `ppstest`: proves a GPS receiver's once-a-second pulse arrives; needed to make the box clock a true time server |
| linuxptp | 4.2-1 | main | 0.99 | GPL-2+ | `ptp4l`/`phc2sys`: exact clock sharing between boxes and with cameras, radios, industrial gear that speak PTP |
| python3-gps | 3.25-5+deb13u2 | main | 0.63 | BSD-2-Clause | Official Python client for gpsd. Only if the gateway wants it; today it reads gpsd's JSON on loopback directly, so likely **skip** |

Not for the base: `gpsd-clients` (pulls GTK, matplotlib; our own comment measured +410 MB), `qgis`, `postgis` (PostGIS adds about 48 MB on top of the PostgreSQL we already have: see kit 3), `gdal-bin` (needs `python3-gdal` and `libgdal36`, 29 MB).
Switching chrony for ntpsec or ntpd-rs is **not recommended**: chrony already does GPS (SHM/SOCK refclock), NTS and PTP clocks, and is the Debian-native pick.

## (c) Kits for this area

Sizes are `q.py size` sums of the listed packages, direct only (real closure larger). Licence column is the union seen in each source's copyright file.

| Kit | Packages | Direct size | Licences | Delivery |
|---|---|---|---|---|
| **1. Time and Position** | gpsd (have), chrony (have), gpsd-tools, pps-tools, linuxptp, python3-gps. Survey add-on: rtklib, gnss-share, gpsbabel, python3-gpxpy | core 2.76 MB; survey add-on 13.71 MB | BSD-2-Clause, GPL-2/2+, GPL-3+ (gnss-share), LGPL-2.1+ and an "IERS-Conventions-Software" licence in rtklib | Core: **base image**. Survey add-on: **signed tool pack (sysext)** |
| **2. Map Maker** (turn OSM data into packs, on the box) | gdal-bin, python3-gdal, libgdal36, gdal-data, proj-bin, proj-data, libproj25, python3-pyproj, python3-shapely, python3-mercantile, libsqlite3-mod-spatialite, spatialite-bin, sqlite3, tilemaker, tippecanoe, osmium-tool, osmctools, osm2pgsql, gpsbabel, python3-gpxpy | 99.08 MB | MIT/Expat, BSD, Apache-2.0, GPL-2+, GPL-3+, LGPL-2.1+, MPL-1.1 or GPL (spatialite), FTWPL (tilemaker) | **Signed tool pack (sysext)**; also usable as a build-worker container. Our own `tools/maps/` doc already says gdal-bin stays off the base image |
| **3. GIS Workstation** (a real desktop GIS plus a spatial database) | qgis, qgis-common, qgis-providers, qgis-providers-common, qgis-plugin-grass(+common), qgis-provider-grass, grass-core, grass-gui, postgis, postgresql-17-postgis-3(+scripts), postgresql-17-pgrouting(+scripts), osm2pgrouting | 300.81 MB (qgis closure is much larger: UNVERIFIED) | GPL-2+ (qgis, grass, postgis, pgrouting, osm2pgsql), GPL-3+ parts, LGPL, BSD-3, Apache-2.0, CC-BY-SA data/docs, ODbL test data | **App container or offline pack** (not sysext: too big, many libraries). Database part only (postgis, postgresql-17-postgis-3(+scripts), postgresql-17-pgrouting(+scripts), osm2pgrouting, 55.66 MB) could be a sysext for the k3s Postgres |
| **3b. Tile Server add-on** (classic raster tiles, a mirror of OSM-style maps) | renderd, openstreetmap-carto(+common), mapnik-utils, libmapnik4.0, mapproxy, python3-mapproxy | 38.92 MB | GPL-2+, LGPL-2.1+ (mapnik), Apache-2.0 (mapproxy), CC0/CC-BY-SA style styles | **App container**. Low priority: PMTiles + MapLibre already covers display |
| **4. Weather and Sky** | libeccodes0, libeccodes-data, libeccodes-tools, python3-eccodes, python3-cfgrib, python3-metpy, python3-xarray, python3-netcdf4, cdo, nco, metar, python3-astral, python3-skyfield | 92.51 MB | Apache-2.0 mixed with MIT and a few GPL-3 files (eccodes), BSD-3-Clause (metpy), GPL-2 (cdo), others UNVERIFIED (nco, xarray, skyfield not fetched) | **Signed tool pack (sysext)**; offline pack for forecast files (GRIB) delivered by USB or mesh |

Not a kit but worth knowing: `organicmaps` (offline maps with routing, 16.27 MB + 343.02 MB data, Apache-2.0, ODbL data) and `osrm-backend` (BSD-2-Clause) exist **only in forky**. `navit` 0.5.6 (GPL-2, car navigation, 11.9 MB with data) and `gnome-maps` 48.7 (GPL-2+, needs the internet for tiles) are in trixie but are desktop apps, not services.

## (d) Coming in Debian 14 (forky) or backports

| Package | Trixie | Forky | Trixie-backports | Why it matters |
|---|---|---|---|---|
| gpsd | 3.25-5 | 3.27.5-3 | none | newer receiver support; wait for forky |
| chrony | 4.6.1-3 | 4.9-2 | none | no urgency |
| linuxptp | 4.2-1 | 4.4-1 | none | no urgency |
| ntpsec | 1.2.3 | 1.2.5 | none | we do not use it |
| gdal-bin | 3.10.3 | 3.13.3 | none | newer PMTiles/format drivers; check before relying |
| proj-bin | 9.6.0 | 9.9.0 | none | datum data |
| postgis | 3.5.2 (PG17) | 3.7.0 (PG18) | none | tied to the PostgreSQL major version |
| pgrouting | 3.7.3 (PG17) | 4.0.2 (PG18) | none | tied to PostgreSQL major |
| osm2pgsql | 2.1.1 | 2.3.1 | **2.3.1~bpo13** | easy upgrade path now |
| osmium-tool | 1.18.0 | 1.19.1 | **1.19.1~bpo13** | easy upgrade path now |
| qgis | 3.40.6 | 3.44.16 | **3.44.16~bpo13** (also 3.40.x LTR builds) | LTR vs latest choice |
| josm (OSM editor) | 0.0.svn19369 | n/a checked | svn19700~bpo13 | optional |
| tilemaker | 3.0.0 | 3.2.0 | none | newer tile features |
| tippecanoe | 2.53.0 | 2.79.0 | none | |
| renderd | 0.8.0 | 0.9.1 | none | |
| grass-core | 8.4.1 | 8.5.0 | none | |
| organicmaps | absent | 2026.09.29-32 | absent | offline map app with routing |
| osrm-backend | absent | 26.5.0 | absent | offline car/bike/foot routing engine |

Rule from our own docs: backports are not on our image path (the image pins what it ships). Treat forky as "the version we will get when we move base", and rebuild a single source package ourselves only when a feature is blocking (osrm-backend is the candidate, see (e)).

## (e) Not in Debian 13 (people expect these)

| Expected | Status in index | Native alternative or our path |
|---|---|---|
| **OSRM** routing | `osrm-backend` is forky-only (26.5.0, 10.85 MB + `libosrm26` 40.61 MB) | Rebuild Debian's forky source on trixie (BSD-2-Clause, clean licence). Meanwhile `pgrouting` in PostGIS |
| **Valhalla**, **GraphHopper**, **OpenRouteService** | Not in any suite | Container (our k3s). Valhalla is MIT, GraphHopper Apache-2.0 (UNVERIFIED, from upstream knowledge; check before use) |
| **Nominatim**, **Photon**, **Pelias**, **libpostal** (address search) | Not in any suite | Container, or our own small search over OSM data in SQLite/Postgres. `libgeocode-glib-2-0` exists but only calls an online Nominatim, useless offline |
| **go-pmtiles** (`pmtiles` CLI), **python3-pmtiles** | Not in any suite | Already handled: we build a pinned commit from source (`tools/maps/build-pmtiles.sh`). `ogr2ogr` in `gdal-bin` can also write PMTiles (GDAL 3.8+, UNVERIFIED for 3.10.3 drivers) |
| **Planetiler** (fast planet tile builder) | Not in any suite | Java jar pinned in `os/versions.lock.yaml`; run on a build worker, never on the box |
| **MapLibre** (the map drawing library) | Only small node helpers, and those are forky-only, not in trixie (`node-maplibre-vt-pbf`, `node-maplibre-gl-style-spec`, `node-maplibre-geojson-vt`) | Ships inside our dashboard and phone app (npm). Debian has `libjs-leaflet` 1.7.1 as a fallback, raster only |
| **Martin**, **tileserver-gl**, **mbtileserver**, **pg-tileserv**, **tegola**, **mbutil** | Not in any suite | Our gateway already serves PMTiles by byte range. For raster/OSM-style: `renderd` + `mapproxy` (kit 3b) |
| **OsmAnd** | Not in any suite | `organicmaps` (forky) or our own Map app |
| **wgrib2**, **weewx**, **wview** | Not in any suite | `libeccodes-tools` (`grib_ls`, `grib_get`) reads GRIB2; `rtl-433` (in Debian, 1.18 MB) feeds weather sensors; `weewx` as container (GPL-3, UNVERIFIED) |
| **Meshtastic app** | `python3-meshtastic`, `gtk-meshtastic-client` exist | Belongs to the radio area, not here |

## (f) Name traps

| Name | What you might think | What it really is |
|---|---|---|
| `proj-bin` vs `projecteur`, `projectcenter.app` | map projections | only `proj-bin`, `proj-data`, `libproj25` are the projection library; the rest are unrelated |
| `gis-gps`, `gis-osm` | the real tools | **metapackages** (0.02 MB) that only list suggestions; not themselves a GIS |
| `grass` | the program | 0.03 MB metapackage; the program is `grass-core` (+ `grass-gui`) |
| `postgis` (0.50 MB) | the database extension | only the scripts/tools; the extension is `postgresql-17-postgis-3` (9.75 MB) + `-scripts` (37.65 MB) |
| `postgresql-17-pgrouting` vs "pgrouting" | no `pgrouting` package | the name is **not** in the index as a bare package; use the versioned one |
| `gpsd` vs `gpsd-tools` vs `gpsd-clients` | all "the GPS tools" | `gpsd` = daemon, `gpsd-tools` = small command line tools, `gpsd-clients` = GTK/matplotlib GUIs, huge closure |
| `gpsprune`, `gpsman`, `gpsshogi` | `gpsshogi` is a shogi (chess) engine | GPS prune/man are real GPS viewers, shogi is not |
| `libgps30t64`, `libqgpsmm30t64` | | `t64` suffix = the 2038-safe time rebuild; same library |
| `qgis-api-doc` | docs | 3,816 MB (3.8 GB). Never install |
| `glgrib-data` / `glgrib-testdata` | weather data | 698 MB / 914 MB sample data for a GRIB viewer; skip |
| `ntpstat`, `ntpviz` | | `ntpviz` does not exist; it is `ntpsec-ntpviz`. `ntpstat` only works with classic ntpd, not chrony |
| `indi-gpsd` | a GPS tool | INDI is astronomy-telescope control; gpsd bridge for time/position only |
| `microbegps` | a GPS tool | a metagenomics biology tool (162 MB) |
| `metar` | weather forecast | decodes airport METAR text, and needs internet to fetch it |
| `geoclue-2.0` | offline GPS | a D-Bus location service that mixes Wi-Fi/cell lookups (online); on OneMind it must read gpsd only |

## (g) Licence flags for this area

Not legal advice. All the packages recommended above are `main` (free). Nothing in `non-free` is needed.

- **AGPL:** MapServer (`cgi-mapserver`, `mapserver-bin`) contains a component marked "AGGPL or BSD-3-clause-AGG": use the permissive option or avoid MapServer. Not in our plan.
- **GPL-3+ (not AGPL) but strong copyleft:** `osmium-tool` is GPL-3+, `gnss-share` GPL-3+, `gnss-sdr` GPL-3+. Fine as separate programs we call (not linked into the gateway); keep them in a pack, with source offer.
- **GPL-2+ database tools:** PostGIS, pgRouting, osm2pgsql, QGIS, GRASS are GPL-2+. Running them as separate programs/containers is safe; do not link them into Apache-2.0 gateway code.
- **LGPL:** mapnik, geos, spatialite (alternative MPL/GPL/LGPL), marble. Dynamic linking is fine.
- **Odd licences to read before shipping:** `rtklib` ships an "IERS-Conventions-Software" licence for a few files (free to use, name and notice rules, UNVERIFIED terms); `tilemaker` includes FTWPL, Beerware and OFL-1.1 parts; `eccodes` is mostly Apache-2.0 (patent grant, good) with MIT and some GPL-3 files.
- **ODbL (data, not code):** OpenStreetMap data is ODbL, so any pack we hand out needs attribution and share-alike on the *database*. Debian source packages of `osm2pgsql`, `osrm-backend`, `organicmaps`, `josm` carry ODbL test data. Our existing pack catalogue must keep "© OpenStreetMap contributors" and mark any extra layer (MapTiler-derived 75 GB file: licence UNVERIFIED, already flagged in `docs/learning/offline-maps-toolchain.md`).
- **CC-BY-SA:** PostGIS and pgRouting docs/test data; keep out of redistributed packs.
- **Non-free items in this area:** `groops` (GNSS processing, `non-free`), `picon-weather` (`non-free`). Skip.
- **Patent/codec:** none relevant here. GNSS signals themselves are open (GPS, Galileo, BeiDou, GLONASS).
- **Research-only models:** none in this area.
- **Time:** `ntpsec` is a mixed bag (NTP licence, GPL-2, CC-BY-4.0, BSD-4-Clause variants); another reason to stay on chrony (GPL-2/2+, simple).

## (h) How it plugs into OneMind

What exists today (repo, read-only check): `gpsd` is started by a udev rule through `onemind-gpsd.service`; the gateway has `routers/position.py` and `gps.py` (GET `/v1/system/position`), `routers/clock.py` for time, `routers/map_packs.py` + `geo/map_packs.py` (signed PMTiles catalogue), `routers/map_twin.py`; `tools/maps/` builds PMTiles; the Offline Maps app is in `apps/offline-maps`; a TAK bridge design exists (`docs/architecture/TAK-NATIVE-COT-BRIDGE.md`). The audit (`docs/quality/DEBIAN-NATIVE-AUDIT-2026-12-06.md`) already marks GPS as ALREADY NATIVE.

| Package or kit | Feature that would use it | Front-end screen or control needed |
|---|---|---|
| gpsd-tools, pps-tools | Gateway "GPS health": fix type, satellites, HDOP; PPS present yes/no | Settings > Hardware > Position card: lock status, satellite count, "test receiver" button |
| chrony (+ PPS, linuxptp) | "Clock source" (internet, GPS, PTP), offset, a toggle "serve time to this network" so the box is the time server when offline | Settings > Time card: source, offset, serving on/off; warning when clock is unsynced (blocks update gate) |
| rtklib + gnss-share | Survey mode: centimetre position, base station for RTK corrections over mesh/radio | Map > "Survey" mode (advanced), saved reference points |
| gpsbabel, python3-gpxpy | Import/export GPX, KML, Garmin files; breadcrumb tracks; TAK routes | Map > Import/Export, Files "Open with Map" |
| Map Maker kit (tilemaker, osmium, tippecanoe, gdal) | "Make a map pack of my area": cut a region from OSM data, build tiles, sign locally | Map > Packs > "Custom area" (this is plan step MAP-9); progress, size estimate, storage target |
| pgrouting + postgis | Offline routing and "what is within 5 km" queries on the box database | Map > Directions panel; app/automation conditions "when entering area" |
| Address search (no Debian answer) | Offline search box in Map | Map search field; empty state "no address pack installed" |
| GIS Workstation (qgis) | Power-user analysis on the hub; talks to PostGIS | A "GIS" tile in the desktop's app list; opens in app container |
| Weather and Sky kit | Forecast and tide/solar/sun-moon cards from GRIB files received over USB/mesh/radio; sunrise/sunset locally | Home > Weather card; Map > weather layer; sunrise/sunset in Time card |
| Package manager (common to all kits) | Each kit is a signed, versioned, removable unit with licence and size shown | Settings > Add-ons: install / remove / roll back, licence tag, size, "needs restart" |

Every control that actuates something physical (RTK base station radio, PTP master on industrial gear) must follow the human-approval rule.

## (i) Five ordered next steps

1. **Add `gpsd-tools`, `pps-tools`, `linuxptp` to the base list after one real build measures the closure** (check whether `gpsd-tools` truly pulls python3; fix the comment in `debian-common.txt` if not). Build the "Position card" with fix, satellites and PPS on it. Smallest, most native gain.
2. **Make time a first-class screen:** chrony already ships; wire chrony's PPS/SOCK refclock to gpsd so a GPS-equipped box serves the LAN's time offline, with a Settings > Time card. No new package.
3. **Package the Map Maker kit as a signed sysext** (gdal, tilemaker, tippecanoe, osmium, spatialite, 99 MB direct) and ship the MAP-9 "custom area" flow on top; keep go-pmtiles/Planetiler pinned as they are.
4. **Decide offline routing and address search** (Zeus call): option A rebuild `osrm-backend` from forky source (clean BSD-2-Clause, fast); option B `pgrouting` inside our PostGIS (fully native, slower, no turn-by-turn polish); address search stays custom until a Debian-native engine exists. Record the decision in `docs/DECISIONS.md` before building.
5. **Ship Weather and Sky and GIS Workstation as optional kits** (sysext and app container), each with licence tags in the package manager screen; review the AGPL/ODbL notes above first. Revisit everything on the forky move (gpsd 3.27, gdal 3.13, postgis 3.7, osrm in main).

Checked against the Debian 13 index: 112 packages checked, 5 corrected.
