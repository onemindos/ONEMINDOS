<!-- SPDX-License-Identifier: Apache-2.0 -->
# Don't fear the TPM

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=OGz7S4hIAdw |
| Event and speaker | Jonathan McDowell, a Debian developer from Belfast, speaking in a personal capacity. He mentions the DebConf slide site; the event year is not stated in the talk (he says trixie is not yet stable but close, and that his laptop runs bookworm). |
| Length | 41 minutes |
| Area | sec |
| Transcript source | YouTube auto-captions (errors in names and terms are possible) |
| Worth for OneMind | 4 — a clear map of what the TPM can do beyond disk unlock, and it confirms the route we already took for unlocking /data |

## The answer first
The TPM (the small security chip in almost every modern PC) is a free key safe that is already inside most boxes we will
run on. We use it today for one job: unlocking the encrypted data disk. The talk shows three more jobs that fit OneMind:
keys that cannot be copied off the box (SSH, client certificates), service secrets that only decrypt on a healthy box
(`systemd-creds`), and a proof to the hub that a box runs our image. The most useful next step: give each box a
TPM-held identity key, so a stolen disk or a copied file can never pretend to be that box.

## What the talk says
- [02:20] The talk exists to clear up fear around TPMs. The speaker says the fear comes partly from mixing up the chip
  with technical protection measures (copy protection, which shares the abbreviation), and from Windows 11 requiring
  a TPM.
- [04:40] Three kinds of TPM: discrete (a separate chip on the board), integral (a separate processor on the CPU chip,
  such as the Intel and AMD management processors), and firmware (code in a protected corner of the main processor,
  as on Arm TrustZone). Discrete can be hardened and certified; integral has no wire to eavesdrop on; firmware ones
  have been open to speculative side-channel attacks.
- [06:50] TPM 1.2 is old and only does weak cryptography (SHA-1). TPM 2.0 dates from 2014 and is the baseline
  Windows 11 requires.
- [07:15] Job one, state attestation: the TPM can sign a statement of what software the machine booted. The speaker
  argues this cannot work as copy protection on general PCs (too many valid combinations), but it does work for an
  appliance maker who controls the image and wants to know the firmware was not tampered with.
- [08:55] How it works: 24 PCRs (platform configuration registers: hash values that can only be added to, never set).
  0 to 7 belong to the firmware, 8 to 15 to the boot loader and OS. PCR 7 holds the Secure Boot state and keys. An
  event log lists each thing measured, so the final hash can be explained.
- [11:00] Job two, key storage: the TPM makes a key pair whose private half only that one chip can ever use. An
  attacker on the machine can use the key while present, but cannot take it away. The chips are slow. (At [26:20] he
  adds that they have only a few kilobytes of memory, so keys are kept as encrypted blobs on disk and loaded when
  needed.)
- [12:05] Key attestation: like a YubiKey, the TPM can state that a key was made inside it and cannot be extracted,
  which would suit something like an SSH certificate authority. The speaker says nothing in Debian does this yet.
- [12:45] Job three, binding: a key can be set to work only when chosen PCRs hold expected values. This defends
  against an "evil maid" (someone with physical access swapping firmware or kernel). The lock is to the exact hash
  value in the PCR, not to entries in the event log, which is manageable on a machine you control yourself.
- [14:20] Key hierarchies: platform (firmware's own), endorsement (for attestation), storage (where our keys live,
  under a storage root key), and null (changes every boot). The endorsement key comes with a vendor certificate but
  cannot sign, so proving a key is hardware-backed needs a live challenge and response with a verifier.
- [17:50] Crypto you can rely on: SHA-256, RSA 2048, NIST P-256. The speaker found no sign of Ed25519 support in the
  specifications and thinks it is not there.
  Post-quantum is being specified upstream and is not available yet.
- [19:40] Other secure hardware (TrustZone, Microsoft Pluton, AMD confidential VMs) all expose a TPM-shaped interface
  for keys, so this knowledge carries forward.
