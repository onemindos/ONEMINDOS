<!-- SPDX-License-Identifier: Apache-2.0 -->
# 02. What the CI actually runs, and on which runners

Part of the CI pattern pack (research-output/ci-pattern). Written 2026-12-07 from the workflow files, the QEMU harness, and read-only GitHub run history. Anything not measured is marked UNVERIFIED.

## The answer first

- One pull request (PR) starts about 25 workflows and roughly 70 jobs. Most are small (1 to 15 minutes). The weight is in one workflow, `image`, which builds the OS images and then boots them in virtual machines.
- A full `image` run puts about 14 jobs at the same time on the self-hosted pool, each needing hardware virtualization (KVM) and one whole runner for 50 to 100 minutes. Wall-clock time is the longest single job (about 100 minutes, the "tests" battery leg), plus any wait for a free runner.
- To size local hardware: plan for at least 14 concurrent KVM runners for one train at full speed. Each QEMU guest asks for 4 CPUs and 3 GiB RAM (4 GiB in cloud tests), with a 32 GiB virtual disk. Each runner needs room to build a root filesystem and run Docker. The measured droplets are 4 vCPU, 8 GiB RAM, 160 GiB disk. That sizing belongs to file 03 of this pack.
- Only 5 checks are required by GitHub branch protection: `dco`, `hygiene`, `lint`, `unit`, `merge-gate`. `merge-gate` waits for every other workflow on the commit and fails if any blocking one failed. Seven workflows plus `ci-apps` are informational.

### Words used in this file

| Word | Plain meaning |
|---|---|
| Runner | A computer (or VM) that GitHub tells to run one job. Self-hosted = ours; "hosted" = rented from GitHub. |
| Label | A tag on a runner. A job asks for labels (`runs-on`) and only a runner with all of them takes it. |
| Droplet | A rented DigitalOcean cloud server; ours run the GitHub runner program. |
| KVM | Linux hardware virtualization (`/dev/kvm`). With it a guest OS boots at near native speed; without it (TCG) it is many times slower and the time budgets fail. |
| QEMU | The program that emulates a computer so we can boot our OS image as a "guest". |
| Matrix | One job definition expanded into several parallel copies (for example 6 test shards). |
| Leg | One parallel slice of a bigger test suite, on its own runner. |
| Battery | Our boot-and-update test suite (T tests, Secure Boot SB tests, and so on). |
| Smoke | The first-boot, rollback, power-cut and boot-lock tests. |
| Concurrency group | A name GitHub uses to allow only one run at a time per name; a newer run can cancel an older one. |

## 1. Every workflow

Minutes are measured on the PR run for a train branch (2026-12-07, run family 47765940xxx) and image runs 47825380849 and 47808269786 (slowest job per workflow). "Needs real KVM?" means the job boots a QEMU guest. Most other jobs also run on the `onemind-kvm` self-hosted pool simply because that is where all trusted work lands (section 2). Hosted = GitHub-rented `ubuntu-24.04`, `ubuntu-24.04-arm` or `macos-26`.

### Runs on every pull request (when its files match)

