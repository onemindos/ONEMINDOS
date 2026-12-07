#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Will these files fit as GitHub release assets? (release preflight, 2026-12-07)
#   asset-size.sh <file>...
# GitHub refuses a release asset of 2 GiB or more. The security nightly's publish job uploads every bundle and
# installer-attach the stick only after the release tag is pushed, so the build, bundle and installer jobs check
# their own outputs here first: a file of 2 GiB (2147483648 bytes) or more fails with a clear message, and one
# above 1.9 GiB warns that the image is close to the limit. Exit 1 if any file is too big, 2 on a usage error.
set -eu
LIMIT=2147483648          # 2 GiB: GitHub's per-asset limit (files must be under it)
WARN=2040109465           # 1.9 GiB
[ $# -gt 0 ] || { echo "usage: $0 <file>..." >&2; exit 2; }
rc=0
for f in "$@"; do
  [ -f "$f" ] || { echo "asset-size: $f is not a file" >&2; exit 2; }
  s=$(wc -c < "$f" | tr -d ' ')
  gib=$(awk -v s="$s" 'BEGIN { printf "%.2f", s / 1073741824 }')
  if [ "$s" -ge "$LIMIT" ]; then
    echo "::error::$(basename "$f") is $gib GiB ($s bytes): a GitHub release asset must be under 2 GiB; shrink it before it is published"
    rc=1
  elif [ "$s" -gt "$WARN" ]; then
    echo "::warning::$(basename "$f") is $gib GiB ($s bytes), close to GitHub's 2 GiB asset limit"
  else
    echo "asset-size: $(basename "$f") $gib GiB ok"
  fi
done
exit $rc
