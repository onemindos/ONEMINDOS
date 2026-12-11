<!-- SPDX-License-Identifier: Apache-2.0 -->
# introduction to pybuild and Python packaging

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=6VxwYFXv5iw |
| Event and speaker | DebConf14 (from the archive link). Speaker not named; says they are the author of pybuild |
| Length | 40 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — clear how-to for Debian's Python build tool, but we ship our Python gateway as a pinned venv, not as a .deb |

## The answer first
pybuild is the Debian tool that builds a Python project inside a Debian package, for every Python version wanted, runs its tests and puts files where Debian expects them.
You switch it on with one line in debian/rules plus a build-dependency on dh-python, and tune it with PYBUILD_* settings.
For OneMind: our capability gateway currently ships as a hash-pinned Python venv on Debian's own python3. Only if we decide to ship it (or a Python kit) as a real .deb does this talk become our recipe.

## What the talk says
- [00:00] The speaker wrote pybuild. Part one: what it is and how it fits the dh sequencer; part two: how to customise it.
- [00:30] pybuild wraps Python build systems (mainly distutils, and also CMake or custom ones). It builds for several interpreters and versions, removes generated files (.pyc, egg-info) for you, and keeps the same options across build steps, because distutils "forgets" options between build and install.
- [02:30] It also runs tests, which plain debhelper does not for Python. It guesses the test runner: nose, pytest, or `unittest discover` on new enough Python.
- [03:19] It installs files where other Debian tools expect them, so old flags like install-layout are no longer needed.
- [09:46] pybuild can also package Python applications and scripts, not only libraries; its dh glue script was written in Perl and the author disliked it. [04:50] dh guesses the build system, and a makefile wins over setup.py.
- [03:43] Reminder: the dh sequencer (debhelper's `dh` command) runs a fixed list of steps (clean, configure, build, test, install) and guesses the build system. Only distutils knows about multiple Python versions, and the old route did not support Python 3. That is why pybuild exists.
- [06:27] dh_python2 / dh_python3 run after the build, and do different work (dependencies, maintainer scripts). pybuild never replaces them; do not confuse the two.
- [07:39] To use it: add `--buildsystem=pybuild` to dh in debian/rules, and add dh-python to Build-Depends (even though python3 pulled it in then, which the speaker planned to stop).
- [09:08] pybuild also runs on its own. The dh integration reads debian/control: build-depending on python, python-dbg, python-all, python3 or pypy decides which interpreters it builds for (python-all follows X-Python-Version).
- [10:42] The PYBUILD_NAME option (suggested by Barry, probably Barry Warsaw, UNCERTAIN): give the common module name and pybuild puts files straight into the right binary package directories, so you avoid writing .install files when there are Python 2, Python 3 and debug packages.
- [14:46] Customisation: replace or add arguments for any step, run commands before and after each step per interpreter, disable steps, or define a whole custom build system.
- [18:18] Settings go either as environment variables starting PYBUILD_ (can be limited to one interpreter or version by a suffix) or as options after `--` in a dh_auto_* override.
- [22:11] Do not add quotes around these values in the makefile.
- [22:43] Tests run from a separate build directory, so tests do not accidentally import the unbuilt source tree. Use test arguments to point nose/pytest at tests the upstream does not install. Variables like build dir, install dir and interpreter version can be used in commands (see the man page).
- [25:48] Examples: put compiled extensions in a separate package by setting a destination dir; run 2to3 on tests only for Python 3 with before/after hooks; disable Python 2 entirely or only tests for one version.
- [33:27] Joke: the author says he wants no plugin help and will file wishlist bugs himself, hoping reverse psychology brings contributions.
- [34:05] Q&A: documentation building (epydoc) is not pybuild's job; override dh_auto_build and add a line. One person warns that misspelled environment variables are silently ignored, a QA risk; the speaker says command-line options work too. Another complains Python packaging methods keep changing; the speaker points to an opinionated Debian wiki guide and says a packaging helper (heard as "sedeb", probably stdeb, UNCERTAIN) now generates pybuild packages.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the gateway as a hash-pinned venv on Debian's python3 for now | Take | capability gateway | We already do this (uv lock with hashes, Debian python3 3.13); many FastAPI deps are not all in Debian, so pybuild per dependency would be heavy (our note) |
| If we ship a Python tool or kit as a .deb, use `dh --buildsystem=pybuild` with dh-python and PYBUILD_NAME | Adapt | own .deb packages, kits | Debian native first: this is Debian's standard way and runs tests in the build |
| Prefer Debian-packaged Python libraries (python3-*) where they exist for the gateway's deps | Watch | gateway, SBOM, CVE gate | Debian security fixes then reach us through the snapshot bump, instead of tracking PyPI ourselves (our note) |
| Run our Python tests from an installed/build copy, not the source tree | Adapt | CI tests | The talk's point that tests can import the wrong copy applies to our own CI too (our note) |
| Guard against misspelled build settings silently ignored | Adapt | build scripts | The Q&A warning applies to our env-var-driven image build (LEG, SOURCE_DATE_EPOCH); fail on unknown values (our note) |
| Python 2, 2to3 and per-version tricks | Not for us | — | Dated; Debian 13 ships only Python 3 (our note) |

## Debian packages, tools and commands named
- pybuild — Debian's Python build-system wrapper for debhelper — part of dh-python, in Debian
- dh-python — package providing pybuild and dh_python3 — in Debian; should be a build-dependency
- debhelper / dh sequencer (dh, dh_auto_clean, dh_auto_configure, dh_auto_build, dh_auto_test, dh_auto_install) — in Debian
- dh_python2, dh_python3, dh_pypy — post-build helpers for dependencies and scripts — in Debian at the time
- python-support, python-central — older helpers; python-central said to be gone
- CDBS — older build system pybuild also works with
- distutils (setup.py), CMake — build systems pybuild drives
- nose, pytest, unittest — test runners pybuild detects
- 2to3 — Python 2 to 3 converter
- epydoc — doc generator mentioned in Q&A
- stdeb — heard as "sedeb"; generates Debian packages from Python projects (UNCERTAIN)

## Open questions and things to verify
- The talk is from 2014. Since then pybuild gained a pyproject.toml (PEP 517) plugin and Python 2 left Debian (our note, verify current dh-python docs).
- Exact names of PYBUILD_ variables are not readable from the transcript; check `man pybuild` before use.
- "Barry" and "Ziko" in the transcript are not fully named; UNCERTAIN.
- The Debian wiki guide referenced is not named clearly in the transcript (probably the Python LibraryStyleGuide, UNCERTAIN).
- Would packaging the gateway as a .deb help licence tracking and SBOM enough to be worth the work? Not covered by the talk.
- If we ever build our own Python .debs, do we add them to our own apt repo or only inside signed kits? Not decided (our note).
- How does our SBOM list venv packages today compared with Debian python3-* packages? To verify (our note).
- Licence tracking: Debian packages carry debian/copyright; a venv does not. Is our licence check enough without it? (our note)
- Does the gateway's pinned uv lock get rebuilt when a PyPI dependency has a CVE, the way Debian packages do on snapshot bumps? (our note)

## One line from the talk
"PyBuild will never replace DH Python 2. They simply do different things."
