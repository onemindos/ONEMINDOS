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
local_bottom=$overlay/scripts/local-bottom
install -d "$local_top" "$local_bottom" "$overlay/usr/lib/onemind-netboot"
install -m 0755 "$busybox" "$overlay/usr/lib/onemind-netboot/busybox"

# The lab ISO has neither dispatcher. Debian sources ORDER in each phase.
printf '%s\n' '/scripts/local-top/onemind-lab-netboot "$@"' > "$local_top/ORDER"
printf '%s\n' '/scripts/local-top/onemind-lab-netboot mounted' > "$local_bottom/ORDER"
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
milestone() {
    # The kernel delivers this notice to both tty0 and ttyS0.
    printf '<5>ONEMIND-NETBOOT: %s\n' "$*" > /dev/kmsg ||
        printf 'ONEMIND-NETBOOT: %s\n' "$*"
}

fail() {
    milestone "FAILED $*"
    panic "ONEMIND-NETBOOT: FAILED $*"
    exit 1
}

if [ "${1:-}" = mounted ]; then
    "$bb" grep -qs "^/dev/loop0 ${rootmnt} iso9660 ro[, ]" /proc/mounts ||
        fail 'root mount: expected read-only ISO9660 on /dev/loop0'
    milestone 'root mounted: ISO9660 on /dev/loop0'
    # Debian validates and executes init after moving /dev to the root.
    milestone 'handing off to installer'
    exit 0
fi

# These Debian kernel modules are already in the lab ISO initramfs. Confirm
# the interface has actually bound, since loading a module alone proves little.
modprobe e1000e || :
modprobe igc || :
udevadm settle --timeout=15 || :
iface=eth0
driver_link=$(readlink "/sys/class/net/$iface/device/driver") || driver_link=
driver=${driver_link##*/}
case "$driver" in
    e1000e|igc) milestone "NIC driver bound: $driver" ;;
    *) fail "NIC driver bind: no e1000e or igc on $iface" ;;
esac
milestone "interface selected: $iface"
IP=":::::$iface:dhcp"
milestone 'requesting DHCP lease'
if ! configure_networking || [ ! -s "/run/net-$iface.conf" ]; then
    fail "DHCP lease on $iface"
fi
milestone "DHCP lease acquired on $iface"

mkdir -p "$dest" && mount -t tmpfs -o size=2700m,nodev,nosuid tmpfs "$dest" ||
    fail 'HTTP fetch: could not prepare ISO storage'
milestone 'HTTP fetch started'
"$bb" wget -q -T 420 -O "$dest/installer.iso" "$iso_url" || fail 'HTTP fetch'
milestone 'HTTP fetch finished'
milestone 'checking ISO SHA-256'
digest=$("$bb" sha256sum "$dest/installer.iso") || fail 'ISO SHA-256: could not read payload'
case "$digest" in
    "$iso_sha256 "*) ;;
    *) fail 'ISO SHA-256: checksum mismatch' ;;
esac
milestone 'ISO SHA-256 verified'
modprobe loop && modprobe isofs || fail 'root mount: could not load loop or isofs'
"$bb" losetup -r /dev/loop0 "$dest/installer.iso" || fail 'root mount: read-only loop setup'
milestone 'mounting installer root'
EOF
chmod 0755 "$hook"

(cd "$overlay" && find . -print0 | cpio -0 -o -H newc | gzip -n) > "$work/overlay.cpio.gz"
cat "$base_initrd" "$work/overlay.cpio.gz" > "$work/initrd.img"
(set -o noclobber; cat "$work/initrd.img" > "$output")
