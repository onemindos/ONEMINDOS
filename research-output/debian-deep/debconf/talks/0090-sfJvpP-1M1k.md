<!-- SPDX-License-Identifier: Apache-2.0 -->
# Package Acceptance in Debian: Challenges and Opportunities

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=sfJvpP-1M1k |
| Event and speaker | DebConf25, first day (the host says so). Speaker: Andreas Tille (the transcript spells the name Thiele or Tiller; UNCERTAIN spelling), introduced as Debian Project Leader in his second term. Format: a BoF (open discussion). |
| Length | 42 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — explains why new packages wait in Debian's NEW queue; useful if we ever upstream packages, and as a model for our own licence review |

## The answer first
This session is about the FTP masters, the small Debian team that approves every brand-new package and runs the archive. New packages wait in a queue called NEW, where every file is checked by hand for licence and copyright problems, on one locked-down server in the US. For OneMind, the lesson is twofold. If we ever want one of our packages in Debian itself, expect an unpredictable wait and prepare a clean debian/copyright file first. And our own kit/package licence gate is the same job Debian does by hand: we should keep ours automated and documented.

## What the talk says
- [00:42] The speaker opens by thanking the FTP master team and apologising for past criticism. His stated aim as DPL is to remove hurdles and get people talking, not to push an agenda.
- [04:21] Background: a BoF at the previous DebConf (in Busan), where an FTP master named Luke showed live how the work is done. Links and a text transcript are on the speaker's talks page.
- [05:02] One success from that BoF: dak (the Python software that runs the archive) gained an "accept plus bug report" option. A package can be let in while a release-critical bug records a missing copyright detail. Someone wrote the merge request after reading the BoF logs.
- [06:23] A long-wanted fix is still open: when a library's soname changes (its version in the file name) the new binary package name forces a manual trip through NEW. Auto-accepting these was asked for years ago, and FTP masters asked for a merge request about seven years ago; nobody has written it.
- [09:33] What FTP masters do: run the suites, make releases with other teams, code dak (Python plus PostgreSQL plus shell scripts), process NEW, handle overrides and removals.
- [11:23] On delays: much work is done fast but goes unseen. His bigger worry is unpredictability: two days or half a year, so you cannot plan around it.
- [12:56] Causes named: every file is reviewed by hand; legal uncertainty about US export law; all review must happen on one host that the reviewers may not download from; and the team is a "black box" with no guidance on how often it is fine to ping them on IRC.
- [14:40] Team ideas: split into a licence-review role and a tools/release role (suggested by a team member); a new trainee was recently onboarded; a brainstormed idea of time-limited membership so the copyright-checking job feels less endless.
- [17:23] Tooling: one main contributor; the dak test suite could improve. He was told a script already exists to create your own dak instance in a virtual machine, and a second test instance would make merge requests easier for outsiders.
- [18:25] Releases: point releases are well documented and frequent; full releases are knowledge-heavy and need many teams for a whole weekend. He suggests a documentation writer shadow the next release, and maybe release training in a VM.
- [20:40] Ideas to unblock NEW: tag packages that matter for a transition; a "gateway to NEW" on Salsa where other developers review a package (especially its copyright file) before upload; better status visibility. An audience member suggests Apache-style "+1" votes; the speaker says openSUSE accepts a package after several reviewer approvals.
- [24:08] Legal history: US crypto export rules once meant the NEW host had to sit inside the US. He says the law changed in 2021; lawyers are being consulted, and moving the host out of the US could let reviewers download and use their own tools, or allow a second host. Nothing changes before the trixie release.
- [29:38] Audience asks whether dgit has the same problem; the discussion separates export rules from the separate worry of distributing files whose licence is not yet known.
- [32:23] Communication: a public IRC channel exists; the team also uses Salsa merge requests. He asks the FTP masters for a public to-do list of help wanted.
- [35:08] Summary of problems and action items: settle the legal question, improve documentation, start work on parallel review, recruit tool developers. He asks for volunteers in the room and on the session pad.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Before proposing any OneMind package to Debian, write a complete machine-readable debian/copyright file and get a peer review first (our note) | Take | Our own .deb packages | The talk says every file is checked by hand for copyright and licence, so a clean file saves reviewer effort; the "gateway to NEW" idea is peer review of exactly this before upload |
| Do not plan a release that depends on a package passing Debian NEW by a date (our note) | Take | Release planning | Speaker says acceptance time is unpredictable, from days to months |
| Keep our licence gate (DFSG check, AGPL flagged) automated and per file, with a written review checklist like the FTP masters' review notes on Salsa (our note) | Adapt | Kits, Market, SBOM, licence tracking | Same job Debian does by hand; automation plus a documented checklist avoids our own bottleneck |
| Use "accept with a tracked issue" for kits whose licence metadata is incomplete but clearly redistributable (our note) | Adapt | Kit/Market acceptance | Mirrors dak's new accept-plus-bug option; avoids blocking on paperwork |
| Write our own release runbook in enough detail that someone new could run a release (our note) | Take | Release, signing ceremony | The talk's concern: full Debian releases rely on knowledge in a few heads |
| Watch whether NEW review moves off the single US host | Watch | Packaging background | Could shorten waits for anything we upstream |

## Debian packages, tools and commands named
- dak — the Debian Archive Kit, software that runs the archive (heard as "duck"/"JAG") — Python, PostgreSQL, shell; Debian infrastructure.
- NEW queue — holding area where new source or binary package names wait for manual approval — Debian infrastructure.
- FTP master team — team that runs the archive and approves new packages.
- Salsa — Debian's GitLab — hosts review notes and merge requests for dak.
- dgit — Git-based upload and download tool — raised by an audience member.
- IRC — chat channel used to contact the team.
- PostgreSQL — database behind dak — named as part of dak.
- Python — language dak is written in — named.
- soname — the version part of a shared library's file name; a change renames the binary package and sends it to NEW.
- Point release — a monthly-ish update of a stable Debian release — described as well documented.
- Release-critical (RC) bug — a bug serious enough to block a package from a release — used in the accept-plus-bug option.
- debian/copyright — licence and copyright file every package must carry — central to the review (our naming; the talk says "copyright file").

## Open questions and things to verify
- Whether the legal review on moving the NEW host out of the US finished after DebConf25, and whether review can now be done on reviewers' own machines.
- Whether auto-accepting new binary package names after a soname bump was ever implemented.
- Whether the FTP master team was split into two delegations as discussed.
- The "gateway to NEW" project on Salsa is mentioned without a precise name (UNCERTAIN).
- The reviewer named "Jörg Jasper" and the author of the review notes heard as "John Witten" are likely misheard names (UNCERTAIN).
- The "law changed in 2021" claim is the speaker's statement; the talk does not cite which rule.
- The time the speaker gives for the earlier FTP master request (about seven years ago) is from memory of a mailing-list post, not a cited date.
- The talk names no numbers for queue length or average wait time, so the size of the delay is not measured here.
- (our note) openSUSE's "several approvals" review model is the speaker's description; check before citing it.
- (our note) None of this changes how we consume Debian packages from snapshot.debian.org; it only matters if we upstream our own packages.

## One line from the talk
"Time is not absolute. Time is prioritization."
