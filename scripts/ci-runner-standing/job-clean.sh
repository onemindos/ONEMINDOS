#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Job-start cleanup on a standing runner, run as root through sudo by job-started.sh after the guard passed.
# A timed-out or cancelled job can leave root processes (QEMU, image builds) running after the job-completed
# wipe, and root-owned files in the workspace that checkout cannot remove (EACCES). A new job is starting, so
# all of that is stale. Touches only this runner VM.
W=$(getent passwd runner | cut -d: -f6)/actions-runner/_work
pkill -9 -f 'qemu-system|swtpm|mmdebstrap|debootstrap|mksquashfs|buildkitd|virtiofsd' 2>/dev/null || true
sleep 1
# stale mounts under the workspace, deepest first
awk -v w="$W" '$2 ~ "^"w {print $2}' /proc/mounts | sort -r | while read -r m; do umount -l "$m" 2>/dev/null || true; done
# anything not owned by the runner user, except the runner's own _temp (it holds this job's event file)
find "$W" -mindepth 1 -path "$W/_temp" -prune -o ! -user runner -print0 2>/dev/null | xargs -0 -r rm -rf 2>/dev/null
docker ps -aq 2>/dev/null | xargs -r docker rm -f >/dev/null 2>&1
chmod 666 /dev/kvm 2>/dev/null
echo "onemind-ci-job-clean: previous job leftovers cleared"
exit 0
