<!-- SPDX-License-Identifier: Apache-2.0 -->
# Using Qubes OS from the POV of a Debian developer

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=GqzGJwn4cE8 |
| Event and speaker | DebConf17 (from the archive link in the transcript header); speaker introduced as Holger Levsen, a long-time Debian developer |
| Length | 43 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a good picture of isolation by virtual machines on a desktop; a different goal from our box, so mostly background and a few design ideas |

## The answer first
Qubes OS splits a person's computer into many small virtual machines so one hack cannot reach the rest. The speaker likes it after six months of daily use. For OneMind it is a source of ideas (disposable machines, a network-less trust core, a vault for keys), not something to adopt.

## What the talk says
- [02:26] Qubes is a security-focused desktop where isolation does the protecting. It runs on the Xen hypervisor (software that runs virtual machines) and is for one user. It was designed by Joanna Rutkowska in 2011 or earlier (the speaker's words). At the time of the talk it was based on Fedora 23 and version 4 was in release-candidate stage.
- [06:00] The control domain (dom0) has no network. A separate untrusted network VM owns the network hardware, and a firewall VM sits behind it. Each app VM can use a different network path, including a Debian-based Tor gateway VM (heard as "Hunix", almost certainly Whonix, UNCERTAIN).
- [16:34] App VMs are built on a template and use its file system with a copy-on-write layer, so changes to the system part are lost on reboot and a compromise does not persist. [17:08] Templates may reach only the update repositories.
- [19:38] USB controllers and network cards are handed to their own VMs, so the core never touches them. [21:16] Disposable VMs open links and files, and a PDF can be flattened to pictures in a throwaway VM.
- [23:16] Backups are whole-disk images of many VMs; restoring onto a second computer worked well. Recovery is harder because dom0 has no network.
- [25:11] Needs: 4 GB is enough to test, 8 GB is fine for work, 16 GB or more is better (he sometimes maxes out 16); [26:33] a CPU with modern virtualization support; [26:46] hardware must be checked against a compatibility list. [27:35] Missing: no hibernate, suspend-with-key-wipe not yet working, no IPv6 out of the box.
- [20:19] The network VM stays on Fedora so that the kernel modules and firmware in that VM match the host kernel; Debian there might work but was untested. [26:56] One laptop crashed constantly until a newer kernel (4.9); he had suspend/resume trouble for five months until he changed laptop.
- [14:40] Copying text between VMs needs an explicit key sequence through a shared buffer, to prevent accidents rather than attacks.
- [33:40] Questions: making a Debian-based Qubes would be hard because of the Xen changes; the Qubes team now wants a much smaller dom0 (Alpine was named), and had earlier been interested in Debian for reproducible builds. [39:19] On Secure Boot the speaker had not heard of Qubes using it; he would use Heads (coreboot-based, uses the TPM to check hardware and software), which Qubes does not yet recommend (it does recommend coreboot). [41:02] Qubes images were not yet reproducible.
- [29:53] He recommends a network-less vault VM for private keys, but admits he has moved his old computer into one VM and not yet split things properly. [30:30] Still to do: use his YubiKey for GPG subkeys with the vault, and manage VMs with Salt (the tool Qubes uses internally).

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the network-facing part separate from the trusted core; give AI and each Market app the least access | Adapt | k3s apps, capability gateway | Same idea as the untrusted network VM; our note: use k3s namespaces, network policies and systemd sandboxing rather than Xen |
| Template plus throwaway state | Take (our note) | Read-only root, RAUC A/B | The talk describes copy-on-write VM layers that reset on reboot; we already do the same idea at image level |
| A key vault with no network | Adapt | Recovery kit, YubiKey ceremony | Same habit for our signing keys: keep them on a machine that is never online |
| Run Xen or Qubes on boxes | Not for us | Whole box | Single-user desktop product needing 8-16 GB RAM or more (talk); our hub, worker and leaf boxes include small ones (our note) |

## Debian packages, tools and commands named
- Xen, Qubes OS, Fedora, Whonix (heard as "Hunix", UNCERTAIN; Debian-based Tor gateway), Tor Browser
- i3 window manager, Xfce, PulseAudio, iptables
- Salt (configuration management), Mirage firewall (OCaml unikernel)

- coreboot, Heads, TPM, YubiKey
- Debian 9 "stretch" templates

## One line from the talk
"Partitioning one's digital life is really hard."
