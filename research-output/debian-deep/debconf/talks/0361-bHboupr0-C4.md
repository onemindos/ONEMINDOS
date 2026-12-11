<!-- SPDX-License-Identifier: Apache-2.0 -->
# debvm – Ephemeral Virtual Debian Machines

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=bHboupr0-C4 |
| Event and speaker | Debian Reunion Hamburg 2023 (from the archive link); speaker introduced as Helmut, a freelancer (repeat of a Chemnitzer Linux-Tage talk) |
| Length | 22 |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — debvm is a Debian-native, rootless way to spin up throwaway Debian VMs fast; fits our package and service tests |

## The answer first
debvm glues two tools we already know, mmdebstrap (builds a Debian file tree from the archive) and
QEMU (the emulator), into two commands: one makes a VM disk file, the other boots it. It skips the
bootloader entirely, needs no root, and trusts only the Debian archive keys. For OneMind it is a good fit
for quick tests of our own .deb packages and services on clean trixie, amd64 or arm64, in CI.
It is not a replacement for our full-image boot tests, because it cannot test GRUB, Secure Boot or A/B.
The single thing to do: add a debvm job that installs each OneMind .deb on a fresh trixie VM and checks it.

## What the talk says
- [00:22] The speaker says this repeats his Chemnitz talk. He works on Debian things freelance
  ([01:16]); at [17:03] he thanks a company (name UNCERTAIN in the captions) for sponsoring much of the work.
- [01:25] debvm builds on mmdebstrap (a faster, more flexible debootstrap replacement with hooks and
  cross-architecture support) and QEMU. Most of the room already knew both.
- [02:15] Design ideas: the debvm commands are thin wrappers, so you can pass your own mmdebstrap and
  QEMU options straight through.
- [02:35] The key idea is to avoid bootloaders. Instead of GRUB, UEFI or U-Boot, QEMU is handed the
  kernel and initrd (the small start-up file system) directly.
- [03:10] A VM is one file: the root file system image. Nothing else to keep.
- [03:28] Two commands: `debvm-create` (wraps mmdebstrap and makes the image from the mirror) and
  `debvm-run` (pulls the kernel out of the image and starts QEMU). It is a few lines of shell script.
- [04:12] Examples: old releases work (useful for long-term support work); other architectures work by
  passing mmdebstrap options after a `--`; a 32-bit i386 VM can get a 64-bit kernel via multi-arch;
  you can pick another init system than systemd.
- [05:29] For SSH access, `debvm-create` can take a public key and install an SSH server; `debvm-run`
  forwards a port with QEMU's user-mode networking. A helper waits until SSH is really ready.
- [06:27] For a quick desktop test (when openQA, a full GUI test system, is too much): use the generic
  kernel, not the cloud kernel; turn recommends back on; add a user via a standard hook; make the image
  bigger; then run with a graphical window.
- [07:32] Ubuntu works with the right keyring and components, though he hit a missing dependency on
  e2fsprogs in an Ubuntu release. Debian ports architectures work too.
- [08:38] Sharing a host folder: QEMU's 9p file sharing (virtfs). A hook auto-mounts any shared folder
  inside the guest. Again this needs the generic kernel, since the cloud kernel lacks 9p.
- [10:00] Why use it: rootless (uses user namespaces, with only a small setuid helper), fast (a simple
  unstable VM in about one minute on his machine), and the only trust root is the Debian archive and
  keyring, not downloaded VM images. Booting is the same everywhere because there is no bootloader.
- [11:32] Why not use it: Debian-family only; root file system must be ext4 (that is how he extracts the
  kernel); no partition table; no good for testing bootloaders. Needs a recent mmdebstrap, so bookworm
  or later (he warns against an older release, heard as "Balsai", UNCERTAIN, probably bullseye).
