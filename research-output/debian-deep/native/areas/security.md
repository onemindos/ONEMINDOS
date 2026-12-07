# Security, privacy and identity: what Debian 13 gives OneMind natively

Area study for the native-packages research. Written 2026-12-07. Package names, versions, sections and sizes come from the shared Debian index (trixie, trixie-backports, forky; fetched 2026-12-07). Licences come from each source package's `debian/copyright` on sources.debian.org. This is research, not legal advice (said once, here). Sizes are Installed-Size of the package itself, not counting dependencies, unless a line says so.

## (a) Answer first: what Debian 13 gives us here

1. Almost the whole classic Linux defence toolbox is in Debian 13 `main` (free software): audit logging, USB device blocking, brute-force banning, file-integrity checks, rootkit scans, antivirus, a vulnerability checker.
2. Everything for the owner's own hardware keys is there too (FIDO2 and YubiKey tools), smart cards, `age`, GnuPG, Sequoia (`sq`), `pass`, KeePassXC, Shamir secret sharing, TPM2 tools and Clevis/Tang for sealing a disk key.
3. Secure Boot signing tools (`sbsigntool`, `efitools`, `mokutil`, `systemd-ukify`) are native, so "sovereign mode" (D-019) needs no outside tool.
4. Our image already carries only 7 of these (`apparmor`, `nftables`, `cryptsetup-bin`, `systemd-cryptsetup`, `tpm2-tools`, `fido2-tools`, `openssh-server`). The gaps that matter are auditd, usbguard, debsums, debsecan and `libpam-u2f`, about 2 MB in total.
5. Missing from Debian 13: secret managers and platforms people expect (SOPS, Vault/OpenBao, Vaultwarden, Wazuh, osquery, Falco, Trivy, VeraCrypt, `sbctl`, step-ca). Each has a native stand-in or a vendor path in (e).

New to this? A **kit** is a named set of packages an owner can add. **MAC** (AppArmor, SELinux) = rules that limit what a program may touch even if it is hacked. **TPM** = a chip that holds keys inside the machine. **FIDO2 / passkey** = a hardware or phone key that proves who you are with no password to steal.

## What we already do (so we do not rebuild it)

| Already in the repo | Where | Note |
|---|---|---|
| AppArmor profiles for our own services (`onemindd`, `onemind-gateway`, `onemind-host`, firewall reader, setup helper), compiled at image build | `os/rootfs/layers/onemind/etc/apparmor.d/`, Containerfile | Package `apparmor` only; no `apparmor-utils` on the box |
| nftables firewall units and a read-only firewall view | `onemind-firewall*.service`, `core/onemind_core/hostfw.py` | `nftables` is in the image; no ufw/firewalld (right: ours is the owner of the rules) |
| Disk encryption story (LUKS2 + TPM, sealed to Secure Boot state) | `core/onemind_core/diskcrypt.py`, `data_encrypt.py`, D-020 | `cryptsetup-bin`, `systemd-cryptsetup`, `tpm2-tools` in the image |
| Gateway audit log and approvals | `core/onemind_core/audit.py`, `auditread.py`, `actions.py` | This is OneMind's own "who asked, who approved" log; it is not the kernel audit log |
| Signed-only sysext/confext (tool packs) | `os/rootfs/layers/base/usr/lib/systemd/system/systemd-sysext.service.d/` | The delivery road for kits; root is `ro` but not yet verity-hashed (D-019 notes, audit item 10) |
| Key ceremony, sign-in keys, passkeys (Kanidm, D-030/D-034) | `os/secureboot/`, D-031, `dashboard/src/screens/settings-pages/sign-in-keys.ts` | `fido2-tools` in the image; YubiKey steps still UNVERIFIED until the rehearsal |
| App risk: KEV list, VEX, image scans | `core/onemind_core/vexkev.py`, `scan.py` | Uses Trivy, which is not in Debian 13 (see (e)) |

## (b) Add to the base image (small, useful on every box)

