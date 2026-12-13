#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
umask 077
cd /opt/onemind-latitude
operation=${SSH_ORIGINAL_COMMAND:-}
allow_off() {
  local setting=/etc/onemind-latitude/allow-power-off
  [[ -r $setting && $(< "$setting") == yes ]]
}
case "$operation" in
  off-policy) if allow_off; then echo enabled; else echo disabled; fi; exit ;;
  off)
    if ! allow_off; then
      echo 'Latitude power-off is disabled. Use reset or an OS reboot.' >&2
      exit 77
    fi ;;
  pxe-start) exec ./pxe.sh start ;;
  pxe-stop) exec ./pxe.sh stop ;;
  manifest)
    exec python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(json.dumps({k:d[k] for k in ("commit","version","iso_sha256")}))' \
      /var/lib/onemind-latitude-pxe/manifest.json ;;
  install|install-probe)
    test -r ./nightly-installer.cjs
    test -r /var/lib/onemind-latitude-pxe/manifest.json
    systemctl is-active --quiet onemind-labgrid-latitude-pxe.service ;;
  status|on|cycle|pxe-boot|sol|screenshot|boot-preflight|boot-check) ;;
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
