<!-- SPDX-License-Identifier: Apache-2.0 -->
# The new APT solver

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=kJz5SWfBNu4 |
| Event and speaker | DebConf24 (from the archive link in the transcript header). Speaker introduced as Julian Andres Klode (heard as "Julien-Andrés Claude"), the developer of the new solver. |
| Length | 38 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — explains how the tool that picks our image's packages makes its choices, and that this is changing around Debian 13; matters for reproducible builds |

## The answer first

APT is the Debian tool that decides which packages to install, upgrade or remove. Its decision engine (the "solver") is 26 years old and sometimes removes things it should not. This talk presents a new one, "solver 3.0".

For OneMind: our image is built by asking APT for a list of packages from a pinned snapshot. Which solver runs decides the exact set we get. The most useful thing to do is state the solver choice explicitly in the image build, and run one build with the new solver to compare the package list before it becomes the default.

## What the talk says

- [00:46] The current solver dates from the first APT and grew fix by fix. It is hard to read and sometimes gives wrong answers.
- [01:05] Example from Ubuntu: three versions of apt are available. APT only considers one "candidate" version per package. Asked to downgrade apt, it removes apt-utils, then a meta package (a package that only pulls in others) and build tools that depend on it, and even upgrades unrelated libraries in the wrong direction.
- [03:02] Speed: on Intel and AMD machines, 40 to 45 percent of an install command's time goes to "building dependency tree", because APT walks every dependency in the whole archive. With the new solver that step can go away; the speaker expects about 40 percent less run time.
- [04:26] New default rule: packages you installed by hand ("manually installed") are kept. The same downgrade request is now refused with an explanation instead of removing things. Error messages are still rough.
- [05:33] New option `--no-strict-pinning`: lets APT consider every available version of a package, not just the one candidate. With it, the example downgrades apt-utils too and removes nothing. Not finished at the time: it should downgrade every binary package of the same source package together, and does not yet.
- [06:15] Other features: an `apt why` command that shows the path the solver took to pull in a package (no "why not" yet); `apt install --fix-policy` can bring a system closer to what a fresh install would have; `apt autoremove` can become stricter. Example: old versioned GCC packages pile up because one package depends on "gcc or any C compiler" and every GCC version counts as a C compiler. The new solver can keep only the strongest path.
- [09:40] History. The speaker has worked on this in spare time since about 2010. First try: turn dependencies into a SAT problem (a yes/no logic puzzle; "satisfiability") and hand it to an outside solver, PicoSat. Problems: little control over which correct answer you get, and no support for "Recommends" (soft dependencies).
- [11:28] Second try: optimisation solvers (clasp in 2012 and 2018, Z3 in 2021) with goals such as "remove as few packages as possible". Problems: clasp was not really packaged as a library and Z3 is a library of about 8 MB, runs are slow or never finish with the wrong goal order, and picks are surprising. Example: the Plasma desktop's search tool listed a MySQL backend first (the speaker is not sure it was MySQL) and SQLite second; the optimiser picked SQLite because it needed fewer packages. Debian users expect the first option to win.
- [14:50] Third idea (never built): treat dependencies as a graph and simplify it. It led to the final design.
- [16:28] The new design: put all dependencies in a queue, sorted so those with the fewest choices come first. Pick, record the "decision level", and step back ("backtrack") if a pick fails. It sits between a naive solver and a classic DPLL SAT solver (a standard textbook method).
- [21:11] Guard rails so the powerful solver stays sensible: a manually installed package must not silently switch processor architecture; it can only be removed if you ask, or if another package officially replaces it (as in the "t64" library renames); one candidate version stays the default.
- [23:07] "Structure-guided solving": the solver always tries the leftmost option in an "A or B" dependency, so behaviour is steered by reordering. Already-installed options go first; obsolete packages go last. "Obsolete" now also covers old binaries left in the archive after a newer source upload, which helps upgrades during half-finished transitions.
- [24:52] Order of work: dependencies, then manual installs, then automatic ones. Because backtracking undoes the newest decisions first, automatic packages are given up before manual ones.
- [26:57] Still to do: "conflict-driven clause learning" (remember a dead end so it is never explored twice) and "watched literals" (a speed trick). The speaker's test upgrade between two Ubuntu releases currently runs for over an hour without an answer; he hopes learning fixes it. Some modern SAT tricks are left out on purpose because they make results less predictable.
- [31:10] Rollout plan as stated: an early alpha is in APT 2.9.x, switched on with `--solver 3.0` (and automatically with `--no-strict-pinning`). Around February, for trixie, it should be production-ready as an opt-in, with the old solver still the default. Ubuntu makes it default first. Debian makes it default after trixie is released.
- [33:25] Questions. Correctness: the plan is to run the new solver in the background next to the old one and report differences. Preferences: policies are meant to be switchable. Other systems: RPM distributions mostly use libsolv; Alpine's apk has its own solver; FreeBSD's pkg uses PicoSat.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Set the solver explicitly in the image build (old or 3.0) so a later APT default change cannot silently alter the package set | Take | Image build (rootfs package install from the pinned snapshot) | (our note) The talk does not give this advice; it follows from the announced default change. Reproducible images need the same decisions every time. Verify the exact option name and default in the APT version in Debian 13. |
| Build once with `--solver 3.0` and diff the installed package list against the normal build | Take | Image build; SBOM comparison | (our note) Cheap early warning before the new solver is the default. Any difference is something to understand. |
| Mark only our top-level packages as "manual" and let everything else be "automatic" | Adapt | Image package lists; our own meta packages | The new solver protects manual packages and gives up automatic ones first, so the marks now carry real weight. |
| Order "A or B" dependencies in our own packages with the wanted option first | Take | Our `.deb` packages and kits | The talk confirms the first option is the preferred one, by design, in old and new solver. |
| Use `apt why` when asking "why is this package in the image" | Adapt | Image size and attack-surface reviews | (our note) Only if available in our APT version; otherwise existing tools such as aptitude do a similar job. |
| Try the stricter autoremove in the image build to shrink the image | Watch | Image size | Useful, but the speaker calls the current conservative behaviour the safest choice. Test before trusting. |
| Running APT on the box | Not for us | Read-only root with RAUC A/B updates | (our note) The box is updated as a whole image, so solver behaviour on a live box is not our path. |

