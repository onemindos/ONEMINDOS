#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Phone dev mode (docs/learning/lab-live-loop.md): run this checkout's app on an Android phone over USB with fast
# refresh. It installs as a separate app, "OneMind Dev" (com.onemindos.mobile.dev, see app.config.js), so the real
# OneMind app and its pairing with the live box stay untouched. Pair the dev app with the LAB box.
#   mobile/scripts/dev-on-phone.sh [adb-serial]      (or set ANDROID_SERIAL; with one phone attached, neither)
# Needs: npm ci in mobile/, JDK 17 as JAVA_HOME, ANDROID_HOME with platform-tools (see mobile/README.md).
set -euo pipefail
cd "$(dirname "$0")/.."
die() { echo "dev-on-phone: $*" >&2; exit 1; }

command -v adb >/dev/null || die "adb not found: export ANDROID_HOME=<Android SDK>; PATH=\$ANDROID_HOME/platform-tools:\$PATH"
serial=${1:-${ANDROID_SERIAL:-}}
if [ -z "$serial" ]; then
  phones=$(adb devices | awk 'NR > 1 && $2 == "device" { print $1 }')
  [ -n "$phones" ] || die "no phone in 'adb devices' (USB cable, unlock, accept 'Allow USB debugging')"
  [ "$(printf '%s\n' "$phones" | wc -l | tr -d ' ')" = 1 ] || die "several devices attached; name one: $0 <serial>"
  serial=$phones
fi
[ "$(adb -s "$serial" get-state 2>/dev/null)" = device ] || die "$serial is not ready (unlock it and allow USB debugging)"

export ONEMIND_APP_VARIANT=dev
# android/ is generated (git-ignored). Make it again when it was made for another app id, such as a release build.
if ! grep -Eqs "applicationId ['\"]com\.onemindos\.mobile\.dev['\"]" android/app/build.gradle; then
  npx expo prebuild --platform android --clean --no-install
fi
# Metro (the JS bundler) over the USB cable, so fast refresh works without the phone reaching this computer by Wi-Fi.
adb -s "$serial" reverse tcp:8081 tcp:8081
echo "Building and installing OneMind Dev on $serial. Edit mobile/src and save: the phone refreshes."
exec npx expo run:android --device "$serial"
