#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Job-completed wipe on a standing runner, run as root through sudo by the wrapper that register.sh installs
# (the runner's hook setting must name one file, not "sudo <file>"). Removes the work tree, caches, temp
# files and all Docker state, so the next job starts from a clean runner.
RH=$(getent passwd runner | cut -d: -f6)
pkill -9 -u runner -f "docker|node|python|go " 2>/dev/null || true
rm -rf "$RH"/actions-runner/_work/* "$RH/.cache" "$RH/.npm" "$RH/go" /tmp/* /var/tmp/* 2>/dev/null
docker ps -aq | xargs -r docker rm -f >/dev/null 2>&1; docker system prune -af --volumes >/dev/null 2>&1
find /usr/local/bin -maxdepth 1 -type f -empty -delete 2>/dev/null; chmod 666 /dev/kvm 2>/dev/null
exit 0
