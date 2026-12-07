#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# The ONE online step of the YubiKey ceremony (CEREMONY-CHECKLIST.md Y0, CEREMONY.md "Before the day"), on the
# Debian 13 live USB, before the network goes off. It does what the founder would otherwise type by hand:
#   1. installs the tools (Debian packages; the live image has no git and no python3-venv, so they are added here;
#      efitools, sbsigntool and uuid-runtime for the optional Secure Boot part)
#   2. fetches this repository at the reviewed commit and checks it is exactly that commit
#   3. installs the pinned python-tuf tools into a venv (hashes checked by pip)
#   4. downloads Yubico's PIV attestation CAs (old root, new intermediates, new root, for firmware before and after
#      5.7.4) into one file and prints its sha256 to compare with the paper
#   5. writes ~/onemind-ceremony.sh, which runs the guide's rehearsal and then the real run (always the same work
#      folder, so a resume is the same command)
# It makes no key and reads no secret. Afterwards switch the network off and run: sh ~/onemind-ceremony.sh
#
#   sh ceremony-live-prepare.sh <reviewed commit, 12+ hex characters>
#   (or put the commit in a file commit.txt next to this script, as Claude does on the transfer stick)
#
# Rehearsed in a Debian 13 VM on 2026-12-06 (package names and the libykcs11 path verified there).
set -eu
REPO_URL=${ONEMIND_CEREMONY_REPO_URL:-https://github.com/onemindos/ONEMINDOS.git}
H=${ONEMIND_CEREMONY_HOME:-$HOME}
YUBICO=https://developers.yubico.com
PKGS="git python3-venv yubikey-manager ykcs11 pcscd softhsm2 age openssl cryptsetup exfatprogs efitools sbsigntool uuid-runtime"

commit=${1:-}
if [ -z "$commit" ] && [ -f "$(dirname "$0")/commit.txt" ]; then commit=$(tr -d ' \r\n' <"$(dirname "$0")/commit.txt"); fi
case "$commit" in
  ''|*[!0-9a-fA-F]*) echo "usage: sh $0 <reviewed commit (12 or more hex characters, from your checklist)>" >&2; exit 2 ;;
esac
[ "${#commit}" -ge 12 ] || { echo "the commit must be at least 12 characters (from your checklist)" >&2; exit 2; }
[ "$(uname -s)" = Linux ] || { echo "run this on the Debian live laptop, not here" >&2; exit 2; }
if [ -n "${CI:-}${GITHUB_ACTIONS:-}" ]; then echo "refusing: the ceremony is prepared by a person, never in CI" >&2; exit 2; fi

say() { printf '\n==> %s\n' "$*"; }

say "1/5 Installing the tools (needs the network; the live system forgets them at power-off)"
sudo apt-get update -qq
# shellcheck disable=SC2086  # the package list is meant to split
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq $PKGS
sudo systemctl start pcscd.socket 2>/dev/null || true
LIB=$(dpkg -L ykcs11 | grep '/libykcs11\.so$' | head -n 1)
[ -n "$LIB" ] && [ -e "$LIB" ] || { echo "STOP: could not find libykcs11.so from the ykcs11 package" >&2; exit 1; }
echo "ok: Yubico's PKCS#11 module is $LIB"

say "2/5 Fetching OneMind at the reviewed commit $commit"
R="$H/ONEMINDOS"
# A partial clone: history without old file contents, then only the reviewed commit's files. The live system keeps
# everything in RAM, so this stays small.
[ -d "$R/.git" ] || git clone -q --filter=blob:none --no-checkout "$REPO_URL" "$R"
git -C "$R" fetch -q origin
git -C "$R" -c advice.detachedHead=false checkout -q --detach "$commit"
head=$(git -C "$R" rev-parse HEAD)
case "$head" in
  "$(printf %s "$commit" | tr 'A-F' 'a-f')"*) echo "ok: the repository is at $head" ;;
  *) echo "STOP: the repository is at $head, not $commit" >&2; exit 1 ;;
esac
[ -z "$(git -C "$R" status --porcelain)" ] || { echo "STOP: the checkout has local changes" >&2; exit 1; }

say "3/5 Installing the pinned python-tuf tools (pip checks every hash)"
V="$H/onemind-tuf-venv"
[ -x "$V/bin/python" ] || python3 -m venv "$V"
(cd "$R" && "$V/bin/pip" install -q --require-hashes --only-binary :all: -r os/update/requirements-tuf.txt)
"$V/bin/python" -c 'import tuf, securesystemslib, pkcs11' || { echo "STOP: the python-tuf tools did not install" >&2; exit 1; }
echo "ok: python-tuf tools installed"

say "4/5 Downloading Yubico's PIV attestation CAs"
CA="$H/yubico-piv-ca-bundle.pem"
T=$(mktemp -d)
for f in PKI/yubico-piv-ca-1.pem PKI/yubico-intermediate.pem PKI/yubico-ca-1.pem; do
  curl -fsSL --proto '=https' -o "$T/$(basename "$f")" "$YUBICO/$f"
done
cat "$T/yubico-piv-ca-1.pem" "$T/yubico-intermediate.pem" "$T/yubico-ca-1.pem" >"$CA"
rm -rf "$T"
CASHA=$(sha256sum "$CA" | cut -d' ' -f1)

say "5/5 Writing the start command ~/onemind-ceremony.sh"
L="$H/onemind-ceremony.sh"
cat >"$L" <<EOF
#!/bin/sh
# Written by scripts/ceremony-live-prepare.sh. Runs the guided YubiKey ceremony (CEREMONY-CHECKLIST.md part Y).
# Run it again after any interruption: it continues where it stopped.
unset ONEMIND_TUF_PIN ONEMIND_TUF_PASSPHRASE ONEMIND_ATTEST_WITHOUT_CA ONEMIND_CEREMONY_ALLOW_NETWORK ONEMIND_RAUC_REHEARSAL_ONLINE
export PYTHON="$V/bin/python" PYKCS11LIB="$LIB" YUBICO_PIV_CA="$CA"
umask 077
cd "$R" || exit 1
if [ ! -f "$H/.onemind-rehearsal-passed" ]; then
  echo "== First the rehearsal on throwaway software keys (about a minute; nothing real) =="
  rm -rf "$H/onemind-rehearsal"
  if python3 scripts/ceremony-guide.py --yubikey --rehearsal --work "$H/onemind-rehearsal" >"$H/onemind-rehearsal.log" 2>&1 \\
      && grep -q 'REHEARSAL PASSED' "$H/onemind-rehearsal.log"; then
    rm -rf "$H/onemind-rehearsal"; touch "$H/.onemind-rehearsal-passed"
    echo "REHEARSAL PASSED. When the guide asks whether the rehearsal printed REHEARSAL PASSED, type PASSED."
  else
    tail -n 20 "$H/onemind-rehearsal.log"; echo "STOP: the rehearsal did not pass. Do not touch a YubiKey; tell Claude."; exit 1
  fi
fi
exec python3 scripts/ceremony-guide.py --yubikey --work "$H/ceremony-work"
EOF
chmod 700 "$L"

cat <<EOF

############################################################
#  READY. Compare these with your paper checklist:
#    commit:                 $head
#    Yubico CA file sha256:  $CASHA
#
#  Now switch the network OFF: top-right corner -> Wi-Fi off
#  (and Airplane mode on); unplug any network cable.
#  Then type:   sh ~/onemind-ceremony.sh
############################################################
EOF
