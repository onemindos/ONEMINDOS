<!-- SPDX-License-Identifier: Apache-2.0 -->
# Reviving (un)schroot?

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=BHF6WO9M0LU |
| Event and speaker | DebConf25; speaker is Helmut (introduced as a technical committee member who works on cross-building; surname not stated in the talk) |
| Length | 21 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — clever isolation for package builds, but an early prototype for Debian package builders; little for an image build |

## The answer first
This talk is a prototype that lets Debian's package builder (sbuild) use safer, unprivileged build sandboxes without becoming a container system itself. It is interesting for build hygiene and reproducibility, but it is not packaged yet and OneMind's image build does not depend on it.

## What the talk says
- [00:56] Background: sbuild builds Debian packages inside a "chroot" (a sealed copy of a system). The old schroot tool needs root rights, which in practice means a developer's account is as powerful as root.
- [01:34] sbuild now defaults to an "unshare" backend: no root needed, cheap setup, and the network can be switched off during the build itself (while still allowed when fetching build dependencies).
- [02:07] Problems with unshare: chroots must be tarballs (no directory chroots, no squashfs), getting a shell inside is harder, the temp directory must be world-writable, and there is no ID-mapped bind mount for caches.
- [03:09] His view: sbuild should use a container runtime, not be one. Docker and Podman pull trust from their own image services, while Debian wants its trust root in the Debian archive. Other runtimes (names garbled in the captions, perhaps Incus and LXD, UNCERTAIN) need privileges. Plugging autopkgtest's container backends into sbuild did not work well and gave a non-minimal build environment, bad for reproducible builds ([03:31]).
- [05:06] His answer, "unschroot": it copies the old schroot command interface so sbuild is happy, but runs on user namespaces underneath. Version one mimics sbuild's unshare backend and can add overlayfs directory chroots ([06:22]). A small patch to sbuild lets it ask for network isolation ([07:32]).
- [07:59] Version two keeps the namespaces alive for the whole session, which allows FUSE (user-space file systems) and keeps no files on disk, so a crash leaves nothing behind.
- [09:51] Example benefit: mount a squashfs image read-only, put an overlay on top and build there, decompressing only parts used. Using bindfs gives ID mapping for free.
- [09:26] Parts talk over Varlink (a small message protocol that systemd also uses). [10:42] Two Python modules were written: one for Linux namespaces and one for async Varlink.
- [11:26] Third idea: run the build inside a QEMU virtual machine by wrapping the schroot command in SSH. A "no chroot" option is floated. [14:11] It is a proof of concept, not installable yet; [19:56] it lives on his personal git server.
- [15:02] A tester found it works but needs a network inside the container that is still separated from the host; no firm plan for that yet.
- [18:55] Running a full systemd system container fully unprivileged is still hard with Podman; he has experimented with this using his namespaces module for an autopkgtest backend.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build our own .deb packages in an unprivileged sandbox with the network off during compile | Adapt | Own .deb packages, reproducible build | Matches our pinned-snapshot, no-surprises build rule (our note); the unshare backend is the talk's current default for sbuild |
| Watch unschroot for squashfs and QEMU-backed build sandboxes | Watch | Image build, CI runners | Could give cleaner builds on self-hosted runners once packaged (our note) |
| Treat build-sandbox work as not on our critical path | Not for us | Image build | mmdebstrap already builds without root (our note) |

## Debian packages, tools and commands named
- sbuild, schroot, unshare (sbuild unshare backend)
- overlayfs, squashfs, FUSE, bindfs
- autopkgtest (and its container backends), Docker, Podman, LXC, systemd-nspawn
- QEMU, SSH
- Varlink (as used by systemd), Python "linux namespaces" and async Varlink modules (names UNCERTAIN)

## One line from the talk
"sbuild should not be a container runtime, but use a container runtime."
