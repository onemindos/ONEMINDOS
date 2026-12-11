<!-- SPDX-License-Identifier: Apache-2.0 -->
# Python BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=CmF6rvsCEis |
| Event and speaker | DebConf24 (from the talk's archive link). A discussion session ("BoF") facilitated by Pollo, as he introduces himself. People named in the room: Graham, Doko, Andreas, Stefano, Thomas, Piotr. |
| Length | 45 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — insiders' planning for Python inside Debian; shows the 2024 plan for trixie was plain Python 3.13 without the experimental JIT and no-GIL modes, which fits our gateway (our note: it already uses Debian's python3 3.13). Not a final result, so it stays at 2 |

## The answer first

This is a team meeting of Debian's Python packagers, not a lecture. They look back at the slow move to Python 3.12, plan the move to Python 3.13 as the default for Debian 13 "trixie", and agree that packages should run their upstream tests.

For OneMind the main point is reassurance: the plan for Debian 13 was the plain Python 3.13 interpreter, with the experimental "no-GIL" and JIT modes left alone (this is a 2024 plan, not the final result). Our capability gateway already runs on Debian's own python3 3.13 (our note, checked in the image build file). The one habit worth copying is the team's rule: if a package has tests, run them at build time and again after install.

## What the talk says

- [00:00] The facilitator opens the BoF (Birds of a Feather: an open discussion session) and points to a shared agenda on an Etherpad (a shared web notepad).
- [01:14] Retrospective on the move to Python 3.12. Graham says it took long mainly because the big "time_t" change (moving to 64-bit time values on 32-bit systems) happened in the middle. Bugs filed early were often closed as fixed when they were not, then came back later.
- [03:29] Andreas says many people only watch "their own" packages. He browses the whole team bug list for fixable bugs and finds lots of easy ones. Others mention remote sprints during the pandemic worked, and the Perl team's regular "low-hanging fruit" chat meetings kept momentum.
- [05:40] Scale: roughly 3,500 to 4,000 packages are touched by a Python version change, many kept by other teams, which makes Python harder than Perl.
- [08:32] Default Python for trixie: the move to 3.13. Doko says 3.12 support landed late (around end of January), and the biggest surprise was the removal of distutils (an old Python build module). Scanning the archive's source code for its use beforehand would have helped.
- [10:43] Testing a new Python version needs a staged rebuild: build the base packages first, then the ones that depend on them, layer by layer, then check that NumPy works. Today this is done by hand in a private Ubuntu build area (a PPA), and Debian has no shared tool for it.
- [12:33] Python 3.13 removes another set of old modules (PEP 594). Pollo says he already wrote a Lintian check (Lintian: Debian's automatic package checker) that flags them.
- [13:49] Python 3.13 has two experimental features: a JIT (just-in-time compiler) and "no-GIL" (running without the global interpreter lock, for true multi-threading). Doko recommends ignoring both for now; building every extension twice is not something the team wants to promise. Others say a no-GIL interpreter would be nice to have one day.
- [15:20] Upstream projects often take six to eight months to support a new Python version, so Debian waits until shortly after the upstream release before turning a new version on, or the archive would stall.
- [19:21] Asked what 3.13 brings, the room finds little new beyond module removals, so the move is expected to be fairly painless. A speaker adds that Python upstream uses a separate site-packages directory for no-GIL builds; Debian would likely keep one directory, but it is a bad sign for supporting both at once.
- [21:38] Invalid escape warnings: newer Python prints warnings on standard error, which makes autopkgtest (Debian's after-install test system) fail unless the test allows stderr output. Proposal: scan sources and file bugs ahead of time. Pollo notes Lintian lacks a general maintainer, so new checks are slow to merge.
- [24:25] Cross-building Python extensions (building for another CPU type) mostly works around the problem today with a "no Python" build profile; Doko asks for someone to document the proper way. Low priority.
- [26:38] Pollo proposes the team policy should say packages must run upstream tests at build time and in autopkgtest, or document why not. The room agrees; he will open a merge request on the team policy.
- [30:19] Decision making in the team: the team policy lives in a Salsa (Debian's GitLab) repository and changes by merge request plus mailing list discussion.
- [32:53] Future work: make the pybuild "pyproject" plugin (the modern Python build method) the default, and turn on a pybuild feature that fails a build when no tests actually ran. Both need a full archive test rebuild first; Doko wants them not to delay the 3.13 move. Bugs may be filed at low severity during the freeze.
- [36:33] Alternative Python versions such as PyPy get no compiled extensions today; an earlier attempt with NumPy was refused, but NumPy has a new maintainer now.
- [37:20] Wishes for clearer release goals for the team, and inviting outside Python maintainers into the team. Thomas warns that big new upstream versions should first go to "experimental" and be checked on the excuses page (which shows autopkgtest regressions) before going to unstable.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the gateway on Debian 13's own python3 (3.13) with hash-pinned wheels in a venv | Take (we already do this) | Capability gateway, image build | The talk shows 3.13 was the plan for trixie (it does not confirm the final release). Our image build already uses Debian's python3 and a hash-checked venv (our note). |
| Do not enable free-threaded (no-GIL) or JIT Python modes | Take | Capability gateway | Debian's Python team treated both as experimental and did not plan to build extensions for them. |
| Run our own package tests at build time and in autopkgtest-style install tests | Adapt | Our own .deb packages, CI | The team's new rule ("if you have tests, run them") fits our "never weaken a test" house rule. (our note) |
| Make our gateway tests fail if zero tests ran | Adapt | CI | Mirrors the pybuild feature discussed; a silent "0 tests" pass hides broken setups. (our note) |
| Before the next Debian release, scan our Python code for removed or deprecated standard modules | Watch | Capability gateway | Each Python version removes modules; the team learned that scanning early is cheaper. (our note) |
| Staged rebuild tooling and PyPy extensions | Not for us | — | Archive-wide Debian work, not our problem. |

## Debian packages, tools and commands named

- python3 / Python 3.12 and 3.13 — the interpreter; 3.13 planned as trixie's default.
- distutils — old Python build module, removed upstream; caused many bugs.
- Lintian — Debian's package checker; a check for PEP 594 removed modules exists, per the talk.
- autopkgtest — Debian's after-install test system; named as in use.
- dh-python and pybuild — Debian's Python build helpers; a pyproject plugin and a "no tests ran" check are discussed.
- setuptools, setup.py, pyproject — Python build methods.
- NumPy — used as the smoke test for a new Python version.
- PyPy — alternative Python; no C extensions built in Debian.
- debusine (debusine.debian.net) — Debian build and QA service, offered for test rebuilds (name heard as "debuzine", UNCERTAIN spelling).
- Salsa — Debian's GitLab, where the team policy lives.
- PPA — Ubuntu build area used for staged rebuilds.

## Open questions and things to verify

- The talk is from 2024, before trixie froze. Check that Debian 13 indeed shipped 3.13 only, and whether a free-threaded interpreter package exists in trixie or later. (our note)
- Whether the pybuild "fail when no tests ran" check became the default after trixie is not stated.
- Whether the team policy change requiring tests was merged is not stated.
- Names are from speech-to-text: "Doko" is most likely Matthias Klose and "Pollo" likely Louis-Philippe Véronneau (UNCERTAIN). "LinkedIn tag" in the transcript is clearly "Lintian tag".
- The bug number read out for invalid escape warnings was garbled; not recorded here.
- The "no tests ran" feature is credited to a garbled name ("Poyos"); that it belongs to pybuild or dh-python is inferred from context (UNCERTAIN).

## One line from the talk

"If you have tests, run them."
