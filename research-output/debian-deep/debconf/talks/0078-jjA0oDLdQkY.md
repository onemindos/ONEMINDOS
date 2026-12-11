<!-- SPDX-License-Identifier: Apache-2.0 -->
# Using Debusine to pre-test your unstable uploads

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=jjA0oDLdQkY |
| Event and speaker | DebConf25 (the speaker and the archive link say so). Speaker: Colin Watson, Debian developer since 2001, working with Freexian (a Debian services company that runs the Extended LTS project) |
| Length | 50 minutes |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — Debusine now aims to be an integrated way to build, distribute and maintain a Debian-based distribution, with signing workers, apt repos with snapshots and reverse-dependency testing; that is our own-repo problem, solved Debian-natively |

## The answer first

Debusine is a Debian-made factory for .deb packages (usine is French for factory). Developers send a package to it, and it builds it, runs the normal checks, then tests every package that depends on it, all before anything reaches Debian.
Its goal has grown into a full platform for running a Debian-based distribution: build workers, signing workers that can keep keys in a hardware security module, apt repositories with a time-travel snapshot feature, and cloud scaling. It is in Debian and GPL-licensed.
For OneMind (our note), the single most useful step: evaluate Debusine (self-hosted on our lab server) as the home of our own apt repository and .deb builds, before we invest more in a home-made reprepro setup.

## What the talk says