Direct size only. "Dependencies" are extra, listed under the table.

| Package | Version | Component | Size MB | Licence | What it gives a OneMind box |
|---|---|---|---|---|---|
| `auditd` | 1:4.0.2-2+deb13u1 | main | 0.73 | GPL-2 (libs LGPL-2.1) | Kernel audit trail: logins, `sudo`, file and key changes, written where the owner cannot be fooled by a hacked app. Feeds a "Security events" list |
| `usbguard` | 1.1.3+ds-3 | main | 0.57 | GPL-2+ (some files GPL-3+) | Blocks unknown USB devices until a human allows them. Stops a "rubber ducky" stick typing commands. Fits "AI never actuates physical things" |
| `apparmor-utils` | 4.1.0-1 | main | 0.55 | GPL-2 family (LGPL-2.1+ libs) | `aa-status`, `aa-logprof`, `aa-complain`: lets our health check prove every OneMind profile is enforcing |
| `debsums` | 3.0.2.3 | main | 0.10 | GPL-2+ | Checks installed files against Debian's checksums. Cheap "has anything under /usr been changed" check. Depends on dpkg's `.md5sums` files being kept in the image: UNVERIFIED |
| `debsecan` | 0.4.20.1 | main | 0.11 | GPL-2+ | Lists known CVEs in installed Debian packages. Needs the Debian security tracker data, so offline boxes need the signed-catalogue feed (see (h)) |
| `debian-security-support` | 1:13+2026.01.04 | main | 0.16 | GPL-2.0-only / GPL-3.0+ | Says which installed packages Debian no longer patches. Honest "end of support" line on the Updates screen |
| `libpam-u2f` | 1.4.0-1 | main | 0.09 | BSD-2-clause / GPL-2+ / GPL-3+ | Lets a FIDO2 key unlock `sudo` and the rescue console login. Pairs with `fido2-tools` already in the image. This is the YubiKey path for console sign-in (D-008 today uses an owner token) |
| `age` | 1.2.1-1+b5 | main | 6.66 | BSD-3-clause | One-command file encryption with simple keys. Good for recovery kit files and backup bundles. Not a replacement for restic's own encryption |

Total about 9.0 MB direct. Dependencies to expect: `libusbguard1` 1.54 (usbguard), `libauparse0t64` 0.18 (auditd), `python3-apt` (debsecan; not sized). Do not count on `Recommends`: the image installs with Recommends off, and Recommends once turned 1.9 MB into 425 MB (note in `debian-common.txt`).

Not recommended for the base image, and why: `fail2ban` and `sshguard` (SSH is behind the firewall and the mesh; put in the Box Guard kit); `clamav` (20 MB plus 21 MB library, and signatures need updating from outside); `selinux-*` (see (e)); `firejail` (a second sandbox system next to AppArmor, k3s and bubblewrap).

## (c) Kits for this area

Sizes are `q.py size` totals (direct packages, installed). "Tool pack" = signed systemd-sysext/confext image; a tool pack carries `/usr` only, so anything that needs a service user or `/etc` (usbguard, fail2ban, auditd rules) needs a matching signed confext or base-image config.

### Kit 1: Box Guard (watch the box and notice trouble)

