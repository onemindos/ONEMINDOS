<!-- SPDX-License-Identifier: Apache-2.0 -->
# debian/copyright BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=2eOef3xdk5Y |
| Event and speaker | DebConf19 (from the archive link). The session lead is not named and says they came from Japan; an FTP team member answers questions. Names not stated in the talk. |
| Length | 43 |
| Area | legal |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — confirms that Debian's machine-readable copyright files are meant for builders like us, and that they are often incomplete; supports our licence gate |

## The answer first
This BoF (open discussion) is about the debian/copyright file, the per-package record of who holds copyright
and under which licence. Writing it precisely is hard and slow, the tools only get you part of the way, and
Debian's own reviewers still read code by hand. For OneMind it confirms two things: the machine-readable format
(DEP-5) exists exactly so that people who ship Debian on a device can check every licence, and some packages
still use the old free-text style (how many is not stated). The single most useful thing: keep our licence gate reading debian/copyright,
treat non-machine-readable files as "unverified" (we already do), and export the results as SPDX for our SBOM.

## What the talk says
- [00:37] debian/copyright is a key part of every Debian source package. There are two styles: the old free-text
  style ("packaged by X, licence GPL"), and copyright format 1.0 (heard as "dev5"; DEP-5 is our reading), which lists licence and
  holders per file or group of files.
- [02:27] If the file is not precise, the FTP masters (who review new packages entering the archive, the NEW
  queue) reject the upload, again and again. The lead wants to write it with less effort.
- [03:38] Other projects: Yocto (an embedded Linux build system) records a checksum of each licence file, so a
  maintainer is warned when upstream changes it. In Debian, such changes often go unnoticed.
- [04:54] SUSE has a legal review tool for its lawyers that rates licence risk (name not clearly heard; UNCERTAIN).
- [06:25] SPDX (Software Package Data Exchange, a standard licence data format) is similar to DEP-5 but not the
  same; scanners like FOSSology (open source) and Black Duck (commercial) use it. The lead suggests Debian
  should be able to exchange data with SPDX. OpenChain (a Linux Foundation compliance programme, used by car
  makers with long supply chains) is also presented.
- [10:25] A remark: Yocto's checksum only covers the licence file, not the headers of each source file, and
  misses newly added files. An idea: extract the first comment block of every file and checksum that.
- [12:55] The Debian wiki has a page of copyright review tools. One participant says there are too many tools
  that each produce an incomplete file; [14:11] decopy worked best for them.
- [15:40] Tools listed: licensecheck, scan-copyrights, cme (config-model, in Perl), debmake, decopy (Python),
  and check-all-the-things (which also runs other checks, and can be limited to copyright).
- [18:34] In companies, scanners like Black Duck run during builds, with block lists of licences, to avoid
  liability and to know which source code must be handed to customers.
- [20:31] An FTP master explains that reviewers page through every file of normal-size packages, because code
  copied from Stack Overflow (CC BY-SA, not compatible with copyleft licences) hides inside GPL programs.
- [22:31] Their tooling is basic: a two-pane file manager (Midnight Commander) and the down key; for very large
  packages, a case-insensitive grep for "copyright" plus licensecheck. The NEW queue was about 250 packages.
  A wished-for tool: show only what changed since the last reviewed version.
- [27:02] One participant says converting an old file to the new format meant re-reviewing the whole source,
  about an hour for one package.
- [30:22] Policy says to copy the copyright notices as they appear in the files; do not interpret the law. A
  participant notes the new format has no "author" field, only holders.
- [32:46] Question: can APT search or filter packages by licence? Speakers think not. Debian only sorts by DFSG (the Debian Free
  Software Guidelines) into main, contrib and non-free; they say binary packages show no licence.
- [38:08] Machine-readable copyright is used less by Debian itself than by people who build on it, for example
  someone selling computers with Debian, or checking that all dependencies fit a GPLv3-only program.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the licence gate reading debian/copyright; mark free-text (non-DEP-5) files UNVERIFIED | Take | Licence gate, SBOM | We already do this (our note); the talk says old copyright files are often inaccurate |
| Turn DEP-5 data into SPDX licence fields in our per-image SBOM | Adapt | SBOM | SPDX is what outside scanners and buyers read; the talk asks for this bridge (our note) |
| Flag AGPL and other watched licences per binary package, since APT has no licence field | Take | Licence gate, Market | Debian only gives main/contrib/non-free; we already keep a watch list (our note) |
| Write DEP-5 debian/copyright for every OneMind .deb and check it with licensecheck in CI | Take | Our .deb packages | Our own packages should meet the standard we check others against (our note) |
| Try decopy or scan-copyrights to draft copyright files for our packages | Adapt | Packaging | Speeds up the first draft; a human still has to check it |
| Track a checksum of each upstream licence file in our app and kit recipes (Yocto style) | Adapt | Market apps, kits | Warns us when an upstream project changes licence (our note) |
| Look at OpenChain if we sell boxes to companies | Watch | Business, compliance | A known compliance programme buyers may ask about (our note) |

## Debian packages, tools and commands named
- debian/copyright, copyright format 1.0 (DEP-5) — per-package licence record — Debian standard
- licensecheck — scans source files for licence notices — Debian tool
- scan-copyrights / cme — draft copyright file from config-model (Perl) — Debian tool (package name UNCERTAIN; likely libconfig-model-dpkg-perl)
- debmake — package helper that can draft copyright — Debian tool
- decopy — Python copyright file generator — Debian tool
- check-all-the-things — runs many checks, including copyright — Debian tool
- mc (Midnight Commander) — two-pane file manager used by reviewers — Debian package
- APT, dpkg — package tools; no licence filter, says the talk
- SPDX, FOSSology, Black Duck, OpenChain, Yocto — outside standards and tools mentioned

## Open questions and things to verify
- The talk is from 2019. Check whether newer tools (for example lrc or scancode-toolkit in Debian) have improved
  this since (our note; not in the talk).
- The SUSE lawyer tool name was not clearly heard (possibly "Cavil"). UNCERTAIN.
- "Roger", "Luca", "Aziz", "Julian" are names called out in the room; spellings UNCERTAIN.
- How many trixie packages still use free-text copyright files is not stated; we could measure it from our own
  licence gate output (our note).

## One line from the talk
"There are too many tools to generate incomplete copyright files."
