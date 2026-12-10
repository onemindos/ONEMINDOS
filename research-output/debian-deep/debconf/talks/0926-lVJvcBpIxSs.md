<!-- SPDX-License-Identifier: Apache-2.0 -->
# Cryptsetup in Debian: tips, tricks, and future plans

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=lVJvcBpIxSs |
| Event and speaker | DebConf18 (per the archive link in the transcript header); speaker not named in the talk. He says he is on the Debian cryptsetup packaging team, maintains dropbear, and works with a co-maintainer he calls Jonas |
| Length | 44 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — the maintainer's own account of how disk unlock works at early boot in Debian, with clear warnings that apply to our TPM unlock and recovery design |

## The answer first

This talk explains how Debian unlocks encrypted disks during early boot, and where it breaks.
Three points matter for OneMind. Do not copy Debian's internal early-boot unlock scripts, because they change without notice. Anything placed in the initramfs (the small starter system loaded before the real one) is readable by whoever holds the disk unless it is itself protected. And LUKS2 brings a stronger password function and a backup header.
The most useful thing to do: add an automated unlock test for every disk layout we support, because the maintainers say this code breaks badly and their own tests were only half automatic.

## What the talk says

- [00:14] Device mapper is the kernel feature that stacks virtual disks on real ones. It is used for encryption (dm-crypt), integrity checking and LVM (flexible volumes). The example shows two disks, each encrypted, joined into one volume group holding root, var, home and swap.
- [01:59] The kernel does the actual encryption. cryptsetup only reads the header and manages keys. LUKS is the common header format; it records the cipher, the key-derivation function (the slow maths that turns a passphrase into a key) and the key slots. Use LUKS, not headerless "plain" mode, for anything except swap and temporary space.
- [03:29] Debian splits the software into cryptsetup-bin and libcryptsetup (upstream code), installer pieces, and two newer packages that hold Debian's own scripts for reading crypttab (the list of encrypted volumes) and for early-boot unlock. The Debian team is the upstream author of those scripts.
- [05:54] History: dm-crypt arrived in kernel 2.6.4 in 2004; the default cipher mode moved to XTS in 2013; cryptsetup 2.0 with the LUKS2 format came out earlier in the year of the talk; a sprint two months before rewrote the Debian scripts and caused some regressions (heard as "migrations", UNCERTAIN). Upstream planned a 2.1 release that makes LUKS2 the default format, hoped for before the buster freeze.
- [07:47] With systemd, later-boot unlocking is done by systemd's own crypttab reader, not by the Debian scripts. Third parties should never build on Debian's internal initramfs scripts; the rewrite broke several that did.
- [10:10] Remote unlock: the dropbear-initramfs package puts a small SSH server in the initramfs so you can log in and type the passphrase. Its host keys sit unencrypted there, so they must differ from the main system's keys. Old internet recipes for this are racy and can leave a machine unbootable; the team wrote a proper unlock helper that prompts per device without echo.
- [14:12] Clevis and Tang (from Red Hat) unlock automatically over the network without handing the key to a server. They are in Debian and work with dracut, but not with initramfs-tools at the time.
- [15:21] Keyscripts are helper programs whose output is used as the key. Six ship: derive from another volume, GnuPG-encrypted key file, OpenSSL-encrypted key file, kernel keyring cache (one passphrase for many disks), OpenSC smart card, and key file on a removable drive. OpenPGP smart-card support was in review.
- [17:03] systemd does not support keyscripts. The workaround is the `initramfs` option in crypttab to force unlocking early. That workaround stops working if you switch to dracut.
- [18:32] /boot can be encrypted too, because GRUB 2 can open LUKS volumes. The kernel then has to unlock again, so a key file is copied into the initramfs using a key-file pattern setting. The initramfs is world-readable by default, so set a restrictive umask. The speaker uses a second key slot for the key file to make rotation easy.
- [21:47] Device discovery now walks sysfs, so any mix of LVM, RAID, dm-crypt and btrfs works out of the box. ZFS does not, because it exposes nothing there. This change broke the Debian installer at the time (bug open).
- [24:46] The 2016 "hold Enter to get a shell" CVE: the team argues it is not a cryptsetup flaw, since the disks stay locked and the shell comes from initramfs-tools. An earlier mitigation was removed because it caused more trouble than it solved; they now pause briefly after each failed try (heard as "one", likely one second, UNCERTAIN). The speaker suggests a `panic=` kernel argument could make the box reboot instead of opening a shell, which only helps once the whole boot chain is locked down.
- [27:13] Testing is the weak spot: preseeded virtual machines for 20 to 30 layouts, with the passphrase still typed by hand.
- [29:21] Also open: translated and accessible passphrase prompts; a "nuke" passphrase that wipes key slots (carried by Kali, disliked upstream, useless if the attacker copied the header first); and wiping keys from memory on suspend, which works but hangs because the kernel insists on syncing first.
- [32:46] LUKS2: Argon2 (a memory-hard key-derivation function that makes guessing costly), a backup header, and keys held in the kernel keyring out of reach of normal programs. Authenticated encryption with dm-integrity is experimental and not for production.
- [34:15] Why that last feature matters: the usual XTS mode keeps data the same length, so there is no room to store a tamper check. dm-integrity adds per-sector integrity data and allows a random starting value for each write.
- [39:20] Converting LUKS1 to LUKS2 changes only the header. You do not get the backup header, and the old PBKDF2 function stays until you add a new key slot and remove the old one.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Format data volumes as LUKS2 with Argon2 for passphrase and recovery slots | Take (we already do this) | Disk encryption | The repo's data-encryption service creates LUKS2 with a recovery key and a TPM slot (our note). The talk gives the reasons: Argon2 and a backup header. |
| Hook into early boot only through documented interfaces (crypttab options, systemd-cryptenroll); never copy Debian's internal cryptroot scripts | Take | Early boot, TPM unlock | The maintainers say those internals change without notice and have broken third parties. Naming systemd-cryptenroll as the documented route is our note; the talk predates it. |
| Automated unlock test per supported layout in the QEMU battery, with the key fed by a virtual TPM or a scripted console | Take | QEMU batteries T1-T5 | The maintainers call this their biggest gap. We can do it fully unattended with a software TPM. (our note) |
| Treat the initramfs as public: no key files, no shared SSH host keys, restrictive umask if anything secret must go in | Take | Image build, signed boot image | Anything in it is readable from the disk unless the boot image itself is sealed or encrypted. |
| Boot with a `panic=` setting so a failed unlock reboots instead of dropping to a debug shell | Adapt | Kernel command line, kiosk, Secure Boot | The speaker says this is worth doing once the boot chain is signed, which ours is. Keep a signed rescue path for the owner. (our note) |
| Keep a LUKS header backup in the recovery kit, or rely on the LUKS2 backup header | Adapt | Recovery kit | A damaged header loses the whole disk. Freshly formatted LUKS2 has a second header; converted volumes do not. |
| Remote unlock with dropbear-initramfs, or Clevis/Tang network unlock | Watch | Headless worker and leaf boxes | Useful for a box with no TPM and no screen. TPM unlock covers most cases; Tang needs a server on the LAN. (our note) |
| "Nuke" passphrase and wipe-keys-on-suspend | Not for us | Disk encryption | One is not upstream, the other did not work reliably at the time of the talk. |

