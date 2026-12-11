<!-- SPDX-License-Identifier: Apache-2.0 -->
# Python BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=8UUEdyeHTJs |
| Event and speaker | DebConf24 (from the archive link); a BoF (open team discussion) of the Debian Python team, facilitated by a person who calls himself "Pollo"; other speakers are named only by first name or nickname |
| Length | 45 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — insight into how Debian moves Python versions; matters because our gateway runs on Debian's Python 3 |

## The answer first
This is a Debian Python team meeting, not a lecture. It looks back at the Python 3.12 move, plans the move to 3.13 as trixie's default, and agrees that packages should run their upstream tests at build time and in autopkgtest.
For OneMind the lesson is simple: Debian changes Python's minor version between releases, and modules get removed along the way. Our gateway's virtual environment (a private folder of Python libraries) is tied to Debian's python3, so every Debian upgrade must rebuild and retest it.
Most useful action: add a CI job that rebuilds the gateway against the next Debian's Python and runs its tests, long before we move to Debian 14.

## What the talk says
- [00:30] The meeting follows a shared agenda on an Etherpad. First item: a look back at the Python 3.12 transition (the coordinated switch of thousands of packages to a new Python).

- [01:14] The 3.12 move took long mainly because the 64-bit time_t transition (a big archive-wide change for the year-2038 problem) happened in the middle. Bugs filed early were closed by maintainers who thought they were fixed, then came back.

- [03:29] A team member says people care for "their" packages but few look at the team's whole bug list; remote sprints during the pandemic helped close many bugs. A regular low-hanging-fruit meeting, like the Perl team's, is suggested.

- [05:40] Around 3,500 to 4,000 packages are affected by a Python transition, many kept by other teams or outside maintainers, which makes Python harder than Perl.

- [08:32] Agenda item: making 3.13 the default Python for trixie (discussed as the plan, not yet decided in the room). For 3.12, support was added only by late January, about a month later than for 3.10. The biggest surprise was the removal of distutils (an old build module).

- [10:43] Checking a new Python is not one test rebuild: packages depend on each other, so it takes a staged rebuild (stage one, then two, and so on, then check NumPy), done by hand in a PPA (a personal package archive). Debian has no shared tool for this yet.

- [12:33] 3.13 removes more old modules (PEP 594). A Lintian tag (Lintian is Debian's package checker) already flags uses of those modules.

- [13:49] 3.13 has two experimental features: a JIT compiler and a "no-GIL" build (no global interpreter lock, so true multi-threading). The team leans towards ignoring both for now; shipping extensions for both GIL and no-GIL is not something they want to commit to. Some attendees would still like a no-GIL interpreter to try.

- [15:20] Upstream projects often take six to eight months to support a new Python, so Debian waits until shortly after a release before making it supported, or the archive gets blocked.

- [21:38] Invalid escape sequence warnings print to standard error and break autopkgtest runs (automatic tests of installed packages) unless the test allows stderr. Proposal: scan sources and file bugs ahead of time.

- [24:25] Cross-building Python extensions (building for another CPU type) mostly avoids Python today via a "nopython" build profile; it could work but is low priority and undocumented.

- [26:38] Agreement to change the team policy: packages should run upstream tests at build time and in autopkgtest, and document why if they cannot.

- [32:53] Future work: make the pybuild pyproject plugin (builds from pyproject.toml, the modern Python build file) the default instead of calling setup.py; turn on a check that fails builds where no tests ran. Both need an archive-wide rebuild, for example on debusine.debian.net.

- [36:33] PyPy (an alternative Python) gets no C extensions in Debian; an attempt to do NumPy for PyPy may be retried.

- [37:24] Release goals: Python now releases yearly, so transitions are routine and could be documented. Several people urge that new major versions with many dependents go first to experimental and are checked against autopkgtest results on the migration "excuses" page.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add a CI job that rebuilds the gateway venv on the next Debian's Python (testing/unstable) and runs its tests | Take | Capability gateway, CI | Debian moves Python minor versions each release and removes modules; our venv is built on the image's python3 |
| Keep the gateway's own tests mandatory in the image build, failing if zero tests ran | Take | Gateway, image build | Mirrors the team's agreed "run upstream tests" policy change; the "no tests ran" check is a feature they want to switch on later |
| Check which gateway dependencies Debian 13 already ships as python3-* packages (FastAPI, uvicorn, pydantic) and weigh them against the hash-pinned wheels we use today | Adapt | Gateway, rootfs | (our note) House rule "Debian native first"; today the repo installs hash-pinned wheels into a venv, which also gives reproducibility, so this is a trade-off, not a must |
| Ignore no-GIL and JIT Python builds | Not for us | Gateway | The team calls them experimental and does not want to commit to shipping them |
| Use pyproject.toml builds for any Python package we ship ourselves | Take | Our own .deb packages | The team is moving the default to the pyproject plugin |
| When we package our own .debs, include autopkgtests and avoid noisy stderr warnings | Adapt | Our own .deb packages | Warnings on stderr fail autopkgtest by default |

## Debian packages, tools and commands named
- Python 3.12, 3.13 — the interpreter versions; the talk says 3.13 is planned as trixie's default.

- distutils — old Python build module, removed upstream.

- Lintian — Debian package checker — in Debian; a tag for PEP 594 removed modules exists, the speaker says.

- autopkgtest — tests run on installed packages; drives migration from unstable to testing.

- pybuild and its pyproject plugin, dh-python — Debian's Python build helpers (the transcript says "PyBuild plugin PyProject" and "DHPython").

- setuptools, setup.py — classic Python build tooling.

- NumPy — used as the check after staged rebuilds.

- PyPy — alternative Python interpreter.

- debusine (debusine.debian.net) — Debian's build and QA service, mentioned for archive rebuilds.

- Etherpad, Salsa (Debian's GitLab), IRC — team tools.

## Open questions and things to verify
- (our note) Confirm trixie shipped Python 3.13 as default, and find which Python Debian 14 "forky" will use, then schedule our gateway rebuild test.

- The "check that fails builds where no tests ran" was described as a recent feature; its exact name and whether it is on by default now is UNCERTAIN.

- The bug number read aloud near [21:45] was garbled; not recorded here.

- Names: speakers are mostly heard by first name or nickname only; the "Doko", "Graham", "Andreas" and "Stefano" mentions are as heard. Full identities are not stated in the talk.

- Whether the pyproject plugin became the default after the meeting is not known from the talk.

## One line from the talk
"If you have tests, run them."
