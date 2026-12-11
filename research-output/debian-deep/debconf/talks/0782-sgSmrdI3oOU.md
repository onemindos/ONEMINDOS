<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian Live BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=sgSmrdI3oOU |
| Event and speaker | A BoF (open group discussion) of the Debian Live team. The session lead is not named in the talk. Steve (named as Steve McIntyre; the nickname "Sledge" for him is our note) joins over IRC/Gobby; Vagrant and Raphaël Hertzog are named. The archive path in the transcript header says DebConf19 (2019). |
| Length | 40 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — mostly Debian Live team planning in 2019; two useful hints (dracut versus initramfs-tools, and building images in a throwaway VM) |

## The answer first
This is a planning chat, not a lecture. The Debian Live team reviews the buster cycle and plans bullseye: cut the number of 32-bit images, add arm64 and armhf live images, replace the old vmdebootstrap build tool (maybe with FAI), and argue about whether the live image should be the default download on debian.org.
For OneMind the useful parts are small. Debian's live images were not reproducible then; the boot-time code (live-boot) lives in the initramfs; and the dracut-versus-initramfs-tools question was open even in 2019.
Most useful thing to do: settle our own initramfs choice (we use initramfs-tools today, and our Secure Boot notes already ask whether to move to dracut or a systemd initrd) by checking what Debian 13 now supports.

## What the talk says
- [00:09] Buster retrospective: the lead fixed small issues that confused new users in the live session, and added the Calamares installer (an easy graphical installer) to the live images.
- [01:06] Asked whether live images are reproducible (built bit-for-bit the same twice): no, not yet. Big build changes are planned and could help. One speaker thinks Tails did this.
- [02:01] There are seven or eight i386 (32-bit PC) flavours. GNOME or KDE make little sense on old 1 GB machines. Proposal: one text-only "standard" image plus one light desktop, possibly combined into one image with a choice at boot.
- [03:37] Combining needs installers to remove the unused desktop after install. Calamares supports custom removal lists; debian-installer has a hard-coded list, and a bug was filed.
- [05:21] Vagrant wants arm64 and armhf live images. armhf needs board-specific bootloaders; arm64 can use one EFI image, though that does not yet cover the boards he cares about.
- [06:47] Agreement to start small on ARM: text-only standard images for bullseye, maybe graphical arm64 later, since graphics drivers were still arriving. Including debian-installer on ARM live images was wished for.
- [07:05] Worry about the download page: different paths per machine, and amd64 versus arm64 look alike in small print, so people grab the wrong image.
- [11:19] Image QA (quality testing) uses a wiki page that testers claim and edit, which is painful. A web tool is in progress elsewhere. There is also an automated graphical installer test that clicks and compares screenshots (openQA-style, UNCERTAIN); a sprint was planned.
- [13:03] vmdebootstrap is deprecated and leaving the archive. The official live build ran debootstrap inside a throwaway VM. Steve plans to replace it.
- [14:24] The Debian cloud team builds images with FAI (Fully Automatic Installation), and suggests FAI can build live images too. For official builds, the cloud team starts a fresh VM in Salsa CI to get root, because root is not available on DSA-run machines.
- [15:31] Official image builds were wanted without root access on the build host. vmdebootstrap partly solved that; the cloud team's answer is a fresh throwaway VM.
- [17:00] Long debate: should debian.org's main download be a live image instead of the small netinst (network install) image? Pro: new users, offline installs, sharing one USB stick, testing graphics and Wi-Fi first. Con: experienced users want the small image. Ubuntu and Fedora lead with a live image. Action: list the blockers.
- [20:53] One suspected blocker was boot support for broken EFI firmware, which the installer images handle specially. Another participant says live images support EFI just as well (credited to Steve) and that they tested them on real hardware and VMs [21:36]. On i386, Calamares installs have no EFI [27:50].
- [28:12] The live-* packages (live-build, live-boot, live-config) got little care; Raphaël Hertzog reviews patches. One person says live-build works well for him.
- [30:08] Official live images are built with live-wrapper but still boot with live-boot, the initramfs piece (the small early-boot system) that finds and mounts the live system. Images from other tools also work with it.
- [30:34] dracut, another initramfs generator, has built-in live-boot support but expects a different image layout. Its Debian maintainer says other distributions already switched and suggests a release goal; others note initramfs-tools still works and diverging from normal Debian raises support costs. A security issue with initramfs and full disk encryption is mentioned but not explained.
- [34:06] Wishes for bullseye: promote live images and Calamares more; maybe add an optional screen for mirror choice and popcon (package usage survey); better default look and feel. A derivative moved from Ubuntu to Debian thanks to Calamares' easy dual-boot slider.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Decide initramfs-tools versus dracut (or a systemd initrd) for Debian 13, based on TPM unlock and measured boot needs | Adapt | Boot and trust (initramfs, LUKS2 + TPM) | The talk shows this question has been open in Debian since 2019; our Secure Boot notes list it as open (we use initramfs-tools today). |
| Build images in a throwaway VM or rootless (mmdebstrap style), never on a long-lived host | Take (we already build from pinned snapshots with mmdebstrap-style tooling) | Image build, CI runners | Same reason as the cloud team: clean root, no leftovers. |
| Keep our image builds reproducible and check it in CI | Take | Image build, SBOM | Debian Live was not reproducible then; we must not copy their tools without checking this (our note). |
| Do not base the OneMind installer on live-build or vmdebootstrap | Not for us | Signed installer image | vmdebootstrap was deprecated; live-* tools were thinly maintained in 2019 (status today: verify). |
| Label downloads clearly by architecture (x86-64 vs arm64 vs board name) with large, distinct names | Take | Website, installer images | The talk reports people picking the wrong image when names look alike. |
| Automated screenshot-based installer tests (openQA-style) | Watch | QEMU boot batteries T1-T5 | Debian planned this; could extend our QEMU tests to the graphical first-boot flow (our note). |
| Calamares as an installer | Not for us | Installer | We ship a locked-down image installer, not a general desktop installer (our note). |

