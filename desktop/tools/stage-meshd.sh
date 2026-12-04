#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Builds the built-in mesh client (cmd/onemind-meshd, D-044) for one desktop target and stages it where Tauri's
# bundle.externalBin looks for it (src-tauri/tauri.meshd.conf.json): src-tauri/binaries/onemind-meshd-<triple>.
# The build itself is cmd/onemind-meshd/build-meshd.sh (pinned, patched source; company-host check; self-test).
#
#   stage-meshd.sh <rust-target-triple> [binaries-dir]
#
# Then: npx tauri build --config src-tauri/tauri.meshd.conf.json. The app finds it next to its own executable
# (src-tauri/src/meshd.rs binary()); a build without it simply has no built-in mesh client.
set -eu
TRIPLE=${1:?usage: stage-meshd.sh <rust-target-triple> [binaries-dir]}
HERE=$(cd "$(dirname "$0")" && pwd)
DEST=${2:-$HERE/../src-tauri/binaries}
case "$TRIPLE" in
aarch64-apple-darwin) OS=darwin; ARCH=arm64; EXT= ;;
x86_64-apple-darwin) OS=darwin; ARCH=amd64; EXT= ;;
x86_64-pc-windows-msvc) OS=windows; ARCH=amd64; EXT=.exe ;;
aarch64-pc-windows-msvc) OS=windows; ARCH=arm64; EXT=.exe ;;
x86_64-unknown-linux-gnu) OS=linux; ARCH=amd64; EXT= ;;
aarch64-unknown-linux-gnu) OS=linux; ARCH=arm64; EXT= ;;
*) echo "stage-meshd.sh: no mesh client build for $TRIPLE" >&2; exit 1 ;;
esac
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
sh "$HERE/../../cmd/onemind-meshd/build-meshd.sh" "$OS" "$ARCH" "$T/out"
mkdir -p "$DEST"
cp "$T/out/onemind-meshd$EXT" "$DEST/onemind-meshd-$TRIPLE$EXT"
chmod 0755 "$DEST/onemind-meshd-$TRIPLE$EXT"
echo "staged $DEST/onemind-meshd-$TRIPLE$EXT"