| Workflow | Runs when | Jobs | Runner each job needs | Needs real KVM? | Typical min |
|---|---|---|---|---|---|
| ci | PR, queue, push | docs-classify, lint, unit, changes, dco, mqtt-bridge, rauc-build (x86 and arm64) | pool (x86), hosted arm64 for one rauc-build | No | unit 10, rest 0 to 2 |
| hygiene | PR, queue, push | docs-classify, hygiene (secret scan and greps) | pool | No | under 1 |
| merge-gate | PR, queue | merge-gate (waits for all others) | hosted (pool only if `LOCAL_GATE`, now off) | No | 1 after the last workflow ends; allowed 330 |
| ci-core | PR, queue, push | plan, test (sqlite, 6 shards), test-postgresql, image | shards hosted; plan and image pool | No (image job is a Docker build) | shards 21 to 27 |
| ci-dashboard | PR, push | dashboard (lint, typecheck, test, build) | hosted | No | 11 |
| ci-ui | PR, push | ui | hosted | No | 1 |
| ci-sdk | PR, push | stale (spec check), test (SDKs, CLI, bridge) | pool | No | 14 |
| ci-onemindd | PR, push | go (gofmt, vet, race tests) | pool | No | 10 |
| ci-deploy | PR, push | deploy-lint, compose-e2e, e2e-systemd | pool, hosted, pool | e2e-systemd runs a Debian 13 systemd container (Docker), not QEMU | 2, 2, 12 |
| ci-mobile | PR, push | typecheck + jest, Android debug APK, iOS simulator build | pool, hosted, `macos-26` | No | 3, 34, 20 |
| ci-desktop | PR, push | meshd, build (matrix per OS) | hosted (Linux leg pool) | No | 45 limit; not seen in the sample run (UNVERIFIED) |
| ci-apps | PR, queue, nightly | validate, plan, gate (hosted) or gate-kvm (pool) | see left | gate-kvm boots app images | 6 to 120 |
| e2e | PR, nightly | e2e-unit, golden-path (install, dashboard, agent) | pool, hosted | No | 5 |
| cli-packages | PR | packages | pool | No | 6 |
| brand, site | PR | sync, icons; build | hosted | No | under 1 |
| ui-quality | PR, push | build, browsers (chromium, firefox, webkit), visual, visual-recheck | build and chromium pool; firefox, webkit hosted | No | 7 to 12 |
| xr-emulator | PR, nightly | spatial | hosted | No | 9 |
| net-mesh | PR, push, weekly | mesh-config, mesh-vm (blocking) | hosted, pool | Yes: 2 QEMU VMs (hub 4 CPU/4 GiB, node 2 CPU/2 GiB) | 15 |
| reproducible | PR on build-recipe paths | repro (builds the OS root twice, compares bytes) | pool | No (Docker, no cache, heavy CPU) | 37 |
| **image** | PR on `os/**`, `core/**`, `cmd/**` and others; push; nightly 08:17 UTC; dispatch | scope, image x3, smoke x4, battery x5, cloud, installer, trial, dataenc, gates | pool, one hosted arm64 | **Yes**, see sections 3 and 4 | 13 to 100 per job |
| battery | Called by image, nightly, security-nightly; also dispatch | battery (one per leg) | pool (hosted if called from security-nightly) | Yes | up to 100 |
| tailscale-build | PR on its paths | build, check-can-fail, meshd | pool | No | up to 45 |

### Informational (reported, never block merge)

| Workflow | Runs when | Jobs | Runner | KVM? | Min |
|---|---|---|---|---|---|
| api-fuzz | nightly 03:17, queue, own paths | changes, schemathesis, report, properties | hosted | No | 45 on PR, up to 300 nightly |
| go-fuzz | nightly 03:41, own paths | fuzz | pool | No | up to 20 |
| perf-smoke | PR on `test/perf/**`, push | perf-smoke | hosted arm64 | No | up to 45 |
| net-2vm | PR on `test/net/**`, push | two-vm (hub 4 CPU/4 GiB, node 2 CPU/2 GiB) | pool | Yes | up to 75 |
| restore-drill | monthly (1st), own paths | restore-drill (source VM then clean VM, 6 GiB, 4 CPU each) | pool | Yes | up to 180 |
| apps-gate-all | weekly Monday, PR on its paths | plan, signatures, gate (matrix), report, issue | per matrix | Some | up to 150 |
| security-nightly | 02:23 daily, every 6 h timestamp, PR on its paths | update checks, build, secureboot-sign, battery x3, installer, tuf, publish and more (about 19 jobs) | hosted on purpose (a home machine never vouches for a release) | Hosted KVM | per job 10 to 150 |
| ci-apps | PR, queue, nightly 06:47 (listed in section 1 above; also informational) | validate, plan, gate or gate-kvm | pool or hosted | gate-kvm only | 6 and up |

### Schedules, releases and others (never on a PR)

| Workflow | Runs when | What it does | Runner |
|---|---|---|---|
| nightly | 04:17 UTC daily | calls `battery` three times: Debian x86 up to T10, Debian vm-do up to T10, Ubuntu 26.04 hedge up to T5 | caller's choice (pool when trusted) |
| test-all | manual | dispatches every workflow on a ref and summarises (up to 350 min) | hosted |
| app-factory, app-refresh, catalogue-publish | nightly | build, verify, publish Market app images and catalogue | hosted |
| changes-collect | nightly 05:23 | writes `CHANGELOG.md` and `STATUS.md` from `changes/` fragments | hosted |
| dev-build, dev-update, dev-android | schedule, push to main, after other runs | publish dev update channel and Android dev build | hosted |
| release, release-android, release-ios, desktop-release | manual or tags | signed release path, store builds | hosted, `macos-26` |

