<!-- SPDX-License-Identifier: Apache-2.0 -->
# ReproducibleBuilds for Bullseye, Bookworm and beyond

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=HKAC5NHEKww |
| Event and speaker | Speaker: Holger, who says he is based in Hamburg and has worked on reproducible builds since 2014. He mentions May 2022 as the month just past. The archive link in the transcript header names the Debian Reunion Hamburg 2022. |
| Length | 41 minutes |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — shows the gap between "we built it twice and it matched" and "someone else rebuilt what we shipped", and warns that the snapshot service we build from is fragile |

## The answer first

A reproducible build means: anyone who takes the same source, the same build tools and the same instructions gets a file that is identical bit for bit. It is how a stranger can check that a shipped program really comes from the published source. This talk is an honest status report on Debian in 2022: close, but not there.

Two lessons hit OneMind directly. First, the well-known "93 percent reproducible" figure only meant Debian's test system built each package twice and compared its own two results; it did not compare with the packages Debian actually ships. Our own check does the same thing today (two builds, same place). The most useful step: have a second, separate machine rebuild each released image and compare it with the published one. Second, snapshot.debian.org, which every OneMind build pulls from, was too throttled for mass use; keep our own copy of the exact packages behind each release.

## What the talk says

- [01:47] The problem: source code is public, but people install ready-made binaries (compiled programs), and nobody can be sure the two match. That gap allows supply-chain attacks (tampering somewhere between source and user).
- [02:30] The fix: let anyone verify independently. He stresses the limit: it is one building block. Bad source stays bad, and other weak links remain.
- [03:25] The formal definition: same source, same build environment, same instructions give identical copies of the specified outputs. Logs may differ; the shipped files may not. The definition is published on the project's website.
- [04:46] Tour of other projects: Tails reproduces its single image but does not test it automatically. Arch Linux has rebuilders (machines that rebuild what was released) but no user tools. openSUSE has one person working on it. NixOS and Guix are designed for it; Guix has a "challenge" command to compare your build with others. Yocto supports reproducible images. F-Droid does it for some apps, and once could not ship a new version of an app because it no longer reproduced. Alpine and the BSDs have basic support. He sees no interest from Fedora, Red Hat or Ubuntu.
- [07:15] His summary of the field: many projects say they support it, but what that means, how it is enforced and how a user can tell is mostly unclear.
- [08:31] Debian history: first discussions in 2013 and 2014; automated test builds from late 2014; diffoscope (a tool that shows exactly how two files differ) written around then; the wider community joined from 2015.
- [10:32] Release by release: stretch was reproducible in theory only. Buster lacked usable buildinfo files (a buildinfo file records exactly which package versions were present when a package was built). Bullseye was close. He hopes bookworm reaches "meaningful" reproducibility.
- [11:35] The core admission: the headline percentage comes from test machines that build a package twice and compare the two. They are builders, not rebuilders. They never look at what the Debian archive actually ships.
- [12:21] Two blockers for real rebuilds until the year before: about 3,000 packages had no buildinfo file (he re-uploaded them, and later found 782 more), and snapshot.debian.org cannot serve bulk requests; asking for a couple of hundred packages returns only part of them.
- [13:10] Numbers from the test system: bullseye about 96 percent, buster 93.9 percent. Bookworm looks lower in percent only because it has many more packages.
- [14:09] A side benefit of rebuilding all of Debian constantly: of about 20,000 bugs the project filed, most are plain build failures, found before the packages reached testing. About 313 open reproducibility bugs had a patch waiting.
- [14:59] Numbers from one real rebuilder comparing against the shipped archive (amd64 only, run by one volunteer): about 81 percent for the build-essential set, around 84 percent for key packages, 86.8 percent overall; roughly 26,000 packages match and perhaps 6,000 do not. In the basic build set, the kernel, GCC and one library do not reproduce.
- [17:01] Because the official snapshot service is so throttled, the team runs its own partial mirror (amd64, back to 2017) and has asked for funding to make snapshots scalable. Copying a few years took months.
- [18:35] Buildinfo files are collected by two shell scripts he calls a crime. The archive software stores them outside its database, so buildinfo for security updates only appears at the next point release, and never for long-term-support updates.
- [21:05] Still not reproducible at the time: apt in their tests, the installer images and live images as released. A colleague has shown that installer and live images can be built reproducibly. His reminder: a reproducible image built from unreproducible packages is still possible, and is a different claim.
- [23:10] Policy: packages uploaded as binaries are now blocked from moving to testing. A rule "must be reproducible" is not possible yet; "must not get worse" might come for trixie. reprotest, the tool to test a package locally, has no maintainer.
- [24:39] Goals for bookworm: no package without buildinfo, the basic build set reproducible, installer and live images reproducible, arm64 on the snapshot mirror, a second rebuilder. For trixie: usable snapshots for all architectures and all pending patches uploaded.
- [26:29] A wish for later: apt should warn before installing a package that does not reproduce. Today that would be far too noisy.
- [27:36] Questions: a rebuild uses the build tools as they were when the package was first built, taken from the snapshot of that moment [31:22]; nobody has tried rebuilding a whole release with only that release's own tools. The speaker would like Debian to rebuild the whole archive before a release [29:23]: today a release ships without knowing that every package still builds with the release's own tools, which matters for later security updates. He says Ubuntu and Fedora do such mass rebuilds.
- [35:39] More from the questions: signing keys expire, so the team stopped checking signatures on buildinfo files, and release files on the snapshot service expire too, so old material cannot be re-verified by signature. There is no user tool for Debian that says whether a package is reproducible [38:07]. The Bootstrappable Builds project [39:21] has reduced the trusted starting binary to a few hundred bytes; he thinks this was done for Guix, not for Debian.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add an independent rebuild of every released image on a second machine and compare with the published hash | Take | Release pipeline, hardware lab (R530), CI | Our `make repro-check` builds the root filesystem twice in one place: the "builder, not rebuilder" pattern the talk warns about. A separate machine proves the release itself. |
| Keep building from a pinned snapshot with a fixed build timestamp | Take (we already do this) | Image build (`os/rootfs`) | This is the method Debian's rebuilders use to recreate the same state. |
| Keep our own archive of the exact .deb files behind each release | Take | Build cache, release storage | The talk shows the snapshot service returning partial results under load. A release we cannot rebuild because a server is slow is not reproducible in practice. |
| Use diffoscope when two builds differ | Take | `repro-check`, CI logs | Today our check lists differing file names. diffoscope shows the exact cause. It is a Debian package, so it fits Debian native first. |
| Keep the buildinfo file for every .deb we build ourselves, next to the SBOM | Take | Our .deb packages, kits | It is the record that lets anyone rebuild our package later. Debian's tools create it by default. (our note) |
| Word our claim honestly: "the image is rebuilt bit for bit from the listed Debian packages", not "everything is verified from source" | Take | Docs, website, security statement | The talk separates reproducible assembly from reproducible packages; a share of Debian's packages did not reproduce. |
| Test our own packages with reprotest | Watch | Our .deb packages | Useful idea, but the talk says the tool had no maintainer. Check its state in Debian 13 first. |
| Expect the kernel to be hard: plan extra effort for our real-time kernel variant if we ever build it ourselves | Watch | Kernel, real-time variant | The Debian kernel and compiler did not reproduce at the time. Using Debian's own kernel package avoids the problem. (our note) |

