#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu

# Prevent USBGuard's postinst from copying the build host's USB inventory into
# the image or giving the plugdev group policy access.
install -d -m 0700 /etc/usbguard
install -m 0600 /dev/null /etc/usbguard/rules.conf
printf '%s\n' 'debsecan debsecan/report boolean false' | debconf-set-selections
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

# Keep local auditing and USB monitoring off by default.
systemctl --root=/ disable auditd.service audit-rules.service \
    usbguard.service usbguard-dbus.service
systemctl --root=/ mask auditd.service audit-rules.service \
    usbguard.service usbguard-dbus.service dbus-org.usbguard.service
