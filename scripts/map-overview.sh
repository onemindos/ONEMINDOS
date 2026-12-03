#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Tier 1 of OneMap data distribution: the small world overview shipped in every image.
#
#   scripts/map-overview.sh build SOURCE OUT [MAXZOOM]   cut the world, zoom 0..MAXZOOM (default 6), then check it
#   scripts/map-overview.sh check FILE                    verify a PMTiles file and enforce the size budget
#
# SOURCE is any planet PMTiles: a local file (USB or disk, works offline) or an HTTPS URL of any host. Nothing here
# names a hosting provider. Needs the `pmtiles` CLI (go-pmtiles, BSD-3) on PATH, or PMTILES=/path/to/it.
# The size budget is OVERVIEW_MAX_BYTES (default 60000000: the z0-6 world measured about 45 MB, and the image
# holds two copies under RAUC A/B). Run it by hand or in the image build before the file is copied in.
set -euo pipefail

pm="${PMTILES:-pmtiles}"
budget="${OVERVIEW_MAX_BYTES:-60000000}"

die() { echo "map-overview: $*" >&2; exit 1; }
command -v "$pm" >/dev/null 2>&1 || die "the pmtiles tool is not installed (set PMTILES=/path/to/pmtiles)"

check() {
  local file=$1 size
  [ -f "$file" ] && [ ! -L "$file" ] || die "$file is not a file"
  "$pm" verify "$file" >/dev/null || die "$file failed pmtiles verify"
  size=$(wc -c <"$file" | tr -d ' ')
  [ "$size" -gt 0 ] || die "$file is empty"
  [ "$size" -le "$budget" ] || die "$file is $size bytes, over the budget of $budget"
  echo "ok: $file $size bytes (budget $budget) sha256 $(sha256sum "$file" | cut -d' ' -f1)"
}

case "${1:-}" in
  build)
    [ $# -ge 3 ] && [ $# -le 4 ] || die "usage: build SOURCE OUT [MAXZOOM]"
    source=$2 out=$3 zoom=${4:-6}
    case "$zoom" in ''|*[!0-9]*) die "MAXZOOM must be a whole number";; esac
    [ "$zoom" -le 15 ] || die "MAXZOOM must be 0 to 15"
    [ ! -e "$out" ] || die "$out already exists"
    case "$source" in
      https://*) ;;
      http://*) die "use an HTTPS source" ;;
      *) [ -f "$source" ] || die "$source is not a file" ;;
    esac
    tmp="$out.partial"
    trap 'rm -f "$tmp"' EXIT
    "$pm" extract "$source" "$tmp" --maxzoom="$zoom" --bbox=-180,-90,180,90
    mv "$tmp" "$out"
    trap - EXIT
    ( check "$out" ) || { rm -f "$out"; exit 1; }
    ;;
  check)
    [ $# -eq 2 ] || die "usage: check FILE"
    check "$2"
    ;;
  *) die "usage: build SOURCE OUT [MAXZOOM] | check FILE" ;;
esac
