<!-- SPDX-License-Identifier: Apache-2.0 -->
# Using sbuild in 2025 (extended version)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=VrJnqd0kNEA |
| Event and speaker | A DebConf talk (the speaker calls it his first DebConf; the year appears only in the title). Two sbuild maintainers present: Jochen (heard as "Johan", "Yen" and "Yoken"), who joined the maintainers in 2022, and Chris, who also works on Grml. The third maintainer, Josch, is absent. Surnames are not stated in the talk. |
| Length | 41 minutes |
| Area | build |
| Transcript source | YouTube auto-captions (errors in names and terms are possible) |
| Worth for OneMind | 4 — shows the Debian-native way to build our own .deb packages cleanly, without root and without network, the same way Debian's own build machines do |

## The answer first
`sbuild` is the tool Debian's official build machines use to build every package. In trixie it works with no setup:
one option (`--chroot-mode=unshare`) builds a package inside a fresh, minimal, throwaway system, as a normal user,
with the network switched off. For OneMind this is the ready-made answer for building our own .deb packages the way
Debian does. The single most useful step: build our .debs in CI with sbuild in unshare mode and run their tests
(autopkgtest) in the same run.

## What the talk says
- [01:45] sbuild is Debian's build manager: it creates a clean minimal system (a chroot: a folder that acts as its
  own small system), installs only the declared build dependencies, then runs `dpkg-buildpackage`. The official build
  machines (buildds) use it.
- [02:30] New in trixie: the "unshare" backend works out of the box, and since the previous year all official builds
  use it. It is also available from bookworm backports. Old schroot setups keep working; schroot remains the default
  for now.
- [03:30] Why change: the old schroot backend effectively ran builds with root rights and was poorly maintained.
  Unshare needs no root, apart from a tiny helper that maps user IDs.
- [04:00] Near-zero configuration: no chroot to prepare, no extra user or permissions. sbuild creates the chroot on
  demand with `mmdebstrap`, which also allows extra repositories and extra packages.
- [05:10] "Unshare" is the Linux kernel call that creates namespaces (private views of users, mounts, network,
  process IDs). With a private network namespace the build has only loopback, so Debian's rule that builds must not
  use the network is enforced. Bugs were filed against packages that did; they are fixed or removed in trixie.
- [06:25] Private mount and process namespaces mean nothing is left behind after a build, and process IDs are the same
  every time. That sameness exposed a bug in the GCC test suite.
- [07:40] The setup is validated by `debrebuild` and the reproduce.debian.net rebuilder, and by regular rebuilds of
  the whole archive before larger sbuild changes.
- [08:45] To switch: put the old config aside, install the current version, set unshare as the default, and make sure
  your user has sub-UID and sub-GID ranges (extra user IDs a normal user may use inside a namespace), adding them with
  `usermod` if the account is old.
- [10:20] History: Josch took over sbuild in 2015; early Python scripts by Helmut became the unshare backend in 2018;
  the build machine team began switching in April 2024; all were switched in October. Mixed backends had produced
  different results for some packages.
- [14:50] Plans after trixie: stop leaving the apt package cache inside the build; unshare on porter boxes; Salsa CI
  moving to sbuild with unshare; a general autopkgtest backend hook; removing apt from the build chroot; a second
  isolation layer with a QEMU virtual machine around the unshare container; fewer settings and more manual pages.
- [20:50] Demo: with no config, a single command fetches the "hello" source from unstable, creates the chroot, installs
  dependencies and builds. A hook option opens a shell inside the build just before it starts.
- [24:10] Disk use: the build tree lives under the temp directory. On trixie /tmp is a RAM-backed tmpfs limited to
  half of memory, so big builds can run out. Point `TMPDIR` (or the config setting) at /var/tmp or another directory.
  Every folder on that path must be enterable by all users or tests fail oddly. An audience member asks for a
  disk-backed default (probably /var/tmp; garbled, UNCERTAIN), calling the current one a trap for big packages. The
  speakers answer that tmpfs is very fast and invite a bug report.
- [27:40] A common error: sbuild needs a source package as input; if started in an unpacked tree it runs the clean
  step, which needs build dependencies on the host. Ways out: `--no-clean-source`, git-buildpackage, or `dgit sbuild`.
