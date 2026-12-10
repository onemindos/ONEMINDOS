#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
here=$(dirname "$0")

# The plugins depend on PipeWire; only extend the existing desktop audio stack.
if dpkg-query -W -f='${Status}\n' pipewire 2>/dev/null | grep -Fxq 'install ok installed'; then
    set -- "$@" $(sed 's/#.*//' "$here/debian-media-pipewire.txt")
fi
apt-get install -y "$@"

# Leave ALSA tools available without applying stock sound-state configuration.
update-rc.d alsa-utils disable
systemctl --root=/ mask alsa-utils.service alsa-restore.service alsa-state.service
install -d /etc/udev/rules.d
ln -sfn /dev/null /etc/udev/rules.d/90-alsa-restore.rules
