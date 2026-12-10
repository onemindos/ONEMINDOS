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
# Split signing (security nightly, signed-UKI route only): a GitHub job has one environment, and the RAUC signer
#   (`rauc-signing`) and the db key (`secureboot-signing`) never share one. So the nightly runs this script twice:
#   - STAGE=prepare (job build, rauc-signing): tree + ext4 + the UKIs UNSIGNED (assemble.py ukis) into UKIOUT; OUTDIR
#     gets system.ext4, keyring.pem (the CA in the tree: KEYDIR's keyring.pem, or a throwaway's public half on a dry
#     run), system.conf, packages.txt and stage.json. No db key, and no RAUC signing.
#   - (job secureboot-sign, secureboot-signing: os/assemble/sbrelease.py sign-ukis signs the UKIs with the db key.)
#   - STAGE=finish (job bundle-x86_64-efi, rauc-signing): STAGEDIR = the prepare output, UKIDIR = the signed UKIs and
#     their db.crt. A release refuses a db.crt that is not the committed os/secureboot/trust/db.crt and a staged tree
#     that trusts another CA than KEYDIR's keyring.pem; a dry run takes only a throwaway db.crt and signs with a new
#     throwaway CA (the staged tree's throwaway CA died with prepare; a dry-run bundle is never published). The UKIs are
#     verified before the bundle is built and read back out of it after, exactly as in one go.
#   SBDIR is refused in both stages: the db key never sits next to the RAUC keys.
#
#   BOARD=x86_64-efi VERSION=0.1.20261112025704 SNAPSHOT=20261112T025704Z ROOTFS=/out/rootfs.tar \
#     build-release.sh /out/release-x86_64-efi
set -eu
OUTDIR=$1; : "${BOARD:?}" "${VERSION:?}" "${SNAPSHOT:?}"
[ "${STAGE:-}" = finish ] || : "${ROOTFS:?}"   # STAGE=finish bundles the staged system.ext4, not a rootfs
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
STAGE=${STAGE:-}
case "$STAGE" in
  "") ;;
  prepare|finish)
    [ "$BOOT" = efi ] || die "STAGE=$STAGE is for the signed-UKI route; a $BOOT-route build of $BOARD runs in one go"
    [ -z "${SBDIR:-}" ] || die "SBDIR with STAGE=$STAGE: the db key signs the UKIs in their own job (sbrelease.py sign-ukis), never next to the RAUC keys" ;;
  *) die "STAGE must be prepare or finish, not '$STAGE'" ;;
