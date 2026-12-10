#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Run the selected Debian layers after the core/board install. Debian's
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

for layer in $(cat "$1"); do
    # The core and board desktop lists are installed together. Firmware has
    # its own licence checks and honours the open-build flag.
    case "$layer" in core|desktop|firmware) continue ;; esac
    list="$here/debian-$layer.txt"
    hook="$here/debian-$layer.sh"
    packages=$(sed 's/#.*//' "$list")
    enabled_units > "$work/before"
    if [ -f "$hook" ]; then
        sh "$hook" $packages
    else
        apt-get install -y $packages
    fi
    enabled_units > "$work/after"
    LC_ALL=C sort -o "$work/before" "$work/before"
    LC_ALL=C sort -o "$work/after" "$work/after"
    diff -u "$work/before" "$work/after"
    echo "$layer: $(wc -l < "$work/after") enabled system and global user units before and after"
done
