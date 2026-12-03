#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# The image tools run as root. Give their artifacts back to the runner via the existing Docker socket.
set -euo pipefail

[[ -d out && ! -L out ]] || exit 0
docker run --rm --pull never --network none --read-only --cap-drop ALL \
    --cap-add CHOWN --cap-add DAC_OVERRIDE --cap-add FOWNER --security-opt no-new-privileges \
    --mount "type=bind,source=$(pwd -P)/out,target=/out" \
    --entrypoint=/usr/bin/chown onemind-tools:ci -hR -- "$(id -u):$(id -g)" /out
chmod -R u+rwX out
