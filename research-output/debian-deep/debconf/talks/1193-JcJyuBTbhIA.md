<!-- SPDX-License-Identifier: Apache-2.0 -->
# debci hacking for fun and profit

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=JcJyuBTbhIA |
| Event and speaker | DebConf16 (from the archive link). Speaker not named in the talk; he says he maintains debci and works for Linaro. |
| Length | 39 min |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — shows how Debian runs package tests at scale and that debci can test only your own packages |

## The answer first
This is a hands-on session (a "BoF", an open discussion), not a lecture. The maintainer of debci, the system behind ci.debian.net, shows how to run it locally and asks for helpers.
For OneMind the key point: debci can be run privately for a short allow-list of packages, so a derivative can test only its own .debs.
Most useful step: give each OneMind .deb an autopkgtest (a test that runs against the installed package) first. Run it straight with autopkgtest in CI. A private debci only makes sense later, when we have many packages.

## What the talk says
- [00:00] Framed as a feedback session to recruit contributors. He is nearly the only debci maintainer. Martin Pitt (autopkgtest maintainer, Ubuntu) and a 2014 Summer of Code student, Brandon Fairchild, have helped a lot (name spelling UNCERTAIN).
- [01:26] debci is a continuous integration (CI, automatic testing on every change) system for Debian and derivatives. Its backends run autopkgtest today, but a new backend could run anything.
- [02:00] A separate session that week covers writing package tests. This one is about the machines that run them.
- [03:18] The source tree has a "hacking" guide for running a local instance. The main dependency is RabbitMQ, a message broker (a post office that passes jobs between the master and the workers).
- [04:40] A Procfile, run by the tool foreman, starts each piece: a web server, one or more workers that run tests, a collector that gathers results, and an indexer that builds the web pages.
- [06:15] Config is any .conf file in a config directory. He sets several CPU architectures and a "fake" backend that makes up results, handy when working on the web UI.
- [08:25] A news feed (RSS) only reports when a package changes status (pass to fail or back), so it stays quiet. He spotted a broken Ruby upload this way when its reverse dependencies failed.
- [09:36] An allow-list (he says "whitelist") limits which packages are tested. If the file is executable, its output is used, so the list can be built on the fly (for example, by maintainer).
- [12:01] Real-world failure: a package kept failing because apt-cacher-ng, the download cache on the workers, did not handle newly added signature files for upstream sources.
- [12:49] Ways to use it: full CI as Debian does; only the web UI over autopkgtest data, as Ubuntu does; a subset of packages for a derivative or team; build-and-test on each commit if packages sit in a repository.
- [13:59] For a single developer, debci is overkill; run autopkgtest directly. debci's plus is that it makes the test environment for you (an LXC container via a setup command; QEMU not supported then).
- [16:14] Asked about using it for full archive rebuilds: no big reason not to. Each test request names a distribution and architecture, and a custom distribution can map to its own apt sources.
- [18:31] Known issues: a scheduler bug sometimes skips packages; no self-service re-run yet (he re-runs on request over IRC); limited SSH accounts are an option. The queue is first-in-first-out, though RabbitMQ supports priorities.
- [20:46] A Munin instance (graphs of system health) shows queue sizes. A gcc or libc upload retests nearly everything. arm64 has two Linaro boards that cannot keep up. amd64 runs on ten Amazon EC2 machines.
- [27:44] Gating: Ubuntu blocks migration on autopkgtest results. Debian plans the same; debci already emits britney hints (britney is the tool that moves packages to testing) but must block only regressions, not packages that always failed.
- [28:46] He packaged debci as a .deb and upgraded the Debian-hosted master through backports with apt, but Debian's sysadmin team does not give everyone root, so he must learn to run the master as a normal user. He admits the "package it as a .deb" route may have been the wrong assumption.
- [33:10] He sets up the Amazon workers and master with Chef, using his own small tool (name "Shake", UNCERTAIN) that pushes Chef recipes without a Chef server, and rehearses it first in Vagrant VMs. Debian's sysadmins use Puppet, which complicates a move.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add an autopkgtest (debian/tests/control) to each of our own .deb packages (our note) | Take | Our .deb packages, CI | Talk says running autopkgtest directly is the right size for a small team. I found no autopkgtest in the repo. |
| Run autopkgtest in GitHub Actions against our pinned snapshot sources, in a QEMU or LXC testbed (our note) | Adapt | CI, self-hosted runners | Same idea as debci's managed testbeds, without running a full service |
| Only alert when a test result changes, not on every failure | Take | CI alerts, hardware lab | His status-change feed stays quiet and still catches breakage |
| Block a release only on regressions, not on tests that always failed | Take | CVE/test gate before a RAUC bundle ships | Same lesson as Debian's britney gating plan |
| Private debci with an allow-list of our packages | Watch | Package CI, later | Worth it only once we have many packages and several architectures |
| Use a local apt cache on test runners (apt-cacher-ng or similar) | Adapt | CI runners | Speeds tests, but the talk shows a cache can cause its own odd failures |

## Debian packages, tools and commands named
- debci — Debian's CI system that runs package tests — packaged in Debian (talk says he ships it as a .deb, through backports)
- autopkgtest — runs a package's own tests against the installed package — Debian tool
- rabbitmq-server — message broker between debci master and workers — talk does not say
- foreman — starts the processes listed in a Procfile — talk does not say
- apt-cacher-ng — caching proxy for package downloads — talk does not say
- lxc — containers used as test environments — talk does not say
- qemu — virtual machines; not yet a debci backend then — talk does not say
- munin — monitoring graphs — talk does not say
- britney — Debian release tool that moves packages to testing — Debian infrastructure
- chef — configuration management; talk says the Chef server is not in Debian
- vagrant — throwaway VMs for trying a setup — talk does not say
- Shake (UNCERTAIN name) — speaker's tool to run Chef without a server
- DDPO and the package tracker — Debian web pages that show CI results per maintainer

## Open questions and things to verify
- The talk is from 2016. Since then debci gained new backends and Debian now uses autopkgtest results in testing migration (our note). Check current debci docs before planning.
- QEMU support in debci did not exist then. Check whether it does now (our note), since our tests are QEMU-based.
- Name of the speaker's Chef tool ("Shake") and the student's surname are UNCERTAIN from the transcript.
- Whether a private debci fits GitHub Actions at all, or whether plain autopkgtest plus our own reporting is enough (our note: likely the latter for now).
- How to test our packages on arm64 when even Debian struggled with too few arm64 machines.
- Whether debci's status-change feed idea exists as a plug-in for GitHub Actions, or we must build it (our note).
- How long a full retest takes when a base package changes; the talk shows queues spike but gives no hours.
- Whether our Dell R530 lab could host a small autopkgtest runner pool, as Debian used cloud machines (our note).
- Which LXC versus QEMU testbed suits packages that touch boot, TPM or systemd units (our note: QEMU).

## One line from the talk
"Just using auto package test directly is just fine."
