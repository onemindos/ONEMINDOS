<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian FTP Team

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=AKVpRQsyJjg |
| Event and speaker | DebConf9 (2009), according to the archive link in the transcript header. The speaker is introduced by his nickname, heard as "Ganef" (probably "Ganneff", UNCERTAIN); he says he joined the FTP team in 2005 and became an FTP master in April 2008. |
| Length | 35 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — explains what Debian's archive gatekeepers check before a new package is accepted (licences, included source, Lintian); useful as a checklist for our own packages, otherwise team history |

## The answer first

One of the two Debian FTP masters (the archive team) explains who they are, how the archive grew, what the team checks when a brand-new package arrives, and how to join. Most of it is 2009 team history and staffing.

The part worth keeping for OneMind is the "NEW queue" checklist: is it legal to ship, is the full source included, are all copyright holders listed, does it pass Lintian (Debian's package checker). We should run the same checks automatically on every OneMind .deb and kit before we sign it.

## What the talk says

- [00:12] Plan: team history, the three roles in the team, the current work, and how to help or join.
- [00:54] History of the archive software: first ad-hoc scripts, then a Perl rewrite called "dinstall" (a name still used for the archive's regular run), then a Python rewrite called dak (heard as "Duck"), still in use. Early on there were no signatures on uploads; being allowed to upload was the only trust check.
- [01:46] The archive machine started under a desk and moved through many hosts; the first was a 66 MHz 486 with a few hundred megabytes of disk. At the time of the talk it is hosted at a US university.
- [03:23] Growth: from one architecture to 12 in lenny, with two kFreeBSD ports added for squeeze and AVR32 proposed. Lenny for all architectures needs 125 GB. Mirror pushes went from about one a day (around 1 GB) in 2005 to four a day averaging about 2 GB.
- [05:08] He lists who joined and left the team over the years and the current members: two FTP masters, two assistants and one trainee.
- [08:27] The FTP master job: maintain the tools that process uploads and move packages between suites; keep the archive running and legal; support the release and security teams, and soon the backports and volatile teams, whose archives are being merged in.
- [09:16] The assistant role (created 2005) can process the NEW queue (where first-time packages wait for review), change overrides (section and priority) and remove packages, without full rights. The trainee role (2008) can only read NEW and leave comments for a senior member to act on. Six trainees so far.
- [11:19] Removals: a semi-automatic report flags packages that are superseded or no longer built from source; maintainers' removal requests are collected from the bug tracker on a web page. They avoid removing anything other packages still need.
- [12:51] NEW checks, in priority order: keep the archive legal, keep package names sane, and only lastly reduce bugs; full quality review would make the queue ten times longer. Common checks: licence problems and non-free terms in the whole source, silly package splits (one upload tried 30 binary packages of one file each), policy violations via Lintian, and whether the source for everything is really included.
- [14:37] dak is mostly Python with some shell and Perl and one more language (heard as "z", UNCERTAIN), at least nine years old, with about 40 authors, so it is hard to maintain.
- [15:07] How to help: do QA work removing dead packages, tidy their bug page (correct removal-bug titles, close stale bugs), write code, or mail the team to join.
- [16:52] Plans: move the database code to SQLAlchemy; support source format 3.0; split long package descriptions out so English is just another translation, making index files smaller (and maybe dropping "pdiffs", which he calls flaky); replace sections with debtags; automatic Lintian rejects at upload for a small set of serious tags; automatic signing of build-daemon results; and throwing away binaries uploaded by maintainers so everything is rebuilt on Debian's own build machines.
- [22:20] Q&A: packages that embed another package's source (linux-modules-extra is the example) break the database model, so hidden suites keep old sources alive; a general fix is on the list.
- [24:38] Requests for clearer guidance on what NEW accepts get the reply "more people in the team means more answers". Trainee to assistant takes up to six months; assistant to FTP master about a year, based on trust and code work.
- [27:31] The NEW queue holds about 200 packages. He declines outside "pre-review" teams that would need trusted and untrusted reviewer lists; he wants more team members instead (five to ten hours a week each now).
- [30:02] Copyright files: list every copyright holder the licence requires; one missing name usually earns a reminder, several missing or other problems earn a reject. Urgent ordering of uploads (for example installer modules or library chains) can be requested by mail.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run Lintian on every OneMind .deb in CI and fail on serious tags | Take | Our .deb packages, CI | Debian's own gate uses it; we do not run it today (our check of the repo) |
| Keep a machine-readable debian/copyright (DEP-5 format) in each of our packages and feed it to our licence gate | Take | Licence tracking, SBOM | NEW reviewers check every holder is listed; our licence gate already reads licence data for Debian packages (our note) |
| Check that full source is published for everything we ship, including kits and firmware | Take | Licence tracking, kits, non-free firmware | The talk names missing source as a common upstream mistake; GPL/AGPL require it |
| Build every shipped binary in CI from source; never accept a developer-built .deb into a signed image or kit | Take | Build pipeline, signing, reproducible image | The talk says Debian plans to throw away maintainer-built binaries and rebuild everything on its own build machines (our note: so binaries provably match source) |
| Use a small, named "first-time package" review step (licence, name, source, Lintian) before a new package enters our repo | Adapt | Own apt repo, Market kits | A lightweight version of the NEW queue suits a small team |
| dak, overrides, sections, debtags | Not for us | — | Archive-scale tooling we do not need |

## Debian packages, tools and commands named

- dak (heard as "Duck") — Debian Archive Kit, the archive software
- dinstall — the old Perl tool, now the name of the regular archive run
- Lintian (heard as "LinkedIn") — Debian package checker; run on NEW uploads, auto-reject planned
- Katie — older name of the archive scripts (heard in the history part)
- cruft-report (heard as "craft report") — flags superseded or unbuilt packages
- buildd — build daemons; auto-signing of their results planned
- source format 3.0 ("source v3") — new source package format, being added
- debtags — tag system meant to replace sections
- pdiffs (heard as "pdiv") — incremental index downloads
- SQLAlchemy — Python database library dak is moving to
- tdebs / ddebs (heard as "tdaps and ddaps") — translation and debug-symbol packages, proposed
- linux-modules-extra — example of a package built from another package's source
- debian-cd — CD image builder that parses the archive
- BTS — the bug tracking system

## Open questions and things to verify

- The speaker's real name is not stated; only a nickname heard as "Ganef" (UNCERTAIN).
- All figures (12 architectures, 125 GB, 200 packages in NEW) are 2009 numbers.
- Which of the listed plans happened later (source-only builds, debtags, tdebs/ddebs, Lintian auto-reject) is not in the talk; check current Debian practice (our note).
- Some names in the history part are clearly misheard; they are left out here on purpose.
- (our note) Which Lintian profile and which tags should block our CI, and whether our own packages already carry DEP-5 copyright files.

## One line from the talk

"Is the source for everything included?"
