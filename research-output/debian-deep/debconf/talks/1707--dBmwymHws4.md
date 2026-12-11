<!-- SPDX-License-Identifier: Apache-2.0 -->
# RC bug fixing + NMU = Fun

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=-dBmwymHws4 |
| Event and speaker | DebConf10 (from the archive link); the session leader is not named in the talk; several audience members speak |
| Length | 41 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — Debian community process (who may fix whose package); little to build, some useful habits for our own fixes |

## The answer first
This is a discussion about Debian's own working culture: fixing release-blocking bugs in other people's packages. It gives OneMind almost nothing to build. A lesson we could borrow (our note) is how to deal with a stale or buggy package: ask first, make a small fix, and send it back.

## What the talk says
- [00:20] A "release critical (RC) bug" is a bug serious enough to block a Debian release. An "NMU" (non-maintainer upload) is when someone other than the package's owner uploads a fix. The leader tried to fix one RC bug a day and blog weekly, to encourage others.
- [03:10] Over about 26 weeks he made roughly 180 NMUs. He got no complaints, a few cases where the maintainer uploaded their own fix over his, and many thanks. About ten others copied him. He says the myth "NMUs are unwelcome" did not hold. [05:16] He argues many RC bugs are plain packaging bugs that anyone can fix.
- [02:40] His reason: the model where each person only cares about their own packages does not scale as the archive grows, so release work needs to be shared.
- [09:30] Discussion: an NMU of an active owner's package is very different from one of a package untouched for years. [12:20] Suggested handling for long-dead packages: a QA upload, or start the "MIA" (missing in action) process. Minimal changes are the NMU habit, though some argue old packaging should be refreshed.
- [13:10] An outside voice argues that teams, not single owners, are the only thing that will scale to tens of thousands of packages, and that it must be clear who to contact.
- [17:00] The wiki list "low threshold NMU" (owners saying "just go ahead") is judged outdated and rarely read. Ideas: a control-file field, or a note in README.source. [35:40] The current delay rules were defended as good enough: fix for an old serious bug 2 days, RC or important bug 5 days, anything else 10 days.
- [21:40] Version control (VCS) is awkward: NMUs go to the archive, not to the team's git or svn, so the owner must merge the diff later. Subscribing to the bug and package tracker after an NMU is advised so you hear if it broke something.
- [32:00] Finding a good RC bug to fix is half the work (a bug tracker maintainer says so at [40:00]). Tips: pick bugs a couple of weeks old (active owners fix new ones fast) and ones that affect the next release.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| When a Debian package we depend on has a release-critical bug, send a small, polite, tested patch to the Debian bug tracker rather than carry a private fork (our note, not said in the talk) | Adapt | Image build, Debian native first | Keeps our pinned snapshot close to Debian; fewer private patches to maintain |
| Use the RC bug list of packages in our image as an input to the CVE and licence gate | Watch | CVE scan gate, SBOM | The tracker lists blockers by package (our note); cheap extra signal |
| Debian's NMU delay rules and QA process | Not for us | none | Rules for Debian developers only |

## Debian packages, tools and commands named
- NMU, delayed upload queue (delayed/2, /5, /10), QA upload, MIA process
- Debian bug tracking system (BTS), UDD (Ultimate Debian Database), debdiff
- devscripts (pts-subscribe), git-import-dsc, Alioth (old hosting service)
- Package tracking system (PTS), Developer's Reference section on NMU

## One line from the talk
"A lot of thank you and really, really few flames."
