<!-- SPDX-License-Identifier: Apache-2.0 -->
# Tools inside Blends framework

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=7unGsEc2caQ |
| Event and speaker | DebConf18 (from the archive link in the transcript header; the speaker refers to 2018 and the coming "buster" release). Speaker not named in the talk; he says he is a physicist working in the Debian Med blend. |
| Length | 45 |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — Debian's own way to turn "task lists" into installable metapackages matches our kits; the rest is team and web tooling |

## The answer first
Debian "Blends" are curated groups of packages for one audience (schools, medicine, maps,
astronomy). Each group is written as simple "task files", and a tool called blends-dev turns
them into metapackages (empty packages that pull in a whole set) plus a tasksel menu. It
also checks that every listed package really exists and downgrades missing ones so the
metapackage still installs. OneMind's kits are the same idea. The most useful step: make our
kit manifest generate real metapackages the Debian Blends way, with the same "does it
exist in main?" check, instead of inventing our own format.

## What the talk says
- [00:21] Plan of the talk: metapackages, the "web sentinel" pages, team analysis, small queries on UDD, outreach to newcomers, and future plans.
- [01:20] Debian has over 30,000 packages and a new user cannot find what fits their work. Blends are focus groups: Debian Edu (schools), Debian Med (biology and medicine), Debian GIS (maps), Debian Astro, Debian Science and others.
- [02:43] Each blend has "tasks", for example a biology task in Debian Med with hundreds of packages. Tasks can overlap between blends (for example biology and chemistry share packages).
- [03:30] He sees blends as a bridge between upstream developers, Debian packagers and expert users, and teaches upstream scientists to package their own software.
- [08:15] Goal: "one click" install of everything Debian has for a field, by installing one metapackage.
- [09:41] blends-dev reads task files with Depends, Recommends and Suggests lines. If a listed package is not in main, it is turned into a Suggests so the metapackage stays installable. It writes the whole debian/control file and a tasksel description file.
- [11:13] Setup is small: a rules file that includes the one shipped by blends-dev (it uses dh), a stub control file with only the source header, and task files that look like control-file entries. Running `make dist` builds the source. Copying an existing blend's source is the easiest start.
- [13:14] In a task file, a blank line is needed between the depends/recommends part and a suggests-only list, or the tool misreads it.
- [14:18] A special "all" metapackage marks what matters most. He hoped blends would reach the Debian installer for buster; the request had been open since 2003.
- [15:00] New task-file format 1.1 (from blends-dev 0.7) keeps hard Depends as Depends; format 1.0 turned them all into Recommends.
- [16:20] blends-dev 0.7 can also write a JSON history of package counts per task and draft the changelog from task changes.
- [18:05] The "web sentinel" makes a page per task from UDD (the Ultimate Debian Database, which holds nearly all package metadata). It shows description, homepage, maintainer, whether the package is up to date with upstream, translations, screenshots, citations, and packages still in the NEW queue or unfinished in git.
- [23:20] Users rarely ask for anything, even when invited.
- [25:03] Bug pages per task, colour-coded by severity, aim to attract experts to fix bugs in their own field.
- [27:16] Team analysis: in Debian Med over 350 packages had only one committer, unlike the Perl team where most packages have several. One-person "teams" are a risk.
- [31:09] Handy UDD queries: packages not listed in any task; packages in a task sorted by popularity (popcon) with a column showing whether they have an autopkgtest (automatic package test); packages sorted by last upload to find stale ones before a release.
- [36:14] Outreach: a "Mentoring of the Month" effort; he says Debian Med has drawn 19 Debian developers (about 2% of all), and 14 of those newcomers are still active in it. He sponsors uploads only once the newcomer has added the package to a task page.
- [38:49] Future: better web layout, a more flexible Python module in blends-dev (worked on by another contributor), maybe Ubuntu bug data.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Generate one metapackage per kit from our kit manifest, using blends-dev task files or the same pattern | Adapt | Kits, offline packs, own .debs | Debian native first: Blends already solve "one list makes one installable package"; our plan already names Pure Blends as the model |
| Add a CI check that every kit package exists in trixie main at our pinned snapshot; fail or downgrade missing ones | Take | Kit build, CI | Same check blends-dev does; stops a kit breaking when a package leaves Debian |
| Use Depends only for what a kit truly needs, Recommends for the rest | Take | Kits | Matches format 1.1; keeps kits small and removable (our note) |
| Query UDD (popcon, autopkgtest presence, last upload, open bugs) to rank kit packages | Adapt | Kit curation, licence/CVE review | A cheap health score for 52 kits; stale or untested packages get flagged (our note) |
| Reuse blend lists (Debian GIS for offline maps, Debian Science, Debian Edu) as kit sources | Adapt | Market kits, offline map | Debian experts already curated them (our note) |
| Build a public web page per task like the web sentinel | Not for us | Website | Nice, but our Market UI already lists kit contents |

## Debian packages, tools and commands named
- blends-dev — builds metapackages and tasksel files from task files — in Debian (version 0.7 mentioned)
- tasksel — installer menu of tasks — in Debian
- debhelper / dh — packaging helper used by the blends rules file — in Debian
- UDD (Ultimate Debian Database) — database of package metadata — Debian service
- web sentinel — task web pages built from UDD — Debian service (blends.debian.org)
- DDTP — Debian description translation project — Debian service
- screenshots.debian.net — package screenshot service — Debian service
- popcon — popularity contest statistics — in Debian
- autopkgtest — automatic package tests — in Debian
- lintian — package checker — in Debian
- Salsa (GitLab) and Alioth — Debian code hosting, old and new — Debian services
- Blends named: debian-edu, debian-med, debian-gis, debian-astro, debian-science, debichem, debian-games

## Open questions and things to verify
- Did blends ever get into the Debian installer (buster or later)? The talk only states the hope. (our note: verify)
- Current blends-dev version and task-file format in Debian 13; the talk names 0.7 and format 1.1 only.
- Can blends-dev run against our pinned snapshot mirror (not live testing) to decide Depends vs Suggests? Not stated.
- Is UDD's public mirror still available for scripted queries today? (our note: verify before building on it)
- The speaker said the translation link may have moved to a new host; UNCERTAIN which.

## One line from the talk
"Just install the meta package and you are done."
