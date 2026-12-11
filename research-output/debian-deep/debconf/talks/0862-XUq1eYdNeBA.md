<!-- SPDX-License-Identifier: Apache-2.0 -->
# Symbolic Execution of Maintainer Scripts

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=XUq1eYdNeBA |
| Event and speaker | DebConf19 (per the archive link in the transcript header); two researchers from universities in the Paris area (first names Ralf and Nicolas/Nicola; surnames garbled in the transcript, UNCERTAIN) |
| Length | 45 min |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a research tool that finds bugs in .deb install scripts; useful when we write our own packages, but not a tool we can adopt yet |

## The answer first
A French research team built a tool that "pretends to run" the install and removal scripts of Debian packages and reports the ways they can fail or misbehave. It is research-grade, not a product. For OneMind the value is the checklist of mistakes it finds, which we can apply to our own .deb packages by hand and with shellcheck.

## What the talk says
- [00:58] Maintainer scripts are the preinst, postinst, prerm and postrm scripts inside a package. They run as root when packages are installed, upgraded or removed. The project, called CoLiS, tries to check their quality with formal methods (maths-based program checking).
- [02:45] Over 99% of the roughly 30,000 scripts are plain POSIX shell. A few are bash or Perl, and two are compiled programs; those are ignored.
- [06:48] The team dropped the goal of proving scripts correct. They now hunt for bugs instead, because a suspected bug can be re-run for real in a test setup (the speaker names a tool heard as "Pyoparts", probably piuparts, UNCERTAIN) to confirm it.
- [07:30] "Symbolic execution" means running a script in a simulator that records its effect on the file tree as a logic formula, not as real file changes. Variables are run for real; only file effects are symbolic.
- [18:28] Policy has six install/upgrade/remove flow diagrams. The talk stresses that a failed request can still leave packages in a good state if the error-unwind step works, and that the diagrams are vague about the unpack step.
- [23:52] The tool ran over about 14,000 packages (about 30,000 scripts) in 20 minutes on a very large lab machine (80 cores, 800 GB of RAM); the speaker says the time is flattering because many packages fail instantly. [26:53] About 75% of scripts (23,000 of 32,000) could be converted to its simple internal language.
- [32:20] It also tests idempotency: running a script twice should give the same result as once. [35:35] One bug found: a script creates a directory only if the test fails, but if a regular file sits there the mkdir fails silently because its error output is thrown away; a Debian developer replied on the list that failing without a reason is always a bug. [37:09] Another: an rm without -f in a purge script fails the second time, which breaks the idempotency rule in policy.
- [38:45] Even a purge script that succeeded can be run again, because later commands in the same script may fail and leave the package not purged.
- [40:29] About 150 bugs were filed, 92 already fixed, but only three or four were deep behaviour bugs; most were trivial (missing strict mode, wrong redirects, bad test expressions). In Q&A a Debian veteran stressed that a missing "set -e" can wreck systems.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Review every maintainer script in our own .deb packages for idempotency (safe to run twice), `set -e`, and no silent failure (the talk's findings; the A/B link is our note) | Adapt | Our own .deb packages | Our A/B updates and kit installs may re-run scripts after a failed attempt |
| Run shellcheck and a double-run test of each script in the QEMU boot battery (our note) | Adapt | Testing (T1-T5) | Cheap approximation of what the research tool does |
| Follow the CoLiS tool and its reports for our package set | Watch | CI, CVE/licence gate | Talk only says the tool is available from a researcher's web page and the project runs one more year; may become a lint step later (our note) |
| Keep maintainer scripts tiny; prefer systemd units and declarative files (our note) | Take | Image build | Fewer scripts means fewer bugs; matches our read-only root |

## Debian packages, tools and commands named
- preinst, postinst, prerm, postrm (maintainer scripts)
- Debian Policy (idempotency rules, flow diagrams)
- morbig (POSIX shell parser, packaged in Debian; name UNCERTAIN, heard as "more big")
- rm -r versus rm -rf, mkdir, set -e (strict mode)
- Contents files from the Debian archive (list of files per package)
- Emacs install/remove helper scripts (old example)

## One line from the talk
"Scripts have to be idempotent."
