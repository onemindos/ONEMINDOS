<!-- SPDX-License-Identifier: Apache-2.0 -->
# using autopkgtest results for unstable to testing migration

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=KfWbZE1J8x8 |
| Event and speaker | DebConf17 (from the archive link in the transcript header; the year is not stated in the talk, only that the next release is "buster"). A discussion session ("BoF"). The host does not say his name. People named: Niels (release team, joining remotely), Steve Langasek (offered help), Antonio (runs the debci service). An Ubuntu maintainer of the same system speaks often but is not named. |
| Length | 42 minutes |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — not about our tools, but a clear lesson book on how to let test results gate a release without drowning in false alarms |

## The answer first

This is a planning discussion from 2017: should Debian stop a new package from moving into "testing" when it makes an automatic test go from pass to fail? The room agrees on a careful start: reward good results, slow down bad ones, and keep humans in the loop before any automatic bug filing.

For OneMind the technical plan itself is Debian-internal. The useful part is the set of rules for a test gate: block on regressions only (pass turned into fail), retry before you blame, test the new piece against the known-good base, and keep a small queue separate from a huge one. Our train gate and nightly update pipeline should follow the same rules.

## What the talk says

- [00:04] The session is a discussion, not a lecture. The host started the work the previous December because nobody else was doing it. He has a shared notes page and wants to air concerns raised on the developer mailing list in January.
- [01:53] Background: autopkgtest is Debian's system where a package carries its own tests, run on a central service against the installed package. At the time the results were only shown to maintainers; nothing acted on them.
- [02:37] The goal, copied from Ubuntu: take a new package from "unstable" (the incoming area), test it inside "testing" (the area the next release is made from), and also run the tests of the packages that depend on it ("reverse dependencies"). Block the move if something that used to pass now fails.
- [03:35] First objection: when a dependent package's test fails, the real cause is often a third package pulled in at the same time. Finding the guilty one is hard. The reply [04:51] (speaker unclear, host or an Ubuntu voice) is that they test against what is already in testing, so the base is known-good and only the new piece changes.
- [05:47] The Ubuntu maintainer says even Ubuntu has not reached "exactly one change per test run". Doing that for every dependency level would be an enormous number of runs; a core library like glibc shows why.
- [06:53] The release team's first step: change the waiting time ("age") before a package may migrate. Passing tests shorten it. The host wants failing ones to lengthen it; later in the session he reports that Niels agrees [34:01].
- [08:27] An Ubuntu voice: the most common real case is simple. A new upstream version fails its own tests, migrates anyway, then breaks the things built on it. Catching that class alone is a big win.
- [09:10] A condition for all of this: the uploaded package's own test results must arrive well before its waiting time runs out. The answer given is that results come within about half an hour, far inside the waiting period of days.
- [10:43] A side wish: run the same tests on proposed updates to stable releases and on security uploads. The debci side is meant to be generic enough for that; the security archive has no staging area yet.
- [12:02] Two ways to enforce: inside britney (the program that decides migration, with release-team overrides called "hints") or by filing release-critical bugs in the bug tracker. The host fears constant override requests would not scale for the release team. Ubuntu's hints can ignore one known failure while still watching all other tests.
- [18:14] What counts as blocking: only a regression. A test that has never passed is not a blocker under this plan.
- [19:54] Flaky tests (fail once, pass on retry) are the big risk. Examples: a mirror that had not synced, and a Perl transition that produced about a thousand failures that were really "cannot install yet". Suggested guards: wait some days, retry several times, and stop automatic action when thousands fail at once.
- [23:10] Strong pushback against fully automatic bug filing. The person who does archive-wide rebuilds says a human should look at the list first. Others answer that a process running every hour cannot have a human on every result. piuparts (an install/upgrade/remove tester) is given as an existing gate that blocks without always filing a bug.
- [30:19] Capacity: debci ran container tests on Amazon machines with plenty of room. Full virtual-machine tests were not possible there because nested KVM was not available; a QEMU backend was being finished. Ubuntu starts cloud VMs through OpenStack and runs tests over SSH. Architectures: Intel now, PowerPC 64 soon, arm64 had failed for lack of solid hardware.
- [34:40] Plumbing: britney will ask debci for tests over an HTTP API. Ubuntu's lesson: keep separate queues, so an upload that triggers more than about 20 tests goes to a "huge" queue and small uploads are not stuck behind it; serve the queues in turns so neither starves.
- [37:05] Agreed next steps: make britney aware of the results, let the release team switch on the age changes, no automatic bug filing at the start, and better notices to maintainers, above all when a dependent package's test is the one failing. Ideas raised, not decided: plain email instead of bugs, a package-tracker subscription, the "excuses" page.
- [37:10] Status of the code: the host has a second version of his autopkgtest changes that no longer hard-codes distribution names, so derivatives of Debian can use it too. The debci changes are expected to be small; the britney work is the big next piece. He had hoped to have it early in the buster cycle [34:15].

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Gate on regressions, not on raw failures: a check blocks only if it passed on the last good build and fails now; never-passed checks are tracked as a to-do list | Adapt | Train gate, QEMU batteries T1-T5 | The room's central rule. It keeps the gate honest without stopping all work for old, known problems. Our rule "never weaken a test" still holds: the known-fail list is visible, not hidden. (our note) |
| Retry a failed run before acting, with a pause between tries, and treat "fails some of the time" as its own bug to fix | Take (we already rerun flakes) | CI, merge loop | Matches our landing standard (flakes are rerun, never re-pushed). The added step is to file the flaky test as a bug each time. (our note) |
| Add a safety valve: when a very large share of checks fail at once, stop and look for one shared cause (mirror, runner, base image) before blaming single changes | Take | CI runner pool, nightly security rebuild | The Perl example: a thousand "failures" with one cause. Our snapshot mirror or a runner outage would look the same. (our note) |
| Test one change against the known-good base, not against a pile of other new changes | Take | Nightly security image rebuild (`os/update`), trains | Makes the guilty change obvious. Our nightly rebuild already compares against the last published build; keep the package diff in the report so the cause is one click away. (our note) |
| Keep a fast lane and a slow lane in CI so a huge job cannot starve small ones | Adapt | Self-hosted runner pool | Ubuntu's "huge" queue lesson. We already have limited runners and long boot batteries. (our note) |
| Add autopkgtest-style "as installed" tests to our own .deb packages and kits | Watch | Our .deb packages, kits | The repo shows no autopkgtest use today. It is the Debian-native way to test a package after install; see talk 1077 for the how. (our note) |
| Automatic bug filing from Debian's gate | Not for us | — | Debian-internal process question. |

