#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
here=$(dirname "$0")

# Prevent USBGuard's postinst from copying the build host's USB inventory into
# the image or giving the plugdev group policy access.
install -d -m 0700 /etc/usbguard
install -m 0600 /dev/null /etc/usbguard/rules.conf
printf '%s\n' 'debsecan debsecan/report boolean false' | debconf-set-selections
set -- $(sed 's/#.*//' "$here/debian-m1-2.txt")
# Both plugins depend on the PipeWire daemon. Extend boards that already ship
# it without enabling audio services on the headless boards.
if dpkg-query -W -f='${Status}\n' pipewire 2>/dev/null | grep -Fxq 'install ok installed'; then
    set -- "$@" $(sed 's/#.*//' "$here/debian-m1-2-pipewire.txt")
fi
apt-get install -y "$@"

# Learning policy for a future owner-approved run. Keep authorization on
# existing devices and controllers, and allow new devices via the empty ruleset.
# Use the kernel audit channel so the daemon needs no writable policy or log.
config=/etc/usbguard/usbguard-daemon.conf
sed -i \
    -e 's/^ImplicitPolicyTarget=.*/ImplicitPolicyTarget=allow/' \
    -e 's/^PresentDevicePolicy=.*/PresentDevicePolicy=keep/' \
    -e 's/^AuthorizedDefault=.*/AuthorizedDefault=keep/' \
    -e 's/^IPCAllowedGroups=.*/IPCAllowedGroups=root/' \
    -e 's/^AuditBackend=.*/AuditBackend=LinuxAudit/' "$config"
for setting in ImplicitPolicyTarget=allow PresentDevicePolicy=keep PresentControllerPolicy=keep \
    InsertedDevicePolicy=apply-policy AuthorizedDefault=keep IPCAllowedUsers=root \
    IPCAllowedGroups=root AuditBackend=LinuxAudit; do
    grep -Fxq "$setting" "$config"
done
test ! -s /etc/usbguard/rules.conf

# Keep network scanning, local auditing and USB monitoring off by default.
systemctl --root=/ disable auditd.service audit-rules.service saned.service saned.socket \
    usbguard.service usbguard-dbus.service
update-rc.d alsa-utils disable
systemctl --root=/ mask auditd.service audit-rules.service saned.socket saned.service \
    saned@.service usbguard.service usbguard-dbus.service dbus-org.usbguard.service \
    alsa-utils.service alsa-restore.service alsa-state.service

# The diagnostic commands stay available for explicit use. Avoid Debian's
# unattended sound/disk state changes from the stock udev and resume hooks.
install -d /etc/udev/rules.d
ln -sfn /dev/null /etc/udev/rules.d/90-alsa-restore.rules
ln -sfn /dev/null /etc/udev/rules.d/85-hdparm.rules
rm -f /usr/lib/systemd/system-sleep/hdparm

install -d /usr/lib/onemind
umask 022
python3 -I "$here/debian-security-support-report.py" > /usr/lib/onemind/debian-security-support.json
