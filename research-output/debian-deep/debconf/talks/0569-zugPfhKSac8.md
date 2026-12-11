<!-- SPDX-License-Identifier: Apache-2.0 -->
# Portable and repeatable Linux kernel builds with TuxMake

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=zugPfhKSac8 |
| Event and speaker | MiniDebConf India 2021 (named in the archive link of the header). Two speakers from Linaro: Vishal Bhoj and Senthil Kumaran (spelling from the transcript, UNCERTAIN) |
| Length | 39 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — lowered from 3: the talk says it is for kernels only, not whole systems, and Debian's own linux source package already builds our kernels; the useful part is the recipe for bit-for-bit kernels and the build record |

## The answer first
TuxMake is a command line tool that builds the Linux kernel inside a pinned container, for any mix of CPU type, compiler and settings. It prints one command that anyone can run to get the same build. OneMind builds several kernels (x86, arm64, real-time), so this is a useful way to make them repeatable.

## What the talk says
- [02:00] TuxMake is an open source (MIT licence) project from Linaro, started in May 2020. It is a Python command line and library. It builds only the kernel, not whole systems. It was started by a long-time Debian developer (name garbled, UNCERTAIN).
- [03:40] Problem: building for many CPU types and compilers is messy. Every kernel developer keeps private scripts. TuxMake gives one common interface.
- [05:20] It ships ready container images (Docker or Podman) with each compiler and cross-compiler inside. A "cross-compiler" builds code for a different CPU than the one you are on. This avoids installing many toolchains by hand.
- [11:30] A plain run builds the host kernel with the host compiler, in steps: config, kernel image, vmlinux, modules, device trees, debug kernel. Each step reports pass, fail or skip.
- [12:00] Every build prints a "reproducer" command to share. At [16:00] it also writes a metadata file with exact compiler version, host OS, tool versions, git commit, errors and timings. That file is a handy build record.
- [21:50] Cross-build for arm64 works with host cross-tools or with a compiler inside a container (clang 11 shown). Reusing a build directory gives incremental builds. Config fragments can be fetched from a web address [25:45].
- [26:45] Bit-for-bit identical kernels are possible if you fix the build timestamp, user and host variables. The demo built the same image once with Docker and once with Podman and got the same checksum.
- [28:30] The container images are built on standard Debian images and use official Debian packages, except nightly compilers taken from upstream.
- [09:22] Debian and RPM packaging scripts exist but were not yet published. In the Q&A [34:35] the Debian maintainer was still deciding where to host the packaging and whether it should go into testing.
- [30:30] There is a Python interface, useful to put kernel builds into a Python CI system. [33:00] Linaro also sells a service on top of it that builds in parallel and boots the kernels on QEMU.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build our kernels in pinned containers with the timestamp, user and host variables fixed, and compare checksums across two runtimes | Adapt | Kernel build, real-time kernel variant, reproducible image | Proves the kernel is reproducible, like the talk's Docker vs Podman test (applying it to our kernels is our note) |
| Keep the per-build metadata file (compiler, tools, commit) next to each image | Adapt | SBOM, CVE gate | A ready record of what built the kernel (our note on SBOM use) |
| Try TuxMake for arm64 cross-builds (Pi 5, Jetson) | Watch | arm64 images | (our note) Debian's own linux source package already builds kernels; test TuxMake only if our own kernel tree needs many combinations |

## Debian packages, tools and commands named
- tuxmake (pip package; Debian packaging in progress at the time), tuxsuite (Linaro's paid service)
- gcc, clang, make, qemu
- docker, podman, git, python3
- KBUILD_BUILD_TIMESTAMP, KBUILD_BUILD_USER, KBUILD_BUILD_HOST (reproducibility variables)
- defconfig, bzImage, vmlinux, device tree blobs (DTBs)

## One line from the talk
"provides a common layer of abstraction"
