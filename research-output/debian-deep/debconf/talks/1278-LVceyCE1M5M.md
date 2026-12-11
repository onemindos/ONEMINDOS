<!-- SPDX-License-Identifier: Apache-2.0 -->
# Continuous Delivery of Debian packages

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=LVceyCE1M5M |
| Event and speaker | DebConf15 (2015, per the archive link); introduced as "Michael Bokop" in the transcript (probably Michael Prokop, UNCERTAIN, see open questions) |
| Length | 45 |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — a field-tested recipe for building, testing and shipping our own .deb packages automatically; many lessons map straight onto our CI |

## The answer first
The talk shows how a company moved from hand-built "golden images" to a pipeline where every git push becomes a tested Debian package in an apt repository, ready to ship with a plain apt upgrade.
For OneMind the value is the checklist: everything from version control, built in clean throwaway environments, checked by lintian, piuparts and autopkgtest, local mirrors of every outside dependency, rebuild everything for each release, never trust a flaky test.
The single most useful thing to do: add a package QA stage to our CI for every OneMind .deb (lintian, piuparts install/upgrade/remove, autopkgtest), wired into GitHub Actions.

## What the talk says
- [00:17] Terms: continuous integration is taken as known; continuous deployment means shipping as soon as the QA checks pass; continuous delivery means releasing when someone decides it is useful (a business decision). The talk is about the last one.
- [01:02] Why: bugs cost more the later they are found. Goals are independence from any one machine, room to grow from 5 to 500 people, reproducible builds years later, and predictable build and fix times with metrics.
- [03:17] The starting pain at his company: golden images that took long to rebuild and had to be re-sent for one small change, unknown build machines, developers uploading their own binaries, code freezes during releases, and more and more diverging customer images.
- [04:34] A first fix (uploading source packages to a build service) helped a little, but developers still had to hand-write changelogs and pick version numbers.
- [05:14] The target workflow: developers only do git commit and git review. Jenkins (a CI server) builds packages for each review and makes custom PPAs (small apt repositories) so the developer can install and test. Reviewers approve, the change lands on master.
- [07:18] For product releases a "release dashboard" creates branches, tags and changelog entries automatically, runs acceptance tests, and QA decides. Customers just run apt-get update and upgrade.
- [08:18] Principles: Debian packages and repositories for everything, no exceptions; only what is in version control can reach the product; no manual changes to systems (Puppet and Ansible manage them); automated changelog and version numbers; automated release and hotfix branches; Vagrant VMs for any released version, with base boxes built daily.
- [10:29] Master is always releasable, so there are no code freezes; releases live on separate branches. Only fast-forward history, no merges.
- [10:57] Speed-ups: building in tmpfs (RAM disk), eatmydata (skips slow disk syncs) and ccache. Dashboards hide Jenkins detail. Code review (Gerrit) spreads knowledge and helps new people.
- [12:41] jenkins-debian-glue: glue that joins existing Debian tools instead of inventing new ones, so any part can be swapped. Started 2011, MIT licence, mostly shell, over 25 contributors.
- [16:19] It uses cowbuilder/pbuilder for clean builds, supports git and Subversion, manages repositories with reprepro (and a simple tool heard as "freight", UNCERTAIN), and runs QA tools: piuparts, lintian, autopkgtest, perlcritic, shellcheck, checkbashisms and Python style checks, reporting as TAP and JUnit for Jenkins.
- [17:06] Users named include the Grml project, PostgreSQL (builds for all supported versions and distributions), LLVM, Kamailio and Wikimedia.
- [18:21] Three standard jobs: "source" makes the source package from version control and writes the changelog from git history (git-dch from git-buildpackage); "binaries" builds once per architecture and distribution and updates the repo; "piuparts" tests install, upgrade and removal.
- [21:12] autopkgtest runs automatically when a package has a debian/tests directory. Example pipeline: review, unit tests, source build, binary builds, piuparts, publish to repo, apt install.
- [22:32] With 50 to 100 packages and many jobs each, define jobs as YAML text in git with Jenkins Job Builder (from OpenStack), reviewed like code.
- [24:01] Lessons: developer needs differ from distribution needs, so contribute back to Debian; diverse reviewers improve quality; code review needs a remote-work culture; GitHub, CPAN, PyPI, RubyGems and others went down in production, so keep local mirrors of every outside dependency (also faster and allows staging).
- [26:27] More lessons: infrastructure as code; same time zone and NTP everywhere; beware the trap where broken build scripts break the system that would deliver the fix; test configuration changes; a rebuild later may differ from today's system, so test the config management too (Serverspec, Test Kitchen and similar).
- [28:23] Tips: rebuild all packages for every release, never reuse old binaries; use mr (myrepos) for many repos; put the CD system in monitoring; keep metrics outside Jenkins; Gerrit has an offline command-line client; a "verified" job checks the CI itself works.
- [31:31] Anti-patterns: manual SSH changes; flaky tests (people stop trusting them, so a new QA tool must pass everywhere before it becomes mandatory); polling and cron instead of push triggers; hand-configured "snowflake" machines; tools with unparseable output; checklists instead of automation; hard-coded IP addresses and host names; rebuilding the same artifact at each stage instead of build once, reuse; no notifications.
- [34:55] Unsolved: build order between dependent packages; Debian had no "test depends"; frequent apt hash-sum mismatches while mirrors update; piuparts once passed by removing the very package it tested.
- [37:36] Q&A: a Debian OpenStack maintainer asks for help packaging Gerrit (dozens of Java packages, plus its build tool Buck) so Debian could host Gerrit-based review on top of dgit. Dashboards are home-made. Someone says a plan for test dependencies is agreed but not yet built. Packages are signed by trusted keys on the build infrastructure, not by people. The speaker plans to package jenkins-debian-glue in Debian.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add a package QA stage for every OneMind .deb: lintian, piuparts (install, upgrade, remove), autopkgtest via debian/tests | Take | Our own .deb packages, CI | The talk's core QA set; a quick search of our CI found none of these tools yet |
| Build packages in clean throwaway roots (sbuild or pbuilder style) with eatmydata and tmpfs for speed | Adapt | CI on GitHub Actions and self-hosted runners | Clean builds give reproducibility; the speed tricks matter on our runners (our note: sbuild with unshare mode needs no root) |
| Keep local mirrors of every outside source (Debian snapshot, Go, Python, container images) and stage updates | Take — partly done | Image build, offline packs | We already pin snapshot.debian.org; the talk says mirror everything, which also fits offline field boxes |
| Rebuild everything for each release; never reuse binaries from an older release | Take | Release process, SBOM | Picks up policy and toolchain changes; keeps the SBOM honest |
| Build once, promote the same artifact through tests to release | Take | Image and RAUC bundle pipeline | Avoids "tested one thing, shipped another"; fits signed bundles and TUF metadata (our note) |
| Make a new test mandatory only after it passes everywhere; treat flaky tests as bugs | Take | QEMU batteries T1-T5, CI | Matches our house rule of rerunning flakes, never weakening tests |
| Signing by a key on build infrastructure | Adapt | Update signing, TUF | Fine for dev repos; for releases we keep offline YubiKey keys and only delegate online keys (our note) |
| jenkins-debian-glue and Gerrit themselves | Not for us | — | We use GitHub Actions and pull requests; take the ideas, not the tools |