## Debian packages, tools and commands named

- autopkgtest — runs a package's own tests against the installed package; in Debian.
- debci (ci.debian.net; heard as "DAPC", "Dev NCI") — the service that runs autopkgtest for the whole archive; Debian infrastructure.
- britney (heard as "Brittany") — the release team's program that decides what moves from unstable to testing; Debian infrastructure. The talk mentions two britney runners in Debian.
- britney hints — release-team override entries, including ones that ignore a named test failure.
- BTS — the Debian bug tracking system.
- piuparts (heard as "pure parts", "POP") — tests install, upgrade and removal of packages; already blocks migration on regressions.
- autopkgtest-cloud — Ubuntu's worker code that takes test requests from AMQP queues and runs autopkgtest; hosted on Launchpad, not stated to be in Debian.
- AMQP — a message-queue protocol used by Ubuntu between britney and the test workers.
- QEMU and LXC backends of autopkgtest — VM and container test beds.
- OpenStack / the nova SSH setup script in autopkgtest — how Ubuntu starts test VMs.
- Packer — VM image builder, mentioned by an audience member; not stated to be in Debian.
- Debian package tracker and UDD maintainer dashboard — where maintainers see status and feeds.
- Jenkins — named only as an example of a system that mails on failure.

## Open questions and things to verify

- This is a 2017 plan. Debian has since switched this gate on in britney (our note); check the current release-team documentation for today's rules on age bonus, regressions and retries before quoting any detail.
- The exact age numbers are not given in the session.
- Whether a failing test on one architecture blocks everything is not discussed here.
- "nested KVM not available on Amazon" was true for the speaker at the time; cloud offers have changed since (our note).
- Names heard through speech-to-text: "Niels" and "Steve Langasek" are likely correct; the host's name and the Ubuntu maintainer's name are never said. UNCERTAIN.
- The threshold of "about 20 tests" for the huge queue was given from memory by the speaker. UNCERTAIN.
- "PPA bikeshed" is mentioned as a later project of the host; no details are given.

## One line from the talk

"Nobody's doing the work, so I'm gonna do the work."
