<!-- SPDX-License-Identifier: Apache-2.0 -->
# Standing CI runners on a Proxmox host (the R530 pool's blueprint)

**Ties to:** the CI capacity work (CI-14, [`docs/learning/self-hosted-runner.md`](../../docs/learning/self-hosted-runner.md)) and the `onemind-r530` routing that `test/unit/test_kvm_runner_policy.py` checks. This folder is the reusable setup behind the R530 runner pool that has run OneMind's KVM, image and lab jobs since 2026-12-03. Until now that setup lived only on one Mac; the machine's own values (addresses, VM numbers, keys) stay private and are not here.

## What it is, in plain language
A **standing runner** is a VM that stays up and takes one job after another. It is the opposite of [`../ci-runner-kvm/`](../ci-runner-kvm/), where every job gets a fresh clone that is destroyed afterwards. Standing runners start jobs at once (no clone, no boot) and keep warm caches, at the price of a disk that outlives each job. So each job is wrapped in three hooks:

| Hook | When | What |
|---|---|---|
| `job-started.sh` | before every job | Fails closed: only `ONEMIND_CI_REPO`, only push, schedule, workflow_dispatch, merge_group and same-repository pull requests. A fork PR is refused even if its workflow names this runner's labels. Then runs `job-clean.sh`. |
| `job-clean.sh` | before every job (root) | Kills what a cancelled job left running (QEMU, image builds), unmounts stale mounts, removes root-owned leftovers and containers. |
| `job-done.sh` | after every job (root) | Wipes the work tree, caches, `/tmp` and all Docker state. |

Plus, on the host: `hook.sh` makes each runner the OOM killer's first choice, so a runner dies before any other VM on the host when memory runs out; and `user-data.yaml.in` gives each runner a 4 GB swap file, so a job's 8 GiB nested guest fits in an 8 GB VM.

**Trusted events only.** A standing runner has passwordless sudo, like GitHub's own runners, and keeps its disk. The hooks remove what a job leaves, but a malicious job could still try to persist. That is why the guard refuses fork PRs and other repositories on the machine itself, and why the workflows' `runs-on` routing keeps fork PRs on GitHub-hosted runners. Runners hold no long-lived secret: registration uses a short-lived token that is deleted after use.

## Files
| File | Runs on | Does |
|---|---|---|
| `runner.env.example` | your machine | every setting; copy to `runner.env` (ignored by git) |
| `up.sh [N]` | your machine | pool, snippets, template, N full clones, provisions and registers them (idempotent) |
| `provision.sh` | each runner (root) | packages, pinned runner (`../ci-runner-kvm/runner.pin`) and gitleaks, the hooks, firewall (SSH only from `LAN_CIDR`), optional `APT_PROXY` |
| `register.sh <name> <ip>` | your machine | registers one VM as `onemind-<name>-standing` with a systemd unit; also re-registers after a token or host change |
| `down.sh [--destroy] [--destroy-template]` | your machine | deregisters and shuts down this pool's runners; deletes only with the flags |
| `hook.sh`, `user-data.yaml.in` | Proxmox host | the hookscript and cloud-init snippet `up.sh` uploads |

## Set up a new host
1. Proxmox VE with KVM, a storage for VM disks and one with "Snippets" content. Download the Ubuntu 24.04 cloud image and its `SHA256SUMS` into the folder `IMG` names, and check the `SHA256SUMS` signature with Canonical's key.
2. `ssh-keygen -t ed25519 -f ~/.ssh/onemind_ci_runner` (no passphrase prompt in scripts: use ssh-agent if you set one).
3. `cp runner.env.example runner.env` and fill it in. `LAN_CIDR` must be your lab network: it is the only one allowed to SSH in.
4. `gh auth login` as an org admin of `GH_ORG`, then `./up.sh 2`.
5. Open a runner to shared jobs only after it has passed three jobs in a row:
   `gh api -X POST orgs/<org>/actions/runners/<id>/labels -f 'labels[]=onemind-local' -f 'labels[]=onemind-mq' -f 'labels[]=onemind-kvm'`.
   Close it again with `gh api -X DELETE orgs/<org>/actions/runners/<id>/labels/<label>`.

Check the pool: `gh api "orgs/<org>/actions/runners?per_page=100" --jq '.runners[]|select(.name|test("standing"))|"\(.name) \(.status) busy=\(.busy)"'`.

## Differences from the R530's live copy (2026-12-19)
- The live guard has the repository written into the script; here it comes from `ONEMIND_CI_REPO` in the runner's `.env` (set by `register.sh`) and the guard refuses every job when it is missing.
- On the R530, `job-clean.sh` was added to running runners by hand on 2026-12-10; here `provision.sh` installs it and `job-started.sh` calls it. One live runner that was off that day still lacks it; the private ops notes track that.
- The live provisioning also installed a JIT one-job wrapper copied from the droplet kit that standing runners never use; it is left out.
