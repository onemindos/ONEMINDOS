<!-- SPDX-License-Identifier: Apache-2.0 -->
# The Supreme Court of DFSG-Free?

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=sgteZOJs-1M |
| Event and speaker | Bradley Kuhn, introduced by the session chair; the archive link in the transcript header points to DebConf16 (2016) |
| Length | 41 min |
| Area | legal |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a governance story about who decides whether a licence is "free" in Debian; useful background on AGPL, little to build |

## The answer first
The speaker tells how the AGPL (a licence that also covers software used over a network) was accepted as free in Debian, and argues that Debian's licence rulings are opaque and can be gamed. For us this is background: AGPL software can enter Debian main, but the project has no formal precedent system, so we must check licences ourselves.

## What the talk says
- [03:00] The speaker gives his own views, not those of his employer, and says he is not a lawyer. He calls Debian the most democratic free-software project, and says the licence-approval process is political like any other.
- [05:50] The DFSG (Debian Free Software Guidelines, Debian's test for "free") acts as a kind of constitution for the wider free-software world, so Debian rulings on licences matter far beyond Debian.
- [09:20] AGPL is a variant of the GPL that requires giving source code to users who reach the program over a network. He says he invented the idea behind it.
- [12:50] The FSF wrote it and cannot be neutral about its own licence. The OSI approved it very fast, then came under pressure (from Google) to reconsider, so Debian became the tie-breaker.
- [19:30] He admits that anyone who can upload to the "new queue" (where new packages wait for review) can force a licence decision at a moment of their choice. He chose the timing and a small program on purpose, and the ruling came out as he wanted.
- [22:50] An archive-team assistant told him they rule on packages, not licences, so there is no precedent system. Even so, in this case the archive team later that year (November, after a June 2008 upload) gave a long written ruling that answered each argument against the AGPL and declared it DFSG-free (at [23:40]). This is the one such written ruling he could find.
- [27:30] He questions whether licence interpretation was ever formally delegated to the archive team, says decisions are rarely written down, and suggests a separate panel or appeals body with published reasoning, like a court.
- [39:10] A listener replies that the archive team checks many things besides the licence, so single package decisions should not be read as licence rulings. The speaker agrees but says outsiders do not see that difference.

## What OneMind should do with it
| Action | Verdict | Which part of our OS | Why |
|---|---|---|---|
| Keep our own licence record (per package and per kit), with AGPL flagged, and do not rely on "it is in Debian so it is fine" | Adapt | Licence tracking, SBOM, Market kits | An archive-team assistant says there is no precedent system, and rulings are rarely written down (our note: so we keep our own record) |
| Prefer packages from Debian main when we can; that is the closest we get to a reviewed licence | Take | Image build, house rule "Debian native first" | (our note) A package in main was accepted by the archive team, though a listener says they also judge many things besides the licence |
| Do not follow the governance debate | Not for us | none | A Debian internal matter |

## Debian packages, tools and commands named
- the "new queue" and archive team (ftp-master) review
- DFSG, debian-legal mailing list
- AGPL, GPL, FDL licences
- an RSS reader package (UNCERTAIN name, "Yachta Reader")

## One line from the talk
"FTP masters do not decide on licenses. They decide on packages." (relayed by the speaker from an archive-team assistant)
