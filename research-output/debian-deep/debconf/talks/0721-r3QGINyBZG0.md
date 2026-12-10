<!-- SPDX-License-Identifier: Apache-2.0 -->
# Where is Salsa CI right now?

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=r3QGINyBZG0 |
| Event and speaker | The speakers do not name the event directly (they mention "last DebConf"); the archive address in the transcript header points to DebConf20. Speakers: Iñaki Malerba and Joaquín (surname not stated), members of the Salsa CI team. |
| Length | 29 minutes |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — we do not use Debian's GitLab, but the pipeline is a ready checklist of the quality tools every Debian package should pass, and we can run the same tools in our own CI |

## The answer first

Salsa is Debian's own GitLab server. Salsa CI is a shared recipe that builds a Debian package and runs the standard Debian quality tools on every push, in about eight minutes for a simple package.

The most useful thing for OneMind: the list of checks. Build, source-only build, autopkgtest, lintian, piuparts, reprotest and blhc are the baseline a Debian package is expected to pass. We build on GitHub Actions, so we cannot use the recipe as is, but we can run the same tools on our own .deb packages.

## What the talk says

- [00:20] Continuous integration (CI) means building and testing every change as early as possible. Each push to the Git repository triggers scripts and gives quick feedback.
- [01:35] Goals: find problems before a package is released to the archive, not afterwards from Debian's test service; and build and test in the same clean environment for every contributor.
- [02:25] Side benefits: no repeated manual steps, no tests skipped because "it will not fail anyway", an easier start for new contributors who can read how the package is built, and reviewers can focus on the change itself. Forks run the same pipeline, so contributors need no local test setup.
- [04:00] GitLab CI is configured by a YAML file in the repository, so the pipeline definition is version-controlled per branch. The Salsa CI team maintains one shared recipe for Debian packages, run on Salsa's shared machines.
- [04:50] The default pipeline has two stages. Build stage: the binary package and a source-only build. Test stage: autopkgtest (tests the installed package), blhc (checks the build log for missing hardening flags), lintian (checks the package against Debian's rules), piuparts (tests install, upgrade and removal), reprotest (builds twice and compares, to check reproducibility), and a build of only the architecture-independent or architecture-dependent parts.
- [05:40] Optional jobs, off by default: aptly publishes the built packages as a small test repository so a dependent package can be tested; an RC-bugs check looks for open release-critical bugs; a missing Breaks/Replaces check looks for file conflicts with other packages that are not declared.
- [06:35] Every job can be tuned, switched off, or allowed to fail without failing the whole pipeline, for example when a package is known not to be reproducible yet.
- [07:25] Adoption grew slowly, then faster after talks and list mail. At the time, close to 4,100 projects used it. About 20 percent of projects on Salsa use some CI, and over 70 percent of those use this recipe.
- [08:35] A warning: enabling it on more than a thousand projects at once overloaded the servers. When rolling out in bulk, skip the pipeline for that commit: at about 11:00 they give the two ways, a "ci skip" push option or the same words in the commit message.
- [09:45] Setup: the YAML file cannot sit in the repository root because that belongs to upstream. So the project's CI configuration path is set to a file under `debian/`, which includes the team's recipe and can set variables to customise it.
- [11:25] A team tool (name heard as "Tuco" or "Duco", UNCERTAIN) automates this setting, one project at a time.
- [11:45] Demo: set the path, add the small include file, commit. The pipeline ran and passed in just under eight minutes. Each job keeps its logs and artifacts; lintian produces an HTML report.
- [16:50] Q&A: artifact size is capped by the server. Debug symbol packages can be turned off through a build option to save space.
- [18:10] Q&A: the recipe passes Debian build variables set on the job through to the build, so build options can be set as plain configuration.
- [18:40] Q&A: reprotest results can differ from Debian's Reproducible Builds service, because that service uses different tooling.
- [19:45] Q&A: only x86 shared runners exist. An arm64 runner was tested and works, but each project would have to attach its own.
- [23:30] Q&A: jobs run in Docker on a virtual machine started at a cloud provider for the job. Other runner types (someone has a systemd-nspawn prototype) depend on the server admins, not on this team.
- [27:35] Q&A: do not use the server as a real package repository. The aptly job is for testing only.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run lintian on every .deb we build, as a CI check | Take | Our own .deb packages, kits, CI | (our note) Cheap, fast, and catches packaging mistakes before they reach a box. Our note: a search of the image and CI folders found no lintian use yet. |
| Add piuparts-style checks: install, upgrade from the previous version, remove, purge | Adapt | Our own .deb packages, kits | (our note) Kits are installed and removed on a live box; a kit that does not remove cleanly is a support problem. |
| Run reprotest on our packages | Adapt | Reproducible image build | (our note) Our image is built from pinned snapshots to be reproducible. Our own packages must be reproducible too, or the image is not. The talk warns reprotest can disagree with Debian's own reproducibility service. |
| Run blhc on our build logs | Adapt | Native code (C/C++) packages | Checks the build log for missing hardening flags. Our note: it looks at C/C++ compiler lines, so it says little about our Go daemon; use it only where we compile native code. |
| Build a throwaway APT repository per pipeline to test dependent packages together | Adapt | CI for packages and kits | Same idea as the aptly job. Keep it for testing only; the signed release repository stays separate. |
| Let a known-bad check stay visible but non-blocking, with an owner | Adapt | CI landing rules | Mirrors their "allow to fail" option and our informational checks. Do not use it to weaken a real test (our note). |
| Keep the pipeline definition in the repository and identical for forks | Take (we already do this) | CI on GitHub Actions | Our workflows are version-controlled. |
| Add arm64 runners of our own | Watch | CI, lab | Salsa's shared runners were x86 only at the time. We need arm64 builds for Pi and Jetson; our own lab or runners must supply them (our note). |
| Move to Salsa or use the Salsa CI recipe directly | Not for us | — | (our note) We are on GitHub Actions. Revisit only if we ever submit packages to Debian itself. |

## Debian packages, tools and commands named

- Salsa — Debian's GitLab server
- Salsa CI pipeline — shared GitLab CI recipe for Debian packages, from the Salsa CI team
- GitLab CI, GitLab runners, Docker — the engine underneath
- autopkgtest — tests the installed package — Debian tool
- debci — Debian's archive-wide test service — named for comparison
- blhc — build log hardening check — Debian tool
- lintian — package policy checker — Debian tool
- piuparts — install, upgrade and removal tester — Debian tool
- reprotest — reproducibility tester — Debian tool
- aptly — APT repository manager, optional job — Debian status not stated
- RC-bugs check, missing Breaks/Replaces check — optional scripts in the recipe
- "Tuco"/"Duco" — team tool to configure projects in bulk (name UNCERTAIN)
- build option to skip debug symbol packages (heard as "no DDEBS", UNCERTAIN)
- Stylus — browser extension, mentioned only for a dark theme

## Open questions and things to verify

- The talk is from 2020 (DebConf20). The job list, the runner types and arm64 support on Salsa have likely changed (our note).
- The exact file name and include line are shown on screen, not read out clearly; take them from the project's README, not from this summary.
- The name of the bulk-configuration tool and the exact build option for debug symbols were not heard clearly (UNCERTAIN).
- Our note: all of these tools expect a normal Debian source package with a `debian/` folder. Check how our packages are built before planning the work; this is the same precondition as for autopkgtest.
- Our note: piuparts and reprotest are slow on big packages. Run them per package on change, not on every image build.

## One line from the talk

"So be nice to the system."
