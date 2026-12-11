<!-- SPDX-License-Identifier: Apache-2.0 -->
# lintian BOF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Naz58JvLvdI |
| Event and speaker | The archive link in the header names DebConf7 (2007). The speaker introduces himself as the most active lintian maintainer at that time (the captions spell the name "Russ Albury", UNCERTAIN). |
| Length | 55 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — explains what lintian can and cannot promise, which fits a package quality gate we will want |

## The answer first
lintian is Debian's package checker. It looks at one package at a time, never runs the package's code, and gives the same answer every time. This "Birds of a Feather" (BOF, an informal discussion) is a 2007 state-of-the-project talk plus a wish list. For OneMind it is background for a lintian gate on our own .deb files, and a warning on how to handle its false alarms.

## What the talk says
- [01:11] lintian is a stand-alone checker. It checks one package, knows nothing about the archive, bug tracker or other packages, and gives the same result for the same version on the same input. That is deliberate.
- [01:55] It is meant to run safely even on a nasty package. At [52:32] the speaker says he wants it run on every incoming upload, with clear errors rejected, so this safety matters to him. At [51:25] he contrasts it with a tool whose name the captions garble (likely piuparts, UNCERTAIN) that actually runs maintainer scripts, which is riskier.
- [02:52] The top priority is removing false alarms. Where a check is useful but sometimes wrong (for example, a program that runs with the owner's rights, "setuid"), the answer is an "override" with a note, not removing the check.
- [06:50] Planned: tags have only three levels (error, warning, info). He wants to separate "how bad" from "how sure lintian is", and to label each tag with its source (Debian policy, developer reference).
- [18:06] New checks are small (most under 20 lines of Perl). He moves checks into data tables and shared libraries, such as a dependency-analysis library. Shell-script checks rely on fragile pattern matching, and a real shell parser is wanted.
- [38:40] Data from the public lintian site: 10,729 overridden tags, 8,054 error tags and 45,854 warnings across the archive (2007 numbers). At [41:22] he says an unused override is only reported at the info level.
- [10:16] Many people run lintian with no options, so they never see info tags. "Lintian clean" usually means no errors or warnings. Running with the capital -I option shows everything.
- [45:03] Lintian cannot tell if a file lives in another package, so it skips checks such as dangling symlinks and tells authors to use an override when a man page or file is in a package they depend on.
- [30:42] Checks that need the whole archive (which library holds a symbol, where a binary lives) do not belong in lintian. They belong to a separate archive-wide tool.
- [21:28] A rival checker named Linda was seen as inactive. The speaker prefers fixing lintian step by step to starting over.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run lintian on every .deb we build and fail the build on errors | Take | Our own .deb packages, CI | The talk says it checks one package safely without running its code; failing the build is our note |
| Keep a short reviewed overrides file, each with a written reason | Adapt | Our own .deb packages | The talk's own rule for intended exceptions such as setuid files |
| Do not expect lintian to catch cross-package problems | Watch | Image build, SBOM, CVE scan gate | Missing-library or file-ownership problems need our image-level tests (our note) |

## Debian packages, tools and commands named
- lintian (including the -i and -I options and "override" files), lintian.debian.org
- linda (older rival checker), mole (UNCERTAIN, an archive-wide checking project, name misheard as "MOL")
- debhelper, DAK (archive software), the bug tracker, policy
- groff and man pages, bash (syntax check mode), QEMU (suggested for safely running scripts)

## One line from the talk
Not used; the quotable lines are too long or garbled by the speech-to-text.