- [01:00] Today's usual practice: build, run Salsa CI (Debian's GitLab pipeline), maybe try experimental, then upload to unstable. Most of the room admitted to having broken another package with an upload.
- [02:40] Debian's distribution-wide checks run only after upload, and there is only one unstable and one experimental, shared by about a thousand developers. Debusine lets you run large experiments privately, without fear of breaking others, then commit if it works.
- [04:07] The goal is now an integrated solution to build, distribute and maintain a Debian-based distribution, driven by Freexian's Extended LTS work (security support for old Debian releases up to 10 years) and meant to suit Debian derivatives too.
- [05:39] Funded by Freexian and by Germany's Sovereign Tech Fund (for 2024); over 6,000 hours of work. Two instances: one for Debian developers and maintainers (login through Salsa) and one at Freexian for ELTS and paying customers.
- [07:04] Beyond single-repository CI, it can run autopkgtests (Debian's installed-package tests) of every reverse dependency (packages that depend on yours). Planned: rebuilding all reverse dependencies, single-stage like the ratt tool or multi-stage for big transitions, and tracking regressions against a baseline.
- [08:43] dput-ng (an upload tool) can send uploads to Debusine. For ELTS, Debusine is the official builder: the developer signs the source, Debusine signs the binaries and uploads.
- [09:28] Signing: separate signing workers hold keys, either software-encrypted for low-value keys or in hardware security modules for important ones (heard as "UBHSMs", probably YubiHSM; UNCERTAIN). This was needed for Secure Boot signed bootloaders once Debian 10 "buster" moved to ELTS.
- [09:58] Apt repository hosting ("PPAs", maybe to be called personal Debian archives) is newly underway: it can already mirror and republish a repository with snapshots. tag2upload (making uploads from a signed Git tag) does not yet work well together with Debusine; integration is being discussed.
- [12:26] Bursty load is handled by pools of cloud workers scaled with the task queue (Amazon EC2 and Hetzner Cloud so far) and S3-compatible object storage. The core assumes no cloud; with about 1 TB of files, self-hosting is still cheaper for them.
- [14:53] Developed openly on Salsa, plain GPL, no contributor agreement; Python web code with full type hints and 100% branch unit-test coverage. Packaged in Debian and run in production on Debian stable; most users only need the client package.
- [16:09] Building blocks: workspaces (containers with access rules and expiry, which can inherit from each other; private "experiment" workspaces), artifacts (a group of files plus metadata, stored once by hash), collections (for example a suite of packages, or an archive of suites), work requests (one task such as sbuild or autopkgtest) and workflows (many tasks with ordering).
- [22:11] Tasks run on external workers in a sandbox (an isolated space): unshare for light jobs, Incus containers or VMs, or QEMU VMs. The "Debian pipeline" workflow builds, runs single-package checks, distribution-wide checks and can upload to Debian at the end after you sign.
- [25:04] Live demo: an upload creates a tree of jobs that test each reverse dependency; the final step waits for the developer's signature or can be cancelled. A private experiment workspace with a template that cannot upload to Debian is created in a few commands.
- [32:52] Apt demo: point apt at Debusine's mirror of the ELTS buster archive, then ask for the archive as it was at any past moment; apt picks the older package version. Like snapshot.debian.org, usable with debbisect. Older snapshots are kept only for ELTS for now.
- [37:18] Q&A: Git sources are not stored yet but the model allows it; workers are amd64 and arm64 only for now, more architectures need hardware [41:44]; the model is generic (Debian-specific parts are namespaced) but the team has no RPM or Arch expertise and would only add it if customers asked [42:29]; a team member hopes it becomes Debian's official CI and build system [43:53].
- [46:41] Storage control: expiry is fairly aggressive; artifacts are kept only by explicit expiry, by a collection that references them, or by relations from other artifacts. A bug had recently left about 2 TB unexpired, and usage reporting exists only for instance administrators, with workspace-owner reports still to come.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Evaluate a self-hosted Debusine as our own apt repo and .deb builder | Adapt | Own apt repo (llama.cpp, whisper.cpp rebuilds, our .debs), kits | Debian-native, built for derivatives; our plan currently names reprepro (our note) |
| Use Debusine's YubiHSM-style signing workers as a model for package and kit signing | Watch | Key ceremony, signed kits, Secure Boot signing | Keys stay in hardware and signing is a separate worker; same idea as our YubiKey ceremony (our note) |
| Use its snapshot-at-any-date apt feature for our own repo | Watch | Reproducible image builds, rollback of kits | We pin snapshot.debian.org for Debian; our own repo needs the same time travel |
| Run the reverse-dependency autopkgtest idea on our snapshot bumps | Adapt | security-nightly pipeline, QEMU battery | When Debian packages move, test our .debs that depend on them before release (our note) |
| Sandbox build and test jobs with unshare, Incus or QEMU | Take | Self-hosted CI runners on the lab server | Same sandbox choices as Debian's own platform; QEMU we already use (our note) |
| Use the Debian developer instance (debusine.debian.net) | Not for us | — | It is only for Debian developers' uploads; we would run our own instance |

## Debian packages, tools and commands named

- debusine, debusine client — the platform and its command-line client — the talk says it is in Debian
- dput-ng — upload tool with Debusine integration — named
- dput, debsign ("like debsign") — classic upload and signing tools
- tag2upload, git-debpush — upload from a signed Git tag — named
- Salsa CI — Debian's GitLab CI pipeline
- sbuild, autopkgtest, Lintian — build, test and check tools run as Debusine tasks
- ratt — "rebuild all the things", rebuilds reverse dependencies
- debbisect — find which archive date broke something — named
- snapshot.debian.org — archive of past package states
- unshare, Incus, QEMU — sandbox backends
- YubiHSM — hardware module for signing keys (heard as "UBHSMs", UNCERTAIN spelling)
- Incus — container and VM manager used as a sandbox backend; the talk does not say if it is in Debian
- dak — Debian's archive software (heard as "DAG"/"DAC")

## Open questions and things to verify

- The talk says Debusine is in Debian but gives no version; check what is in Debian 13 and how much setup a self-hosted instance needs (database, workers, storage). (our note)
- Apt repository and snapshot features were new at the time; check whether personal archives and publishing to a suite are finished.
- The demo package was heard as "zip.testing" (UNCERTAIN).
- Signing: confirm whether a YubiHSM is required or whether other PKCS#11 hardware such as a YubiKey can work. (our note)
- Workers were amd64 and arm64 only; fine for us, but check arm64 build support for our Pi 5 and Jetson packages.
- Whether Debian adopted Debusine as its official build or CI system is a later development to check.

## One line from the talk

"Usine is a French word meaning factory."
