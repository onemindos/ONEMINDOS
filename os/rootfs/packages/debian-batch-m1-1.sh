#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
here=$(dirname "$0")

# Debian's iperf3 package asks whether to start a listener. Keep it a CLI.
printf '%s\n' 'iperf3 iperf3/start_daemon boolean false' | debconf-set-selections
apt-get install -y $(sed 's/#.*//' "$here/debian-m1-1.txt")

# Stop default enablement links, including any legacy SysV boot links.
systemctl --root=/ disable babeld.service earlyoom.service irqbalance.service \
    lldpd.service machines.target timemaster.service upower.service vnstat.service

# Mask hardware and D-Bus activation, listeners, and the vendor socket/mount
# links from systemd-container. Keep the command-line tools available.
systemctl --root=/ mask babeld.service earlyoom.service irqbalance.service \
    iperf3.service lldpd.service timemaster.service upower.service vnstat.service \
    bolt.service iio-sensor-proxy.service \
    systemd-journal-gatewayd.socket systemd-journal-gatewayd.service \
    systemd-journal-remote.socket systemd-journal-remote.service systemd-journal-upload.service \
    systemd-importd.socket systemd-importd.service systemd-machined.service \
    systemd-portabled.service systemd-mountfsd.socket systemd-nsresourced.socket \
    var-lib-machines.mount

for tool in clinfo gpioinfo tcpdump; do
    command -v "$tool"
done
