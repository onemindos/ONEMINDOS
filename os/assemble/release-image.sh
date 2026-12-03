#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Release-keyed image for the installer stick (#234, D-010; os/boards/installer-x86_64/UPDATES.md): assemble <board>
# from a rootfs tar with the RELEASE CA as its RAUC keyring, so a box installed from it accepts every later release
# bundle of the channel. Runs in the tools container, like dev-image.sh (`make release-image`):
#   TRUSTDIR=/trust VERSION=0.1.20261112025704 BOARD=x86_64-efi ROOTFS=/out/rootfs.tar release-image.sh /out/image-x86_64-efi
# TRUSTDIR holds ONLY keyring.pem: the public CA certificate the release bundles verify against, as written by
# os/update/build-release.sh (<bundle>.keyring.pem) and picked by scripts/release/installer-payload.py.
# No signing key is used or accepted: the image is assembled without --cert/--key, so no bundle is made here (the
# channel's bundles come from build-release.sh). Refused: any other file in TRUSTDIR, a PEM block that is not a
# certificate, a development version, SECUREBOOT=1. Without release keys the image is `make image` (dev-image.sh).
# After assembly the keyring is read back from the assembled tree (<work>/tree/etc/rauc/keyring.pem, the tree the root
# filesystem is packed from) and must be byte for byte the given CA; release-ca.cert.pem next to the image is that
# read-back file, not a copy of the input. If it is missing or differs (an assembler that ignores or replaces
# --keyring), the image and its SHA256SUMS are removed and the run is refused, so `make installer` cannot pack it.
# The TUF root is read back from the same tree (rv8 F16): tuf-security-root.json next to the image is the tree's
# /usr/lib/onemind/tuf/security/root.json, absent when the tree has none; check-release-image.sh compares it with the
# committed root, because a box without it never updates.
set -eu
OUTDIR=$1; : "${BOARD:?}" "${ROOTFS:?}" "${VERSION:?}"
SRC=$(cd "$(dirname "$0")/../.." && pwd)
die() { echo "REFUSED: $*" >&2; exit 2; }
[ -n "${TRUSTDIR:-}" ] || die "TRUSTDIR (the release CA certificate) is not set; without release keys use dev-image.sh (make image)"
case "$VERSION" in *-dev*) die "'$VERSION' is a development version; a release-keyed image carries a release version" ;; esac
[ "${SECUREBOOT:-0}" = 0 ] || die "SECUREBOOT=1 needs the release Secure Boot key, which this path does not take (os/secureboot/README.md)"
# Names only: nothing in TRUSTDIR but keyring.pem is ever opened.
for f in "$TRUSTDIR"/* "$TRUSTDIR"/.[!.]*; do
  [ -e "$f" ] || continue
  [ "$(basename "$f")" = keyring.pem ] || die "TRUSTDIR holds $(basename "$f"); only keyring.pem (the public CA certificate) may be given"
done
CA=$TRUSTDIR/keyring.pem
[ -s "$CA" ] || die "TRUSTDIR has no keyring.pem"
# Certificates only (checked quietly, nothing from the file is printed): a private key is refused, not used.
if grep -q 'PRIVATE KEY' "$CA"; then die "keyring.pem holds a private key; give the CA certificate only"; fi
grep -q '^-----BEGIN CERTIFICATE-----' "$CA" || die "keyring.pem holds no certificate"
if grep '^-----BEGIN ' "$CA" | grep -qv '^-----BEGIN CERTIFICATE-----'; then die "keyring.pem holds a PEM block that is not a certificate"; fi
W=$(mktemp -d /tmp/work.XXXXXX); trap 'rm -rf "$W"' EXIT
mkdir -p "$OUTDIR"
# Nothing from an older run (dev-image.sh or this script) may sit next to the new image: a stale dev CA, bundle,
# disk image or package list would be packed or kept as if it belonged to this one.
rm -f "$OUTDIR/SHA256SUMS" "$OUTDIR/dev-ca.cert.pem" "$OUTDIR/release-ca.cert.pem" "$OUTDIR/db.crt" "$OUTDIR/tuf-security-root.json" \
  "$OUTDIR"/*.raucb "$OUTDIR/onemind-$BOARD-"*.img "$OUTDIR/onemind-$BOARD-"*.packages.txt
# A board may name its own assembler with the same CLI (board.yaml `assembler:`), as in dev-image.sh.
ASM=$(sed -n 's/^assembler: *\([^ #]*\).*/\1/p' "$SRC/os/boards/$BOARD/board.yaml"); ASM=${ASM:-os/assemble/assemble.py}
python3 -I "$SRC/$ASM" image --board "$BOARD" --rootfs "$ROOTFS" --work "$W" \
  --version "$VERSION" --keyring "$CA" --out-dir "$OUTDIR"
# What the image really holds: the keyring finalize() installed in the tree the root filesystem was made from.
IMGCA=$W/tree/etc/rauc/keyring.pem
if [ ! -s "$IMGCA" ] || ! cmp -s "$IMGCA" "$CA"; then
  rm -f "$OUTDIR/SHA256SUMS" "$OUTDIR/onemind-$BOARD-$VERSION.img" "$OUTDIR/onemind-$BOARD-$VERSION.packages.txt"
  die "the assembled image's /etc/rauc/keyring.pem is missing or is not the given release CA ($ASM ignored or replaced --keyring); image removed"
fi
cp "$IMGCA" "$OUTDIR/release-ca.cert.pem"
IMGROOT=$W/tree/usr/lib/onemind/tuf/security/root.json
if [ -e "$IMGROOT" ]; then cp "$IMGROOT" "$OUTDIR/tuf-security-root.json"; fi
echo "release-keyed image ready in $OUTDIR (keyring: the release CA; no signing key used, no bundle made)"
