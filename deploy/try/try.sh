#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Try OneMind OS on a Mac with Apple silicon: download the trial VM, check it, open it in UTM.
#
#   curl -fsSL https://github.com/onemindos/ONEMINDOS/releases/latest/download/try.sh | sh
#
# What it does, in order (nothing is hidden, nothing is sent anywhere, no account, no telemetry):
#   1. checks this is macOS on Apple silicon (the trial VM for a Mac is an arm64 image);
#   2. if UTM (the free VM app) is missing, ASKS before running `brew install --cask utm` (y/N, default no);
#   3. downloads SHA256SUMS-trial and the UTM bundle it names, over HTTPS, into ~/OneMind-Trial;
#   4. checks the bundle's SHA-256 against that list and stops if it differs;
#   5. unzips it, opens it in UTM with `open`, and prints what to do next.
# Settings (environment variables, all optional):
#   ONEMIND_TRY_BASE_URL  where the files live (default: GitHub Releases of onemindos/ONEMINDOS, "latest")
#   ONEMIND_TRY_DIR       where to put the download (default: $HOME/OneMind-Trial)
#   ONEMIND_TRY_YES=1     answer yes to the UTM install question (for scripts; the default is to ask)
#   ONEMIND_TRY_DRY_RUN=1 print what would be installed or opened, and do not install or open anything
#   ONEMIND_TRY_APP_DIRS  folders searched for UTM.app, colon separated (default: /Applications:$HOME/Applications)
#   ONEMIND_TRY_TTY       where the y/N answer is read from (default: /dev/tty); without one the answer is no
# Note: these are development images with throwaway keys (not signed releases yet). The checksum list comes from the
# same place as the file, so it proves the download is whole, not who made it. Read this script before you run it.
set -eu

BASE_URL="${ONEMIND_TRY_BASE_URL:-https://github.com/onemindos/ONEMINDOS/releases/latest/download}"
DEST="${ONEMIND_TRY_DIR:-${HOME:-.}/OneMind-Trial}"
DRY="${ONEMIND_TRY_DRY_RUN:-0}"
SUMS="SHA256SUMS-trial"
TTY="${ONEMIND_TRY_TTY:-/dev/tty}"

say() { printf '%s\n' "$*"; }
die() { printf 'try.sh: %s\n' "$*" >&2; exit 1; }

case "$BASE_URL" in
  https://*) ;;
  *) die "ONEMIND_TRY_BASE_URL must start with https:// (got: $BASE_URL)" ;;
esac

# 1. the machine
[ "$(uname -s)" = "Darwin" ] || die "this script is for macOS. On Linux use try-linux.sh, on Windows try-windows.ps1."
[ "$(uname -m)" = "arm64" ] || die "this Mac is not Apple silicon ($(uname -m)). The Mac trial VM is arm64 only; on an Intel Mac use VirtualBox with the OVA (see the Try OneMind page)."
command -v curl >/dev/null 2>&1 || die "curl not found"
command -v shasum >/dev/null 2>&1 || die "shasum not found"
command -v unzip >/dev/null 2>&1 || die "unzip not found"

# 2. UTM (ask first, never silently)
utm_present() {
  old_ifs="$IFS"; IFS=:
  for dir in ${ONEMIND_TRY_APP_DIRS:-/Applications:${HOME:-.}/Applications}; do
    if [ -d "$dir/UTM.app" ]; then IFS="$old_ifs"; return 0; fi
  done
  IFS="$old_ifs"
  return 1
}
ask_yes_no() {
  if [ "${ONEMIND_TRY_YES:-0}" = "1" ]; then return 0; fi
  [ -r "$TTY" ] || return 1
  printf '%s [y/N] ' "$1" >&2
  answer=""
  read -r answer < "$TTY" || return 1
  case "$answer" in y|Y|yes|YES|Yes) return 0 ;; *) return 1 ;; esac
}
if utm_present; then
  say "UTM is installed."
else
  say "UTM (the free app that runs the OneMind trial VM) is not installed."
  command -v brew >/dev/null 2>&1 || die "UTM is missing and Homebrew is not installed. Get UTM from https://mac.getutm.app/ , then run this again."
  if [ "$DRY" = "1" ]; then
    say "[dry run] would ask, then run: brew install --cask utm"
  elif ask_yes_no "Install UTM now with Homebrew (brew install --cask utm)?"; then
    brew install --cask utm
  else
    die "not installing UTM. Install it yourself (brew install --cask utm, or https://mac.getutm.app/) and run this again."
  fi
fi

# 3. the checksum list, then the bundle it names
mkdir -p "$DEST"
fetch() { curl -fL --proto '=https' --tlsv1.2 --retry 3 --progress-bar -o "$2" "$1"; }
say "Downloading $SUMS from $BASE_URL ..."
fetch "$BASE_URL/$SUMS" "$DEST/$SUMS" || die "could not download $BASE_URL/$SUMS"
LINE="$(grep -E '^[0-9a-f]{64}  [A-Za-z0-9._-]*arm64[A-Za-z0-9._-]*\.utm\.zip$' "$DEST/$SUMS" | head -n 1 || true)"
[ -n "$LINE" ] || die "$SUMS lists no arm64 UTM bundle (*.utm.zip). Nothing was opened."
WANT="${LINE%%  *}"
FILE="${LINE#*  }"
say "Downloading $FILE (this is a large file, a few GB) ..."
fetch "$BASE_URL/$FILE" "$DEST/$FILE" || die "could not download $BASE_URL/$FILE"

# 4. verify
GOT="$(shasum -a 256 "$DEST/$FILE" | cut -d ' ' -f 1)"
if [ "$GOT" != "$WANT" ]; then
  rm -f "$DEST/$FILE"
  die "checksum mismatch for $FILE (wanted $WANT, got $GOT). The file was deleted and nothing was opened."
fi
say "Checksum OK: $WANT"

# 5. unzip and open
BUNDLE="${FILE%.zip}"
rm -rf "${DEST:?}/$BUNDLE"
unzip -q "$DEST/$FILE" -d "$DEST"
[ -d "$DEST/$BUNDLE" ] || die "the zip did not contain $BUNDLE"
if [ "$DRY" = "1" ]; then
  say "[dry run] would run: open \"$DEST/$BUNDLE\""
else
  open "$DEST/$BUNDLE"
fi

cat <<NEXT

Next steps
  1. UTM now shows "$BUNDLE". Click the Play button. The first start takes a minute or two.
  2. When the VM screen shows the OneMind setup address, open it in your Mac's browser. Usually:
       http://onemind.local:8080/
  3. Follow the setup. This is the real OS: empty on purpose, no demo data. The "Trial box" label stays on screen.
  4. To start over: Settings > Factory reset. On a trial box with no passkey yet you only type the confirmation phrase.
  5. To remove everything: delete the VM in UTM and the folder $DEST.
Needs: Apple silicon Mac, 8 GB RAM or more (the VM uses 4 GB and 2 cores), about 45 GB free disk.
NEXT
