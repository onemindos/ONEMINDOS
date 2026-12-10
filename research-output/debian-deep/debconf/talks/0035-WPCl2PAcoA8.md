<!-- SPDX-License-Identifier: Apache-2.0 -->
# Salsa CI now running for 27 000 packages - what have we learnt?

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=WPCl2PAcoA8 |
| Event and speaker | A DebConf session; the year is not stated in the talk. Speaker: one of the Salsa CI maintainers and the Debian maintainer of MariaDB; name heard as "Auto Kalin" (likely Otto Kekäläinen — UNCERTAIN). |
| Length | 43 minutes |
| Area | test |
| Transcript source | YouTube auto-captions (errors in names and terms are possible) |
| Worth for OneMind | 3 — a ready-made checklist of the checks every Debian package should pass before release; we are on GitHub, so we copy the checks, not the pipeline |

## The answer first

Salsa CI is one shared test recipe that Debian maintainers switch on for a package. On every push it builds the package and runs the same quality checks that Debian's own systems run later, so problems show up before upload.
For OneMind it is a checklist: lintian, autopkgtest, piuparts, blhc, reprotest and a file-conflict check, plus upgrade tests and a monthly scheduled run.
The single most useful thing to do: run that same set of checks on our own .deb packages in our CI, and add a scheduled run so a change in Debian that breaks us is caught by a robot, not by a user.

## What the talk says

- [00:52] Salsa is Debian's GitLab server. Salsa CI is a pipeline definition (a recipe of automatic steps) for GitLab CI that any package can include. The speaker thinks Salsa started in 2018.
- [01:49] About 91% of Debian packages are hosted on Salsa. Nobody knows exactly how many run Salsa CI; a Debian database suggests somewhere between 17,000 and 27,000, counted from configuration, not from real runs.
- [03:04] Turning it on is two steps: point the project's CI setting at a file inside the `debian/` folder and add a short file that includes the shared recipe. It can be done from the command line with the `salsa` tool from devscripts.
- [04:21] The standard pipeline: extract the source, build (64-bit, 32-bit, source), then test with autopkgtest (tests on the installed package), lintian (packaging rule checker), piuparts (install, upgrade and remove cleanly), a "missing breaks" script (finds files that collide with other packages; it was born in Salsa CI and is now in devscripts), and builds that check the split between architecture-specific and architecture-independent parts.
- [05:52] Why: you get the same verdict Debian's quality systems would give, but before upload. Broken uploads to core packages have several times stopped everyone's work for days.
- [06:26] It runs on any branch that has the file. Email arrives when a run starts failing and once when it is fixed; passing runs are silent. Logs and HTML reports are kept as artifacts.
- [08:52] Builds use git-buildpackage. An arm64 runner is shared with packages in the `debian` group; a RISC-V runner also exists (said to be offline at this point, shown online again at 24:08). Also included: blhc (checks build logs for missing security hardening flags) and reprotest (builds twice with variations to see whether the result is identical).
- [10:29] Features are switched with variables in the small file. There are recipes for Ubuntu and for Kali Linux, and the recipe can be run on your own private GitLab.
- [12:51] Custom jobs example, MariaDB: a database has data that must survive for years and a service that must not go down, and people skip releases when upgrading. So the speaker added many upgrade tests: from older versions, from MySQL, from upstream's own packages, across Debian and Ubuntu. Standard autopkgtest cannot cover that.
- [15:58] In progress: testing reverse dependencies (everything that depends on your package) on demand, one job per dependent package, built on a tool heard as "RAT" (likely ratt — UNCERTAIN). Done by a Google Summer of Code student.
- [17:58] In progress: a dashboard, so the team can see when hundreds of pipelines break at once. Today they only learn it from user reports. A recent case broke all reproducibility testing, so that job is switched off for now.
- [25:15] Tip: schedule the pipeline (the speaker does it monthly on some packages). If nothing in the package changed but it now fails, a dependency in Debian broke it, and you know early.
- [26:36] Questions: no way to see queue length; tests needing a full virtual machine are not supported because shared runners are cloud containers without nested virtualisation (bring your own runner instead); no versioned or per-team recipe yet, though it is on the roadmap.
- [37:18] The speaker's rule: CI is a traffic light. Red means stop and fix. Do not pile on tests nobody looks at; builds, autopkgtest and perhaps piuparts are enough for most packages.
- [38:18] The pipeline tests itself: it builds its own base container images and runs new versions against example projects with different configurations, though not daily. At 42:05 an audience member adds that the reprotest breakage came from a security update to sudo, not from the pipeline: a pipeline like this depends on a very large pile of other software.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run lintian, autopkgtest, piuparts and blhc on every .deb we build | Take | Our .deb packages and kits, GitHub Actions CI | These are native Debian tools. A search of our OS and CI folders found none of them in use today. (our note) |
| Add a file-collision check for our packages against the Debian packages in the image | Take | Image build, kits | Our packages land on top of a pinned Debian set; a path clash is what the "missing breaks" script finds. Applying it to our image is our idea. (our note) |
| Schedule a pipeline run with no code change (weekly or monthly) against the next Debian snapshot | Take | Image build pins, CI | It tells us that a Debian change broke us before we bump the pin for real. Fits our nightly suite. (our note) |
| Write upgrade tests the way the MariaDB example does: old version with real data, upgrade, check data and service | Adapt | RAUC A/B updates, box state, Market apps with databases | Owners will skip versions. Our rollback covers the OS; data migrations in our own services need their own tests. (our note) |
| Use reprotest on our own packages | Adapt | Reproducible image build, SBOM | We already aim for reproducible images; reprotest checks each package build alone (our note). Expect it to break now and then, as the talk shows. |
| Keep the test set small and treat red as "stop" | Take | Landing standard, trains | The speaker's own advice. It matches our rule that informational jobs never block and real checks always do. (our note) |
| Build a view of "many pipelines failing at once" | Watch | CI runner pool | Useful at their scale; at ours the train board already shows it. (our note) |
| Adopting the Salsa CI recipe itself | Not for us | CI | It is written for GitLab CI (the talk says it also runs on a private GitLab), and we run on GitHub Actions. Copy the list of checks, not the YAML. (our note) |

