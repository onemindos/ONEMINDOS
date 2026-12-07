<!-- SPDX-License-Identifier: Apache-2.0 -->
# How the OneMind CI on DigitalOcean droplets works (the mechanism)

Written 2026-12-07 for Zeus. Part 1 of the CI pattern set. Ties to the landing standard ("build in parallel, land in trains") and to the question of how big a local machine must be to repeat this. Compute sizing is covered in the other parts; this file is the mechanism only.

## The answer first
When a big test run starts, we rent dozens of small cloud computers for a few hours, turn each one into a GitHub test worker, let them chew through the queue, then delete them so billing stops. Everything is three shell scripts on the Mac (`ci-on.sh` to add, `ci-trim.sh` to remove idle ones, `ci-off.sh` to remove all) plus one setup script that runs on each new machine (`cloud-init.sh`) and one that registers it (`make-standalone.sh`). A repo setting (`KVM_RUNNER=on`) and a label (`onemind-kvm`) make the heavy jobs choose these workers instead of GitHub's own. The peak we reached was about 60 to 75 workers at once (UNVERIFIED exact peak; the log says "60 runners" and names up to om-ci-75). A full train (one big combined test run) takes about 1.5 hours.

## Plain-words dictionary
| Term | Meaning |
|---|---|
| Runner | A machine that picks up one CI job at a time from GitHub and runs it. |
| Droplet | DigitalOcean's word for a rented cloud computer (virtual machine). Billed by the hour. |
| KVM | The Linux feature that lets a machine run other virtual machines at near-native speed. Our boot tests start real OS images inside QEMU, which needs KVM (`/dev/kvm`). |
| QEMU | The program that boots a pretend computer from our OS image. |
| Matrix | One workflow written once and expanded into many parallel jobs (one per board, per test group). |
| Leg | One job of a matrix, for example "battery, x86, tests". Each leg occupies one runner. |
| Smoke / battery | Smoke = short boot checks (~25 min). Battery = long boot test series (~75 min per leg). |
| Train | Many pull requests combined into one branch so they get one full CI run and one merge. |
| Standing runner | Stays registered and takes many jobs, wiped after each. Opposite: ephemeral, takes exactly one job. |
| Cloud-init | A script a cloud machine runs on first boot, before anyone logs in. |

## Diagram
```
 Mac (the "coordinator")                         DigitalOcean (region nyc3)
 ┌────────────────────────────┐   doctl create   ┌──────────────────────────┐
 │ ci-on.sh [count] START=n   │ ───────────────▶ │ om-ci-NN  (tag            │
 │ ci-trim.sh / ci-off.sh     │                  │ onemind-ci-runner,        │
 │ make-standalone.sh         │ ◀─ ssh (key) ──▶ │ firewall: ssh from home)  │
 └──────┬─────────────────────┘                  │ cloud-init: Docker, KVM,  │
        │ gh api: registration token             │ runner binary, guard hook │
        ▼                                        └────────────┬─────────────┘
 ┌────────────────────────────┐   long-poll for jobs          │ systemd service
 │ GitHub org "onemindos"     │ ◀─────────────────────────────┘ onemind-runner
 │ runner group onemind-local │
 │ labels: self-hosted,       │   workflow `runs-on` picks a pool:
 │  onemind-kvm, -local, -mq  │   merge_group  -> onemind-mq  (if MQ_RUNNER=on)
 │ repo vars: KVM_RUNNER=on   │   push/PR/etc. -> onemind-kvm (if KVM_RUNNER=on, not a fork)
 └────────────────────────────┘   otherwise    -> GitHub-hosted ubuntu-24.04
 Other pools: R530 lab server (6 runner VMs, label onemind-r530; and a CI-14 job-VM kit),
              Mac Lima VMs (label onemind-local / onemind-gate, switches LOCAL_RUNNER / LOCAL_GATE).
```

## Prerequisites to repeat it from zero
No secret values are written here; only what is needed and why.

