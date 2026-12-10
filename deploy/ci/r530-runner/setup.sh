#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Run only inside a newly approved standing runner guest.
set +x
set -euo pipefail
umask 077

here=$(cd -- "$(dirname -- "$0")" && pwd -P)
repo=$(cd -- "$here/../../.." && pwd -P)
# shellcheck source=scripts/ci-runner-kvm/runner.pin
source "$repo/scripts/ci-runner-kvm/runner.pin"
runner_dir=/home/runner/actions-runner
hook_dir=/usr/local/libexec/onemind-ci
service=onemind-runner.service
labels=onemind-r530,onemind-kvm,onemind-mq
packages=(build-essential ca-certificates curl docker-buildx docker-compose-v2 docker.io
          e2fsprogs git jq libicu74 libkrb5-3 libssl3t64 make python3 python3-venv python3-yaml
          qemu-guest-agent rsync shellcheck sudo unzip xz-utils zlib1g zstd)

fail() {
    printf '%s\n' "$*" >&2
    exit 1
}

check_tools() {
    [[ -c /dev/kvm ]] || fail 'Nested KVM is unavailable in this guest.'
    runuser -u runner -- test -r /dev/kvm && runuser -u runner -- test -w /dev/kvm ||
        fail 'The runner account needs read and write access to /dev/kvm.'
    runuser -u runner -- sudo -n true || fail 'Passwordless guest sudo is unavailable.'
    runuser -u runner -- docker info --format 'Docker storage {{.Driver}}, data root {{.DockerRootDir}}'
    runuser -u runner -- docker buildx version
    runuser -u runner -- docker buildx inspect default
}

check_service() {
    check_tools
    [[ -s "$runner_dir/.runner" ]] || fail 'The guest is missing its runner registration.'
    systemctl is-enabled "$service"
    systemctl is-active "$service"
    systemctl is-active qemu-guest-agent.service
    df -h / /var/lib/docker
}

mode=${1:-}
case "$mode" in
    --plan|--apply)
        [[ $# == 3 ]] || fail 'Pass the clone hostname and the approved runner group.'
        vm_name=$2 group=$3
        [[ "$vm_name" =~ ^om-r530-[a-z0-9]+(-[a-z0-9]+)*$ && ${#vm_name} -le 48 ]] ||
            fail 'Use an unused om-r530-* clone hostname.'
        [[ -n "${group// }" && ! "$group" =~ [[:cntrl:]] ]] ||
            fail 'Use a named, approved runner group with repository access restricted to OneMindOS.'
        case "$group" in
            [Dd][Ee][Ff][Aa][Uu][Ll][Tt]) fail 'Use the approved repository-restricted runner group.' ;;
        esac
        runner_name="onemind-r530-$vm_name-standing"
        ;;
    --check) [[ $# == 1 ]] || fail 'Run --check without additional arguments.' ;;
    *) fail 'Usage: setup.sh --plan|--apply CLONE_HOSTNAME RUNNER_GROUP, or setup.sh --check' ;;
esac

if [[ "$mode" == --plan ]]; then
    printf 'Guest package plan: %s\n' "${packages[*]}"
    printf 'Runner %s in group %s\nLabels %s\nActions runner pin %s\n' "$runner_name" "$group" "$labels" "$RUNNER_VERSION"
    exit 0
fi

[[ $EUID == 0 && $(uname -sm) == 'Linux x86_64' ]] || fail 'Run with sudo inside the x86 Ubuntu guest.'
# shellcheck disable=SC1091
source /etc/os-release
[[ "$ID:$VERSION_ID" == ubuntu:24.04 ]] || fail 'The standing runner uses Ubuntu 24.04.'
if [[ "$mode" == --check ]]; then
    check_service
    exit 0
fi

[[ $(hostname -s) == "$vm_name" ]] || fail 'The guest hostname must match the approved clone.'
[[ -c /dev/kvm ]] || fail 'Nested KVM is unavailable in this guest.'
[[ $(realpath -m -- "$runner_dir") == "$runner_dir" ]] || fail 'Use the real guest runner directory.'
for registration in .runner .credentials .credentials_rsaparams; do
    [[ ! -e "$runner_dir/$registration" && ! -L "$runner_dir/$registration" ]] ||
        fail 'The guest has existing runner state. Inspect it before provisioning.'
done
if systemctl is-active --quiet "$service"; then
    fail 'The standing runner service is already active.'
fi
[[ -n ${RUNNER_REG_TOKEN:-} ]] || fail 'Supply RUNNER_REG_TOKEN in the environment for registration.'
unset registration_token
registration_token=$RUNNER_REG_TOKEN
unset RUNNER_REG_TOKEN

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "${packages[@]}"
getent group kvm >/dev/null || fail 'The guest is missing the kvm group.'
id runner >/dev/null 2>&1 || useradd --create-home --user-group --shell /bin/bash runner
[[ $(getent passwd runner | cut -d: -f6) == /home/runner ]] || fail 'The runner account must use /home/runner.'
usermod -aG docker,kvm runner
printf '%s\n' 'runner ALL=(ALL) NOPASSWD:ALL' > "$work/runner-sudo"
chmod 0440 "$work/runner-sudo"
visudo -cf "$work/runner-sudo" >/dev/null
install -m 0440 "$work/runner-sudo" /etc/sudoers.d/runner
systemctl enable --now docker.service qemu-guest-agent.service
check_tools

install -d -m 0750 -o runner -g "$(id -gn runner)" "$runner_dir"
if [[ ! -x "$runner_dir/config.sh" ]]; then
    archive="actions-runner-linux-x64-$RUNNER_VERSION.tar.gz"
    curl -fsSL -o "$work/$archive" "https://github.com/actions/runner/releases/download/v$RUNNER_VERSION/$archive"
    (cd -- "$work" && printf '%s  %s\n' "$RUNNER_SHA256" "$archive" | sha256sum -c -)
    runuser -u runner -- tar -xzf - -C "$runner_dir" < "$work/$archive"
fi
[[ $(runuser -u runner -- "$runner_dir/bin/Runner.Listener" --version) == "$RUNNER_VERSION" ]] ||
    fail 'The trusted template runner version differs from the repository pin.'

install -D -m 0755 "$repo/scripts/ci-runner-kvm/job-started.sh" "$hook_dir/r530-job-started.sh"
install -D -m 0755 "$here/../r530-job-completed.sh" "$hook_dir/r530-job-completed.sh"
install -D -m 0755 "$here/../own-r530-output.sh" "$hook_dir/own-r530-output.sh"
(
    cd -- "$runner_dir"
    ACTIONS_RUNNER_INPUT_TOKEN=$registration_token runuser -u runner -- ./config.sh \
        --unattended --url https://github.com/onemindos --name "$runner_name" \
        --runnergroup "$group" --labels "$labels" --work _work
) > /dev/null 2>&1 || fail 'GitHub registration failed. Inspect the clone and token validity privately before retrying.'
unset registration_token

# GitHub's runner reads .env during startup. Install the same managed hooks as the unit.
printf '%s\n' "ACTIONS_RUNNER_HOOK_JOB_STARTED=$hook_dir/r530-job-started.sh" \
    "ACTIONS_RUNNER_HOOK_JOB_COMPLETED=$hook_dir/r530-job-completed.sh" > "$work/runner-env"
runuser -u runner -- bash -c 'umask 077; cat > "$1"' _ "$runner_dir/.env" < "$work/runner-env"
install -m 0644 "$here/$service" "/etc/systemd/system/$service"
systemctl daemon-reload
systemctl enable --now "$service"
check_service
