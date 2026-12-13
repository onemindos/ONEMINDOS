#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Build once, check before use (test/qemu/CRITERIA.md section 11): image.yml builds the rootfs tar, each fixture set
# and the Secure Boot test image ONCE per run, in its own job, and every leg that boots one checks its SHA-256 before
# it uses it. The checksum reaches the leg as a job output (through GitHub), never next to the bytes it vouches for.
#
#   built-once.sh sum FILE                 print sha256=<hex> of FILE (for $GITHUB_OUTPUT)
#   built-once.sh check FILE SHA256        exit 1 unless FILE has exactly that SHA-256
#   built-once.sh pack DIR ARCHIVE         out/DIR -> ARCHIVE (tar --sparse: disk.img is a 32 GiB sparse file and must
#                                          stay sparse); prints sha256=<hex> of ARCHIVE
#   built-once.sh unpack ARCHIVE SHA256    check ARCHIVE, extract it into out/, delete it, then check the set's own
#                                          SHA256SUMS (mkfixtures.sh writes one; pack writes one where none exists)
# Run from the repository root.
set -eu

die() { echo "built-once: $*" >&2; exit 1; }
hexsum() { sha256sum -- "$1" | cut -d' ' -f1; }
want_sha() { printf '%s' "$1" | grep -Eqx '[0-9a-f]{64}' || die "expected a 64-digit SHA-256, got '$1' (did the build job fail?)"; }

cmd=${1:-}
case "$cmd" in
  sum)
    [ $# -eq 2 ] && [ -f "$2" ] || die "usage: sum FILE"
    echo "sha256=$(hexsum "$2")" ;;
  check)
    [ $# -eq 3 ] || die "usage: check FILE SHA256"
    want_sha "$3"; [ -f "$2" ] || die "$2 is missing"
    got=$(hexsum "$2")
    [ "$got" = "$3" ] || die "$2: SHA-256 $got, the build job published $3; refusing to use it"
    echo "built-once: $2 matches the build job's SHA-256 $3" ;;
  pack)
    [ $# -eq 3 ] || die "usage: pack DIR ARCHIVE"
    d=$2; a=$3
    case "$d" in */*|.*|'') die "DIR is one folder name under out/, got '$d'";; esac
    [ -d "out/$d" ] || die "out/$d is missing"
    [ -f "out/$d/disk.img" ] || die "out/$d/disk.img is missing"
    if [ ! -f "out/$d/SHA256SUMS" ]; then
      sums=$(cd "out/$d" && find . -maxdepth 1 -type f | sed 's|^\./||' | LC_ALL=C sort | xargs sha256sum)
      printf '%s\n' "$sums" > "out/$d/SHA256SUMS"
    fi
    ( cd "out/$d" && sha256sum -c --quiet SHA256SUMS ) || die "out/$d does not match its own SHA256SUMS"
    mkdir -p "$(dirname "$a")"
    tar --sparse --numeric-owner -cf "$a" -C out "$d"
    ls -ls "$a" >&2
    echo "sha256=$(hexsum "$a")" ;;
  unpack)
    [ $# -eq 3 ] || die "usage: unpack ARCHIVE SHA256"
    a=$2; sh "$0" check "$a" "$3"
    # One listing (a second full read of a multi-GB archive costs minutes on the R530's disks): one top folder only.
    tops=$(tar -tf "$a" | cut -d/ -f1 | LC_ALL=C sort -u)
    d=$tops
    case "$d" in *[!A-Za-z0-9._-]*|.*|'') die "$a: expected one top folder, found: $tops";; esac
    mkdir -p out; rm -rf "out/$d"
    tar --sparse --no-same-owner -xf "$a" -C out
    rm -f "$a"
    ( cd "out/$d" && sha256sum -c SHA256SUMS ) || die "out/$d does not match its SHA256SUMS"
    echo "built-once: out/$d ready (archive and contents checked)" ;;
  *) sed -n '3,13p' "$0" >&2; exit 2 ;;
esac
