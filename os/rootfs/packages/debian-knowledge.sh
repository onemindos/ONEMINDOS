#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
apt-get install -y "$@"

# Local scan clients need no network listener.
systemctl --root=/ disable saned.service saned.socket
systemctl --root=/ mask saned.service saned.socket saned@.service
