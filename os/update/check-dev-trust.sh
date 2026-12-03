#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Public inputs only. A distinct lab CA is named at creation and never reused as a release CA.
set -eu
root=$1 ca=$2
die() { echo "REFUSED: $*" >&2; exit 2; }
[ -f "$root" ] && [ ! -L "$root" ] && [ -f "$ca" ] && [ ! -L "$ca" ] || die "supply plain lab trust files"
[ "$(grep -c '^-----BEGIN ' "$ca")" = 1 ] || die "lab keyring must contain one certificate only"
grep -qx -- '-----BEGIN CERTIFICATE-----' "$ca" || die "lab keyring must contain only its public CA"
openssl x509 -in "$ca" -noout -subject -nameopt RFC2253 | grep -Eq '^subject=[[:blank:]]*CN=OneMind DEV Lab RAUC CA$' ||
  die "the RAUC CA is not marked OneMind DEV Lab RAUC CA"
python3 -I - "$root" <<'PY'
import json, sys
root = json.load(open(sys.argv[1], encoding="ascii"))
assert root["signed"]["_type"] == "root" and root["signatures"], "expected a signed public TUF root"
assert all(set(key["keyval"]) == {"public"} for key in root["signed"]["keys"].values()), "expected public keys only"
PY