| Need | Detail |
|---|---|
| GitHub organization | `onemindos`, repo `ONEMINDOS` (public). Runner group `onemind-local`: visibility "selected", ONEMINDOS only, public repos allowed. Outside-collaborator fork PRs set to "Require approval for all outside collaborators". |
| GitHub login on the Mac | `gh auth login` as an org owner with scope `admin:org` (to create and delete org runners and mint registration tokens), plus `repo` and `workflow`. A fine-grained token with "Self-hosted runners: read and write" (org) and "Variables: read and write" (repo) also works; that is what the R530 kit uses. |
| Repo variables | `KVM_RUNNER=on` (send heavy jobs to the pool), `MQ_RUNNER=on` (merge-queue jobs), `LOCAL_RUNNER` / `LOCAL_GATE` (Mac pools, currently off). `DO_RUNNER` is referenced by a few jobs but is not set today. |
| DigitalOcean account | API token for `doctl` (`doctl auth init`), an SSH key uploaded to the account (its numeric id is stored in a file called `keyid`; value not recorded here), droplet limit raised high enough for the peak (we reached 60+; the default limit is far lower, ask support. UNVERIFIED what limit we were granted). |
| Firewall | A cloud firewall named `onemind-ci-runner`, attached by tag `onemind-ci-runner`: inbound SSH only from the home address, outbound open. It is free and is kept between runs (`ci-off.sh` keeps it; `down.sh` deletes it). |
| Mac tools | `doctl`, `gh`, `jq`, `ssh`, bash. An SSH private key `<SSH_KEY>` whose public half is the DO key above. |
| Pinned downloads | GitHub Actions runner `2.338.2` and gitleaks `8.30.1`, each checked against a SHA-256 baked into `cloud-init.sh`. |
| Workflow changes | Heavy jobs use a `runs-on:` expression (see "Routing"). Needed once; already in the repo. |

## Lifecycle of one CI droplet

### 1. Create (`ci-on.sh [count]`, env `START=<first number>`)
Defaults: count 40, START 1. Names are `om-ci-01` ... `om-ci-NN`. One `doctl` call creates all of them at once:
```
doctl compute droplet create om-ci-01 om-ci-02 ... \
  --region nyc3 --size s-4vcpu-8gb --image ubuntu-24-04-x64 \
  --ssh-keys <SSH_KEY_ID> --tag-names onemind-ci-runner \
  --user-data-file cloud-init.sh --wait --format Name,PublicIPv4 --no-header
```
| Choice | Value | Why |
|---|---|---|
| Size | `s-4vcpu-8gb` (4 vCPU, 8 GB RAM, 160 GB disk; confirmed live with `doctl`) | The same shape as GitHub's own Linux runner, big enough for one QEMU guest plus a build. |
| Image | Ubuntu 24.04 x64 | Matches `ubuntu-24.04`, the workflows' fallback runner. |
| Region | `nyc3` | One region keeps the firewall and speed simple. |
| Tag | `onemind-ci-runner` | Attaches the firewall; `ci-off.sh` deletes by this tag. Not every older droplet carried the tag (see problems). |

KVM needs no special flag: the standard DigitalOcean droplets expose `/dev/kvm` (nested virtualization is on), which cloud-init only has to open up for the `runner` user. The 2026-11-21 note says this was verified ("droplets expose /dev/kvm").

### 2. First boot (`cloud-init.sh`, runs on the droplet as root)
1. Installs packages: ca-certificates, curl, git, jq, make, build-essential, python3 (+yaml, venv), shellcheck, unzip, xz, zstd, sudo, `docker.io`, `docker-buildx`, `docker-compose-v2`; starts Docker.
2. Creates user `runner` (in group `docker`, passwordless sudo, because jobs install packages).
3. Downloads gitleaks and the Actions runner, verifying each SHA-256 (a mismatch aborts the boot), unpacks the runner to `<RUNNER_HOME>/actions-runner`.
4. Writes the fork-PR guard hook `onemind-ci-job-started.sh` and points `ACTIONS_RUNNER_HOOK_JOB_STARTED` at it (see Safety). Writes `onemind-ci-run-one`, a one-job launcher used by the older per-job dispatcher.
5. Turns off the nightly apt timers (no package changes under a running job), enables `ufw` (deny inbound except SSH).
6. KVM: adds `runner` to group `kvm`, a udev rule `KERNEL=="kvm", MODE="0666"`, and `chmod 666 /dev/kvm`.
7. Adds a startup line that deletes empty files in `/usr/local/bin` (a failed download once left a zero-byte tool that broke the next job).
8. Writes `/var/lib/cloud/instance/boot-finished` (cloud-init does this itself); `ci-on.sh` waits for it.
Caches: there is no shared or pre-warmed cache. Every job downloads what it needs (Go modules, npm, apt, base-map data) and the wipe hook removes the caches afterwards. That is why network download flakes show up (see problems). The CI-14 template for the R530 does pre-bake the buildkit image because Docker Hub rate-limits anonymous pulls.

