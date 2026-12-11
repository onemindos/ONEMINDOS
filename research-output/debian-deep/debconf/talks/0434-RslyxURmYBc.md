<!-- SPDX-License-Identifier: Apache-2.0 -->
# Investigating a tier system for Release Architectures

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=RslyxURmYBc |
| Event and speaker | DebConf22 (from the archive link); speaker not named in the talk (a Debian release team member, who says he volunteers to work on Britney, leads an open discussion) |
| Length | 45 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a Debian project-politics discussion about CPU architectures; almost nothing we can use |

## The answer first
This is a group discussion about splitting Debian's CPU architectures into "tiers" (first-class and second-class). It is about how Debian runs its own archive and releases. It gives OneMind very little to act on, except one useful fact: which CPUs Debian treats as fully supported matters when we pick hardware.

## What the talk says
- [03:00] Today there are "release architectures" (full support, shipped in stable) and "ports" (unofficial archive, run by volunteers). A new port is rebuilt from scratch on Debian's own servers when it becomes official.
- [04:20] The idea: have two, three or more tiers. Fixing a broken architecture still needs porters (volunteers who adapt Debian to a CPU). Tiers do not do that work for them.
- [09:30] Problems on a tier 2 CPU must not block package migration on tier 1, and must not cause automatic removal of your package. For that reason tier-2-only bugs could not be rated above "important" [10:04].
- [11:00] The ports archive runs simpler software that throws old packages away at once. That breaks bootstrapping, so a proper archive tool (dak) would be needed. Mirror size is a worry.
- [19:00] Testing ideas: tier 2 never ahead of tier 1, kept in sync per architecture, and run mostly unattended because porters have little time [23:42]. The speaker wants Britney (the tool that moves packages into testing) to do this [24:48].
- [20:30] Build profiles could let a lesser tier drop big feature sets (for example Java or Haskell) [29:00]; some speakers would not allow that in tier 2. Other voices suggest a tier 3 or 4 for old CPUs such as m68k, where building without running tests is acceptable [21:45, 26:54].
- [32:30] The original proposal (by Adrian) already named the Debian sysadmin team (DSA), who run the official build machines, as the biggest obstacle. A split could be that DSA takes hardware for tier 2 only [33:16].
- [39:20] Why: the release team finds the "is this architecture still fit to release?" decision painful. Tiers would make it easier to move i386 down to tier 2 [41:15] and to bring ports up or drop old ones [42:30]. Nobody in the room objected [38:19]; the speaker volunteers for the Britney part only, and the archive-software (dak) part still needs a volunteer [38:31]. No decision was recorded.
- [16:02] Side point: on ports, mismatched binNMU versions in unstable once made OpenJDK impossible to install for cross-building, so keeping versions in sync matters.
- [43:00] A 32-bit PowerPC user says installs only work on days when the pieces happen to line up; migrating packages as groups would keep things installable.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Stay on amd64 and arm64 and note any tier change for i386, armhf, riscv64 | Watch | Hardware support list (old x86 PCs) | The talk says i386 may become a lower tier; what that means for security updates on old 32-bit PCs is not discussed (our note) |
| Do not plan around a tier system | Not for us | Image build | It is only a proposal; nobody committed to build it in the talk |

## Debian packages, tools and commands named
- britney (testing migration tool)
- dak (Debian archive software), mini-dak
- ftpsync / rsync mirroring
- autopkgtest (package test runner)
- build profiles
- Debian BTS (bug tracking system)

## One line from the talk
"Ideally, it would just be a switch in the configuration of Britney."
