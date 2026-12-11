<!-- SPDX-License-Identifier: Apache-2.0 -->
# Salsa CI BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=OffPEMVlgDg |
| Event and speaker | DebConf23 (from the talk's archive link; the host welcomes people to "DebConf India"). Session led by Santiago Ruano Rincón, introduced by Hector. |
| Length | 37 minutes |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — Debian's own package CI; we use GitHub Actions, but the ideas (test reverse dependencies, build twice, keep signing keys out of CI) carry over |

## The answer first

Salsa CI is the ready-made test pipeline that Debian packagers switch on in Debian's GitLab (Salsa): every push builds the package and runs Debian's checks before anything is uploaded. The session is an open Q&A on its news and gaps: arm64 runs, a "build twice" check, and early work on testing the packages that depend on yours.

For OneMind, which uses GitHub Actions, the tool itself is not ours. The best idea to borrow: when we change a shared piece (a library, our Go daemon's API, the gateway), also build and test the things that depend on it, in the same pipeline. Second: run Debian's standard package checks on our own .deb files, which our CI does not do today (our note, checked in the workflow files).

## What the talk says

- [00:25] Santiago says this is a BoF (open discussion), not a talk. Salsa is Debian's GitLab; Salsa CI is a framework that builds and tests packages on every push, before upload to the archive.
- [01:20] His reason for caring: early on, an untested patch he uploaded to a package in every Debian system left developers' machines unable to boot. CI is meant to stop that.
- [02:09] Credits: the project founders are less active, and he is the most active maintainer now. The Salsa admins (a separate team) run the shared machines, and users often mix the two teams up.
- [03:12] News: full arm64 pipelines (builds and autopkgtest, Debian's after-install tests) are now possible. The aptly job, which makes a temporary package repository for later jobs, now exports its details as variables. A manual, off-by-default job checks that a package can be built twice in a row.
- [04:14] RISC-V support is waiting on GitLab's runner to support it officially; they already have a board. s390x and IBM POWER could be added if someone gives hardware.
- [04:53] Priorities: better tests for Salsa CI itself, fixing artifact size limits between jobs, and making the first "extract source" job better, possibly by using sbuild (Debian's clean-room build tool) instead of dpkg-buildpackage directly.
- [06:43] Testing reverse dependencies (packages that depend on yours): gpsd already does this. Santiago shows his own approach on omniORB, with child pipelines that build and autopkgtest three main dependent packages, one of which depends on another. GitLab's child pipeline limits make the second level hard.
- [10:16] A user says turning on Salsa CI took one line, where setting up the same in GitHub Actions took days. Asked why its autopkgtest runs faster than Debian's central CI (ci.debian.net), Santiago does not know; the setup copies ci.debian.net's configuration but runs on different machines.
- [11:44] Kernel testing: someone wants kernel changes built and boot-tested before merge. Santiago says that would need autopkgtest with a QEMU virtual machine, which the shared runners cannot do, so it needs a dedicated runner.
- [13:45] For dependent-package tests, the pipeline uses the packages it just built first, then fills the rest from the archive.
- [16:00] Salsa CI is just a set of GitLab CI templates focused on Debian packages, included from a YAML file. Images exist for every supported release, and older ones, so you can pick which release to test on.
- [17:51] Auto-upload after CI passes: some work exists but is not integrated. A participant argues signing keys must not live on CI runners and suggests signing the Git commit on your own computer, so the private key never leaves it. Santiago says it is possible and that someone built a version, but it is not integrated, and he does not recall the details.
- [19:30] Where it runs: shared runners managed by the Salsa admins, on Google's cloud as far as he knows; a separate arm64 runner sponsored by Equinix and Arm that each project can switch on.
- [20:54] A participant (possibly Andreas, UNCERTAIN) asks whether his package-update tool should create a CI config file in packages. Santiago prefers the config in a file in the Git repo, because it is visible and controlled, over hidden project settings.
- [23:10] The cloud team builds disk images in Salsa CI and hits the artifact size limit, set by the Salsa admins to avoid overuse.
- [24:13] Triggering tests for all 50+ dependents of a library is not possible yet; he wants hand-picked dependents and the option to switch off the extra tests to save shared resources. Teams that mass-commit to many packages should skip CI on those pushes.
- [29:47] autopkgtest's QEMU isolation (tests in a throwaway VM) is not available on the shared runners. Builds use ccache (a compile cache) to speed up small changes.
- [31:44] From the chat: Phil wrote a script that sets the CI config file path through the GitLab API, so enabling CI needs no commit and avoids a mass rebuild.
- [33:48] He shows how to switch on the arm64 runner in a project's CI settings and agrees to document it.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| When a shared piece changes, also build and test what depends on it in the same CI run | Adapt | CI (GitHub Actions), Go daemon, gateway, SDK | The reverse-dependency idea from the talk; catches breakage before merge. (our note) |
| Run lintian, piuparts and autopkgtest on our own .deb packages in CI | Adapt | Our own .deb packages, cli-packages workflow | Our CI builds .debs but does not run Debian's standard checks. Salsa CI is built around Debian's package checks; the talk itself does not list piuparts. (our note) |
| Check that our .deb packages build twice in a row; keep our image-level build-twice-and-compare | Adapt | Our own .deb packages; image build, reproducible workflow | Salsa CI's optional job only checks that a package can be built two times in a row (clean step works); it does not compare results. Our reproducible workflow already goes further for the root file system (our note). |
| Keep signing keys off CI runners; sign on a trusted machine or hardware key | Take (we already do this) | Release signing, TUF, Secure Boot keys | Matches a participant's advice in the talk; our YubiKey ceremony and release.yml gating are the local side (our note). |
| Keep VM-based tests (QEMU) on dedicated self-hosted runners | Take (we already do this) | Testing (QEMU T1-T5), R530 runners | The talk notes shared cloud runners cannot run QEMU-isolated tests; our battery uses self-hosted runners. |
| Keep CI config in the repo, not in hidden settings | Take | CI | Visible and reviewable, as Santiago prefers. |
| Adopt Salsa CI itself | Not for us | — | We are on GitHub; only useful if we ever upload packages to Debian. |

## Debian packages, tools and commands named

- Salsa / Salsa CI — Debian's GitLab and its packaging CI templates.
- GitLab CI, gitlab-runner — the CI system and its job runner.
- autopkgtest (and its QEMU mode) — Debian's after-install tests; QEMU mode not available on shared runners.
- aptly — tool that makes a package repository; used inside the pipeline.
- sbuild, dpkg-buildpackage — package build tools.
- ci.debian.net (debci) — Debian's central autopkgtest service.
- ccache — compile cache.
- gpsd, omniORB, Tango, PyTango — example packages for reverse-dependency tests.
- Lintian — package checker, mentioned as part of a packaging tool's routine.
- gbp.conf (git-buildpackage) — mentioned as a file people avoid in debian/.
- routine-update — a participant's package-update tool (heard as "router and update", UNCERTAIN; the person is possibly Andreas).

## Open questions and things to verify

- The session is from 2023. RISC-V support was expected "in October" of that year once GitLab shipped a helper image; check current status. (our note)
- Whether reverse-dependency testing and auto-upload were later merged into Salsa CI is not stated.
- The founders' names ("Iñaki and Agustin"), the intern ("Enoc Cajada") and "ODX"/"Odix" are speech-to-text guesses (UNCERTAIN).
- Before adding piuparts or autopkgtest to our CI, check how our .debs are installed (inside the image, not by apt on a live box) so the checks test what matters. (our note)

## One line from the talk

"It was like a one line change." (an audience member, on enabling Salsa CI)
