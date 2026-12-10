<!-- SPDX-License-Identifier: Apache-2.0 -->
# R530 runner for the image and QEMU jobs

The Dell R530 runs the x86 image build and QEMU battery in a dedicated Debian 13 or Ubuntu 24.04 VM with nested KVM. GitHub ships ARM jobs and every job to its own runners whenever the switch is off. Trusted events (push, schedule, dispatch, merge group, same-repo pull requests) may use the pool; fork pull requests never do. Production signing stays on the GitHub-hosted path.

The workflow variable is `KVM_RUNNER=on` and the runner label is `onemind-kvm`, the same pool the DigitalOcean droplets and the R530 VMs of `scripts/ci-runner-kvm` join, so no job depends on one machine. Keep the VM separate from the lab hub and from developer worktrees. The runner account has access to Docker and KVM, so code run by the runner can control that VM. Use a fresh runner VM without personal credentials or product signing material.

## Bring up the VM

For a standing R530 runner cloned from VM 620, use the [standing runner runbook](../../deploy/ci/r530-runner/README.md). The steps below cover the manual runner kit.

1. Boot the dedicated x86 Linux VM and confirm it has nested virtualization and `/dev/kvm`. Run `sudo deploy/ci/setup-r530-runner.sh` from the repository to prepare the account, packages and cleanup hook.
2. Create an organization runner group named `r530-main` for only the OneMind OS repository. Set selected workflow access to `onemindos/ONEMINDOS/.github/workflows/image.yml@refs/heads/main` and `onemindos/ONEMINDOS/.github/workflows/battery.yml@refs/heads/main`. The group checks where each job is defined, so it needs both the image and reusable battery workflows. Keep hosted routing if the organization cannot enforce that restriction.
3. Follow GitHub's pinned release download and organization registration instructions. Register as `onemind-ci` in `/opt/onemind-actions-runner` with `--runnergroup r530-main`, label `onemind-kvm` and the default `_work` directory.
4. With the runner idle, run the setup script again to install and enable its systemd service. The post-job hook removes `out/` only from this runner's OneMind checkout. The next checkout cleans other generated files. Docker and its caches stay available to later jobs.
5. After GitHub reports the runner online, set the repo variable and dispatch the image workflow on `main`. Check a job's runner label and its QEMU output. Clear the variable to return future jobs to GitHub-hosted runners.

[GitHub runner setup](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners) · [Runner group access](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/manage-access) · [Job lifecycle hooks](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/run-scripts)
