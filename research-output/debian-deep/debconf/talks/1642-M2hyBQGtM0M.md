<!-- SPDX-License-Identifier: Apache-2.0 -->
# Stable Release Management and the future of Debian Volatile

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=M2hyBQGtM0M |
| Event and speaker | DebConf10 (named in the archive link of the transcript header). The host introduces the two Stable Release Managers as Philip Kern and "Adam Barrett" (the second name may be misspelled by the speech-to-text: UNCERTAIN). |
| Length | 46 min |
| Area | update |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good background on how Debian ships fixes into a released stable, and what users expect from it |

## The answer first
The talk explains how Debian updates a released "stable" version in careful steps: review, a test suite called proposed-updates, then point releases every few months. For OneMind, which is built on Debian 13 stable, it shows what kind of fixes we will and will not receive, and why we need our own path for fast-moving data and software.

## What the talk says
- [01:47] A point release is a planned date when reviewed packages are copied from "proposed updates" into stable. New install media are built, and the kernel and installer teams are coordinated. It needs many teams present at once.
- [04:07] Everything in proposed updates is now reviewed by the release managers, who read the code differences. A web tool checks versions and installability, and tracks missing builds on all architectures.
- [06:23] Almost nobody in the room tested proposed updates. They asked for volunteers to enable it on non-production test machines and report problems through the bug tracker.
- [12:03] Plan: stable point releases about every two months, the old stable every four months, with a published timeline. Past mistakes: two releases landing at the same time overloaded the install-media team.
- [13:34] Some packages need updates that are not security fixes: time-zone data (countries change daylight-saving rules with a week of notice), the ClamAV virus scanner (upstream changes interfaces in bug-fix releases), and chat-protocol libraries. "Volatile" was a separate archive for this, run by one person on old software.
- [17:23] Proposal: fold volatile into the normal archive and mirrors, under a name like "updates", enabled by default in the installer, with its contents also merged at the next point release. At [44:26] they said they were fairly sure it would be there for squeeze.
- [20:25] Acceptance rule for stable: fix a security issue, a bug of severity "important" or higher, an install or build failure, or bring architectures back in sync. Keep diffs minimal. Wish-list items are refused. A few packages (PostgreSQL, ClamAV, Mozilla browsers) get new upstream versions.
- [24:07] Kernel and hardware: for Lenny there was no "half release" with a newer kernel, only some driver backports; nothing was decided for squeeze. A user said new servers needed the backports kernel for firmware. Lack of hardware support counts as an important bug and can be fixed in stable [45:14].
- [25:27] Why the half release was hard: many out-of-tree kernel modules (for example OpenAFS) were not rebuilt for it, and they need much newer upstream versions to match a new kernel.
- [31:14] CA certificates could be refreshed through volatile, but their packaging is fragile and each program (Mozilla, Java, Konqueror) keeps its own certificate store; a shared store was called desirable.
- [34:45] Version-number rules for uploads to stable were not written down; suite-name suffixes may sort wrongly, and binNMUs use +bN.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Plan a regular rhythm: follow Debian point releases, rebuild our pinned image after each, test before shipping | Adapt (our note) | Image build (snapshot pins), RAUC updates | Point releases are Debian's only normal way fixes reach stable; pinned snapshots must be advanced on purpose |
| Treat time-zone data, CA certificates and virus or threat data as fast-moving content outside the OS image | Adapt (our note) | Offline packs and signed kits | Debian will not push these quickly; our signed add-on packs can |
| Enable proposed-updates on our hardware lab and test VMs, never on shipped boxes | Take (our note) | Hardware lab, QEMU test batteries | Gives early warning of breakage; Debian asked for exactly this kind of tester |
| Note the version suffix rules (+debNuN, +bN) when naming our own .deb versions (our note) | Watch | Our own .deb packages | Wrong suffixes sort badly against Debian's updates |

## Debian packages, tools and commands named
- proposed-updates (suite), stable point releases, security archive
- release.debian.org (review tool and todo list)
- debian-installer, Debian kernel team
- volatile, volatile-sloppy (later called stable-updates, our note)
- tzdata, clamav, ca-certificates, iso-codes
- postgresql, tor, iceweasel and icedove (Mozilla packages), pidgin and libpurple
- debtags (limited-support and unsupported tags), security tracker
- dose-style installability checks (UNCERTAIN: named as "it or step check"), piuparts
- dpkg-shlibdeps symbols files, binNMU (+bN)
- backports kernel

## One line from the talk
"We would really prefer that you have actually tested it in unstable first."
