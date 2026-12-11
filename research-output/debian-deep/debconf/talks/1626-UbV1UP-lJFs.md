<!-- SPDX-License-Identifier: Apache-2.0 -->
# Quality requirements for software in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=UbV1UP-lJFs |
| Event and speaker | DebConf11 (named in the archive link of the transcript header); the speaker is not named in the talk. It is a birds-of-a-feather (open discussion) session. |
| Length | 42 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a discussion on judging upstream software quality; one idea (a scored checklist for what enters our Market) is useful |

## The answer first
The talk asks whether Debian should refuse software of low code quality, and how to measure quality with numbers instead of opinion. Nothing was decided. For OneMind the useful part is the idea of a simple weighted checklist for deciding which apps and kits we accept.

## What the talk says
- [01:20] The speaker packaged Hadoop and ZooKeeper (big-data tools), found upstream unwilling to take clean-up patches, judged ZooKeeper too poor for Debian and had it removed, which upset some users.
- [05:01] The Debian social contract promises a "best system" and "high quality materials", yet Debian policy has nothing on upstream code quality.
- [07:00] Argument for clean code: fewer hidden bugs, fewer security holes, easier porting (the speaker had to patch for ARM), software that lives longer.
- [10:25] Audience: uniqueness matters. Having only one tool of its kind, or a text-only variant, is a reason to include it. Debtags (Debian's package labels) and UDD (the Ultimate Debian Database) could help compare similar packages and find weak ones to remove.
- [15:32] Possible metrics: duplicate code, test coverage, complexity, language linters (JSLint, FindBugs, PMD), plus project health: public version control, bug tracker, long-term releases, sane versioning, documentation, real users. A project called DACA (Debian Automated Code Analysis) already tried this.
- [20:07] No hard limit can ever be Debian policy. Instead combine many weighted signals into one score, like a search ranking, and attach it to new-package requests. Popularity data (popcon, [24:41]) and a package's position in the dependency tree count too; the speaker's dream ([25:04]) is an upload portal that attaches the score to a new-package request.
- [27:22] Peer review: Google reviews every line. Debian reviews only through sponsoring for non-members. [32:17] A participant suggested trying peer review inside one team for six months; [40:00] another recalled "upload certificates" (reviews and checks attached to an upload, missing ones get the upload rejected).
- [36:55] Idea: a package with a low quality score would not move from unstable to testing automatically, only if the maintainer asks with a good reason; automatic release-critical bugs were judged unsustainable.
- [33:53] Debian lacks a clear process to remove poor packages; asking the archive team is simple when nothing depends on the package.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Write a short weighted checklist for accepting an app into the Market (maintained upstream, tests, licence, users) | Adapt (our note) | Market and kit signing, licence tracking | Gives non-technical review a repeatable, objective gate instead of opinion |
| Track popularity and "last upstream release" for each kit and flag stale ones for removal | Adapt (our note) | SBOM and CVE scan gate | Dead software becomes a security risk; a removal process should exist from day one |
| Run static analysers across the whole package set | Not for us | Image build | Too heavy (our note); the talk itself says it needs full-time developers. Our Trivy scan covers the security part |

## Debian packages, tools and commands named
- debtags
- UDD (Ultimate Debian Database)
- popcon (popularity-contest)
- lintian
- Coccinelle (spoken as "Coxinell", C code pattern search)
- Gerrit (code review on top of git)
- JSLint, FindBugs, PMD
- DACA (Debian Automated Code Analysis)
- patch tracker, sponsoring (how-tos on the Debian wiki)

## One line from the talk
"If you rely on crappy software, then you should be punished."
