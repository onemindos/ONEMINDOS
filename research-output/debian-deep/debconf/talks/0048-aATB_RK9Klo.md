<!-- SPDX-License-Identifier: Apache-2.0 -->
# Hardening Debian from UEFI to Userland, an example with LF Energy SEAPATH

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=aATB_RK9Klo |
| Event and speaker | Event not stated in the talk. The speaker's name is not heard. He works for a Canadian and French open source company that also makes the Jami communication tool, and contributes to the SEAPATH project. |
| Length | 46 min |
| Area | sec |
| Transcript source | YouTube auto-captions (errors in names and terms are possible). This transcript has many gaps; some details below are marked UNCERTAIN. |
| Worth for OneMind | 5 — a full hardening checklist for a Debian appliance, from firmware to services, plus the method to prove it: one automated test per rule and a generated compliance table. |

## The answer first

SEAPATH is a hardened Debian that runs virtual machines inside electrical substations. The talk walks down the stack: firmware passwords, Secure Boot with your own keys, signed single-file kernels, protected disks, kernel settings, mount options, least-privilege services, network and cryptography. We already do most of the boot part. The single most useful thing to take is the proof method: pick a public hardening guide, write one small test per rule with the rule's ID, run them in CI on a real install, and generate a table that shows which rules are covered. That turns "we are hardened" into evidence.

## What the talk says

