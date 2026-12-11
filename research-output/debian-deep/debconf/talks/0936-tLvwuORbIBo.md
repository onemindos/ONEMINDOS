<!-- SPDX-License-Identifier: Apache-2.0 -->
# Rethinking of debian/watch rule

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=tLvwuORbIBo |
| Event and speaker | DebConf18 (from the archive link in the transcript header); speaker introduces himself as Kentaro Hayashi, a Debian contributor |
| Length | 17 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a niche idea about simplifying one packaging file; only a small hint for tracking upstream versions of our own packages |

## The answer first
The talk proposes a simpler way to write the debian/watch file, the small file that tells Debian where to look for new upstream releases. The new format is an early experiment and the speaker says it is not fully verified. It gives OneMind very little. At most it is a reminder to keep a watch file in each of our own .deb packages.

## What the talk says
- [00:44] The debian/watch file is seen as too complicated. The speaker wants to move to a new, shorter format and test whether it works. A "watch file" tells tools where a project publishes new versions.
- [02:36] The motivation came from bug reports where the file was hard to get right. Many rules use patterns (regular expressions) for pages and download links, which is error-prone. A Debian developer who filed one of the reports said the complexity comes from working around bots.
- [04:27] The Debian wiki lists common mistakes: unescaped characters, a wrong file extension, a badly captured version number, fragile paths, and no support for checking signatures.
- [05:42] To argue with facts, he collected data. He used the public API of the Debian source browser (written "SourcedDB.org" in the transcript, probably sources.debian.org, UNCERTAIN) to fetch the watch file of each source package in stable, about 27,000 packages [08:51].
- [09:14] Results: about 84% of packages have a watch file. Format version 3 is used a lot, with version 4 next (the wording is unclear, UNCERTAIN which is larger). The top five hosting sites cover about 58%. GitHub is first; the other names are garbled by speech-to-text and read like SourceForge, CPAN, PyPI and Hackage (all UNCERTAIN).
- [10:11] Very few watch options are used often. So a simple format could cover most cases.
- [11:27] New idea: say only the hosting site type, the owner, and the project name. Pros: easier to maintain, survives URL changes, avoids regex mistakes. Cons: each hosting site needs its own support, and some features are lost, so both old and new formats must live side by side [12:00-12:49].
- [13:05] He tested by modifying uscan (the tool that reads watch files) and comparing its machine-readable output between old and new rules. GitHub worked and gave the same result. OSDN did not work yet [16:31].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep a working debian/watch in each of our own .deb packages | Watch | Our own .deb packages | Lets us see when upstream releases new versions; the new short format is only a proposal |
| Use uscan output to feed a "new upstream version" alert | Adapt (our note) | Pinned snapshot builds, CVE gate | We pin packages from snapshot.debian.org; knowing about newer upstream versions helps planned updates |
| Wait for the new format to land | Watch | Packaging | The talk says it is unverified; adopting it now would be early |

## Debian packages, tools and commands named
- uscan (the tool that reads watch files; it ships in the devscripts package, our note) and its machine-readable output (DEHS)
- debian/watch file, watch format versions 3 and 4
- Debian source browser API (sources.debian.org, UNCERTAIN)
- Debian bug tracker reports (BTS)

## One line from the talk
"Debian watch file is very useful for package making but sometimes too complicated."
