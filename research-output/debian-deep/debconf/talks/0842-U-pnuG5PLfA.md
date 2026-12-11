<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian, enabling the developer use case on Chrome OS

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=U-pnuG5PLfA |
| Event and speaker | Speaker introduced as Guido Trotter, a Google engineer and long-time Debian developer. The talk is from 2019 (the speaker says so in the Q&A and Buster had just been released). Event name not stated in the talk. |
| Length | 27 min |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a good picture of "Debian in a sandbox inside a small VM", but it targets desktops, not boxes |

## The answer first
Chrome OS runs a full Debian inside a container, inside a small virtual machine, so that a hacked Debian cannot reach the host. It gives OneMind little to build, but it is a clean example of layered sandboxing and of letting the host manage a guest through a small agent.

## What the talk says
- [01:05] Chrome OS is a Linux system that mostly runs the Chrome browser. It is easy to buy in a shop, and a "Linux (beta)" switch [02:20] installs a full Debian, so developers can use it.
- [03:04] GUI apps installed in Debian (anything with a .desktop file) show up in the Chrome OS app menu. Folders from the cloud drive or local disk can be shared into Debian.
- [04:50] Network ports opened in Debian are forwarded to localhost on the host, so web developers can test in the browser. The speaker says not to use it as a real server.
- [06:09] Already working: USB pass-through (only some devices), audio, FUSE (user-space filesystems). Still in progress: GPU, full USB, full port forwarding, a one-click upgrade to Buster.
- [06:36] Company-managed fleets get policies: allow Linux or not, per user, and for guest users.
- [08:50] The layers: Chrome OS host, a KVM virtual machine run by "crosvm" (a Rust replacement for QEMU), a small guest called Termina, then an unprivileged LXD container with Debian. The goal is that a compromise in Debian cannot touch Chrome or the host.
- [10:05] crosvm starts one process per virtual device. Each is jailed with Minijail (a container with system-call filtering), so one broken driver exposes only that device. Amazon also uses it; shared code lives in the rust-vmm project.
- [13:28] Termina is a stripped, read-only system running kernel 4.19. A host service (called concierge) starts and stops VMs; Debian runs two extras: a Wayland compositor that sends windows to the host, and a guest agent ("Garcon") that installs .deb files and drives upgrades, like cloud-init in the cloud.
- [13:36] Termina's root is fully read-only and nobody gets root there (only an unprivileged user that controls LXD). A separate read-write disk file holds the Debian container's filesystem, and the user can delete it and start fresh [06:00].
- [12:45] The host manages the lifecycle of both the VMs and the containers inside them; several containers can run side by side, and a second container can be renamed to take the place of the default one [23:27].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Copy the idea of a small guest agent that the host calls for installs and upgrades | Watch | Capability gateway, Market app install | Same shape as the host driving a guest agent in the talk; (our note) similar to our gateway talking to a box service, but we use k3s, not LXD |
| Per-device jailing with syscall filters for risky helpers (our note: systemd unit sandboxing and seccomp do this natively in Debian) | Adapt | Go daemon, AI model runners | Talk's point: one broken driver exposes only its own device; (our note) same benefit for our helpers |
| crosvm / rust-vmm as a VM layer for untrusted kits | Watch | Market kits | (our note) Likely heavy for old PCs. The speaker invites people to package it for Debian, so it was not packaged then |
| Chrome OS specific features (shared folders, menu integration) | Not for us | Desktop, kiosk | (our note) Different product |

## Debian packages, tools and commands named
- Debian 9 Stretch and 10 Buster (the guest was Stretch by default, Buster being offered)
- LXD (lxc list, launch, exec, image copy) with images from linuxcontainers.org
- crosvm, Minijail, rust-vmm, KVM, QEMU (as the thing replaced)
- cloud-init (as a comparison), Wayland, FUSE, 9P file sharing, gRPC
- openssh-server (used in the demo), apt, dpkg (.deb install)

## One line from the talk
Not used: the transcript is machine-made and no clean short quote was kept.
