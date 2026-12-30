#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# register.sh <name> <ip>: register one provisioned VM as a standing runner (systemd onemind-runner.service),
# named onemind-<name>-standing, in RUNNER_GROUP with LABELS. Runs on the operator's machine with `gh` logged in
# as an org admin. The short-lived registration token goes over SSH on stdin into a root-only file, is never
# echoed and is deleted after use; nothing long-lived is stored on the runner.
set -euo pipefail
name=$1; ip=$2; D=$(cd "$(dirname "$0")" && pwd)
. "$D/runner.env"
SI(){ ssh -i "${SSH_KEY/#\~/$HOME}" -o BatchMode=yes -o StrictHostKeyChecking=accept-new \
  -o UserKnownHostsFile="$D/known_hosts" -o ConnectTimeout=15 "root@$ip" "$@"; }
tok=$(gh api -X POST "orgs/$GH_ORG/actions/runners/registration-token" --jq .token)
SI "echo 'preserve_hostname: true' > /etc/cloud/cloud.cfg.d/99-onemind-hostname.cfg; hostnamectl set-hostname $name
grep -q ' $name\$' /etc/hosts || echo '127.0.1.1 $name' >> /etc/hosts" </dev/null
printf '%s\n' "$tok" | SI "umask 077; cat > /run/om-regtoken; chown runner /run/om-regtoken
systemctl stop onemind-runner.service 2>/dev/null || true
RH=\$(getent passwd runner | cut -d: -f6); cd \"\$RH/actions-runner\"
sudo -u runner ./config.sh remove --token \"\$(cat /run/om-regtoken)\" >/dev/null 2>&1 || true
sudo -u runner ./config.sh --unattended --replace --url https://github.com/$GH_ORG --token \"\$(cat /run/om-regtoken)\" \
  --name onemind-$name-standing --runnergroup $RUNNER_GROUP --labels $LABELS --work _work >/dev/null; rc=\$?
rm -f /run/om-regtoken; [ \$rc = 0 ] || { echo 'config.sh failed'; exit 1; }
printf 'ACTIONS_RUNNER_HOOK_JOB_STARTED=/usr/local/bin/onemind-ci-job-started.sh\nACTIONS_RUNNER_HOOK_JOB_COMPLETED=/usr/local/bin/onemind-ci-job-done-wrap.sh\nONEMIND_CI_REPO=$GH_REPO\n' > .env
chown runner:runner .env
cat > /etc/systemd/system/onemind-runner.service <<U
[Unit]
Description=OneMind standing CI runner
After=network-online.target docker.service
[Service]
User=runner
WorkingDirectory=\$RH/actions-runner
ExecStart=\$RH/actions-runner/run.sh
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
U
systemctl daemon-reload && systemctl enable --now onemind-runner.service && sleep 3
echo '$name:' \$(systemctl is-active onemind-runner.service)"