| Package | Version | Size MB | Licence | Role |
|---|---|---|---|---|
| `usbguard` | 1.1.3+ds-3 | 0.57 | GPL-2+ | USB allow/deny policy (also in (b)) |
| `auditd` | 1:4.0.2-2+deb13u1 | 0.73 | GPL-2 | Kernel audit trail (also in (b)) |
| `fail2ban` | 1.1.0-8 | 2.14 | GPL-2 (or later: UNVERIFIED) | Bans addresses that guess passwords. Needs `python3-systemd` 0.21 to read the journal |
| `aide` | 0.19.1-2+deb13u6 | 0.32 | GPL-2+ | File-integrity baseline for `/etc` overlays and `/data` config (the read-only root is better protected by verity once D-019's item 10 lands). `aide-common` 0.51 needed |
| `debsums` | 3.0.2.3 | 0.10 | GPL-2+ | Package-file check |
| `lynis` | 3.1.4-1 | 1.67 | GPL-3+ | One-shot hardening report with a score. Owner-readable summary for the Security screen |
| `debsecan` | 0.4.20.1 | 0.11 | GPL-2+ | CVE list for Debian packages |
| `debian-security-support` | 1:13+2026.01.04 | 0.16 | GPL-2.0-only / 3.0+ | End-of-support check |
| `apparmor-utils` | 4.1.0-1 | 0.55 | GPL-2 | Profile tools |
| `apparmor-profiles` | 4.1.0-1 | 0.36 | GPL-2 family | Debian's ready-made profiles, marked experimental by Debian: use as examples, enforce only after testing in the lab ring |

Total 6.71 MB direct (about 9 MB with `libusbguard1`, `aide-common`, `python3-systemd`, `libauparse0t64`). Licences: all GPL family, no AGPL. Delivery: usbguard, auditd, apparmor-utils, debsums, debsecan, debian-security-support go in the base image (see (b)); fail2ban, aide, lynis, apparmor-profiles as a signed tool pack plus confext.

### Kit 2: Owner Keys and Vault (identity that the owner holds)

| Package | Version | Size MB | Licence | Role |
|---|---|---|---|---|
| `libpam-u2f` | 1.4.0-1 | 0.09 | BSD-2 / GPL-2+ | FIDO2 key for console, `sudo` |
| `yubikey-manager` | 5.6.1+repack1-1 | 0.28 | BSD-2-clause / Apache-2.0 | `ykman`: set PINs, list keys. Needs `pcscd`, `python3-fido2` |
| `yubico-piv-tool` | 2.7.1-1 | 0.13 | UNVERIFIED (not fetched) | The PIV slots the D-031 ceremony may use |
| `pcscd` | 2.3.3-1 | 0.23 | BSD-3 / ISC / MIT / GPL-3+ | Smart-card daemon |
| `scdaemon` | 2.4.7-21+deb13u1+b5 | 1.00 | GPL-3+ | GnuPG smart-card support |
| `opensc` | 0.26.1-2 | 1.82 | LGPL-2.1+ | Smart cards, PKCS#11 |
| `gnupg` | 2.4.7-21+deb13u1 | 0.46 | GPL-3+ | OpenPGP and S/MIME (Debian's own tools verify with `gpgv`) |
| `sq` | 1.3.1-2+b2 | 21.85 | LGPL-2.0+ / GPL-2.0+ | Sequoia OpenPGP: modern signing and verifying; Debian's `gpg-sq` can stand in for `gpg` |
| `age` | 1.2.1-1+b5 | 6.66 | BSD-3-clause | Simple encryption (also in (b)) |
| `pass` | 1.7.4-7 | 0.12 | GPL-2+ / GPL-3+ | Shell password store on GnuPG; good for the CLI and agents |
| `keepassxc-full` | 2.7.10+dfsg1-1 | 31.70 | GPL-2 or GPL-3 (plus LGPL, Expat, CC0, OFL parts) | Desktop password manager; imports/exports the open KDBX file, no account |
| `ssss` | 0.5-5 | 0.09 | GPL-2+ | Shamir secret sharing: split a recovery key into N pieces, any K rebuild it |
| `libgfshare-bin` | 2.0.0-7 | 0.05 | UNVERIFIED (not fetched) | Alternative secret sharing for files |
| `oathtool` | 2.6.12-1 | 0.09 | UNVERIFIED (not fetched) | Make or check 6-digit authenticator codes (D-034) from the CLI |

Total 64.57 MB direct; 11.02 MB without `keepassxc-full` and `sq`. Licences: GPL-3+ for gnupg and scdaemon (we only run them as programs, we do not link them into the gateway); everything else permissive or LGPL/GPL. Delivery: two parts. (1) "Keys core" (everything except KeePassXC and `sq`) as a signed tool pack, loaded for the ceremony and for recovery. (2) KeePassXC as part of the desktop kit (Debian package into the desktop layer; its 31.7 MB includes Qt).

### Kit 3: Sovereign Boot and TPM (the owner's keys under the box)

| Package | Version | Size MB | Licence | Role |
|---|---|---|---|---|
| `sbsigntool` | 0.9.4-3.2+deb13u1 | 0.39 | GPL-3+ with OpenSSL exception | Sign boot files (UKIs) |
| `efitools` | 1.9.2-3.5 | 1.00 | GPL-2+ / LGPL-2.1+ | Make and enrol PK/KEK/db keys |
| `mokutil` | 0.7.2-1 | 0.08 | GPL-3+ with OpenSSL exception | Machine-owner keys (shim path) |
| `systemd-ukify` | 257.13-1~deb13u1 | 0.17 | LGPL-2.1+ | Build Unified Kernel Images |
| `tpm2-tools` | 5.7-1 | 1.72 | BSD-3-clause / GPL-3 | Already in image |
| `clevis`, `clevis-luks`, `clevis-tpm2` | 20-1 | 0.09 / 0.10 / 0.03 | GPL-3.0+ with OpenSSL exception | Seal a disk key to the TPM or to a Tang server |
| `tang` | 15-2 | 0.02 | GPL-3.0+ | A second box on the mesh can release the disk key only while it is home ("network-bound unlock") |
| `cryptsetup-nuke-password` | 8 | 0.07 | UNVERIFIED (not fetched) | A "panic" password at the unlock prompt that erases the LUKS keys. Destructive: needs the D-027 human-approval path and a loud warning |

Total 3.67 MB direct (1.95 MB new, since `tpm2-tools` is already in). Licences: GPL-3 family with OpenSSL exceptions; fine as stand-alone programs. Delivery: signed tool pack, loaded only in "sovereign mode" or the ceremony laptop's rescue image. `swtpm` (0.07, CPL-1.0, plus `libtpms0` 0.95) stays CI-only, as now.

### Kit 4: Rescue, Wipe and Scan (when a disk is stolen, sold or sick)

| Package | Version | Size MB | Licence | Role |
|---|---|---|---|---|
| `nwipe` | 0.38-1.1 | 0.48 | GPL-2 / BSD-3 | Securely erase whole disks (note: SSD/NVMe wipe is better done with `nvme-cli` sanitize, already in image) |
| `secure-delete` | 3.1-12 | 0.19 | GPL-2 | Wipe single files and free space (weak on SSD, flash and btrfs copy-on-write: say so in the UI) |
| `testdisk` | 7.2-0.1 | 1.46 | GPL-2 or later | Recover partitions and files (includes PhotoRec) |
| `gddrescue` | 1.29-1 | 0.46 | GPL-2+ | Copy data off failing disks |
| `foremost` | 1.5.7-11+b2 | 0.10 | GPL-2+ | Carve deleted files |
| `sleuthkit` | 4.12.1+dfsg-3 | 1.68 | mix: Apache-2.0, GPL-2+, CPL-1.0, IBM-PL-1.0, BSD-3 | Forensic disk analysis |
| `yara` | 4.5.2-1 | 0.08 | BSD-3-clause / Apache-2.0 | Pattern matching for suspicious files |
| `rkhunter`, `chkrootkit`, `unhide` | 1.4.6-13 / 0.58b-5+b8 / 20240510-2 | 1.05 / 0.94 / 0.17 | GPL-2+ / BSD-2, GPL-2+ / UNVERIFIED | Rootkit and hidden-process checks. Low value on a read-only image; useful on a box you did not build |
| `clamav` (+ `clamav-freshclam`, `clamav-cvdupdate`) | 1.4.6+dfsg-1~deb13u1 | 19.87 (plus `libclamav12` 21.42) | GPL-2+ and others (Apache-2.0-Expat, BSD, Zlib, ISC, LGPL-2.1) | Antivirus. Useful for scanning Files shared with Windows people. Signature databases come from outside: see (g) |

Total 26.48 MB direct (about 48 MB with `libclamav12`). Delivery: the **rescue image** (`onemind-rescue.service` exists) and an offline pack on USB, not the daily base. ClamAV, rkhunter, chkrootkit as optional app-container or tool pack.

### Optional, not kits (privacy network; owner turns on)

| Package | Version | Size MB | Licence | Note |
|---|---|---|---|---|
| `tor` | 0.4.9.15-0+deb13u1 | 5.78 | BSD-3-clause | Outgoing anonymity and onion services. Backports has an older 0.4.9.11 (trap) |
| `torsocks`, `nyx`, `obfs4proxy` | 2.5.0 / 2.1.0 / 0.0.14 | 0.06 / 0.29 / 6.51 | UNVERIFIED | Helpers; obfs4 is for places that block Tor |
| `onionshare` | 2.6.3-1+deb13u2 | 3.16 | GPL-3.0+ | Share a file over Tor with no account |
| `dnscrypt-proxy` | 2.1.8+ds1-1+b4 | 12.08 | ISC / GPL-2+ | Encrypted DNS. Only useful when the box is online; sovereign default is the router or local resolver |
| `opensnitch` | 1.6.9-3 | 14.46 | GPL-3.0+ (FTL font part) | Per-app outbound prompts. Desktop only; clashes with our own firewall owner unit, so lab first |
| `suricata` | 1:7.0.10-1+deb13u4 | 9.54 | GPL-2 (MIT/Apache parts) | Network intrusion detection. Heavy; a camera/IoT-fleet option, not default |

Delivery: app container (Market) or signed tool pack. None goes in the base image.

## (d) Coming in Debian 14 ("forky") or backports

Forky has newer versions of nearly everything above. The ones that change what we can do:

| Package | Trixie | Forky | Why it matters |
|---|---|---|---|
| `rage` | not in trixie | 0.12.1-1 (6.59 MB) | Rust `age` that supports plugins (YubiKey-held age keys come through plugins; `age-plugin-yubikey` itself is not in any suite) |
| `grype`, `syft` | not in trixie | 0.122.1+ds1-1 (93.10 MB), 1.57.2-1 (89.84 MB) | Native vulnerability scanner and SBOM maker: a possible Debian-native partner or stand-in for Trivy |
| `notation` | not in trixie | 1.3.2-2 | Container-image signing (alongside `cosign` 2.5.0-2 which Debian 13 already has, 68.43 MB, Apache-2.0) |
| `usbguard` | 1.1.3+ds-3 | 1.1.4+ds-11 | Small fixes |
| `auditd` | 1:4.0.2 | 1:4.2.1-1.3 | Newer audit rules and plugins |
| `apparmor` | 4.1.0-1 | 5.0.2-8 | AppArmor 5 series |
| `cryptsetup-bin` | 2.7.5-2 | 2.8.9-1 (3.27 MB) | Newer LUKS features |
| `tpm2-tools` | 5.7-1 | 5.8-1 | Minor |
| `fido2-tools` / `libfido2-1` | 1.15.0 | 1.17.0-2 | Newer FIDO2 |
| `sq` | 1.3.1-2 | 1.4.1-2 | Newer Sequoia |
| `age` | 1.2.1-1 | 1.3.2-1 (25.58 MB, almost four times larger) | Size trap: check before moving |
| `keepassxc-full` | 2.7.10 | 2.8.0 | Newer app |
| `systemd-ukify` | 257.13 | 262.2-1 | Newer boot tooling (matches a newer systemd, so keep versions together) |
| `lynis` | 3.1.4 | 3.1.7-1 | Newer rules |

Trixie-backports (checked): none of the packages in the kits above is there except three: `gocryptfs` 2.6.1-1~bpo13+1 (newer than trixie's 2.5.1), `suricata` 8.0.8-1~bpo13+2 (major version jump from 7.0.10), and `tor` 0.4.9.11-1~bpo13+1 (older than trixie's 0.4.9.15: do not use). Other security-flavoured backports exist but are not recommended here: `openssh-server` 1:10.6p2 (our image already carries openssh-server, so a newer one is a choice to make deliberately), `kernel-hardening-checker`, `passwdqc`, `foomuuri` (an nftables front end that would clash with our own firewall units). Backports are not covered by the Debian security team in the same way as `main`: UNVERIFIED; treat as lab-only.

## (e) Not in Debian 13: what people expect, and our path

| Expected | In Debian 13? | Native stand-in | Our path |
|---|---|---|---|
| SOPS (secrets in git) | No (not in any suite) | `age` + `gnupg` or `sq` | Our own gateway secret store (`appsecrets`) already exists; use `age` for kit files |
| HashiCorp Vault / OpenBao | No | `pass`, gateway secret store | Container later if an app needs it; OpenBao is MPL-2.0 (UNVERIFIED), Vault is BSL: not open, skip |
| Vaultwarden / Bitwarden server | No | KeePassXC file + sync | Container (Vaultwarden is AGPL-3, UNVERIFIED: flag before bundling) |
| `sbctl` (Secure Boot helper) | No | `sbsigntool` + `efitools` + `systemd-ukify` + `mokutil` | Our own signing scripts in `os/secureboot/` (D-019) |
| step-ca / step-cli | No | `easy-rsa` 3.2.2-1, `mkcert` 1.4.4-1 (dev use) | Our own box CA (`core/onemind_core/ca.py`) |
| Wazuh, osquery, Falco, Zeek, Snort | No (Falco only has `falcosecurity-scap-dkms`, its kernel driver) | `auditd` + `aide` + `suricata` | Container / vendor repo only if a business customer asks |
| Trivy | No (Debian 13 has only its DB library) | `grype`, `syft` (forky only) | Vendored static binary today (how: check `imagescan.py`: UNVERIFIED); revisit when grype lands |
| VeraCrypt | No | LUKS via `cryptsetup`; cryptsetup can open VeraCrypt volumes (UNVERIFIED) | Not needed for the box; for owner imports use `cryptsetup` |
| Kanidm (identity, D-030) | No | `sssd` family (`sssd-passkey`) exists but is a different design | Vendor build, as planned in D-030 |
| Tailscale / Headscale | No | `wireguard-tools` 1.0.20210914-3 | Our own build (`build-tailscale.sh`, `onemind-headscale.service`) |
| `age-plugin-yubikey` | No | `yubikey-manager`, `yubico-piv-tool` | Rebuild from source later, or use `rage` plugins once Debian 14 lands |
| Authelia, Keycloak | No | n/a | Kanidm is our choice; skip |
| Cryptomator | No | `gocryptfs` 2.5.1-2+b1, `cryfs` 0.11.4-3 | Native is fine |
| SELinux as our MAC | In Debian (`selinux-policy-default` 2:2.20250213-13~deb13u1, 4.45 MB) but Debian's default is AppArmor | n/a | Stay on AppArmor (D-007 stack, profiles written). SELinux belongs to the RHEL-family industrial image in year 2 |

## (f) Name traps

| Looks like | Really is |
|---|---|
| `passage` | A game about life, not an `age`-based password manager |
| `passenger` | A web application server |
| `sq` | Sequoia OpenPGP, not SQL (SQL tools are `sqlite3`, `sqlcipher`) |
| `gnupg2`, `gnupg-agent` | Empty transitional packages; install `gnupg` |
| `keepassxc`, `keepassx` | Empty transitional packages; the real ones are `keepassxc-full` or `keepassxc-minimal` |
| `aide-dynamic`, `clamav-docs`, `libu2f-udev`, `pass-extension-otp` | Transitional or docs stubs |
| `lsm` | A link connectivity monitor (transitional package), not a Linux Security Module |
| `libpam-yubico` | YubiKey one-time-code login; for FIDO2 keys use `libpam-u2f` |
| `u2f-host`, `libu2f-host0` | Old U2F-only tools; FIDO2 tools are `fido2-tools` |
| `falcosecurity-scap-dkms` | Only Falco's kernel driver, not Falco |
| `apparmor-profiles` | Marked experimental by Debian; `apparmor-profiles-extra` is a different set |
| `crowdsec` 1.4.6-10 | Very old for what upstream calls a modern product, 130.94 MB installed, plus bouncers; UNVERIFIED how current it is. Not in the forky index we queried |
| `tiger` | A security audit suite, not a text tool |
| `forensics-all`, `forensics-extra`, `forensics-full` | Debian Forensics metapackages that pull in dozens of tools; do not install |
| `tor` in backports | Older (0.4.9.11) than trixie's 0.4.9.15 |

## (g) Licence flags for this area

Licences were taken from `debian/copyright` in the trixie source packages; the eight most important (audit, usbguard, pam-u2f, age, sbsigntool, gnupg2, clevis, aide, apparmor, keepassxc) were re-read on 2026-12-07; the rest were not re-read. None showed an AGPL or non-free licence in the main packages (`clamav-testfiles-rar` is non-free). The list below is what a product lawyer would still ask about.

| Item | Flag |
|---|---|
| GPL-3 tools with OpenSSL exceptions (`sbsigntool`, `mokutil`, `clevis`, `gnupg`, `scdaemon`) | Fine if run as separate programs. Do not link their code into the Apache-2.0 gateway or Go daemon |
| `sleuthkit` | Contains CPL-1.0 and IBM-PL-1.0 parts (weak copyleft, not GPL-compatible in every combination). Ship as its own tool, not combined |
| `swtpm` (CPL-1.0) | CI only, as today |
| `clamav` | Code is GPL-2 with permissive parts. Debian's "+dfsg" source strips the unrar code, whose licence is not free (expected from the suffix; UNVERIFIED), and `clamav-testfiles-rar` is `non-free`. The **signature databases** come from Cisco's mirrors through `freshclam`: an outside service (breaks "no outside account, works offline") and their terms were not checked. Offline option: `clamav-cvdupdate` mirror inside the household, or a signed offline pack |
| `debsecan` | Needs the Debian security tracker data online; offline needs the signed feed |
| `opensnitch` | GPL-3.0+ with a FreeType-license part (FTL): fine, notice required |
| `tor` | BSD-3-clause; legal issues are about use, not licence. Document it as an owner choice |
| `keepassxc-full` | GPL-2 or GPL-3 with LGPL, Expat, CC0 and SIL-OFL parts: normal, needs a notices file |
| `vaultwarden` (not in Debian) | AGPL-3 (UNVERIFIED): flag before any bundle |
| `cosign` (Apache-2.0), `rekor` (Apache-2.0), `age` (BSD-3), `mkcert` (BSD-3) | Clean for a combined product |
| `ssg-debian` / SCAP Security Guide (BSD-3, GPL-2+) | Compliance profiles content. `ssg-debderived` is 151.56 MB installed; `ssg-debian` is 49.09 MB: size trap |
| Patent-encumbered codecs, "research only" model licences | None in this area |

## (h) How it plugs into OneMind

| Package(s) | OneMind feature that uses it | Front-end screen or control needed |
|---|---|---|
| `auditd` | A new read-only reader beside `auditread.py`, exposed like `onemind-firewall-read@.service` (socket-activated, AppArmor-confined, answers JSON). The gateway's own log stays the source of "who approved what"; kernel audit adds "what actually ran" | Activity screen: a "Security events" tab (logins, `sudo`, USB, changed files) in plain words |
| `usbguard` | `onemind-host` helper plus a gateway route `usb.allow` / `usb.block`, treated as a physical-adjacent action: human approval, never an AI or SDK call (D-027) | Devices screen: "New USB device: allow / keep blocked / always block". Safe default: block new storage and keyboards until the owner allows; keep the box's own console keyboard working (`hostkeyboard.py` exists) |
| `apparmor-utils` | Health check shows "x of y OneMind profiles enforcing" | Health / Security screen row |
| `debsums`, `aide` | A scheduled check; results into the audit log and the Security screen | Security screen: "Files unchanged since last update: yes/no" with an offered "what changed" list |
| `debsecan`, `debian-security-support` | Next to KEV/VEX in `vexkev.py` and `scan.py`; same signed-catalogue feed brings the tracker data offline | Updates screen: "N known issues, M packages past end of support" |
| `libpam-u2f`, `fido2-tools`, `yubikey-manager` | Rescue console sign-in (extends D-008), `sudo` at the box, ceremony helper (D-031) | Settings > Sign-in keys: "Add a security key", already at `sign-in-keys.ts`; add "use for console" toggle |
| `age`, `ssss`, `sq`, `gnupg` | Recovery kit (the recovery decision in DECISIONS.md): split the recovery key among contacts (`ssss`), encrypt the kit file (`age`), sign release files (`sq`/`gpg`) | Recovery settings: "Split this key among people you trust (3 of 5)" |
| `pass`, `keepassxc-full` | Desktop app set; the gateway already has its own `appsecrets` store, so these are for the owner's personal logins | A "Passwords" entry in the app launcher; Vault screen exists (`screens/vault`) |
| `sbsigntool`, `efitools`, `systemd-ukify`, `clevis-tpm2`, `tang` | Sovereign mode (D-019): replace the Secure Boot keys, rebuild signed UKIs; `diskcrypt.py` explains the result | Settings > Security > "Take over Secure Boot keys" with the recovery key prompt; "Unlock the disk only when another OneMind box is home (Tang)" as an advanced option |
| `nwipe`, `nvme-cli` | Factory reset / sell the box (decision: fast wipe) | Storage > "Erase this disk" with L2 approval; honest line that SSD wipes use device sanitize |
| `clamav`, `yara` | Optional Files scanner for shared folders | Files > "Scan this folder" button, off by default |
| `tor`, `onionshare` | Optional Market app | App page only |

## (i) Five ordered next steps

1. **Add the eight small packages in (b)** to `os/rootfs/packages/debian-common.txt` (auditd, usbguard, apparmor-utils, debsums, debsecan, debian-security-support, libpam-u2f, age), with `--no-install-recommends`, and measure the real image growth against the 2 MB estimate. Prove debsums works on the read-only image first.
2. **Ship usbguard safely**: a default policy that keeps the console keyboard and the setup flow working, one read-only helper in the pattern of `onemind-firewall-read`, one AppArmor profile, and a lab-ring test with a throwaway USB device. No front end until the policy survives a reboot test.
3. **Wire auditd and aide into the Security screen**: a small reader helper, a handful of fixed audit rules (logins, `sudo`, USB, changes under `/etc` and `/data` config), and a "Security events" tab. This is the first visible benefit for Zeus.
4. **Build Kit 3 as the first signed tool pack** (`sbsigntool`, `efitools`, `systemd-ukify`, `clevis-tpm2`, `tang`) through the existing sysext-guard road, and use it for the ceremony rehearsal and sovereign mode. Decide there how a tool pack gets its `/etc` pieces (confext).
5. **Decide the vulnerability story**: write one page choosing between today's vendored Trivy and Debian's `grype`/`syft` (forky), and wire `debsecan` next to KEV/VEX. Then build Kit 2 ("Keys core") and the Shamir split of the recovery key (`ssss`). Hand the front-end items in (h) to the Codex lanes as separate issues.

Open questions for Zeus (decisions, not mine): whether the first recovery-kit split uses 3-of-5 contacts; whether USB blocking is on by default for new boxes; whether we offer ClamAV at all given its outside signature feed.

Checked against the Debian 13 index: 118 packages checked, 8 corrected.
