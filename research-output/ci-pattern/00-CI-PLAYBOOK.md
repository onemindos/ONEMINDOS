<!-- SPDX-License-Identifier: Apache-2.0 -->
# The OneMind CI playbook: how to rerun our massive CI, and what hardware it needs at home

Written 2026-12-07 for Zeus. It covers the landing standard ("build in parallel, land in trains, one full CI run per train"), the Lab ring of the live pipeline (docs/leap/PIPELINE.md) and the hardware question behind the R530 lab. This file is the summary. The detail is in the three other files here: [01-how-it-works.md](01-how-it-works.md) explains how the pieces work, [02-what-runs.md](02-what-runs.md) lists which jobs run, and [03-measurements.md](03-measurements.md) has the measured times and costs. Times are New York time (ET). Anything marked **UNVERIFIED** or **estimate** was not measured.

## 1. The answer first: the pattern in 10 lines

1. A full test run for one train ("train" = many pull requests combined into one branch) starts about 24 workflows and runs about 69 jobs.
2. 38 of those jobs need a Linux machine with **KVM** (the Linux feature that runs a whole virtual computer at near full speed). Their main work is booting real OneMind images in QEMU.
3. During a run we rent **droplets** (DigitalOcean virtual machines): 4 vCPU, 8 GB RAM, 160 GB disk, $0.07143 per hour each. Each droplet becomes one **runner** (a machine that takes one CI job at a time from GitHub).
4. The Mac script `ci-on.sh N` creates N droplets. `cloud-init.sh` sets each one up on first boot, and `make-standalone.sh` registers it as a standing runner with the labels `self-hosted, onemind-local, onemind-mq, onemind-kvm`.
5. One repo variable, `KVM_RUNNER=on`, sends the heavy jobs to those runners. Fork PRs never reach them. With the variable off, every job falls back to GitHub's free hosted runners.
6. A hook wipes each runner after every job. A guard hook refuses any job that does not come from our own repo.
7. One full run is about **16.4 droplet-hours** of real work. At most **25 to 32 droplet jobs run at once** (40 to 46 counting GitHub's runners), and the run takes about **106 minutes** (98 to 120).
8. The run is only as fast as its slowest **leg** (one job of a test matrix): the battery "tests" leg, at 98 to 106 minutes. Past about 20 to 30 runners per train, more runners only stop trains from queueing behind each other.
9. `ci-trim.sh` deletes idle droplets and `ci-off.sh` deletes all of them. Afterwards we check that zero droplets are left. Cost per full run: **$1.17** if every droplet were busy every second, **about $2.61** as we actually ran it.
10. To match this at home you need about **45 slots of 4 threads and 8 GB each** (180 threads, 360 GB RAM, 5 to 7 TB NVMe). For one train at nearly full speed, 16 slots are enough. The R530 can carry **6 to 8 slots** today, enough for overnight runs.

## 2. Do it again from zero (runbook)

**Where the scripts are:** the exact scripts we ran are in the coordinator's private ledger folder `do-runners/`, which is not in this repo. That folder also holds addresses and key ids. The repo has an older design, `scripts/ci-runner-do/` (CI-15). Its README says "No `/dev/kvm` on DO droplets", which the pattern we actually operated **contradicts** (standard droplets do expose `/dev/kvm`, see 01). **Flag for Zeus:** to "do it again exactly", the next build step is a PR that copies sanitized versions of `ci-on.sh`, `ci-trim.sh`, `ci-off.sh`, `ci-add.sh`, `cloud-init.sh`, `make-standalone.sh` and `deadman.sh` into the repo, with the key id, SSH key path and home address taken from environment variables. That PR also replaces or corrects CI-15.

Placeholders used below: `<SSH_KEY>` (private key file), `<SSH_KEY_ID>` (its DigitalOcean id), `<HOME_IP>`, `<DROPLET_IP>`, `<RUNNER_TOKEN>`, `<BRANCH>`, `<RUN_ID>`.

| # | Step | Command (sanitized) | Check that proves it worked |
|---|---|---|---|
| 1 | Install the tools on the Mac | `brew install doctl gh jq` | `doctl version`, `gh --version` |
| 2 | Log in to GitHub as an org owner | `gh auth login` then `gh auth refresh -h github.com -s admin:org,repo,workflow` | `gh auth status` lists `admin:org` |
| 3 | Log in to DigitalOcean | `doctl auth init` (the token stays in doctl's own config) | `doctl account get` shows a **droplet limit** above your peak (we needed 60+; ask support to raise it; the limit granted is UNVERIFIED) |
| 4 | Make the SSH key | `ssh-keygen -t ed25519 -f <SSH_KEY>`; `doctl compute ssh-key import onemind-ci --public-key-file <SSH_KEY>.pub` | `doctl compute ssh-key list` shows it; save its id as `<SSH_KEY_ID>` in a private file (`keyid`) |
| 5 | Firewall (one time; it is free and stays) | `doctl compute firewall create --name onemind-ci-runner --tag-names onemind-ci-runner --inbound-rules "protocol:tcp,ports:22,address:<HOME_IP>/32" --outbound-rules "protocol:tcp,ports:all,address:0.0.0.0/0 protocol:udp,ports:all,address:0.0.0.0/0 protocol:icmp,address:0.0.0.0/0"` | `doctl compute firewall list` shows one rule set: SSH only from home |
| 6 | Runner group (one time, GitHub web: org Settings → Actions → Runner groups) | group `onemind-local`, repository access "selected: ONEMINDOS", "allow public repositories" on; fork PRs from outside collaborators need approval | `gh api orgs/onemindos/actions/runner-groups --jq '.runner_groups[].name'` lists `onemind-local` |
| 7 | Secrets and scopes (names only, never values in the repo) | DO API token (doctl config), `<SSH_KEY>`, GitHub login with `admin:org`, a short-lived **registration token** minted for each droplet by `make-standalone.sh` | `gh api -X POST orgs/onemindos/actions/runners/registration-token --jq .expires_at` returns a time about 1 hour ahead |
| 8 | Droplet recipe (`cloud-init.sh`) | installs Docker and buildx, build tools, user `runner` (docker, kvm, sudo), the pinned Actions runner 2.338.2 and gitleaks 8.30.1 (each checked against a **SHA-256**; a mismatch aborts the boot), the guard and wipe hooks, `chmod 666 /dev/kvm` plus a udev rule, nightly apt off, ufw | on a test droplet: `ssh -i <SSH_KEY> root@<DROPLET_IP> 'test -f /var/lib/cloud/instance/boot-finished && ls -l /dev/kvm'` shows `crw-rw-rw-` |
| 9 | Bring up N runners | `START=1 ./ci-on.sh 45` (to grow a live fleet: `START=<next free number> ./ci-on.sh <k>` or `./ci-add.sh <target>`) | **created = online**: `doctl compute droplet list --tag-name onemind-ci-runner --format Name --no-header \| wc -l` equals `gh api 'orgs/onemindos/actions/runners?per_page=100' --jq '[.runners[]\|select(.name\|startswith("onemind-do-"))\|select(.status=="online")]\|length'`. Replace any droplet that is not online after 20 minutes (see rule 3) |
| 10 | Switch the pool on | `gh variable set KVM_RUNNER -b on -R onemindos/ONEMINDOS` (and `MQ_RUNNER` if the merge queue is used) | `gh variable list -R onemindos/ONEMINDOS` |
| 11 | Safety timer | `./deadman.sh $(date -v+6H +%s) &` (runs `ci-off.sh` at the deadline unless a file `CANCEL-DEADMAN` exists) | `deadman.log` shows the deadline |
| 12 | Run one full train | push the train branch once and mark the PR ready | `gh run list -R onemindos/ONEMINDOS --branch <BRANCH>` shows about 24 runs; queued jobs stay under 5 min: `gh api repos/onemindos/ONEMINDOS/actions/runs/<RUN_ID>/jobs --paginate --jq '[.jobs[]\|select(.status=="queued")]\|length'` |
| 13 | Rerun a flake once | `gh run rerun <RUN_ID> --failed -R onemindos/ONEMINDOS` | green on the rerun. A second failure means a real bug, not a flake |
| 14 | Single-leg proof (one area on one runner) | `gh workflow run image.yml -R onemindos/ONEMINDOS --ref <BRANCH> -f only=<leg>` (for example `only=firstboot`) | `gh run watch <RUN_ID>`: exactly one boot leg runs |
| 15 | Trim when the queue is empty | `./ci-trim.sh 4` (keeps 4 idle; unregisters each runner before deleting its droplet; GitHub refuses that for a busy runner) | prints "CI droplets now: N"; `gh run list --status queued` is empty |
| 16 | Shut down | `./ci-off.sh` | prints "CI droplets after: 0" |
| 17 | **Verify zero** (by hand, every time) | (a) `doctl compute droplet list --tag-name onemind-ci-runner`; (b) `doctl compute droplet list --format Name \| grep '^om-ci-'` (droplets that lost the tag); (c) `gh api orgs/onemindos/actions/runners --paginate --jq '.runners[].name' \| grep onemind-do-` | all three print nothing. With the pool gone you can leave `KVM_RUNNER=on` (queued jobs wait) or set it `off` (jobs go to GitHub's runners) |

## 3. Operating rules we learned (with the incident that taught each one)

1. **Size to the work.** One train needs about 20 to 32 runners. Two trains plus a main post-merge run needed 45 to 60. At 60 runners the log showed 54 busy and 8 queued.
2. **Never leave droplets idle.** A droplet is billed from creation to deletion. Utilisation was only about 45% on the run costed in 03. Trim as soon as nothing is queued, and turn everything off when nothing has been pending for 15 minutes. The deadman timer is the backstop.
3. **Created must equal online.** On Dec 7, 8 of 43 droplets never registered, because reused IP addresses left stale SSH host keys. That cost about 24 idle droplet-hours (estimate) while jobs queued. The fix is to delete and replace them. **Script gap:** `ci-on.sh` runs `ssh-keygen -R` only after its 15-minute wait loop, and `ci-add.sh` does not run it at all. Move it before the loop in both.
4. **Keep headroom before a push.** On Dec 5 a trim left only R530 runners carrying the wrong label, and a fresh PR waited 15 minutes. Do not trim below about 6 idle runners when a train is about to start.
5. **Act at 10 minutes queued, not 30.** First cancel low-priority runs (main pushes, nightlies, apps, drafts, stale builder branches), then add droplets.
6. **Rerun a flake once.** If it repeats, it is real. Flakes are rerun, never re-pushed: a push restarts the whole run and holds about 20 droplets again.
7. **Single-leg proof before a train.** Prove a new boot case or fix with `only=<leg>` on one runner. The train is not a debugger. Pull a PR that fails twice.
8. **One full run per train.** Batch every fix into one push. When the tree is identical to one already tested, only about 6 workflows run (in 03, #1790 and #1839 still used 14 to 17 droplet-hours, because `image` alone is 17 jobs).
9. **Wipe after every job, delete after every train.** That is the safety model for a public repo on our own machines, together with the fork guard and the home-only firewall.

## 4. The compute model: how many runners for a W-minute run

**The formula (plain words):** a run cannot finish faster than its longest leg, and it cannot finish faster than the total work divided by the number of runners.

`wall-clock ≈ max(L, T / N) + ordering loss + overhead`

- **L** is the longest leg, battery "tests": 98 minutes median, 106 maximum.
- **T** is the total droplet work: 16.4 hours, or 984 runner-minutes, over 38 jobs.
- **N** is the number of KVM runners.
- **Ordering loss:** GitHub hands jobs out in no particular order. If a 98-minute leg starts last, it finishes late.
- **Overhead:** runner pickup, the `scope` job first, and the merge-gate wait. The measured runs took 106 minutes on average, against 98 minutes in the model, so overhead is about **8 minutes**.

I put the 38 measured job durations (the medians from Table 3 of 03; the small jobs at 2.5 minutes each) through a scheduling simulation. It hands jobs to N runners in 200 random orders. Table 3 lists 19 jobs by name, and the simulation pads the rest with 19 small jobs, so it uses 38 jobs in all.

| KVM runners (N) | Best case (long legs first, no overhead) | Typical (random order, median) + 8 min | Bad luck (90th percentile) + 8 min | Droplet cost if all N are held for the whole run (+15 min ramp) |
|---|---|---|---|---|
| 6 | 168 min | about 205 min (3.4 h) | 223 min | 6 × 3.67 h × $0.07143 = **$1.57** |
| 10 | 103 min | about 150 min (2.5 h) | 170 min | 10 × 2.75 h × $0.07143 = **$1.96** |
| 12 | 98 min | about 130 min | 148 min | 12 × 2.42 h × $0.07143 = **$2.07** |
| 16 | 98 min | about 110 min | 120 min | 16 × 2.08 h × $0.07143 = **$2.38** |
| 20 | 98 min | about 108 min | 111 min | 20 × 2.05 h × $0.07143 = **$2.93** |
| 30 | 98 min | about 106 min | 108 min | 30 × 2.02 h × $0.07143 = **$4.32** |
| 45 (what we ran) | 98 min | **106 min measured** (98 to 120) | 120 min measured | 45 × 2.02 h × $0.07143 = **$6.48** held; **$2.61 as actually run** with trimming |

How to read it:
- For **one** train, about 16 to 20 runners already give nearly full speed. The measured peak of 25 to 32 droplet jobs at once happened because the small jobs of other workflows also landed on the pool while it was free. That peak was not needed for speed.
- More runners matter when **several runs overlap**, as on Dec 6 (two trains plus main): 45 to 60 runners.
- Trimming as legs finish brings the cost toward the **$1.17 floor** (16.4 h × $0.07143). Holding the whole pool to the end costs N × 2 h.
- Not in the table: GitHub's own runners carry 5 to 7 more runner-hours per run (arm64, macOS, iOS, 6 SQLite shards, browsers). They are free while the repo is public (billing plan UNVERIFIED). The release dry run needs about 7 more KVM machines for 1.5 hours, and it ran on GitHub's runners.
- What the days really cost: Dec 6 was about 640 droplet-hours, **about $45** (estimate, range $36 to $54). That is 4 to 5 full runs plus about 10 single-leg proofs and the idle time between them. From November to Dec 4 the invoice shows 5,495 CI droplet-hours for $568.98.

## 5. Local hardware sizing

### What one KVM leg needs (one "slot")

| Resource | Per slot | Why (source) |
|---|---|---|
| CPU | 4 threads (hyperthreads are fine: a DigitalOcean vCPU is one thread) | the 4 vCPU droplet is what we measured. Every QEMU guest gets 4 CPUs (02) |
| RAM | 8 GB | guest 3 GiB, plus the Docker rootfs build, runner and host overhead. 8 GB has worked on droplets and on the R530 VMs. **Plan 2 bigger slots of 16 GB**: the memory-pressure test uses an 8 GiB guest and the restore drill runs 2 guests of 6 GiB (02). The real peak RAM per leg is UNVERIFIED |
| Disk | 120 to 160 GB, **on NVMe** | 32 GiB sparse guest disk; images up to 13.4 GB; every leg builds its own rootfs; the encrypted-data tests grow the disk to 48 to 80 GiB. 120 GB thin worked on the R530 template; droplets have 160 GB. Ten legs building images at the same moment is heavy random I/O, which spinning disks will not keep up with (UNVERIFIED on the R530's HDD pool) |
| Virtualization | `/dev/kvm` inside the runner | the CPU needs VT-x or AMD-V. If the runner is itself a VM, it needs **nested virtualization**: `cpu: host` and `kvm_intel nested=1` (or `kvm_amd nested=1`) on the host. Check inside: `ls -l /dev/kvm`. Debian-native-first: a Debian 13 host with `qemu-system-x86` and libvirt, or Proxmox (which is Debian-based), does this with stock packages |
| Network | about 1 Gb/s shared | every job downloads Go modules, npm and apt packages, because there is no shared cache. A local apt/Go/npm cache is a cheap speed-up locally |

Bare metal is expected to be at least as fast per slot as a shared droplet, but this is UNVERIFIED. **Old CPUs are slower:** the R530's 2.1 GHz Broadwell cores may stretch the 98-minute leg (UNVERIFIED). The first measurement to make is one single-leg proof of `tests` on an R530 slot (see section 7).

### Three local options

Purchase prices are **estimates** from general market knowledge in late 2026, not checked against live listings (UNVERIFIED). Power uses an **example** price of $0.25 per kWh, the same example the R530 notes use. The real tariff is UNVERIFIED.

| | (a) Match today | (b) Good enough | (c) Minimum (overnight) |
|---|---|---|---|
| Slots | 45 (48 to fit 2 big slots) | 16 | 6 to 8 |
| What it does | two trains plus main at today's speed: about 106 min each | one train in about 110 min; two overlapping trains about 2× today (about 200 to 220 min) | one train in about 3.5 to 4 h (6 slots, plus a slower-CPU factor that is UNVERIFIED): about 3 full runs a night |
| Threads / cores | about 192 threads (about 96 cores) | 64 threads (32 cores) | 24 to 32 threads |
| RAM | 384 to 512 GB | 144 to 192 GB | 64 to 96 GB (plus whatever else the box hosts) |
| NVMe | 6 to 8 TB | 2 to 3 TB | 1 to 2 TB |
| Example machines | two used dual-socket servers (2 × 24 to 32-core AMD EPYC 7003 or Xeon Scalable each, 256 GB each); or one new single-socket 96-core EPYC server with 512 GB | one used dual Xeon Scalable server (2 × 20 cores, 192 to 256 GB); or a 32-core Threadripper workstation with 256 GB; or **4 mini PCs** (8 cores/16 threads, 64 GB, 2 TB NVMe each, 4 slots each) | **the R530 we already own** (2 × 8 cores = 32 threads, 80 GB), with RAM to 128 GB and one PCIe NVMe card; or 2 mini PCs |
| Purchase (estimate) | used: $6,000 to $12,000; new: $15,000 to $25,000 | used server $1,500 to $3,000; mini PCs $2,400 to $3,600; workstation $7,000 to $9,000 | R530 upgrades $300 to $700; 2 mini PCs $1,200 to $1,800 |
| Power (estimate) | about 350 to 600 W per server under load, 150 to 250 W idle; so 0.7 to 1.2 kW for the pair during runs | server 300 to 450 W under load; mini PCs 60 to 90 W each under load, about 10 W idle | R530: 105 to 107 W idle (measured), about 250 to 350 W under load (estimate) |
| Noise and space | rack servers are loud (fans like a vacuum cleaner under load). They need a closet, garage or rack with airflow and 15 to 20 A of circuit headroom | the used server is loud; mini PCs and a workstation are near-silent and fit a desk | the R530 is already set to quiet (fans 12% idle). It will be louder under full load |

**Break-even against renting droplets (show the arithmetic).** Each option saves the droplet-hours it replaces, minus its electricity. Two usage levels:
- **Sprint pace (measured, Dec 6):** 640 droplet-hours a day, $45.7 a day, about $1,370 per 30 days.
- **Light pace (assumption):** 2 full runs a day at $2.61 each, plus 1 proof run at about $0.80, which is about $6 a day, about $180 per 30 days.

| Option | Electricity per day (example) | Saves per day, sprint pace | Break-even, sprint | Saves per day, light pace | Break-even, light |
|---|---|---|---|---|---|
| (a) $9,000 midpoint | 6 h × 1.0 kW + 18 h × 0.4 kW = 13.2 kWh = $3.30 (or $1.50 if switched off between runs) | $45.7 − $3.3 = $42.4 | $9,000 / $42.4 = **212 days, about 7 months** | $6 − $3.3 = $2.7 | $9,000 / $2.7 = 3,300 days, **about 9 years** (5.5 years if powered off when idle) |
| (b) $3,000 (mini PCs or used server) | 6 h × 0.4 kW + 18 h × 0.15 kW = 5.1 kWh = $1.30 | covers about 60% of sprint droplet-hours (16 of an average 27 droplets): about $27 − $1.3 = $25.7 | $3,000 / $25.7 = **117 days, about 4 months** | $6 − $1.3 = $4.7 | $3,000 / $4.7 = 640 days, **about 1.8 years** |
| (c) R530 + $500 upgrades | extra 200 W × 6 h = 1.2 kWh = $0.30 (the box is on anyway) | about 6/27 of sprint use, about $10 − $0.3 = $9.7 | $500 / $9.7 = **52 days** | runs overnight, so it can replace most light-pace runs: about $5.7 | $500 / $5.7 = **88 days** |

Conclusion: buying for (a) pays off only if sprint pace continues for over half a year. Options (b) and (c) pay off in months at almost any pace.

### What the R530 can and cannot do

- **Can:** host 6 runner VMs today (`om-r530-01..06`, 4 cores with `cpu: host`, 8 GB fixed, 120 GB thin each). With 32 threads, it reaches **8 slots** without overcommitting the CPU. RAM is the limit: 80 GB minus Zeus's hub VM (24 GB) leaves room for 6 slots, and only while the worker VM 400 is stopped. Upgrading to 128 GB (8 slots are free; the board takes up to 1.5 TB) makes 8 slots plus the hub fit.
- **Cannot today:** take KVM jobs. Its runners carry only the label `onemind-r530`, but the jobs ask for `onemind-kvm`, so they sat idle while jobs queued on Dec 5. Nested KVM inside these VMs is also UNVERIFIED. The older CI-14 kit (`scripts/ci-runner-kvm`) did pass a real battery job in about 25 min on 2026-11-20. VM disks are on the HDD pool `tank` (8 TB disks), which will slow parallel image builds; the fix is a PCIe NVMe card for runner disks. Over-assigned memory has OOM-killed a VM before: total assigned RAM must stay under 80 GB.
- **Never:** reach 45 slots. It is option (c), the base of a hybrid, not a replacement for burst capacity.

## 6. Recommendation: a hybrid (local base, cloud burst)

1. **Base: the R530 as 6 to 8 KVM slots, always on.** Add the labels `onemind-kvm,onemind-local,onemind-mq` to the R530 runners (registered today through `deploy/ci/setup-r530-runner.sh` and the ledger's `make-standalone-r530.sh`), verify `/dev/kvm` in a runner VM, and move runner disks to NVMe. Single-leg proofs, nightlies and light days then cost nothing extra.
2. **Burst: droplets with the same scripts.** On train days run `START=<n> ./ci-on.sh 20` (one train) or 40 (overlapping trains). GitHub hands each job to any idle runner whose labels match, so local and cloud runners mix with no change to the workflows. `ci-trim.sh` and `ci-off.sh` touch only `om-ci-*` droplets and `onemind-do-*` runners, never the R530.
3. **Later, if usage stays high: add option (b)** (4 mini PCs or one used server, 16 slots). With 22 to 24 local slots, a full train runs locally at nearly full speed (section 4), and the cloud is needed only when trains overlap.
4. **One caution:** if a slower local slot picks up the 98-minute `tests` leg, the whole run gets slower. Measure first. If R530 slots are much slower, give the battery and smoke legs a preference label for fast runners, or keep the R530 for proofs and nightlies.

## 7. Risks and what to automate next

| Risk | What to do |
|---|---|
| A human must run the scripts, so idle spend happens (Dec 7: 8 dead droplets for about 3 h) | **Build a real autoscaler:** every minute, count queued jobs that ask for `onemind-kvm` (`gh api repos/onemindos/ONEMINDOS/actions/runs?status=queued` and then each run's jobs). Create droplets when queued jobs exceed idle runners, up to a cap. Unregister and delete a runner after N idle minutes (for example 10). Replace any droplet that is not online 20 minutes after creation. Locally, GitHub's own Actions Runner Controller on k3s (the stack OneMind already uses) does the same with ephemeral pods. |
| The repo kit `scripts/ci-runner-do` is out of date (says no KVM on droplets) | Follow-up PR: sanitized copies of the operated scripts, configured through environment variables (section 2) |
| Stale SSH host keys on reused IPs | move `ssh-keygen -R` before the wait loop in `ci-on.sh` and add it to `ci-add.sh` |
| Download flakes with no shared cache | a pull-through cache for apt, Go and npm (Debian has `apt-cacher-ng`) on the R530, also used by droplets through the firewall |
| A standing runner keeps one job's system-level leftovers | accepted today; the autoscaler can make runners ephemeral (one job, then delete) |
| The droplet limit is too low on a big day | ask DigitalOcean for a limit of 75 or more before a sprint (the current limit is UNVERIFIED) |
| The repo goes private | GitHub-hosted minutes would then cost money: about 6 h per run |
| Per-leg RAM and R530 speed are unmeasured | run `only=tests` and `only=firstboot` on one R530 slot and record minutes and peak RAM (`free -m` every minute) in 03 |

## 8. One-page checklist

**Before a train day**
- [ ] `gh auth status` shows `admin:org`; `doctl account get` works; the droplet limit is at or above the planned N
- [ ] the firewall `onemind-ci-runner` exists, and SSH is allowed only from home
- [ ] the R530 runners are online (`gh api orgs/onemindos/actions/runners`)
- [ ] new fixes proven with single-leg runs (`-f only=<leg>`)

**Bring up**
- [ ] `START=<n> ./ci-on.sh <N>`: about 20 per train, 40 to 45 for overlapping trains
- [ ] created = online (step 9); replace any droplet that has not registered after 20 min
- [ ] `KVM_RUNNER=on`; deadman timer set

**During the run (10-minute ticks)**
- [ ] queued jobs under 10 min, or cancel low-priority runs and add droplets
- [ ] a flake gets rerun once with `gh run rerun --failed`; two failures means a real bug
- [ ] no mid-run pushes; fixes are batched into one push
- [ ] `./ci-trim.sh 4` once the boot legs finish and nothing is queued

**Shut down**
- [ ] `./ci-off.sh`
- [ ] verify zero with all three checks of step 17
- [ ] note droplet-hours and the run ids in the ledger

Numbers cross-checked against the measurements on 2026-12-07
