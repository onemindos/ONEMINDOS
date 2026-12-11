<!-- SPDX-License-Identifier: Apache-2.0 -->
# Civilization runs on Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=HfY7o0f3DfY |
| Event and speaker | DebConf18 (per the archive link in the transcript header); speaker introduces himself as Yosuke Kobayashi of the Civil Infrastructure Platform (CIP) project |
| Length | 45 min |
| Area | sys |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — useful background on 10-year support, a real-time kernel and real-board testing; mostly a project status report |

## The answer first
CIP is an industry group (hosted by the Linux Foundation) that builds a very long-lived base system on Debian for power plants and other industrial systems. It gives OneMind a model for a long-support kernel, a real-time variant, and tests on real boards. It gives no new tool we can install today.

## What the talk says
- [00:51] Debian already runs turbines, industrial networks, broadcasting and ticket gates. CIP picked it as its main reference distribution for its free-software-only rule, legal team, many CPU types and community.
- [03:58] The core problem: such systems must be maintained for at least 10 years, sometimes 20 to 60, and every company doing that alone is too costly. CIP shares the work with the open-source community; it had eight member companies at the time [09:27].
- [08:19] CIP's "base layer" is a minimal set of libraries and tools plus a super-long-term-support (SLTS) Linux kernel. It starts small and grows to fit use cases.
- [12:30] The CIP kernel is based on 4.4, supported 10+ years, released every four to six weeks. Back-ports are allowed mostly for hardware support; out-of-tree patches are not. The kernel was long held by one person, so CIP formed a team to avoid that single point of failure.
- [17:35] Plan for the next CIP kernel: pick the next upstream long-term release (the speaker guesses 4.20, not yet out) and line it up with Debian's kernel choice. A real-time (RT) variant is also maintained, since controllers must meet deadlines; RT patches were not yet in mainline Linux.
- [21:38] Testing: a "board at desk" setup lets one developer run build and boot tests on a real board, built on the open kernelci project; results go to a mailing list and a dashboard was in progress.
- [24:16] CIP joined Debian LTS as a partner. Debian LTS gives five years; CIP wants to discuss reaching ten. The initial core package set is very small; members need at least about 200 packages (UNCERTAIN wording), and Java is named as hard to keep for ten years.
- [27:02] CIP Core builds tiny custom root file systems from Debian source or binaries. They need sizes as small as 10 MB, cross-compiling, and reproducible builds; patches were sent to Debian's cross-build effort [30:06]. A joint talk was announced for later in the conference.
- [16:06] CIP follows an upstream-first policy: team members review upstream stable-kernel patches, post comments to the stable list, and then backport to the CIP kernel.
- [31:40] Debian's move to the machine-readable copyright format (DEP-5) matters to CIP for licence compliance; CIP offered to share its licence review results.
- [35:55] Q and A, advice to ordinary Debian maintainers: make packages build reproducibly and cross-build, run on every architecture, and keep tests.
- [43:16] Q and A: CIP has not tried safety certification (functional safety work is done elsewhere in Europe). [41:36] Large paying members have more say; CIP is hosted by the Linux Foundation, with a governing board and a technical steering committee.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Treat Debian LTS and our own pinned snapshot as the base of a long-support promise; state how many years a release is supported | Adapt | Release policy, docs/leap | Talk: long support is the core need of long-lived systems; (our note) a stated support period suits a box people keep for years |
| Offer the Debian real-time kernel (our note: linux-image-rt) as the RT variant, and check the CIP kernel only if we need 10+ years | Watch | Real-time kernel variant | CIP RT work is 4.4-era and aimed at industrial controllers |
| Copy the "board at desk" idea: a few real boards (Pi 5, Jetson) running boot tests after each build | Adapt | Testing, hardware lab | Our gap today is no automated real-board tests |
| Keep reproducible and cross-buildable packages for our own .deb files | Take | Image build, our .deb packages | Same demand CIP makes of Debian |

## Debian packages, tools and commands named
- Debian LTS (five-year security support)
- CIP kernel (SLTS) and CIP RT kernel, real-time Linux patch set (not yet in mainline in 2018)
- kernelci (open test project) and LTP (Linux Test Project)
- Reproducible builds, Debian cross-build effort, autopkgtest (named in Q and A, caption said "auto package test")
- The talk mentions three image-building projects that use Debian but the names are lost in the transcript (UNCERTAIN)

## One line from the talk
"Our civilizations land on Debian" (speaker's closing line, speech-to-text wording).
