#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Are this RAUC keyring and signer fit to publish with (rv8 F4)? Reads certificates only; refuses a private key.
#   os/update/check-rauc-keys.sh <keyring.pem> <signer.pem> [<min-days>]
# Exit 0 only if: the keyring is exactly one certificate and a CA (CA:TRUE, keyCertSign); it is not the signer (other
# certificate, other key); the signer is not a CA, verifies against it today, and has more than <min-days> (30) left.
# Why: the keyring is what every box trusts. If it were the signer (KEYS.md option C), a leaked or expired signer would
# mean re-flashing every box; with the CA, next year's signer arrives as an ordinary update.
set -u
[ $# -ge 2 ] || { sed -n '3,4p' "$0" >&2; exit 2; }
KR=$1; SG=$2; DAYS=${3:-30}
for f in "$KR" "$SG"; do [ -s "$f" ] || { echo "refusing: $f is missing or empty" >&2; exit 2; }; done
case "$DAYS" in ''|*[!0-9]*) echo "refusing: <min-days> must be a number" >&2; exit 2 ;; esac
if grep -q 'PRIVATE KEY' "$KR" "$SG"; then echo "refusing: a private key was given; this check reads certificates only" >&2; exit 2; fi
bad=0
no() { echo "refusing: $*" >&2; bad=1; }
x() { f=$1; shift; openssl x509 -in "$f" -noout "$@" 2>/dev/null; }
n=$(grep -c -- '-----BEGIN CERTIFICATE-----' "$KR")
[ "$n" = 1 ] || no "the keyring must hold exactly one certificate, the RAUC CA (it holds $n)"
x "$KR" -subject >/dev/null || { echo "refusing: $KR is not a PEM certificate" >&2; exit 1; }
x "$SG" -subject >/dev/null || { echo "refusing: $SG is not a PEM certificate" >&2; exit 1; }
x "$KR" -ext basicConstraints | grep -q 'CA:TRUE' || no "the keyring is not a CA (basicConstraints CA:TRUE missing): publishing needs ONEMIND_RAUC_KEYRING_CERT = the RAUC CA"
x "$KR" -ext keyUsage | grep -q 'Certificate Sign' || no "the keyring CA may not sign certificates (keyUsage keyCertSign missing)"
[ "$(x "$KR" -fingerprint -sha256)" != "$(x "$SG" -fingerprint -sha256)" ] || no "the keyring IS the signer certificate (KEYS.md option C): use the RAUC CA"
[ "$(x "$KR" -pubkey)" != "$(x "$SG" -pubkey)" ] || no "the keyring and the signer share one key pair: use the RAUC CA"
if x "$SG" -ext basicConstraints | grep -q 'CA:TRUE'; then no "the signer is itself a CA; the signer certificate must be a leaf (os/assemble/signer.ext)"; fi
v=$(openssl verify -CAfile "$KR" "$SG" 2>&1) || no "the signer does not verify against the keyring: $(printf '%s' "$v" | tr '\n' ' ')"
x "$SG" -checkend $((DAYS * 86400)) >/dev/null || no "the signer expires within $DAYS days ($(x "$SG" -enddate)): issue this year's signer (scripts/rauc-ca.sh signer)"
[ "$bad" = 0 ] || exit 1
echo "ok: keyring is the RAUC CA ($(x "$KR" -subject)), $(x "$KR" -fingerprint -sha256)"
echo "ok: signer ($(x "$SG" -subject)) chains to it, more than $DAYS days left, $(x "$SG" -enddate)"
