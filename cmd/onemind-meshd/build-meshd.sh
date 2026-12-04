#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# onemind-meshd, the mesh client inside the desktop app (D-044, issue #1648, follow-up of #1685), built from
# the SAME pinned and hardened Tailscale source as the box's own client (os/rootfs/build-tailscale.sh):
#
#   build-meshd.sh <linux|darwin|windows> <amd64|arm64> <dest-dir>
#
# One source of truth: the repo, tag, commit, Go version, hardening patch and upstream omit tags are read from
# os/versions.lock.yaml onemind_layer.tailscale_source, the block build-tailscale.sh is pinned to as well
# (cmd/onemind-meshd/pin_test.go fails if the two ever differ). Nothing is repeated here.
#
# How: clone the tag, check it is the pinned commit, apply os/rootfs/tailscale/onemind-hardening.patch,
# copy this folder's sources into the tree as cmd/onemind-meshd (so upstream's own go.mod and go.sum pin
# every module, checked with `go mod verify`), build with the pinned tags plus onemind_meshd, then run
# os/rootfs/check-tailscale-hosts.sh on the binary: no Tailscale company endpoint compiled in, the patched
# default control URL present. When the binary can run here, its --selftest must pass too.
#
# Reproducible flags as build-tailscale.sh: CGO off, -trimpath, -buildvcs=false, empty build id.
# Digests are printed, not yet pinned: the first CI builds on two machines set them (follow-up in the PR).
#
# Environment (optional):
#   GO=<go binary>  Go at the pinned version; default on Linux: fetched with fetch-onemind.sh go-tailscale
set -eu
GOOS_T=${1:?usage: build-meshd.sh <linux|darwin|windows> <amd64|arm64> <dest-dir>}
ARCH=${2:?usage: build-meshd.sh <linux|darwin|windows> <amd64|arm64> <dest-dir>}
DEST=${3:?usage: build-meshd.sh <linux|darwin|windows> <amd64|arm64> <dest-dir>}
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
LOCK=$ROOT/os/versions.lock.yaml

case "$GOOS_T" in linux|darwin|windows) ;; *) echo "build-meshd.sh: unknown OS $GOOS_T" >&2; exit 1 ;; esac
case "$ARCH" in amd64|arm64) ;; *) echo "build-meshd.sh: unknown arch $ARCH" >&2; exit 1 ;; esac

# pin <key>: one value of the tailscale_source block, comment and spaces stripped.
pin() {
  awk -v k="$1" '
    /^  tailscale_source:/ { in_block = 1; next }
    in_block && /^  [^ ]/ { exit }
    in_block && $1 == k ":" { sub(/^[^:]*:[ ]*/, ""); sub(/[ ]+#.*$/, ""); sub(/[ ]+$/, ""); print; exit }
  ' "$LOCK"
}
TS_REPO=$(pin repo); TS_TAG=$(pin tag); TS_COMMIT=$(pin commit); TS_GO=$(pin go); TS_PATCH=$(pin patch); TS_TAGS=$(pin tags)
for v in "$TS_REPO" "$TS_TAG" "$TS_COMMIT" "$TS_GO" "$TS_PATCH" "$TS_TAGS"; do
  [ -n "$v" ] || { echo "build-meshd.sh: incomplete tailscale_source block in $LOCK" >&2; exit 1; }
done
TS_VERSION=${TS_TAG#v}

T=$(mktemp -d)
trap 'chmod -R u+w "$T" 2>/dev/null; rm -rf "$T"' EXIT

if [ -z "${GO:-}" ]; then
  [ "$(uname -s)" = Linux ] || { echo "build-meshd.sh: set GO to a Go $TS_GO binary (fetch-onemind.sh fetches Linux toolchains only)" >&2; exit 1; }
  case "$(uname -m)" in x86_64|amd64) HOSTARCH=amd64 ;; aarch64|arm64) HOSTARCH=arm64 ;; *) echo "build-meshd.sh: unsupported build machine $(uname -m)" >&2; exit 1 ;; esac
  sh "$ROOT/os/rootfs/fetch-onemind.sh" go-tailscale "$HOSTARCH" "$T/go"
  GO=$T/go/bin/go
