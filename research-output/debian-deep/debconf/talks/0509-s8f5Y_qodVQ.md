<!-- SPDX-License-Identifier: Apache-2.0 -->
# Python Team BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=s8f5Y_qodVQ |
| Event and speaker | DebConf22 (from the archive link in the transcript header). A group discussion of the Debian Python team; speakers are not formally introduced. |
| Length | 42 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — useful background on how Debian ships Python and why `pip install` into the system is blocked; little that changes our build |

## The answer first
This is a team meeting, not a lecture. It explains how Debian moves to a new Python version, and it introduces PEP 668: a marker that tells pip "this system Python belongs to the distribution, do not install here".
For OneMind the lesson is simple: our gateway (Python/FastAPI) must never `pip install` into Debian's own Python. Keep it in its own virtual environment on top of Debian's python3, or package it as a .deb.
We already do the venv part. The one thing to add is a check in the image build that nothing uses `--break-system-packages`.

## What the talk says
- [00:23] First topic: should Debian bookworm (Debian 12) take Python 3.11? Upstream Python had said 3.11 would arrive about one to two months late, and the Debian freeze was due in mid-January.
- [03:22] The last move to a new Python needed fixes in about 20 packages, mostly because removed deprecated features broke things.
- [05:10] Debian splits a Python move into three steps; the talk describes two of them: first add the new version as "supported" next to the old one, then make it the default. Adding is easy to undo with one upload of python3-defaults (the package that picks the default version), at worst some extensions get built twice. Switching the default is much harder to undo.
- [06:11] Scientific packages built on NumPy and SciPy (numba was named) are often slow to support a new Python, sometimes months after the final release.
- [14:34] A whole-archive rebuild cannot test a Python switch well. The switch happens in about 20 to 25 "stages" (layers of packages that depend on each other), and a rebuild only shows problems in the first stage. Preparing early stages in a Launchpad PPA (a private package archive) was tried, but it drifts out of date.
- [12:22] Upstream support for Python 3.10 ends in October 2026, so the room felt staying on it would probably be fine for bookworm. Python 3.11 was said to be about 25% faster [13:07]. At [21:00] a show of hands favoured staying on 3.10; no decision was made and the talk moved to the mailing list.
- [13:54] Offering 3.11 as an extra supported version in stable was floated; the worry was users installing a package that works with 3.10 but not 3.11.
- [21:42] PEP 668: distributions agreed on a standard way to mark a Python install area as "managed by the distro", so pip and similar tools refuse to install there. Debian should add the marker; at the time pip did not yet honour it.
- [23:17] The old classic problem was pip upgrading or removing files that a Debian package had installed. The fix is that pip and Debian install to different places. A wish was voiced for a Python start-up option that sees only Debian's packages, so system tools cannot be broken by pip installs.
- [25:07] pybuild (Debian's helper for building Python packages) got a change so that autopkgtest (Debian's test-the-installed-package system) can run the upstream unit tests automatically, reusing the test settings from debian/rules.
- [27:16] Many Python packages had no autopkgtest at all. Switching them to the new mechanism is one small change in debian/control per package; this was suggested as an intern project.
- [28:33] Lintian (Debian's package checker) wish: a tag to find packages that build extensions only for the default Python instead of all supported ones.
- [31:22] Python 3.12 ships without the distutils module, so a Lintian warning for packages using it was suggested; setuptools already emits deprecation warnings.
- [29:45] A Lintian tag now suggests the pybuild pyproject plugin (building from the modern pyproject.toml file). The team agreed to mark that plugin as no longer experimental.
- [32:41] Debian carries many patches on CPython (the main Python interpreter); many were never sent upstream or stalled. Anyone can help forward them.
- [33:55] PyPy (an alternative Python) was the big blocker for Python 2 removal, because building it needs a Python 2.7 bootstrap; the plan was to bundle 2.7 source inside the PyPy3 source package and test it in experimental. Removal for bookworm was called a mandatory goal [37:12].
- [40:58] A team dashboard of open work was wished for; the old "PET" tool died, and the package tracker (tracker.debian.org) has a team dashboard that could be improved.
- [42:02] Debian and Ubuntu freezes clash with the yearly Python release date; the room asked upstream to release a month earlier, and the release team asked maintainers to flag upstream timing clashes early.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run the gateway in its own venv on Debian's python3, never pip into the system Python | Take (we already do this: the gateway venv links to Debian's python3) | Capability gateway, image build | PEP 668 makes Debian refuse system-wide pip installs; a venv keeps Debian's own Python tools safe |
| Add a build-time check that fails if any script uses `--break-system-packages` or deletes the EXTERNALLY-MANAGED marker | Adapt (our note) | Image build, CI gate | Stops a quick fix from silently breaking Debian's own Python tools on the read-only root |
| Keep pinned, hash-checked wheels for the venv | Take (we already do this for the update tooling with `--require-hashes`) | Gateway, update tooling | Reproducible image; matches our snapshot pinning |
| If we package our Python code as .deb, use pybuild with the pyproject plugin and autopkgtest-pkg-pybuild | Watch (our note) | Our own .deb packages | The Debian-native way; gives free tests from upstream unit tests |
| Treat a Debian Python version change as a big event when we move between Debian releases | Watch | Next major release planning | The talk shows how many packages break on a Python bump; test the gateway against the new Python early |
| Team dashboard via tracker.debian.org | Not for us | — | It is for Debian maintainers |

## Debian packages, tools and commands named
- python3-defaults — the package that sets the default Python 3 version — Debian package, named in the talk.
- pybuild — Debian's build helper for Python packages (part of dh-python) — in Debian, per the talk.
- pybuild pyproject plugin — builds from pyproject.toml — the talk says Lintian now suggests it.
- autopkgtest — runs tests on the installed package — Debian tool, named.
- Lintian — Debian package checker — in Debian; the talk says it has a new maintainer.
- lintian-brush / Debian Janitor — automatic fixers for Lintian findings — named, in Debian.
- pip — Python's own installer — discussed, upstream tool.
- virtualenv — isolated Python environment — named as an option.
- PyPy / PyPy3 — alternative Python interpreter — Debian packages, named.
- numba, NumPy, SciPy — scientific Python libraries — named as slow to adapt.
- tracker.debian.org (package tracker) — has team dashboards — named.
- Launchpad PPA — Ubuntu's private package archive service — named.
- distutils / setuptools — old Python build modules; distutils removed in 3.12 — named.

## Open questions and things to verify
- The talk is from 2022 (bookworm era). PEP 668 has since been adopted; Debian 12 and 13 ship the EXTERNALLY-MANAGED marker (our note, verify on our image).
- Debian 13 ships Python 3.13 (our note, our package list says so); the talk does not cover trixie's version.
- Whether pip honoured PEP 668 at the time: the talk says not yet. Current pip does (our note).
- The exact control-file field for the new pybuild autopkgtest is not named in the talk; "Testsuite: autopkgtest-pkg-pybuild" is our understanding (our note, verify).
- "Gobi" in the transcript is probably Gobby, the shared notes editor (UNCERTAIN).
- "Mozilla dev scripts" and "Redland bindings" as remaining Python 2 users (UNCERTAIN exact package names).

## One line from the talk
"We should think very carefully before switching defaults."
