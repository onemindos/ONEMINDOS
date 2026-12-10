#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Print the layers for a board, or the board's selected Debian package file.
set -eu
mode=$1
board=$2

case "$mode" in
    select)
        profile="$board/package-layers-debian"
        if [ -f "$profile" ]; then
            layers=$(sed 's/#.*//' "$profile")
        else
            layers='core diagnostics security firmware'
        fi
        seen=' '
        for layer in $layers; do
            case "$layer" in
                core|diagnostics|security|rescue|knowledge|media|developer|desktop|firmware) ;;
                *) echo "Unknown Debian package layer: $layer" >&2; exit 1 ;;
            esac
            case "$seen" in
                *" $layer "*) echo "Duplicate Debian package layer: $layer" >&2; exit 1 ;;
            esac
            seen="$seen$layer "
            printf '%s\n' "$layer"
        done
        case "$seen" in *' core '*) ;; *) echo 'Debian boards require the core layer' >&2; exit 1 ;; esac
        ;;
    board-packages)
        packages="$board/packages-debian.txt"
        [ -f "$packages" ] || exit 0
        if grep -Fxq '# layer: desktop' "$packages" && ! grep -Fxq desktop "$3"; then
            exit 0
        fi
        printf '%s\n' "$packages"
        ;;
    *) echo "Unknown Debian layer selection mode: $mode" >&2; exit 1 ;;
esac
