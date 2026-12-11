<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian on Civil Infrastructure Systems

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ac3vixVIrvo |
| Event and speaker | DebConf17 (from the archive link in the transcript header); speaker Yoshitake "Yossi" Kobayashi, Toshiba, technical steering committee chair of the Civil Infrastructure Platform (CIP) |
| Length | 37 min |
| Area | sys |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good background on 10-year support for a tiny package set, but no concrete tool for our image |

## The answer first
The talk explains why railways, power plants and similar systems need a very small, very long-lived Debian base. CIP wants 10+ years of fixes for about 10 core packages, not for all of Debian. It gives OneMind a way to think about a long-lived "base layer", but no ready-made tooling.

## What the talk says
- [01:17] CIP (Civil Infrastructure Platform) is a Linux Foundation project. It keeps open source software running in trains, energy, factories, healthcare and broadcasting.
- [04:14] A railway system takes years to build and certify, must then live 25 to 50 years, and every small change costs months of re-certification. So customers hate change.
- [08:44] CIP wants a shared "base layer": a minimum set of industrial-grade parts (kernel, bootloader, busybox, libc) that each product extends. It will not make a new distribution.
- [15:10] Three current jobs: a long-term support plan, automated kernel testing (a test framework the speaker calls "Board at Desk", UNCERTAIN name), and real-time (PREEMPT_RT) support.
- [16:03] CIP keeps a "super long-term" kernel (based on 4.4) in two trees, normal and real-time, for more than 10 years. The first CIP kernel maintainer is a Debian kernel maintainer (heard as "Ben Hatting", probably Ben Hutchings, UNCERTAIN), so the two projects share information. CIP plans to take over the 4.4 stable tree once its current maintainer stops, and to merge the real-time tree into one branch by working with the real-time Linux project.
- [20:05] The next CIP kernel is expected in about 2 to 3 years, to be timed with Debian. After a new branch is made, CIP will stop backporting features and give only security fixes. Out-of-tree vendor drivers are not supported (21:18); the answer is to upstream them first.
- [10:43] Even the build tools (such as flex and bison) must be kept reproducible, not just the core packages; this is a first focus.
- [25:15] "Project X" builds a minimal root filesystem from Debian source and binaries plus the CIP kernel, cross-compiled, for test boards. They also look at using prebuilt Debian packages, as ISAR and Elbe (heard as "Elvay", UNCERTAIN) do.
- [28:04] Gaps with Debian: Debian LTS is 5 years for 60,000 packages; CIP needs 10+ years for about 10. Common goals: cross-building, reproducible builds, and machine-readable copyright files (DEP-5) for licence reports.
- [33:18] In Q&A, an attendee says a clear attack model would let CIP skip many patches. CIP says it is still deciding which features (such as the network stack) to prioritise.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep a short written list of the "core" packages we promise to patch long-term | Adapt | Image build, update policy | CIP shows a small core is the only affordable way to long support |
| Write a simple attack model to rank CVEs | Adapt | Trivy CVE gate | The Q&A point: knowing who can attack us lets us triage fixes |
| Use copyright files in machine-readable form for licence reports | Take | Licence tracking, SBOM | Matches our DFSG/AGPL tracking need |
| CIP kernel and board-farm testing | Watch | Hardware lab, real-time kernel | We have no real-board tests yet; their approach is a model later |

## Debian packages, tools and commands named
- busybox, glibc (as base-layer parts)
- Linux kernel, PREEMPT_RT patch, bootloader
- BitBake (heard as "BitPake", UNCERTAIN), Debian build system
- ISAR and Elbe (Debian-based image builders; Elbe UNCERTAIN)
- DEP-5 copyright file format
- Debian LTS, reproducible builds, Debian cross-building effort

## One line from the talk
"Our civilization is run by Debian."
