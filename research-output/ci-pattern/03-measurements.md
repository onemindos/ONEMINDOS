# CI pattern, part 3: what a full run really costs in compute

Measured 2026-12-07 from GitHub run history (`gh api .../actions/runs/<id>/jobs`) and DigitalOcean price data (`doctl compute size list`). Times are New York time (ET) unless a run id is given. Anything marked UNVERIFIED or "estimate" could not be measured directly.

## The answer first

**One full pull-request run on a big merge train = about 70 jobs actually executed (GitHub lists about 100, the rest are skipped), about 21 to 23 runner-hours of work, a peak of 40 to 46 jobs running at the same moment, and about 100 to 120 minutes of wall-clock time, when roughly 45 runners are available.**

| Question | Measured answer |
|---|---|
| Jobs per full train run (23 to 25 workflows) | 68 to 70 executed (95 to 103 listed incl. skipped) |
| Runner-hours per full run | 21 to 23 h total: **about 16.4 h on our droplets** (38 jobs), 5 to 7 h on GitHub's free hosted runners (30 jobs) |
| Peak jobs at once | 40 to 46 total; **25 to 32 of them on droplets** |
| Wall-clock | 98 to 120 min (set by the longest single leg, not by the number of runners) |
| Longest single job | battery "tests" leg: median 98 min, max 106 min |
| Queue time with about 45 runners | median 0 to 3 min, max 4.2 min |
| Queue time when runners were short | median 12 to 21 min, max 62 to 107 min |
| Droplet in use | 4 vCPU, 8 GB RAM, 160 GB disk, $0.07143 per hour ($48 per month), one job at a time per droplet |
| Cost of one full run, droplets only | about **$1.17 if every droplet were busy every second**, about **$2.60 as actually run** (about 36 droplet-hours, estimate) |
| Cost of 2026-12-06 | about 640 droplet-hours, about **$45** (estimate, range $36 to $54) |

In plain words: the heavy part is the QEMU/KVM boot tests. Roughly 30 of them each need a whole 4-core machine for 60 to 100 minutes, all at the same time, because the run is only as fast as its slowest test. So the hardware question is "how many 4-core, 8 GB machines can run side by side", and the answer measured here is about 25 to 32 for one train, about 45 for comfortable headroom, and about 60 for two trains at once.

## Terms (one line each)

- **Runner**: a machine that picks up one CI job from GitHub and runs it. Ours register under the label `onemind-kvm`.
- **Droplet**: DigitalOcean's name for a rented virtual machine. Each CI droplet is one runner.
- **KVM**: the Linux feature that lets a machine run another operating system at near-native speed (needs `/dev/kvm`). Boot tests need it.
- **Workflow**: one YAML file in `.github/workflows` (for example `image`, `ci-core`). A pull request starts about 23 to 25 of them.
- **Leg / matrix**: one workflow splits a test into several parallel jobs ("legs") that differ by one setting, for example `smoke-leg (firstboot)` and `smoke-leg (powercut)`.
- **Runner-minutes**: sum of every job's running time. Ten jobs of 6 minutes = 60 runner-minutes.
- **Wall-clock**: time on the clock from the first job starting to the last job ending.
- **Peak at once**: the largest number of jobs running at the same instant (sweep line over start and end times).
- **Queued time**: job created minus job started. The job was ready but no runner was free.

## How the numbers were taken

- Source: for each commit, `gh api repos/onemindos/ONEMINDOS/actions/runs?head_sha=<sha>` (all workflow runs on that commit), then `/actions/runs/<id>/jobs` for each. 8 commits, 141 workflow runs, about 840 job rows, plus 6 security-nightly runs.
- A small Python script (kept outside the repo) dropped skipped jobs, summed durations per runner label, ran the sweep line for "peak at once" and computed queue times.
- "On droplets" = jobs with labels `self-hosted, onemind-kvm`. "Hosted" = GitHub's own runners (`ubuntu-24.04`, `ubuntu-24.04-arm`, `macos-26`). This is a free public repo, so hosted minutes cost nothing here (UNVERIFIED: the billing plan itself was not read).
- Where a job was re-run after a flake, its stale "created" time makes the queue time look negative. Those rows were dropped from queue figures only.
- The repo variable `KVM_RUNNER=on` is the single switch: when on, the boot jobs of `image.yml` run on `self-hosted, onemind-kvm`; when off they fall back to GitHub-hosted `ubuntu-24.04`. So the whole droplet pool is optional and can be turned off without editing workflows.

