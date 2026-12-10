<!-- SPDX-License-Identifier: Apache-2.0 -->
# Managing build infrastructure of a Debian derivative

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=fpHAowKEmeQ |
| Event and speaker | DebConf17 (from the archive link in the transcript header; the speaker mentions that it is 2017). Speaker: Andrew (surname not said), a Debian developer since 2013 working at Collabora on the Apertis distribution. |
| Length | 35 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — an honest tour of how another small team runs a Debian-based product OS; several lessons match our own choices, few new tools for us |

## The answer first

The talk shows the full "factory" behind Apertis, a Debian-family system for car electronics: where sources live, how packages are built, how images are put together, and how they are tested on real devices. It also lists what hurts.

For OneMind the most useful lessons are three. Keep our own change set on top of Debian as small as possible, because carrying changes is the main ongoing cost. Split the image into a shared layer and a per-device layer. Test real images on real boards automatically (they use LAVA), which is the gap we still have.

## What the talk says

- [00:10] The speaker has done Debian packaging since 2010 and says he had never run real Debian infrastructure before this job; his only earlier tool for publishing packages was a small one heard as "mini-dinstall" (UNCERTAIN).
- [01:34] Apertis is a Debian derivative (a system built from Debian's packages plus its own) made at Collabora for automotive use, first for infotainment units (navigation, radio). It ships its own code hosting, review, package build, image build and automatic test services.
- [02:33] It is mostly based on Ubuntu, with some packages straight from Debian (systemd is the example). On the device it uses systemd, AppArmor (a kernel feature that limits what each program may touch) with many extra profiles, Flatpak for apps, Wayland for graphics, GStreamer for media.
- [03:57] Why not plain Debian: stable changes too little after release and then jumps a lot at the next release; unstable breaks too often (the captions say "stable" here; unstable is clearly meant). Ubuntu LTS (long-term support releases) moves a bit faster, gets more updates, and has a large user base that tests it.
- [05:22] The centre is Open Build Service (OBS), a build server from openSUSE. Their own sources live in Git (a plain cgit web view, GitLab planned). OBS builds binary packages, which go to apt repositories, then into images. Jenkins runs image builds and other automation; Phabricator handles tasks, bugs and review; LAVA tests images on real devices.
- [06:51] How OBS works: it builds each package in a clean, freshly made environment, keeps every package revision (much like Subversion), has per-project and per-package access rights, and lets an outsider branch a package, change it and send a merge request.
- [09:02] Apertis splits packages by purpose, not by licence: target (on the device), development (needed to build target), SDK (developer tools), HMI (screen interface), helper libraries, and snapshots (builds straight from Git). Components declare which others they may use.
- [11:13] OBS's internal repositories are not in apt format, so reprepro turns them into apt repositories. A second, unpublished repository makes whole-archive rebuilds easy: build everything again, throw the results away, and see what no longer builds.
- [12:39] Workflows. Unchanged packages are copied in. Lightly changed packages are edited in OBS with patches in DEP-3 format and a version suffix like "co1", in the style of Ubuntu's suffix. A fork of Ubuntu's Merge-o-Matic pulls LTS updates and re-applies their changes. A few dozen packages live in Git: DEP-14 branch layout and git-buildpackage (`gbp pq` for patches) for imported ones; their own "native" packages keep code and packaging together on one branch with two sets of tags.
- [16:09] On every commit Jenkins builds the top of the branch in a fixed build environment that is updated by hand, so that unrelated archive breakage cannot fail their own code. On success it sends a source package to the snapshots component; OBS rebuilds it cleanly; a tagged release triggers a merge request into the real component. Proposed patches are also built before a human reviews them.
- [18:46] Images are built in stages with Linaro image tools: an "OS pack" (the part shared by all devices of one processor type) plus a "hardware pack" (firmware, boot loader, device kernel). Three architectures: amd64, arm64, armhf. After the build, Jenkins starts LAVA tests on devices to check that images boot and work; a job then closes the bugs named in package changelogs.
- [21:57] Pain points: OBS is not sbuild (Debian's standard builder) and ignores the "Essential" flag, so the base package set must be listed by hand, and mistakes cause odd build failures. Merge-o-Matic stops on any conflict with little explanation. Packages removed upstream are hard to notice. Releases need much manual work.
- [25:22] Plans: automate releases, replace the Linaro image tools with a simpler in-house tool, move to GitLab, and widen from infotainment to other car systems.
- [26:45] Q&A: Debian testing was judged too fast-moving. A colleague says they first followed every six-month Ubuntu release and stopped because rebasing ate too much time for too little gain. The speaker adds [28:16] that even pulling updates inside one LTS release's support period is a lot of work.
- [28:50] An Ubuntu developer suggests a staging area: uploads land there and only move into the area products are built from once automatic tests pass (what britney does). The Apertis side replies that running the existing autopkgtest suites of imported packages is thought to be built but is not switched on (the staging area itself is not said to exist), and that not every failure matters: they use a small part of many packages, so they test only what they would be willing to fix. One Java package failed only because a test never expected the year 2017.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the number of Debian packages we modify close to zero, and track each one with a clear version suffix and DEP-3 patch headers | Take | Our .deb packages, image build | The talk's biggest cost is re-applying changes on every upstream update. Our "Debian native first" rule already points this way; a suffix makes our changed packages easy to list for SBOM and CVE work. (our note) |
| Build images as a shared base layer plus a thin per-board layer | Take (we already do this in spirit) | Image build (`os/rootfs/layers`, board builds) | Same idea as OS pack plus hardware pack. Keep board-only files (firmware, boot loader, kernel variant) out of the shared layer so x86, Pi 5 and Jetson stay one product. (our note) |
| Add automatic real-board tests: boot each image on real hardware after the QEMU batteries pass | Adapt | Hardware lab, CI | They use LAVA for this. We have no automated real-board tests yet. LAVA is the proven open tool; a smaller home-made harness may fit a lab of a few boards. (our note) |
| Pin the build environment so outside breakage cannot fail our own builds | Take (we already do this) | Image build from snapshot.debian.org | Their Jenkins uses a hand-updated fixed environment for this reason. Our pinned snapshots give the same shield, with a dated record. |
| Stage updates: new builds land in a staging channel and move to the live channel only when tests are green | Take (partly done) | Update pipeline, lab ring then live ring | The audience advice matches our lab-first pipeline. Make the promotion step explicit and automatic. (our note) |
| Test only what we ship and would fix; do not gate on upstream test suites of packages we barely use | Take | CI, train gate | Their hard-won lesson: not all failures are equal. Our gate should cover our image contents and behaviours. (our note) |
| Open Build Service, Merge-o-Matic, Phabricator | Not for us | — | Heavy tools for distributions that rebuild thousands of packages. We use Debian's binaries from a pinned snapshot and build only our own few packages. (our note) |
| Periodic rebuild of our own packages against the current pin, results thrown away | Watch | CI | Catches "stopped building" early, as their unpublished rebuild repository does. Low value while we have few packages. (our note) |

## Debian packages, tools and commands named

- Open Build Service (OBS) — openSUSE's package build server; the speaker thanks someone for packaging it for Debian, but the name was lost in the captions. UNCERTAIN.
- sbuild (heard as "as built") — Debian's standard clean-environment package builder; in Debian.
- reprepro (heard as "riprepro") — makes apt-format repositories; in Debian.
- mini-dinstall (heard as "MiniD install") — small tool to publish packages into a personal repository. UNCERTAIN.
- git-buildpackage and `gbp pq` — packaging from Git and patch-queue handling; in Debian.
- DEP-3 (heard as "depth three") — standard header format for patches; DEP-14 — standard Git branch layout for packaging.
- Merge-o-Matic and the Apertis fork (heard as "Merge-O-Misc"; exact fork name UNCERTAIN) — re-applies local changes onto new Ubuntu versions.
- Jenkins — automation server; Phabricator (heard as "fabricator") — tasks, bugs, code review; cgit, GitLab — Git web hosting.
- LAVA — Linaro's framework for running tests on real boards.
- Linaro image tools (heard as "linear image tools"), with OS packs and hardware packs — staged image builder they are leaving.
- A "build snapshot" script by Simon McVittie — builds packages and source packages from Git; said to be likely packaged for Debian later.
- autopkgtest — reused inside their test setup; britney — suggested from the audience.
- On the device: systemd, AppArmor, Flatpak, Wayland, GStreamer, U-Boot, Eclipse (SDK).

## Open questions and things to verify

- This is the 2017 state. Apertis has since changed its base and tooling (our note); do not treat the tool list as current.
- The in-house image tool that replaces the Linaro tools is not named in the talk.
- The package count, team size and build times are not given.
- Which boards LAVA tested, and how devices were powered and flashed, is not explained. For our lab this is the part that matters most; LAVA's own documentation is the place to check.
- Example boards were heard as "MX6Q Sabrelite" and Raspberry Pi. UNCERTAIN spelling.
- The speaker's surname and the name of the second Collabora voice in the Q&A are not stated.

## One line from the talk

"We need something more stable than testing, but more lively than stable."
