<!-- SPDX-License-Identifier: Apache-2.0 -->
# TuxMake with Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=4pAvsByjmqo |
| Event and speaker | DebConf23 (from the archive link in the transcript header); a long-time engineer at Linaro, an Arm-focused company (the name is garbled in the transcript) |
| Length | 45 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — lowered from 3: a practical recipe for reproducible kernel builds in Debian containers, but our house rule is to use Debian's own kernel packages, so it only matters if we build a custom kernel (for example for Jetson) |

## The answer first
TuxMake is a command line tool and Python library that builds a Linux kernel for any architecture and compiler with one command, usually inside a Debian-based container. It records everything needed to repeat the build. If OneMind ever builds its own kernel (for the real-time variant, Raspberry Pi 5 or Jetson), this is a ready pattern. If we only take Debian's kernel packages, it is background.

## What the talk says
- [02:18] TuxMake gives portable and repeatable Linux kernel builds across architectures, compilers, kernel configurations and make targets. It is not for building a whole distribution. It is open source (MIT licence), started by a long-time Debian Developer who works at Linaro.
- [04:10] The problem: the kernel has many architectures (x86, arm64, PowerPC, RISC-V, LoongArch and more), many compilers (GCC 8 to 13, Clang 10 to 17, Rust variants), many config styles and targets. Each kernel engineer used to keep private build scripts, with no common way to share a failing build.
- [09:11] Some combinations are not supported. The speaker's example is MIPS with GCC 11 and 13, because Debian no longer works on MIPS; he calls GCC 13 the latest in Debian 12 (UNCERTAIN: Debian 12 ships an older default GCC). So which toolchains TuxMake offers follows what Debian packages.
- [15:24] TuxMake offers one consistent command line. A runtime setting chooses where the build runs: null (your own machine), Docker or Podman (a container). Podman needs no root and no background daemon (said at 30:28).
- [16:31] A plain run builds the default config, kernel image, modules, device-tree files and headers into a cache folder. It always writes a build log and a metadata file (compiler version, tool versions, git commit, timings, errors, disk use, container hash). The first output line is a command you can paste to someone else to repeat the build. The talk used TuxMake 1.19.0 and a 6.5 release-candidate kernel.
- [35:30] Debian's part: Debian packages many cross-compilers and supports many architectures. The project builds about 260 to 270 container images from a Debian base image, by installing the compilers with apt-get in simple Dockerfiles. Images are published on Docker Hub and on an AWS public mirror, because Docker Hub rate-limits pulls. You can host them yourself; the Dockerfiles are in the source.
- [32:18] Incremental builds work by reusing the same build directory. Same container plus same command gives a similar result, but not bit-for-bit. For identical bits, you also fix three kernel variables: the build timestamp, build user and build host.
- [13:13] Install is by pip, by .deb and .rpm packages signed with the project's keys, or by a run script that needs no install.
- [37:38] There is a Python library for use in CI scripts. Related tools by the same group test kernels in QEMU (Tux Run), build Yocto or Android (Tux Bake), and a paid cloud service runs 300 to 400 thousand builds a month.
- [41:30] Asked whether Debian's own kernel could be tested this way, the reply in the transcript is that it would be very hard to integrate (the transcript does not make clear who said it); the speaker then points to Tux Run for testing kernel images in QEMU.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| For any self-built kernel (real-time variant, Pi 5, Jetson), pin the build time, user and host variables and build in a Debian container so two machines make identical bits | Adapt | Image build, reproducibility, real-time kernel variant | This is the recipe the talk gives for bit-for-bit kernel builds; applying it to our kernels is (our note) |
| Keep a metadata file next to each build (compiler, tool versions, commit, container hash) and feed it into the SBOM | Adapt | SBOM per image, CVE scan gate | TuxMake shows what useful build metadata looks like; the SBOM link is (our note) |
| Use Debian kernel packages unless we truly need a custom kernel; check Debian's real-time kernel first | Take | Hardware support, house rule | Debian native first; this tool is only for the gaps (our note) |
| Use the idea of a paste-able command that repeats a failing build in CI | Watch | CI on GitHub Actions | (our note) It helps compare a failing runner to a local build, no need to adopt the tool |

## Debian packages, tools and commands named
- tuxmake (pip, signed .deb), tuxrun, tuxbake, tuxsuite (Linaro tools)
- docker, podman, qemu, lava (test framework, UNCERTAIN spelling), make, defconfig
- gcc, clang, llvm, rust, cross-compiler toolchains installed with apt-get
- Variables: KBUILD_BUILD_TIMESTAMP, KBUILD_BUILD_USER, KBUILD_BUILD_HOST
- Docker Hub and an AWS public mirror for the images

## One line from the talk
"Portable and repeatable Linux kernel builds."
