#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Runs once inside each runner VM, as root, from the folder up.sh copied over (this kit, runner.env and
# ../ci-runner-kvm/runner.pin). Installs what CI jobs expect on GitHub's ubuntu-24.04 runners, the pinned
# Actions runner and gitleaks, and the three hooks. Registration is a separate step (register.sh). Idempotent.
set -eu
cd "$(dirname "$0")"
. ./runner.pin
. ./runner.env
export DEBIAN_FRONTEND=noninteractive
GITLEAKS_VERSION=8.30.1   # same pin as .github/workflows/hygiene.yml
GITLEAKS_SHA256=551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb

if [ -n "${APT_PROXY:-}" ]; then
  echo "Acquire::http::Proxy \"$APT_PROXY\";" > /etc/apt/apt.conf.d/01onemind-proxy
fi
apt-get update -qq
apt-get install -y -qq --no-install-recommends ca-certificates curl git jq make build-essential python3 \
  python3-yaml python3-venv shellcheck unzip xz-utils zstd sudo docker.io docker-buildx docker-compose-v2 \
  qemu-guest-agent ufw >/dev/null
systemctl enable --now docker qemu-guest-agent >/dev/null 2>&1 || true
# No package changes under a job: the apt timers stay off (bump the pins and re-provision instead).
systemctl disable --now apt-daily.timer apt-daily-upgrade.timer >/dev/null 2>&1 || true

id runner >/dev/null 2>&1 || useradd --create-home --shell /bin/bash runner
usermod -aG docker,kvm runner
# Passwordless sudo, as on GitHub's runners (jobs run `sudo rm`, `sudo udevadm`, image builds). The hooks
# undo what a job leaves behind; see the README for why a standing runner still serves trusted events only.
echo 'runner ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/runner && chmod 0440 /etc/sudoers.d/runner
echo 'KERNEL=="kvm", GROUP="kvm", MODE="0666"' > /etc/udev/rules.d/99-kvm.rules; chmod 666 /dev/kvm 2>/dev/null || true

if ! command -v gitleaks >/dev/null; then
  curl -fsSL -o /tmp/gl.tgz "https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}/gitleaks_${GITLEAKS_VERSION}_linux_x64.tar.gz"
  echo "${GITLEAKS_SHA256}  /tmp/gl.tgz" | sha256sum -c -
  tar -xzf /tmp/gl.tgz -C /usr/local/bin gitleaks && rm -f /tmp/gl.tgz
fi
RH=$(getent passwd runner | cut -d: -f6)
if [ ! -x "$RH/actions-runner/run.sh" ]; then
  curl -fsSL -o /tmp/runner.tgz "https://github.com/actions/runner/releases/download/v${RUNNER_VERSION}/actions-runner-linux-x64-${RUNNER_VERSION}.tar.gz"
  echo "${RUNNER_SHA256}  /tmp/runner.tgz" | sha256sum -c -
  mkdir -p "$RH/actions-runner" && tar -xzf /tmp/runner.tgz -C "$RH/actions-runner" && rm -f /tmp/runner.tgz
  "$RH/actions-runner/bin/installdependencies.sh" >/dev/null
fi
chown -R runner:runner "$RH"
install -m 0755 -o root -g root job-started.sh /usr/local/bin/onemind-ci-job-started.sh
install -m 0755 -o root -g root job-clean.sh /usr/local/bin/onemind-ci-job-clean.sh
install -m 0755 -o root -g root job-done.sh /usr/local/bin/onemind-ci-job-done.sh
printf '#!/bin/sh\nexec /usr/bin/sudo /usr/local/bin/onemind-ci-job-done.sh\n' > /usr/local/bin/onemind-ci-job-done-wrap.sh
chmod 0755 /usr/local/bin/onemind-ci-job-done-wrap.sh

# SSH only from the lab network; nothing else comes in.
ufw default deny incoming >/dev/null
ufw allow from "$LAN_CIDR" to any port 22 proto tcp >/dev/null
ufw --force enable >/dev/null
touch /var/lib/onemind-ci-provisioned
echo "provisioned: runner ${RUNNER_VERSION}, gitleaks ${GITLEAKS_VERSION}, hooks installed"
