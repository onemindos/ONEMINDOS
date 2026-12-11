<!-- SPDX-License-Identifier: Apache-2.0 -->
# Custom Debian Distributions

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=WpoljyBEsX0 |
| Event and speaker | The archive link in the header names DebConf8 (2008). The speaker is introduced by name, but the captions garble it (sounds like Andreas Tille, UNCERTAIN). |
| Length | 48 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good idea (task lists that become meta-packages), old tooling, little to build from |

## The answer first
Debian has 22,000 packages, and a user only wants the 20 that fit their job. The talk shows how to bundle those into "task" lists and meta-packages, and to do it inside Debian, not as a fork. OneMind's hub, worker and leaf roles are the same idea. The tools are 2008-era, so take the idea and not the code.

## What the talk says
- [01:49] A real machine holds about 1,000 packages, not 22,000. Users need help finding the few that do their work.
- [04:04] The goal is not to fork Debian. It is to make Debian fit a purpose (schools, medical practices, science) with small additions, so installing it is "brain-dead easy".
- [11:16] Such a distribution links upstream authors to users. Debian packagers improve upstream build quality and give users a ready package.
- [17:23] The core tool is a "task file": a work field, a short and long description, then Depends, Recommends and Suggests lists of packages.
- [24:29] A helper tool (cdd-dev) checks that every listed package still exists in Debian. It turns Depends into Recommends so the meta-package can be removed alone. Packages outside "main" become Suggests, so the meta-package always stays legal for Debian main.
- [27:37] Web pages show each task: bug overview (release-critical bugs in red), description translation status, and "new upstream version" checks. The point: a distribution is also care for users, not just packaging.
- [35:51] "Prospective packages": open "intent to package" bug reports go into the task file as a to-do list. Green means in Debian, yellow means unofficial, red means still to do.
- [42:42] Q&A comment from a Debian bug tracker (Debbugs) developer: do not build more separate bug overviews. The tracker can already show only the bugs for a chosen list of packages in one query, so reuse it. The speaker agreed.
- [26:49] The tool also generates a task file that an installer can show, so a person installing for a school or clinic sees choices for that job instead of generic ones.
- [45:42] Q&A: a custom installer should ideally just be one switch in the normal Debian installer build, changing as little as possible.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Express each role (hub, worker, leaf) as a meta-package with Depends/Recommends, not a hand-kept list | Adapt | Image build, our own .deb packages | One reviewed package list per role, built by Debian's own tools |
| Keep non-free items as Suggests so the core meta-package stays free | Adapt | Firmware, licence tracking (DFSG) | Same rule our licence gate wants (our note) |
| Per-task bug and upstream-version dashboard | Watch | CVE scan gate, SBOM | Nice idea; the talk's Q&A says to reuse the Debian bug tracker query rather than build one. Our Trivy gate already covers the risk side (our note) |
| Use the cdd-dev tooling itself | Not for us | n/a | Old tooling, we already pin snapshots (our note) |

## Debian packages, tools and commands named
- cdd-dev (generates meta-package control files and task files)
- tasksel-style task files, Debian Edu, Debian Med, Debian Junior, Debian Science (custom Debian distributions)
- Synaptic, apt (one-line install), debian/control fields Depends, Recommends, Suggests
- Debian Description Translation project, WNPP / ITP bugs, QA package pages, Debian bug tracker (BTS)

## One line from the talk
"Custom Debian distribution" is a broken name; people think it is something other than Debian.
