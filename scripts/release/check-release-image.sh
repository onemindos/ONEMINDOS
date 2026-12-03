#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# What a release-keyed installer image must prove before a stick is built from it (#234, D-010;
# os/boards/installer-x86_64/UPDATES.md). Run on the CI runner after `make release-image`, on a publishing run and in
# the dry-run rehearsal alike (.github/workflows/security-nightly.yml, job installer):
#   check-release-image.sh <image-dir> <release-dir> <board> <version>
# <image-dir>   the make release-image output. release-ca.cert.pem there is the keyring read back from the assembled
#               image's tree by os/assemble/release-image.sh (/etc/rauc/keyring.pem), not a copy of the input.
# <release-dir> the build job's release-<board> artifact: the signed bundle, its keyring.pem and packages.txt.
# Checks, each one fatal:
#   1. the image's keyring is byte for byte the keyring the bundle was verified against (build-release.sh);
#   2. no dev CA sits next to the image;
#   3. RAUC verifies this run's bundle with the image's keyring, as the installed box will (`rauc info --keyring` in
#      the tools container TOOLS, default onemind-tools:ci; both folders mounted read-only);
#   4. the image's package list is the one the build job scanned (Trivy, ClamAV) and signed: the image is rebuilt from
#      a second rootfs build, so a different package set fails here instead of shipping;
#   5. the image's TUF root (tuf-security-root.json, read back from its tree) is byte for byte the committed root
#      (TUF_ROOT, default os/rootfs/layers/base/usr/lib/onemind/tuf/security/root.json); with none committed the image
#      must carry none, and REQUIRE_TUF_ROOT=1 (a publishing run) fails. Without it both update services stay inert
#      (ConditionPathExistsGlob) and the box never updates (rv8 F16).
# Reads only public files (certificates, bundle, package lists); no key is read or used.
set -eu
SRC=$(cd "$(dirname "$0")/../.." && pwd)
[ $# -eq 4 ] || { echo "usage: $0 <image-dir> <release-dir> <board> <version>" >&2; exit 2; }
IMG=$1; REL=$2; BOARD=$3; VERSION=$4
B=onemind-$BOARD-$VERSION
fail() { echo "FAILED: $*" >&2; exit 1; }
[ -s "$IMG/release-ca.cert.pem" ] || fail "$IMG has no release-ca.cert.pem (not a make release-image output)"
[ -s "$REL/$B.keyring.pem" ] || fail "$REL has no $B.keyring.pem"
cmp -s "$IMG/release-ca.cert.pem" "$REL/$B.keyring.pem" ||
  fail "the image's keyring is not the keyring $B.raucb was verified against"
[ ! -e "$IMG/dev-ca.cert.pem" ] || fail "a dev CA sits next to the release-keyed image"
[ -s "$REL/$B.raucb" ] || fail "$REL has no $B.raucb"
docker run --rm -v "$(cd "$IMG" && pwd)":/img:ro -v "$(cd "$REL" && pwd)":/rel:ro "${TOOLS:-onemind-tools:ci}" \
  rauc info --keyring=/img/release-ca.cert.pem "/rel/$B.raucb" >/dev/null ||
  fail "RAUC refuses $B.raucb with the image's keyring: a box installed from this stick would refuse this release"
[ -s "$IMG/$B.packages.txt" ] || fail "$IMG has no $B.packages.txt"
[ -s "$REL/$B.packages.txt" ] || fail "$REL has no $B.packages.txt"
cmp -s "$IMG/$B.packages.txt" "$REL/$B.packages.txt" ||
  fail "the image's packages differ from the scanned and signed build's ($B.packages.txt)"
TR=${TUF_ROOT:-$SRC/os/rootfs/layers/base/usr/lib/onemind/tuf/security/root.json}
if [ -s "$TR" ]; then
  [ -s "$IMG/tuf-security-root.json" ] || fail "the image carries no TUF root (/usr/lib/onemind/tuf/security/root.json): a box installed from it would never update"
  cmp -s "$IMG/tuf-security-root.json" "$TR" || fail "the image's TUF root is not the committed root ($TR)"
else
  [ "${REQUIRE_TUF_ROOT:-0}" != 1 ] || fail "no TUF root is committed at $TR: a publishing run needs one"
  [ ! -e "$IMG/tuf-security-root.json" ] || fail "the image carries a TUF root, but none is committed at $TR"
fi
echo "ok: $B image trusts the bundle's CA, RAUC accepts the bundle with it, same packages as the signed build"
