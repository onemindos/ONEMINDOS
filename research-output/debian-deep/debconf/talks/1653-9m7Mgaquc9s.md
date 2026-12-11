<!-- SPDX-License-Identifier: Apache-2.0 -->
# Cross-distro dependency resolution: reusing solvers among distros

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=9m7Mgaquc9s |
| Event and speaker | DebConf10 (named in the archive link of the transcript header). The host introduces the speaker only as "Zach"; the talk says the work comes from the Mancoosi research project (spelled "Mancusi" in the transcript). |
| Length | 50 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good plain explanation of why installs fail and what a "solver" is; little we must build |

## The answer first
This is research on the part of apt and aptitude that decides which packages to install (the "dependency solver"). It proposes a shared file format (CUDF) so one solver can serve many tools. For OneMind it is background: it explains why a pinned image build can fail on conflicts, and it gives a useful way to capture a failing install as a test case.

## What the talk says
- [02:44] A package manager does three jobs: fetch packages safely, put them on disk (dpkg handles hard details like triggers and config files), and solve dependencies, including the path from one release to the next.
- [05:14] Today's solvers are not good enough. They are incomplete: apt-get can fail even when a valid answer exists (the speaker shows two packages that each need the older version of the other). They are also inflexible and the problem is NP-complete (hard to solve in general).
- [06:44] Admins cannot state policies such as "smallest disk use", "smallest download", or "never install from a maintainer I distrust".
- [08:55] Tools in Debian that solve dependencies differently (sbuild, pbuilder, apt-get, aptitude) can disagree, so a package may build on a laptop but not on the build network. One shared solver would make them agree.
- [11:16] CUDF (Common Upgradability Description Format) is a plain text file listing all known packages, which ones are installed, and the user request. Versions become plain integers; extra properties such as size or suite can be added freely.
- [26:23] A solver competition, run with the SAT-solving research community, had a "paranoid" track (change as little as possible) and a "trendy" track (newest software, most recommends satisfied). A proprietary solver won; the Eclipse p2 solver came second.
- [32:32] Anyone can help by wrapping apt-get or aptitude with a tool that saves a failed upgrade as an anonymous CUDF file.
- [39:00] Capturing a failed upgrade is easy for apt-get (one solving run, an outside wrapper is enough); for aptitude the tools were not yet good enough, because it solves in several rounds.
- [35:46] An audience member wanted "newest for one group of packages (for example Python), stable for the rest"; the speaker agreed this means applying the two competition policies to different package groups. A policy language for admins was planned, not built.
- [46:23] The format treats an upgrade as a jump from start state to end state. Ordering the steps (so services are not left stopped) was future work.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Save failing package selections (apt solver output, package lists) as build artefacts when the image build fails | Adapt (our note) | Image build (mmdebstrap, snapshot pins) | Makes conflicts reproducible and easy to hand to a reviewer |
| Pick the apt solver options deliberately (stay on Debian's default; use the newer apt solver only after testing) (our note) | Watch | Image build, our .deb packages | Solver behaviour decides which versions land in a pinned image |
| Do not build our own dependency solver | Not for us | Whole OS | Debian native first; the topic is a research area |

## Debian packages, tools and commands named
- apt-get, aptitude, apt-pinning, dpkg
- sbuild, pbuilder
- CUDF and the libcudf library (OCaml, with C bindings); dudf-save from the mancoosi-contest package (UNCERTAIN: spoken as "Mancusi contest")
- popularity-contest (compared to)
- other package managers named: CUDF-capable CAPT, urpmi, RPM5, Eclipse p2
- minisat+ (solver used in apt-pbo)
- Multi-Arch (discussed as not yet supported by the format)

## One line from the talk
"Reusing is what we do best in free software."
