#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Build go-pmtiles from source at the pinned commit and check our own sha256 (os/versions.lock.yaml, map_builder.go_pmtiles).
# Why: go-pmtiles is not in Debian and its releases publish no checksums, so we build it ourselves. Runs on the build
# worker (R530 or a droplet), never on the base image. Needs git and the Go toolchain pinned below.
set -euo pipefail
VERSION=1.31.2
COMMIT=a3e4951ea6a0477b784c27c1dcbfd9c130878c5a
GO_TOOLCHAIN=go1.26.4
# sha256 of the linux binary built below with the pinned Go toolchain (two builds gave the same hash).
SHA256_AMD64=1e856d3cc93a8a34b511f755e43d7da795e5f9c33cc6872dc404f55e644ace4c
SHA256_ARM64=3f133efeb26f8a0a304950d5185936eefeaab6729a78af2f39da3d9be7083b23

out=${1:?usage: build-pmtiles.sh OUTPUT_DIR [amd64|arm64]}
arch=${2:-}
if [ -z "$arch" ]; then
  case "$(uname -m)" in x86_64|amd64) arch=amd64 ;; aarch64|arm64) arch=arm64 ;; *) echo "unknown CPU $(uname -m)" >&2; exit 2 ;; esac
fi
case "$arch" in amd64) want=$SHA256_AMD64 ;; arm64) want=$SHA256_ARM64 ;; *) echo "arch must be amd64 or arm64" >&2; exit 2 ;; esac
have=$(go version | awk '{print $3}')
if [ "$have" != "$GO_TOOLCHAIN" ]; then
  echo "warning: Go is $have, the pin was made with $GO_TOOLCHAIN; the hash may differ" >&2
fi
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
git clone --quiet https://github.com/protomaps/go-pmtiles.git "$work/src"
git -C "$work/src" checkout --quiet "$COMMIT"
[ "$(git -C "$work/src" rev-parse HEAD)" = "$COMMIT" ]
mkdir -p "$out"
(cd "$work/src" && CGO_ENABLED=0 GOOS=linux GOARCH="$arch" go build -trimpath -buildvcs=false \
  -ldflags "-s -w -X main.version=$VERSION -X main.commit=${COMMIT:0:8} -X main.date=unknown" -o "$out/pmtiles" .)
if command -v sha256sum >/dev/null 2>&1; then got=$(sha256sum "$out/pmtiles" | cut -d' ' -f1); else got=$(shasum -a 256 "$out/pmtiles" | cut -d' ' -f1); fi
if [ "$got" != "$want" ]; then
  rm -f "$out/pmtiles"
  echo "pmtiles sha256 mismatch: got $got, pinned $want" >&2
  exit 1
fi
echo "pmtiles $VERSION ($arch) built from $COMMIT, sha256 $got"