esac
release_keyring() {   # rv8 F4: a release's keyring is the RAUC CA, and the signer chains to it
  [ -s "$KEYDIR/keyring.pem" ] || { echo "refusing: release keys without keyring.pem (ONEMIND_RAUC_KEYRING_CERT = the RAUC CA)" >&2; exit 1; }
  sh "$SRC/os/update/check-rauc-keys.sh" "$KEYDIR/keyring.pem" "$KEYDIR/signer.pem" || exit 1
}
throwaway_ca() {      # a THROWAWAY CA (and with $1=signer a signer chained to it) in $K, destroyed on exit
  openssl req -x509 -newkey rsa:3072 -nodes -days 30 -sha256 -keyout "$K/ca.key" -out "$K/ca.pem" \
    -subj "/O=OneMind DEV (throwaway)/CN=dev-ca" 2>/dev/null
  [ "${1:-}" = signer ] || return 0
  openssl req -newkey rsa:3072 -nodes -sha256 -keyout "$K/signer.key" -out "$K/signer.csr" \
    -subj "/O=OneMind DEV (throwaway)/CN=dev-signer" 2>/dev/null
  openssl x509 -req -in "$K/signer.csr" -CA "$K/ca.pem" -CAkey "$K/ca.key" -CAcreateserial -days 30 -sha256 \
    -out "$K/signer.pem" -extfile "$SRC/os/assemble/signer.ext" 2>/dev/null
}
A="python3 -I $SRC/os/assemble/assemble.py"
B="onemind-$BOARD-$VERSION"
if [ "$STAGE" = prepare ]; then
  : "${UKIOUT:?UKIOUT names the folder for the unsigned UKIs}"
  W=$(mktemp -d /tmp/rel.XXXXXX); K=$(mktemp -d); trap 'rm -rf "$W" "$K"' EXIT
  chmod 700 "$K"
  if [ "$DRY" = false ]; then
    release_keyring
    cp "$KEYDIR/keyring.pem" "$K/ca.pem"
    echo "prepare: the tree trusts the release CA (subject: $(openssl x509 -in "$K/ca.pem" -noout -subject)); no key is used here"
  else
    throwaway_ca
    echo "DRY RUN: the tree trusts a throwaway CA (destroyed on exit); the bundle job signs with a new throwaway"
  fi
  set --
  if [ -n "${OVERLAY:-}" ]; then set -- --overlay "$OVERLAY"; fi
  $A tree --board "$BOARD" --rootfs "$ROOTFS" --work "$W" --version "$VERSION" --keyring "$K/ca.pem" --boot efi "$@"
  BOOTROUTE=$(sed -n 's/^bootloader=//p' "$W/tree/etc/rauc/system.conf")
  [ "$BOOTROUTE" = efi ] || die "the tree's system.conf says bootloader=$BOOTROUTE, but this is an efi-route build"
  mkdir -p "$OUTDIR" "$UKIOUT"
  $A ext4 --work "$W" --out "$OUTDIR/system.ext4"
  $A ukis --board "$BOARD" --work "$W" --out-dir "$UKIOUT"
  # A public certificate that CI uploads as an artifact. With the release keys, KEYDIR is written under umask 077 and
  # this runs as root in a container, so a plain cp left a root-only file the runner could not read: every build of
  # the first real release run failed at its upload step (EACCES on keyring.pem, run 47870537694).
  install -m 0644 "$K/ca.pem" "$OUTDIR/keyring.pem"
  cp "$W/tree/etc/rauc/system.conf" "$OUTDIR/system.conf"
  cp "$W/tree/usr/lib/onemind/packages.txt" "$OUTDIR/packages.txt"
  printf '{"schema": "onemind.release-stage/v1", "board": "%s", "version": "%s", "snapshot": "%s", "dry_run": %s}\n' \
    "$BOARD" "$VERSION" "$SNAPSHOT" "$DRY" > "$OUTDIR/stage.json"
  echo "staged: $OUTDIR (tree, system.ext4) and unsigned UKIs in $UKIOUT (dry_run=$DRY); next: sbrelease.py sign-ukis"
  exit 0
fi
if [ "$STAGE" = finish ]; then
  : "${STAGEDIR:?STAGEDIR names the STAGE=prepare output}" "${UKIDIR:?UKIDIR names the signed UKIs (sbrelease.py sign-ukis)}"
  for f in system.ext4 keyring.pem system.conf packages.txt stage.json; do
    [ -s "$STAGEDIR/$f" ] || die "STAGEDIR has no $f (not a STAGE=prepare output)"
  done
  grep -q "\"board\": \"$BOARD\", \"version\": \"$VERSION\"" "$STAGEDIR/stage.json" ||
    die "the staged tree is not $BOARD $VERSION"
  grep -q "\"dry_run\": $DRY}" "$STAGEDIR/stage.json" ||
    die "the staged tree and this bundle disagree on dry_run (this bundle: $DRY): a release bundle carries a release tree"
  [ "$(sed -n 's/^bootloader=//p' "$STAGEDIR/system.conf")" = efi ] || die "the staged tree is not on the efi route"
  [ -s "$UKIDIR/db.crt" ] || die "UKIDIR has no db.crt (sbrelease.py sign-ukis writes it)"
  W=$(mktemp -d /tmp/rel.XXXXXX); K=$(mktemp -d); trap 'rm -rf "$W" "$K"' EXIT
  chmod 700 "$K"
  if [ "$DRY" = false ]; then
    release_keyring
    cmp -s "$KEYDIR/keyring.pem" "$STAGEDIR/keyring.pem" ||
      die "the staged tree trusts another CA than the release keyring.pem: a box would refuse this bundle's successors"
    SBCERT=$SRC/os/secureboot/trust/db.crt
    $SBR check-cert --cert "$UKIDIR/db.crt" --mode release --pin "$SBCERT" || exit 2
    cp "$KEYDIR/signer.pem" "$KEYDIR/signer.key" "$K/"
    cp "$KEYDIR/keyring.pem" "$K/ca.pem"
    echo "signing with the release key (subject: $(openssl x509 -in "$K/signer.pem" -noout -subject))"
  else
    SBCERT=$UKIDIR/db.crt
    $SBR check-cert --cert "$SBCERT" --mode rehearsal || exit 2
    throwaway_ca signer
    echo "DRY RUN: no release key; signing with a throwaway CA (destroyed on exit); UKIs signed with a throwaway db key"
  fi
  $SBR verify-ukis --dir "$UKIDIR" --cert "$SBCERT" || die "the signed UKIs do not verify; nothing was bundled"
  mkdir -p "$OUTDIR"
  $A bundle --board "$BOARD" --system "$STAGEDIR/system.ext4" --version "$VERSION" --cert "$K/signer.pem" \
    --key "$K/signer.key" --out "$OUTDIR/$B.raucb" --uki-dir "$UKIDIR"
  # The staged tree's files where the one-go path has them, so the record below is written the same way.
  mkdir -p "$W/tree/etc/rauc" "$W/tree/usr/lib/onemind"
  cp "$STAGEDIR/system.conf" "$W/tree/etc/rauc/system.conf"
  cp "$STAGEDIR/packages.txt" "$W/tree/usr/lib/onemind/packages.txt"
