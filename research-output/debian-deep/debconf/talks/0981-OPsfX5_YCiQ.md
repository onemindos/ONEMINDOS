<!-- SPDX-License-Identifier: Apache-2.0 -->
# Building a Debian Derivative: Lessons Learned and Solutions Found

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=OPsfX5_YCiQ |
| Event and speaker | DebConf18, 30 July 2018 (from the archive address in the transcript header). Speaker: Alex Doyle, build and release engineer at Cumulus Networks (stated in the talk). |
| Length | 20 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — OneMind OS is a Debian derivative with its own packages; this is a short, practical recipe for exactly that, from someone who ran it for three years |

## The answer first

A "derivative" is Debian plus your own extra parts. That is what OneMind OS is.
This talk lists the standard Debian tools a derivative needs to build and publish its own packages, and the surprises the speaker met.
The most useful thing to take: a version-number scheme for our own .deb packages where every development build carries a tilde, a timestamp and the Git commit, and the release build drops them, so a release always installs over any development build.

## What the talk says

- [00:39] The speaker moved his company's system from one big image build to a build made of real Debian packages about three years earlier. Packages make fixes easier to ship and upgrades more flexible.
- [01:44] The example is Cumulus Linux, an operating system for network switches where the owner chooses the system. It is Debian plus closed vendor code for the switching chip plus the company's own management software.
- [02:20] Reasons to make a derivative: software that cannot go into Debian (closed code), tight links between packages (their own kernel and the chip code), a custom installer for special hardware, and the need to ship fixes faster than sending them upstream first allows. They still send fixes upstream.
- [03:05] What every derivative must do: build its own packages, include Debian's packages, provide an installer, and publish a package repository.
- [03:18] The toolbox. Shared build servers set up identically, not personal laptops. Git for source. schroot (isolated build rooms so one build's dependencies do not disturb another). sbuild (the tool Debian's own build machines use: it sets up the room, installs dependencies, builds, checks, cleans up). An upload tool for the finished package (name heard unclearly, probably dupload; UNCERTAIN). reprepro to run the package repository; it can copy chosen packages from Debian and add your own.
- [04:41] Nice to have: scripts that set up a build server from nothing, so there is no "magic machine" where things build for unknown reasons. Jenkins for automatic builds and tests on each commit. A release manifest: a file listing every package and version in a release, used by the installer and for recreating old releases when chasing bugs.
- [06:00] He needed one "master build tool" that can build any package and holds all the special cases in one place, plus a wrapper script that applies defaults for developers.
- [07:27] Three kinds of packages by origin: untouched Debian packages (just mirrored; he thanks the Debian security team for those fixes), patched packages (Debian or upstream source plus company patches, such as the kernel), and wholly own packages.
- [08:20] Two release tracks: "dev" (just committed, needs testing) and "released" (tested and promoted by the package maintainer). Two tracks mean two of everything: branches, repositories and build rooms.
- [08:59] Version numbers. In Debian versions a tilde sorts lower than nothing, so 1.2~7 is older than 1.2. Development builds get a tilde plus a timestamp (newer builds always win) plus the Git hash (testers can name the exact commit). The release build has no tilde part and installs over all development builds. His example at [09:59] is a routing package: upstream version, then a company patch suffix, then tilde, timestamp and Git hash.
- [10:39] Surprise one: build special cases. The kernel must generate its packaging control file before sbuild can start; the tool must also choose the version suffix, track, Git branch, target repository, and update the manifest. Keeping this out of Jenkins means builds can be debugged without Jenkins.
- [11:37] Surprise two: people. Developers want fast builds and will work around a build system they dislike, which causes confusion. Treat them as customers, give them the same build room the servers use, and hide routine steps in the wrapper. The wrapper also lets him upgrade or roll back the build environment without changing how developers work. He reports a build broken by environment differences only about once every three or four months.
- [14:39] Surprise three: more than one processor type. Finding build machines for 32-bit ARM (armel) was hard; they built on a Chromebook running Debian jessie and found ARM servers only about three years later. Packages marked "all" (not tied to a processor type, such as scripts) must be built on one architecture only; if both upload the same version, the files differ and downloads fail with checksum errors. They build "all" packages on amd64 only.
- [16:18] Surprise four: chains of own packages (kernel, then vendor kits, then own code). Uploading each step to the repository leaves it half-updated and broken for a while. The fix is sbuild's option to add locally built packages into the next build, then publish the whole chain at once.
- [18:30] From the audience: another team started the same way with Jenkins and later replaced it all with Open Build Service, a build service from openSUSE that can also build Debian packages and handles the multi-architecture case.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Version our own .deb packages as `<version>~<timestamp>.<git-hash>` for development builds and plain `<version>` for releases | Take | Our .deb packages (CLI, daemon), kits | Release always upgrades over dev builds; every dev build is traceable to a commit. (our note) Check our CLI package release script against this scheme. |
| Build our .debs with sbuild in clean rooms (or its modern unshare mode) | Adapt | Package build in CI | The talk uses sbuild in schroot, the same tool Debian's build machines use. (our note) We run in containers on GitHub Actions runners, so sbuild with the unshare backend fits better than schroot. |
| Run our own signed package repository with reprepro (or aptly), holding only our packages | Adapt | Package publishing, image build inputs | The talk mirrors Debian with reprepro. (our note) aptly is our addition, not from the talk; we pin snapshot.debian.org instead, which is better for reproducibility. Use reprepro only for our own packages. |
| Keep two tracks, dev and released, with separate repositories | Take | Release process, lab ring and live ring | The talk runs two tracks with two repositories. (our note) Maps directly to our lab-first, live-second pipeline: lab boxes follow dev, live devices follow released. |
| Keep a release manifest of every package and version per image | Take — we already do this | SBOM, version lock file | The talk uses the manifest for the installer and to recreate old releases. (our note) Our SBOM and version lock play this role; make sure old releases can be rebuilt from them. |
| Build "all" packages on one architecture only | Take | amd64 and arm64 package builds | Avoids two different files with the same name and version, which breaks downloads. Relevant because we build for x86 and arm64. |
| Publish a chain of dependent packages in one step, using sbuild's extra-package option between steps | Take | Kernel variants, out-of-tree modules, firmware packages | The talk's fix for its kernel chain. (our note) Our real-time kernel and any modules built against it are the same kind of chain. The repository must never be half-updated. |
| One build entry point (make target or script) that CI and people both call | Take — we already do this | Makefile, CI | Same idea as his master build tool: CI stays thin, builds can be debugged without CI. (our note) Our Makefile targets already serve as this entry point. |
| Open Build Service | Watch | Package build infrastructure | An audience member says it handles the multi-architecture case. (our note) It is a large service to host; not needed at our package count. |

