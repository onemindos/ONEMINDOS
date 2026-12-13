#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Prepare the dedicated runner VM. Register separately using GitHub's one-time instructions.
set -euo pipefail

runner_dir=/opt/onemind-actions-runner
runner_user=onemind-ci
dry_run=false
full_ci=false
while (($#)); do
    case "$1" in
        --dry-run) dry_run=true; shift ;;
        --full-ci) full_ci=true; shift ;;
        --runner-dir) runner_dir=${2:?missing runner directory}; shift 2 ;;
        --runner-user) runner_user=${2:?missing runner user}; shift 2 ;;
        *) echo "Usage: $0 [--dry-run] [--full-ci] [--runner-dir DIR] [--runner-user USER]" >&2; exit 2 ;;
    esac
done
if [[ "$runner_dir" != /opt/* || "$runner_dir" == *..* || ! "$runner_dir" =~ ^[a-zA-Z0-9_./-]+$ ||
      ! "$runner_user" =~ ^[a-z][a-z0-9_-]*$ || "$runner_user" == root ]]; then
    echo "Use a runner directory under /opt and a dedicated non-root account." >&2
    exit 2
fi
case "$(uname -sm)" in
    "Linux x86_64") ;;
    # The dry run can be inspected in an arm64 Linux test container.
    "Linux aarch64") "$dry_run" || { echo "The runner VM needs Linux x86_64." >&2; exit 2; } ;;
    *) echo "Run this setup on the Linux VM." >&2; exit 2 ;;
esac

script_dir=$(cd -- "$(dirname -- "$0")" && pwd)
hook=/usr/local/libexec/onemind-ci/r530-job-completed.sh
# shellcheck disable=SC1091
. /etc/os-release
case "$ID:$VERSION_ID" in
    debian:13) libicu=libicu76 ;;
    ubuntu:24.04) libicu=libicu74 ;;
    *) echo "The runner setup supports Debian 13 and Ubuntu 24.04." >&2; exit 2 ;;
esac
packages=(ca-certificates curl git jq make python3 rsync xz-utils docker.io docker-buildx "$libicu" libkrb5-3 libssl3t64 zlib1g)
if "$full_ci"; then
    packages+=(sudo)
fi

if "$dry_run"; then
    echo "DRY RUN: check /dev/kvm and runner-user access to KVM and Docker"
    if "$full_ci"; then
        echo "DRY RUN: verify the runner account can elevate without a password or a cached credential"
    fi
    printf 'DRY RUN: apt-get install -y %s\n' "${packages[*]}"
    printf 'DRY RUN: prepare %s with account %s\n' "$runner_dir" "$runner_user"
    printf 'DRY RUN: install workspace cleanup hook at %s\n' "$hook"
    echo "DRY RUN: install or update the existing runner service after manual registration"
    exit 0
fi

[[ $EUID == 0 ]] || { echo "Use sudo on the dedicated runner VM." >&2; exit 1; }
[[ -c /dev/kvm ]] || { echo "This VM does not have /dev/kvm. Check nested virtualization." >&2; exit 1; }
[[ "$(realpath -m -- "$runner_dir")" == "$runner_dir" ]] || { echo "Use the real runner directory." >&2; exit 1; }
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y "${packages[@]}"
getent group kvm >/dev/null || { echo "KVM group is missing." >&2; exit 1; }
systemctl enable --now docker.service
id "$runner_user" >/dev/null 2>&1 || useradd --system --create-home --user-group --shell /usr/sbin/nologin "$runner_user"
usermod -aG docker,kvm "$runner_user"
install -d -o "$runner_user" -g "$(id -gn "$runner_user")" -m 0750 "$runner_dir"
runuser -u "$runner_user" -- test -w /dev/kvm || { echo "The runner account cannot use /dev/kvm." >&2; exit 1; }
runuser -u "$runner_user" -- docker buildx version
# Unit, hygiene and the VM labs need guest root for tools and system setup. The owner grants sudo
# separately on isolated slots after restricting the runner group.
if "$full_ci"; then
    if ! sudo_uid=$(runuser -u "$runner_user" -- sudo -k -n -- /usr/bin/id -u) || [[ "$sudo_uid" != 0 ]]; then
        echo "Full CI needs owner-provisioned passwordless sudo for $runner_user in this runner VM." >&2
        exit 1
    fi
fi
install -D -m 0755 "$script_dir/own-r530-output.sh" "${hook%/*}/own-r530-output.sh"
install -D -m 0755 "$script_dir/r530-job-completed.sh" "$hook"

if [[ ! -f "$runner_dir/.runner" ]]; then
    echo "Runner VM prepared. Register the runner and repeat this command to install the service."
    exit 0
fi
if [[ ! -s "$runner_dir/.service" ]]; then
    (cd -- "$runner_dir" && ./svc.sh install "$runner_user")
fi
service=$(<"$runner_dir/.service")
[[ "$service" =~ ^actions\.runner\.[a-zA-Z0-9_.@-]+\.service$ ]] || {
    echo "Unexpected runner service name." >&2; exit 1;
}
drop_dir="/etc/systemd/system/$service.d"
install -d -m 0755 "$drop_dir"
drop="$drop_dir/20-onemind-r530.conf"
new=$(mktemp)
trap 'rm -f -- "$new"' EXIT
cat > "$new" <<SERVICE
[Service]
Environment=ACTIONS_RUNNER_HOOK_JOB_COMPLETED=$hook
Environment=ONEMIND_RUNNER_ROOT=$runner_dir
SERVICE
if ! cmp -s "$new" "$drop"; then
    install -m 0644 "$new" "$drop"
    systemctl daemon-reload
    systemctl try-restart "$service"
fi
systemctl enable --now "$service"
systemctl is-active "$service"
