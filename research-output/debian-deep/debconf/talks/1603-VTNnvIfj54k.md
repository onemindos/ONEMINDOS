<!-- SPDX-License-Identifier: Apache-2.0 -->
# Derivatives Roundtable

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=VTNnvIfj54k |
| Event and speaker | DebConf11 per the transcript header; a round table with people speaking for Univention Corporate Server, Ubuntu, Grml, Tails and the Debian Pure Blends, plus audience comments |
| Length | 44 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — OneMind is a Debian derivative, but this 2011 round table is mostly about community relations; only the stable-base, security-timing and backports points are usable (lowered from 3) |

## The answer first
Several Debian-based projects explain how they work with Debian: stay on stable, wait for a point release, send patches back, and file bugs with clear tags. Nobody has big complaints. For OneMind the useful parts are the "stay close and give back" habits, the security timing problem for ready-made images, and the backports question.

## What the talk says
- [01:01] Univention builds a server distribution on Debian stable, not on snapshots (then on Lenny, moving to Squeeze). It waits for the first or second point release, so most awkward bugs are already fixed [13:41]. It rebuilt all of Debian squeeze from source (about 15,000 packages) and hit only about 10 build failures [14:08]; the speaker believes patches were sent for nearly all. The first from-scratch rebuild took about a month, and at that stage it is enough that it boots [27:03].
- [03:40] Grml is a rescue live system on Debian unstable. Tails is a privacy live system on stable, built with the Debian Live toolkit. Pure Blends are target-group flavours kept inside Debian.
- [07:49] Needs from Debian: very little. Ubuntu asks that Debian maintainers contact the person behind a change instead of blaming "Ubuntu" as a whole. Univention's pain is old X graphics drivers on stable, which Debian cannot fix.
- [09:09] Tails ships fixed ISO images, so a security update two days after release means re-issuing the whole image. They ask for advance notice of security uploads. The security person answers that browser updates follow a monthly upstream schedule, and Debian's fix follows within one to three days.
- [14:41] How derivatives help back: Univention sends patches straight to upstream for fast-moving virtualisation software; Grml runs daily builds and catches bugs early; Tails brings many non-expert users and an ISO that makes bugs easy to reproduce; Ubuntu forwards patches and sends new packages through Debian first.
- [30:30] An Ubuntu developer (Colin) says they user-tag everything they submit to Debian so patch flow can be counted: about 500 outstanding, 1,600 more recorded. He urges other derivatives to do the same.
- [18:40] Tails builds images from testing early in the release cycle, which acts as an automated test bed for installing its package set, followed by human testing.
- [30:02] Advice from the Pure Blends side: serve a user group inside Debian where possible and keep the derivative's own change small (the final relabeling).
- [35:35] Advice: for software only in your derivative, do not file a "please package this" request; package it yourself and file an intent-to-package, or ask for an adoption of an existing package.
- [38:18] Tails asks whether stable-based derivatives count as users for backports. They now pull from unstable, which costs build time and pinning upkeep. No clear answer; "rolling" releases are discussed as an idea, not decided.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Stay on Debian 13 stable and take security fixes from the stable security archive; be ready to rebuild an image when a fix lands | Take | Image pipeline, RAUC updates | The talk describes the "image goes stale" problem for Tails; our note: A/B updates make a re-issue cheap |
| Use stable-backports instead of mixing in unstable for newer packages (our note: Debian 13 has trixie-backports) | Adapt | Our own .deb packages, snapshot pinning | Avoids the pinning upkeep the Tails speaker complains about |
| Tag and track every patch and bug we send to Debian; package missing software for Debian itself | Adapt | Debian-native-first rule | Gives data on contribution and keeps our fork small |
| Rebuild key packages from source in CI to find build failures early | Watch | CI, SBOM, CVE gate | Univention did it at 15,000 packages with few failures (CI, SBOM and CVE-gate links are our note) |

## Debian packages, tools and commands named
- Debian Live toolkit (live-build family), Casper (live boot scripts), Plymouth (boot splash, replacing usplash)
- Debian backports (squeeze-backports at the time)
- Bug tracker (BTS) user tags; ITP and RFP bug types; NMU (non-maintainer upload)
- Samba, OpenLDAP (Univention's core stack)
- Iceweasel/Firefox security updates; unstable, testing, stable suites
- Debian Pure Blends (Debian Med, Debian Junior, Debian Edu)

## One line from the talk
"Just be bold. If you need some package, do it yourself."
