#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
umask 077
cd /opt/onemind-latitude
operation=${SSH_ORIGINAL_COMMAND:-}
case "$operation" in
  pxe-start) exec ./pxe.sh start ;;
  pxe-stop) exec ./pxe.sh stop ;;
  install) test -r ./nightly-installer.cjs && test -r /etc/onemind-latitude/nightly-build.json ;;
  status|on|off|cycle|pxe-boot|sol|screenshot) ;;
  *) echo 'Unsupported Latitude operation' >&2; exit 64 ;;
esac
node=$(cat /etc/onemind-latitude/mesh-node)
account=$(cat /etc/onemind-latitude/mesh-account)
[[ $node == node//* && $account == user//* ]]
nodejs=/opt/meshcentral/node-v24.24.0-linux-x64/bin/node
mesh=/opt/meshcentral/node_modules/meshcentral/meshcentral.js

# Use the server's local operator utility. The token travels only through a pipe
# into the local browser controller and never through the SSH connection.
exec 3< <(
  timeout 15 runuser -u meshcentral -- "$nodejs" "$mesh" \
    --datapath /var/lib/meshcentral --logintoken "$account" </dev/null 2>/dev/null |
    awk 'length($0)>=60&&length($0)<=250&&/^[a-zA-Z0-9@$=]+$/'
)
exec runuser -u nobody -- "$nodejs" ./meshcentral-latitude.cjs "$operation" "$node"
