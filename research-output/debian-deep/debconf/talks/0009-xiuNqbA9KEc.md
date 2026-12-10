<!-- SPDX-License-Identifier: Apache-2.0 -->
# Salsa CI BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=xiuNqbA9KEc |
| Event and speaker | Event and year not stated in the talk. A discussion session led by the active Salsa CI maintainers, who introduce themselves by first name: Otto, Santiago, Aquila (spelling UNCERTAIN) and Emmanuel. |
| Length | 39 minutes |
| Area | test |
| Transcript source | YouTube auto-captions (errors in names and terms are possible) |
| Worth for OneMind | 2 — Salsa CI is tied to Debian's GitLab and we use GitHub Actions; the value is the list of checks and a few good CI habits |

## The answer first

Salsa CI is the ready-made test pipeline that Debian packagers switch on for a package on Debian's GitLab server ("Salsa"). It builds the package and runs Debian's standard quality checks on every change. This session is the maintainers answering questions; there is no big news.

OneMind cannot use the pipeline as it is, because it is written for GitLab. What we can take is its idea: run the same Debian-native checks on our own .deb packages, and follow its rule that a new check starts as "allowed to fail" and a pipeline that is always red gets trimmed until it is green.

## What the talk says

- [00:31] The maintainers open the floor. One of them gave an introductory Salsa CI talk the day before; this session is questions only, worked through a shared notes page.
- [01:40] Current top priority: move the build step to sbuild (Debian's standard package build tool) in "unshare" mode (a way to isolate a build without needing administrator rights). It has been long and complex but is nearly done.
- [02:30] Limits of autopkgtest (Debian's test system for installed packages) inside Salsa CI: there is no QEMU support, so tests that need a whole virtual machine cannot run; and the shared runners (the machines that execute jobs) only allow web traffic out.
- [03:17] One idea: give Salsa CI its own test infrastructure like Debian's central test service, built on Debusine (a newer Debian system for running build and test tasks), so results match the official ones and tests of dependent packages become possible.
- [06:43] Likely split of roles: Salsa CI tests one package; Debusine tests how a group of changed packages work together. A prototype already rebuilds the packages that depend on yours, by creating child pipelines on the fly. It only builds them; running their tests is harder. A Debusine developer in the room says Debusine already implements running the tests of dependent packages.
- [09:21] A hybrid is floated: a Salsa CI job that hands work to Debusine and shows the result back in the pipeline. Nobody in the room knows the best GitLab mechanism for showing outside results; they agree to open an issue.
- [12:21] A practical trap: if you switch Salsa CI on through the project settings instead of a file in the packaging branch, a GitLab bug makes it run on branches that have no packaging at all. The documentation now says to use the file.
- [14:38] Complaint: jobs wait about two minutes before even starting. The maintainers do not control the hardware; runners are small two-core virtual machines. The Salsa administrators said they are adding hardware and reworking the runners.
- [17:01] You can register your own runner for your project or group. One attendee runs a small shell runner next to an openQA server (openQA is a tool that tests a whole system by driving its screen) so Salsa can trigger it within a second.
- [18:27] How new checks are introduced: the jobs mirror what Debian's archive runs after upload, so they change rarely. A newer "missing breaks" check was added as allowed-to-fail. They lack statistics on failures, so a Google Summer of Code student is building a dashboard; an early prototype was published the week before.
- [20:53] Versioning idea, not built yet: release-specific pipeline files (for example one for forky) with stricter defaults that a maintainer opts into, and lighter ones for stable and long-term-support updates, where lintian need not pass but build and autopkgtest must. Today the pipeline already reads the target release from the package's changelog.
- [26:31] Running Salsa CI on another GitLab server works, but some autopkgtests need privileged runners. They estimate most failures come from how that server and its runners are set up. A tool called gitlab-ci-local can run most of the jobs on a laptop in containers.
- [33:39] The reprotest job (it builds twice and compares, to check reproducibility) is not the same tooling as Debian's official reproducible-builds service, so results differ. Fixing that waits for the sbuild move.
- [34:37] Advice on failing jobs: if a job always fails for no good reason, disable it; if it fails for a real reason, fix it. A pipeline is a traffic light. Keep a smaller set that is green, and extend later.
- [37:25] Expensive jobs such as rebuilding all dependent packages stay opt-in: a manual button on the pipeline, or a variable passed with the push.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add a Debian-native check job for our own .deb packages: lintian first, then an autopkgtest that installs the package in a clean trixie chroot | Adapt | Our .deb packages, CI (the CLI package workflow) | The repo builds a .deb in CI and inspects it with dpkg-deb, but no lintian or autopkgtest was found. These are the checks Debian itself trusts. (our note) |
| Introduce every new check as allowed-to-fail, then make it required once green | Take (we already do this) | CI, landing standard | Same idea as our informational checks that never hold a train. The talk shows Salsa CI adding a new check this way; making it required later is our addition. (our note) |
| Trim or fix any job that is always red; never leave it ignored | Take | CI, merge trains | A red light nobody reads wastes runner time and hides real failures. Fits the rule "flakes are rerun, never re-pushed". |
| Keep heavy jobs opt-in by manual trigger | Take (we already do this) | Full QEMU battery, self-hosted runners | Matches our practice of image plus first boot per attempt and the full battery once at the end. |
| Look at openQA for testing the box screen | Watch | Desktop, kiosk, onboarding tests on the box screen | The talk only mentions it in passing, but Debian uses it to test whole systems by driving the screen. Whether it is packaged in Debian 13 is UNVERIFIED. (our note) |
| Use the Salsa CI pipeline itself | Not for us | CI | It is GitLab-only and some of its tests need privileged runners. We are on GitHub Actions. Revisit only if we ever submit a package to Debian. |
| Use autopkgtest's QEMU mode on our own runners for tests that need a full machine | Watch | QEMU boot batteries, R530 lab | Salsa cannot do this on shared runners; we can, because we own the runners and already boot QEMU. (our note) |

## Debian packages, tools and commands named

- Salsa CI — the shared pipeline for Debian packages on Debian's GitLab; a Debian team project, not a package you install.
- sbuild — standard Debian package builder; in Debian.
- unshare (sbuild's unshare mode) — builds in an isolated namespace without root; in Debian.
- autopkgtest — runs tests against installed packages; in Debian.
- QEMU — virtual machine emulator; needed for full-machine test isolation; in Debian.
- Debusine — Debian's newer task and workflow service for builds and tests; Debian infrastructure.
- the central Debian test service (Debian CI) — runs autopkgtest for the archive.
- lintian — packaging mistake checker; in Debian.
- reprotest — builds twice with variations and compares; in Debian.
- the "missing breaks" check — detects file conflicts between packages that lack the right declaration; a Salsa CI job.
- openQA — whole-system test tool that drives the screen; mentioned by an attendee.
- GitLab runners (shared, shell, privileged) — the machines and modes that execute jobs.
- gitlab-ci-local — third-party tool to run GitLab pipelines on a laptop (exact name as heard; UNCERTAIN).
- Kali and Ubuntu — two other distributions with their own Salsa CI recipes.
- Google Summer of Code — source of the dashboard and other student work.
- Heard as "OBS Build" at one point; almost certainly sbuild. UNCERTAIN.

## Open questions and things to verify

- Has the sbuild/unshare move landed? The talk only says it was close to done.
- Does a release-specific pipeline file (forky) exist now? It was only an idea.
- Whether the release team will require reproducible builds for entry into forky was mentioned as a plan, not a fact. Verify before quoting it.
- Which checks does the default Salsa CI pipeline run today? The talk names only some. The project documentation has the full list; we would copy that list for our own job. (our note)
- Is openQA practical for our Wayland desktop and kiosk mode? Not covered here; needs its own look. (our note)
- Speaker names are first names from auto-captions; "Aquila" in particular is UNCERTAIN. A person called Colin is referred to for Debusine.
- The event and year are not stated; mentions of forky place it around the Debian 13 release. (our note)

## One line from the talk

"If everything is green, you can continue as you planned."
