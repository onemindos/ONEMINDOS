#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail

# The hosted image also has third-party package feeds. ClamAV is in Ubuntu's
# archive, so an unrelated feed outage must not block this job's package install.
ubuntu_sources=/etc/apt/sources.list.d/ubuntu.sources
if [[ ! -f "$ubuntu_sources" ]]; then ubuntu_sources=/etc/apt/sources.list; fi
apt_sources=(-o "Dir::Etc::sourcelist=$ubuntu_sources" -o Dir::Etc::sourceparts=- -o Acquire::Retries=3)
sudo apt-get "${apt_sources[@]}" update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get "${apt_sources[@]}" install -y -qq --no-install-recommends clamav clamav-freshclam
sudo systemctl stop clamav-freshclam || true
for attempt in 1 2 3; do
    if sudo freshclam --stdout; then
        clamscan --version
        exit 0
    fi
    if [[ $attempt -lt 3 ]]; then sleep "$((attempt * 20))"; fi
done
printf 'ClamAV signature update failed after three attempts.\n' >&2
exit 1
