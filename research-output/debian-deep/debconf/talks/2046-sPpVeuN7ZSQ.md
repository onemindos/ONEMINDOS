<!-- SPDX-License-Identifier: Apache-2.0 -->
# Securing the Testing Distribution

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=sPpVeuN7ZSQ |
| Event and speaker | DebConf5 (2005); Joey Hess, with a team member showing the daily routine (both per the transcript header and the talk) |
| Length | 44 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — shows why a rolling or "testing" base gets no security fixes on time, and how a small open team tracked CVEs per package |

## The answer first
Debian's testing branch cannot get security fixes quickly by design, so the speaker built a small public team to track every known hole against it. For OneMind it backs our choice of a pinned stable base (trixie) and shows the data model for a CVE gate: one list, per-package fixed versions, a generated report.

## What the talk says
- [01:06] Testing was insecure by design, in the speaker's view: a fix waits behind library dependencies, release-critical bugs, a 10-day (sometimes 2-day) delay, and builds on every architecture. Unstable has no security team either.
- [06:00] The testing security team formed five years after testing began; about 10 to 12 people on the list, two thirds not Debian developers, all work in public, with no access to embargoed information.
- [09:33] They first audited every advisory since the previous release: a handful of old holes had never been fixed in unstable, which showed the need for an independent check.
- [10:57] Method: CVE numbers (a shared ID per security hole) are added automatically to one list in a version-control repo; members claim a block, work out if Debian ships the software, and note the version where it was fixed.
- [14:31] A script compares fixed versions to what is in testing and builds a colour-coded page (remote holes in deep red, unclassified in yellow). The day's count was 55 open holes in testing and 24 fixed in unstable but not yet in testing [15:48].
- [18:33] Remedies: use the release-team power to force fixes through, a separate repository plus its own builders for testing advisories, and testing-proposed-updates. Target is to cut delays from 20 to 30 days to 3 to 4 days [32:26].
- [22:06] Asks of maintainers: put the CVE ID in the changelog, do not hide security fixes, respond fast (zero-day non-maintainer uploads otherwise), tag bugs correctly.
- [04:39] Testing attracts derived distributions and large sites that want fresher software than stable, but they must then do their own security support [05:35].
- [35:11] The data does not yet separate remote holes from holes that need a local user; colouring is a first step and richer metadata is planned.
- [25:50] His rough numbers for the year so far: half of stable advisories were not yet fixed in testing, a third were. He calls the comparison unreliable. A tool listing holes for only the packages installed on your machine was planned [34:13].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Stay on stable (trixie) plus the security archive, pinned by snapshot, and rebuild when security updates land | Take | Image build and RAUC update cadence | Talk: a testing/rolling base has no timely fixes; the pinning and rebuild cadence is our note |
| Make the CVE gate per package and version, with a recorded "fixed in" version and a visible report | Adapt | Trivy gate, SBOM | Same data shape as this team's list; also scan per-box installed packages (debsecan or Trivy, our note) |
| Track CVEs for our own debs, kits and k3s apps in one public list | Adapt | Own packages, Market kits | The open, claim-a-block routine scales to a small team (our note: we run it for our own packages) |

## Debian packages, tools and commands named
- CVE (MITRE list), Debian Security Advisories (DSA), Debian BTS with the security tag, testing-proposed-updates
- Subversion repo for tracking, apt-listbugs (as the model for a per-machine tool), dpkg (bundles zlib), NMU
- Alioth (project hosting at the time), packages.qa.debian.org (suggested place to list CVEs)

## One line from the talk
"It's basically insecure by design."
