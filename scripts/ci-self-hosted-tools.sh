#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Give a self-hosted x86_64 CI droplet (onemind-kvm pool, scripts/ci-runner-do) the SDKs that GitHub's hosted
# ubuntu-24.04 image has preinstalled, for the jobs moved off GitHub-hosted runners (changes/ci-hosted-to-droplets.md).
# Everything lands under $RUNNER_TEMP, which the runner empties after every job, so no job leaves a toolchain or a
# cache behind for the next one (hermetic). Every download is pinned by version and sha256.
# Usage: scripts/ci-self-hosted-tools.sh <tool> ...   tools: jdk17 android rust
# On a GitHub-hosted runner it does nothing: the image already has all three.
set -euo pipefail

if [ "${RUNNER_ENVIRONMENT:-}" != self-hosted ]; then
  echo "GitHub-hosted runner: the preinstalled SDKs are used"; exit 0
fi
[ "$(uname -sm)" = "Linux x86_64" ] || { echo "only linux x86_64 droplets are supported" >&2; exit 2; }
: "${RUNNER_TEMP:?}" "${GITHUB_ENV:?}" "${GITHUB_PATH:?}"
root="$RUNNER_TEMP/sdk"
dl=$(mktemp -d "$RUNNER_TEMP/dl.XXXXXX")
trap 'rm -rf "$dl"' EXIT
mkdir -p "$root"

fetch() { # url sha256 file
  curl -fsSL --retry 3 -o "$dl/$3" "$1"
  echo "$2  $dl/$3" | sha256sum -c - >/dev/null
}

for tool in "$@"; do
  case "$tool" in
    jdk17)  # Eclipse Temurin 17.0.21.1+2; the name JAVA_HOME_17_X64 is the one the hosted image exports
      fetch "https://github.com/adoptium/temurin17-binaries/releases/download/jdk-17.0.21.1%2B2/OpenJDK17U-jdk_x64_linux_hotspot_17.0.21.1_2.tar.gz" \
        0b0ac5eab6db6abaec68c9913bcddb31321e5da411c45073d520d9c125e6f7b4 jdk.tgz
      mkdir -p "$root/jdk17" && tar -xzf "$dl/jdk.tgz" -C "$root/jdk17" --strip-components=1
      { echo "JAVA_HOME=$root/jdk17"; echo "JAVA_HOME_17_X64=$root/jdk17"; } >> "$GITHUB_ENV"
      echo "$root/jdk17/bin" >> "$GITHUB_PATH" ;;
    android)  # command-line tools 24.0 (build 17093898); Gradle installs the platforms and build tools it needs
      fetch "https://dl.google.com/android/repository/commandlinetools-linux-17093898_latest.zip" \
        c71a5ad028f8cd0ed744b0876beb0007f93d082a7ba3e215685bb2b6420da9d3 clt.zip
      mkdir -p "$root/android/cmdline-tools" && unzip -q "$dl/clt.zip" -d "$dl/clt"
      mv "$dl/clt/cmdline-tools" "$root/android/cmdline-tools/latest"
      # Gradle's and the SDK's per-user state go under RUNNER_TEMP too, not into the runner's home.
      mkdir -p "$root/gradle" "$root/android-user"
      { echo "ANDROID_HOME=$root/android"; echo "ANDROID_SDK_ROOT=$root/android"
        echo "ANDROID_USER_HOME=$root/android-user"; echo "GRADLE_USER_HOME=$root/gradle"; } >> "$GITHUB_ENV"
      echo "$root/android/cmdline-tools/latest/bin" >> "$GITHUB_PATH"
      # A droplet has 8 GB and no swap (GitHub's runner: 16 GB). The first runs were OOM-killed in the NDK build, so:
      # at most two Gradle workers, and a swap file under RUNNER_TEMP that the job's last step switches off again.
      echo "GRADLE_OPTS=-Dorg.gradle.workers.max=2" >> "$GITHUB_ENV"
      if [ "$(awk 'NR > 1' /proc/swaps | wc -l)" -eq 0 ]; then
        sudo fallocate -l 6G "$root/swapfile" && sudo chmod 0600 "$root/swapfile"
        sudo mkswap -q "$root/swapfile" && sudo swapon "$root/swapfile"
        echo "ONEMIND_CI_SWAPFILE=$root/swapfile" >> "$GITHUB_ENV"
      fi ;;
    rust)  # rustup 1.29.3. The default toolchain is the channel of ./rust-toolchain.toml (run from desktop/src-tauri):
      # tauri-cli also calls rustc from desktop/, outside that file's reach, and the hosted image has a default there.
      channel=$(sed -nE 's/^channel = "([^"]+)"/\1/p' rust-toolchain.toml 2>/dev/null || true)
      [ -n "$channel" ] || { echo "rust: no channel in ./rust-toolchain.toml" >&2; exit 2; }
      fetch "https://static.rust-lang.org/rustup/archive/1.29.3/x86_64-unknown-linux-gnu/rustup-init" \
        b1c8cb14e30889e7e2999e6b69e62d9e9b9ffc0f4df8180564d306d9680e6c55 rustup-init
      chmod 0755 "$dl/rustup-init"
      RUSTUP_HOME="$root/rustup" CARGO_HOME="$root/cargo" "$dl/rustup-init" -y --no-modify-path --profile minimal \
        --default-toolchain "$channel" >/dev/null
      { echo "RUSTUP_HOME=$root/rustup"; echo "CARGO_HOME=$root/cargo"
        # linuxdeploy (the AppImage bundler) is itself an AppImage; droplets have no FUSE, so it unpacks itself.
        echo "APPIMAGE_EXTRACT_AND_RUN=1"; } >> "$GITHUB_ENV"
      echo "$root/cargo/bin" >> "$GITHUB_PATH" ;;
    *) echo "unknown tool: $tool" >&2; exit 2 ;;
  esac
  echo "installed $tool under $root"
done
