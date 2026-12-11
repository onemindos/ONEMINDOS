<!-- SPDX-License-Identifier: Apache-2.0 -->
# Build Debian based embedded images in the cloud

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=GmvFTya_JME |
| Event and speaker | DebConf22 (from the archive link); Manuel Traut, working on a Linux platform for scales at Mettler Toledo, formerly on the ELBE project |
| Length | 38 |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — a real company doing what we do: Debian binaries, a few rebuilt packages, an own signed apt repo, RAUC bundles, all in CI |

## The answer first
A scale maker moved its embedded products to Debian. It reuses Debian's binary packages as they are,
rebuilds only a few (Qt 6 without X11 and Wayland, to fit 128 MB of flash), keeps its own packages in a
signed internal apt repository, and builds root file systems, an SDK and RAUC update bundles in a
Kubernetes-hosted Jenkins. For OneMind this confirms our approach and gives a clear pattern for our own
.deb packages and kits. The single most useful thing: host our own packages in one signed apt
repository made with reprepro, build them with sbuild (the tool Debian's own build servers use), and
pin our repository above Debian only where we really override a package.

## What the talk says
- [00:54] The speaker worked for years on ELBE (a tool that builds Debian-based embedded images) and now
  builds a shared Linux platform for many scale products at Mettler Toledo.
- [02:11] Why Debian: they had built their own distribution from source and wanted a stable,
  long-supported base plus a package stream like apt, so product teams can focus on their own
  user-space application.
- [02:57] Worry: size. Some devices have only 128 MB of flash. A proof of concept fit a Qt 6 app into
  about 120 MB on UBIFS (a compressed flash file system). Other needs: RAUC updates (A/B image
  updates) to migrate devices in the field, and app development on Windows 10.
- [04:10] Everything was built in CI from day one, on their existing Jenkins running on Kubernetes.
- [05:20] Kubernetes in short: you describe workloads and network in YAML files, keep them in git, and
  can recreate the same setup on another cluster. That suits a platform serving many projects.
- [07:10] Reuse as much of Debian's binaries as possible. Debian's Qt 6 pulls in many runtime
  dependencies (X11, Wayland). They removed those build dependencies in the package's control file;
  Qt's build then drops those features and the extra runtime dependencies vanish.
- [08:28] Package builds use cowbuilder (a fast pbuilder variant, a clean build chroot) with
  git-buildpackage. Packages missing in Debian, plus their own libraries and apps, go into an internal
  apt repository.
- [09:07] An image-build step combines Debian packages and their own. Each product team gets its own
  apt repository on top of the platform one, and builds an image plus an SDK (headers, libraries,
  cross compiler, gdb-multiarch), used under WSL2 on Windows.
- [10:39] The apt repository in the cluster: he tried aptly, then moved to reprepro, saying they are
  much the same. One Kubernetes pod holds three containers: nginx to serve files over HTTP, an NFS
  server, and reprepro. inoticoming (a small Debian daemon that runs a command when a file appears)
  calls reprepro's process-incoming whenever a build drops files on the NFS share.
- [13:20] GPG signing keys are generated once at cluster setup and stored as Kubernetes secrets; the
  same key signs the repository, is published by nginx, and is checked by the image builder. He
  stresses the whole chain is signed, with no unsigned shortcuts.
- [16:02] The NFS server container runs privileged to load kernel modules from the host, which he
  notes as a needed step on their nodes.
- [18:34] Jenkins is deployed with a Jenkins operator (a Kubernetes helper that creates and watches an
  app and redeploys it on config change). Jobs are defined as code (seed job, Job DSL,
  configuration as code). Each build runs in a fresh pod.
- [23:18] A shared pipeline library builds each architecture and suite pair (for example armhf
  bookworm, arm64 bullseye) in parallel, in a cowbuilder container, using qemu-user binfmt to run
  ARM builds on x86.
- [25:55] Images are built with ELBE, mainly because he knew it and time was short; they did not
  evaluate debos. ELBE gives the root file system, SDK and RAUC bundles. The repository address is
  filled in at build time, and their own repository is pinned at high priority so their older Qt wins
  over Debian's.
- [27:33] ELBE normally starts its own helper VM, which they do not want on a cluster. Instead they run
  its build-chroot step directly inside the build container, which needs root, and copy the result to
  the NFS share (served over HTTP).
- [28:26] Good: one setup script recreates everything, parallel builds scale, works on any Kubernetes,
  signed packages, SDK and RAUC bundle. Missing: managing their Debian changes to Qt (maybe with the
  Debian Qt/KDE team), auto-rebuild when Debian ships a new Qt, debian/changelog from git, maybe move
  to GitLab CI like Debian's Salsa, cross builds instead of emulated native builds.
- [30:33] He cannot yet share the code because the company has not agreed to open source it.
- [32:45] Audience (OpenStack packaging): use sbuild, not pbuilder, since that is what Debian's build
  servers use; apt-ftparchive is simpler than reprepro, which refuses re-adding the same version.
  Another company builds OS images with sbuild, reprepro and GoCD; a CIP project member points to
  their open GitLab cloud CI runners for privileged builds; the jenkins-job-builder maintainer is present.
- [34:47] The OpenStack packager says Jenkins is a pain to set up and maintain and has many security
  issues; he would like to drop it but wants to keep a web page of build results with search.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Publish our own .deb packages and kits from one signed apt repository built with reprepro, signing key kept offline or in a hardware key | Adapt | Our .deb packages, kits, Market | Same pattern as the talk; reprepro is in Debian; signing fits our key ceremony (our note) |
| Build our .deb packages with sbuild in clean trixie chroots, for amd64 and arm64 | Take | Package CI | Matches Debian's own build servers, as advised in the Q&A |
| Pin our repository above Debian only for packages we deliberately override, using apt preferences | Adapt | Image build (mmdebstrap) | The talk pins its whole repo high; scoped pins avoid hiding Debian security fixes (our note) |
| Keep using RAUC A/B bundles produced in CI from the root file system (we already do this) | Take | RAUC updates | A real field deployment used the same Debian plus RAUC route |
| For small devices, rebuild a heavy package with fewer build dependencies instead of forking it | Watch | arm64 boards, kiosk | Their Qt 6 trick; only if image size on a board becomes a problem |
| Run arm64 builds natively on our arm64 runners, or cross-build, rather than qemu-user emulation | Adapt | CI runners | The speaker lists emulated native builds as a cost he wants to cut |
| Do not adopt ELBE or Jenkins on Kubernetes for our build | Not for us | Build system | We already build with mmdebstrap on GitHub Actions; the speaker chose ELBE only from habit |

## Debian packages, tools and commands named
- elbe — Debian-based embedded image builder (heard as "elbe build change root", probably the buildchroot subcommand, UNCERTAIN) — talk says the speaker contributed to it; Debian status not stated
- debos — another Debian image builder — named, not evaluated
- rauc — A/B update framework — used for bundles
- cowbuilder / pbuilder — clean-chroot package builders — in Debian
- sbuild — Debian's official package builder — recommended in Q&A
- git-buildpackage (gbp) — build packages from git — in Debian
- reprepro — apt repository manager, with process-incoming — in Debian
- aptly — apt repository manager — tried first
- apt-ftparchive — simple apt index generator — suggested in Q&A
- inoticoming — runs a command when files appear — said to be in Debian
- nginx — web server — used to serve the repo
- gnupg (GPG) — signing keys for the repo
- qemu-user / binfmt-support — run foreign-architecture binaries — used for ARM builds
- gdb-multiarch — debugger for other architectures — part of the SDK
- qt6 — GUI toolkit — rebuilt without X11/Wayland
- UBIFS — flash file system — target format
- jenkins, Jenkins operator, Job DSL, configuration as code — CI tooling
- jenkins-job-builder — jobs-as-code tool — maintainer in the room
- kubernetes, helm — container orchestration and its package tool
- gitlab ci (Salsa), GoCD — other CI systems mentioned
- WSL2 — Windows Linux layer for the SDK

## Open questions and things to verify
- The talk is from 2022 (bookworm not yet released). ELBE and the company setup may have changed.
- The company code was not public at the time; whether it was later shared is unknown.
- Whether an apt repository is the right home for our signed kits versus RAUC or OCI bundles needs a
  decision record (our note).
- Heard "Metal Toledo" / "Metlar" is corrected to Mettler Toledo; "rock updates" to RAUC updates;
  "USB GX" (a package they built) is UNCERTAIN; "isa based builds" at [36:55] likely means isar, UNCERTAIN.

## One line from the talk
"So many people have ended up reinventing the same wheel."
