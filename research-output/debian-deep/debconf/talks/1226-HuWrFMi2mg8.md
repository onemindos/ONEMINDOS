<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian dependency resolution in polynomial time

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=HuWrFMi2mg8 |
| Event and speaker | DebConf15 (from the archive link in the transcript header); the speaker introduces himself as Niels (no surname stated) |
| Length | 47 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good background on why a single-suite, single-architecture package set is easy to resolve; no tool or action we must adopt |

## The answer first
The talk argues that "dependency resolution is a hard problem" is mostly a myth in practice. When you use one suite (one release) and one CPU architecture, the problem collapses into something simple. This supports how OneMind already builds: one pinned Debian snapshot, one release, one architecture per image. It gives us reassurance, not new work.

## What the talk says
- [00:26] The speaker says his work is unfinished: notes and findings, no finished tool. He wants to show that resolving which packages to install can be done fast and predictably.
- [02:07] Installing has two parts: choosing which packages are needed (the hard part) and putting them in the right unpack and configure order (a graph sort, known to be fast). Packages with no post-install script break most ordering cycles.
- [05:06] Tools that solve the hard part include apt, aptitude, the Britney testing-migration tool and the Dose tools. dpkg only checks a given answer, which is fast.
- [06:12] Three things make it hard in theory: version constraints, "either-or" alternatives, and virtual packages (a name several packages can provide). Negative rules (conflicts, breaks) add more difficulty.
- [08:45] In practice it is easy: conflicts and version limits are mostly upper bounds, the number of alternatives per rule is small, and packages from one source usually move together. Known trouble spots are mail servers, spell-check dictionaries and multi-arch.
- [14:01] With one suite and one architecture, most rules have only one possible package, so there is no guessing. Examples given: a pure unstable build chroot, a pure release install, and Britney.
- [18:47] For a stable-to-stable upgrade, removing the old release from the sources shrinks the problem to "about 40%" of the worst case by the speaker's own figure (his example numbers, 2,000 installed plus 35,000 new versus 65,000 with both releases kept, do not obviously give 40 percent; UNCERTAIN), and each upgraded package shrinks it further. A simple method is to upgrade groups of packages from the same source, working from the core outward (libc was upgradable this way; Perl, Python and dpkg itself were not).
- [19:19] In a stable-to-stable upgrade, packages with no version in the new release are removed. A questioner at [41:33] asked whether that is wise; the speaker said it is only a simplification to define the problem. Some upgrades also need new packages installed (the speaker names a new init system for that release pair at [31:13]).
- [31:51] To shrink installs: find packages that are the same except for name and version (dictionaries) and treat them as one; and treat a newer package with no extra needs as always better than the old one.
- [37:21] A questioner pointed to the Coinst tool, which groups packages that behave the same for co-installability; the speaker had read about it. At [43:23] another questioner said SAT-type external solvers in APT handle hard cases well in practice, and that pre-computing solutions is hard because hardly two machines have the same packages installed.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep each image to one pinned snapshot, one release, one architecture | Take | Image build from snapshot.debian.org | This is the easy case the talk describes; mixing suites or backports brings the hard case back. |
| Avoid adding extra suites to the box for Market apps | Take | Market kits, our own .deb packages | Our add-on packages should be built against the same release so installs stay predictable. (our note) |
| Use Debian tools to check that our own .deb files are co-installable | Watch | CI, SBOM and package checks | Dose-style tools could check this; not urgent. (our note) |
| Package solver research itself | Not for us | none | Image updates replace the whole root with RAUC, so no in-place upgrade solving happens on the box. (our note) |

## Debian packages, tools and commands named
- apt, aptitude, cupt
- dpkg (and `dpkg -l` to count installed packages)
- Britney (testing migration tool)
- Dose / Edos tools (Edos is the speaker's half-remembered older name); Coinst (UNCERTAIN spelling)
- lintian, debconf, aspell and ispell dictionary packages
- Multi-Arch, Breaks, Replaces, Conflicts fields
- SAT solvers as external solvers for apt

## One line from the talk
The speaker's stated aim is to debunk the myth that dependency resolution is a very hard problem.
