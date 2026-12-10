<!-- SPDX-License-Identifier: Apache-2.0 -->
# E: lintian: bits-from-the-lintian-maintainers

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=hdvfDGyv-Es |
| Event and speaker | DebConf19 (from the archive link in the transcript header). Speaker introduced as Chris Lamb (heard as "Chris Lamp"), a Lintian maintainer |
| Length | 43 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — a free, Debian-native quality check we can add to our own .deb builds this week |

## The answer first

Lintian is Debian's automatic checker for packages: you point it at a built package and it lists mistakes and bad habits, each with an explanation and how to fix it.
OneMind builds its own .deb packages and (our note) the repo shows no Lintian step today.
The single most useful thing: run Lintian on every .deb we build in CI, fail the build on errors, and write a short override file with a reason for anything we knowingly keep.
It also doubles as a teacher of Debian packaging rules, which suits a founder who is learning.

## What the talk says

- [01:33] A "linter" is a tool that does not check whether input is valid; it finds things worth improving in input that already works. The name comes from pocket fluff.
- [03:26] Lintian installs with apt and newer versions are kept available through backports (newer packages rebuilt for the stable release), so any Debian system can run a recent one. You normally run it on the .changes file (the small file that describes a finished package build).
- [04:12] Each output line has a severity letter (E error, W warning, I info), the package, a tag (the short name of the problem), and often the file or text at fault. He recalls about 1,300 tags (number given from memory).
- [05:55] The info option prints a long explanation for each tag: why it matters, how to fix it, and links to Debian Policy (the rulebook for packages) or other references.
- [07:11] Overrides: when Lintian is wrong for your case, you add a small file to the package saying so. It is meant for real reasons, not to silence noise.
- [07:51] Results for all of Debian are published on a website, one page per maintainer.
- [08:31] Below "info" there is a "pedantic" level. Separately, "experimental" checks are new ones that may give false alarms; you must opt in. One example is a check for systemd service files that lack hardening settings (limits that box a service in, such as a private temp folder).
- [10:52] A small set of tags are "auto-rejects": the Debian archive refuses the upload outright. Examples: installing a file straight into the top-level directory, shipping an apt keyring inside a package, some embedded libraries. Some can be overridden, some cannot.
- [11:58] All Lintian results are also loaded into the Ultimate Debian Database (a SQL database about Debian) so anyone can run queries across every package.
- [13:28] Past year: about a hundred new checks. Examples: an empty (zero-byte) file in the programs directory, which once came from a build race; version numbers that go backwards or are reused; binaries that contain the build folder path, which breaks reproducible builds (same input, same output, bit for bit); hand-made debug-symbol packages now that these are automatic.
- [17:12] More new checks: scripts that read the dpkg database directly; install scripts still carrying code for very old releases; non-free packages that will not be auto-built; and, for security, packages that install an apt keyring.
- [19:20] The test suite was reworked onto Perl's TAP style, with better coverage, and about half the maintainers' time goes to fixing false alarms.
- [20:19] Policy and Lintian overlap but are not the same. Lintian checks some Policy rules, adds good-practice checks Policy will never contain, and misses some Policy rules. Example: vendor-specific patch lists (extra patches applied only on one derivative, such as Ubuntu) were sent to the Policy editors, who decided against them, and Lintian then warned about them.
- [25:48] Because nearly everyone reads its output and likes to reach zero warnings, Lintian acts as an unofficial rulebook. The maintainers try to be careful with that power, using severity and a separate "certainty" rating, and avoiding strong tags where the project has not agreed.
- [28:24] Lintian can steer many packages at once without anyone uploading fixes for other maintainers: his example is a warning for packages that still use Python 2. He also notes that findings seen before upload stay private, so mistakes can be fixed quietly.
- [31:20] Plans: faster tool and faster tests (the suite takes about 25 minutes locally and close to an hour on Debian's GitLab, Salsa), structured output that could link straight to the offending line, and lintian-brush, a separate tool that fixes many simple findings automatically.
- [33:44] How to help: file bugs with the exact package and output, improve the explanations, suggest new checks with a tag name and draft text, triage old bugs, send merge requests with tests. The code is Perl.
- [40:50] An audience member says running Lintian at the pedantic level taught him a great deal about packaging and policy changes.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run lintian on every .deb we build in CI and fail on E-level tags | Take | Our .deb packages (CLI, daemon, kits) | The talk shows it catching empty binaries, bad versions and wrong file locations before upload. (our note) It is Debian-native and free, and the repo has no Lintian step today; failing on E-level tags is our choice, not a rule from the talk |
| Keep a lintian-overrides file per package, each line with a written reason | Take | Our .deb packages | The talk's intended way to disagree with the tool. Keeps the gate strict without blocking honest exceptions |
| Enforce the "binary contains the build path" check | Take | Reproducible image and package builds | The talk calls it an early warning that a package will not rebuild bit for bit. (our note) Reproducible builds are one of our core promises |
| Never ship an apt keyring or repository key inside a kit or add-on package; reject it in our own gate | Take | Kits, Market, update trust | The talk says Debian's archive rejects such packages because they bypass system security. (our note) Our trust must come only from the owner's keys |
| Turn on the experimental systemd-hardening check for our own service files | Adapt | Go daemon, gateway and other OneMind services | A free reminder list of hardening settings. The speaker says it was experimental because its list was incomplete and gave false alarms, so read the results by hand rather than gate on them |
| Try lintian-brush once on each package to clear simple findings | Adapt | Our .deb packages | The talk says it already fixes many simple findings. (our note) Review its changes like any other change |
| Run the info and pedantic levels now and then as a learning exercise | Take | Founder learning, builder briefing | The explanations teach Debian Policy in small, concrete pieces |
| Vendor-specific patch lists | Not for us | Packaging | The talk says Debian Policy decided against them. (our note) We do not patch Debian packages this way |

## Debian packages, tools and commands named

- lintian — Debian's package checker — in Debian, with newer versions in buster and stretch backports per the talk
- lintian-brush — automatic fixer for many Lintian findings — described as a tool in its own repository
- dak — the software that runs the Debian archive and applies the auto-rejects — Debian infrastructure, not something you install for this
- dpkg — Debian's low-level package tool; its database should not be read directly by scripts — core Debian
- Debian Policy — the rulebook packages must follow — a Debian document
- Ultimate Debian Database (UDD) — SQL database of facts about Debian, including Lintian results — a Debian service
- lintian.debian.org — website with Lintian results for the whole archive — a Debian service
- sources.debian.org — website for browsing package source — a Debian service
- Salsa — Debian's GitLab, where Lintian is developed — a Debian service
- Debian BTS — Debian's bug tracker — a Debian service
- dbgsym packages — automatically made debug-symbol packages — standard Debian feature
- TAP — a common test output format from the Perl world — used by Lintian's own tests
- gcc — the C compiler, named as an example of warnings built into a compiler — not the subject

## Open questions and things to verify

- The talk is from 2019. Tag names, severity levels and the "certainty" rating may have changed since. (our note) Check the Lintian version in Debian 13 before writing gate rules by tag name.
- The tag count is given from memory by the speaker and corrected mid-sentence. UNCERTAIN.
- Whether the systemd-hardening check is still experimental is not known from this talk.
- The public results website and its per-maintainer pages may no longer work as described. (our note) Verify before relying on it.
- Lintian is written for packages built the standard Debian way. (our note) Our CLI package appears to be assembled directly rather than with debhelper, so expect a batch of first-run findings; some will be real, some will need overrides.
- The speaker's surname is a caption guess. UNCERTAIN spelling. Other names mentioned (Felix, Sean, Paul Wise, Guillem) are first names or caption guesses.

## One line from the talk

"It's just code. It's not judging you."
