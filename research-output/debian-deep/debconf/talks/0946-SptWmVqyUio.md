<!-- SPDX-License-Identifier: Apache-2.0 -->
# Let's start salvaging packages!

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=SptWmVqyUio |
| Event and speaker | DebConf18 (from the archive link in the transcript header); an open discussion session led by the author of the proposal (addressed as "Toby" by others, UNCERTAIN); the speaker does not give a full name |
| Length | 43 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — Debian community process for taking over abandoned packages; no technical content for our image |

## The answer first
This is a discussion about a proposed rule for how a new volunteer can take over a Debian package whose maintainer has gone quiet. It is about people and process, not technology. It gives OneMind almost nothing, except a small lesson: if we ever ship packages into Debian, or depend on a package that looks abandoned, there is a defined path to rescue it.

## What the talk says
- [00:25] The proposal: when a package looks abandoned, a volunteer files a bug of "important" severity called an intent to salvage (ITS). Not "serious", so the package is not thrown out of the next release by accident [02:27-02:48].
- [02:51] The current maintainer, team or co-uploader can say no, and then the process stops. If they say yes, it is a normal hand-over. If they stay silent, the volunteer uploads a non-maintainer upload (NMU, an upload by someone other than the maintainer) that also changes the maintainer, delayed by 7 days.
- [04:00] A package counts as salvageable if it needs work (unpackaged new upstream versions, open bugs, QA problems), and only a source upload can fix it. Plus at least one activity test: about six months with no visible maintainer activity, repeated NMUs with no follow-up, a pending library transition, or more than one unpackaged upstream version where the older request is over a year old [04:46-06:21].
- [07:04] Debate on the time limits. Some feared a six-month or one-year wait kills the volunteer's interest. Others said one month is too short and that an answer like "I am busy, next month" counts as activity [07:25-11:44].
- [12:29] Participants shared past cases: one person took over a library package that blocked a compiler transition by moving it to the QA team; the proposal would have made that legal. Another handed over six packages by simply offering them [17:22-18:34].
- [19:21] Question: why not just orphan the package? Answer: orphaning needs the maintainer to act, and the MIA (missing-in-action) team process is all-or-nothing for all of a person's packages [20:02-22:00].
- [24:46] The idea has been discussed for several years with consensus but no action. The plan is to write it into the Developer's Reference (devref), not Policy, since Policy covers package contents [25:46-26:57].
- [14:26] Packages that belong to a loosely run team are also eligible; teams get no special status and may object, but the speakers suggest a team should treat the request as a chance to gain a member [14:53-17:04].
- [27:49] The MIA team today tells would-be adopters to come back in half a year, which loses their interest. Next step agreed: another draft and a patch to devref before the next DebConf [31:53-32:10].
- [36:09] Non-uploaders (Debian Maintainers) still need a sponsor. An ITS bug may make sponsors more willing [37:21]. Ideas for later: a tag for "needs salvaging" found during bug triage [38:40-40:42].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Know the ITS route for a package we depend on that has gone stale | Watch (our note) | Pinned snapshot package list, licence and CVE tracking | An abandoned Debian dependency is a supply-chain risk we may need to flag |
| Keep our own .deb packages with named maintainers and a team | Adapt (our note) | Our own .deb packages | Avoids our packages becoming the "stale" case ourselves |
| Join the debate | Not for us | n/a | Community policy, not our build |

## Debian packages, tools and commands named
- Debian bug tracking system (BTS), bug types ITS and ITP, severity "important"; orphaning a package
- NMU and DELAYED upload (delay of 7 days)
- Debian Developer's Reference (devref), Debian Policy
- MIA team (missing-in-action team), Debian QA group
- Debian Maintainer (DM), sponsoring, mentors.debian.net
- libcdio (example of a rescued package)

## One line from the talk
"We can't build the system on the basis of developers are hostile to Debian."
