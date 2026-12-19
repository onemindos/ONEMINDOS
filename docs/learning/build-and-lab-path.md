<!-- SPDX-License-Identifier: Apache-2.0 -->
# The build and lab path: where each stage of OneMind runs, now and later

**Ties to:** epic [#2454](https://github.com/onemindos/ONEMINDOS/issues/2454) (P1, founder decision 2026-12-19). It
changes no decision in [`docs/DECISIONS.md`](../DECISIONS.md). For background read [CI capacity](ci-capacity.md)
(what a runner and the 20-job limit are) and [lesson 06](06-image-building-on-our-hardware.md) (how the image is
built).

## The short version
Testing is the bottleneck now, not coding. In the week of Dec 12 to 19, 73 pull requests were opened and 41 merged.
A full image test run took 3.5 to 8.7 hours on the R530 and about 2.5 hours on GitHub's machines. So we move the
heavy tests to GitHub's machines now, measure for two weeks, buy hardware only where the numbers say so, and later
build at home again, with one build recipe that runs on all of them.

## Words used here
- **CI (continuous integration):** the robot that builds and tests every change before it can merge.
- **Runner:** one machine that runs one CI job. **GitHub-hosted** runners are GitHub's own machines, lent per job.
  **Self-hosted** runners are our machines (the R530's VMs) that GitHub sends jobs to.
- **Image:** the finished OneMind OS disk that a box boots. **Fixtures:** ready-made test disks built from the image,
  so the tests do not have to build them again.
- **Boot test (QEMU):** starting the image in a virtual machine and checking what it does, step by step, with
  pass and fail rules written down before the test was run ("pre-registered criteria", `test/qemu/CRITERIA*.md`).
- **Leg:** one slice of a long test suite that runs on its own runner, side by side with the other slices.
- **Merge queue:** the last line before `main`; a change is tested there together with what landed just before it.
- **Reproducible build:** two machines building the same source get the same bytes. That is how a home build can
  prove that GitHub's image was not tampered with.

## Why GitHub-hosted first
- **Speed.** On the R530 the disks are the limit. Copying a fixture set took 15 to 29 minutes there against 4 to 8
  on GitHub, and building the fixtures took 40 to 64 minutes against 16 to 17. (Measured from real runs; the job-by-job
  table is in the step 1 map, a comment on #2454.)
- **Cost.** GitHub-hosted standard runners are free and unlimited in minutes for a public repository like ours.
- **The limit that remains** is how many jobs run at once: 20 for the whole organisation on GitHub Free, 60 on
  GitHub Team. One full image run needs about 11 at its peak, so two at once already queue. That is why the first
  checkbox of Phase A is the founder's choice about GitHub Team.

## Why not GitHub only, forever
OneMind is about owning your own stack (sovereign ownership). If GitHub or the internet goes away, development must
go on. So the rule is **one build recipe that runs anywhere**: the same `make` targets build and test the image on
GitHub's runners, on our own build box, and one day on a OneMind hub. Release images are rebuilt at home and signed
offline with the YubiKeys, whoever built them first.

## The three phases and their checkpoints

### Phase A: GitHub first (now to about Jan 2, 2027)
What happens:
1. The founder decides about GitHub Team (60 jobs at once instead of 20).
2. Map the image test chain: every job, what it waits for, its time on GitHub vs the R530, what can be split or
   reused. Done on 2026-12-19.
3. Move the main, nightly and train image runs to GitHub-hosted runners, and lift the R530's "one leg at a time"
   limits there (they were for the R530's disks, but slowed GitHub's runs too). PR #2455.
4. Speed-ups, one small measured PR each: reuse fixtures across runs when nothing they are built from changed,
   rebalance the Secure Boot legs, more build threads, and on pull requests run only the tests the change can affect
   (the full suite still runs in the merge queue and every night).
5. The data-failure tests (TD1 to TD3) are split only if the founder approves a dated change to their written rules.
   Today the rules say they run last, on the same disk and virtual machine as the other tests.
6. Keep a local build path: one R530 runner under its own label, with an overnight build on a schedule the founder
   approves.
7. Take the R530 out of CI once the same tests pass on GitHub. Its runner VMs are stopped, not deleted.
8. This lesson.

Targets to measure: an answer on a pull request in 15 to 30 minutes, a full run in 30 to 45 minutes, plus the queue
wait and how often a test fails for no real reason (a "flaky" failure).

**Checkpoint, Phase A is done when:** the same tests pass on GitHub's runners, the R530 is out of CI, and two weeks
of timings are measured.

### Phase B: buy what the data says (around Jan 2, 2027)
What happens:
1. The founder decides, from the measured timings and that day's prices, on the lab hands (PiKVM, a Raspberry Pi 5,
   a UPS, a 10 GbE switch), a NAS (N5 Pro) and the daily hub (Framework Desktop, Ryzen AI Max+ 395, 128 GB).
2. Size a local build box from the measured build-step times: a 16-core Ryzen 9950X box or a 32-core Threadripper
   9970X, bought when memory prices ease. Or no box, if the numbers say GitHub is enough.
3. Plan new homes for the jobs the R530 still does locally: lab control, the fast-lane preview hub, the update server,
   MeshCentral and the remote-access gateway.

**Checkpoint, Phase B is done when:** the buy list is approved, the build box is sized (or found not needed), and
every local R530 job has a planned new home.

### Phase C: local-first (after the Phase B hardware arrives)
What happens:
1. Reproducible builds: a home build makes the same image bytes as GitHub's.
2. Nightly and release builds run on the home build box; GitHub's runners keep the pull-request checks and take the
   overflow.
3. Every release image is rebuilt at home and compared before the offline YubiKey signing.
4. The R530 retires once its jobs have new homes and the backups are proven.
5. Product follow-up: the OneMind hub serves (and later builds) images for the home's own devices, offline.

**Checkpoint, Phase C is done when:** a release built at home matches GitHub's image and is signed offline, and the
R530 is retired.

## Every stage, and which machine runs it

| # | Stage | Phase A (now) | Later |
|---|---|---|---|
| 1 | Writing code | Mac, Orca workspaces | Mac Studio |
| 2 | Quick checks (lint, unit tests) | GitHub-hosted | same |
| 3 | App tests | GitHub-hosted | same |
| 4 | OS image builds | GitHub-hosted | home build box for nightly and release |
| 5 | Virtual boot tests | GitHub-hosted | GitHub-hosted plus the home build box |
| 6 | Local build path | one R530 runner, overnight | home build box |
| 7 | Fast-lane preview hub | R530 VM | build box or hub |
| 8 | Nightly build and update server | built on GitHub, served from the R530 | build box and NAS |
| 9 | ARM builds and tests | GitHub ARM runner | plus a Mac Studio ARM VM and real Pi 5s |
| 10 | Real hardware tests | R530 lab control (network reinstall, MeshCentral, Intel AMT) | PiKVM and Pi 5 as hands; lab control on a small box or the NAS |
| 11 | Native apps | GitHub-hosted (Linux, Windows, Android, macOS) | Apple signing on the Mac Studio |
| 12 | Release signing | offline laptop and YubiKeys | same, after a home rebuild check |
| 13 | Release hosting | parked (Cloudflare R2 plan, #2079) | later the hub |
| 14 | Backups and artifacts | R530 storage | NAS |
| 15 | Daily-use hub | Latitude (Release 1) | Framework Desktop (Ryzen AI Max+ 395, 128 GB) |
| 16 | Local AI | Mac Studio | plus the Framework Desktop (Ryzen AI Max+ 395, 128 GB) |
| 17 | Power and remote control | none | UPS, PiKVM, 10 GbE switch |
| 18 | R530 | local jobs only | retired |

How to read it: everything that only needs a fast, clean machine for an hour (stages 2 to 5) goes to GitHub now.
Everything that needs our own hardware, our own keys or our own network (stages 6, 7, 10, 12, 14) stays at home.
"Later" moves the heavy builds home too, once a machine is bought that is actually faster than GitHub's.

## Where the time goes in one image run (2026-12-19)
Measured on PR #2450's run (GitHub-hosted, before PR #2455):

| Step | Minutes |
|---|---|
| Build the system files once (rootfs, from cache) | 4 |
| Build the test disks (fixtures) | 28 |
| Boot leg: first boot and firewall | 38 |
| Tests leg: T0 to T5, then the data-failure tests TD1 to TD3 | 79 |
| Whole run, start to end | 154 |

The tests leg waited for the boot leg because of a limit meant for the R530. Without that wait the run should take
about 111 minutes (4 + 28 + 79). The tests leg itself is now the longest pole: T4 (19 min), T5 (19 min) and TD1 to
TD3 (21 min). Splitting it further touches the written rules of the data-failure tests, which is why that waits for
the founder.

## Check yourself
1. Why does a full image run on GitHub still queue, even though GitHub's minutes are free for us?
2. What does "one build recipe that runs anywhere" protect us from?
3. Why can the data-failure tests not simply be moved to their own runner?
4. Which stages stay at home even in Phase A, and why?
5. What has to be true before the R530 retires?
