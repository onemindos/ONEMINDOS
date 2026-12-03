#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Try OneMind OS on Linux: download the trial disk (qcow2), check it, start it with KVM.
#
#   curl -fsSL https://github.com/onemindos/ONEMINDOS/releases/latest/download/try-linux.sh | sh
#
# What it does (nothing is hidden, nothing is sent anywhere, no account, no telemetry; it never uses sudo):
#   1. checks the CPU type (x86_64 or aarch64) and that KVM is usable (/dev/kvm, read and write);
#   2. checks for virt-install (libvirt) or qemu-system, and tells you the package command if both are missing;
#   3. downloads SHA256SUMS-trial and the qcow2 it names, over HTTPS, into ~/OneMind-Trial;
#   4. checks the SHA-256 and stops if it differs;
#   5. creates the VM (4 GB RAM, 2 cores) with virt-install, or starts it with qemu-system and port 8080 forwarded.
# Settings (environment variables, all optional):
#   ONEMIND_TRY_BASE_URL  where the files live (default: GitHub Releases of onemindos/ONEMINDOS, "latest")
#   ONEMIND_TRY_DIR       where to put the download (default: $HOME/OneMind-Trial)
#   ONEMIND_TRY_DRY_RUN=1 print the command that would start the VM, and do not start it
#   ONEMIND_TRY_VM_NAME   VM name for virt-install (default: onemind-trial)
#   ONEMIND_TRY_KVM       the KVM device to check (default: /dev/kvm)
#   ONEMIND_TRY_OVMF      UEFI firmware file for the plain-qemu path (default: searched in the usual places)
# Development images with throwaway keys. The checksum list comes from the same place as the file, so it proves the
# download is whole, not who made it. Read this script before you run it.
set -eu

BASE_URL="${ONEMIND_TRY_BASE_URL:-https://github.com/onemindos/ONEMINDOS/releases/latest/download}"
DEST="${ONEMIND_TRY_DIR:-${HOME:-.}/OneMind-Trial}"
DRY="${ONEMIND_TRY_DRY_RUN:-0}"
NAME="${ONEMIND_TRY_VM_NAME:-onemind-trial}"
SUMS="SHA256SUMS-trial"
KVM="${ONEMIND_TRY_KVM:-/dev/kvm}"

say() { printf '%s\n' "$*"; }
die() { printf 'try-linux.sh: %s\n' "$*" >&2; exit 1; }

case "$BASE_URL" in
  https://*) ;;
  *) die "ONEMIND_TRY_BASE_URL must start with https:// (got: $BASE_URL)" ;;
esac

# 1. the machine
[ "$(uname -s)" = "Linux" ] || die "this script is for Linux. On a Mac use try.sh, on Windows try-windows.ps1."
case "$(uname -m)" in
  x86_64|amd64) ARCH=x86_64-efi; QEMU=qemu-system-x86_64 ;;
  aarch64|arm64) ARCH=arm64-efi; QEMU=qemu-system-aarch64 ;;
  *) die "unsupported CPU $(uname -m) (trial images exist for x86_64 and aarch64)" ;;
esac
if [ ! -r "$KVM" ] || [ ! -w "$KVM" ]; then
  if [ "$DRY" = "1" ] && [ ! -e "$KVM" ]; then
    say "[dry run] $KVM is missing here; a real run would stop."
  else
    die "KVM is not usable (/dev/kvm missing, or you are not in the 'kvm' group). Enable virtualization in the BIOS/UEFI, then: sudo usermod -aG kvm \$USER and log in again. Without KVM the VM would be far too slow."
  fi
fi
command -v curl >/dev/null 2>&1 || die "curl not found"
command -v sha256sum >/dev/null 2>&1 || die "sha256sum not found"

# 2. a way to run it
if command -v virt-install >/dev/null 2>&1; then
  RUNNER=virt-install
elif command -v "$QEMU" >/dev/null 2>&1; then
  RUNNER=qemu
