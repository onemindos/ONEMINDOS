#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Proxmox hookscript for the runner VMs. After a runner starts, make its qemu process the OOM killer's first
# choice, so memory pressure on the host kills a runner before any other VM on it (a hub, a build worker).
vmid=$1; phase=$2
if [ "$phase" = post-start ]; then
  pid=$(cat "/var/run/qemu-server/$vmid.pid" 2>/dev/null) && [ -n "$pid" ] && echo 800 > "/proc/$pid/oom_score_adj"
fi
exit 0
