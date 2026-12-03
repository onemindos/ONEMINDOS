#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# I27: a secret sealed to PCR 7 unseals, and stops unsealing after PCR 7 changes. Runs against swtpm (CI only; the
# image never ships swtpm). Needs: swtpm swtpm-tools tpm2-tools. Uses the swtpm socket TCTI, not /dev/tpmrm0.
set -euo pipefail
d=$(mktemp -d); trap 'kill "${pid:-0}" 2>/dev/null || true; rm -rf "$d"' EXIT
swtpm_setup --tpm2 --tpmstate "$d" --create-ek-cert --create-platform-cert --lock-nvram >/dev/null 2>&1 || swtpm_setup --tpm2 --tpmstate "$d" >/dev/null
swtpm socket --tpm2 --tpmstate dir="$d" --ctrl type=unixio,path="$d/sock.ctrl" --server type=unixio,path="$d/sock" --flags not-need-init,startup-clear &
pid=$!
for _ in $(seq 50); do [ -S "$d/sock" ] && [ -S "$d/sock.ctrl" ] && break; sleep 0.1; done
export TPM2TOOLS_TCTI="swtpm:path=$d/sock"
cd "$d"
tpm2_pcrread sha256:7 | grep -Eq '7 *: 0x[0-9A-Fa-f]{64}'
echo secret123 > secret.txt
tpm2_createprimary -C o -c primary.ctx -Q
# swtpm has only a few transient object slots and every tool run leaves its object loaded: flush between steps.
tpm2_flushcontext -t
tpm2_startauthsession -S session.ctx -Q
tpm2_policypcr -S session.ctx -l sha256:7 -L policy.dat -Q
tpm2_flushcontext session.ctx -Q
tpm2_create -C primary.ctx -L policy.dat -i secret.txt -u key.pub -r key.priv -Q
tpm2_flushcontext -t
tpm2_load -C primary.ctx -u key.pub -r key.priv -c key.ctx -Q
tpm2_flushcontext -t
unseal() { tpm2_flushcontext -t; tpm2_startauthsession --policy-session -S s.ctx -Q && tpm2_policypcr -S s.ctx -l sha256:7 -Q && tpm2_unseal -c key.ctx -p session:s.ctx; r=$?; tpm2_flushcontext s.ctx -Q 2>/dev/null || true; tpm2_flushcontext -t; return $r; }
[ "$(unseal)" = "secret123" ] || { echo "FAIL: unseal with unchanged PCR 7" >&2; exit 1; }
tpm2_pcrextend "7:sha256=$(printf '%064d' 1)"
if unseal >/dev/null 2>&1; then echo "FAIL: unsealed after PCR 7 changed" >&2; exit 1; fi
echo "PASS: sealed to PCR 7, unsealed, and refused after PCR 7 changed"