## Table 1: the measured runs (all workflows on one commit)

| Commit and what it was | Runs | Jobs executed | Droplet jobs | Droplet h | Hosted h | Total runner-h | Peak total / on droplets | Wall-clock | Result |
|---|---|---|---|---|---|---|---|---|---|
| 13ea6d1, train alpha-6 (#1785), final, 1:42 AM Dec 7 | 25 | 70 | 38 | 16.4 | 5.3 | 21.8 | 40 / 25 | 120 min | all real checks green; merged |
| 015d1b5, train alpha-6, 9:58 PM Dec 6 | 23 | 68 | 38 | 16.6 | 6.9 | 23.5 | 46 / 31 | 101 min | red on one real bug (T4d), one flake |
| 0406e4c, train alpha-6, 6:26 PM Dec 6 | 23 | 68 | 38 | 15.5 | 5.4 | 20.9 | 41 / 26 | 98 min | red on real boot bugs |
| 3d3d6ae, train alpha-6, 6:10 PM Dec 6 | 23 | 67 | 37 | 4.6 | 3.3 | 7.9 | 46 / 32 | 18 min | cancelled after 18 min (new push); partial, not used in averages |
| 246f1a3, ceremony PR (#1790), 3:43 AM Dec 7 | 6 | 30 | 22 | 14.7 | 2.8 | 17.5 | 14 / 13 | 150 min | green; merged. Same tree as the train, so only image, ci, repro, hygiene, security ran |
| 6edb796, bundle fix PR (#1839), 7:57 AM Dec 7 | 6 | 30 | 23 | 17.5 | 0.3 | 17.7 | 18 / 16 | 163 min | green; merged |
| aa601be, main after #1785 merged (3:43 AM Dec 7) | 23 | 173 | 62 | 28.6 | 21.6 | 50.2 | 30 / 17 | 161 min | red on one flake (F6) |
| cc14783, main after #1790 merged (6:15 AM Dec 7) | 12 | 80 | 30 | 15.1 | 12.5 | 27.6 | 23 / 20 | 282 min* | green |

\* cc14783 includes the slow GitHub-hosted fuzz and desktop jobs; the boot legs on droplets ended at about 100 min.

Reading the table:

- The three **full pull-request train runs** (13ea6d1, 015d1b5, 0406e4c) are the best model of "one full run": 68 to 70 jobs, 21 to 23 runner-hours, 98 to 120 minutes.
- **#1790 and #1839** were small because the tree was identical to a tree already tested, so only the `image` workflow, `ci`, `reproducible` and `hygiene` ran. That is still about 14 to 17 droplet-hours, because `image` alone is 17 jobs.
- **Main push runs** are larger (173 jobs for aa601be) because main also runs nightly-style jobs: 20 PostgreSQL test shards, fuzzers, Tailscale builds, Android and desktop builds, plus API fuzz.
- The image workflow alone (17 to 19 jobs) is 13.4 to 16.7 runner-hours with 12 to 14 jobs at once and 97 to 138 minutes wall-clock.

## Table 2: average and range for a full train run (3 runs: 13ea6d1, 015d1b5, 0406e4c)

| Measure | Average | Range |
|---|---|---|
| Workflow runs | 24 | 23 to 25 |
| Jobs executed | 69 | 68 to 70 |
| Droplet jobs | 38 | 38 |
| Droplet runner-hours | 16.2 | 15.5 to 16.6 |
| Hosted runner-hours | 5.9 | 5.3 to 6.9 |
| Total runner-hours | 22.1 | 20.9 to 23.5 |
| Peak at once (all) | 42 | 40 to 46 |
| Peak at once (droplets) | 27 | 25 to 31 |
| Distinct runners that took a job | 31 | 27 to 34 |
| Wall-clock | 106 min | 98 to 120 |
| Queue median / max (droplet jobs) | 1.6 / 4.2 min | 0 to 3.2 / 0 to 4.2 min |

## Table 3: legs that need a droplet, longest first (7 image runs, minutes per job)

| Leg (workflow `image` unless noted) | Median | Max | What it does (plain words) |
|---|---|---|---|
| battery-leg (tests) | 97.6 | 106.5 | boots the OS in a VM and runs the long test list; the **critical path** |
| smoke-leg (firstboot) | 71.4 | 101.8 | first power-on of a fresh box, 65 cases |
| battery-leg (boot) | 82.8 | 97.4 | boot sequence checks |
| smoke-leg (powercut) | 66.3 | 87.0 | pull the power mid-update and check the box recovers |
| battery-leg (secureboot, 2/3) | 63.4 | 84.3 | Secure Boot checks, part 2 |
| battery-leg (secureboot, 3/3) | 66.4 | 84.1 | part 3 |
| installer | 77.8 | 82.8 | installs the OS onto a blank disk |
| battery-leg (secureboot, 1/3) | 65.4 | 78.8 | part 1 |
| smoke-leg (rollback) | 64.4 | 78.1 | bad update must roll back |
| smoke-leg (bootlock) | 61.6 | 76.3 | boot lock checks |
| cloud (proxmox) | 39.3 | 50.1 | cloud-image variant |
| image (vm, ubuntu-24.04) | 40.3 | 47.5 | builds the VM image |
| image (x86_64-efi, ubuntu-24.04) | 38.1 | 43.0 | builds the PC image |
| reproducible (repro) | 37.0 | 39.3 | builds twice and compares bytes |
| ci-core, test (postgresql n/20), main only | about 25 | 65 | 20 database test shards |
| ci-desktop build | 17.5 | 17.5 | desktop installers |
| ci-sdk | 15.7 | 16.2 | SDKs, CLI, bridge |
| net-mesh, mesh-vm | 15.4 | 15.7 | mesh network in a VM |
| ci-deploy, e2e-systemd | 12.4 | 14.1 | install bundle end to end |
| ui-quality, chromium | 10.9 | 12.0 | screenshot tests |
| ci, unit | 9.8 | 10.8 | unit tests |
| go-fuzz legs (main only) | 5 to 10 | 10.8 | fuzzers |
| about 20 small jobs (lint, dco, plan, scope, hygiene...) | under 3 | under 4 | quick checks |

The 10 boot legs from "battery-leg (tests)" down to "smoke-leg (bootlock)" total about 12.5 runner-hours, which is about 75 percent of all droplet time. Those jobs all start together and the slowest one decides the wall-clock.

GitHub-hosted legs worth knowing: `ci-core test (sqlite n/6)` 21 to 28 min each (6 jobs), Android debug APK 26 to 35 min, `image (arm64-efi)` 13.5 to 25 min, `merge-gate` (a waiting job: median 10.7 min, up to 148 min only because it waits for the rest), `api-fuzz schemathesis` 101 to 115 min (informational).

## Table 4: the security-nightly runs and the dry run

| Run | When | Jobs | Executed | Runner-min | Peak | Wall | Where it ran |
|---|---|---|---|---|---|---|---|
| security-nightly on the train PR (47765940547) | 1:42 AM ET Dec 7 | 17 | 1 | 4 | 1 | 4 min | hosted; rest skipped by path filter |
| security-nightly on ceremony PR (47783050737) | 3:43 AM ET Dec 7 | 17 | 1 | 3 | 1 | 3 min | hosted |
| scheduled nightly (47784275731) | 3:51 AM ET Dec 7 | 17 | 1 | under 1 | 1 | under 1 min | hosted (timestamp check only) |
| **Dry run, dispatched on main (47808290279)** | 6:15 AM ET Dec 7 | 23 | 17 | **361 (6.0 h)** | 7 | **97 min** | all on GitHub-hosted runners, none on droplets |
| second dispatch (47857068764) | 10:41 AM ET Dec 7 | 17 | 2 | 4 | 2 | 4 min | hosted, failed early |

The release **dry run** is the only heavy security run. Its 17 jobs are four board image builds (24 to 41 min each) plus three batteries (33 to 82 min), a bundle step and about eight checks: 6 runner-hours in all and 7 at once. It found two real bugs (bundle EXDEV across mounts, and the vm-do battery blocking on ext4), which became #1839. It consumed no droplet time, so it does not change the droplet sizing, but a local setup would have to supply about 7 more KVM-capable machines for about 1.5 hours to run it without GitHub.

## Queue time: where and why

| Situation | Measured queue | Cause |
|---|---|---|
| Train run with about 45 runners already up (13ea6d1, 015d1b5) | median 1.6 to 3.2 min, max 4.2 min | the 4 minutes is runner pickup at run start; nothing waited for capacity |
| Train 0406e4c | about 0 | fleet was up before the push |
| Main push aa601be (3:50 AM ET) | median 11.8 min, **max 107 min**; 45 of 62 droplet jobs waited over 5 min | longest waits were the 20 PostgreSQL shards of `ci-core`, created 3:50 AM, started 5:37 AM. Main's post-merge run competed with #1790 for the same runners; all 29 kvm runners were busy, and 8 of 43 droplets never became runners (see below) |
| #1790 (246f1a3) | median 20.9 min, **max 61.7 min**; 19 of 22 waited over 5 min | same contention. Longest waits: cloud (proxmox) 62 min, installer 50, powercut 49, image builds 39 to 43 |
| #1839 (6edb796), main cc14783 | about 0 | fleet had been trimmed to about 20 but only one run was active |

Findings from the operating log (ALPHA-LOOP.md) that explain the long queues:

1. **Two trains at once need double the pool.** One train peaks at 25 to 32 droplet jobs; two trains plus a main post-merge run need 60 or more. At 60 runners the log shows 54 of 60 busy and 8 jobs queued.
2. **Trimming too far.** At 6:28 PM Dec 5 jobs queued for 15 minutes because the idle runners left after a trim were the lab-server ones with a different label. Lesson in the log: keep headroom when a fresh run is about to start.
3. **Silent dead droplets.** At 4:35 AM Dec 7: 8 of 43 droplets never registered because DigitalOcean reused IP addresses and old SSH host keys made setup fail. They were billed idle from about 1:35 AM to 4:35 AM (about 8 droplets x 3 h = 24 droplet-hours, about $1.71, estimate). Fix: forget the old host key per address before setup, and check that "droplets created" equals "runners online".
4. **The critical path is one leg.** The longest leg is 98 to 106 minutes whatever the pool size, so adding runners beyond about 32 per train does not shorten a run; it only prevents queues when several runs overlap.

## Price and specs of the droplet in use

From `doctl compute size list`, the size the scripts create (region nyc3, Ubuntu 24.04 image):

| Size slug | vCPU | RAM | Disk | Price per hour | Price per month |
|---|---|---|---|---|---|
| s-4vcpu-8gb (in use) | 4 | 8 GB | 160 GB | $0.07143 | $48 |
| s-8vcpu-16gb (next size up, reference) | 8 | 16 GB | 320 GB | $0.14286 | $96 |
| c-8 (dedicated CPU, reference) | 8 | 16 GB | 100 GB | $0.25 | $168 |

Pool cost rates: 50 droplets = $3.57 per hour (matches the figure in CI-TIMINGS.md); 45 = $3.21 per hour; 60 = $4.29 per hour; one full day at 45 droplets = $77.14.

Droplets existing right now (read-only list, 2026-12-07): 21 of size s-4vcpu-8gb (4 vCPU, 8 GB, 160 GB), of which 2 are not CI (a TAK demo box and a content box). The org runner list shows 12 droplet runners online and busy with the `onemind-kvm` label, 6 lab-server (R530) runner VMs online and idle, and 2 offline stale records. The droplet list and runner list do not match one to one (some names appear twice in the droplet list); the reason is UNVERIFIED and nothing was changed.

## Cost per full run (show the arithmetic)

Billing counts a droplet from creation to deletion, whether busy or not (idle time between trims is paid). Prices use $0.07143 per hour; DigitalOcean's exact rounding (per hour or per second) was not checked (UNVERIFIED), so treat as hourly fractions.

**A. Lower bound, every droplet busy every second (measured work only):**
16.4 droplet runner-hours x $0.07143 = **$1.17** per full train run.

**B. As actually run, with ramp-up, idle tail and trimming (estimate from the log of the 9:52 to 11:30 PM Dec 6 run, train 015d1b5):**

| Phase | Droplets | Hours | Droplet-hours |
|---|---|---|---|
| 9:52 to 10:10 PM scale-up | about 30 average | 0.30 | 9.0 |
| 10:10 to 10:30 PM all 45 up | 45 | 0.33 | 15.0 |
| 10:30 to 10:45 PM trimmed | 18 | 0.25 | 4.5 |
| 10:45 to 11:00 PM | 14 | 0.25 | 3.5 |
| 11:00 to 11:15 PM | 12 | 0.25 | 3.0 |
| 11:15 to 11:30 PM tail | 6 | 0.25 | 1.5 |
| Total | | | **36.5** |

36.5 droplet-hours x $0.07143 = **$2.61** per full run. Utilisation: 16.6 busy hours / 36.5 paid hours = 45 percent.

**C. Per day if every train gets one full run:** each extra full run adds about $2.60. Ten full runs a day = about $26 on top of idle time.

**D. Invoice cross-check (from EFFORT-STATS-2026-12-04.md):** 5,495 CI runner droplet-hours billed from Nov 2026 to Dec 4 cost $568.98, which is $0.1035 per hour on average. That is higher than $0.07143 because the early fleet also included other sizes (UNVERIFIED which). So the 4 vCPU / 8 GB droplets in this document are the cheaper end of the real bill.

## What 2026-12-06 cost in droplet-hours (estimate)

Timeline from ALPHA-LOOP.md scale-up and trim entries (ET). Droplet counts are the log's numbers or my reading of them; counts between entries were not logged, so gaps are filled by judgement.

| Window (ET, Dec 6) | Droplets | Hours | Droplet-hours | Source or basis |
|---|---|---|---|---|
| 12:00 to 1:14 AM | about 35 | 1.23 | 43 | evening fleet of Dec 5 (20 + 10 + 10 added), off at 1:14 AM; count is a guess |
| 1:14 to about 5:30 AM | 0 | 4.3 | 0 | log: "ci-off: 0 droplets", CI off |
| 5:30 to 6:28 AM | about 30 | 1.0 | 30 | start time guessed; 6:28 AM entry says 29 of 35 busy |
| 6:28 to 7:37 AM | 45 | 1.15 | 52 | "+15 droplets" at 6:28 AM |
| 7:37 to 8:50 AM | about 20 | 1.2 | 24 | trimmed while the train was assembled |
| 8:50 to 9:19 AM | about 30 | 0.5 | 15 | train pushed 8:50 |
| 9:19 to 10:35 AM | 45 | 1.3 | 58 | "+10 droplets" at 9:19 AM, 45 runners at 9:28 |
| 10:35 AM to 12:30 PM | 60 | 1.9 | 114 | "+15 droplets" at 10:35 AM, 60 runners at 11:11 and 12:26 |
| 12:30 to 1:12 PM | 60 | 0.7 | 42 | 36 of 60 busy at 1:12 PM |
| 1:12 to 2:26 PM | about 38 to 55 | 1.2 | 60 | trimmed to 38 at 1:26, back to about 55 at 1:45 for two full runs |
| 2:26 to 3:11 PM | 30 to 24 | 0.75 | 21 | trims at 2:26, 2:56 |
| 3:11 to 3:41 PM | 13 to 4 | 0.5 | 5 | trims at 3:11, 3:28 |
| 3:41 to 4:36 PM | 0 | 0.9 | 0 | "ci-off" at 3:41 PM |
| 4:36 to 5:56 PM | 45 | 1.33 | 60 | "droplets up (about 45)" for the final push |
| 5:56 to 6:15 PM | 5 | 0.3 | 2 | trimmed to 5 |
| 6:15 to 7:56 PM | 45 falling to 13 | 1.65 | 57 | pushed again at 6:15 PM; 13 left at 7:56 |
| 7:56 to 9:52 PM | 13, then 6 | 1.9 | 13 | 6 kept for the single-leg proof run |
| 9:52 to 11:15 PM | 45 falling to 6 | 1.4 | 43 | the run costed above |
| 11:15 PM to midnight | 6 | 0.75 | 4.5 | six kept for proof runs |
| **Total** | | | **about 640** | |

640 droplet-hours x $0.07143 = **$45.7**, so about **$45**, with a plausible range of 500 to 750 droplet-hours = **$36 to $54**. Average fleet size over 24 hours: 640 / 24 = about 27 droplets. Peak: 60 runners (about 11 AM to 1 PM) while two trains ran at once.

The following night and morning of Dec 7 (12:00 AM to about 10:45 AM) adds about 320 droplet-hours (about $23, estimate: 6 droplets to 1:35 AM, about 45 until 6:45 AM including the 8 dead ones, about 20 after).

What was bought with that day: 4 to 5 full train runs on alpha-4 and alpha-6 (about 22 runner-hours each), roughly 10 single-leg proof runs (3 of them with battery legs of 70 to 100 minutes), plus builder PR runs that the log shows were cancelled to free runners.

## Sizing guide for doing this locally

Derived only from the measurements above. The KVM guest memory per leg was not measured here (UNVERIFIED), so RAM is taken from the droplet size that has worked: 8 GB per leg.

| Target | Concurrent KVM jobs | Cores (4 per job) | RAM (8 GB per job) | Disk (160 GB per job) | Note |
|---|---|---|---|---|---|
| One train at the measured wall-clock (about 100 to 120 min) | 25 to 32 | 100 to 128 | 200 to 256 GB | 4 to 5 TB fast | about the size of today's droplet pool |
| One train, slower, 12 runners | 12 | 48 | 96 GB | about 2 TB | 16.4 h / 12 = 1.4 h of pure work, but the longest leg is 1.7 h, so about 2 h or more with queueing |
| Two trains plus main in parallel | 45 to 60 | 180 to 240 | 360 to 480 GB | 7 to 10 TB | what Dec 6 used at its peak |
| The lab server (R530) | 6 runner VMs online today | see R530 README | | | UNVERIFIED how many of these legs fit at full speed |

Rules of thumb from the data: wall-clock for one full run is about max(longest leg, 16.4 h / runners) plus queue; below about 10 runners the pool, not the legs, sets the time; above about 32 runners per train there is no gain. The battery "tests" leg (98 min on a 4 vCPU droplet running KVM) is a good yardstick for any local machine; a bare-metal 4-core slice is expected to be as fast or faster (UNVERIFIED).

## Limits of this study

- Only the final attempt of a re-run job is visible, so work lost to cancelled and re-run runs is not in Table 1. The log shows many cancelled runs on Dec 6 (for example 40 and 21 builder runs cancelled at a time); real spend is higher than "number of full runs x cost".
- Droplet counts over time come from hand-written log entries, not from DigitalOcean billing; the Dec 6 total is an estimate.
- The DigitalOcean invoice line for the day was not read (the December invoice is a preview until about Jan 1).
- Hosted-runner minutes are free here (public repo, UNVERIFIED plan); a private repo would pay for roughly 6 hours per run on top.
