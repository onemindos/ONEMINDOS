<!-- SPDX-License-Identifier: Apache-2.0 -->
# The Policy and RC bug goulash

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=v_id_VLm16Y |
| Event and speaker | DebConf7, 2007 (from the archive link in the transcript header); speaker not stated in the talk (a Debian Policy maintainer, one of two active ones) |
| Length | 62 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — Useful background on how Debian rules are ranked (must/should/may), but it is a 2007 process talk about editing Policy, not about building images. |

## The answer first
The speaker wants to rewrite Debian Policy from scratch and fix how policy changes are handled. For OneMind this is background only. It shows how Debian ranks its rules (must, should, may) and why the speaker wants every "must" to count as a release-blocking bug (today it does not always). It gives a good model for our own rule list.

## What the talk says
- [00:10] Two goals: reorganise the several policy documents, and repair a stalled change process. Only two people are active, and hundreds of bugs sit unresolved in the bug tracker (BTS).
- [03:00] Policy mixes very different kinds of rules: things needed so the system integrates, upgrade smoothness, QA rules (such as library symbol versions), user-promise features (config edits never lost on upgrade, at about 04:10), and plain taste (about 06:30).
- [07:20] Rules are ranked "must", "should", "may". At about 08:30 the speaker says the labels are inconsistent; if they were right, the release team would not need its own list of release-critical (RC) bugs.
- [08:50] Many side policies exist (Perl, menu, Emacs, X, web apps, SELinux, and others). They used to be merged into the main policy; that stopped. With so many documents it is getting hard to tell whether a package is policy compliant (about 11:10).
- [11:20] Many rules have no recorded reason. Proposal: every policy change must come with a patch to the Lintian checker (or the Python-based Linda), at about 12:30. Later (about 27:30) each rule is to carry its text, a rationale, notes, and language-neutral checking pseudocode.
- [13:36] First radical proposal: throw out the current policy documents and write a new one from scratch. From about 15:20, in DocBook (a document format): one book with parts, buildable two ways, by severity (all musts first) or by subject (about 28:00). Stable anchors so other tools can link to a rule (about 41:40).
- [31:30] Wish: if Policy says "must", it should be a release-critical bug, with only listed exceptions. Start by writing the RC list first, then check which musts are missing from it.
- [42:40] Goals for the change process: changes must be technically correct, consistent, reviewed in the open (public mailing list), and handled on time. At about 51:36 comes the state machine: report, discussion, call in experts, draft wording, sign-off, last-call announcement. Strict time limits (about one to two months), tracked with BTS user tags. Stuck or controversial items go to the Technical Committee.
- [05:05] Policy has no way to stage a complex change with a transition period (the build-arch and build-indep targets are the example). Later (about 44:20): a change that makes many packages instantly buggy needs a transition plan, and exceptions should be rare.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Give each OneMind rule a level (must/should/may), a reason and a check | Adapt | docs/DECISIONS.md and CI gates | Rules with a written reason and an automatic check survive staff changes (our note) |
| Use Lintian as the checker for Debian policy compliance | Adapt | Our own .deb packages | Run Lintian on our packages in CI (our note) |
| Policy rewrite and BTS process | Not for us | None | Debian-internal governance; no action |

## Debian packages, tools and commands named
- debian-policy (the Policy package), Lintian, Linda (old checker)
- dpkg; "gen control" and "gen changes" in the talk (UNCERTAIN: probably dpkg-gencontrol and dpkg-genchanges)
- DocBook; "Debian Doc" (the old Debian document format; package name debiandoc-sgml is our reading)
- Debian bug tracking system (BTS), user tags
- Developer's Reference

## One line from the talk
"Policy is not a stick to beat maintainers with." (a saying repeated for years, per the talk)
