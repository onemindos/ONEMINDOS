#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Run in the publish checkout after making a signed refresh commit on release/next.
# Keep that commit's tree while preserving the remote branch's ancestry, so a
# normal push updates the PR and a concurrent writer is detected by Git.
set -euo pipefail
branch=${1:?give the bot branch}
rc=0
git ls-remote --exit-code --heads origin "refs/heads/$branch" >/dev/null || rc=$?
case "$rc" in
    0) git fetch --no-tags origin "refs/heads/$branch"
       git merge -q --no-ff -s ours --signoff --no-edit FETCH_HEAD ;;
    2) ;;
    *) exit "$rc" ;;
esac
