<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian CI/autopkgtest BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=iiGvV4TrFJA |
| Event and speaker | DebConf18, 2 August 2018 (from the archive link in the transcript header). A discussion session ("BoF"). The host is not named; he says he wrote autopkgtest more than ten years earlier while at Canonical and maintains the dgit package. People answering over chat: "Elbrus" and "Terceiro" (heard as "Tercio"), both from the Debian CI side; the host expects "Antonio or Paul" to be watching the stream, surnames not said. An Ubuntu maintainer of the same system speaks near the end, not named. |
| Length | 49 minutes |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good practical habits for testing our own .deb packages, and one strong idea (bisecting a package set) that fits our pinned snapshots very well |

## The answer first

This is a room of Debian maintainers swapping problems and tricks about autopkgtest (Debian's system for testing a package after it is installed) and ci.debian.net (the service that runs those tests for all of Debian). Most of it is about Debian's own archive rules, which we do not live under.

Two things are worth taking. First, small habits for our own .deb tests: make them runnable straight from the source tree, mark tests that cannot run as "skipped" and not as "passed", and avoid rebuilding the package inside the test. Second, the closing discussion: when a test breaks and you do not know which package update caused it, compare the two package lists and search between them. We pin every package from snapshot.debian.org, so we can try that search with exact package sets (our note). In the room it was only a wish, and the speakers warn that half-way package sets may not install together.

## What the talk says

- [00:10] The host opens. He wrote autopkgtest long ago and is happy to see it finally used for its purpose in Debian. He is not part of the ci.debian.net team.
- [01:31] His own experience: with a good test suite he no longer checks things by hand, and his packages reach "testing" (the staging area for the next Debian release) faster. One serious data-loss bug in a package he depends on was caught before it reached testing, and was solved with a "Breaks" field (a line that says two package versions must not be installed together).
- [03:30] First problem from the room: a test fails only because the packages it needs cannot be installed on that processor type. The speaker wants that treated differently from a test that runs and fails. His package has one test per optional backend, and not every backend exists everywhere.
- [04:53] Workarounds offered: install the extra packages from inside the test script, or limit the test by processor type. Both are called ugly. Installing inside the script also needs the "needs-root" restriction (a label saying the test must run as administrator).
- [08:38] Better answer from chat: the "skippable" restriction now exists. A test that declares it may end with a special exit code that means "I ran, but the result is skip". An older hint about a "flaky" restriction had not worked for the speaker.
- [09:36] Second problem: a passing test now shortens the wait before a package moves to testing. A maintainer with very thin tests does not want that reward. He wants "a failure slows me down, a pass does not speed me up". Setting the upload urgency to low did not help. Chat points to an open Debian bug about "trivial" tests, number 904979.
- [13:37] The host's own trick. Tests are re-run only when direct dependencies change. To be re-run when an indirect dependency changes, add a dummy test that lists those packages and carries a restriction so it never runs. The list of trigger packages is produced by dpkg-source (the tool that builds a source package) from all tests, so the dummy still counts. The mailing list judged this the least bad workaround; the patch for the new restriction was not yet filed.
- [16:48] Who may re-run a failed test? In Debian it is open, probably needing a Debian login for an API key. A participant who has seen this in Ubuntu warns that Ubuntu restricted its retry button too much, so unreliable tests cause a lot of friction. The host has heard no such complaint in Debian yet.
- [18:17] Can the tests run automatically after a local build? Yes: chat confirms both pbuilder and sbuild (Debian's two clean-room build tools) have an option for it. The host's stronger advice: give your tests a way to run directly on your working tree, so the same tests serve daily development and the formal run.
- [21:55] autodep8 (heard as "auto dep test") generates simple tests automatically for some languages, for example "can this Python or R module be loaded". On ci.debian.net these generated tests run only for packages on a whitelist kept by the service, and they are not used for the migration decision. The CI team wants that list to become empty, because each package should declare its tests itself, in debian/tests/control or in a control.autodep8 file. Do not add an empty control file to switch tests off; ask to be removed from the list.
- [28:38] Running autopkgtest on every commit in Salsa (Debian's GitLab). Nobody in the room does it yet; one person starts during the session and promises a documentation patch. The host notes autopkgtest can run with the "null" backend (run right here, no virtual machine).
- [34:35] Advice from chat: avoid "needs-build" (a label that makes the test rebuild the whole package first) because it wastes CI time. Build only the tests. A wiki page of autopkgtest best practices is linked.
- [35:48] The Ubuntu maintainer describes the harder version of the system. Ubuntu blocks a package fully on a test regression; Debian in 2018 only adds delay (chat says Debian intends to block later). The pain: the blame often lands on the wrong package. Only first-level dependency changes are caught when they happen; breaks from deeper dependencies, the base system or "Recommends" slip in. Developers then learn to ask for an override, and nobody fixes the real cause.
- [38:35] Ideas from the host's day job on the Xen project's CI (heard as "Zen"): re-test the supposedly good baseline to see whether it is still good. He also sketches a sounder design: test a whole night's batch of updates with every package's tests and, on a failure, bisect the batch (bisect means halving the list of changes again and again until the guilty one is found). He admits this needs a massive amount of computing power.
- [45:42] In the Xen CI every regression is bisected automatically. A clear result is mailed to a list everyone reads; an unclear one goes to a list nobody reads. Done for Debian, this would name the guilty package after a few days and show that the blocked update was innocent.
- [41:21] A wish from the room: automatic bisecting when a test fails for a reason outside the direct dependencies. The host's answer: autopkgtest could print the full list of installed packages at the end of a run, so two runs can be compared and a wrapper could bisect between them. The Ubuntu maintainer understands the list ci.debian.net shows to be only the base image, not what the test added. A catch (43:11): in-between package states may not install together, and rebuilding the archive as it was at a past moment is a problem (this sentence is garbled in the transcript, UNCERTAIN).
- [46:35] On policy: the host thinks the package that caused the break should get a temporary release-critical bug, though he says this is not yet agreed in Debian. The broken package should also improve its tests, for example by listing the culprit as a test dependency, so the next such break is caught early.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| When a boot battery goes red after a snapshot bump, bisect the package set: compare the old and new package lists (our SBOMs) and build images half-way between the two snapshot dates until the guilty package is found | Adapt | Image build (pinned snapshot.debian.org), QEMU batteries T1-T5 | The talk's best idea, raised there only as a wish. (our note) Every package of ours is pinned to a snapshot date, so we can rebuild both ends exactly; half-way sets may not install together, as the talk warns. Write it as a small script and a runbook page. |
| Before blaming a new change, re-run the last known-good image once | Take | CI trains, QEMU batteries | The Xen CI habit from the talk. It separates "our change broke it" from "the test or runner is unreliable". It fits our rule that flakes are re-run, never re-pushed. |
| Give each of our own .deb packages a debian/tests/control with real after-install tests, runnable with autopkgtest | Adapt | Our own .deb packages and kits | Debian-native way to test an installed package. Our repo has no autopkgtest use today (checked: no match in os/ or test/). Start with the packages that ship services. |
| Use the "skippable" restriction when a test cannot run on a board (for example no GPU, no TPM), so the result says "skipped", not "passed" | Take | Package tests, hardware lab | The talk's answer for tests that cannot run on one processor type. (our note) A skip that looks like a pass hides missing coverage on arm64 and old PCs. |
| Keep tests runnable straight from the source tree, with the packaged run as a thin wrapper | Take | All package and gateway tests | The host's main advice. Same tests in daily work and in the formal gate, fewer environment surprises. |
| Do not rebuild the package inside its test ("needs-build") unless truly needed | Take | CI runners | Advice from the Debian CI side in the talk: a full rebuild wastes CI time. (our note) Runner minutes are our scarce resource. |
| Blocking versus delaying on a red test, and who may press "retry" | Watch | Landing standard | Two Ubuntu lessons from the talk: a retry button that too few people may press causes friction when tests are unreliable, and hard blocks with the blame on the wrong package teach people to ask for overrides. (our note) Our standard already lets the coordinator re-run flakes; keep it that way. |
| autodep8 generated tests and Debian's migration rules | Not for us | none | These are rules for Debian's own archive. We do not upload there. |

## Debian packages, tools and commands named

- autopkgtest — runs a package's tests against the installed package — in Debian (the host wrote it).
- ci.debian.net (Debian CI) — the service that runs autopkgtest for the archive — a Debian service.
- debian/tests/control — the file that declares a package's tests, their needs and restrictions — part of the autopkgtest format.
- Restrictions named: skippable, needs-root, needs-build, flaky (said not to have worked for one speaker) — labels in the test control file.
- autodep8 — generates standard tests per language (Python, R); control.autodep8 lets you add your own next to them — in Debian.
- dpkg-source — builds the source package and writes the list of trigger packages (the Testsuite-Triggers field) — in Debian.
- britney (heard as "Brittany") — the program that decides what moves to testing — Debian infrastructure.
- sbuild, pbuilder — clean-room package builders, both with an option to run autopkgtest after a build — in Debian.
- schroot — the chroot tool sbuild uses — in Debian.
- Salsa and GitLab CI — Debian's code hosting and its pipeline runner — a Debian service.
- lintian — Debian's package checker, mentioned as hinting about language tests — in Debian.
- dgit — the host's package, used as his example of heavy tests — in Debian.
- git bisect — search between two commits for the one that broke something — general tool.
- Gobby — shared note-taking tool used in the room — not stated.

## Open questions and things to verify

- The special exit code for "skippable": the transcript garbles it as "7.7". (our note) The autopkgtest documentation gives 77; confirm before use.
- Debian was only delaying migration on failures in 2018 and planned to block. (our note) This has since changed; check today's rules if we ever depend on them.
- Whether the "trivial test" request (bug 904979) and the "print installed packages" wish were later implemented. (our note) Later autopkgtest has a "superficial" restriction and writes package lists into its output directory; verify on Debian 13.
- The name of the restriction for the dummy "trigger only" test was not said clearly. (our note) Probably "hint-testsuite-triggers"; UNCERTAIN.
- Chat names are heard as "Elbrus", "Albus", "Tercio", "Terzio", "Tercario": two people, spellings UNCERTAIN.
- For our bisect idea: snapshot.debian.org keeps several archive states per day, but a half-way package set may not install cleanly. The talk warns about exactly this. Needs a trial.

## One line from the talk

"You'd eventually know who to blame."
