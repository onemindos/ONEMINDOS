#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Map builder kit: turn an OpenMapTiles MBTiles file (or PMTiles) into offline map packs for the signed catalogue.
# Runs on the R530 or a droplet, never on the Mac or the base image (gdal-bin pulls python3 and needs about 2x the
# input size in free disk). Runbook: docs/learning/offline-maps-toolchain.md.
#
#   build-packs.sh --source world.mbtiles --out /scratch/maps --base-url https://maps.example/packs \
#       --sign-key map-regions.key.pem --overview --region monaco:Monaco:7.40,43.72,7.45,43.76
#
# Steps: record where the source came from, convert (ogr2ogr, pmtiles convert as fallback), pmtiles verify, cut the
# z0-8 world overview, cut regions, write pack.json and the catalogue, sign the catalogue (Ed25519).
# Tools can be overridden with PMTILES=, OGR2OGR=, PYTHON=, OPENSSL= (the tests do this).
set -euo pipefail

PMTILES=${PMTILES:-pmtiles}
OGR2OGR=${OGR2OGR:-ogr2ogr}
PYTHON=${PYTHON:-python3}
OPENSSL=${OPENSSL:-openssl}
here=$(cd "$(dirname "$0")" && pwd)
source='' out='' base_url='' sign_key='' overview=no maxzoom=14
regions=()

usage() { sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-2}"; }
while [ $# -gt 0 ]; do
  case "$1" in
    --source) source=$2; shift 2 ;;
    --out) out=$2; shift 2 ;;
    --base-url) base_url=$2; shift 2 ;;
    --sign-key) sign_key=$2; shift 2 ;;
    --overview) overview=yes; shift ;;
    --max-zoom) maxzoom=$2; shift 2 ;;
    --region) regions+=("$2"); shift 2 ;;
    -h|--help) usage 0 ;;
    *) echo "unknown option $1" >&2; usage ;;
  esac
done
[ -n "$source" ] && [ -n "$out" ] && [ -n "$base_url" ] && [ -n "$sign_key" ] || usage
[ -f "$source" ] || { echo "source file not found: $source" >&2; exit 2; }
[ -f "$sign_key" ] || { echo "signing key not found: $sign_key" >&2; exit 2; }
case "$maxzoom" in ''|*[!0-9]*) echo "--max-zoom must be a number" >&2; exit 2 ;; esac
[ "$overview" = yes ] || [ ${#regions[@]} -gt 0 ] || { echo "nothing to build: pass --overview and/or --region" >&2; exit 2; }

# Validate every region spec before the slow steps: id:Name:W,S,E,N
for spec in "${regions[@]:-}"; do
  [ -z "$spec" ] && continue
  IFS=: read -r id name bbox extra <<<"$spec"
  [[ "$id" =~ ^[a-z0-9][a-z0-9-]{0,63}$ ]] || { echo "bad region id '$id'" >&2; exit 2; }
  [ -n "$name" ] && [ -z "${extra:-}" ] || { echo "region must be id:Name:W,S,E,N ('$spec')" >&2; exit 2; }
  [[ "$bbox" =~ ^-?[0-9]+(\.[0-9]+)?,-?[0-9]+(\.[0-9]+)?,-?[0-9]+(\.[0-9]+)?,-?[0-9]+(\.[0-9]+)?$ ]] || { echo "bad bbox '$bbox'" >&2; exit 2; }
done

mkdir -p "$out/packs" "$out/tmp"
export CPL_TMPDIR="$out/tmp" GDAL_NUM_THREADS=${GDAL_NUM_THREADS:-ALL_CPUS}
need_kb=$(( $(wc -c <"$source") * 2 / 1024 ))
free_kb=$(df -Pk "$out" | awk 'NR==2 {print $4}')
[ "$free_kb" -ge "$need_kb" ] || { echo "not enough free disk in $out: need about $((need_kb/1024/1024)) GB" >&2; exit 1; }

# 1. Where did the source come from? (runbook step 1; a MapTiler download may not be redistributable)
if command -v sqlite3 >/dev/null 2>&1 && [[ "$source" == *.mbtiles ]]; then
  sqlite3 "$source" "select name || '=' || substr(value,1,200) from metadata where name <> 'json'" >"$out/source-metadata.txt"
  echo "source metadata saved to $out/source-metadata.txt (check attribution and generator before publishing)"
fi

# 2. Convert to PMTiles. ogr2ogr copies tiles directly; go-pmtiles convert is the fallback.
full="$out/full.pmtiles"
if [[ "$source" == *.pmtiles ]]; then
  full=$source
elif command -v "$OGR2OGR" >/dev/null 2>&1; then
  "$OGR2OGR" -f PMTiles "$full" "$source"
else
  echo "ogr2ogr not found, using pmtiles convert" >&2
  "$PMTILES" convert --tmpdir="$out/tmp" "$source" "$full"
fi
"$PMTILES" verify "$full"

# 3. Cut the packs. Each lives at packs/<id>/archive.pmtiles, as the gateway expects.
cut() { # id name extra-args...
  local id=$1 name=$2; shift 2
  mkdir -p "$out/packs/$id"
  "$PMTILES" extract "$full" "$out/packs/$id/archive.pmtiles" "$@"
  "$PMTILES" verify "$out/packs/$id/archive.pmtiles"
  printf '%s\n' "$name" >"$out/packs/$id/region.txt"
}
if [ "$overview" = yes ]; then cut world-overview-z8 "World overview (zoom 0 to 8)" --maxzoom=8; fi
for spec in "${regions[@]:-}"; do
  [ -z "$spec" ] && continue
  IFS=: read -r id name bbox <<<"$spec"
  cut "$id" "$name" --bbox="$bbox" --maxzoom="$maxzoom"
done

# 4. pack.json, the catalogue, and the Ed25519 signature (base64, in regions.json.sig, as geo/map_packs.py reads it).
"$PYTHON" -I "$here/pack_files.py" --packs "$out/packs" --base-url "$base_url" --catalogue "$out/regions.json"
"$OPENSSL" pkeyutl -sign -inkey "$sign_key" -rawin -in "$out/regions.json" -out "$out/regions.json.rawsig"
base64 <"$out/regions.json.rawsig" | tr -d '\n' >"$out/regions.json.sig"
rm -f "$out/regions.json.rawsig"
rm -rf "$out/tmp"
if [ "$full" = "$out/full.pmtiles" ]; then echo "kept $full (delete it when the packs are published)"; fi
echo "done: $out/regions.json (+ .sig), packs in $out/packs"
