<!-- SPDX-License-Identifier: Apache-2.0 -->
# LXC with Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=5XwOHV7DTMQ |
| Event and speaker | DebConf17 (from the archive link in the transcript header); speaker introduces himself as a Linaro engineer and Debian maintainer, name heard as "Senthil Kumaran" (UNCERTAIN spelling) |
| Length | 44 min |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a basic LXC demo with one USB-passthrough trick; we run k3s, not LXC |

## The answer first
This is a beginner tour of LXC (Linux system containers) on Debian stretch, ending with a demo that hands a USB phone to a container. It gives OneMind little: our apps run on k3s. The one reusable idea is a udev rule that gives a container a device automatically when it is plugged in.

## What the talk says
- [03:12] An LXC container is a whole operating system in an isolated space, sharing the host kernel. The speaker contrasts it with Docker, which packs one application.
- [04:48] LXC is just user-space tools on top of kernel features: namespaces (separate views of processes and network), cgroups (resource limits) and mounts.
- [05:26] Packages named for Debian stretch: lxc, liblxc, Python and Lua bindings, lxctl, vagrant-lxc (exact binding package names not stated).
- [09:54] Debian ships a bare default: no network and no AppArmor profile are set up, unlike Ubuntu. The easy fix named is the libvirt default bridge.
- [14:26] Two kinds of template. The OS template bootstraps a root filesystem on your machine with debootstrap. The "download" template fetches ready images from a public image server. Downloaded root filesystems are cached in a separate cache folder so a second container is quick.
- [16:19] Life cycle: create, start, attach, stop, destroy. There is also a frozen state (used by LXD for snapshots). Destroy cannot be undone (21:03).
- [21:09] Use case: the Linaro LAVA test farm drives Android phones with fastboot and adb. Different Android test suites need different Java versions, so each job gets a throwaway container instead of piling tools onto the production server.
- [29:56] A udev rule matching the phone's serial number runs a small script that adds the device to the container whenever it is plugged in (demo had a hiccup; it worked after a manual add). In Q&A: LXC stop is abrupt, there is no clean shutdown command, and stop then start serves as a reboot.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use udev rules to attach USB gear to a sandbox automatically | Watch | Hardware lab, future real-board tests | Pattern for a board farm with throwaway test environments |
| Run apps in system containers instead of k3s | Not for us | Market apps, k3s | (our note) We chose k3s; a second container system adds weight |
| Throwaway containers to keep test tools off the main box | Watch | CI self-hosted runners | Same idea as the Java-version problem, solved cleanly |

## Debian packages, tools and commands named
- lxc, liblxc, Python and Lua bindings (exact names not stated), lxctl, vagrant-lxc
- libvirt (default network bridge)
- debootstrap
- lxc-create, lxc-start, lxc-attach, lxc-stop, lxc-destroy, lxc-ls, lxc-device
- udev rules
- adb, fastboot
- LAVA (Linaro Automated Validation Architecture), installable with apt

## One line from the talk
"Debian provides a pristine version of things."