## Debian packages, tools and commands named

- cryptsetup — transitional package that pulls in the script packages — in Debian.
- cryptsetup-bin — the upstream command-line tools — in Debian.
- libcryptsetup — the upstream library (also used by systemd) — in Debian.
- cryptsetup-run and cryptsetup-initramfs — the two script packages (names not clearly heard, UNCERTAIN) — in Debian.
- dmsetup — low-level device-mapper tool — named.
- dm-crypt, dm-integrity — kernel encryption and integrity modules — kernel features.
- LVM — logical volume manager — named.
- initramfs-tools — Debian's default initramfs builder — in Debian.
- dracut — alternative initramfs builder — named; supported with cryptsetup, per the Q&A.
- dropbear-initramfs — small SSH server inside the initramfs — in Debian.
- clevis, tang — automatic network-bound unlock — in Debian, per the talk.
- GRUB 2 — boot loader that can open LUKS volumes — named.
- Keyscripts: decrypt_derived, decrypt_gnupg, decrypt_ssl, decrypt_keyctl, decrypt_opensc, passdev — shipped with the Debian packages.
- Plymouth — boot splash that also handles passphrase prompts — named in Q&A.
- `cryptsetup convert --type luks2` — converts a LUKS1 header — named.
- `panic=` kernel argument — reboot instead of debug shell (exact value garbled, UNCERTAIN).
- Argon2, PBKDF2 — key-derivation functions — named.

## Open questions and things to verify

- The talk is from the buster cycle. LUKS2 is now the default, and GRUB's LUKS2 and Argon2 support has changed since; check Debian 13 before relying on encrypted /boot. (our note)
- systemd now has its own TPM, FIDO2 and recovery-key enrolment (systemd-cryptenroll), which the talk predates. That is the path our repo uses. (our note)
- Our repo notes an open question about initramfs-tools versus a systemd-based initrd for boot measurements. This talk shows the same split from the cryptsetup side: features differ between the two builders. Decide once, then test. (our note)
- The CVE number was garbled; it is most likely CVE-2016-4484 (UNCERTAIN).
- Whether the kernel-keyring option is on by default for LUKS2 was stated loosely in the Q&A (UNCERTAIN).
- The installer bug and the suspend bug described may be long fixed; not checked here.

## One line from the talk

"When things break, they break quite badly."