## Debian packages, tools and commands named
- jenkins-debian-glue — scripts tying Jenkins to Debian package builds — speaker planned to package it in Debian
- Jenkins (formerly Hudson) — CI server — not stated as in Debian
- Jenkins Job Builder — jobs as YAML in git — from OpenStack
- cowbuilder, pbuilder, cowdancer — clean-room builders — Debian tools
- sbuild, debuild, dpkg-buildpackage — other build tools listed as alternatives
- git-buildpackage (git-dch) — changelog from git history
- reprepro — apt repository manager
- dput — upload tool
- piuparts — install, upgrade, removal tester
- lintian — Debian package checker
- autopkgtest — runs tests in debian/tests
- perlcritic, shellcheck, checkbashisms — code checkers
- eatmydata, ccache, tmpfs — build speed-ups
- mr (myrepos) — manage many repositories
- Vagrant, Puppet, Ansible, Chef, Serverspec, Test Kitchen — test VMs and config management
- Gerrit and its command-line client (heard as "Gertty", UNCERTAIN) — code review
- Grml (heard as "Grimmel") — a project the speaker says hosts its tools and packages with jenkins-debian-glue

## Open questions and things to verify
- Speaker name: the introduction is heard as "Michael Bokop"; the Grml connection suggests Michael Prokop, but the talk does not say so. UNCERTAIN.
- "Frite" is probably the freight repository tool. UNCERTAIN.
- Test dependencies: since 2015, autopkgtest's debian/tests/control has its own Depends field; check whether this solves the gap he describes (our note).
- Hash-sum mismatch errors: Debian later added by-hash repository support, which should reduce this (our note; verify).
- Is jenkins-debian-glue in Debian today? The talk only says it was planned.
- For OneMind: do we build .debs in CI now, and where do they publish? Check before choosing between reprepro, aptly or a static repo.

## One line from the talk
"Only what's under version control matters."
