#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu

test -f /usr/lib/tuned/profiles/realtime/tuned.conf
test -f /usr/lib/tuned/profiles/onemind-site-realtime/tuned.conf
test -f /usr/lib/systemd/system/tuned.service.d/10-onemind-site.conf
test -x /usr/bin/cyclictest
# TuneD rewrites these even when the service selects the profile at startup.
for name in active_profile post_loaded_profile profile_mode; do
    ln -sfn "/run/tuned/$name" "/etc/tuned/$name"
done
# Debian's TuneD package depends on polkitd. Keep authorization equivalent to the standard image:
# D-Bus activation goes through polkit.service, and TuneD falls back to checking the caller's UID.
systemctl mask polkit.service
systemctl enable tuned.service
