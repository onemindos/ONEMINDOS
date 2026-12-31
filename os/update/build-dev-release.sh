#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Prepare ext4 using only public trust, then sign it in a separate invocation.
set -eu
mode=$1 stage=$2
: "${VERSION:?}" "${DEV_TRUST:?}"
src=$(cd "$(dirname "$0")/../.." && pwd)
board=x86_64-efi
image="onemind-$board-$VERSION"
asm="$src/os/assemble/assemble.py"
ca="$DEV_TRUST/keyring.pem"
root="$DEV_TRUST/root.json"
printf '%s\n' "$VERSION" | grep -Eq '^0\.1\.[0-9]+-dev$' || { echo "REFUSED: use a lab dev version" >&2; exit 2; }
provenance=
if [ -n "${SOURCE_SHA:-}" ]; then
  if [ "${#SOURCE_SHA}" -ne 40 ] || ! printf '%s\n' "$SOURCE_SHA" | grep -Eq '^[0-9a-f]{40}$'; then
    echo "REFUSED: invalid source SHA" >&2
    exit 2
  fi
  provenance=", \"source_sha\": \"$SOURCE_SHA\""
fi
"$src/os/update/check-dev-trust.sh" "$root" "$ca"
case "$mode" in
  prepare)
    : "${ROOTFS:?}"
    work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
    python3 -I "${SOURCE_TREE:-$src}/os/assemble/assemble.py" tree --board "$board" --rootfs "$ROOTFS" --work "$work" --version "$VERSION" \
      --dev-channel-root "$root" --keyring "$ca"
    if [ -n "${SOURCE_SHA:-}" ]; then
      printf '\nONEMIND_SOURCE_SHA=%s\n' "$SOURCE_SHA" >> "$work/tree/usr/lib/os-release"
    fi
    python3 -I "$asm" ext4 --work "$work" --out "$stage/$image.ext4"
    cp "$work/tree/usr/lib/onemind/packages.txt" "$stage/$image.packages.txt"
    ;;
  sign)
    : "${SIGNER:?}" "${SNAPSHOT:?}"
    out=$3
    python3 -I "$asm" bundle --board "$board" --dev-channel --version "$VERSION" --system "$stage/$image.ext4" \
      --cert "$SIGNER/signer.pem" --key "$SIGNER/signer.key" --out "$out/$image.raucb"
    rauc info --keyring="$ca" "$out/$image.raucb" > "$out/$image.rauc-info.txt"
    cp "$ca" "$out/$image.keyring.pem"
    cp "$stage/$image.packages.txt" "$out/$image.packages.txt"
    cat > "$out/release-$board.json" <<EOF
{"schema":"onemind.release/v1","channel":"dev","board":"$board","version":"$VERSION",
 "compatible":"onemind-$board-dev","min_from_version":"0.1.0-dev","security":false,"snapshot":"$SNAPSHOT"$provenance,
 "dry_run":false,"files":{"bundle":"$image.raucb","packages":"$image.packages.txt"}}
EOF
    ;;
  *) echo "Expected prepare or sign" >&2; exit 2 ;;
esac
