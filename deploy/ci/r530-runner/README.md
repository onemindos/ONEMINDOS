<!-- SPDX-License-Identifier: Apache-2.0 -->
# Rebuild a standing R530 CI runner

This runbook covers the Ubuntu guest that runs OneMind's x86 CI jobs with nested KVM. OneMind OS images still use their own Debian base. Follow the R530 access rules and get owner approval for a new clone and its first boot. The commands below describe that future setup. The inventory was gathered read-only from VM 621 and GitHub on 2026-12-09. [R530 CI decision](https://github.com/onemindos/ONEMINDOS/issues/1953)

## Observed runner

| Component | VM 621 observation |
| --- | --- |
| Guest | Ubuntu 24.04.5 LTS, amd64, kernel 6.8.0-147-generic, QEMU guest agent |
| VM | `om-r530-01`, q35, host CPU, four vCPUs, 8 GiB RAM, a 120 GiB `tank-vm` SCSI disk with discard, SSD emulation and an I/O thread, plus a cloud-init drive |
| Guest disk | ext4 root and `/boot`, FAT EFI partition, Docker under `/var/lib/docker` on root |
| Docker | Ubuntu `docker.io` 29.1.3, Buildx 0.30.1, containerd 2.2.1, Compose 2.40.3, overlayfs and cgroups v2 |
| Buildx | Default builder, Docker driver, BuildKit v0.26.2. The Docker cache reported 0 bytes at inspection time. |
| Account | `runner`, member of `docker` and `kvm`. `/dev/kvm` is a character device owned by `root:kvm`. Guest sudo is passwordless for `runner`. Docker access also gives the runner guest-root authority. |
| Service | `onemind-runner.service`, enabled and active. Runs `/home/runner/actions-runner/run.sh` as `runner` with a five-second restart delay. The runner environment names job-started and job-completed hooks. |
| GitHub | Actions runner 2.338.2, registration `onemind-r530-om-r530-01-standing` in the `onemind-local` group, online at inspection time. Custom labels `onemind-r530`, `onemind-kvm`, and `onemind-mq`. |
| ZFS | The runner's boot zvol has a local `sync=disabled` override. |

The R530 change log records nested KVM and the four-vCPU, 8 GiB CI profile on December 7, and the December 9 disk override after `dpkg` stalled waiting on HDD sync writes. It also records slots 620–626 together and separately describes the older single-job template 9100. This runbook uses the designated standing template 620. The source template's contents must be confirmed before cloning.

## Create a fresh clone

1. On Proxmox, verify that 620 is the unregistered standing-runner template, that the destination ID and `om-r530-…` name are unused, and that the pool is `ai-lab`. Check that the template will get a fresh cloud-init identity, hostname and SSH host keys. Leave the template and existing runners intact.
2. From the authorized Proxmox shell, set `new_vmid` and `new_name` to the approved unused values. Create a **full** clone on `tank-vm` in `ai-lab`, and keep automatic boot off. Confirm `cpu: host`, four vCPUs, 8 GiB RAM, guest agent enabled and the correct disk before asking the owner to start the clone.

   ```sh
   (
     set -eu
     case "$new_vmid" in ''|*[!0-9]*|400|611|62[0-6]) exit 1 ;; esac
     qm clone 620 "$new_vmid" --name "$new_name" --full 1 --storage tank-vm --pool ai-lab
     qm set "$new_vmid" --cpu host --cores 4 --memory 8192 --agent enabled=1 --onboot 0
     qm config "$new_vmid"
   )
   ```

3. Verify the `scsi0` backing volume in the clone's config. In `zfs list -t volume`, identify the matching `tank/vm/vm-<new_vmid>-disk-<n>` entry and set `dataset` to that exact name. Apply the sync override only to that disposable clone's boot zvol, and log the approved change in the R530 change log.

   ```sh
   (
     set -eu
     case "$new_vmid" in ''|*[!0-9]*|400|611|62[0-6]) exit 1 ;; esac
     case "$dataset" in tank/vm/vm-"$new_vmid"-disk-[0-9]*) ;; *) exit 1 ;; esac
     zfs get -H -o name,property,value,source sync "$dataset"
     zfs set sync=disabled "$dataset"
     zfs get -H -o name,property,value,source sync "$dataset"
   )
   ```

   `sync=disabled` lets ZFS acknowledge synchronous guest writes before they are durable. A host crash or power loss can lose recent writes or damage the runner filesystem. The scope is a rebuildable CI boot disk. Remove this override on that same zvol with `zfs inherit sync "$dataset"` if the owner wants the parent policy back.

## Register the guest

Have the org owner verify that the chosen runner group allows only the intended repository and approved workflows. The live `onemind-local` group uses selected repository access and has workflow restrictions off. Keep hosted routing until the owner confirms an approved group for the replacement and the fork exclusions. The setup installs the existing job-started event guard and the scoped job-completed cleanup hook. [Runner group access](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/manage-access) · [Job hooks](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/run-scripts)

Use a trusted checkout inside the fresh clone. Pass its VM name and the approved runner group to `deploy/ci/r530-runner/setup.sh --plan` to inspect the setup. Then obtain a new organization registration token in the GitHub Actions runner setup page. Read it silently into the guest terminal and preserve only that variable through sudo. GitHub's runner reads the token from its environment during registration. [GitHub registration](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners)

```bash
read -rsp 'Runner registration token: ' RUNNER_REG_TOKEN
printf '\n'
export RUNNER_REG_TOKEN
sudo --preserve-env=RUNNER_REG_TOKEN bash deploy/ci/r530-runner/setup.sh --apply "$new_name" "$runner_group"
unset RUNNER_REG_TOKEN
```

The checked-in runner pin supplies the version and SHA-256 for the GitHub Linux x64 archive. The guest gets Ubuntu packages from its configured archive. A clone with a registration already on disk needs operator inspection to avoid reusing its identity. [Pinned upstream runner release](https://github.com/actions/runner/releases/tag/v2.338.2)

## Readiness and caches

- Run `sudo bash deploy/ci/r530-runner/setup.sh --check` inside the clone. Verify the service is enabled and active, and that the runner account can reach Docker, Buildx and KVM and use passwordless guest sudo.
- Confirm the new registration is online with the three custom labels in GitHub Actions. Check the group's repository and workflow access and confirm the R530 change log entry records the new VM and disk override.
- On an approved R530 test window, dispatch one trusted x86 `image.yml` `battery-boot` leg. Check the job's runner name, the event-guard message and the KVM boot result. A run on another machine proves only the pool. Production signing keeps its existing hosted path.
- The standing guest keeps runner tool/action caches in `/home/runner/actions-runner/_work` and Docker data under `/var/lib/docker`. The job-completed hook clears generated `out/` from its OneMind checkout. The workflow can also use the existing GitHub Actions Buildx cache, or an operator can set `BUILDX_CACHE` for a local build. Check disk space with `df -h / /var/lib/docker`, Docker use with `docker system df`, and builder selection with `docker buildx ls`.
