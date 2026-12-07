#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# make lint (D-B1.2): shellcheck on our shell, byte-compile our Python, SPDX headers on our files,
# no naive gate shipped (B5), no Ubuntu artifact uploaded (Z-01), every NATS subject registered (#600).
set -eu
cd "$(git rev-parse --show-toplevel)"
rc=0
OURS="os test scripts lab-kits .github Makefile"
sh_files=$(git ls-files -co --exclude-standard $OURS | while read -r f; do
  case "$f" in (*.sh) echo "$f";; (*) if head -c 40 "$f" 2>/dev/null | grep -qE "^#!/bin/(ba)?sh"; then echo "$f"; fi;; esac; done)
if command -v shellcheck >/dev/null; then
  echo "== shellcheck"; shellcheck -S warning -e SC1090,SC1091,SC2086,SC2046,SC2016,SC2155 $sh_files || rc=1
else echo "WARNING: shellcheck not installed (CI runs it)"; fi
echo "== python compile"
for f in $(git ls-files -co --exclude-standard $OURS | grep -E '\.py$'); do python3 -m py_compile "$f" || rc=1; done
echo "== SPDX headers (Apache-2.0) on OneMind files"
for f in $(git ls-files -co --exclude-standard $OURS | grep -vE '(\.keep|\.json|\.md|\.txt|\.ext|PREREGISTRATION\.sha256|etc/hostname|etc/hosts)$'); do
  [ -L "$f" ] && continue  # a symlink (os/rootfs/layers/onemind/etc/avahi/services/onemind-smb.service points into /data) has no text of its own
  # Vendored third-party files keep their own licence (MIT is Apache-compatible): only in a listed folder, only with
  # the MIT header, and the folder's LICENSE file is the licence text itself.
  case "$f" in (os/rootfs/layers/desktop-pc/usr/share/onemind/icons/*)
    [ "${f##*/}" = LICENSE ] && continue
    head -n 5 "$f" | grep -q 'SPDX-License-Identifier: MIT' && continue;; esac
  # Public key material from the key ceremony (D-031) cannot carry a header: a comment line would change the bytes
  # firmware, RAUC and the TUF client verify. Exempt only in the listed places, only by its key-material extension,
  # and only when it is public: a PEM file must open with a certificate or public-key line, and no file may name a
  # private key (test_image_patches.NoSigningMaterial and gitleaks check the same from their side).
  case "$f" in (os/secureboot/trust/*|os/update/ceremony-records/*/*|os/update/rauc-ca.pem|os/update/rauc-signer.pem)
    case "$f" in (*.pem|*.crt|*.cer|*.pub|*.esl|*.auth)
      if grep -q 'PRIVATE' "$f"; then echo "private key material: $f"; rc=1; continue; fi
      case "$f" in (*.pem|*.crt|*.pub)
        head -n 1 "$f" | grep -qxE -- '-----BEGIN (CERTIFICATE|PUBLIC KEY)-----' && continue
        echo "not a public certificate or key: $f"; rc=1; continue;; esac
      continue;; esac;; esac
  head -n 5 "$f" | grep -q 'SPDX-License-Identifier: Apache-2.0' || { echo "missing SPDX header: $f"; rc=1; }
done
echo "== every NATS subject in code is in the subject tree (#600, sdk/schema/onemind.subjects.json)"
python3 -I sdk/tools/subject-lint || rc=1
echo "== notification alerts have a fix action or help link (#684)"
python3 -I core/onemind_core/notify/catalogue.py || rc=1
echo "== engine register and D-032 licences"
python3 -I scripts/check-engines.py || rc=1
echo "== gateway database steps are additive only (note 20 section 4, internal/datasnap)"
python3 -I scripts/check-additive-migrations.py || rc=1
echo "== no naive gate outside test fixtures (B5)"
if git grep -n 'NAIVE' -- os/ | grep -v 'assemble.py'; then echo "naive gate code in os/"; rc=1; fi
echo "== no Ubuntu image is uploaded (Z-01)"
if grep -nE 'name: image-ubuntu|leg: ubuntu' .github/workflows/image.yml; then echo "Ubuntu artifact in image.yml"; rc=1; fi
[ $rc -eq 0 ] && echo "LINT: ok" || echo "LINT: FAILED"
exit $rc
