#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Our own hardened Tailscale client (D-044 point 1, issue #1648 step 5): tailscale and tailscaled built
# from the open-source tailscale/tailscale repo (BSD-3-Clause) at the pinned tag, instead of Tailscale's
# release binaries. Goal: no code path that can contact Tailscale company servers.
#
#   build-tailscale.sh <amd64|arm64> <dest-dir> [--verify-only]
#
# How the company contact is removed (details in docs/learning/own-tailscale-build.md):
#   - upstream build tags (feature/featuretags) drop whole features: log upload (logtail, netlog), client
#     update checks (clientupdate), captive-portal probes (captiveportal), system proxy lookups (useproxy),
#     appliance image downloads (flashappliance), and auth-key minting through Tailscale's API (oauthkey,
#     identityfederation);
#   - os/rootfs/tailscale/onemind-hardening.patch covers what no tag does: no default control plane, no DNS
#     fallback through Tailscale's DERP servers and no embedded DERP list;
#   - os/rootfs/check-tailscale-hosts.sh then fails the build if a company hostname is still compiled in.
#
# Reproducible: pinned commit, pinned Go (fetch-onemind.sh go-tailscale), modules checked against upstream's
# go.sum, CGO off, -trimpath, -buildvcs=false, an empty build id and fixed version stamps. Go cross-compiles,
# so the digests do not depend on the build machine; they are pinned below and in os/versions.lock.yaml
# (onemind_layer.tailscale_source) and the build fails if they differ.
#
# Environment (all optional):
#   GO=<go binary>   Go $GO_TAILSCALE_VERSION; default: fetched with fetch-onemind.sh go-tailscale
#   TS_VERIFY=0      print the digests without comparing them (only when bumping the pin, to read new ones)
set -eu
ARCH=${1:?usage: build-tailscale.sh <amd64|arm64> <dest-dir>}
DEST=${2:?usage: build-tailscale.sh <amd64|arm64> <dest-dir>}
HERE=$(cd "$(dirname "$0")" && pwd)

TAILSCALE_VERSION=1.106.3
TAILSCALE_TAG=v1.106.3
TAILSCALE_COMMIT=7e9999a533f50c39f18919e1879bc48cd963036c
TAILSCALE_REPO=https://github.com/tailscale/tailscale.git
GO_TAILSCALE_VERSION=1.27.4
# One list for both binaries. Each tag is an upstream feature tag (feature/featuretags/featuretags.go).
TAILSCALE_TAGS=ts_omit_logtail,ts_omit_netlog,ts_omit_clientupdate,ts_omit_captiveportal,ts_omit_useproxy,ts_omit_flashappliance,ts_omit_oauthkey,ts_omit_identityfederation

case "$ARCH" in
amd64) TAILSCALE_SHA=fc161a72a622b887be1305fdb654ac47b2f4796df7ccb9bb08b79f497c31639b; TAILSCALED_SHA=ab2f5a7858ba250716c07a040cb917f0c41916904adcf59d3a27f40e8b963750; LEVEL=GOAMD64; LEVEL_VALUE=v1 ;;
arm64) TAILSCALE_SHA=f7c2587d6a5bd2e6051c53d567f494b8bba2222e373c5b03afcfdae4ac429d2b; TAILSCALED_SHA=2f9662598843b9bde96fc6e42569bd9de28648b84dd5730b8cc97026bbc7da2d; LEVEL=GOARM64; LEVEL_VALUE=v8.0 ;;
*) echo "build-tailscale.sh: unknown arch $ARCH" >&2; exit 1 ;;
esac

# An offline installer and a source tree packed for multiple VMs use the same two image pins.
verify_clients() {
  printf '%s  %s\n%s  %s\n' "$TAILSCALE_SHA" tailscale "$TAILSCALED_SHA" tailscaled | (cd "$1" && sha256sum -c -)
}

# macOS also supports the local-Go offline bundle path.
if ! command -v sha256sum >/dev/null 2>&1; then
  sha256sum() { shasum -a 256 "$@"; }
fi
case "${3:-}" in
  --verify-only) verify_clients "$DEST"; exit ;;
  '') ;;
  *) echo "unknown option: $3" >&2; exit 2 ;;
