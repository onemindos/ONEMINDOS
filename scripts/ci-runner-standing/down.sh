#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# down.sh [--destroy] [--destroy-template]: deregister this pool's runners (onemind-<NAME_PREFIX>-*) from GitHub
# and shut down its VMs. Disks are KEPT: up.sh starts them again and re-registers. --destroy deletes the runner
# VMs; with --destroy-template it also removes the template and the pool. Only VMIDs TEMPLATE_ID+1..+99 in POOL
# are touched, never any other VM on the host.
set -euo pipefail
D=$(cd "$(dirname "$0")" && pwd); DESTROY=0; TPL=0
. "$D/runner.env"
for a in "$@"; do case $a in --destroy) DESTROY=1;; --destroy-template) TPL=1;; *) echo "unknown: $a"; exit 2;; esac; done
H(){ ssh -o BatchMode=yes "$PVE_SSH" "$@"; }
for id in $(gh api "orgs/$GH_ORG/actions/runners?per_page=100" --paginate \
    -q ".runners[]|select(.name|startswith(\"onemind-$NAME_PREFIX-\"))|.id"); do
  gh api -X DELETE "orgs/$GH_ORG/actions/runners/$id" && echo "deregistered runner $id"
done
for id in $(H "pvesh get /pools/$POOL --output-format json" | jq -r '.members[]|select(.type=="qemu")|.vmid' | sort -n); do
  [ "$id" -gt "$TEMPLATE_ID" ] && [ "$id" -lt $((TEMPLATE_ID + 100)) ] || continue
  H "qm status $id | grep -q running && qm shutdown $id --timeout 120 --forceStop 1; qm status $id"
  if [ $DESTROY = 1 ]; then H "qm destroy $id --purge 1 --destroy-unreferenced-disks 1" && echo "destroyed $id"; fi
done
if [ $TPL = 1 ] && [ $DESTROY = 1 ]; then
  H "qm destroy $TEMPLATE_ID --purge 1; pvesh delete /pools/$POOL" && echo "template $TEMPLATE_ID and pool $POOL removed"
fi