else
  die "neither virt-install nor $QEMU found. Debian/Ubuntu: sudo apt install qemu-system-x86 ovmf (or virtinst libvirt-daemon-system). Fedora: sudo dnf install qemu-kvm edk2-ovmf (or virt-install). Then run this again."
fi

# 3. download
mkdir -p "$DEST"
fetch() { curl -fL --proto '=https' --tlsv1.2 --retry 3 --progress-bar -o "$2" "$1"; }
say "Downloading $SUMS from $BASE_URL ..."
fetch "$BASE_URL/$SUMS" "$DEST/$SUMS" || die "could not download $BASE_URL/$SUMS"
case "$ARCH" in x86_64-efi) PAT='x86_64' ;; *) PAT='arm64' ;; esac
LINE="$(grep -E "^[0-9a-f]{64}  [A-Za-z0-9._-]*${PAT}[A-Za-z0-9._-]*\.qcow2\$" "$DEST/$SUMS" | head -n 1 || true)"
[ -n "$LINE" ] || die "$SUMS lists no $PAT qcow2 disk. Nothing was started."
WANT="${LINE%%  *}"
FILE="${LINE#*  }"
say "Downloading $FILE (a few GB) ..."
fetch "$BASE_URL/$FILE" "$DEST/$FILE" || die "could not download $BASE_URL/$FILE"

# 4. verify
GOT="$(sha256sum "$DEST/$FILE" | cut -d ' ' -f 1)"
if [ "$GOT" != "$WANT" ]; then
  rm -f "$DEST/$FILE"
  die "checksum mismatch for $FILE (wanted $WANT, got $GOT). The file was deleted and nothing was started."
fi
say "Checksum OK: $WANT"

# 5. start
if [ "$RUNNER" = "virt-install" ]; then
  set -- virt-install --name "$NAME" --memory 4096 --vcpus 2 --import --disk "path=$DEST/$FILE,format=qcow2,bus=virtio" \
    --osinfo detect=on,require=off --boot uefi --network network=default --noautoconsole
  if [ "$ARCH" = "arm64-efi" ]; then set -- "$@" --arch aarch64; fi
else
  if [ "$ARCH" = "x86_64-efi" ]; then
    FW=""
    for f in ${ONEMIND_TRY_OVMF:-} /usr/share/OVMF/OVMF_CODE_4M.fd /usr/share/OVMF/OVMF_CODE.fd /usr/share/edk2/ovmf/OVMF_CODE.fd /usr/share/qemu/OVMF.fd; do
      if [ -r "$f" ]; then FW="$f"; break; fi
    done
    [ -n "$FW" ] || die "no UEFI firmware (OVMF) found. Debian/Ubuntu: sudo apt install ovmf. Fedora: sudo dnf install edk2-ovmf."
    set -- "$QEMU" -machine q35 -accel kvm -cpu host -smp 2 -m 4096 -bios "$FW" \
      -drive "file=$DEST/$FILE,if=virtio,format=qcow2" -device virtio-gpu-pci -display gtk \
      -nic "user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:8080-:8080"
  else
    die "aarch64 without virt-install: install virtinst (libvirt) and run this again."
  fi
fi
say "VM command: $*"
if [ "$DRY" = "1" ]; then
  say "[dry run] not starting the VM."
else
  "$@"
fi

cat <<NEXT

Next steps
  1. The VM boots in a minute or two. With virt-install open it with: virt-viewer $NAME (or virt-manager).
  2. When its screen shows the OneMind setup address, open it in your browser. With qemu: http://127.0.0.1:8080/
     With libvirt's default network use the address on the VM screen (or http://onemind.local:8080/ if mDNS works).
  3. Follow the setup. This is the real OS: empty on purpose, no demo data. The "Trial box" label stays on screen.
  4. Start over: Settings > Factory reset (a trial box with no passkey yet only needs the confirmation phrase).
  5. Remove everything: virsh destroy $NAME; virsh undefine $NAME --nvram (virt-install), and delete $DEST.
Needs: 4 GB RAM free for the VM, 2 cores, about 45 GB free disk, KVM.
NEXT
