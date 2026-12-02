#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Assemble a lab image from public trust only. No bundle or signature is produced here.
set -eu
: "${DEV_TRUST:?}" "${ROOTFS:?}" "${VERSION:?}"
outdir=$1
src=$(cd "$(dirname "$0")/../.." && pwd)
for file in "$DEV_TRUST"/* "$DEV_TRUST"/.[!.]*; do
  [ -e "$file" ] || [ -L "$file" ] || continue
  case "$(basename "$file")" in
    root.json|keyring.pem) ;;
    *) echo "REFUSED: public lab trust directory contains an unexpected file" >&2; exit 2 ;;
  esac
done
"$src/os/update/check-dev-trust.sh" "$DEV_TRUST/root.json" "$DEV_TRUST/keyring.pem"
printf '%s\n' "$VERSION" | grep -Eq '^0\.1\.[0-9]+-dev$' || { echo "REFUSED: use a lab dev version" >&2; exit 2; }
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
python3 -I "$src/os/assemble/assemble.py" image --board x86_64-efi --rootfs "$ROOTFS" \
  --work "$work" --version "$VERSION" --keyring "$DEV_TRUST/keyring.pem" \
  --dev-channel-root "$DEV_TRUST/root.json" --out-dir "$outdir"
