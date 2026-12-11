<!-- SPDX-License-Identifier: Apache-2.0 -->
# An introduction to LXD system containers

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=HDJeyHmG5TE |
| Event and speaker | DebConf17 (from the archive link in the transcript header); speaker is the upstream project leader of LXD at Canonical, name heard as "Stefan Krabber" (probably Stéphane Graber, UNCERTAIN) |
| Length | 53 min |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good background on safe system containers and device passthrough, but LXD was not in Debian then and we run k3s |

## The answer first
LXD runs whole Linux systems in containers with a clean command line and a network API, and runs containers as unprivileged by default. It shows what a safe container looks like. It does not change what we build: our apps go through k3s, and in 2017 LXD reached Debian only as a snap.

## What the talk says
- [00:25] LXD is a runtime for system containers: a full distro, unmodified, behaving like a light virtual machine. Application containers like Docker run one process and are usually stateless.
- [01:44] Secure by default: user namespaces on, so root inside the container is a nobody outside. Later recap [39:34]: also cgroups, seccomp (system-call filter) and AppArmor; a default container can mostly only hurt the host by using up resources, and an option gives each container its own UID range.
- [03:12] Everything goes through one REST API, local or remote. Over HTTPS it needs a client certificate; locally it uses a Unix socket [23:40]. Tools can run commands and read or write files in a container with no agent inside it [18:28, 24:42].
- [05:09] Containers idle for almost nothing, so you fit thousands where you would fit about a hundred VMs. They cannot run a different kernel or kernel modules.
- [09:12] Images, profiles (shared settings applied to many containers), snapshots, networks, and storage pools (directory, LVM, btrfs, ZFS; Ceph being added). New containers are quick copy-on-write clones.
- [18:56] Live limits on CPU, memory and network speed, changed without a restart. Config changes are saved and apply at once, except a few (such as seccomp policy or making a container privileged) that need a restart [49:15].
- [21:21] Device passthrough: a network card, a GPU (by index, PCI address or vendor ID), a USB device, or /dev/kvm can be given to one container. Copy and move containers between hosts; live migration works only if the workload suits CRIU.
- [33:11] Debian status in 2017: only a snap package; dependencies were in the archive but missed stretch. He urges Debian to take the long-term-support branch (2-year releases, 5 years of fixes [14:12]), not the monthly one.
- [48:21] Debian images are made by a central Jenkins job that runs the LXC Debian template and packs the result; each image has a fingerprint (hash) so everyone gets identical bits [38:56]. Images are cached and refreshed every 6 hours, and unused ones expire after 10 days [35:44].
- [43:10] Caveat: anything needing a DKMS-type kernel module must be installed on the host, with device nodes passed in; a container cannot load its own module. User namespaces need kernel support (a custom kernel on Arch) [33:42].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Copy the unprivileged-by-default plus syscall filter plus AppArmor stance for apps | Adapt | k3s Market apps, capability gateway | (our note) Same layered protection for third-party kits |
| Use per-container limits so one app cannot starve the box | Adapt | k3s resource limits, hub/worker roles | Talk: limits and profiles apply to many containers at once; (our note) k3s has equivalents |
| Pass only named devices (GPU, USB) into one workload | Watch | Local AI models, kiosk | (our note) Needed for llama.cpp on GPU boxes later |
| Adopt LXD itself | Not for us | Whole stack | (our note) Duplicates k3s; we have no need |

## Debian packages, tools and commands named
- lxd, lxc, liblxc, snapd
- criu (live migration)
- apparmor, seccomp, cgroups, user namespaces
- btrfs, zfs, lvm, ceph (storage back ends)
- libvirt (compared; its LXC driver)
- qemu, /dev/kvm
- nvidia-smi, libusb

## One line from the talk
"Containers, when they are idle, they really don't use any kind of resources."
