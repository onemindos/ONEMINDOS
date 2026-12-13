#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Run inside the authorized Linux image lab with the ISO mounted read-only.
set -euo pipefail
if [[ $# != 6 ]]; then
    echo "usage: $0 COMMIT ISO ISO_SHA256 ISO_ROOT PXE_HTTP_ORIGIN NEW_OUTPUT" >&2
    exit 64
fi
commit=$1 iso=$2 iso_sha=$3 iso_root=$4 origin=$5 output=$6
[[ $commit =~ ^[0-9a-f]{40}$ && $iso_sha =~ ^[0-9a-f]{64}$ ]]
[[ $origin =~ ^http://[a-zA-Z0-9.-]+:18080$ ]]
: "${LAB_SIGNING_KEY:?owner-controlled lab signer required}"
: "${LAB_SIGNING_CERT:?public certificate required}"
: "${LATITUDE_DISK_MODEL:?exact verified model text from the Latitude installer required}"
[[ $LATITUDE_DISK_MODEL =~ ^[a-zA-Z0-9._\ -]{6,64}$ ]]
actual=$(sha256sum < "$iso")
[[ ${actual%% *} == "$iso_sha" ]]
mountpoint -q "$iso_root"
[[ $(findmnt -n -o FSTYPE --target "$iso_root") == iso9660 ]]
options=$(findmnt -n -o OPTIONS --target "$iso_root")
[[ ,$options, == *,ro,* ]]
device=$(findmnt -n -o SOURCE --target "$iso_root")
[[ $(losetup -n -O BACK-FILE "$device") == "$(realpath "$iso")" ]]
[[ $(stat -c %s "$iso") -lt $((2700 * 1024 * 1024)) ]]
version=$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert d["board"]=="x86_64-efi"; print(d["version"])' \
    "$iso_root/usr/share/onemind-installer/payload/payload.json")
[[ $version =~ ^[a-zA-Z0-9.+_-]+$ ]]
mkdir -m 0700 "$output"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp --reflink=auto -- "$iso" "$output/installer.iso"
cmdline='root=/dev/loop0 rootfstype=iso9660 ro rootwait ip=:::::eth0:dhcp net.ifnames=0 biosdevname=0 console=ttyS0,115200n8 console=tty0 loglevel=6 nomodeset systemd.show_status=1'
bash lab-kits/LT-X86-05540/build-pxe-initramfs.sh "$iso_root/boot/initrd.img" /usr/bin/busybox \
    "$output/installer.iso" "$iso_sha" "$origin/installer.iso" "$work/initrd.img"
PYTHONPATH=os/assemble python3 -c 'import sys; import uki; uki.build_unsigned_uki(*sys.argv[1:])' \
    "$iso_root/boot/vmlinuz" "$work/initrd.img" "$cmdline" "$iso_root/usr/lib/os-release" "$work/unsigned.efi"
sbsign --key "$LAB_SIGNING_KEY" --cert "$LAB_SIGNING_CERT" --output "$output/onemind-lab-pxe.efi" "$work/unsigned.efi"
sbverify --cert "$LAB_SIGNING_CERT" "$output/onemind-lab-pxe.efi"
efi_sha=$(sha256sum < "$output/onemind-lab-pxe.efi")
python3 -c 'import json,sys; fields=("commit","version","iso_sha256","efi_sha256","disk_model"); print(json.dumps(dict(zip(fields, sys.argv[1:], strict=True))))' \
    "$commit" "$version" "$iso_sha" "${efi_sha%% *}" "$LATITUDE_DISK_MODEL" > "$output/manifest.json"
