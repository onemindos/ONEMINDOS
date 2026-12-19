#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Run the Debian package batches after the ordinary package install. Debian's
# maintainer scripts can enable units even while policy-rc.d blocks starting them.
set -eu
here=$(dirname "$0")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

enabled_units() {
    for scope in --system --global; do
        systemctl "$scope" --root=/ list-unit-files --no-pager --no-legend \
            --state=enabled,enabled-runtime > "$work/units"
        awk -v scope="$scope" '{ print scope, $1 }' "$work/units"
    done
}

for batch in "$here"/debian-batch-*.sh; do
    [ -f "$batch" ] || continue
    enabled_units > "$work/before"
    sh "$batch"
    enabled_units > "$work/after"
    LC_ALL=C sort -o "$work/before" "$work/before"
    LC_ALL=C sort -o "$work/after" "$work/after"
    diff -u "$work/before" "$work/after"
    echo "${batch##*/}: $(wc -l < "$work/after") enabled system and global user units before and after"
done
