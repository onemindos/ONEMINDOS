#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# The RAUC CA (K-RAUC-CA) and the yearly release signer (K-RAUC-SIGN); os/update/KEYS.md decision 1, option B (an
# encrypted CA key file, a YubiKey slot later). OFFLINE ONLY, at the ceremony (os/update/CEREMONY.md, CEREMONY-CHECKLIST.md
# Y7c and part C). Refuses: CI; a real ca/signer on a machine with a network route; overwriting any file.
#
#   scripts/rauc-ca.sh rehearse <dir>     everything on THROWAWAY keys; ends with REHEARSAL PASSED. With a network
#                                         route it refuses unless ONEMIND_RAUC_REHEARSAL_ONLINE=yes, then warns.
#   scripts/rauc-ca.sh ca <dir>           <dir>/rauc-ca.key (RSA 4096, AES-256, passphrase typed at openssl's prompt)
#                                         and rauc-ca.pem (CA:TRUE, keyCertSign, 10 years); prints its fingerprint.
#   scripts/rauc-ca.sh signer <ca-dir> <out-dir> <year>
#                                         <out-dir>/signer.key (RSA 3072, plain: the CI secret) and signer.pem (365 days,
#                                         os/assemble/signer.ext), issued by the CA; must pass the release check.
#   scripts/rauc-ca.sh check <rauc-ca.pem> <signer.pem>   the check CI runs before publishing (check-rauc-keys.sh)
set -eu
if [ -n "${CI:-}${GITHUB_ACTIONS:-}" ]; then echo "refusing: the RAUC CA is made offline, never in CI" >&2; exit 1; fi
HERE=$(cd "$(dirname "$0")/.." && pwd)
CHECK="$HERE/os/update/check-rauc-keys.sh"
EXT="$HERE/os/assemble/signer.ext"
umask 077
# True when this machine may be online; "cannot tell" counts as online.
online() {
  if [ "$(uname -s)" = Darwin ]; then
    route -n get default >/dev/null 2>&1 || route -n get -inet6 default >/dev/null 2>&1; return
  fi
  command -v ip >/dev/null 2>&1 || return 0
  r4=$(ip -4 route show default 2>/dev/null) || return 0
  r6=$(ip -6 route show default 2>/dev/null || true)
  [ -n "$r4$r6" ]
}
fp() { openssl x509 -in "$1" -noout -fingerprint -sha256; }
# make_ca <dir> [<passout>]: no <passout> means openssl prompts (a person types it); a rehearsal passes a throwaway.
make_ca() {
  for f in "$1/rauc-ca.key" "$1/rauc-ca.pem"; do [ ! -e "$f" ] || { echo "refusing to overwrite $f (use a new folder)" >&2; exit 2; }; done
  mkdir -p "$1"
  openssl genpkey -quiet -algorithm RSA -pkeyopt rsa_keygen_bits:4096 -aes-256-cbc ${2:+-pass "$2"} -out "$1/rauc-ca.key"
  grep -q 'BEGIN ENCRYPTED PRIVATE KEY' "$1/rauc-ca.key" || { rm -f "$1/rauc-ca.key"; echo "FAIL: the CA key is not encrypted" >&2; exit 1; }
  openssl req -x509 -new -key "$1/rauc-ca.key" ${2:+-passin "$2"} -sha256 -days 3650 -config /dev/null \
    -subj "/O=OneMind/CN=OneMind RAUC CA 1" -addext basicConstraints=critical,CA:TRUE \
    -addext keyUsage=critical,keyCertSign,cRLSign -addext subjectKeyIdentifier=hash -out "$1/rauc-ca.pem"
  echo "RAUC CA (write on the sheet): $(fp "$1/rauc-ca.pem")"
  echo "wrote $1/rauc-ca.key (PRIVATE, encrypted: two offline sticks, never online) and $1/rauc-ca.pem (public)" >&2
}
# make_signer <ca-dir> <out-dir> <year> [<passin>]
make_signer() {
  for f in "$1/rauc-ca.key" "$1/rauc-ca.pem"; do [ -s "$f" ] || { echo "refusing: $f is missing (the CA folder)" >&2; exit 2; }; done
  case "$3" in [0-9][0-9][0-9][0-9]) ;; *) echo "refusing: <year> must be four digits, e.g. 2026" >&2; exit 2 ;; esac
  for f in "$2/signer.key" "$2/signer.pem"; do [ ! -e "$f" ] || { echo "refusing to overwrite $f (use a new folder)" >&2; exit 2; }; done
  mkdir -p "$2"
  openssl req -newkey rsa:3072 -nodes -sha256 -config /dev/null -subj "/O=OneMind/CN=OneMind release signer $3" \
    -keyout "$2/signer.key" -out "$2/signer.csr" 2>/dev/null
  if ! openssl x509 -req -in "$2/signer.csr" -CA "$1/rauc-ca.pem" -CAkey "$1/rauc-ca.key" ${4:+-passin "$4"} \
      -CAcreateserial -CAserial "$2/rauc-ca.srl" -days 365 -sha256 -extfile "$EXT" -out "$2/signer.pem"; then
    rm -f "$2/signer.key" "$2/signer.csr" "$2/rauc-ca.srl" "$2/signer.pem"
    echo "FAIL: the CA did not issue the signer (wrong passphrase?); nothing was kept, run it again" >&2; exit 1
  fi
  rm -f "$2/signer.csr" "$2/rauc-ca.srl"
  sh "$CHECK" "$1/rauc-ca.pem" "$2/signer.pem" || { rm -f "$2/signer.key"; echo "FAIL: the new signer failed the release check; its key was deleted" >&2; exit 1; }
  echo "signer (write on the sheet): $(fp "$2/signer.pem"), $(openssl x509 -in "$2/signer.pem" -noout -enddate)"
  echo "wrote $2/signer.key (PRIVATE: GitHub secret ONEMIND_RAUC_SIGNING_KEY in rauc-signing, then shred) and $2/signer.pem" >&2
}
cmd=${1:-}; [ $# -gt 0 ] && shift
case "$cmd" in
rehearse)
  [ $# -eq 1 ] || { echo "usage: $0 rehearse <new dir>" >&2; exit 2; }
  D=$1
  [ ! -e "$D" ] || { echo "refusing: $D exists; rehearse into a new directory" >&2; exit 2; }
  if online; then
    [ "${ONEMIND_RAUC_REHEARSAL_ONLINE:-}" = yes ] || {
      echo "refusing: this machine has a network route. Rehearse offline, or set ONEMIND_RAUC_REHEARSAL_ONLINE=yes (throwaway keys only)" >&2; exit 2; }
    echo "WARNING: rehearsing on a machine with a network route (ONEMIND_RAUC_REHEARSAL_ONLINE=yes); throwaway keys only" >&2
  fi
  echo "== REHEARSAL (RAUC CA): throwaway keys only; nothing here is ever used for real" >&2
  P="pass:rehearsal-throwaway-passphrase"
  make_ca "$D/ca" "$P" >/dev/null
  make_signer "$D/ca" "$D/signer" 2026 "$P" >/dev/null
  if sh "$CHECK" "$D/signer/signer.pem" "$D/signer/signer.pem" >/dev/null 2>&1; then
    echo "FAIL: a signer used as its own keyring was accepted" >&2; exit 1; fi
  echo "== REHEARSAL PASSED: encrypted CA, a 1-year signer that chains to it, the signer-as-keyring refused. Delete $D." >&2
  ;;
ca)
  [ $# -eq 1 ] || { echo "usage: $0 ca <dir>" >&2; exit 2; }
  if online; then echo "refusing: this machine has a network route; the RAUC CA is made on the offline ceremony machine" >&2; exit 2; fi
  [ -t 0 ] || { echo "refusing: run it in a terminal; you type the CA passphrase at openssl's prompt" >&2; exit 2; }
  sh "$HERE/os/update/clock-check.sh" || exit 1   # rv8 F19: the certificate dates come from this clock
  make_ca "$1"
  ;;
signer)
  [ $# -eq 3 ] || { echo "usage: $0 signer <ca-dir> <out-dir> <year>" >&2; exit 2; }
  if online; then echo "refusing: this machine has a network route; the CA key is only ever used offline" >&2; exit 2; fi
  [ -t 0 ] || { echo "refusing: run it in a terminal; you type the CA passphrase at openssl's prompt" >&2; exit 2; }
  sh "$HERE/os/update/clock-check.sh" || exit 1   # rv8 F19: the certificate dates come from this clock
  make_signer "$1" "$2" "$3"
  ;;
check)
  [ $# -eq 2 ] || { echo "usage: $0 check <rauc-ca.pem> <signer.pem>" >&2; exit 2; }
  exec sh "$CHECK" "$1" "$2"
  ;;
*) sed -n '3,/^set -eu/p' "$0" | sed '$d'; exit 2 ;;
esac
