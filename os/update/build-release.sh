#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Security-channel release for one board: rootfs tar -> system tree -> ext4 -> signed RAUC bundle
# (verity), plus release-<board>.json for os/update/tuf-repo.py. Runs in the tools container
# (os/rootfs/Containerfile target "tools"), like os/assemble/dev-image.sh.
#
# Keys (brief 30 B4.6, SB-10):
#   KEYDIR=/keys with signer.pem + signer.key + keyring.pem (the RAUC CA the image trusts): the release keys, written
#   there by CI from the ONEMIND_RAUC_* secrets. keyring.pem is required and must pass os/update/check-rauc-keys.sh
#   (a CA, not the signer, the signer chains to it with 30+ days left; rv8 F4): a signer used as its own keyring
#   would turn a leak or the yearly expiry into a re-flash of every box.
#   No KEYDIR: a THROWAWAY CA and signer are made here and deleted on exit; the output is then a
#   dry run (release-<board>.json says "dry_run": true) and must never be published.
# OVERLAY=/dir (optional): extra files laid over the tree, e.g. a dry-run TUF root at
#   /usr/lib/onemind/tuf/security/root.json.
# Boot route (D-019, Lane S): the board's own (board.yaml `boot:`, GRUB when absent); SECUREBOOT=1 or 0 overrides it,
#   as in the Makefile. On the signed-UKI route (x86_64-efi) the bundle carries one signed UKI per slot:
#   - release (KEYDIR given): SBDIR=/sb holds the db certificate and key (db.crt + db.key, or db.uri for a pkcs11:
#     token), written there by CI from the `secureboot-signing` environment. os/assemble/sbrelease.py refuses a
#     throwaway key and any db.crt that is not the committed os/secureboot/trust/db.crt. No SBDIR: refused, never a
#     quiet fall back to GRUB (that would change the box's RAUC compatible).
#   - dry run (no KEYDIR): a THROWAWAY db key, made here and deleted on exit. SBDIR on a dry run is refused, so a real
#     key never signs a bundle that is not published.
#   Either way the signed UKIs are read back out of the finished bundle and checked with sbverify, and the db
#   certificate (public) is kept as <bundle>.db.crt.
#
#   BOARD=x86_64-efi VERSION=0.1.20261112025704 SNAPSHOT=20261112T025704Z ROOTFS=/out/rootfs.tar \
#     build-release.sh /out/release-x86_64-efi
set -eu
OUTDIR=$1; : "${BOARD:?}" "${ROOTFS:?}" "${VERSION:?}" "${SNAPSHOT:?}"
SRC=$(cd "$(dirname "$0")/../.." && pwd)
die() { echo "REFUSED: $*" >&2; exit 2; }
SBR="python3 -I $SRC/os/assemble/sbrelease.py"
DRY=true
if [ -n "${KEYDIR:-}" ] && [ -s "$KEYDIR/signer.pem" ] && [ -s "$KEYDIR/signer.key" ]; then DRY=false; fi
BOOT=$(sed -n 's/^boot: *\([^ #]*\).*/\1/p' "$SRC/os/boards/$BOARD/board.yaml"); BOOT=${BOOT:-grub}
case "${SECUREBOOT:-}" in
  "") ;; 1) BOOT=efi ;; 0) BOOT=grub ;;
  *) die "SECUREBOOT must be 1 or 0, not '$SECUREBOOT'" ;;
esac
# Every Secure Boot refusal comes before anything is built or any key is copied.
if [ "$BOOT" = efi ]; then
  if [ "$DRY" = false ]; then
    [ -n "${SBDIR:-}" ] || die "a release of $BOARD is on the signed-UKI route and needs the db key (SBDIR); SECUREBOOT=0 builds the GRUB route instead (a founder exception, rv7 OS-04)"
    SBKEY=$($SBR keys --dir "$SBDIR" --mode release --pin "$SRC/os/secureboot/trust/db.crt") || exit 2
    SBCERT=$SBDIR/db.crt
  elif [ -n "${SBDIR:-}" ]; then
    die "SBDIR on a dry run (no release keys): a real db key never signs a bundle that is not published"
  fi
elif [ -n "${SBDIR:-}" ]; then
  die "SBDIR on a GRUB-route build of $BOARD: the db key would not be used"
fi
W=$(mktemp -d /tmp/rel.XXXXXX); K=$(mktemp -d); trap 'rm -rf "$W" "$K"' EXIT
chmod 700 "$K"
if [ "$BOOT" = efi ] && [ "$DRY" = true ]; then
  $SBR throwaway --dir "$K/sb"
  SBKEY=$K/sb/db.key; SBCERT=$K/sb/db.crt
  echo "DRY RUN: signing the UKIs with a throwaway db key (destroyed on exit)"