All cron times are UTC.

## 2. How a job picks its runner (the routing trick)

Almost every `runs-on` is an expression with the same shape, so one switch moves the whole CI between rented and own machines:

```
runs-on: ${{ (vars.KVM_RUNNER == 'on' && (event is push/schedule/dispatch/merge_group
                                      || PR from this same repo))
             && ["self-hosted","onemind-kvm"]  ||  'ubuntu-24.04' }}
```

- Repository variables seen today: `KVM_RUNNER=on`, `MQ_RUNNER=on`, `LOCAL_RUNNER=off`, `LOCAL_GATE=off`. Setting `KVM_RUNNER` off sends everything back to GitHub-hosted runners with no file edit.
- Fork PRs never get a self-hosted runner (they could run code on our machines). Only same-repo PRs and trusted events do.
- Labels on the 12 online standing droplet runners: `self-hosted, Linux, X64, onemind-local, onemind-mq, onemind-kvm` (one runner carries all three pool labels, so one pool serves the whole CI). The 6 R530 VM runners carry only `onemind-r530`, so today they take no `onemind-kvm` work (UNVERIFIED whether that is deliberate; file 03 covers it).
- Still on rented runners: ARM64 (`ubuntu-24.04-arm`, 3 image or rauc builds), `macos-26` for iOS, the 6 `ci-core` test shards, the browsers firefox and webkit, and anything in `security-nightly`.
- One runner takes one job at a time. A job that finds every runner busy just waits ("queued"). Queue wait is therefore the hidden extra cost on a busy day.

## 3. The job graph of one full pull-request run

Draft PRs skip nearly everything (`!github.event.pull_request.draft`). A ready PR touching `os/**` starts, all at the same second, these workflows: ci, hygiene, ci-core, ci-dashboard, ci-ui, ci-sdk, ci-onemindd, ci-deploy, ci-mobile, ci-apps, e2e, cli-packages, brand, site, ui-quality, xr-emulator, net-mesh, reproducible, image, and the merge-gate (which starts last and waits).

```
PR opened / pushed
 |
 +-- ci: docs-classify -> lint, unit, changes, dco, mqtt-bridge, rauc-build x2       (small, minutes)
 +-- hygiene, brand, site, ci-ui, ci-dashboard, ci-sdk, ci-onemindd, cli-packages, e2e
 +-- ci-core: plan -> test sqlite x6 + test-postgresql (matrix); image (Docker build)
 +-- ci-deploy: deploy-lint | compose-e2e | e2e-systemd (parallel)
 +-- ci-mobile: typecheck+jest -> Android APK | iOS build
 +-- ui-quality: build -> browsers x3 -> visual
 +-- net-mesh: mesh-config | mesh-vm       reproducible: repro (twice, 37 min)
 |
 +-- image                                        <- the big one
 |     scope (what changed? which legs?)  [0 min]
 |       |
 |       +-- image x3: x86_64-efi, vm (pool), arm64-efi (hosted arm)   30 to 47 min each
 |       |      trial (nightly, main push, or dispatch only) needs image
 |       +-- smoke x4 legs: firstboot, rollback, powercut, bootlock    50 to 77 min each
 |       |      -> smoke-gate (checks every case ran exactly once)
 |       +-- battery x5 legs (battery.yml, calls in parallel):
 |       |      boot 69 to 85, tests 97 to 100, secureboot 1/2/3 at 56 to 70 each
 |       |      -> battery-secureboot-gate
 |       +-- cloud (proxmox)    48 to 50 min
 |       +-- installer          80 min
 |       +-- dataenc (manual dispatch only)
 |
 +-- merge-gate: starts after all, polls every 30 s, passes when no blocking run is red/pending
```

Facts behind the graph:

- `smoke`, `battery`, `cloud` and `installer` depend only on `scope`, not on `image` or on each other. Each leg builds its own root filesystem and tools image. This was a founder decision on 2026-12-02 because a serial chain took about 4 h 45 min (PR #1458, run 46965171641) and held merges for hours. The cost: the same rootfs is built about 10 times per run, but the cache (section 7) makes later builds cheaper.
- Measured full image run on a PR (47825380849): 14 KVM jobs ran at once, none waited (queue wait 0 min, pool was free), total 102 minutes wall-clock, about 14 runners times 40 to 100 minutes. On the main-push run (47808269786) wall-clock was 98 minutes.
- Scope reduction (`scripts/ci-image-scope.py`): a PR touching only `core/`, `dashboard/`, `ui/src/`, `apps/`, `sdk/` gets `os=false` and runs only the smoke legs and e2e. Doc-only PRs run lint and unit on hosted runners and report success in seconds ("docs fast lane").
- Path filters keep `image` away from PRs that change only update guides, ceremony records or their unit tests (`!os/update/*.md` and similar).

## 4. The KVM legs: what each does and what its guests ask for

**The harness gives every QEMU guest the same shape.** `test/qemu/run-tests.py` starts `qemu-system-x86_64` with `-accel kvm`, `-smp 4`, `-m 3072` (3 GiB), a virtio disk from the fixture build, a read-only bundles disk, a user-mode network with one forwarded port, a watchdog device and a serial console that the test reads. `ONEMIND_QEMU_MEM` can raise memory (the memory-pressure test sets 8192 MiB). The board layout gives the guest disk a size of 32 GiB (`os/boards/x86_64-efi/layout.yaml`: ESP 1, system A 10, system B 10, recovery 1, data about 9 GiB; the disk file is sparse, so only used blocks cost space). Other harness sizes: installer target disk 40 GiB and 3 GiB RAM; cloud tests 4 GiB RAM, 4 CPUs; encrypted-data tests grow the disk to 48 GiB and 64/80 GiB (sparse); Secure Boot guests 3 GiB, 4 CPUs plus emulated firmware variables. The host also needs room for Docker layers, the rootfs tar (a few GiB) and the artifacts (up to about 14 GiB for the vm image artifact: see section 7).

| Leg (name in the run) | One plain line of what it does | Guests (UNVERIFIED count where unsure) | Measured min |
|---|---|---|---|
| smoke / firstboot | First boot F0-F4 and 60+ follow-on cases: setup wizard, networking, services, k3s, dashboard-time budgets; one VM, many reboots | 1 VM, 4 CPU, 3 GiB | 59 to 74 |
| smoke / rollback | Install a good update, a bad one, go back to the previous slot (RB0-RB4) | 1 VM | 52 to 64 |
| smoke / powercut | Cut power in the first minute, corrupt k3s state, repair (F26-F39) | 1 VM | 61 to 77 |
| smoke / bootlock | GRUB boot-menu lock B1-B6 (needs GRUB-route fixtures, 36 min to build) | 1 VM | 50 to 62 |
| battery / boot | Fixtures plus first boot (F0-F4) and a port scan from a second VM (FW1-FW4) | 2 VMs for the scan | 69 to 85 |
| battery / tests | T1-T11 (first boot, signature checks, good and bad updates, kernel panic, hang plus watchdog, power cut mid-write), then data-disk failure TD1-TD3 and NAS TN0-TN2; one VM and one disk, cannot be split | 1 VM | 97 to 100 |
| battery / secureboot 1, 2, 3 | Secure Boot SB1-SB9 (key enrolment, tampering), UKI flows U1-U5, rescue system RS1-RS5; each SB case boots a fresh disk copy | 1 VM at a time | 56 to 70 each |
| cloud (proxmox) | Build the cloud disk image and test C0-C6 (cloud-init, first boot, node list) | 1 VM, 4 GiB | 48 to 50 |
| installer | Build the USB installer stick, install onto a 40 GiB blank disk (I1-I5, I7), then the Secure Boot enrolment and signed stick (I6, I8) | 1 to 2 VMs, 3 GiB | 80 |
| image x3 | Assemble an image per board: x86_64-efi, vm, arm64-efi; no boot | none | 13 to 47 |
| dataenc (dispatch) | Encrypted data partition tests E1-E9, ES1-ES3, F46, R1-R2 | 1 VM, disk grown to 48 to 80 GiB | up to 120 limit |
| reproducible | Build the OS root twice with no cache and compare bytes | none (CPU and disk heavy) | 37 |
| net-mesh / mesh-vm and net-2vm | Hub and node cloud VMs prove the mesh and that no packet goes to Tailscale | 2 VMs (4 CPU/4 GiB, 2 CPU/2 GiB) | 15, up to 75 |
| restore-drill (monthly) | Build a box, back up, destroy, restore on a clean VM in under 60 minutes | 2 VMs one after the other, 4 CPU, 6 GiB | up to 180 |
| ci-apps gate-kvm | Boot each changed Market app in a VM | per app | 6 and up |

**KVM legs (summary list):** smoke firstboot, rollback, powercut, bootlock; battery boot, tests, secureboot-1, secureboot-2, secureboot-3; cloud (proxmox); installer; dataenc (manual); plus mesh-vm, two-vm, restore-drill, gate-kvm. Nightly adds the T10 batteries (x86_64-efi, vm-do) and the Ubuntu hedge (T5, GRUB route). Tier 3 (manual `full=true` only): vm-do and arm64-efi batteries, clouds aws, azure, gcp, hetzner, and the rpi5 image (structure check, no boot).

Secure Boot split, from `test/qemu/battery_legs.py` (balanced by measured minutes, base cost 38.7 min per leg for checkout, rootfs 22, tools, SB image 15.5):

| SB leg | Units | Cases minutes |
|---|---|---|
| 1 | SB1-SB5, SB9, rescue RS | 32.5 |
| 2 | SB6, SB7, SB8, U5 | 33.7 |
| 3 | U1+U2 chain, U3+U4 chain | 28.5 |

The smoke legs follow the same pattern (`test/qemu/smoke_legs.py`): firstboot about 53 min expected, rollback with print 51, powercut 55, bootlock 50; serial was 133 min.

## 5. Required versus informational

| Class | Items |
|---|---|
| Required by GitHub branch protection on `main` | `dco`, `hygiene`, `lint`, `unit`, `merge-gate`. Admin enforcement is on; `strict` (must be up to date) is off in the API. Reviews required: none in settings; the Opus review is a project rule. |
| Required in practice through merge-gate (blocking) | Every other workflow on the commit not in the informational list: ci-core, image (all legs), ci-onemindd, ci-sdk, ci-dashboard, ci-ui, ci-deploy, ci-mobile, e2e, reproducible, net-mesh (blocking since D-044), ui-quality and so on. A skipped run counts as passing. |
| Informational (in `scripts/ci-gate.py` INFORMATIONAL) | api-fuzz, go-fuzz, perf-smoke, security-nightly, net-2vm, apps-gate-all, restore-drill, and ci-apps (founder 2026-12-02: app gates never hold OS merges). |
| Non-blocking inside a blocking workflow | The rescue-system step (RS1-RS5) is `continue-on-error` until its first green run; ui-quality visual re-checks and cancelled label re-checks can show red without a code problem. |

The gate polls every 30 s (settle 45 s) and ignores runs older than 300 s relative to its own start, so a draft-to-ready push does not pass on stale "skipped" results.

## 6. The single-leg proof pattern

`image.yml` has a manual input:

```
only: all | firstboot | rollback | powercut | bootlock
      | battery-boot | battery-tests | battery-secureboot-1 | -2 | -3
```

Run it with `gh workflow run image.yml --ref <branch> -f only=<leg>`.

- With `only=<leg>` the `scope` job narrows the matrices to that one leg. No image, cloud, installer, dataenc or tier 3 jobs run, and the aggregate gate jobs are skipped. One runner, 50 to 100 minutes, instead of 14.
- Why it exists (founder, 2026-12-04): a full run is about 14 runner-slots for 100 minutes. When one area is red (say powercut), re-running everything blocks the pool and starves other trains. The project rule "train is not a debugger" says prove new boot cases and fixes on single-leg runs first, then put the fix in a small train.
- The legs are the exact legs of the full run (same list in `smoke_legs.py` and `battery_legs.py`), so a green single leg means the same thing as that leg in the full run. `python3 -I test/qemu/battery_legs.py check` and `smoke_legs.py check` (run by the unit job) prove legs equal the pre-registered case list; the gates fail if a case is missing or ran twice.
- A flaky job is rerun with "re-run failed jobs" on the same run; it is never re-pushed.

## 7. Caching and artifacts

| What | How | Size seen |
|---|---|---|
| BuildKit layer cache for rootfs and tools images | `os/rootfs/buildx-cache.sh` adds `type=gha,scope=<name>` to every `docker buildx build`. Runs on push, nightly and dispatch write it (`BUILDX_CACHE_WRITE`); PR runs read only, so they cannot push main's layers out. Needs `crazy-max/ghaction-github-runtime` or the cache silently does nothing. | GitHub cache holds 246 entries, about 10.1 GB, at the repo's 10 GB cap |
| Local build cache on our machines | optional `BUILDX_CACHE=<dir>` (`type=local`); swapped in only on success, old copy kept 6 h | per machine, UNVERIFIED |
| No cache by design | the reproducible check (builds twice from nothing); the Ubuntu leg with a live archive (`SNAPSHOT=none`) | n/a |
| Artifacts between jobs | Legs do not pass files to each other (each rebuilds). Artifacts are for results: `results.json`, trimmed serial logs (0 MB shown, text), and the gates read `smoke-*` and `battery-*` artifacts to prove every case ran. Retention: 14 days (image), 30 days (battery), 90 (restore-drill). `trial` downloads the `image-*` artifacts. | image-vm 13.4 GB, trial x86 7.9 GB, x86_64-efi image 5.4 GB, installer 5.8 GB, cloud-proxmox 3.9 GB, arm64 3.9 GB, trial arm 2.1 GB (as reported by the API for run 47808269786) |
| Disk cleanup | hosted runners delete dotnet, android, ghc, CodeQL to free space; self-hosted runners skip it and use `deploy/ci/own-r530-output.sh` to hand output back | |
| Other | `cache: false` for Go modules on reused hosts (net, drill, mesh jobs) so a stale module cache cannot hide a bug | |

## 8. Concurrency: what cancels, what queues

Rule used by almost every workflow:

```
group: <workflow>-${{ pull_request ? github.ref : github.run_id }}
cancel-in-progress: ${{ pull_request }}
```

| Situation | Result |
|---|---|
| New push to the same PR | the old run of that PR is cancelled; each workflow cancels its own old run |
| Two different PRs | never cancel each other (different refs); they compete for runners |
| Push to main, nightly, manual dispatch | own group (run id): never cancelled |
| Push to `release/next` | cancels the older release/next run (branch retired 2026-12-04) |
| battery.yml called by image | group includes board, leg, part and `shard`, and differs from the caller's group (so the called workflow never cancels its own caller, and legs never cancel each other) |
| ci-core on PR | grouped by PR number |
| ui-quality | label events (`labeled`/`unlabeled`) get a run-id group so a label change does not cancel the main run |
| security-nightly | group `security-channel` (or per PR), `cancel-in-progress: false`: queues, never cancelled, one release path at a time |
| release, app-factory, app-refresh, catalogue-publish, changes-collect, dev-*, desktop-release | fixed group, `cancel-in-progress: false`: runs queue one after another |
| merge-gate | group by PR number or SHA; cancels on a new PR push |

Operating effect (from CLAUDE.md "How work lands"): while a train is landing, the coordinator cancels lower-priority runs (drafts, informational app gates) to keep runners for it. Changing the base of many PRs at once starts a run on each, so unneeded ones are cancelled by hand. A PR run costs the runner pool a lot every push, so pushing small fixes into a running train is discouraged: rerun the failed job, put clean-up in the next train.

Timeouts are the second control: per-job `timeout-minutes` (for example smoke 120, cloud and installer 150, battery 240, merge-gate 330, api-fuzz 45 on PR but 300 nightly) stop a hung guest from holding a runner forever. The harness also has a fail-fast watcher (`test/qemu/failfast.py`) that aborts on a kernel panic or a failed OneMind unit instead of waiting out the 15 to 30 minute inner timeouts.

## Open items

- Typical minutes are single samples from 2 to 3 runs, not averages. UNVERIFIED as a long-run mean; file 03 or a follow-up should aggregate the last 30 runs.
- Queue wait was 0 min in the sampled runs because the pool was idle; behavior under 3 to 5 trains at once is not measured here.
- ci-desktop, tailscale-build, ci-mobile timings on a busy day: not sampled.
- Peak RAM and disk actually used per runner during a leg was not measured (no host telemetry in the logs read).