### 3. Wait for the machine, then register (`make-standalone.sh <name> <ip>`)
`ci-on.sh` starts one background subshell per droplet that polls over SSH (up to 60 tries, 15 s apart) for the boot-finished file, then runs `make-standalone.sh`. Registration steps:
```
tok=$(gh api -X POST orgs/onemindos/actions/runners/registration-token --jq .token)  # short-lived, ~1 hour
printf '%s\n' "$tok" | ssh <SSH_KEY> root@<DROPLET_IP> '... cat > /run/om-regtoken ...'   # RAM disk, mode 0600
./config.sh --unattended --replace --url https://github.com/onemindos --token <RUNNER_TOKEN> \
  --name onemind-do-<droplet>-standing --runnergroup onemind-local \
  --labels self-hosted,onemind-local,onemind-mq,onemind-kvm --work _work
rm -f /run/om-regtoken          # token file deleted right after use
```
Then it installs the job-completed wipe hook, appends both hook variables to the runner's `.env`, writes `/etc/systemd/system/onemind-runner.service` (`User=runner`, `ExecStart=.../run.sh`, `Restart=always`, `RestartSec=5`) and runs `systemctl enable --now`. The runner then long-polls GitHub for work; no inbound connection from GitHub is needed.

Labels explained: `self-hosted` (any own machine), `onemind-kvm` (can run QEMU; this is the label the heavy jobs ask for), `onemind-mq` (merge-queue jobs), `onemind-local` (light jobs when the Mac pools are off the droplets also take them). `ci-on.sh` prints the final count of online `onemind-do-*` runners.

### 4. Standing versus ephemeral (history)
| Era | Script | Style | Why it changed |
|---|---|---|---|
| 2026-11-21 | `dispatch.sh`, `dispatch-kvm.sh`, `fleet-up.sh` | Ephemeral: a loop on the Mac asked GitHub for a single-use "JIT" runner config per job, pushed it over SSH, waited for the job, wiped the droplet, repeated. No GitHub credential ever lived on a droplet. | Needed the Mac awake and one Mac loop per droplet (dozens of processes); a Mac sleep stalled the whole pool. |
| 2026-12-02 on | `make-standalone.sh`, `ci-on.sh` | Standing: registered once with a registration token, systemd keeps it alive, wipe hook cleans after every job. | No Mac loops; survives the Mac going to sleep. Trade-off: the droplet holds a runner credential (a one-time config, no token file stays) and one job's leftovers are cleaned by a hook, not by a fresh machine. |
A "second runner" per droplet (`runner2-remote.sh`, `fleet/provision-runner2.sh`, 2026-11-22) squeezed two jobs onto one droplet using a private network namespace, private `/tmp` and a wrapper for `apt-get`. It is not used by `ci-on.sh`; one job per droplet is the current pattern. `shared-remote.sh` and `fleet/provision-worker.sh` cover droplets that also hosted the build agents' test runs (a separate user `worker`); also not used by `ci-on.sh`.

