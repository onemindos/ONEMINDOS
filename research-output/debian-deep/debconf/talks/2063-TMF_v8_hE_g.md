<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian Release Management

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=TMF_v8_hE_g |
| Event and speaker | DebConf7 (2007), judging by the archive link in the transcript header; the speaker introduces himself as one of the Debian release managers, name heard as "Andy Bart" (UNCERTAIN, likely Andreas Barth) |
| Length | 43 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good background on how Debian packages reach a release, but nothing we must build |

## The answer first
A release manager looks back at how Debian 4.0 shipped (the transcript writes "Edge", a mishearing of Etch, UNCERTAIN) and plans the next release ("Lenny"). It explains how packages move from unstable to testing to stable. For OneMind this is background that helps us read Debian 13 behaviour; it asks nothing of us.

## What the talk says
- [00:45] Packages are uploaded to unstable, move to testing after some soak time, and testing becomes stable. Experimental is for things never meant for stable.
- [03:15] A script called Britney moves packages into testing if they do not break anything and have no release-critical (RC) bugs. RC bugs are called helpful, because they say what is not ready. Daily output and "excuses" explain why a package was held back.
- [06:12] What worked for Etch: tracking in which versions a bug exists, few hard release blockers, softer "release goals", build servers that kept up, and using experimental to stage big transitions (GNOME, X.org, KDE).
- [10:15] The freeze now also covers build tools such as debhelper, so one tool upload cannot create dozens of RC bugs at once. Release team members can also schedule "binary-only rebuilds" (rebuild without a new source upload) for library transitions.
- [11:50] Lessons: start quality checks early (missing copyright files found a week before freeze hurt), talk to the kernel team and CD-image team sooner, start release notes early.
- [15:46] Release goals are non-blocking quality targets (a goal bug can be filed as "important" and fixed by a non-maintainer upload), such as IPv6, NFSv4, no unmet "Recommends" in main, and a source package that builds twice in a row. Each goal gets a bug tag and an owner.
- [13:25] Plan: release in the second half of 2008 (September as an internal target), bug-squashing parties from August, and asking maintainers to avoid breaking changes in core packages (toolchain, kernel, X) from March.
- [23:40] Developers are asked to keep libraries stable (do not drop symbols or bump sonames needlessly) and to check why a package is stuck before uploading.
- [25:16] Ideas: a newer kernel halfway through a release for new hardware, and an extra set of KDE and similar packages tried out via backports. The speaker is against dropping the testing suite (26:51).
- [43:20] In Q&A a kernel person says a newer kernel for stable would be frozen and tested first (target about a year after the release), since bugs must not first appear on a user's fresh install. Meanwhile stable gets regular kernel updates with driver changes such as PCI-ID additions.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Treat the "build twice, same result" and "no unmet Recommends" goals as checks for our own .deb packages | Adapt | Our own packages, CVE and licence gates | Cheap checks that fit our reproducible-build aim |
| Know that Debian may add a newer kernel mid-release for new hardware (our note: this became the backports kernel and point-release updates) | Watch | Old PCs, Pi 5, Jetson, real-time kernel | We may need a newer kernel than stable ships |
| Pin the snapshot only after freeze signals; avoid pinning during a big transition (our note) | Watch | Pinned snapshot.debian.org builds | Transitions leave testing broken for days |

## Debian packages, tools and commands named
- britney (testing migration script), release-critical bugs
- debhelper, cdbs
- devscripts (grep-excuses)
- Package Tracking System, bug tracking system with version tracking
- po4a (release notes translation)
- binNMU (binary-only rebuild), backports.org
- debian-installer (udeb support in Britney)

## One line from the talk
"Basically, release critical bugs are our friends, not our enemies."
