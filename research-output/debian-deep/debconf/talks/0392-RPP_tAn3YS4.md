<!-- SPDX-License-Identifier: Apache-2.0 -->
# Python Team BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=RPP_tAn3YS4 |
| Event and speaker | DebConf22 (from the recording archive name in the transcript header); a group discussion of the Debian Python team, no single speaker named in the talk |
| Length | 45 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — mostly Debian-team planning for a 2022 Python transition; only the PEP 668 and pybuild parts help our Python gateway and own .debs (lowered from 3) |

## The answer first
A BoF is an open team meeting. The Debian Python team debated whether to move to Python 3.11 before the freeze (the point when Debian stops taking big changes). They also covered pip clashing with system packages (PEP 668), and the pybuild tool. For OneMind the main lessons are: keep our own Python tools away from the system Python, and expect Python versions to be a slow, risky change.

## What the talk says
- [00:43] Python 3.11 upstream was running one to two months late, and Debian's freeze was due in mid-January. The team asked whether to try 3.11 or wait.
- [05:10] A Python change is done in three steps. Adding a new version while keeping the old default is easy to undo. Changing the default is hard to undo, because many extensions would need rebuilding.
- [06:15] Some libraries high in the stack (numba was named) only support a new Python months after its final release. Exceptions from the release team might be needed.
- [12:22] Python 3.10 upstream support ends in October 2026, so staying on it was seen as safe for the whole life of the next stable release. A claimed speed gain of about a quarter for 3.11, and users wanting the newest Python in stable, were reasons to move.
- [14:47] Testing a transition by rebuilding the whole archive does not work well. A transition has some 20 to 25 stages, and a rebuild only shows problems in the first one.
- [19:14] One speaker argued it was more prudent to stay on 3.10 and aim for a newer, steadier version for the release after next. [21:00] A quick poll was unclear in the transcript (one voice for 3.10), and the decision was left for the mailing list.
- [21:48] PEP 668: a standard way to mark a folder as "managed by the distribution", so pip will not overwrite or remove system packages. Pip did not yet support it, but its maintainers seemed willing.
- [25:15] A pybuild change would run upstream unit tests as autopkgtest (Debian's automatic package test) without hand-written setup. A lintian tag now points packages to the pyproject plugin. Also discussed: Python 2 removal [33:55], Python 3.12 dropping distutils [31:26], and a possible remote sprint [37:29].
- [42:02] Debian's freeze can fall before upstream Python is ready, so the team asked upstream release managers whether Python could release a month earlier; no result was reached.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run our FastAPI gateway and any pip-installed tools in their own virtual environment or as a Debian package, never into the system Python | Adapt | Capability gateway, image build | PEP 668 exists exactly because pip over system packages breaks things; Debian 13 enforces it (our note) |
| Pin the Python version in the image and treat a Python upgrade as a planned release item | Adapt | Image build, update plan | The talk shows default-version changes ripple through hundreds of packages and are hard to undo |
| Use pybuild with the pyproject plugin and autopkgtest for our own Python .debs | Take | Our own .deb packages | It gives tests for free from upstream tests and matches "Debian native first" |
| Watch the Python 2 removal and distutils removal | Watch | Our own Python code | Old scripts using removed modules would fail on newer Python |

## Debian packages, tools and commands named
- python3 (3.10, 3.11, 3.12), pypy3, pip, virtualenv
- pybuild, debian/rules
- autopkgtest
- lintian, lintian-brush
- PEP 668 (externally managed environment marker)
- experimental, PPA/team archive for trial rebuilds
- setuptools, distutils
- Debian package tracker (team dashboard)

## One line from the talk
"We should think very carefully before switching defaults"
