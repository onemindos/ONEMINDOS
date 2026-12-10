<!-- SPDX-License-Identifier: Apache-2.0 -->
# Create YOUR custom Debian image with recipes

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=zQYIpaSi0oI |
| Event and speaker | The speaker gives his name (heard as "François Dugas"; spelling UNCERTAIN) and says he is a software engineer in an Internet of Things group; the company name is garbled in the transcript (UNCERTAIN). His demo prints a "debconf21" greeting, and the archive link in the transcript header names DebConf21 (2021). |
| Length | 19 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a short tool demo for a builder we do not use; its main idea (build only what you change, take the rest from Debian) is one we already follow |

## The answer first

The talk shows Isar, a tool that builds a customised Debian image from "recipes" (small text files that say where a piece of software comes from and how to build it). The team came from the Yocto world, where everything is compiled from source, and moved to Debian so that they only build their own additions.

OneMind already works this way with its own build pipeline, so there is no reason to adopt Isar. The one habit worth copying: the Debian packaging for each of our own components should live next to that component's source code and be owned by whoever writes the component, so the image build is only a thin wrapper around ready packages.

## What the talk says

- [00:17] Setting: devices for industry, cars, shops and health care need reference software platforms with special features, such as real-time behaviour, time-sensitive networking (network traffic with guaranteed timing), security and remote management. That means a custom kernel, changed system software, own code and third-party software.
- [01:16] Their old way was the Yocto Project. Yocto is not a Linux distribution; it builds a custom one for you from source. Total freedom, at the price of complexity.
- [01:43] The new idea: customise an existing general-purpose distribution. Most of what runs on their systems is ordinary free software already packaged; their own changes are a small part. So there is no need to rebuild everything.
- [02:13] Their goals: stable, mature software; users should not have to learn a new system; clear licences for redistribution; reuse of work across products; and users should be able to add known software from a large catalogue without rebuilding the image. He concludes Debian is the natural choice.
- [03:38] How Yocto builds: recipes describe how to fetch, configure and build each package; the packages are then combined into a root filesystem image (the complete set of system files). The engine that orders and runs these tasks is BitBake.
- [04:37] Isar is a set of scripts that uses BitBake to build Debian packages and Debian-based images from recipes. It uses the standard Debian tools for packaging and for creating the base system. Packages that are fine as Debian ships them are simply downloaded, which makes the build fast. He says Isar was presented at DebConf four years earlier by its authors.
- [06:02] Demo base: clone the template, load a setup script, run one BitBake command. A minimal Debian image is ready in a few minutes and is started in a QEMU virtual machine. The whole build environment can run in a container.
- [07:09] Adding software that is not in Debian: first it needs proper Debian packaging (the `debian` directory with control, rules and changelog files). With that in place, the recipe is little more than a pointer to a git repository and a version, plus one line in the image configuration. His example is a graphics compositor based on Weston.
- [08:05] Changing a package that is in Debian: write a patch, add a step to the recipe that applies it with quilt (Debian's usual patch tool), rebuild. His example changes the greeting of the `hello` package. He notes the package's own test had to be patched too, because tests run during the build and checked the old greeting.
- [09:05] Getting a newer version than Debian's release has: he names three ways: backports, the testing release, or building from the packaging source on Salsa (Debian's code hosting) at a chosen git revision. He does the last. If another package needs that newer version to build, the recipe must declare the dependency so the builds run in the right order; his example is the ACRN hypervisor (heard as "Acorn") needing newer ACPI tools.
- [10:37] A custom kernel is described as simple: a repository address, a revision and optionally a kernel configuration file. Isar ships examples for the Civil Infrastructure Platform kernel (a kernel maintained for very long periods for industrial use) and for the mainline kernel.
- [11:11] The same recipes can produce a container image instead of a root filesystem by changing a few settings. He loads the result into Docker on the target and runs the patched program.
- [12:55] The organisational change he values most: packaging information moved out of the image recipes and into each software project, so the team that writes a component owns its packaging. The same package can then go into several products, be built without Isar, or be sent upstream together with the code, which he calls one step closer to Debian.
- [14:49] His conclusions: it works, no changes to Isar were needed, the build shrank to a fraction (fewer packages built, minutes instead of long builds, far fewer recipe lines), and the structure avoids technical debt.
- [16:46] Questions: he had not looked closely at FAI and sees it as a deployment tool that could be used after the image exists. On how much is built from source: only their own software and whatever they patch or update; everything else comes ready from Debian.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Adopt Isar and BitBake as our image builder | Not for us | Image build | We already have a working, reproducible pipeline on Debian's own tools with pinned snapshots. Isar's benefit is for teams leaving Yocto; adding BitBake would add a second system to learn. (our note) |
| Pull Debian's ready packages and build only what we add or change | Take (we already do this) | Image build (`os/rootfs`) | This is the talk's main point and is how our image is assembled. |
| Keep the `debian` packaging directory inside each of our own components, owned by the component's builders | Take | Our .deb packages (daemon, CLI, gateway), kits | The image build then only installs finished packages; the same package serves the hub, worker and leaf roles and any kit. |
| If we must change a Debian package, carry the change as a small quilt patch on Debian's source, and patch its tests too | Adapt | Any patched Debian package | Keeps the difference from Debian visible and small. Under Debian native first this should be rare, and each case needs a reason in the PR. |
| When we need a newer version than Debian 13 has, prefer backports from the pinned snapshot before building from Salsa | Adapt | Package selection | The speaker lists both routes; backports are less work to keep up and stay inside Debian's own process. (our note) |
| Note the Civil Infrastructure Platform kernel as an option for long-lived industrial boxes | Watch | Kernel, real-time variant | Only relevant if Debian's own kernel and real-time kernel packages stop meeting a need. (our note) |
| Build container base images for Market apps from the same pinned package set as the box image | Watch | Market, k3s apps | The talk shows one set of inputs giving both a system image and a container image. Could give apps the same SBOM and CVE story as the box. (our note) |