- [12:42] Alternatives: DQIB (prebuilt weekly Debian QEMU images, needs root, includes a bootloader);
  mkosi (from the systemd people, many distros, needs root, can run images as VM or container);
  libvirt (aimed at production, more complex); a Docker-like layered image tool (name UNCERTAIN);
  containers like Docker and Podman, which hide where files come from.
- [17:34] Q&A: the kernel is pulled out of the ext4 image with debugfs from e2fsprogs; hooks run on the
  file tree before the ext4 image is made with genext2fs.
- [18:45] Reproducible images? Not tested yet. mmdebstrap tar output is tested as reproducible; the
  missing piece would be genext2fs.
- [19:27] Nesting a debvm inside a debvm should work but would likely fall back to slow software
  emulation. Other root file systems like btrfs: use a second disk instead.
- [20:30] It uses KVM (hardware acceleration) whenever possible. arm64 emulation on bookworm is slow
  because of a pointer-authentication setting; the fix was expected in trixie.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add a CI job: `debvm-create` a clean trixie VM, install each OneMind .deb, run its checks, throw the VM away | Take | Our .deb packages, CI | Rootless, fast, trusts only Debian keys; matches "Debian native first" |
| Run the same job for arm64 with debvm on our arm64 runners (or emulated on amd64) | Adapt | arm64 boards (Pi 5, Jetson) | Cross-architecture is just an mmdebstrap option; check trixie fixed slow arm64 emulation (our note) |
| Use debvm's 9p shared folder hook to pass test artefacts in and out | Adapt | QEMU test batteries | Avoids copying files into images |
| Keep our own full-image QEMU boots (T1-T5) for GRUB, Secure Boot, LUKS/TPM and RAUC A/B | Not for us (as replacement) | Boot chain, updates | debvm skips the bootloader and has no partition table by design |
| Use debvm with an SSH key and its SSH-wait helper (`debvm-waitssh` in the Debian package; the name is not said in the talk) for quick service tests (NATS, gateway, onemindd) | Take | Gateway, Go daemon | Simple scripted access without a full image build; the service list is our note |
| Compare our image builder with mkosi as a reference only | Watch | Image build | We already build with mmdebstrap (our repo uses it); mkosi is the systemd-world alternative named in the talk |

## Debian packages, tools and commands named
- debvm (`debvm-create`, `debvm-run`, SSH wait helper) — makes and boots throwaway Debian VMs — in Debian
- mmdebstrap — builds a Debian root tree from the archive, rootless — in Debian
- debootstrap — older tool mmdebstrap replaces — in Debian
- qemu — machine emulator — in Debian
- kvm — hardware acceleration used by QEMU when available
- e2fsprogs (debugfs) — ext file system tools, used to pull the kernel out — in Debian
- genext2fs — makes an ext image from a file tree without root — used by mmdebstrap
- fakechroot — fake chroot without root — mentioned as an option
- openqa — automated GUI test system — mentioned
- 9p / virtfs — QEMU host-folder sharing — needs the generic kernel
- linux-image cloud vs generic — Debian kernel flavours — cloud lacks 9p and graphics
- sysvinit, finit — alternative init systems — mentioned as choices
- dqib — prebuilt Debian QEMU images built on Salsa — alternative
- mkosi — systemd project's image builder — alternative
- libvirt — VM management — alternative
- docker, podman — container engines — alternatives; podman said to be rootless in Debian now
- mmboot / mmdebstrap tar output — said to be tested reproducible (name UNCERTAIN)

## Open questions and things to verify
- Whether the arm64 pointer-authentication speed fix landed in trixie's debvm or QEMU (our note: check).
- Whether ext4 images from debvm are reproducible was untested in 2023.
- debvm is ext4-only and has no partition table; check whether newer versions changed this.
- The Docker-like tool at [15:06] (heard as "grant") is UNCERTAIN; the DQIB author's name is UNCERTAIN.
- The sponsoring client's name ("freaksie", "frixion") is UNCERTAIN and left out.

## One line from the talk
"My trust route here is Debian archive and the Debian keyring."