### 5. Run jobs (routing)
Each workflow job chooses its runner with one expression, repeated across `image.yml`, `battery.yml`, `ci-core.yml` and others. In words:
1. If `MQ_RUNNER=on` and the event is `merge_group`: `[self-hosted, onemind-mq]`.
2. Else if `KVM_RUNNER=on` and the event is push, schedule, manual dispatch, merge group, or a pull request from the same repo (never a fork): `[self-hosted, onemind-kvm]`.
3. Else some jobs try `onemind-do` (variable `DO_RUNNER`, unset today) or `onemind-local` (Mac, `LOCAL_RUNNER`, off today).
4. Otherwise GitHub-hosted `ubuntu-24.04`.
Switching `KVM_RUNNER` to `off` returns every job to GitHub's free hosted runners (slower, 20 at a time on the Free plan). Light, arm64-safe jobs were designed for the Mac pools; KVM, Docker and x86 jobs only run on droplets, the R530 CI-14 kit, or GitHub. Draft PRs only run four cheap checks, so droplets are used by ready PRs and trains.

### 6. After every job (wipe hook, `onemind-ci-job-done.sh`)
Kills leftover processes of user `runner`, deletes `_work`, `~/.cache`, `~/.npm`, `~/go`, `/tmp/*`, removes all Docker containers and runs `docker system prune -af --volumes`, deletes empty files in `/usr/local/bin`, re-opens `/dev/kvm`. The hook runs as root through a sudo wrapper. It cannot wipe system packages or the kernel, so a job that changes those can affect the next (accepted risk).

### 7. Trim (`ci-trim.sh [keep_idle]`, default 4)
1. Counts queued runs (`gh run list --status queued`) and lists runners named `onemind-do-om-ci-*` that are `online` and not `busy`.
2. If idle count is at or under `keep_idle`, stops.
3. For each extra idle runner (skipping the first `keep_idle`): first unregisters it with `gh api -X DELETE orgs/onemindos/actions/runners/<id>`. GitHub refuses (HTTP 422) for a runner that just took a job, so a busy machine is never touched ("skip: runner took a job"). Only then does it run `doctl compute droplet delete <name> --force`.
4. Only names `om-ci-<digits>` are candidates. Prints the remaining droplet count.
Note: it prints the number of queued runs but does not use it to decide. The founder rule of 2026-12-05 was "use what you need but don't have it sitting"; the operating lesson (2026-12-05) was to keep headroom when a fresh PR is about to start CI. `scale-to.sh N` is the older, stricter version (shrinks to exactly N, highest numbers first, checks the droplet exists before unregistering).

### 8. Off (`ci-off.sh`), verify zero
1. `touch STOP` and kill any old dispatch loops.
2. Saves the fleet's names in `last-fleet.txt` (so `ci-on.sh` can bring the same count back).
3. `doctl compute droplet delete --tag-name onemind-ci-runner --force` (every droplet with the tag at once).
4. Deletes every GitHub runner record whose name starts with `onemind-do-`.
5. Prints the count of droplets with the tag and the names of every other droplet (those are kept: the TAK demo and content servers).
Verify zero (done by hand by the coordinator, per the finish goal): `doctl compute droplet list --tag-name onemind-ci-runner` is empty, AND `gh api orgs/onemindos/actions/runners` shows no `onemind-do-*` records. Also check droplets that lost the tag (below) with `doctl compute droplet list` and a name filter `om-ci-`. `down.sh` is the heavier version that also deletes the firewall. `deadman.sh <epoch>` is a safety timer: at the deadline it runs `ci-off.sh` unless a file `CANCEL-DEADMAN` exists (written after the founder said "make sure to remove droplets when done").

### 9. Adding more later (`ci-add.sh <target>`, `START=n ci-on.sh k`)
`ci-on.sh` assumes an empty fleet and would create duplicate names; to grow a live fleet use `START=<next free number> ci-on.sh <k>` or `ci-add.sh <target>` (fills the missing numbers). The coordinator rules (ALPHA-LOOP): add droplets if jobs wait over 10 minutes; trim when the queue is empty; off when nothing is pending for 15 minutes.

