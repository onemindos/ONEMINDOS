<!-- SPDX-License-Identifier: Apache-2.0 -->
# Quickly Test Your Kernel with GitLab CI

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ZbtPQRdPaCs |
| Event and speaker | Speaker given as "Ellen" with a surname the speech-to-text spells several ways (UNCERTAIN); says they work at Collabora on KernelCI and were on the Debian EFI team. The archive link in the transcript header points to DebConf24 (2024). |
| Length | 34 min |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — one good testing habit (merge only when green); tools are kernel-specific and GitLab-based |

## The answer first
The talk shows how Linux kernel developers can run ready-made test pipelines on GitLab before sending patches. OneMind uses GitHub Actions, so the tools do not carry over. The useful idea is the "always green before merge" culture and booting in a virtual machine. We already do that with our QEMU batteries.

## What the talk says
- [01:50] GitLab CI crash course. A pipeline is a YAML file with jobs grouped in stages. Runners pick up jobs. A pipeline file can live in your repo, in another repo, or at a URL, so you can reuse other people's pipelines.
- [06:15] Debian's Salsa CI team ships a ready pipeline for packages: build, Lintian, reproducible-build check (reprotest), autopkgtest, a build-log scanner, and one more tool the transcript spells "PewParts" (UNCERTAIN, likely piuparts).
- [07:35] Kernel work today: patches go by email, are reviewed, merged, and some hidden CI finds regressions later. Reports can be noisy, so people ignore them, and nobody knows if tests ran.
- [11:00] Proposed flow: test your patch on your own CI first, and merge only if every test is green. This removes the need for bisecting and complex reporting, and helps newcomers.
- [14:30] DRM CI (graphics) lives in the kernel tree. It builds containers, kernels and the IGT test tool, then runs on real boards in labs. It works only on the freedesktop GitLab. Software-only drivers run in a virtual machine.
- [20:10] Media CI (cameras and video) is kept outside the tree. It focuses on static checks (checkpatch, several compilers, docs) and virtual-machine tests using fake devices through virtme (a QEMU wrapper).
- [23:10] Her own proposal, "KCI GitLab", is a generic base that works on any GitLab (posted as a kernel patch on 28 February, now at version 2). It does containers, checkpatch, smatch, docs and builds for several architectures. Planned: more static checks, connection to hardware labs, kselftest and KUnit, and the KCIDB results database.
- [31:15] DRM CI reaches real boards because its runners hold the access keys to the labs, and jobs are sent to them with runner tags.
- [27:30] Debian kernel packaging: Ben's 2022 post describes adding Salsa CI to the kernel package; the missing piece is runtime tests in virtual machines.
- [32:20] An audience member (not the speaker) said Salsa's shared runners handle QEMU poorly, so running a virtual machine is very slow, and kernel packaging CI would need other runners.

## What OneMind should do with it
| Action | Verdict | Part of our OS | Why |
|---|---|---|---|
| Keep "merge only when all checks are green" | Take | CI on GitHub Actions, landing rules | The talk's strongest idea; it matches our existing landing rule (our note) |
| (our note) Add runtime boot tests inside QEMU for kernel and image changes; use self-hosted runners because slow shared runners hurt | Adapt | QEMU boot batteries T1-T5, self-hosted runners | Follows the audience point that shared runners run virtual machines slowly |
| (our note) Watch KernelCI and LAVA labs for later real-board testing of Pi 5 and Jetson | Watch | Hardware lab, no real-board tests yet | The talk shows labs reached through tagged runners; a path to automated board tests |
| (our note) Borrow the Salsa CI package checks (Lintian, reprotest, autopkgtest) for our own .deb packages | Adapt | Own .deb packages, reproducible builds | The talk lists these as ready-made checks; we would run them on GitHub Actions instead |

## Debian packages, tools and commands named
- Salsa CI pipeline, lintian, reprotest, autopkgtest, piuparts (UNCERTAIN: "PewParts" in transcript)
- DRM CI, Media CI
- QEMU, virtme (UNCERTAIN: "vrtme" in transcript)
- checkpatch, smatch
- IGT GPU Tools, kselftest, KUnit
- KernelCI, KCIDB, LAVA
- GitLab runner

## One line from the talk
"merged only if all tests are green"