fi
if [ "$DRY" = false ]; then
  [ -s "$KEYDIR/keyring.pem" ] || { echo "refusing: release keys without keyring.pem (ONEMIND_RAUC_KEYRING_CERT = the RAUC CA)" >&2; exit 1; }
  sh "$SRC/os/update/check-rauc-keys.sh" "$KEYDIR/keyring.pem" "$KEYDIR/signer.pem" || exit 1
  cp "$KEYDIR/signer.pem" "$KEYDIR/signer.key" "$K/"
  cp "$KEYDIR/keyring.pem" "$K/ca.pem"
  echo "signing with the release key (subject: $(openssl x509 -in "$K/signer.pem" -noout -subject))"
else
  openssl req -x509 -newkey rsa:3072 -nodes -days 30 -sha256 -keyout "$K/ca.key" -out "$K/ca.pem" \
    -subj "/O=OneMind DEV (throwaway)/CN=dev-ca" 2>/dev/null
  openssl req -newkey rsa:3072 -nodes -sha256 -keyout "$K/signer.key" -out "$K/signer.csr" \
    -subj "/O=OneMind DEV (throwaway)/CN=dev-signer" 2>/dev/null
  openssl x509 -req -in "$K/signer.csr" -CA "$K/ca.pem" -CAkey "$K/ca.key" -CAcreateserial -days 30 -sha256 \
    -out "$K/signer.pem" -extfile "$SRC/os/assemble/signer.ext" 2>/dev/null
  echo "DRY RUN: no release key; signing with a throwaway CA (destroyed on exit)"
fi
set --
if [ -n "${OVERLAY:-}" ]; then set -- --overlay "$OVERLAY"; fi
A="python3 -I $SRC/os/assemble/assemble.py"
$A tree --board "$BOARD" --rootfs "$ROOTFS" --work "$W" --version "$VERSION" --keyring "$K/ca.pem" --boot "$BOOT" "$@"
$A ext4 --work "$W" --out "$W/system.ext4"
mkdir -p "$OUTDIR"
B="onemind-$BOARD-$VERSION"
set --
if [ "$BOOT" = efi ]; then set -- --sb-key "$SBKEY" --sb-cert "$SBCERT" --work "$W"; fi
$A bundle --board "$BOARD" --system "$W/system.ext4" --version "$VERSION" --cert "$K/signer.pem" \
  --key "$K/signer.key" --out "$OUTDIR/$B.raucb" "$@"
# The bundle must verify against the keyring the image ships (what a box will check).
rauc info --keyring="$K/ca.pem" "$OUTDIR/$B.raucb" > "$OUTDIR/$B.rauc-info.txt"
cp "$K/ca.pem" "$OUTDIR/$B.keyring.pem"
if [ "$BOOT" = efi ]; then
  # Read the UKIs back out of the finished bundle: each must verify against the db certificate boxes enrol.
  $SBR verify-bundle --bundle "$OUTDIR/$B.raucb" --cert "$SBCERT" || { rm -f "$OUTDIR/$B.raucb"; die "the bundle's UKIs do not verify; bundle removed"; }
  cp "$SBCERT" "$OUTDIR/$B.db.crt"
fi
cp "$W/tree/usr/lib/onemind/packages.txt" "$OUTDIR/$B.packages.txt"
# The compatible and boot route come from the tree the bundle's root was made from, not from board.yaml: one board can
# be built on either boot route, and each route has its own RAUC compatible (assemble.py route_compatible, Lane S).
COMPAT=$(sed -n 's/^compatible=//p' "$W/tree/etc/rauc/system.conf")
BOOTROUTE=$(sed -n 's/^bootloader=//p' "$W/tree/etc/rauc/system.conf")
[ -n "$COMPAT" ] && [ -n "$BOOTROUTE" ] || { echo "ERROR: no compatible= or bootloader= in the tree's system.conf" >&2; exit 2; }
if [ "$BOOT" = efi ]; then [ "$BOOTROUTE" = efi ]; else [ "$BOOTROUTE" != efi ]; fi ||
  die "the tree's system.conf says bootloader=$BOOTROUTE, but this is a $BOOT-route build"
MINFROM=$(sed -n 's/.*"min_from_version": *"\([^"]*\)".*/\1/p' "$SRC/os/update/channel.json")
cat > "$OUTDIR/release-$BOARD.json" <<EOF
{
  "schema": "onemind.release/v1",
  "board": "$BOARD",
  "version": "$VERSION",
  "compatible": "$COMPAT",
  "boot_route": "$BOOTROUTE",
  "min_from_version": "$MINFROM",
  "security": true,
  "snapshot": "$SNAPSHOT",
  "dry_run": $DRY,
  "files": {"bundle": "$B.raucb", "sbom": "$B.spdx.json", "cve_report": "$B.cve-report.json"}
}
EOF
(cd "$OUTDIR" && sha256sum "$B.raucb" > "$B.raucb.sha256")
echo "release ready: $OUTDIR/$B.raucb (dry_run=$DRY; keys destroyed)"
