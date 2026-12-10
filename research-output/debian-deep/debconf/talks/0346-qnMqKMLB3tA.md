<!-- SPDX-License-Identifier: Apache-2.0 -->
# What's missing so that Debian is finally reproducible?

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=qnMqKMLB3tA |
| Event and speaker | DebConf, first day (the transcript's archive link points to DebConf23, 2023). The speaker is introduced as Mattia, a long-time member of Debian's Reproducible Builds effort; no surname is given in the talk. |
| Length | 22 minutes |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — no new tool, but it shows exactly where "reproducible Debian" stops, and that the snapshot service we build on is a known weak point |

## The answer first

A "reproducible build" means: anyone can rebuild a package from its source and get the very same bytes, so nobody has to trust the build machine. This talk says Debian is at about 94% in its own test, but that test is not a check of the packages Debian actually ships. The real check is blocked mostly by people and services, above all by the state of snapshot.debian.org.

The single most useful thing for OneMind: our whole image is built from snapshot.debian.org, and the people who know it best call it unreliable. Keep our own copy of every package a release was built from, so we can always rebuild.

## What the talk says

- [00:44] The reproducible builds work in Debian has run for about ten years with many contributors. The speaker has been in it almost from the start.
- [01:42] Projects mean different things by "reproducible". Some only test and report (Debian today). Some refuse to publish anything that was not independently rebuilt and matched (the speaker names Tor and Bitcoin at [03:26]). Debian tried to make builds give the same result in any environment; much of the wider world instead fixes the build environment and records it.
- [02:33] Debian's approach still changes. Shortly before the talk the test system stopped varying the build path (the folder the build runs in) for unstable, because it caused endless trouble.
- [02:50] Reaching 100% is a policy choice, not only a technical one: Debian would have to decide whether to remove packages that do not reproduce. No one body makes that call.
- [03:37] History: a first meeting in 2013, a FOSDEM talk in 2015, then tools such as diffoscope (a tool that shows exactly how two build results differ), and a yearly summit with other projects such as Guix. The summit that year was in Hamburg.
- [05:45] Debian "trixie" (then the testing release) stood at 94% in the project's test system. That system builds each package twice, the second time in a deliberately odd environment (a future date, unusual user IDs), and compares.
- [06:24] The weakness: the test builds with today's tools. It does not rebuild the official packages that users download. Even so, the test has found about 4,000 real bugs over the years. The percentage has sat in the nineties for years and moves mainly with tool and infrastructure breakage.
- [07:34] The real goal is to take the official .deb files and prove them by rebuilding. One blocker is solved: .buildinfo files (a record of the exact packages used for a build, added around 2017). About 3,000 packages lacked one because Debian does not mass-rebuild; a round of uploads by Holger fixed most of it.
- [08:44] The big blocker is snapshot.debian.org, the archive of every past state of Debian. To rebuild an old package you need the packages that existed that day. The speaker says the service has many problems and is unusable for this job. A volunteer built a proof-of-concept copy of it (name heard as Frederick, UNCERTAIN) that crawls the service slowly; a second person adapted it for his own use. It depended on one person running it at home, which did not last.
- [09:46] Rebuild tooling is also thin. A university group built a rebuilder around 2019 and stopped after publishing. A second rebuilder ran for a while and confirmed about 86–87% of "bookworm" packages as identical to the official ones, then stopped when the snapshot copy went down.
- [11:38] Attempts to get the snapshot service improved, and a funding proposal for it, stalled because the two teams do not talk. The reproducible builds team does not want to rebuild the snapshot service itself; the speaker calls that out of scope.
- [12:12] Second blocker: handing out .buildinfo files. They are many tiny files, awkward for the archive's tooling. The workaround is a separate site that collects them; the speaker says it does not work well.
- [12:56] Third blocker: big upstream projects do not test for this. Linux and GCC have regressed several times; the Linux kernel became unreproducible again after Rust support arrived, and that was unfixed at the time.
- [13:21] Fourth blocker: installer and live images. Roland Clobus rebuilds the live images automatically, checks they match, and sends them to openQA (an automated tester that boots an image and clicks through it). The image teams show little interest.
- [14:01] Smaller points: the release team is discussing making reproducibility count when a package moves into testing (this was held up by the build path question, now settled); reprotest (the tool that runs the double build) has been without an active maintainer for years; about 2,050 patches (number as heard at [15:05], UNCERTAIN) sit unapplied in Debian's bug tracker, and the speaker asks teams to apply them.
- [17:06] Question on the build path. Debian now accepts "same folder, same package versions" as the rule. Varying the path was dropped because the path gets embedded in many places and removing it was a lot of work. A GCC option that rewrites paths inside binaries came out of this work (heard garbled; most likely -ffile-prefix-map, UNCERTAIN), but the path still leaks in some places even with it. A fixed path also helps debuginfod (Debian's debug-symbol server) serve source code.
- [19:43] It is not only a compiler problem. Pure Python packages fail too: file order inside archives, random ordering in generated docs, compiled .pyc files (which Debian does not ship in packages, the speaker adds). SOURCE_DATE_EPOCH (a standard variable that tells tools which timestamp to write) came from this project.
- [21:14] Asked where results are published, the speaker points to the project's test site and says the live figure that day was 92%, lower than the slide, because the test infrastructure was broken.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep our double build of the root filesystem and compare the hashes. We already do this (the repro-check script builds twice with SOURCE_DATE_EPOCH and compares). | Take (we already do this) | Image build, CI | It is the same method Debian's test uses. The talk confirms it finds real bugs. |
| Mirror the pinned snapshot: keep our own stored copy of every .deb used for each release, and build from that copy when snapshot.debian.org is slow or down. | Adapt | Image build, update channel (pick-snapshot), release | The talk calls snapshot.debian.org unreliable. A release we cannot rebuild is a release we cannot fix. (our note: verify whether our build cache already covers this.) |
| When the double build differs, run diffoscope on the two results and attach its report to the CI log. | Take | CI, repro-check | It names the exact cause in plain form. (our note: diffoscope is packaged in Debian; our script today prints a file list only.) |
| Word our claim carefully: "our image assembly is reproducible from pinned Debian packages", never "every package inside is independently verified". | Take | Security docs, SBOM, release notes | Debian itself only reached about 86–87% verified for bookworm in the one rebuild the talk describes. |
| Produce and keep a .buildinfo for each of our own .deb packages, and build them in a fixed folder. | Adapt | Our own .deb packages and kits | It is the record that lets someone else rebuild and match our packages; the talk treats a missing one as a blocker, and now accepts a fixed build folder. (our note: the standard Debian build tools write this file by default.) |
| Check our kernel builds for reproducibility if we ever switch on Rust support or build the real-time variant ourselves. | Watch | Kernel, real-time variant | The talk says Rust support broke kernel reproducibility. |
| Follow Debian's independent rebuilders and the release team's plan to weigh reproducibility. | Watch | Supply-chain gate | If Debian publishes "this package was verified", our SBOM gate could read it. (our note: a public rebuilder service appeared after this talk; verify its state.) |
| Look at openQA for booting and clicking through our installer image. | Watch | Testing (QEMU batteries, installer) | Debian's live images are checked that way. Our batteries already boot in QEMU; this would add screen-level checks. |

## Debian packages, tools and commands named

- diffoscope — shows in detail how two files or build results differ — named as a project tool; the talk does not say where it is packaged.
- reprotest — builds a package twice in varied environments and compares — the talk says it is used in Salsa CI and lacks a maintainer.
- .buildinfo files — record of the build environment for one build — part of the Debian build process since about 2017, per the talk.
- snapshot.debian.org — archive of past states of Debian — a Debian service; described as problematic.
- SOURCE_DATE_EPOCH — variable that fixes timestamps in build output — introduced by this project, per the talk.
- GCC path-rewriting option (probably -ffile-prefix-map, UNCERTAIN) — removes the build folder from binaries — used in Debian, per the talk.
- openQA — automated boot-and-click tester — used for Debian live images.
- Salsa CI — Debian's GitLab CI pipeline — runs reprotest.
- debuginfod — server for debug symbols and source — mentioned by an audience member.
- NMU (non-maintainer upload) — an upload made by someone other than the package's maintainer — used to add missing .buildinfo files.
- tests.reproducible-builds.org — the test result site (address as understood from the talk, UNCERTAIN).

## Open questions and things to verify

- The talk is from 2023. (our note) The percentage, the snapshot service and the rebuilder situation have all moved since; check the current state before quoting any number.
- How often has snapshot.debian.org failed our own nightly builds? Our CI logs can answer this.
- Names heard unclearly: "Frederick" (snapshot copy and a rebuilder), "Josh", the funder of the turned-down proposal, and the site that collects .buildinfo files. All UNCERTAIN.
- "2050 patches unapplied" may be a mishearing of a different number. UNCERTAIN.
- The talk does not say whether the kernel's Rust problem affects kernels built without Rust enabled.

## One line from the talk

"even pure Python packages have reproducible issues"
