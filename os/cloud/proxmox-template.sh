#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Make a Proxmox VE template from onemind-cloud-proxmox-<v>.qcow2 (docs/leap/core/CLOUD-IMAGES.md §3.5).
# Run ON the Proxmox host as root (qm). UEFI (OVMF) without pre-enrolled Secure Boot keys, q35,
# virtio-scsi, a cloud-init drive (NoCloud), a standard display (the noVNC console shows the box's own screen: the
# owner token once and the six-digit box code, #1724) and a serial port as a second console (`qm terminal <id>`).
# Needs: Proxmox VE 8 or later (`import-from`), a storage for disks and, for the role, a snippets storage.
#   proxmox-template.sh <image.qcow2> <vmid> [storage] [bridge]
#
#   For an existing VM with a serial-only display, select Standard VGA under Hardware > Display
#   in Proxmox. Keep the serial port. Apply the display change at the next planned stop and start.
#   Open Console (noVNC) to read the six-digit setup code from the OneMind screen.
set -eu
usage() { sed -n 's/^#   //p' "$0"; }
case ${1:-} in -h|--help) usage; exit 0 ;; esac
[ $# -ge 2 ] || { usage; exit 2; }
. "$(dirname "$0")/lib.sh"
need qm sha256sum
IMG=$(readlink -f "$1"); ID=$2; ST=${3:-local-lvm}; BR=${4:-vmbr0}
verify "$IMG"
N=$(basename "$IMG" .qcow2); V=${N#onemind-cloud-proxmox-}
qm create "$ID" --name "onemind-$(slug "$V")" --ostype l26 --machine q35 --bios ovmf \
  --efidisk0 "$ST:1,efitype=4m,pre-enrolled-keys=0" --cpu host --cores 2 --memory 4096 \
  --scsihw virtio-scsi-single --scsi0 "$ST:0,import-from=$IMG,discard=on" --boot order=scsi0 \
  --net0 "virtio,bridge=$BR" --serial0 socket --vga std --ide2 "$ST:cloudinit" --citype nocloud \
  --ciuser admin --agent 0 --description "OneMind OS $V (cloud-proxmox)"
qm template "$ID"
cat <<HINT
Template $ID. A hub from it (the role comes from a user-data snippet; it replaces Proxmox's generated
user-data, so it carries your SSH key too: see docs/leap/core/CLOUD-IMAGES.md §3.5):
  cp hub.yaml /var/lib/vz/snippets/onemind-hub.yaml       # a storage with content type "snippets"
  qm clone $ID 200 --name onemind-hub --full
  qm set 200 --cicustom user=local:snippets/onemind-hub.yaml --ipconfig0 ip=dhcp
  qm resize 200 scsi0 +24G && qm start 200
Owner token and the six-digit box code (to claim the box): on the VM's display (noVNC console). Not on its
  serial port (qm terminal) unless the snippet sets secrets_serial: yes under onemind: (who opens it sees them).
Owner token, also: ssh admin@<ip> sudo cat /run/onemind/owner-token until the first reboot
  or (best for a lab) owner_token_sha256: <sha256 of a token you made> under onemind: in the snippet
HINT