## Debian packages, tools and commands named

- Isar — scripts that build Debian packages and images from recipes using BitBake; described as free software; the talk does not say whether it is packaged in Debian.
- BitBake — the task scheduler from the Yocto Project; not stated as being in Debian.
- Yocto Project, Poky, OpenEmbedded — the build-from-source system they came from; not Debian.
- dpkg tools — Debian's standard package build tools; used by Isar.
- A Debian bootstrap tool (heard as "the Bootstrap"; debootstrap is likely, UNCERTAIN) — creates the base system.
- quilt — patch management tool used to apply the change; in Debian.
- hello — small example package in Debian.
- ACPI tools (heard as "ACPICI tools"; acpica-tools is likely, UNCERTAIN) — the package updated in the demo; described as part of Debian buster.
- ACRN hypervisor (heard as "Acorn") — software added in the demo as a new package.
- Weston — the Wayland reference compositor; the added compositor is based on it.
- QEMU — virtual machine used to run the image.
- Docker (`docker load`) — used for the container image; installed on the target with apt.
- apt, backports, testing, Salsa — Debian's package tool, its newer-version channels and its code hosting.
- Civil Infrastructure Platform (CIP) kernel — long-term industrial kernel; an Isar example.
- FAI — Fully Automatic Installation, raised by a questioner; the speaker is not familiar with it.

## Open questions and things to verify

- The talk is from 2021 and uses Debian buster. Isar has moved on since; none of the commands shown should be assumed current. (our note)
- The talk says nothing about pinned package versions, reproducible output, signed images, A/B updates or Secure Boot. Those are exactly the parts our own pipeline adds, so the comparison is incomplete. (our note)
- Where does the packaging for each of our own components live today: with the component, or in the image build? Check before acting on the main recommendation.
- Debian 13 has its own real-time kernel package; confirm it covers our real-time variant before looking at any outside kernel. (our note)
- Speaker's name, employer and two package names are unclear in the speech-to-text. UNCERTAIN.

## One line from the talk

"So why should we rebuild everything?"