## Debian packages, tools and commands named

- diffoscope — shows in detail how two files or archives differ; described as part of the Debian test setup.
- reprotest — builds a package twice under varied conditions on your own machine; used in Salsa CI; unmaintained at the time.
- buildinfo files — records of the exact build environment; produced by Debian's build tools.
- snapshot.debian.org — the dated archive of every past Debian package version; throttled, hard to use in bulk at the time.
- dak (heard as "Duck") — the Debian archive software.
- debian-installer ("DI"), live-build — tools that make installer and live images; in Debian.
- apt — named as not yet reproducible in tests, and as the place for a future warning.
- linux, gcc, isl — source packages in the basic build set that did not reproduce.
- build-essential — the basic set of packages needed to compile software.
- Jenkins — the automation server running the test builds.
- Salsa CI — Debian's GitLab-based test pipelines.
- GNU Mes — small C compiler from the Bootstrappable Builds project; the talk says it is in Debian.
- Guix (`guix challenge`), NixOS, Arch Linux, Tails, openSUSE, Yocto, F-Droid, Alpine — other projects compared; not Debian.
- GnuPG — named for the problem of expiring signatures.

## Open questions and things to verify

- All numbers are from 2022. (our note) Debian's reproducibility work continued; check current figures and whether snapshot.debian.org is more reliable now before relying on either.
- How reproducible are the specific packages in our image under Debian 13? A list of the ones that are not would let us state our claim precisely. (our note)
- Our snapshot sources switch off the release-file date check. The talk explains why that is needed for old snapshots; the signature is still checked against the archive key. Worth one line in our security notes. (our note)
- Does our release process already store the .deb files used, or only the snapshot date? Verify; the talk makes the difference matter.
- Signing keys expire. How will someone verify a OneMind release five years later? Decide alongside the update-signing key procedure. (our note)
- Several names of people and projects are unclear in the transcript (for example the author of the "I probably didn't backdoor this" write-up and the people running the rebuilder). UNCERTAIN.
- The key-package percentage is spoken unclearly (84 percent, described both as better and worse). UNCERTAIN.

## One line from the talk

"You can do a reproducible installation of un-reproducible packages."
