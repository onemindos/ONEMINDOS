#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# The built-in world map and place index, so the map is never blank and works 100% offline (founder 2026-12-06,
# docs/learning/founder/20-many-images-one-fix-and-safe-updates.md section 3). Pins: os/versions.lock.yaml builtin_map.
#   fetch-basemap.sh <dest-dir>          (dest-dir becomes /usr/lib/onemind/maps in the image)
# Set BASEMAP_INPUTS_DIR to an absolute, symlink-free directory to reuse local place inputs.
# Needs curl, unzip, python3 and Go (GO, default "go") on the build machine. The output is the same for every arch.
#
# 1. World base map: zoom 0 to 6 of the Protomaps basemap build 20260811 (v4.15.1, OpenStreetMap + Natural Earth,
#    ODbL; the map shows "© OpenStreetMap"). That build is the last of its version, which Protomaps keeps for good
#    (docs.protomaps.com/basemaps/downloads). go-pmtiles reads only the low-zoom byte ranges (about 45 MB of a 137 GB
#    file) and writes the same bytes every time, so the result is checked against one sha256 (two runs matched).
# 2. Place index: GeoNames cities1000 + admin1 codes (CC BY 4.0), the copies the Internet Archive kept on
#    2026-11-01/03 (geonames.org itself rewrites the files every day, so they cannot be pinned there).
#    build-gazetteer.py turns them into a 14 MB read-only SQLite index (towns and cities, not streets).
set -eu
DEST=$1
GO=${GO:-go}
PMTILES_MODULE=github.com/protomaps/go-pmtiles@v1.31.2
BUILD_URL=https://build.protomaps.com/20260811.pmtiles
MAXZOOM=6
WORLD_SHA=de38ee3e52e2c7785cc191e8b9e24a0833ac7b6ca9e3ae193f231345636162ee
WORLD_BYTES=44759579
CITIES_URL=https://web.archive.org/web/20261101130822id_/http://download.geonames.org/export/dump/cities1000.zip
CITIES_SHA=b147460ad1e6d31e2f887fa4472fce5c9fc933c22319b9627b2d7834a0b1ebfc
ADMIN1_URL=https://web.archive.org/web/20261103104743id_/https://download.geonames.org/export/dump/admin1CodesASCII.txt
ADMIN1_SHA=2e4867f5397acb056ea26377601b57af37cb4c81399770225018e9e439e91ad3
HERE=$(dirname "$0")

# The place inputs have digest pins but no separate byte-count pins.
check_place() {
  [ ! -L "$2" ] && [ -f "$2" ] || {
    echo "fetch-basemap: expected a regular place input: $2" >&2
    return 1
  }
  checksum=$(sha256sum < "$2") || return 1
  if [ "${checksum%% *}" != "$1" ]; then
    printf '%s: FAILED\n' "$2"
    return 1
  fi
  printf '%s: OK\n' "$2"
}

place_inputs() {
  place_dest=$1
  place_source=$2
  place_mode=$3
  if [ -n "$place_source" ]; then
    # Reject symlinked directories and ancestors, including on a restored hit.
    [ "$(CDPATH='' cd -P -- "$place_source" && pwd -P)" = "$place_source" ] || {
      echo "fetch-basemap: invalid place input directory" >&2
      return 1
    }
    for path in "$place_source"/* "$place_source"/.[!.]* "$place_source"/..?*; do
      [ -e "$path" ] || [ -L "$path" ] || continue
      case "${path##*/}" in
        cities1000.zip|admin1.txt) ;;
        *) echo "fetch-basemap: unexpected entry in place input directory" >&2; return 1 ;;
      esac
    done
    # Check all supplied files before copying any or fetching a missing one.
    for name in cities1000.zip admin1.txt; do
      case "$name" in
        cities1000.zip) sha=$CITIES_SHA ;;
        admin1.txt) sha=$ADMIN1_SHA ;;
      esac
      path=$place_source/$name
      if [ "$place_mode" = verify ] || [ -e "$path" ] || [ -L "$path" ]; then
        check_place "$sha" "$path" || return 1
      fi
    done
  fi
  [ "$place_mode" != verify ] || return 0
  for name in cities1000.zip admin1.txt; do
    case "$name" in
      cities1000.zip) url=$CITIES_URL ;;
      admin1.txt) url=$ADMIN1_URL ;;
    esac
    path=$place_dest/$name
    if [ -n "$place_source" ] && [ -f "$place_source/$name" ]; then
      if [ "$place_source" != "$place_dest" ]; then
        cp -P -- "$place_source/$name" "$path" || return 1
      fi
    else
      python3 -I "$HERE/download-basemap-input.py" "$url" "$path" || return "$?"
    fi
  done
  status=0
  check_place "$CITIES_SHA" "$place_dest/cities1000.zip" || status=1
  check_place "$ADMIN1_SHA" "$place_dest/admin1.txt" || status=1
  return "$status"
}

