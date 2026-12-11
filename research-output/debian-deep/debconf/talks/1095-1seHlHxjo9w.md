<!-- SPDX-License-Identifier: Apache-2.0 -->
# Rebuilding package build dependencies

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=1seHlHxjo9w |
| Event and speaker | DebConf17 (from the archive link); speaker not stated in the talk |
| Length | 13 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a small personal tool, but the idea of testing what depends on a changed package is useful |

## The answer first
A Debian contributor wrote an Ansible playbook that builds a package in a fresh VM, installs the result, then rebuilds every package that needs it to build. This shows whether an update breaks others. It gives OneMind an idea more than a tool: check dependants before shipping a changed package.

## What the talk says
- [00:13] The author wanted to rebuild all "reverse build dependencies" (packages that need your package to build) of one of their own packages. Doing it by hand would take too long.
- [01:03] They chose a fresh VM reached over SSH, not Docker. Debian's own tools were preferred, with Ansible (an automation tool) as the glue.
- [02:28] The VM image is made with vmdebootstrap (heard as "VMD bootstrap", UNCERTAIN; a tool that builds a bootable Debian disk image) and started with plain QEMU/KVM. Ansible then connects to it over SSH.
- [03:39] A small inventory file sets the architecture, the package to rebuild, and a list of packages to skip when they already fail for other reasons.
- [05:20] The playbook checks out the package source, builds it, installs the binaries, then uses build-rdeps (heard as "buildRDepst", UNCERTAIN) to find all reverse build dependencies and builds each one.
- [07:46] The playbook is idempotent: run it again and it skips what is built and only does the missing parts.
- [08:20] For each package it installs the build dependencies, builds, then removes them again (autoremove), so every build starts from a clean state.
- [11:06] In Q&A: an audience member suggested VM or file-system snapshots to speed up the repeated resets; the author had not tried it.
- [11:47] Because the image is built fresh from the archive, it once came out unusable (for example the network did not come up) after a bad upload of an essential package, fixed a few hours later. The author counted this as a benefit of not using a prebuilt Docker image.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Before we ship a changed own .deb or a library bump, rebuild its reverse build dependencies in a clean VM and note what breaks | Adapt | Our own .deb packages, CI | Catches silent breakage. Our note: sbuild or autopkgtest in CI is more standard than Ansible |
| Build from a fresh, pinned snapshot, not "latest", so a broken upload does not stop us | Take | Image build from snapshot.debian.org | The talk shows the pain of a fresh archive having a bad day; our pinning avoids it (our note) |

## Debian packages, tools and commands named
- vmdebootstrap (heard as "VMD bootstrap", UNCERTAIN)
- QEMU/KVM
- Ansible (inventory, playbook)
- build-rdeps (from devscripts, our note)
- apt (build-dep, autoremove)

## One line from the talk
None worth quoting; the closest line is garbled by the speech-to-text.