esac

T=$(mktemp -d)
trap 'chmod -R u+w "$T" 2>/dev/null; rm -rf "$T"' EXIT

if [ -z "${GO:-}" ]; then
  case "$(uname -m)" in x86_64|amd64) HOSTARCH=amd64 ;; aarch64|arm64) HOSTARCH=arm64 ;; *) echo "build-tailscale.sh: unsupported build machine $(uname -m)" >&2; exit 1 ;; esac
  if [ "$(uname -s)" = Darwin ]; then
    # The Go launcher verifies the pinned host toolchain through the Go checksum database.
    goroot=$(GOTOOLCHAIN="go$GO_TAILSCALE_VERSION" go env GOROOT)
    GO=$goroot/bin/go
  else
    sh "$HERE/fetch-onemind.sh" go-tailscale "$HOSTARCH" "$T/go"
    GO=$T/go/bin/go
  fi
fi
"$GO" version | grep -q "go$GO_TAILSCALE_VERSION " || { echo "build-tailscale.sh: need Go $GO_TAILSCALE_VERSION, got: $("$GO" version)" >&2; exit 1; }

# Source: the tag, then the commit it must point at (a moved tag fails here, not later).
git -c advice.detachedHead=false clone --quiet --depth 1 --branch "$TAILSCALE_TAG" "$TAILSCALE_REPO" "$T/src"
got=$(git -C "$T/src" rev-parse HEAD)
[ "$got" = "$TAILSCALE_COMMIT" ] || { echo "build-tailscale.sh: $TAILSCALE_TAG is $got, pinned $TAILSCALE_COMMIT" >&2; exit 1; }
[ "$(cat "$T/src/VERSION.txt")" = "$TAILSCALE_VERSION" ] || { echo "build-tailscale.sh: VERSION.txt is not $TAILSCALE_VERSION" >&2; exit 1; }
git -C "$T/src" apply --whitespace=nowarn "$HERE/tailscale/onemind-hardening.patch"

export CGO_ENABLED=0 GOOS=linux GOARCH="$ARCH" GOTOOLCHAIN=local GOFLAGS=-mod=readonly \
       GOCACHE="$T/cache" GOMODCACHE="$T/mod" GOPATH="$T/gopath" GOENV=off GOWORK=off \
       GOEXPERIMENT='' GOFIPS140=off
# The CPU baseline, explicit so a GOAMD64/GOARM64 set on the build machine cannot change the bytes.
export "$LEVEL=$LEVEL_VALUE"
SHORT=$(printf %s "$TAILSCALE_COMMIT" | cut -c1-9)
LDFLAGS="-s -w -buildid= -X tailscale.com/version.shortStamp=$TAILSCALE_VERSION -X tailscale.com/version.longStamp=$TAILSCALE_VERSION-t$SHORT-onemind -X tailscale.com/version.gitCommitStamp=$TAILSCALE_COMMIT"
(cd "$T/src" && "$GO" mod download && "$GO" mod verify >/dev/null \
  && "$GO" build -trimpath -buildvcs=false -tags "$TAILSCALE_TAGS" -ldflags "$LDFLAGS" -o "$T/out/tailscale" ./cmd/tailscale \
  && "$GO" build -trimpath -buildvcs=false -tags "$TAILSCALE_TAGS" -ldflags "$LDFLAGS" -o "$T/out/tailscaled" ./cmd/tailscaled)

sh "$HERE/check-tailscale-hosts.sh" "$T/out/tailscale" "$T/out/tailscaled"

(cd "$T/out" && sha256sum tailscale tailscaled > SHA256SUMS && cat SHA256SUMS)
if [ "${TS_VERIFY:-1}" != 0 ]; then
  verify_clients "$T/out"
fi
mkdir -p "$DEST"
install -m 0755 "$T/out/tailscale" "$T/out/tailscaled" "$DEST/"
install -m 0644 "$T/out/SHA256SUMS" "$DEST/"
echo "tailscale $TAILSCALE_TAG ($TAILSCALE_COMMIT, $ARCH) built from source with Go $GO_TAILSCALE_VERSION"
