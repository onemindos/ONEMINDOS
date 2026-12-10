<!-- SPDX-License-Identifier: Apache-2.0 -->
# What I Learned while rewriting the d/copyright file for rsync

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=nmzBj5MOGMI |
| Event and speaker | DebConf25 (from the archive link in the transcript header). Speaker introduced as Matheus Polkorny (spelling UNCERTAIN), a Debian Maintainer from Brazil since this year; first talk he has ever given |
| Length | 22 min |
| Area | legal |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a beginner's walk through one licence file; useful as a short tool list for our own .deb packages, nothing that changes our design |

## The answer first

This is a newcomer's story of rewriting the licence file of one old Debian package (rsync) into the modern, machine-readable layout.
For OneMind it gives a short, practical tool list for writing the `debian/copyright` file of our own .deb packages and kits: scan with `licensecheck`, compare with `debmake -k`, look up how others wrote odd cases on Debian Code Search, then check by hand.
The single most useful thing: write every OneMind package's licence file in the machine-readable format from day one, so our licence gate and SBOM can read it instead of guessing.
The talk is thin on answers. Several of the speaker's own questions stay open.

## What the talk says

- [00:00] The session chair says he first uploaded rsync to Debian in 1996 and is glad someone still looks after it.
- [01:00] The speaker began contributing in 2023, became a Debian Maintainer (an uploader with limited rights) this year, and works at a Brazilian public research institute (heard as "IPT", UNCERTAIN) on work for Lenovo.
- [01:57] `debian/copyright` is the file in every Debian package that lists who holds the copyright and which licence applies. It ships next to the program because a compiled program or library cannot carry that text itself. On an installed system it sits in the package's documentation folder.
- [03:04] A DEP is a Debian Enhancement Proposal, a written proposal for improving how Debian works. DEP-5 is the one that defines a machine-readable layout for the copyright file. It dates from 2012 and is now accepted and referenced from Debian Policy (the rule book for packages). Policy says the format is optional.
- [04:51] The old style was one free-text block for the whole project. The new style lists files, licence and holder one group at a time. That makes later updates easier because you can check file against entry.
- [05:42] rsync's copyright file had not been updated for about 13 years. The speaker guesses the old free-form layout made people avoid it.
- [06:06] Lintian (Debian's package checker) has a tag that flags packages not using the DEP-5 format. Its list shows a great many packages still on the old style, so there is a lot of this work left.
- [06:52] For a beginner the job is hard: the rsync file is about 500 lines with several different licences, the work is dull, and the FTP masters (the team that reviews new packages; name heard unclearly, UNCERTAIN) may still reject the result.
- [07:45] Tool 1, `licensecheck`: scans the source tree and prints the licence and holder it finds per file. Not perfect, but a good first draft. A packaging template tool (heard as "DegaMaker"; `debmake` or `dh_make`, UNCERTAIN) usually gives the starting file.
- [08:47] Tool 2, Debian Code Search (a website that searches all Debian source code): restrict the search to `debian/copyright` paths and search a word such as "exception" to see how other maintainers wrote the same tricky case.
- [09:48] Tool 3, a check mode heard as "make dash k" (most likely `debmake -k`, UNCERTAIN): compares the copyright file against the source and reports mismatches. In the demo he deleted one file's entry on purpose; the tool then reported that this GPL-2 file had fallen under the GPL-3 catch-all entry.
- [11:07] Tool 4, plain text search (`grep`, and a faster variant, probably ripgrep, UNCERTAIN). In the end you still open the source and the copyright file side by side and check file by file.
- [12:04] Lesson: the copyright file describes the source package, not the built result. A generated file that upstream committed to the source must be listed, even though the build regenerates it. A file that only appears at build time is not listed.
- [13:20] Open cases the speaker could not find documented: a licence with two exceptions at once (he joined both in one licence short name); at [14:12] a file whose copyright holder is a company but which also names a person as author (he listed only the company); and at [15:11] whether everyone named in the upstream changelog or commits should be listed (he listed them all).
- [16:09] Next step: he plans a practical guide on writing or rewriting the file, first on the Debian Brasil wiki, later on the Debian wiki.
- [17:02] Questions. One person adds two tools: `lrc`, which checks an existing machine-readable file and uses `licensecheck` underneath, and `decopy`, which helps create or update the file. At [18:27] another asks him to collect his answers as a FAQ. At [19:31] a maintainer says he ran one of the tools on one of his own packages and found licence entries that need fixing.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Write `debian/copyright` in the machine-readable (DEP-5) format for every OneMind .deb and kit | Take | Our own .deb packages, kits | A per-file, structured licence list can be read by tools. (our note) It lines up with the licence gate we already run on the image, which reads package licence data. |
| Run `licensecheck` over our source and each vendored dependency when a package is created or bumped | Take | Package build in CI, licence tracking | Cheap first draft of who owns what per file. The talk says it is not perfect, so a person still checks the result. |
| Add a CI step that compares the copyright file to the source (`debmake -k`, or `lrc` from the audience tip) | Adapt | CI for our packages | The file rots silently, as rsync's did for 13 years. In the demo this check caught a GPL-2 file sitting under a GPL-3 catch-all. (our note) A check on every change stops that; verify which of the two tools gives the cleanest pass/fail before wiring it. |
| Run Lintian on our .debs and treat licence-file tags as findings | Take | CI for our packages | The talk shows Lintian has a tag for copyright files not in the machine-readable format. (our note) Debian native first: Debian already has the checker. |
| Remember the rule "copyright file = source, not build output" when we vendor generated files | Take | Kits and offline packs | The talk's rule: list what is in the source, including generated files that are committed there. (our note) Our packs bundle prebuilt and generated content, so this case will come up. |
| Use Debian Code Search to copy the wording pattern for unusual licences (exceptions, AGPL notes) | Take | Licence tracking (DFSG, AGPL flagged) | The speaker's own method for a licence exception. (our note) The same search works for AGPL notes; faster and safer than inventing our own wording. |
| Follow the speaker's planned guide and FAQ on the Debian wiki | Watch | Builder briefing | It may answer the open cases (double exceptions, company versus author). Not published at the time of the talk. |

## Debian packages, tools and commands named

- rsync — file copy and sync tool; the package whose licence file was rewritten — in Debian (the talk says since 1996).
- debian/copyright — the per-package licence and copyright file — part of every Debian package.
- DEP-5 (machine-readable copyright format) — the structured layout for that file — referenced from Debian Policy; optional.
- Debian Policy — the rule book for Debian packages — shown in the talk.
- lintian — Debian's package checker; has a tag for packages without the DEP-5 format — in Debian.
- licensecheck — scans source files for licence and holder — used in the demo; the talk treats it as a normal Debian tool.
- debmake (heard as "DegaMaker" and "make dash k", UNCERTAIN) — packaging template tool with a copyright comparison mode — used in the demo.
- Debian Code Search (codesearch) — website that searches all Debian source — a Debian service, not a package.
- grep and a faster grep variant (probably ripgrep, UNCERTAIN) — text search — named only in passing.
- lrc — checks an existing DEP-5 file; uses licensecheck underneath — suggested by an audience member.
- decopy — helps create or update the copyright file — suggested by an audience member.

## Open questions and things to verify

- The correct way to write two licence exceptions on one licence was not settled. The speaker's own solution is a guess, by his own account.
- Company holder versus named author: he listed only the company and was not sure it is right. Verify against Debian Policy before we copy the pattern.
- Whether to list every person named in changelogs or a file full of contributor e-mails: no answer given.
- A question about finding conflicting licences (GPL-2-only next to GPL-3 code) was asked but not really answered. (our note) This matters to us for AGPL and GPL mixes in kits; our licence gate is the place to catch it, not this file alone.
- UNCERTAIN hearings: the speaker's surname, his employer's name, the Policy section number, "DegaMaker" (`debmake` or `dh_make`) and "make dash k" (taken as `debmake -k`), "hippy graph" (taken as ripgrep). The transcript also says the format is "32 years" old; from the 2012 date it is clearly 13.
- (our note) Check which of these tools are in Debian 13 and which gives machine-readable output we can feed to the SBOM.
- Whether the promised wiki guide exists now.

## One line from the talk

"about the source code, not about the build package"