else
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
  release_keyring
  cp "$KEYDIR/signer.pem" "$KEYDIR/signer.key" "$K/"
  cp "$KEYDIR/keyring.pem" "$K/ca.pem"
  echo "signing with the release key (subject: $(openssl x509 -in "$K/signer.pem" -noout -subject))"
else
  throwaway_ca signer
  echo "DRY RUN: no release key; signing with a throwaway CA (destroyed on exit)"
fi
set --
if [ -n "${OVERLAY:-}" ]; then set -- --overlay "$OVERLAY"; fi
$A tree --board "$BOARD" --rootfs "$ROOTFS" --work "$W" --version "$VERSION" --keyring "$K/ca.pem" --boot "$BOOT" "$@"
$A ext4 --work "$W" --out "$W/system.ext4"
mkdir -p "$OUTDIR"
set --
if [ "$BOOT" = efi ]; then set -- --sb-key "$SBKEY" --sb-cert "$SBCERT" --work "$W"; fi
$A bundle --board "$BOARD" --system "$W/system.ext4" --version "$VERSION" --cert "$K/signer.pem" \
  --key "$K/signer.key" --out "$OUTDIR/$B.raucb" "$@"
fi
# The bundle must verify against the keyring the image ships (what a box will check).
rauc info --keyring="$K/ca.pem" "$OUTDIR/$B.raucb" > "$OUTDIR/$B.rauc-info.txt"
install -m 0644 "$K/ca.pem" "$OUTDIR/$B.keyring.pem"   # public; readable by the artifact upload (see prepare above)
if [ "$BOOT" = efi ]; then
  # Read the UKIs back out of the finished bundle: each must verify against the db certificate boxes enrol.
  $SBR verify-bundle --bundle "$OUTDIR/$B.raucb" --cert "$SBCERT" || { rm -f "$OUTDIR/$B.raucb"; die "the bundle's UKIs do not verify; bundle removed"; }
  install -m 0644 "$SBCERT" "$OUTDIR/$B.db.crt"   # public; SBCERT may be SBDIR/db.crt (umask 077, see above)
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
system_image="$W/system.ext4"
if [ "$STAGE" = finish ]; then system_image="$STAGEDIR/system.ext4"; fi
python3 -I "$SRC/os/update/bundle_store.py" record "$OUTDIR/release-$BOARD.json" "$system_image"
(cd "$OUTDIR" && sha256sum "$B.raucb" > "$B.raucb.sha256")
echo "release ready: $OUTDIR/$B.raucb (dry_run=$DRY; keys destroyed)"
