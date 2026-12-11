<!-- SPDX-License-Identifier: Apache-2.0 -->
# Getting packages into Debian BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=YE8wzl6kDcI |
| Event and speaker | DebConf12 (from the archive link in the transcript header); presented by David Bremner, based on notes by another developer (name garbled, UNCERTAIN) |
| Length | 44 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a people-and-process talk on getting a non-member's package sponsored into Debian; useful only if we ever upstream a package |

## The answer first
This talk explains the social path for getting a new package into Debian when you are not yet a Debian developer: file an intent, find a sponsor, prove you will maintain it. It gives OneMind almost nothing for the build, since our own .debs live in our own repository. It matters only if we later offer a tool to Debian proper.

## What the talk says
- [05:33] Sponsoring means a Debian developer uploads a package for someone who has no upload key. About 3,000 of roughly 19,000 packages in unstable were sponsored (speaker's figures). Few are non-maintainer uploads, because there is a social barrier.
- [13:00] Newcomers face "command line shock": the whole process runs by mail, IRC and the bug tracker, not a web form.
- [13:59] Step one is an "intent to package" bug, to avoid two people doing the same work. Feedback on the development list is often harsh or absent; the speaker warns to expect it.
- [15:48] The mentors site runs basic checks (including lintian, the packaging linter) on uploads. Requests for sponsorship are now tracked as bugs in the Debian bug system. Feedback there is friendly.
- [18:16] The bottleneck is sponsors: there are more requests than people willing to upload. Working with a packaging team (Perl, Ruby) is the smoothest route and gives expert advice.
- [25:15] Pushback on new packages is really a test of commitment. One speaker suggests promising to maintain it for at least a release cycle (about two years). [31:39] Another counts about three years in total, including security support.
- [33:14] There is no hard rule for "good for Debian": no obvious security flaws, a real user community, and a reason to exist if similar tools already exist. The package description and copyright notice must be in English.
- [39:31] Bug severity is used to sort requests. Reported figures: 28 release-critical fixes sponsored in six months; 172 of about 210 update requests done, but new packages fare worse.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| If we ever want a tool in Debian itself, use the mentors and sponsorship path and join a team | Watch | Our own .deb packages | Only relevant if we upstream; our own repo needs no sponsor |
| Run lintian on our own .debs in CI | Adapt | Our own .debs, CI on GitHub Actions | The talk shows lintian as the standard first quality gate (our note: we may already do this) |
| State a maintenance promise for each package we publish | Adapt | Market kits, packaging docs | The talk says abandoned packages cost everyone (applying it to kits is our note) |

## Debian packages, tools and commands named
- lintian
- reportbug (heard as "report bug")
- mentors.debian.net
- Debian bug tracking system (BTS)
- intent to package (ITP) and request for sponsorship (RFS) bugs
- Gobby (shared notes)

## One line from the talk
"Sponsors are a scarce resource."