- [30:00] Example configs: open a shell when a build fails; run autopkgtest, lintian and piuparts after the build;
  cache the chroot tarball for some days for offline work; point apt at a local apt-cacher-ng; build for an overlay
  distribution against unstable; empty the environment; ccache. The config file is Perl.
- [34:20] Tips: the debug shell has network, the build does not; a flag re-enables network for private needs;
  `--extra-repository` and `--extra-package` add other sources or local .debs; `--arch` builds for another
  architecture under emulation, `--host` does a true cross-build (with cross compilers, and without running the
  package's tests); the `nocheck` profile skips tests for speed. The build chroot can also be opened from outside,
  through an `unshare` command, to edit files with your own editor.
- [38:55] Q&A: no need to create chroots by hand; caching the tarball avoids the speed cost; the buildds refresh
  theirs about weekly; do not reuse chroot tarballs made for other builders.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build our own .deb packages with `sbuild --chroot-mode=unshare` on the self-hosted runners | Adapt | Our .debs, CI | Debian-native, rootless, no network, clean chroot each time: the same conditions as Debian's buildds, so our packages meet Debian's bar. |
| Point sbuild at our pinned snapshot with `--extra-repository` or the mmdebstrap options | Adapt | Pinned snapshot, reproducible build | Packages are then built against exactly the versions the image ships (our note). |
| Run autopkgtest, lintian and piuparts from sbuild after each build | Take | Package tests, CI | One config line each; gives install, upgrade and removal tests for our packages before they reach an image. |
| Make our Go and Python packages build with no network (vendored modules, wheels packaged or vendored) | Adapt | Go daemon and CLI, gateway packaging | Network is off during the build by design; this also helps reproducibility and offline builds (our note). |
| Use `--host=arm64` or `--arch=arm64` to produce arm64 packages from x86 runners | Adapt | arm64 boards (Raspberry Pi 5, Jetson) | Avoids needing arm64 build hardware for every package. Per the talk, the true cross-build skips the tests, so run tests under emulation or on a board. |
| Set the build temp directory to disk, not the RAM-backed /tmp, on runners | Take | CI runners, lab VMs | Large builds otherwise fail when memory fills. The same trixie /tmp behaviour applies on our boxes (our note). |
| Run apt-cacher-ng on the lab server for builds | Watch | Hardware lab | Speeds repeated builds and allows offline work; we already pin snapshots, so the gain is speed only. |

## Debian packages, tools and commands named
- sbuild — Debian's package build manager — in Debian (trixie and bookworm backports per the talk)
- mmdebstrap — fast tool that creates a minimal Debian system — in Debian
- debootstrap — the older tool for the same job — in Debian
- schroot — the older chroot backend — in Debian, still default
- uidmap (newuidmap/newgidmap) — small helper that maps user IDs for namespaces — named as the only privileged piece
- dpkg-buildpackage, dpkg-source — the actual package build and source-package tools
- autopkgtest — runs a package's installed tests — in Debian
- lintian — package checker; piuparts — install/upgrade/remove tester — in Debian
- debrebuild — rebuilds a package from its recorded build environment
- git-buildpackage (gbp), dgit — git-based packaging tools
- apt-cacher-ng — local caching proxy for apt
- ccache — compiler cache; eatmydata — speeds builds by skipping disk sync
- usermod, /etc/subuid, /etc/subgid — setting up sub-ID ranges
- QEMU (user-mode emulation and virtual machines), Salsa CI, pbuilder — mentioned in passing
- unschroot — a planned schroot-compatible tool built on unshare (work by Helmut)

## Open questions and things to verify
- Speaker surnames and several option names were garbled in the captions; check exact spellings in `man sbuild`
  (for example the flag that re-enables network, and the config keys for hooks and tarball caching) (UNCERTAIN).
- Whether unshare has become the default backend, and whether /var/tmp became the default build location, since the
  talk.
- Whether apt and the apt cache have been removed from the build chroot yet; packages that quietly relied on them
  would then fail.
- Whether unshare builds work inside our CI containers and VMs: nested user namespaces are sometimes blocked by the
  container runtime (our note).
- How our .debs are built today and how far that is from a proper Debian source package (our note: check before
  estimating the work).

## One line from the talk
"We want you to use unshare."
