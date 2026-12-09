#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# x86_64-efi-node rootfs step, run inside the Containerfile after the board's files are copied (README.md here).
# It keeps a node image a node image and stops the build when it is not one:
#   1. the screen stack is absent (this board lists none of its packages and never copies layers/desktop-pc),
#   2. the hub's data is removed (the Containerfile copies it for every board; only a hub's gateway reads it),
#   3. what a worker or a leaf runs is present, and the role list says worker and leaf, never hub.
# NODE_ROOT is for test/unit/test_node_image.py only: the same checks on a made-up tree. The build leaves it unset.
set -eu
R=${NODE_ROOT:-}
die() { echo "x86_64-efi-node: $*" >&2; exit 1; }

# 1. No desktop, kiosk, browser, greeter, sound, Bluetooth or voice.
for f in /usr/bin/labwc /usr/bin/cage /usr/bin/chromium /usr/sbin/greetd /usr/bin/tuigreet /usr/bin/waybar \
         /usr/bin/thunar /usr/bin/foot /usr/bin/swaylock /usr/bin/pipewire /usr/libexec/bluetooth/bluetoothd \
         /usr/bin/espeak-ng /etc/greetd/config.toml /usr/lib/onemind/onemind-desktop; do
  [ ! -e "$R$f" ] || die "$f is in the image: a node image has no screen stack"
done

# 2. Hub-only data: the built-in world map and place index, the dashboard's static files, the starter apps' images.
#    k3s-starter-images skips a missing folder; the other two are opened only by the gateway, which a node never starts.
for d in maps dashboard starter-images; do
  rm -rf "$R/usr/lib/onemind/$d"
done

# 3. What a worker or a leaf runs: the agent and CLI, the bus leaf, the mesh, k3s, updates and the health gate,
#    backups, first boot with its setup page, and the text status screen on the box's own monitor.
for f in /usr/bin/onemindd /usr/bin/onemind /usr/bin/nats-server /usr/sbin/tailscaled /usr/bin/tailscale \
         /usr/bin/rauc /usr/local/bin/k3s /usr/lib/onemind/restic /usr/lib/onemind/onemind-firstboot \
         /usr/lib/onemind/onemind-screen /usr/lib/onemind/onemind-health-gate /usr/lib/onemind/onemind-leaf-check; do
  [ -x "$R$f" ] || die "$f is missing: a worker or a leaf needs it"
done
for u in onemind-firstboot onemind-setup onemind-fabric-join onemind-nats-leaf onemindd tailscaled k3s \
         onemind-update onemind-health-gate onemind-screen; do
  [ -f "$R/usr/lib/systemd/system/$u.service" ] || die "unit $u.service is missing: a worker or a leaf needs it"
done
[ -L "$R/usr/lib/systemd/system/multi-user.target.wants/onemind-screen.service" ] || die "the text status screen is not wired"
roles=$(sed 's/#.*//' "$R/usr/lib/onemind/image-roles" | tr -s ' \t\n' '\n' | sed '/^$/d' | sort | tr '\n' ' ')
[ "$roles" = "leaf worker " ] || die "image-roles must name worker and leaf only, found: $roles"
echo "x86_64-efi-node: no screen stack, no hub data (maps, dashboard, starter images); roles: $roles"
