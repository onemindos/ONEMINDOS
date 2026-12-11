<!-- SPDX-License-Identifier: Apache-2.0 -->
# Salsa and Salsa-CI BoF – how the two teams could collaborate and provide a perfect platform for Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=O-xapgZECE4 |
| Event and speaker | DebConf19 (from the archive link). Speakers: the session lead (named "Otto" by another speaker; he maintains the MariaDB and Galera packages) and a Salsa CI team member (named "Agustin"/"Augustin"). Full names not stated in the talk. |
| Length | 45 |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — gives a ready, standard list of quality checks for our own .deb packages; the rest is Debian team politics |

## The answer first
This BoF (an open discussion session) is about Debian's GitLab server, Salsa, and the Salsa CI pipeline that runs
standard checks on every push of a Debian package. For OneMind the useful part is the checklist itself: build,
lintian, autopkgtest, reprotest, blhc (build-log hardening check) and piuparts. Our own .deb packages
today get only a simple "install and run" smoke test. The single most useful thing: run the same Salsa CI
style checks (at least lintian, piuparts and autopkgtest) on every OneMind .deb in our GitHub Actions CI.

## What the talk says
- [00:12] Debian has slowly standardised: packaging on dh (debhelper's short command), version control on
  Git, and now repository hosting on Salsa. A modern GitLab platform makes contributing easier for newcomers.
- [01:20] Built-in CI (continuous integration: automatic build and test on every push) is a big gain. The lead
  points to his earlier talk on using it for MariaDB packaging.
- [02:04] Salsa went into beta in December 2017; Salsa CI has been used for about a year. Both are popular.
- [03:05] Salsa is run by the Salsa admins team (three people); Salsa CI is a separate team. The lead thinks
  they should be one team, as their goals are the same.
- [04:22] Salsa CI is described as a recipe: one YAML file you include in your package repository. It aims to
  cover the most common needs so maintainers do not each write their own setup.
- [05:38] Each push runs a pipeline: build, then lintian (package checker), autopkgtest (the package's own
  tests run against the installed package), reprotest (builds twice under different conditions to check
  reproducibility), build-log hardening flag check, and piuparts (tests install, upgrade and removal; the
  transcript has "pure parts", so this name is UNCERTAIN). The speaker counts about five tests.
- [07:23] Documentation lives in the salsa-ci-team project README on Salsa, and the Salsa wiki page. Salsa
  admins have an email alias and a support repository; the Salsa CI team has no mailing list yet.
- [09:24] A public mailing list for Salsa CI was promised in principle; it is tracked as bug 905581.
- [10:52] A remote question: GitLab CI runs in Docker containers without systemd, so service files and
  reboots cannot be tested properly. Answer: autopkgtest is now run inside LXC containers (a fuller system
  container) inside the runner, using the same script as Debian's official CI, so services under systemd work; the speaker was not sure about reboot tests.
- [13:56] Multi-machine tests (for example a three-node Galera cluster) are not built in, but a custom job
  is just a shell script, so you can start several containers yourself.
- [17:08] Demo: the CI file goes in the debian/ folder, not the top level, and simply includes two files from
  the Salsa CI project. It takes about five minutes to enable. Few people in the room had it on.
- [19:04] Running autopkgtest on every push means the official Debian CI should not fail after upload.
- [20:11] Salsa CI goals: catch problems before the archive, test in a shared reproducible setup, ease
  newcomers. Plans: other architectures (arm64 runners from a sponsor, picked by GitLab runner "tags"),
  test upstream commits against Debian, and open merge requests automatically on new upstream releases.
- [25:28] More CI means more runner time and disk for the admins. Google donates cloud credit (said to be about
  24,000 a year, with only about 4,000 used), so resources are not the limit; admin people are.
- [24:07] arm64 runners are tagged by architecture but are not shared globally; each project must enable them,
  because the Salsa CI team are not Salsa admins.
- [28:04] Debian policy does not require Git or Salsa, or any version control.
- [31:17] Salsa does not check upstream by itself: use uscan or tracker.debian.org. Automatic merge requests for
  new upstream releases are only an idea, not working yet.
- [33:40] git-buildpackage tags each upload (for example a debian/<version> tag), but only by habit.
- [39:57] Debian uses GitLab Community Edition on principle (open source only), not because of money.
- [43:01] Catching problems early means fewer broken uploads and less load on official builders.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run lintian on every OneMind .deb in CI | Take | Our .deb packages, GitHub Actions | Standard Debian checker; our CLI .deb gets only an install smoke test today (our note) |
| Run piuparts (install, upgrade, purge) on our .debs | Take | Our .deb packages, update path | We ship upgrades; piuparts catches broken upgrade and removal scripts (our note) |
| Add autopkgtest tests (debian/tests) to our own packages, run in a container with systemd | Adapt | Go daemon, gateway packages | Lets us test that services start under systemd, the gap the talk describes for plain Docker |
| Reuse the Salsa CI job list as the template, rewritten for GitHub Actions | Adapt | CI | Debian native first: copy Debian's standard set instead of inventing our own (our note) |
| Keep the reproducible build gate; consider reprotest for single .debs | Watch | Image build | We already do this for the rootfs (two builds compared byte for byte) (our note) |
| Multi-node test jobs (shell-scripted containers or VMs) | Watch | k3s hub/worker, NATS, mesh tests | Same idea as the Galera cluster example; we already have net-2vm and mesh jobs (our note) |
| Moving to Salsa / GitLab | Not for us | — | We are on GitHub; only the check list transfers |

## Debian packages, tools and commands named
- debhelper (dh) — standard packaging helper — Debian tool
- Salsa — Debian's GitLab instance — Debian service
- Salsa CI pipeline — include-able GitLab CI recipe for packages — Debian team project
- lintian — package policy checker — in Debian
- autopkgtest — runs a package's tests on the installed package — in Debian; also used by Debian CI (ci.debian.net)
- reprotest — reproducibility check by building twice — in Debian
- blhc — build-log hardening check (talk says "hardening checks") — UNCERTAIN on exact tool name in the talk
- piuparts — install/upgrade/remove tester — in Debian (heard as "pure parts"; UNCERTAIN)
- LXC — system containers used for autopkgtest — in Debian
- uscan — finds new upstream versions — in Debian (devscripts)
- tracker.debian.org — package status site — Debian service
- git-buildpackage (gbp) — Git workflow for packaging, tags uploads — in Debian
- GitLab Community Edition, Docker, Travis CI — outside tools mentioned

## Open questions and things to verify
- The talk is from 2019. Salsa CI has changed a lot since (more jobs, more architectures); check its current
  job list before copying (our note).
- Whether piuparts and autopkgtest-in-LXC run well on GitHub-hosted runners or need our self-hosted R530 runner.
- The exact hardening tool name was not clearly heard; "hardening check flags" most likely means blhc. UNCERTAIN.
- The cloud credit numbers (24,000 and 4,000, or "15%") were given loosely and are not consistent. UNCERTAIN.
- Speaker names come only from the conversation ("Otto", "Augustin", "Chris", "Phil", "Inaki", "Robby"). UNCERTAIN spellings.

## One line from the talk
"The idea is catching the bugs before they arrive into the archive."
