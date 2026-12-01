#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Remove the completed job's generated disk images. Checkout handles other workspace files.
set -euo pipefail

[[ -n "${ONEMIND_RUNNER_ROOT:-}" && -n "${GITHUB_WORKSPACE:-}" ]] || exit 0
work=$(cd -P -- "$ONEMIND_RUNNER_ROOT/_work" && pwd -P) || exit 0
workspace=$(cd -P -- "$GITHUB_WORKSPACE" && pwd -P) || exit 0
[[ "$work" == "$ONEMIND_RUNNER_ROOT/_work" && "$workspace" == "$work/ONEMINDOS/ONEMINDOS" ]] || exit 0
out="$workspace/out"
[[ -e "$out" || -L "$out" ]] || exit 0
if ! find "$out" -xdev -depth -delete 2>/dev/null; then
    owner=$(cd -P -- "$(dirname -- "$0")" && pwd -P)/own-r530-output.sh
    (cd -- "$workspace" && "$owner")
    find "$out" -xdev -depth -delete
fi
