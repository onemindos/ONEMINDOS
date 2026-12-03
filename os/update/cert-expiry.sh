#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Fail well before a committed RAUC certificate expires (rv8 F13). Public certificates only.
#   os/update/cert-expiry.sh [--warn-days 60] [<cert.pem> ...]
# With no files: os/update/rauc-signer.pem (this year's release signer, 365 days) and os/update/rauc-ca.pem (the RAUC
# CA), each only if committed. Exit 1 when one expires within --warn-days or has expired; exit 0 otherwise, also when
# none is committed yet (nothing is release-signed before the ceremony).
# Why: CI keeps signing with an expired signer, and whether RAUC on a box then refuses every bundle is UNVERIFIED. A
# new signer needs the offline CA, so the renewal (CEREMONY-CHECKLIST.md part C) has to be arranged weeks ahead.
set -u
DAYS=60
if [ "${1:-}" = --warn-days ]; then DAYS=${2:-}; shift 2 || { echo "usage: $0 [--warn-days N] [cert.pem ...]" >&2; exit 2; }; fi
case "$DAYS" in ''|*[!0-9]*) echo "refusing: --warn-days must be a number" >&2; exit 2 ;; esac
HERE=$(cd "$(dirname "$0")" && pwd)
if [ $# -eq 0 ]; then
  for f in "$HERE/rauc-signer.pem" "$HERE/rauc-ca.pem"; do [ -e "$f" ] && set -- "$@" "$f"; done
  [ $# -gt 0 ] || { echo "no RAUC certificate committed yet (os/update/rauc-signer.pem, rauc-ca.pem): nothing to check"; exit 0; }
fi
bad=0
for f in "$@"; do
  if grep -q 'PRIVATE KEY' "$f" 2>/dev/null; then echo "::error::$f holds a private key; only public certificates are committed" ; bad=1; continue; fi
  end=$(openssl x509 -in "$f" -noout -enddate 2>/dev/null) || { echo "::error::$f is not a PEM certificate"; bad=1; continue; }
  end=${end#notAfter=}
  if ! openssl x509 -in "$f" -noout -checkend 0 >/dev/null 2>&1; then
    echo "::error::$f EXPIRED ($end): renew it now (os/update/CEREMONY-CHECKLIST.md part C)"; bad=1
  elif ! openssl x509 -in "$f" -noout -checkend $((DAYS * 86400)) >/dev/null 2>&1; then
    echo "::error::$f expires within $DAYS days ($end): renew it (os/update/CEREMONY-CHECKLIST.md part C)"; bad=1
  else
    echo "$f: expires $end (more than $DAYS days left)"
  fi
done
exit "$bad"
