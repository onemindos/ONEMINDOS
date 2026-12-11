<!-- SPDX-License-Identifier: Apache-2.0 -->
# Empower Your Users to Manage custom Debian Repository

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=DNXLEYZV9Xk |
| Event and speaker | DebConf23 (per the archive link); speaker introduced as David Heidelberg, IT consultant contracted by Collabora on Mesa 3D CI and a Debian Developer |
| Length | 19 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a small, clever pattern: an apt repository stored in git, where one commit hash pins the exact set of packages; fits our pinned, rollback-friendly kits |

## The answer first
The Mesa graphics project needed its own apt repository of freshly built packages, but most of
its developers do not know Debian packaging. The speaker built one inside GitLab: developers
only bump a version or commit hash in a YAML file, CI builds the `.deb` files, and the
finished repository is kept in a git branch (with large-file storage). Picking an older git
hash gives the older packages back instantly. For OneMind, the idea worth copying is "one hash
names the whole repository state", which matches how we pin snapshots and want kits to roll back.

## What the talk says
- [00:38] The speaker works on Mesa 3D CI for Collabora, is a Debian Developer, runs a small GPU test farm and works with mobile Linux (Mobian, PureOS).
- [01:59] Mesa 3D is the graphics library behind Vulkan, OpenGL and OpenCL on Linux; Debian desktops get it by default.
- [02:44] Mesa's CI runs on freedesktop.org's GitLab. It builds container images (about 1 GB) that go to test devices and runners, using many Debian packages.
- [03:28] They use a snapshot of software about three days old, because developers need the latest stack, yet they cannot use Debian testing directly: an unplanned update can change results in a suite of about a million tests run in around 20 minutes, and confuse developers. Updates must happen only when someone decides and reviews them.
- [05:01] Rebuilding the images takes about an hour, because up-to-date software is compiled from source inside the container. The goal is to build that software once, outside, as packages in a repository.
- [05:58] The catch: many Mesa developers are not Debian packagers and do not want to learn. Today they just change a hash or version number; the new system must keep that workflow.
- [06:45] Requirements: reproducibility (nothing changes unless intended), maintainability (easy bumps) and performance (no one-hour waits, less wasted energy).
- [07:36] Solution: the apt repository lives in git, with packages stored via git's large-file support. GitLab serves the files at a URL, and each git hash is a different repository state, so going back means changing a hash, with no recompiling.
- [09:01] He uses vcstool (suggested at a MiniDebConf in Hamburg): a small file lists each source repository, its URL and version or hash, and the tool fetches them all. Developers edit only that.
- [09:42] For the `debian/` folder he follows the upstream project and, where Debian already packages it, copies Debian's `debian/` folder in, so a version bump tries to build with the existing packaging.
- [10:36] Layout: a few GitLab YAML files and scripts; one branch holds the definitions, another holds the built packages and standard repository layout. CI starts from a container of the target Debian release, runs one job per package per architecture in parallel, adds an automatic changelog entry with a timestamp, builds, then publishes.
- [12:41] Challenges: they have amd64 and arm64 runners but no 32-bit ARMv7 runners, and cross-compiling does not work for every package. Some non-Debian software (he names crosvm, Google's virtual machine tool) downloads dependencies during the build. Open question: track Debian's packaging on Salsa (and inherit its patches and possible breakage) or copy it once.
- [14:44] Result: not yet used for CI itself, but it already produces nightly Mesa builds for trixie. Its main use is bisecting (finding which change broke something): pick a git hash from two weeks ago and downgrade to test.
- [16:48] Next: reliable cross-builds, RISC-V machines, and passing `debian/` changes needed by new upstream versions back to Debian maintainers early.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Make every kit/offline-pack repository state addressable by one hash (git commit or content hash) recorded in signed TUF metadata | Adapt | kits, offline packs, TUF update metadata | The talk shows one hash giving an exact package set and instant rollback; matches our A/B and snapshot pinning (our note) |
| Keep "bump a version or hash in one YAML file" as the only step for adding or updating our own packages | Take | our own .deb build pipeline | Lets non-packagers (including the founder) update packages safely, as in the talk |
| Reuse Debian's own `debian/` folder when we must build a newer upstream version than trixie has | Adapt | pinned upstream software, backports | The speaker does this to cut packaging work; we should also re-sync with Salsa to pick up Debian security patches (our note) |
| Build one CI job per package per architecture (amd64, arm64) natively, not cross-compiled | Take | CI, self-hosted runners | The talk reports cross-builds fail for some packages; native arm64 runners avoid it |
| Do not store a large apt repository in git LFS for production updates; use a proper repository tool and object storage | Watch | update hosting | Fine for CI scale; for field boxes we need signed Release files and mirrors (our note; the talk does not discuss signing) |
| Use the "pick an old hash and downgrade" trick for regression hunting in our QEMU test batteries | Adapt | testing T1-T5 | Bisecting by repository hash is cheap when every state is kept |

## Debian packages, tools and commands named
- Mesa 3D — graphics library; in Debian (installed with desktops, per the talk).
- GitLab CI — CI system used on freedesktop.org; not a Debian package matter.
- git large file storage (git-lfs) — stores the binary packages; Debian packaging status not stated.
- vcstool (heard as "VCS tool") — fetches many repositories from one list file; Debian status not stated.
- Salsa — Debian's GitLab, source of `debian/` folders.
- crosvm (heard as "CrossVM") — Google's virtual machine monitor; not packaged in Debian per the talk.
- Mobian, PureOS — Debian-based mobile/desktop systems the speaker works with.
- Ubuntu "Oibaf" PPA (heard as "OIbav") — third-party Mesa nightly repository for Ubuntu, mentioned as a comparison.
- The tool that creates the standard repository layout is not named in the talk.

## Open questions and things to verify
- Which tool generates the repository metadata, and whether the repository is GPG-signed; the talk does not say (our note: unsigned repos would be unacceptable for us).
- The name of the person whose GitHub CI project inspired this is heard as "Joshan" — UNCERTAIN.
- Whether this repository later became part of Mesa's CI; at the time the original goal was "not still achieved".
- How git LFS performs as the repository grows; not discussed.
- Cross-building status for Debian packages may have improved since 2023 (our note).

## One line from the talk
"We need to update only when we want to update."
