#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
apt-get install -y "$@"

# Keep hdparm available to the owner without applying settings on device
# discovery or resume.
install -d /etc/udev/rules.d
ln -sfn /dev/null /etc/udev/rules.d/85-hdparm.rules
rm -f /usr/lib/systemd/system-sleep/hdparm
