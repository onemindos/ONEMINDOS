<!-- SPDX-License-Identifier: Apache-2.0 -->
# An infrastructure on containers to build your own Debian based distro

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Zef4mTYC4rk |
| Event and speaker | DebConf19 (from the archive link in the transcript header). Speaker introduces himself as Andrew Lee, a Debian developer from Taiwan since 2009, working at Collabora (name spellings UNCERTAIN, the captions garble them) |
| Length | 35 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a clear picture of how a team builds many packages for many targets, but we build few packages and the Debian packaging of this tool was not recommended for public use |

## The answer first

The talk shows the Open Build Service (OBS), a build farm from openSUSE, running in Docker containers to build Debian packages for several releases and chip types from one upload.
For OneMind it is background, not a tool to adopt now: we have a handful of our own packages and already build them in CI.
The single most useful thing is the workflow idea: every package change lands in a test repository first, is checked, and only then is copied to the production repository that boxes update from.
Keep OBS in mind for the day we build dozens of packages for x86 and arm64 at once.

## What the talk says

- [00:18] The speaker shares what his team uses at work to build Debian-based distributions: the Open Build Service (OBS), a server that builds packages for you. He packaged it for Debian himself, starting with the "stretch" release.
- [02:32] The old way: for every release (stretch, buster), every chip type (amd64, arm) and every extra distribution (Ubuntu) you keep one clean build room, called a chroot (a small separate copy of the system used only for building). The number of chroots to look after grows fast and becomes a mess.
- [04:16] His answer: run OBS inside Docker containers on any host system. OBS then creates and looks after all the build rooms itself.
- [05:00] You upload only the source. OBS sets up a fresh clean chroot each time and builds in the same way for everyone on the team, so results do not depend on one person's laptop. One source package is built for several releases and chip types at once.
- [06:41] OBS also publishes the results as a package repository (a download folder that apt can read) and has a review step: a change can be submitted, tested by a quality team, and only then accepted into production.
- [07:46] It keeps a history of every source upload, viewable in the web page, and lets you go back to an earlier one.
- [08:30] It works out build dependencies (the packages needed to build another package) by itself, orders the builds, and shows which packages failed or are blocked and why. Access rules per project decide who may upload, review or even see a project.
- [10:22] Setup: install Docker and docker-compose, fetch the OBS Docker image repository, build the images by following its readme, start them, and set a DNS name for the service. He skips the live install.
- [12:16] Warning from the speaker: change the default admin password, and do not expose this Debian-packaged OBS to the public internet. Security support is limited because Debian ships a different set of Ruby libraries than the upstream project supports. For a public service use the upstream openSUSE version.
- [13:48] A helper script creates a test project and uploads a "hello" package. It uses "download on demand" (DoD): OBS fetches build dependencies from a Debian mirror only when needed, so you do not keep a full local mirror.
- [17:29] The parts: a storage server, workers (build machines, add more to build in parallel), one web front end that needs a SQL database (a Ruby on Rails app), and the command line tool osc with a dput-style plugin for uploading.
- [18:25] Demo of the daily loop: check out a package with osc, change it, add a changelog entry, rebuild only the source package, swap old files for new, commit, and watch the builds in the web page.
- [24:48] How his team extends it: a merge tool that pulls in new upstream Debian versions automatically and submits them for approval (humans only step in when the merge or build fails); a hook that updates the bug tracker when a package reaches production; Jenkins jobs that build packages and whole system images from Git.
- [28:26] LAVA (a system from Linaro that runs tests automatically on real boards, also used behind KernelCI) boots the built image on real hardware before any user gets it.
- [31:01] Questions: going back to an old version is meant for internal testing, not for something already published; fixing a published mistake needs manual work. Separate repositories for testing and production are possible. By default OBS publishes a simple "flat" repository; his team hooks in another Debian tool to produce a full archive layout.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep two package repositories: a test one and a production one, and promote a package only after tests pass | Adapt | Our .deb packages and kits, update pipeline | The talk's core workflow. It fits our lab ring first, live ring second rule. (our note) A plain signed apt repository made with a Debian-native tool such as reprepro or aptly is enough at our size |
| Do not run our own OBS server now | Not for us | Build infrastructure | We build few packages and CI already does it. OBS is several services plus a database to keep alive, and the speaker himself says the Debian-packaged version should stay internal |
| Revisit OBS when we build many packages for x86 and arm64 across more than one Debian release | Watch | Build infrastructure | That is exactly the mess the talk solves: many build rooms for many targets |
| Always build our packages in a fresh, clean chroot, never on a developer machine | Take | CI package builds | Same result for everyone, which also supports our reproducible image goal. (our note) Debian's native tool for this is sbuild |
| Automate real-board boot tests with LAVA once the hardware lab has boards wired up | Watch | Testing, hardware lab | We have no automated real-board tests yet. LAVA is the tool the talk names for this, and it is used by KernelCI |
| Treat "revert" as a test-stage tool only; a bad published package is fixed by a new, higher version | Take | Update pipeline, kits | The speaker's answer in questions: once users have it, going back needs manual repair. RAUC rollback covers our image, but not add-on packages |

## Debian packages, tools and commands named

- Open Build Service (OBS) — openSUSE's package build farm — the speaker says he made the Debian package for it, on stretch
- obs-api — the web front end and API (Ruby on Rails, needs a SQL database) — named as a component
- obs-worker (heard as "OBS worker") — the machine or container that does the builds — named as a component
- osc — command line client for OBS (check out, add/remove, commit) — named as a package
- osc dput plugin (heard as "OSC deep-put") — uploads a source package to OBS in the style of dput — named as a plugin (exact package name UNCERTAIN)
- docker.io and docker-compose — container runtime and multi-container starter — named as needed on the host
- dpkg-buildpackage — builds a Debian package; used here to build the source package only — standard Debian tool
- Merge-o-Matic (heard as "merge our MISC") — tool that merges new upstream package versions automatically, said to come from Ubuntu — not said to be in Debian (name UNCERTAIN)
- Jenkins — automation server used to build packages and images from Git — not said to be in Debian
- GitLab — triggers the image build jobs — not said to be in Debian
- LAVA — Linaro's automatic test system for real hardware — not said to be in Debian
- KernelCI (heard as "Kino CI") — project that tests kernel boots, built on LAVA — not a package
- Debian maintainer's guide — the document he points beginners to for packaging basics

## Open questions and things to verify

- The talk is from 2019. Whether OBS is still packaged in current Debian, and whether its security support has improved, must be checked before anyone considers it. (our note)
- The speaker's name and employer are garbled in the captions. UNCERTAIN.
- The name of the automatic merge tool is unclear in the captions. UNCERTAIN.
- The talk does not say which Debian tool his team hooks in to publish a full archive layout instead of the default flat repository.
- It does not say how packages or the repository are signed, which matters for us.
- [31:01] A listener asked whether publishing can be held back for all targets when the build fails for one chip type or one release. The speaker did not answer that part, so the talk leaves it open.
- A follow-up talk the same day, by a colleague, is said to cover maintaining a whole distribution with OBS and Git. It may hold more detail than this one.
- (our note) Which Debian-native tool we use for our own apt repository (reprepro or aptly), and whether it gives us a clean test-to-production promotion step, is ours to decide.

## One line from the talk

"You just upload and they build on the server."
