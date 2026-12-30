#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail

if [[ $# != 6 && $# != 7 ]]; then
    echo "Usage: $0 BASE_INITRD STATIC_BUSYBOX INSTALLER_ISO SHA256 HTTP_URL OUTPUT_INITRD [RTL_NIC_FIRMWARE_DIR]" >&2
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

lsinitramfs "$base_initrd" > "$work/base-files"
for module in realtek r8169 libphy e1000e igc; do
    if ! grep -Eq "/$module\.ko(\.(xz|zst|gz))?$" "$work/base-files"; then
        echo "Base initramfs is missing $module.ko; use the matching Debian installer initramfs." >&2
        exit 1
    fi
done
if [[ $# = 7 ]]; then
    # Allow a pinned lab ISO built before firmware-realtek was added.
    firmware=("$7"/*.fw)
    install -d "$overlay/usr/lib/firmware/rtl_nic"
    install -m 0644 "${firmware[@]}" "$overlay/usr/lib/firmware/rtl_nic/"
elif ! grep -Eq '/firmware/rtl_nic/[^/]+\.fw(\.(xz|zst|gz))?$' "$work/base-files"; then
    echo 'Base initramfs is missing rtl_nic firmware; supply RTL_NIC_FIRMWARE_DIR.' >&2
    exit 1
fi

# udev may autoload r8169 before local-top executes.
install -d "$overlay/etc/modprobe.d"
printf '%s\n' 'softdep r8169 pre: realtek' > "$overlay/etc/modprobe.d/onemind-netboot.conf"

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

# Load the Realtek PHY driver before probing the Realtek PCI NIC.
modprobe realtek || :
modprobe r8169 || :
modprobe e1000e || :
modprobe igc || :
udevadm settle --timeout=15 || :

# BOOTIF uses PXELINUX's 01-aa-bb-cc-dd-ee-ff format. A loader can also
# supply pxe_mac=aa:bb:cc:dd:ee:ff.
bootif=
pxe_mac=
set -f
read -r cmdline < /proc/cmdline || :
for arg in $cmdline; do
    case "$arg" in
        BOOTIF=*) bootif=${arg#BOOTIF=} ;;
        pxe_mac=*) pxe_mac=${arg#pxe_mac=} ;;
    esac
done
set +f
boot_mac=${bootif:-$pxe_mac}
boot_mac=$(printf '%s' "${boot_mac#01-}" | "$bb" tr 'A-F-' 'a-f:')

select_nic() {
    for nic in /sys/class/net/*; do
        driver_link=$(readlink "$nic/device/driver") || continue
        driver=${driver_link##*/}
        case "$driver" in
            r8169|e1000e|igc) ;;
            *) continue ;;
        esac
        if [ -n "$boot_mac" ]; then
            read -r mac < "$nic/address" || continue
            [ "$mac" = "$boot_mac" ] || continue
        else
            read -r carrier 2>/dev/null < "$nic/carrier" || continue
            [ "$carrier" = 1 ] || continue
        fi
        iface=${nic##*/}
        return 0
    done
    return 1
}

# Carrier becomes readable only after the interface is administratively up.
if [ -z "$boot_mac" ]; then
    for nic in /sys/class/net/*; do
        driver_link=$(readlink "$nic/device/driver") || continue
        case "${driver_link##*/}" in
            r8169|e1000e|igc) "$bb" ip link set dev "${nic##*/}" up || : ;;
        esac
    done
fi
remaining=15
until select_nic; do
    [ "$remaining" -gt 0 ] || fail 'NIC driver bind: no supported NIC matches the boot MAC or has carrier'
    remaining=$((remaining - 1))
    sleep 1
done
milestone "NIC driver bound: $driver"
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
