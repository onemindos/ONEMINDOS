<!-- SPDX-License-Identifier: Apache-2.0 -->
# What happens if I delete setup.py?: a live demo of upgrading to PEP-518 Python packaging

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=j-2j--LueFE |
| Event and speaker | DebConf24 (from the archive file name; the host also says it is day 2 of DebConf). Speaker introduced as "Weasel", from the Chicago Python user group |
| Length | 36 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a clear beginner demo of modern Python packaging, which our Python code already follows |

## The answer first
The talk shows, live, how to move an old Python project from setup.py and requirements.txt to a single pyproject.toml file with the Hatchling build tool, then build and upload it.
It says almost nothing about Debian packaging itself (no debhelper, no pybuild).
For OneMind it mostly confirms a choice we already made: our gateway and SDK projects already use pyproject.toml with Hatchling.
The one useful thing to keep: put test dependencies in the project file as an "optional extra", and derive the version from git tags, so there is one source of truth.

## What the talk says
- [01:03] Opening point: "stable" software slowly rots, because new security reports (CVEs) keep arriving against your toolchain. Best practice keeps moving, mostly for security reasons; the Python Packaging Authority (PyPA, the group behind pip and the packaging standards) now pays a full-time security developer.
- [02:10] Packaging tools split into front-ends (what a user runs, like pip) and back-ends (what actually builds the package). The talk focuses on back-ends.
- [02:46] History: distutils arrived with Python 2.0 in 2000, was deprecated in 3.10 and removed in 3.12. setuptools (2004) built on it. pip replaced easy_install in 2011. The old upload command was deprecated in 2013, partly because it lacked HTTPS.
- [03:43] PEP 517 (2015) defined a minimal build interface and an isolated build environment. PEP 518 (2016) defined pyproject.toml, a declarative project file. Later, project metadata itself moved into pyproject.toml.
- [04:37] Problems with the old way: the build tools were the same copy as the installed ones, often old; build-only dependencies (for example Rust for compiled parts) leaked into the runtime; and setup.py is code, so people put odd logic in it and forgot to update versions.
- [06:10] Benefits of the new way: simpler, and versions can be set dynamically instead of hand-edited each release.
- [06:50] Example 1, Twisted: an old release used setup.py that exec'd another file with hundreds of lines of logic about Python 2 vs 3, CPython, and platforms. Today Twisted uses pyproject.toml with Hatchling, a dynamic version, and a small setup.cfg for linters and docs tools.
- [11:56] Example 2, the cryptography library: pyproject.toml with Maturin (a tool for building Python packages written partly in Rust) plus setuptools, optional dependencies, and tool settings for mypy and coverage, all under 200 lines.
- [13:28] Live demo on a toy project ("Sparkle Pony") packaged with setup.py plus requirements.txt. Installing it in editable mode does not bring the test tools, and adding requirements.txt afterwards still fails; only a fresh virtual environment from requirements.txt works.
- [18:40] The fix: write pyproject.toml, copying from a project the speaker had already migrated (aiodocker). Hatchling as the build back-end, the hatch-vcs plugin so the version comes from git tags, project metadata (name, MIT licence, classifiers for Python 3.8 to 3.12, dependency on requests), and test tools as an optional dependency group.
- [24:02] Then delete setup.py and requirements.txt and test in a fresh virtual environment: runtime and test dependencies now install from the one file.
- [26:09] Distribution: build a wheel and source archive with the "build" tool and upload to the test PyPI site with twine. A gotcha: with no git tag there was no proper version; after tagging, version 2.0 built and uploaded.
- [31:18] Conclusion: the new style is straightforward and well documented, and the security reasons justify the effort.
- [33:49] Q&A: one attendee mentioned PBR from the OpenStack world as an earlier declarative approach; the speaker did not know it. Another praised the packaging.python.org guides.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep one pyproject.toml per Python project with Hatchling as the back-end | Take (we already do this) | Capability gateway (core), Python SDKs | Our core and SDK projects already declare Hatchling in pyproject.toml. |
| Put test tools in an optional dependency group, not a separate requirements file | Take | Gateway and SDK CI | One source of truth; avoids the editable-install trap shown in the demo. Check our files follow it. |
| Derive versions from git tags (hatch-vcs) only if release tags are reliable | Watch | Release tooling | Untagged builds get odd versions, as the demo showed; a reproducible image needs a fixed, known version (our note). |
| Build wheels with an isolated, pinned build environment | Adapt | Image build, SBOM | PEP 517 isolation matches our pinned, reproducible image goal; record build tools in the SBOM (our note). |
| When a Python app ships as a .deb, use Debian's own Python packages and pybuild where they exist | Adapt | Our own .deb packages | House rule "Debian native first"; the talk does not cover this, see talk 310 for the costs of bundling (our note). |
| Upload flow to PyPI with twine | Not for us | — | Our Python code ships inside images and kits, not to PyPI (our note). |

## Debian packages, tools and commands named
- setup.py / setuptools — old Python build script and library. The talk does not discuss Debian packaging of it.
- distutils — original Python build module, removed in Python 3.12. Not Debian-specific.
- pip — Python package installer (front-end). Not stated whether in Debian.
- easy_install — old installer replaced by pip. Historical.
- pyproject.toml — declarative project file from PEP 518.
- hatchling — build back-end of the Hatch project. Not stated.
- hatch-vcs — Hatchling plugin taking the version from version control tags. Not stated.
- maturin — builds Python packages with Rust parts; used by cryptography. Not stated.
- build — PyPA tool to build wheels and source archives. Not stated.
- twine — uploads packages to PyPI. Not stated.
- venv (virtual environment) — isolated Python install area. Part of Python.
- flake8, pydoctor, mypy, coverage, pytest, pre-commit — linters, docs, type and test tools seen in the examples. Not stated.
- PBR — OpenStack's earlier declarative packaging helper, raised in Q&A.
- Projects used as examples: Twisted, cryptography, aiodocker (UNCERTAIN spelling, heard "AIO Docker"), requests.

## Open questions and things to verify
- The talk never touches Debian tools (debhelper, dh-python, pybuild). How these handle pyproject-only projects in Debian 13 must be checked separately (our note).
- Speaker's real name is not given; only the nickname "Weasel".
- Some of the demo was silent screen work; details of the exact pyproject.toml fields shown are not fully audible.
- Python packaging tools change fast; versions and behaviour may differ from mid-2024.
- The speaker said slides and the demo project are on GitHub; links were not readable in the transcript.
- Check that our gateway's dependency lock (uv.lock) and wheel builds are reproducible inside the image build, since the talk only mentions isolation, not reproducibility (our note).

## One line from the talk
"Stable is basically a synonym for slowly rotting."