- [01:23] Context: power grid operators want to replace many physical control machines in substations with clusters of hypervisors (machines that run virtual machines). This is critical infrastructure, so security is under law; he names the European NIS2 rules.
- [03:46] SEAPATH has more than one flavour; this talk covers the Debian one. It needs a real-time kernel and uses KVM (Linux's built-in virtual machine engine).
- [04:42] Three guiding principles: minimalism (do not install or enable what you do not use, for example turn off IPv6 if not needed), defence in depth (a broken part stays locked in its own cell), and least privilege (each part gets only the rights it needs). Their main guide is from the French security agency ANSSI, document BP-028.
- [06:40] Easiest first step: set a password on the firmware (BIOS) menu and on the GRUB boot menu so nobody can change settings at the machine.
- [07:03] UEFI Secure Boot (the firmware runs only software signed by a trusted key) stops physical tampering and stops an attacker from making an attack survive a reboot. For full control, remove the default vendor keys and enrol your own, then sign GRUB, the kernel and all kernel modules. He calls this tricky; either sign on the machine through hooks or rebuild packages with signatures.
- [08:50] Secure Boot checks only single signed files, so configuration must be inside them: GRUB built as one standalone image with its configuration, and the kernel combined with its early boot filesystem and command line into one file, a Unified Kernel Image (UKI). Tools named: dracut with its UEFI option, and the newer systemd ukify. ARM also needs the device tree inside.
- [11:00] Disk protection with device mapper layers: dm-verity (a read-only partition whose whole content is checked so tampering is detected), dm-integrity (detects changes made while the disk was out of the machine, but not writes from inside), and dm-crypt (encryption). Data that must change is linked out to another partition.
- [12:51] A server cannot wait for a typed password, so the disk key is kept in the TPM (a security chip on the board) and released only when Secure Boot state is correct. A newer method predicts the TPM's boot measurements (PCR values) for a signed UKI; they do not use it yet.
- [14:16] Kernel: do not build your own unless you have a team to follow kernel security; keep Debian's kernel and harden from outside with boot options and sysctl settings. The Kernel Self Protection Project list explains each option. Some cost performance; they must turn off hyper-threading anyway. The kernel lists known CPU weaknesses and applied fixes in a sysfs folder.
- [17:09] Split partitions and mount them with limits: no device files, no set-user-ID programs, no executables where not needed; keep the boot partition unmounted except during updates; hide other users' processes with the hidepid option.
- [19:02] Services: dedicated users and groups, Linux capabilities (root's power split into small pieces), and narrow sudo rules that name the exact command and arguments.
- [20:26] SSH: enable only when needed (if the product has a web interface, SSH can be a maintenance option switched on from there), no passwords, keys or certificates only, no root login, idle timeouts.
- [21:24] systemd sandboxing: change units with override files (systemctl edit), set a dedicated user, limit filesystem view (ProtectSystem and similar), and filter system calls with ready-made groups. The command systemd-analyze security scores each service's exposure; zero is not reachable but exposed services should score low.
- [24:59] Network: separate interfaces and addresses per purpose (cluster, storage, administration), services listen only where needed, a firewall, automatic banning after failed logins for internet-facing services, and strong TLS settings chosen for the product's lifetime; he points to the Mozilla configuration generator.
- [27:25] Keeping it true over ten years or more: stable versions with a planned migration before support ends, all settings applied as code (never by hand), and full CI that also watches for new vulnerabilities so they know how fast an update is needed.
- [29:48] They apply the rules with Ansible. Re-running a playbook reports each task as changed or unchanged, so the same run both applies and re-checks settings such as kernel parameters. He sums this up as repeatable, auditable and testable.
- [31:34] Tests are small shell checks using a framework from his company (heard as "Kina"; probably Cukinia, UNCERTAIN). Each check carries the ID of a guide rule, and a compliance matrix is generated at the end; each recommendation gets one or more tests. The project is on GitHub; the pipeline runs on GitHub Actions with self-hosted runners because the tests need to reach their own cluster.
- [35:17] Why Debian: his team are embedded Linux people who usually build their own distributions, but here they wanted vulnerabilities tracked and fixed quickly, and Debian's security team does that well; it also has long support and is widely known. Honest limit: they do not ship the complete Secure Boot described earlier, because signing and key handling are hard.
- [39:53] Q&A: no intrusion detection yet. OpenSCAP was tried, but its checks assume one way of configuring things (for example they put SSH settings in the drop-in folder, not the main file). On removing vendor keys from real machines, the answer (garbled) is that the project only provides the feature and the grid operator handles keys when buying hardware (UNCERTAIN). AppArmor is used because it is Debian's default and SELinux means labelling the whole system. Updates in the field are not covered; each operator has its own way.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| One test per hardening rule, tagged with the rule ID, and a generated compliance table | Take | QEMU boot batteries, CI, release evidence | Gives the founder a one-page proof of hardening per image. ANSSI BP-028 is the guide they map to. (our note) Our repo does not reference it yet. |
| Score every OneMind service with systemd-analyze security and fail CI above a limit | Take (we already do part of this) | systemd units for gateway, daemon, mesh and others | (our note) The repo has a unit test that uses this command and units already carry system-call filters. Make sure every new unit is covered and exposed ones score low. |
| Own Secure Boot keys, signed UKI, TPM-unlocked LUKS2 | Take (we already do this) | os/secureboot, UKI build with ukify, key ceremony | The talk confirms the design and shows that even a funded project finds signing the hardest part. Our ceremony work is the right priority. |
| Bind TPM unlock to predicted PCR values of the signed UKI | Adapt | LUKS2 unlock, A/B updates | The talk names this as a newer method they do not use yet. (our note) It would mean an update does not lock the disk and a wrong boot path cannot unlock it. (our note) systemd has tooling for signed PCR policies; check how our unlock handles a RAUC slot switch. |
| Mount options audit: nodev, nosuid, noexec on data partitions; hidepid on the process filesystem; boot partition mounted only for updates | Adapt | Partition layout, fstab or mount units | Cheap and testable. (our note) The repo shows no use of hidepid today; noexec on data may clash with k3s and app data, so test per partition. |
| Firmware and GRUB passwords in the setup guide | Adapt | Install guide, recovery kit, kiosk mode | The talk calls this the easy first step. (our note) A kiosk box in a shared room is exactly the physical-access case, and the password must go into the recovery kit. |
| Keep Debian's kernel and harden by boot options and sysctl from the KSPP list | Take | Kernel command line, sysctl drop-ins | The talk says not to build your own kernel without a team to follow its security, and warns that some options cost performance. (our note) We have no such team; measure the cost on old PCs before each option. |
| Automatic ban after failed logins, and Mozilla-profile TLS on the gateway | Adapt | Gateway, SSH, firewall | Only for services reachable beyond the mesh. (our note) Debian packages fail2ban; nftables is already in our image. |
| SELinux | Not for us | Mandatory access control | They found full labelling too costly and stayed with AppArmor, as we do. |

## Debian packages, tools and commands named

- dracut — builds the early boot filesystem and can emit a single UEFI kernel file — status in Debian not stated.
- systemd ukify — builds a Unified Kernel Image — described as new; status not stated.
- GRUB standalone image tools — pack GRUB and its configuration into one signed file — status not stated.
- dm-verity, dm-integrity, dm-crypt — kernel disk protection layers — kernel features.
- TPM — hardware security chip used to hold the disk key — hardware.
- sysctl and kernel command line — where kernel hardening settings go — standard.
- systemctl edit — creates an override file for a service — part of systemd.
- systemd-analyze security — scores how exposed a service is — part of systemd.
- sudo — run commands with extra rights under strict rules — status not stated.
- OpenSSH server with a drop-in configuration folder — remote login — status not stated.
- AppArmor — per-program access rules — said to be the Debian default they keep.
- SELinux — label-based access control — looked at, not used.
- Ansible, Ansible Galaxy — applies settings from text playbooks; Galaxy is its public role library — status not stated.
- Cukinia (heard as "Kina"; name is our reading, UNCERTAIN) — shell-based system test framework from the speaker's company — status not stated.
- OpenSCAP — standard compliance scanner — tried; found less flexible for their layout.
- Ceph — shared storage for the cluster — status not stated.
- KVM, real-time Linux kernel — virtualisation and timing guarantees — status not stated.
- OSTree — mentioned in a question as one way operators update — not provided by the project.
- Mozilla SSL configuration generator — web tool that outputs strong TLS settings — not a package.
- GitHub Actions self-hosted runners — run their CI against the lab — not a package.

## Open questions and things to verify

- The captions drop many words. The company name is not heard in full; (our note) the Jami tool is made by Savoir-faire Linux. The project name is heard as "CAS" and is SEAPATH from the title.
- hidepid: the captions tie it to the root partition; (our note) it is an option of the process filesystem. Check how it behaves with systemd and with k3s before turning it on.
- Which single mount flag applies with dm-verity was not heard (UNCERTAIN); read-only is the likely meaning.
- The ban tool and the tool he recommends beside Ansible were not heard (UNCERTAIN).
- The answer about removing vendor Secure Boot keys on real hardware was garbled; it seems the grid operator enrols keys when buying machines (UNCERTAIN). (our note) Some machines fail to boot without the vendor keys because add-in card firmware is signed with them; our ceremony guide should keep that warning.
- A regulation topic near the end (possibly a vulnerability or SBOM duty) was lost in the captions.
- The year of the talk is not stated.

## One line from the talk

"set a password on your BIOS menu and your GRUB menu"
