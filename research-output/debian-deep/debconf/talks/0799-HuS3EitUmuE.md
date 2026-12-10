<!-- SPDX-License-Identifier: Apache-2.0 -->
# Salsa CI - Debian Pipeline for Developers

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=HuS3EitUmuE |
| Event and speaker | DebConf (the chair says Tuesday 23 July, third day; the recording's archive address says DebConf19). The speaker is introduced with a name heard as "Augustin Henze" (spelling UNCERTAIN), a member of the Salsa CI team. |
| Length | 38 minutes |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — a ready-made list of the standard Debian quality checks for a .deb package, and proof that the recipe runs outside Debian's own servers |

## The answer first

Salsa CI is a shared test recipe for Debian packages. Add one small file to a package's repository and every change is built and then checked by Debian's standard tools, in minutes, before anything is uploaded.

For OneMind the gift is the checklist itself. Our own .deb packages should pass the same six checks Debian developers use: autopkgtest, lintian, piuparts, reprotest, a hardening check of the build log, and a clean build. The recipe is plain Debian tools, so we can run the same steps in our GitHub Actions CI.

## What the talk says

- [00:37] The problem: a Debian maintainer learns that a package is broken only after uploading it. Feedback takes hours, up to a day for all processor types and all tests.
- [02:22] In practice you have to break the distribution to find out. Running everything on your own machine is possible but nobody does it when they look after more than a few packages.
- [03:42] "Continuous integration" (CI) means every change is built and tested automatically, as early as possible. Salsa is Debian's GitLab server; its CI feature is what makes this possible.
- [04:25] A personal story: his first package was a flight simulator he needed while learning to fly a quadcopter for his thesis. He tested it carefully by hand at first. Years later, no longer using it, he only checked that it built. Manual testing fades; automatic testing does not.
- [07:01] Benefits he lists: a reviewer can look at the patch and trust the test results; a contributor who copies the repository gets the same test setup; no more "works on my machine"; repetitive work goes away; new people join more easily.
- [08:43] What the team makes: a recipe, not magic. It is scripts that run the ordinary Debian tools the way you would by hand, kept as general as possible. Newcomers can read it as living documentation of how Debian builds and tests a package.
- [10:10] Goal: catch problems before the package reaches the archive. For a small Python or Perl package the answer comes in about five to eight minutes; a little later [12:33] he says the whole pipeline takes more than eight minutes for a regular Python package.
- [11:31] The pipeline has two stages. Stage one is a full build, at the time only for x86 PCs, with arm64 planned. Stage two runs test jobs side by side: autopkgtest (runs the package's own tests against the installed package), a build log hardening check (the talk only describes it; Debian's tool for this is blhc, our reading; it reads the build log to check that security hardening options were used), lintian (checks a package against Debian's rules), piuparts (tests install, upgrade and removal on a clean system), reprotest (builds twice under different conditions to see if the result is identical), and one more build-related job whose name was not clear.
- [12:44] Every job runs in a clean environment with only the needed dependencies. It is based on Docker images. Shared runners (the machines that do the work) were added by the Salsa administrators about eight months earlier.
- [13:55] Setup: one file in the repository that includes two addresses, one for the job definitions and one for the pipeline that uses them.
- [15:10] Plans: more processor types. A sponsor (heard as "Packet") gave arm64 machines. They also want to use Debian's "porterboxes" (machines developers can log in to for rarer processor types) as runners, using a new GitLab runner type.
- [16:07] More plans: test each change by the original authors against Debian and tell them when it breaks; open a merge request automatically when a new upstream release appears (code written, not yet live); add some of the checks the archive team does by hand.
- [18:32] Use at the time: roughly 400–500 source packages on Salsa. He was told that Kali Linux uses it on about 500 projects.
- [18:32] An honest note on maturity: it worked while the team tested only its own packages, then broke when other people started using it, and was running again by the time of the talk.
- [19:21] Weak spots: the documentation assumes you already know GitLab CI.
- [21:34] Questions. Only the git-buildpackage repository layout is supported; pristine-tar is not required. Building all packages that depend on yours needs GitLab's multi-project pipelines, then a paid-only feature; the team asked GitLab to open it, as GitLab did earlier with the "include" feature.
- [26:22] Live demo: copy a package's repository, point the CI setting at the recipe file, commit, and the pipeline starts.
- [32:11] The built .deb files can be downloaded from the pipeline. With upload-by-tag proposals, a maintainer could build, test and upload without any Debian tools on their own computer.
- [33:22] It works outside Salsa: Kali runs it on GitLab.com. A variable selects the Debian release to build against (stable, testing, unstable and so on).
- [34:26] Docker causes some test failures. For autopkgtest the team already switched from Docker to LXC (system containers), as Debian's own test service uses, which fixed about ten issues. The runners are physical machines, so tests needing extra privileges are possible.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run lintian on every OneMind .deb in CI and fail on errors | Take | Our own .deb packages, CI | lintian is one of the pipeline's standard jobs. It is a cheap check that catches wrong permissions, missing fields and licence file problems (our note on what it catches). Debian-native. |
| Add a piuparts job: install, upgrade from the previous version, remove and purge each OneMind .deb on a clean trixie | Take | Our own .deb packages, kits | Our packages are baked into a read-only image and also shipped in add-on kits. A package that fails to upgrade cleanly is exactly the bug that surfaces on a live box. |
| Give each OneMind .deb a small autopkgtest (a "does it start and answer" test against the installed package) | Adapt | Our own .deb packages, QEMU battery | Tests the package as installed, not the source tree. Can run inside our existing QEMU lab; autopkgtest has a QEMU mode. (our note) |
| Add reprotest and diffoscope to the package build | Adapt | Reproducible build, SBOM | We already compare two image builds. Doing it per package shows which package breaks reproducibility. diffoscope is not named in the talk; it and reprotest are listed as a gap in our native-gaps research. (our note) |
| Add blhc on package build logs | Take | Security hardening | A small CI job. Confirms our compiled packages (C, C++) use Debian's hardening flags. The tool name is our reading of the talk's description. (our note) |
| Reuse the Salsa CI recipe itself | Adapt | CI | It is GitLab-only and we are on GitHub Actions. Copy the steps and the job list, not the file. Read the recipe as the reference for exact commands. (our note) |
| Automatic "new upstream version" pull requests for packages we carry | Watch | Our forked packages, Market images | Still an idea in 2019. Check what exists now before building our own. (our note) |
| Run autopkgtest in a system container or VM, not Docker | Take | Test lab | The team's own experience: moving autopkgtest off Docker fixed about ten issues in a row. We have QEMU, which isolates more fully. (our note on QEMU) |

## Debian packages, tools and commands named

- Salsa — Debian's GitLab server.
- Salsa CI pipeline — the shared recipe; a Debian team project.
- GitLab CI, shared runners, "include" feature, multi-project pipelines, custom runner types — GitLab features.
- autopkgtest — as-installed package tests; a Debian tool.
- lintian — package policy checker; a Debian tool.
- piuparts — install, upgrade, removal tester; a Debian tool.
- reprotest — reproducibility tester; a Debian tool.
- blhc — build log hardening check; a Debian tool. The talk describes the job but does not say this name; UNCERTAIN.
- git-buildpackage (gbp) — the only repository layout supported at the time.
- pristine-tar — exact tarball storage; optional for the pipeline.
- Docker, LXC — container systems used to run the jobs.
- Debian CI — Debian's own autopkgtest service, named for comparison.
- porterboxes — Debian developer machines for rarer processor types.
- Kali Linux — a Debian derivative using the pipeline.
- crrcsim (heard as "CRRCC") and miniupnpd — packages named as examples.

## Open questions and things to verify

- Speaker name spelling is UNCERTAIN.
- The job list was garbled in one place: a job heard as "build, ICs" could not be identified. UNCERTAIN.
- The GitLab runner type was heard as "generic executors"; the usual term is custom executor. UNCERTAIN.
- The sponsor name "Packet" and the numbers (400–500 packages, 500 Kali projects, eight-minute runs) are as heard and from 2019.
- What the pipeline looks like today (more jobs, arm64, other repository layouts, dependent-package builds) must be checked in the current Salsa CI documentation. (our note)
- Does OneMind already run lintian or piuparts on its .deb packages? I did not find them in the image build folders on a quick look; our native-gaps research lists these tools as available. Confirm before opening an issue. (our note)
- How do we test packages for arm64 boards without real-board runners? The talk's answer (sponsored arm64 machines) does not transfer; emulated arm64 in QEMU is our likely route. (our note)

## One line from the talk

"you have to break the distribution if you want to test your package"
