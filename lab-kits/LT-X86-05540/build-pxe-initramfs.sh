#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail

if [[ $# != 6 ]]; then
    echo "Usage: $0 BASE_INITRD STATIC_BUSYBOX INSTALLER_ISO SHA256 HTTP_URL OUTPUT_INITRD" >&2
    exit 2
fi
base_initrd=$1
busybox=$2
iso=$3
digest=$4
url=$5
output=$6

if [[ ! $digest =~ ^[a-f0-9]{64}$ || ! $url =~ ^http://[A-Za-z0-9.-]+(:[0-9]+)?/[A-Za-z0-9._/-]+$ ]]; then
    echo 'Expected a lowercase SHA-256 and a plain lab HTTP URL.' >&2
    exit 2
fi
actual=$(sha256sum < "$iso")
if [[ ${actual%% *} != "$digest" ]]; then
    echo 'Installer ISO checksum mismatch.' >&2
    exit 1
fi

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
overlay=$work/overlay
local_top=$overlay/scripts/local-top
install -d "$local_top" "$overlay/usr/lib/onemind-netboot"
install -m 0755 "$busybox" "$overlay/usr/lib/onemind-netboot/busybox"

# Debian's run_scripts sources ORDER instead of scanning local-top for executables.
printf '%s\n' '/scripts/local-top/onemind-lab-netboot "$@"' > "$local_top/ORDER"
hook=$local_top/onemind-lab-netboot
cat > "$hook" <<'EOF'
#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -e
PREREQ=""
prereqs() { echo "$PREREQ"; }
if [ "${1:-}" = prereqs ]; then prereqs; exit 0; fi
. /scripts/functions
PATH=/usr/sbin:/usr/bin:/sbin:/bin
bb=/usr/lib/onemind-netboot/busybox
dest=/run/onemind-netboot
EOF
printf "iso_url='%s'\niso_sha256='%s'\n" "$url" "$digest" >> "$hook"
cat >> "$hook" <<'EOF'
modprobe e1000e || :
modprobe igc || :
udevadm settle --timeout=15 || :
if configure_networking && [ -s /run/net-eth0.conf ]; then
    :
else
    panic 'OneMind lab DHCP failed'
    exit 1
fi
mkdir -p "$dest"
mount -t tmpfs -o size=2700m,nodev,nosuid tmpfs "$dest"
echo 'ONEMIND-NETBOOT: downloading checksum-pinned lab installer'
"$bb" wget -T 420 -O "$dest/installer.iso" "$iso_url" || { panic 'OneMind lab ISO transfer failed'; exit 1; }
digest=$("$bb" sha256sum "$dest/installer.iso")
case "$digest" in
    "$iso_sha256 "*) ;;
    *) panic 'OneMind lab ISO checksum mismatch'; exit 1 ;;
esac
modprobe loop
modprobe isofs
"$bb" losetup -r /dev/loop0 "$dest/installer.iso" || { panic 'OneMind optical loop device setup failed'; exit 1; }
echo 'ONEMIND-NETBOOT: verified the installer ISO; switching to optical root'
EOF
chmod 0755 "$hook"

(cd "$overlay" && find . -print0 | cpio -0 -o -H newc | gzip -n) > "$work/overlay.cpio.gz"
cat "$base_initrd" "$work/overlay.cpio.gz" > "$work/initrd.img"
(set -o noclobber; cat "$work/initrd.img" > "$output")