## Debian packages, tools and commands named

- schroot — isolated build environments — presented as standard Debian tooling
- sbuild — Debian's package build tool, also used by Debian's build machines — stated
- sbuild extra-package option (described in the talk as a flag for additional packages) — brings locally built .debs into a build — exact flag name UNCERTAIN
- dupload (heard as "Depload") — uploads packages to a repository — UNCERTAIN, could be dput
- reprepro — package repository manager that can also mirror selected upstream packages — named as in use
- Git — source control — named
- Jenkins — build and test automation server — named as in use
- Bash, Ansible — for build-server setup scripts — named as options
- Debian version tilde (`~`) — marks a pre-release that sorts lower — a Debian versioning rule
- Open Build Service — openSUSE's build service, can build .deb packages — named by an audience member
- A Collabora build tool (heard as "AutoBuilder") — UNCERTAIN
- FRRouting and the Linux kernel — examples of patched packages — named

## Open questions and things to verify

- The talk is from 2018. (our note) sbuild now has an unshare mode that needs no schroot setup; verify what Debian 13 ships and prefer it.
- UNCERTAIN: whether the upload tool is dput or dupload; both exist in Debian and do the same job.
- UNCERTAIN: the exact sbuild flag; we believe it is `--extra-package`. Check the manual page before scripting it.
- The talk gives little detail on the installer and does not mention repository signing at all.
- The talk does not cover reproducible builds or pinning of the Debian base; they mirror Debian and take security updates as they come. Our snapshot pinning is a deliberate difference.
- To verify in our repo: how our own .deb packages are versioned today, and whether we publish them through a repository or copy them straight into the image.
- The speaker's ARM problem was 32-bit ARM (armel) in roughly the three years before this 2018 talk. (our note) arm64 build machines are easy to get now; not a concern for us.

## One line from the talk

"any build system that sucks will be worked around"
