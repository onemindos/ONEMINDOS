<!-- SPDX-License-Identifier: Apache-2.0 -->
# Using Debian Containers for Cross-Development

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Q7RBjS9zkyU |
| Event and speaker | DebConf19 (2019), per the archive link; Matheus Castello, embedded software engineer at Toradex (stated in the talk) |
| Length | 44 |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a clear beginner tour of cross-compiling for ARM; nothing new for a team already building arm64 images |

## The answer first
The talk walks through four ways to build software on an Intel laptop for an ARM board:
a Debian cross compiler, multiarch libraries, a chroot run through QEMU, and multi-stage Docker builds using Debian ARM base images.
For OneMind it is useful background for Zeus on how our arm64 builds can work at all.
The most useful thing to keep is the warning at the end: a container that touches hardware through a privileged mode and a shared /dev is not isolated, and it can crash the whole box.

## What the talk says
- [02:05] A hello-world built on a laptop will not run on an ARMv7 board: the binary holds x86 instructions. The `file` command shows which architecture a binary is for.
- [04:55] Fix one: install a Debian cross toolchain (a compiler that runs on x86 but produces ARM code), such as the armhf GCC and binutils packages. The rebuilt hello-world runs on the board.
- [06:42] A program that uses a library (here libgpiod, a library for controlling GPIO pins, the board's general-purpose pins) fails to link. The -dev package he installed was the x86 version.
- [08:38] Fix two: dpkg --add-architecture armhf (Debian multiarch, installing packages for another CPU side by side). Then apt can install the armhf version of libgpiod-dev, and linking works.
- [10:11] The program then fails on the board because the library is missing there. Copying .so files by hand leads to "dependency hell" in bigger projects.
- [11:08] Option: the Yocto Project, which builds a custom Linux distribution from recipes with vendor board layers. Its strength is an image tuned to the hardware; its weakness is a steep learning curve.
- [12:17] Option: a chroot (a separate root folder you switch into) holding an ARM Debian root filesystem. It runs on x86 through qemu-user-static, which translates ARM instructions one program at a time. Inside you can use apt normally, then point GCC's --sysroot at it. Raspberry Pi users often do this with the SD card.
- [14:51] The chroot's weakness is that it is hard to share and repeat without your own scripts.
- [15:32] Option: Docker containers, which are easy to share and repeat. He explains containers versus virtual machines: containers share the host kernel and are processes isolated with cgroups (kernel resource groups). If one crashes the kernel, all of them go down.
- [20:10] Demo: a multi-stage Dockerfile. A build stage on a Debian buster-slim ARMv7 image with the toolchain compiles the program; a slim deploy stage copies only the binary.
- [27:10] On the Intel laptop, the ARM build steps run through binfmt_misc (a kernel feature that hands foreign binaries to qemu-user-static automatically). [32:19] Asked how system calls from translated programs reach the host kernel, the speaker says he does not know the technical details.
- [25:58] Docker builds in layers, so a deploy only needs to download the layers that changed. [28:06] The image is pushed to Docker Hub, pulled on the board and run. [29:34] He points out that the multi-stage build matters because the full build image is large for an embedded device.
- [21:32] He keeps one generic Debian ARMv7 toolchain image with all the build packages and reuses it as the base for every project.
- [36:19] The GPIO blink demo only works when the container runs with --privileged and the host /dev mounted in. He warns that hardware access goes through the shared kernel, so one container can crash all the others.
- [39:49] Downside (his own estimate at [41:15]): the device stores both its own root filesystem and each container's root filesystem. Asked about overhead, he estimates roughly 200 to 600 MB for the Docker setup on the board, without exact figures.
- [40:13] He says he uses the same method for Qt, GStreamer, Wayland, GTK and .NET Core apps.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build arm64 .debs with Debian's native cross toolchain plus dpkg multiarch (sbuild --host=arm64 or dpkg-buildpackage -a arm64), not hand-copied libraries | Take | Our .deb packages, arm64 boards | It is Debian's native way, which fits our house rule (our note) |
| Keep qemu-user-static plus binfmt-support for arm64 image assembly and quick checks, but do real arm64 tests on native runners or boards | Adapt | Image build, CI | Emulation is slow and can hide bugs; we have no automated real-board tests yet (our note) |
| Never let Market apps run privileged or with the host /dev mounted by default; route hardware access through the capability gateway or specific device plugins | Take | k3s Market, capability gateway | The talk shows a hardware container can crash the shared kernel (our note) |
| Use multi-stage builds on Debian slim bases for our own app images | Take | Market images | Smaller images matter on field boxes, and fewer packages mean fewer CVEs for Trivy (our note) |
| Use Yocto | Not for us | Image build | We chose Debian with pinned snapshots; Yocto's learning curve is what the talk warns about |
| Use Docker Hub as the image source for boxes | Not for us | Market, offline packs | Our boxes need signed, offline-capable images, not a public registry pull (our note) |

## Debian packages, tools and commands named
- binutils-arm-linux-gnueabihf and the matching GCC cross compiler — cross toolchain for 32-bit ARM hard-float — installed from Debian, per the demo (exact package names partly misheard)
- dpkg --add-architecture — enables Debian multiarch — Debian
- libgpiod / libgpiod-dev — GPIO control library and its headers — installed with apt in the demo
- qemu-user-static — runs foreign-architecture programs in user mode — used inside the chroot and Docker builds
- binfmt_misc (shown as a service) — kernel hook that hands foreign binaries to QEMU — the talk does not name the Debian package
- chroot — switch into another root filesystem — standard tool
- gcc --sysroot — compile against a separate root filesystem — standard GCC option
- Debian buster-slim ARMv7 base image — small Debian container image — Debian image on Docker Hub
- Docker, Dockerfile, Docker Hub — container runtime, build recipe and registry — the talk does not say Docker comes from Debian
- Yocto Project — custom embedded distribution builder — not Debian
- file — shows a binary's architecture — standard tool

## Open questions and things to verify
- The exact cross-toolchain package names are garbled in the transcript ("tb-notchels", "b-notchers") and are read as binutils/gcc for arm-linux-gnueabihf (UNCERTAIN).
- The 200 to 600 MB overhead was the speaker's rough estimate, not a measurement.
- The talk uses buster (Debian 10) and Docker; on trixie, check which cross toolchain packages and qemu/binfmt packages are current (our note). qemu-user-static's packaging has changed in recent Debian releases; verify it for trixie (our note).
- The talk does not cover containerd/k3s, rootless containers or device plugins, which are what we actually use (our note).
- How does our current arm64 image build run: native runners, cross toolchain, or QEMU emulation? Check before changing anything (our note).
- What device access do Market apps need (GPIO, serial, USB radios), and how do we grant it without privileged mode? (our note)
- How much storage does k3s plus containerd use on our smallest leaf box, compared with the 200 to 600 MB estimate here? (our note)
- The speaker could not explain how system calls pass through qemu-user; that part of the talk should not be relied on.

## One line from the talk
"If you crash the kernel, you crash all the others containers too."
