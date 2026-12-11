<!-- SPDX-License-Identifier: Apache-2.0 -->
# We need you to release Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=P9YrHmFC9vs |
| Event and speaker | DebConf16 (from the archive link in the transcript header); speaker Emilio, release manager for Debian 9 "stretch" |
| Length | 31 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — explains how Debian freezes and migrates packages; useful for timing our pins, little to build |

## The answer first
This is the release team's call for help before the stretch freeze. It shows how Debian decides what ships: freeze dates, release-critical bug counts, auto-removal of broken packages, and transition rules. For OneMind it is background that helps us choose when to snapshot and pin packages. It is not a technical recipe.

## What the talk says
- [00:40] The release team has two release managers, a stable team, and several assistants. They welcome new helpers.
- [01:34] The freeze for stretch was pushed back two months. Stages: transitions stop in November, urgency ignored in December (every package waits 10 days), soft freeze in January (no new packages), hard freeze in February (each fix needs an "unblock" request).
- [15:39] The reason for the delay: stretch is to ship Linux 4.10, which is a long-term-support kernel. Other planned versions: GCC 6.3, Python 3.5, Perl 5.24, GNOME 3.22.
- [04:12] Over 1,000 release-critical (RC) bugs affected testing, but only about 300 touched key packages. The rest could simply be removed from testing.
- [06:30] Auto-removal drops packages with unfixed RC bugs from testing. During the freeze, a removed package does not come back (the exception rule from the previous release is gone, at [12:38]). Removals continue during the freeze.
- [07:28] Transitions (a library changes its version and everything built on it must be rebuilt) became smoother. Leftover old-library files are ignored for migration, so transitions can move in under a day if you report them with test results.
- [09:00] How to do a transition: upload to experimental, get an automatic tracker, make sure it builds, rebuild all reverse dependencies, then file a bug with the release team. If a library has new development packages, check with the installer team too.
- [10:36] Fixes for stable must be filed as a bug with a reason, bug numbers, a changelog entry and a source diff. Wait for approval before uploading.
- [13:45] During the freeze, unblock requests need no pre-approval: upload to unstable, wait a few days, then ask. There is no automatic exception for uploads made just before the freeze.
- [14:29] Architectures: the ones already in the previous release carried over. A 64-bit little-endian port (captions say "Deep64EL", probably mips64el, UNCERTAIN) was a candidate. PowerPC and FreeBSD were at risk for lack of porters. A new architecture needs hardware run by Debian's admin team and a place in the main archive. Always file a bug, not an IRC chat or email, so requests are not lost.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Track Debian freeze dates when picking the snapshot we pin for each OneMind release | Adapt | Image build (snapshot.debian.org pins) | Pinning during a freeze gives a stable set; pinning mid-transition risks half-moved libraries (our note) |
| Check release-critical bugs and auto-removals for any package we depend on | Adapt | CVE gate, package list | A package removed from testing will vanish from our next pin (our note) |
| Do not join Debian release work now | Not for us | n/a | Out of scope for a small team (our note) |

## Debian packages, tools and commands named
- UDD (Ultimate Debian Database), the bug tracking system (BTS)
- experimental, unstable, testing, stable-proposed-updates
- debhelper compatibility levels, GCC 6 transition
- release.debian.org (bug reports for unblocks and transitions)
- debdiff (source diff), auto-remover, transition tracker

## One line from the talk
"If you send an email, it's very easy for it to be missed."