case "$DEST" in
  --place-cache-key) printf 'basemap-places-v1-%s-%s\n' "$CITIES_SHA" "$ADMIN1_SHA"; exit ;;
  --prepare-places) place_inputs "${2:?missing place input directory}" "$2" fetch; exit ;;
  --verify-places) place_inputs "${2:?missing place input directory}" "$2" verify; exit ;;
esac

T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
# go install checks the module against go.sum's checksum database (sum.golang.org).
GOBIN="$T/bin" GOFLAGS=-mod=mod CGO_ENABLED=0 "$GO" install "$PMTILES_MODULE"
# The extract reads byte ranges from a far CDN and has no retry of its own: a reset connection failed three image
# builds on 2026-12-06/07 (one stopped the first signed release). Try up to 5 times; the sha256 below is still
# the only thing that decides whether the file is right.
n=0
until "$T/bin/go-pmtiles" extract "$BUILD_URL" "$T/world.pmtiles" --maxzoom="$MAXZOOM"; do
  n=$((n + 1))
  [ "$n" -lt 5 ] || { echo "fetch-basemap: the world map extract failed 5 times" >&2; exit 1; }
  echo "fetch-basemap: extract failed (try $n of 5), retrying in $((n * 15)) s" >&2
  rm -f "$T/world.pmtiles"
  sleep $((n * 15))
done
echo "$WORLD_SHA  $T/world.pmtiles" | sha256sum -c -
[ "$(wc -c < "$T/world.pmtiles")" -eq "$WORLD_BYTES" ]

place_inputs "$T" "${BASEMAP_INPUTS_DIR:-}" fetch
unzip -q -o "$T/cities1000.zip" cities1000.txt -d "$T"

# A built-in pack is an ordinary pack folder (core geo/map_packs.py): <id>/archive.pmtiles + <id>/pack.json,
# marked source "builtin", read from the read-only image. Owner packs on /data are listed first and win.
install -d -m 0755 "$DEST/world-overview" "$DEST/places"
install -m 0644 "$T/world.pmtiles" "$DEST/world-overview/archive.pmtiles"
cat > "$DEST/world-overview/pack.json" <<EOF
{"id": "world-overview", "region": "World overview (zoom 0-6)", "bytes": $WORLD_BYTES, "sha256": "$WORLD_SHA", "installed_at": "2026-08-11T04:00:00Z", "source": "builtin", "bbox": [-180.0, -85.051129, 180.0, 85.051129]}
EOF
chmod 0644 "$DEST/world-overview/pack.json"
python3 -I "$HERE/build-gazetteer.py" "$T/cities1000.txt" "$T/admin1.txt" "$DEST/places/cities.sqlite"
chmod 0644 "$DEST/places/cities.sqlite"
cat > "$DEST/NOTICE" <<'EOF'
Built-in OneMind map data (read-only, replaced by each OS update)

world-overview/archive.pmtiles
  Protomaps basemap build 20260811 (v4.15.1), zoom 0-6. Map data © OpenStreetMap contributors,
  available under the Open Database License (ODbL) 1.0: https://www.openstreetmap.org/copyright
  Low zooms include Natural Earth (public domain). Tiles: Protomaps (https://protomaps.com).

places/cities.sqlite
  GeoNames cities1000 and admin1 codes (2026-11-01), https://www.geonames.org/
  licensed under Creative Commons Attribution 4.0: https://creativecommons.org/licenses/by/4.0/
  Changed: only names, state, country, position and population kept, put into an SQLite index.
EOF
chmod 0644 "$DEST/NOTICE"
echo "built-in map: world-overview z0-$MAXZOOM ($WORLD_BYTES bytes) and place index, sha256 verified"