fi
"$GO" version | grep -q "go$TS_GO " || { echo "build-meshd.sh: need Go $TS_GO, got: $("$GO" version)" >&2; exit 1; }

git -c advice.detachedHead=false clone --quiet --depth 1 --branch "$TS_TAG" "$TS_REPO.git" "$T/src"
got=$(git -C "$T/src" rev-parse HEAD)
[ "$got" = "$TS_COMMIT" ] || { echo "build-meshd.sh: $TS_TAG is $got, pinned $TS_COMMIT" >&2; exit 1; }
[ "$(cat "$T/src/VERSION.txt")" = "$TS_VERSION" ] || { echo "build-meshd.sh: VERSION.txt is not $TS_VERSION" >&2; exit 1; }
git -C "$T/src" apply --whitespace=nowarn "$ROOT/$TS_PATCH"

# Our sources, without the repo-only stub and tests.
mkdir "$T/src/cmd/onemind-meshd"
for f in "$HERE"/*.go; do
  case "$f" in *_test.go|*/main_stub.go) continue ;; esac
  cp "$f" "$T/src/cmd/onemind-meshd/"
done

EXE=onemind-meshd
[ "$GOOS_T" = windows ] && EXE=onemind-meshd.exe
export CGO_ENABLED=0 GOOS="$GOOS_T" GOARCH="$ARCH" GOTOOLCHAIN=local GOFLAGS=-mod=readonly \
       GOCACHE="$T/cache" GOMODCACHE="$T/mod" GOPATH="$T/gopath" GOENV=off GOWORK=off \
       GOEXPERIMENT='' GOFIPS140=off
case "$ARCH" in amd64) export GOAMD64=v1 ;; arm64) export GOARM64=v8.0 ;; esac
SHORT=$(printf %s "$TS_COMMIT" | cut -c1-9)
LDFLAGS="-s -w -buildid= -X tailscale.com/version.shortStamp=$TS_VERSION -X tailscale.com/version.longStamp=$TS_VERSION-t$SHORT-onemind -X tailscale.com/version.gitCommitStamp=$TS_COMMIT"
(cd "$T/src" && "$GO" mod download && "$GO" mod verify >/dev/null \
  && "$GO" build -trimpath -buildvcs=false -tags "$TS_TAGS,onemind_meshd" -ldflags "$LDFLAGS" -o "$T/out/$EXE" ./cmd/onemind-meshd)

sh "$ROOT/os/rootfs/check-tailscale-hosts.sh" "$T/out/$EXE"

case "$(uname -s)/$(uname -m)" in
Linux/x86_64) HOST=linux/amd64 ;; Linux/aarch64) HOST=linux/arm64 ;; Darwin/x86_64) HOST=darwin/amd64 ;; Darwin/arm64) HOST=darwin/arm64 ;; *) HOST=other ;;
esac
if [ "$HOST" = "$GOOS_T/$ARCH" ]; then
  "$T/out/$EXE" --selftest
else
  echo "selftest skipped: $GOOS_T/$ARCH does not run on $HOST"
fi

(cd "$T/out" && { command -v sha256sum >/dev/null && sha256sum "$EXE" || shasum -a 256 "$EXE"; } > SHA256SUMS && cat SHA256SUMS)
mkdir -p "$DEST"
cp "$T/out/$EXE" "$DEST/" && chmod 0755 "$DEST/$EXE"
cp "$T/out/SHA256SUMS" "$DEST/"
echo "onemind-meshd ($GOOS_T/$ARCH) built from tailscale $TS_TAG ($TS_COMMIT) + $TS_PATCH, tags $TS_TAGS,onemind_meshd, Go $TS_GO"