## Debian packages, tools and commands named

- Salsa / GitLab — Debian's code hosting server — a service, not a package.
- Salsa CI — the shared pipeline recipe — a set of YAML files, explicitly not a Debian package.
- devscripts — collection of maintainer helper scripts; holds the `salsa` command and the missing-breaks script — in Debian.
- git-buildpackage — builds Debian packages from a Git repository — used by the pipeline; in Debian.
- autopkgtest — tests on the installed package — in Debian.
- lintian — checks a package against Debian's rules — in Debian.
- piuparts — tests install, upgrade and removal — in Debian.
- blhc — build log hardening check — in Debian.
- reprotest — reproducibility test by rebuilding with variations — in Debian.
- ratt (heard as "RAT" — UNCERTAIN) — rebuilds reverse dependencies.
- UDD (Ultimate Debian Database) — source of the usage estimate.
- dbconfig-common — helper that sets up databases for packages — named in the MariaDB example.
- MariaDB, MySQL — databases used as the worked example.
- QEMU / KVM — virtual machines; not available on the shared runners.

## Open questions and things to verify

- The year is not stated. Trixie and Forky are named as examples of releases that could get different test levels (which is current is not said), and a proposal called DEP-18 (host all packages on Salsa, use merge requests and CI) is mentioned as under discussion; check where each stands now.
- UNCERTAIN: the speaker's name; other maintainers heard as "Aquila", "Santiago" and "Arnard" (Kali Linux); the contributor count (heard as 75); a web application heard as "Kaki" (likely Cacti).
- The usage numbers are estimates and the speaker says so.
- The title promises lessons learnt, but when asked directly the speaker named no specific technical lesson, only that in-person support was encouraging. The value is in the checklist, not in conclusions.
- (our note) Verify which of these tools run cleanly inside our GitHub Actions self-hosted runners; piuparts and autopkgtest want root or a VM.
- (our note) Decide whether our .deb sources follow a layout git-buildpackage understands; that decides how much of this is plug-in.

## One line from the talk

"the point of a CI is to be like traffic lights"