## Debian packages, tools and commands named

- apt — Debian's package manager; version 2.9.x is said to be in the archive with the alpha solver.
- `apt --solver 3.0`, `--no-strict-pinning`, `apt why`, `apt install --fix-policy`, `apt autoremove` — options and commands shown.
- apt-utils — helper package used in the downgrade example.
- aptitude — another package manager with its own "why" command; mentioned in passing.
- sbuild, autopkgtest — build and test tools that were wrongly removed in the example.
- gcc, libtool — used in the autoremove example.
- picosat, clasp, z3 — outside solvers tried and dropped.
- minisat — the reference SAT solver whose paper the design follows.
- libsolv — openSUSE's solver, used by RPM distributions; not used here.
- apk (Alpine), pkg (FreeBSD) — other systems' package tools, for comparison.

## Open questions and things to verify

- The rollout dates are a 2024 plan. (our note) Check what Debian 13 actually shipped: which APT version, whether solver 3.0 is opt-in, a fallback, or the default.
- The endless-run upgrade case was unsolved at the time of the talk. Check whether clause learning landed.
- The run-time figures (40 to 45 percent, 15 percent) come from one benchmark slide; the speaker notes a Raspberry Pi behaved differently.
- UNCERTAIN: the Ubuntu release names in the examples ("oracular", "mantic", "noble") are heard through speech-to-text.
- A written paper on the solver was planned but not yet written.

## One line from the talk

"We actually care about how the solution looks."
