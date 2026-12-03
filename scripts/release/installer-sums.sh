#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Signed checksums for the release-keyed installer stick attached to os-security-<version> (rv8 F17).
#   installer-sums.sh sign   <dir> <signer.pem> <signer.key>   (CI, job installer-sign, environment rauc-signing)
#   installer-sums.sh verify <dir> <rauc-ca.pem>                (anyone, Linux or macOS, before flashing)
# sign: <dir> holds the stick (onemind-installer-*.img.xz) and release-ca.cert.pem. Refuses unless the signer chains
#   to that CA (os/update/check-rauc-keys.sh), so the CA that signs the sums is the CA the installed box trusts. Writes
#   installer-SHA256SUMS (sha256 of the stick and the CA file) and installer-SHA256SUMS.p7s, a detached CMS signature
#   by the RAUC release signer. The key is only read, never copied or printed.
# verify: <rauc-ca.pem> is the CA you trust: os/update/rauc-ca.pem from the repo, whose fingerprint is on the ceremony
#   sheet (Y7c), never the copy downloaded next to the stick. Checks the signature, then every listed file's sha256.
#   macOS: Homebrew openssl if the system one lacks `openssl cms`.
set -eu
die() { echo "FAILED: $*" >&2; exit 1; }
HERE=$(cd "$(dirname "$0")/../.." && pwd)
cmd=${1:-}; [ $# -gt 0 ] && shift
sum() { if command -v sha256sum >/dev/null 2>&1; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }
case "$cmd" in
sign)
  [ $# -eq 3 ] || { sed -n '4,5p' "$0" >&2; exit 2; }
  D=$1; CERT=$2; KEY=$3
  [ -s "$D/release-ca.cert.pem" ] || die "$D has no release-ca.cert.pem (not a release-keyed stick)"
  set -- "$D"/onemind-installer-*.img.xz
  [ $# -eq 1 ] && [ -s "$1" ] || die "$D must hold exactly one onemind-installer-*.img.xz"
  STICK=$(basename "$1")
  sh "$HERE/os/update/check-rauc-keys.sh" "$D/release-ca.cert.pem" "$CERT" 0 >/dev/null ||
    die "the signer does not chain to the stick's release CA; refusing to sign"
  ( cd "$D" && sum "$STICK" release-ca.cert.pem > installer-SHA256SUMS )
  openssl cms -sign -binary -md sha256 -nosmimecap -in "$D/installer-SHA256SUMS" -signer "$CERT" -inkey "$KEY" \
    -outform PEM -out "$D/installer-SHA256SUMS.p7s" || die "openssl could not sign"
  echo "signed: $D/installer-SHA256SUMS ($STICK, release-ca.cert.pem) with $(openssl x509 -in "$CERT" -noout -subject)"
  ;;
verify)
  [ $# -eq 2 ] || { sed -n '5p' "$0" >&2; exit 2; }
  D=$1; CA=$2
  for f in installer-SHA256SUMS installer-SHA256SUMS.p7s; do [ -s "$D/$f" ] || die "$D has no $f"; done
  v() { openssl cms -verify -binary -inform PEM -in "$D/installer-SHA256SUMS.p7s" -content "$D/installer-SHA256SUMS" \
    -CAfile "$CA" -purpose any -out /dev/null "$@" 2>/dev/null; }
  # The signer lives 365 days, a stick may be flashed later: then the signature is checked without the clock (OpenSSL
  # 1.1+; LibreSSL lacks -no_check_time) and the note says so. The CA you pass stays the only trust anchor.
  if ! v; then
    v -no_check_time || die "the signature on installer-SHA256SUMS does not verify against $CA"
    echo "note: the signer certificate is outside its validity today (expired since signing?); the signature is otherwise valid"
  fi
  ( cd "$D" && sum -c installer-SHA256SUMS ) || die "a file does not match installer-SHA256SUMS"
  echo "ok: installer-SHA256SUMS is signed by a signer of the CA $(openssl x509 -in "$CA" -noout -fingerprint -sha256)"
  echo "    compare that fingerprint with the ceremony sheet (Y7c) before flashing"
  ;;
*) sed -n '3,12p' "$0" >&2; exit 2 ;;
esac
