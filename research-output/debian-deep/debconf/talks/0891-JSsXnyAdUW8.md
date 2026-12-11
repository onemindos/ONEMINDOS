<!-- SPDX-License-Identifier: Apache-2.0 -->
# Salsa CI Debian Pipeline for Developers

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=JSsXnyAdUW8 |
| Event and speaker | DebConf19, day 3 (23 July 2019, said in the talk); speaker introduced as "Augustin Henze" (name as heard, UNCERTAIN) |
| Length | 37 min |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a ready-made recipe that builds and tests a Debian package on every push; directly useful for our own .deb packages |

## The answer first
Salsa CI is a shared set of pipeline recipes that build a Debian package and run the standard quality checks on every push, before anything reaches the archive. OneMind builds its own .deb packages on GitHub Actions, so we can copy the list of checks (not the tool itself) and run them on our self-hosted runners.

## What the talk says
- [00:37] The problem: normally you learn a package is broken only after upload, and feedback can take hours or a day. Few maintainers run all tests locally for every package.
- [03:42] Continuous integration (CI) means building and testing each change automatically and early. [07:14] It also lets a reviewer judge only the patch, and [07:51] gives contributors the same neutral test setup in their own fork.
- [08:43] The Salsa CI team ships plain recipes built from normal Debian tools, with no hidden magic, so newcomers can read it as documentation of how Debian builds and tests.
- [11:31] The pipeline has two stages: a full build (all and any architectures; x86 only at that time, arm64 planned thanks to a hosting sponsor), then test jobs. Jobs named: autopkgtest, lintian, piuparts, reprotest (reproducibility), plus build-log and hardening checks (the exact job names are garbled in the transcript, UNCERTAIN). A regular Python package takes more than eight minutes in the whole pipeline [12:33]; the speaker also says five to eight minutes for a Python or Perl module [10:54].
- [12:57] Jobs run in Docker images on shared GitLab runners. In Q&A [35:15] the speaker says autopkgtest had moved from Docker to LXC, as Debian CI does, which fixed about ten issues; runners are bare metal.
- [13:55] To enable it, a package adds one small file with two included URLs: one for job definitions and one for the pipeline [14:37]. A live demo [26:25] forks a package and starts the pipeline.
- [15:10] Plans: more architectures (maybe via Debian porter boxes), automatic merge requests when upstream releases a new version, more checks such as archive-side checks, better documentation. Reverse-dependency testing needs a GitLab feature that was not open source at the time [23:08].
- [32:11] In the Q&A a Debian developer notes the built .deb files can be downloaded as artifacts and tested by hand, so a contributor could test and upload without Debian tools on their own machine; the speaker says he has tried this.
- [33:33] It works outside Salsa (a Kali Linux team uses it on a different GitLab). It can target stable, testing or backports through a variable. Only the git-buildpackage layout was supported then.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add lintian, piuparts, autopkgtest and reprotest jobs to the CI that builds our own .deb packages | Adapt | CI on GitHub Actions, our .deb packages | Same checks, our runners; reprotest supports our reproducible-image goal (our note) |
| Reuse the Salsa CI job definitions as a reference, or run them on a private GitLab if we ever need it | Watch | CI | Our house CI is GitHub Actions; the talk says the recipes are plain scripts of Debian tools, so they can be read and ported |
| Run piuparts (install, upgrade, remove, purge in a clean chroot) on each of our packages (our note; the talk only names piuparts as a job) | Take | Testing, our .deb packages | Catches broken maintainer scripts before an image build or RAUC update |

## Debian packages, tools and commands named
- autopkgtest, lintian, piuparts, reprotest
- git-buildpackage (gbp), pristine-tar (not required)
- Debian CI (uses LXC for tests)
- GitLab CI, Salsa (Debian GitLab), Docker, LXC
- Debian suites: unstable, testing, stable, backports, experimental
- Salsa CI team pipeline file (two included URLs)

## One line from the talk
"It's not magic."