## Other pools
| Pool | What it is | Labels | Can run KVM jobs? |
|---|---|---|---|
| DigitalOcean droplets | Above. 4 vCPU / 8 GB each, created on demand. | self-hosted, onemind-local, onemind-mq, onemind-kvm | Yes. This is the pool that carries image, smoke and battery. |
| R530 runner VMs | Dell R530 (2 x Xeon E5-2620 v4 = 16 cores / 32 threads, 80 GB RAM, Proxmox VE 9). Six standing runner VMs named `om-r530-01..06` appear in GitHub. Prepared with `deploy/ci/setup-r530-runner.sh` (runner group `r530-main` restricted to the image and battery workflows). | self-hosted, onemind-r530 | The coordinator notes say "R530 runner VMs can't run kvm" as registered, so they sit idle when jobs ask for `onemind-kvm` (lost time on 2026-12-05). |
| R530 CI-14 kit | `scripts/ci-runner-kvm`: a service on the Proxmox host that clones a template VM per job (ephemeral, JIT config over the guest agent, isolated network, fork-PR hook). Verified 2026-11-20: first real battery job passed in about 25 min. Memory: the host OOM-killed a 40 GB build VM on 2026-11-21 when assigned memory exceeded physical. | self-hosted, onemind-kvm (+ onemind-local, onemind-mq since 2026-11-21) | Yes, nested KVM on the host. Not running now (the live list shows no `onemind-kvm-*` runners). |
| Mac Lima VMs | `scripts/ci-runner`: arm64 Debian VMs for light jobs (3 workers, up to 8 gate VMs). | onemind-local, onemind-gate | No (arm64, no x86 KVM). Off now (`LOCAL_RUNNER=off`, `LOCAL_GATE=off`). |
| GitHub-hosted | `ubuntu-24.04`, free tier 20 concurrent jobs for the org. | n/a | Yes, but capacity-limited; also the fallback when a switch is off. |
Live snapshot taken for this note (read-only, 2026-12-07): 14 droplets named om-ci-NN, plus the two non-CI droplets; 12 of 14 registered droplet runners online and busy, 1 offline, 6 R530 runner VMs online and idle, 1 unrelated offline runner. All droplets report 4 vCPU / 8 GB / 160 GB in nyc3.

## Script table
| Script (in the ledger folder `do-runners`) | What it does | Inputs | Safety notes |
|---|---|---|---|
| `ci-on.sh` | Create droplets, wait for boot, register each as a standing runner. | `count` (default 40), env `START` | Removes `STOP`/`EXPIRED` flags. Do not use on a live fleet (duplicate names). Needs `keyid`, SSH key, `gh`, `doctl`. |
| `ci-add.sh` | Grow to a target without touching existing droplets. | target count | Does not clear stale SSH host keys (see problem 1). |
| `ci-trim.sh` | Delete idle droplets, keep N idle. | `keep_idle` (default 4) | Unregisters first; busy runners refuse; only `om-ci-<n>`. Does not look at the queue. |
| `scale-to.sh` | Shrink to exactly N, idle only, highest numbers first. | N | Fixed 2026-12-03: finds droplets by name, checks existence before unregistering. |
| `ci-off.sh` | Delete all tagged droplets and all `onemind-do-*` runners. | none | Deletes by tag only; keeps firewall and non-CI droplets. Droplets without the tag survive. |
| `down.sh` | Old teardown that also deletes the firewall. | none | The firewall must be recreated before the next `ci-on.sh`. |
| `deadman.sh` | Run `ci-off.sh` at a deadline. | deadline epoch seconds | Cancel with the file `CANCEL-DEADMAN`. |
| `cloud-init.sh` | First-boot setup of a droplet. | passed as `--user-data-file` | Pinned versions and SHA-256 checks; no GitHub token inside. |
| `make-standalone.sh` | Register one droplet as a standing runner with hooks and a systemd unit. | name, IP | Registration token goes over SSH stdin to a RAM file, deleted after use; log per droplet. |
| `convert-all.sh` | Re-register every droplet whose runner is not online, 6 at a time. | none | Repair tool after offline runners. |
| `relabel-kvm.sh` | Move an old per-job loop droplet to the KVM label when idle. | droplet names | Waits up to 40 min for idle. Old pattern. |
| `fleet-up.sh`, `dispatch.sh`, `dispatch-kvm.sh` | Old ephemeral pattern: one Mac loop per droplet hands out single-use JIT runner configs. | count / name, IP | Superseded by `ci-on.sh`; `STOP` file stops loops; max 72 h guard. |
| `dispatch2.sh`, `runner2-remote.sh`, `fleet/provision-runner2.sh` | Second concurrent runner per droplet in a sandbox. | name, IP | Not part of the current pattern. |
| `dispatch-shared.sh`, `shared-remote.sh`, `fleet/provision-worker.sh` | Droplets shared with agent test runs. | name, IP | Not part of the current pattern. |
| `fleet-ssh.sh`, `droplets.txt`, `known_hosts`, `keyid` | Helpers and state files (never copy these into a public place: they hold addresses and key ids). | | Private. |

