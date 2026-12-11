<!-- SPDX-License-Identifier: Apache-2.0 -->
# Simplifying copyright using SPDX IDs

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=nHh1aiTzBO0 |
| Event and speaker | DebConf20 (from the archive link; the host welcomes him to DebConf); Stephan Lachnit, Debian contributor in the Games team (transcript spells it "Stefan Lachnitz", UNCERTAIN) |
| Length | 14 |
| Area | legal |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — confirms our habit of SPDX short licence names and points to a cheap automatic DFSG check for our licence gate |

## The answer first
SPDX licence IDs are short, exact names for licences (like "MIT" or "GPL-3.0-or-later"). The speaker proposes that Debian's machine-readable copyright file use them directly, so tools can fill the file in, check DFSG freeness automatically and count licences. For OneMind: we already put SPDX headers in our code and an Apache-2.0 DEP-5 file in our CLI package. The most useful step is to make our licence gate read SPDX IDs and map each to "DFSG-free / non-free / flagged (AGPL)" automatically.

## What the talk says
- [00:13] The speaker is a Debian contributor who maintains the gamemode package with Jonathan Carter and the Games team.

- [00:23] SPDX (Software Package Data Exchange) is a Linux Foundation working group. Its key product is a list of common licences, each with a short identifier, full text, a standard header, and flags for FSF and OSI approval (OSI is the Open Source Initiative).

- [01:22] Why use the IDs: they are short; they are exact (no more guessing which "BSD licence" is meant); and they are easy for programs to parse. A long GPL header shrinks to one line, and combinations like "MIT OR FSFAP" are also easy to read.

- [02:35] Debian already has DEP-5, the machine-readable format for the debian/copyright file. But only a few licence texts ship on every Debian system (like the GPL), so many copyright files paste full licence texts, which makes them long.

- [03:20] With SPDX IDs, dh_make (the tool that starts a new Debian package) could read the one-line headers in source files and fill in the copyright file automatically.

- [03:51] Debian could also check automatically whether a package is DFSG-compliant (meets the Debian Free Software Guidelines), because each SPDX ID can be classed as free or not. It would also allow better licence statistics.

- [04:29] He suggests splitting "which file has which licence" from the licence texts themselves, to reduce clutter. The mangohud copyright file is his worst-case example of four pasted licences.

- [05:34] Proposal: three new DEP-5 entries. One is a "License-SPDX" style field (for example "License-SPDX: MIT") instead of a free-text name. For a licence not on the SPDX list he is unsure; it might go in a separate file, and for a short licence a "License-Text" style field might do (his words: he is "not really sure if it's that useful"; exact names UNCERTAIN).

- [06:36] For non-free packages: the SPDX list includes non-free licences. A package using one could automatically depend, through debhelper, on a package holding all non-free SPDX licence texts.

- [07:23] Current state: DEP-5 is already close, since names like "GPL-3+" come from SPDX version 2 style. A Debian wiki page lists the differences but is outdated. He sees no one working on changing DEP-5, but an spdx-licenses package had entered the NEW queue (the review queue for new packages) a few months earlier.

- [08:53] To adopt it, Debian would need to: pin an SPDX licence list version per release cycle (he suggests 3.10 for bullseye), get the licence package into Debian, write the standard properly, update Lintian (Debian's package checker) to parse it, and later add automatic header checks.

- [10:58] Q&A: the hardest part is the size of the list, since each licence must be classed free or non-free; someone has already done that work. Not all listed licences are OSI-approved, and some are DFSG-free; the audio here is garbled, so the exact claim is UNCERTAIN.

- [12:00] Q&A: should the copyright file state its SPDX version? He agrees it could, optionally, but prefers one base version per Debian cycle, because pointing to a newer list than Debian ships means the licence text is missing.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep an SPDX-License-Identifier line in every source file we write | Take | All our code | We already do this across the repo; it makes automatic licence checks possible |
| Extend our licence gate (which already reads each package's DEP-5 copyright and fails on non-free sections) to map SPDX IDs to DFSG-free, non-free, or flagged (AGPL, GPL-3 on locked boxes) from one table | Adapt | Licence tracking, Market kits, offline packs | The talk's automatic DFSG check idea; one table replaces hand judgement per package (our note) |
| Pin one SPDX licence list version per OneMind release | Take | Licence register, SBOM | The talk's point: a moving list means missing or renamed IDs; pinning matches our pinned snapshot builds (our note) |
| Write DEP-5 debian/copyright with SPDX-style names for every .deb we ship | Take | Our .deb packages | We already do it for the CLI package; extend to all packages and check with Lintian (our note) |
| Ask kit and Market app authors for SPDX IDs in their manifests | Adapt | Market, kits | Lets the gate read licences without parsing free text (our note) |
| Track whether Debian adopted SPDX fields in DEP-5 | Watch | Packaging | The talk is from 2020 and said nobody was working on it; check status before relying on it (our note) |

## Debian packages, tools and commands named
- spdx-licenses — package of SPDX licence texts — talk says it was in the NEW queue at the time
- dh-make (dh_make) — starts a new Debian package — named as a place to auto-fill copyright
- debhelper — Debian packaging helper — named for adding automatic dependencies on non-free licence texts
- lintian — Debian package checker — would need updating to parse new fields
- DEP-5 — machine-readable debian/copyright format — in use in Debian
- gamemode — game performance tool the speaker maintains — in Debian (talk says he maintains it)
- mangohud — example package with a long copyright file — named as an example (misheard "MangaHood")

## Open questions and things to verify
- The talk is from 2020. Whether Debian since accepted SPDX fields in DEP-5, and whether spdx-licenses passed NEW, is not covered; check current Debian policy and the archive.

- The proposed field names ("License-SPDX", a "License-Text" style field) are as heard; exact names UNCERTAIN.

- The SPDX list version he suggested is "v3.10" as heard; plausible but UNCERTAIN.

- Who did the free/non-free classification of SPDX licences is not named.

- (our note) Whether licensecheck or another Debian tool already reports SPDX IDs well enough to feed our gate.

## One line from the talk
"It's exactly clear to which license you're referring to."