## Debian packages, tools and commands named
- Calamares — easy graphical installer, added to Debian Live images — in Debian (said in the talk).
- debian-installer (DI) — Debian's standard installer — in Debian.
- netinst — small network-install image.
- vmdebootstrap — old image builder; deprecated and leaving the archive, per the talk.
- debootstrap — builds a minimal Debian system into a directory — in Debian.
- FAI (Fully Automatic Installation) — install and image-building toolkit used by the cloud team — in Debian.
- live-build, live-boot, live-config (the live-* packages) — Debian Live build and boot tools — in Debian.
- live-wrapper — the tool official live images were built with, per the talk.
- dracut — initramfs generator with live-image support — in Debian (its Debian maintainer speaks).
- initramfs-tools (update-initramfs -u) — Debian's default initramfs generator — in Debian.
- popcon (popularity-contest) — opt-in package usage survey — in Debian.
- Salsa CI — Debian's GitLab CI service.
- GNOME, KDE, Xfce, LXDE (heard as "XSV or LXV", UNCERTAIN) — desktop environments.
- Gobby (UNCERTAIN, heard as "Gobi") — shared live note editor used during the session.

## Open questions and things to verify
- The talk is from 2019. Since then Debian changed its live tooling (our note: official live images later moved back to live-build, verify), and arm64 live images may now exist. Check before relying on any of this.
- Does Debian 13 still default to initramfs-tools, and how good is dracut and systemd-in-initrd support for TPM2 LUKS unlock? (our note, verify).
- What was the "security issue with initramfs and full disk encryption" mentioned at [31:16]? Not explained. UNCERTAIN.
- Which tool Steve planned to replace vmdebootstrap with is not stated; FAI was only a guess.
- The name heard as "Intrigary" at [01:50] is unclear. UNCERTAIN; not used in this summary.
- The automated graphical install test: the talk does not name it; openQA is our guess. UNCERTAIN.

## One line from the talk
"anyone who wants a netinst knows that they want it"