## Safety design (why a public repo can use own machines)
- Fork guard: the job-started hook refuses any job whose repository is not `onemindos/ONEMINDOS`, whose event is not in the allow-list (push, schedule, workflow_dispatch, merge_group, pull_request), or whose pull request head is another repository. Workflows add the same check in `runs-on`.
- No long-lived secret on a droplet; registration token is short-lived and deleted.
- Firewall: SSH from the home address only.
- Wipe after every job; machine deleted after the train.
- Cost control: ci-trim, deadman timer, and the rule "off when nothing is pending 15 min".

## Known problems and fixes
| # | Problem (date) | Symptom | Fix |
|---|---|---|---|
| 1 | Reused DigitalOcean IP addresses with stale SSH host keys (found 2026-12-07 4:35 AM) | 8 of 43 droplets never became runners ("Host key verification failed"); KVM jobs queued while we paid for idle droplets for about 3 hours | Deleted the 8 and replaced them; `ci-on.sh` now runs `ssh-keygen -R <ip>` before registration. Remaining gap: that line runs after the wait loop and `ci-add.sh` lacks it, so remove stale keys before the loop in both. |
| 2 | Runners offline or not registered | Droplet exists, no runner; one offline record still on the list today | `convert-all.sh` re-registers; `systemd Restart=always` handles crashes; check `standalone-<name>.log`. |
| 3 | Queue starvation | 20 of 20 busy and 12 runs queued (2026-12-05 1:25 PM); more than 10 minutes queued | Cancel low-priority runs first (main pushes, nightly, apps, drafts, stale branches), then add droplets (`START=<n> ci-on.sh <k>`). Rule: act at 10 minutes queued, not at 30. |
| 4 | Idle runners with the wrong label | Idle R530 runners while KVM jobs queued (2026-12-05) | Droplets are the only reliable KVM pool; keep headroom when trimming before a new PR starts CI. |
| 5 | Trimmed too far | A fresh PR's jobs waited 15 min (2026-12-05 6:28 PM) | Add om-ci-61..75; lesson recorded: keep headroom before a push. |
| 6 | Droplets missing the tag | `scale-to.sh` unregistered 16 runners but did not delete their droplets (2026-12-03) | Droplets are now found by exact name; `ci-off.sh` still deletes by tag, so confirm with a name filter. |
| 7 | Download flakes | Go module proxy and base-map downloads fail with `INTERNAL_ERROR`; ClamAV signature download refused from droplet addresses (rate limit) | `gh run rerun --failed` once; if it repeats it is not a flake. ClamAV: moved to a fresh scan record made on GitHub-hosted runners. No shared package cache exists yet: a candidate improvement. |
| 8 | Empty tool files after a failed download | Next job fails on a zero-byte binary in `/usr/local/bin` | Startup and wipe hooks delete empty files there. |
| 9 | Test flakes that look like infrastructure | Timing tests (mobile, NATS), screenshot diffs, boot console capture cut-off | Rerun failed jobs once; flakes are rerun, never re-pushed (landing standard). |
| 10 | Host out of memory on the R530 | OOM kill of a 40 GB VM when VM memory was over-assigned | Keep total assigned memory under physical (80 GB; 96 of 78 GB was flagged on 2026-12-05). |
| 11 | Pushing mid-run wastes runners | A push restarts the whole train run and holds ~20 droplets | Batch fixes into one push; cancel builder PR runs; train is not a debugger (single-leg proofs first). |

## Gaps to know
- No automatic scaling: a human or the 10-minute coordinator tick runs the scripts.
- Exact peak concurrent count, per-droplet hours and total cost for the alpha run: UNVERIFIED here (see the sizing part of this set).
- The DigitalOcean droplet limit we hold: UNVERIFIED.