- [21:30] In Debian now: the kernel uses the TPM as a random number source by default (some AMD firmware TPMs had
  problems until firmware updates); IMA (the kernel's integrity measurement feature) can extend measurements into
  user space and across kexec.
- [23:10] For testing: `swtpm` is a full software TPM 2.0 that plugs into QEMU; `tpm2-tools` reads PCRs and more.
- [25:05] Keys in practice: GnuPG 2.4 (in trixie) can move a key into the TPM; SSH works through a PKCS#11 library
  (in bookworm), or more easily through `ssh-tpm-agent`, which the speaker says is not packaged in Debian yet; an
  OpenSSL TPM2 provider exists for certificate authority and client-certificate keys. About ten signatures per second
  is a very good TPM, so never back a busy server with one.
- [26:35] Question on what happens when the machine dies: keep the primary key offline (he keeps his on a hardware
  token) and put a separate subkey in each machine's TPM, so a lost or dead machine is revoked and replaced without
  touching the primary. In his GnuPG example the key was made on the CPU and then moved into the TPM.
- [31:00] Disk unlock: wrap the LUKS key in the TPM and seal it to firmware, boot loader, kernel and initrd state
  with `systemd-cryptenroll`; always keep a recovery passphrase, because any change to the measured state (even a
  rebuilt initrd, depending on which PCRs are used) stops the automatic unlock. He used dracut for the demo and found
  it awkward. `clevis` and initramfs scripts are the non-systemd routes. [34:15] `systemd-creds` passes TPM-decrypted
  secrets to services.
- [32:40] Question on kernel updates: predicted PCR values are still painful; many people boot once and record them.
  UKIs (one file holding kernel and initrd) exist to shrink that variation so a distro can publish values; today
  every Debian machine builds its own initrd, so the project cannot publish them.
- [36:00] Question on the vendor's endorsement certificate having an expiry date: the speaker agrees it could in
  principle be misused for planned obsolescence, but expects new (post-quantum) TPMs to be needed before then.
- [37:00] Questions: no known passkey implementation on a TPM, because the chip has no trusted signal that a person
  is present; PCR binding is a per-key policy; showing that an SSH key is hardware-backed needs the interactive
  attestation dance.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep sealing /data to PCR 7 with `systemd-cryptenroll` plus the recovery key | Take (we already do this) | Disk encryption, recovery kit | The talk recommends exactly this pairing; binding to the Secure Boot state rather than file hashes avoids the kernel-update pain raised in the Q&A (our note). |
| Keep UKIs and the planned signed PCR policy | Take (already in our Secure Boot plan) | Boot and trust, RAUC updates | The speaker names UKIs as the fix for unpredictable PCR values after an update. |
| Use `systemd-creds` to encrypt service secrets (gateway tokens, mesh keys) to the TPM | Adapt | Gateway, Headscale/WireGuard, k3s bootstrap | Debian-native; secrets on the read-only image or /data become useless off the box. Not in our tree today (our note). |
| Give each box a TPM-held identity key (P-256) for hub-to-box mutual TLS or SSH | Adapt | Fabric join, Go daemon, rescue SSH | A copied disk cannot impersonate the box. Use P-256: the speaker found no Ed25519 support in the TPM specifications. Give each box its own key so one box can be revoked alone, as he does with per-machine subkeys. |
| Remote attestation when a box joins the hub | Watch | Fabric, box sessions | Realistic for us because we ship one known image, but it needs an interactive verifier service; plan it after the first signed release. |
| Keep `swtpm` in QEMU tests; add a case for "TPM missing or TPM 1.2" | Take (swtpm already in CI) | QEMU batteries, old x86 PCs | The speaker recommends swtpm with QEMU for testing and calls TPM 1.2 too weak to use. Old PCs may have no TPM 2.0; the install must fall back to the recovery key path cleanly (our note). |
| Do not put passkeys or high-rate signing on the TPM | Not for us | Sign-in, update signing | No user-presence proof on a TPM; too slow for servers. YubiKeys stay the place for release keys. |

## Debian packages, tools and commands named
- swtpm — software TPM 2.0 emulator, usable with QEMU — in Debian (bookworm and trixie, per the talk)
- tpm2-tools — command-line tools to read PCRs and manage TPM objects — in Debian
- gnupg (2.4) — can keep keys in the TPM — the talk says this arrives with trixie
- PKCS#11 TPM library for OpenSSH — lets SSH use a TPM key — in bookworm per the talk (package name not spoken)
- ssh-tpm-agent — SSH agent with TPM keys, written in Go — the talk says not yet in Debian
- OpenSSL TPM2 provider — TPM-backed keys for OpenSSL — presented as usable on Debian
- systemd-cryptenroll — enrols a TPM (or other token) to unlock LUKS — part of systemd in Debian
- systemd-creds — encrypted credentials for services — part of systemd
- dracut — initramfs generator the speaker used for the unlock demo (he did not enjoy it) — in Debian
- clevis, initramfs-tools scripts — older TPM unlock routes — mentioned as alternatives
- IMA — kernel integrity measurement architecture — kernel feature
- QEMU with OVMF — virtual machine and UEFI firmware used for the examples
- Sequoia — OpenPGP implementation; the speaker did not find TPM support in it

## Open questions and things to verify
- Which package provides the SSH PKCS#11 module was not said aloud (our note: likely `libtpm2-pkcs11-1`; verify).
- Whether `ssh-tpm-agent` has entered Debian since the talk.
- The speaker was unsure of several details himself: the exact attestation steps, the AMD firmware TPM random number
  problem, and how GnuPG sets a PCR policy on a key.
- A second elliptic curve and some hash algorithms were named but garbled in the captions (UNCERTAIN).
- Post-quantum TPMs: the talk says vendors are close; check the state before we fix key types for box identity.
- Our own check: how the box behaves on fTPM machines after a firmware update that clears the TPM (our note).

## One line from the talk
"TPMs were where we're at, for better or worse."
