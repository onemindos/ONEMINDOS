<!-- SPDX-License-Identifier: Apache-2.0 -->
# The OneMind OS engineering standard: what a production appliance OS must have, and where we stand

**Asked by:** the founder, 2026-12-02 ("no more massive fix waves — find every remaining gap now"; produce one "OS engineering standard" checklist, each row have / gap / fix now / with Lane S / later, and save it as a founder note).
**Status:** founder-requested learning entry. It reopens no decision. D-007 (Debian 13 base), D-019 (Secure Boot with signed UKIs, scheduled as Lane S by the founder on 2026-12-02), D-020 (encryption by default) and D-031 (sole key holder, 3 YubiKeys) stay as they are.
**Serves:** D-007, D-010, D-019, D-020, D-031; IMG-01 ([#148](https://github.com/onemindos/ONEMINDOS/issues/148)), REL-01 ([#153](https://github.com/onemindos/ONEMINDOS/issues/153)), BAK-02 ([#163](https://github.com/onemindos/ONEMINDOS/issues/163)); the gate before the first signed release.
**Sources:** the joined branch `train/lanes-all` at `1d1c1784`, read on 2026-12-02 (file paths below); the first final review (nine reviewers, reports rv1 to rv9); the Secure Boot sizing pass; the open fix PRs #1604 to #1615; the three "final review 2" fix branches. The rows about Home Assistant OS, Fedora CoreOS and Ubuntu Core come from general knowledge and were **not** checked against their sources for this note: all of them are UNVERIFIED. Nothing here was booted. A row marked Have means the code and the CI tests exist, not that it was proven on the Dell.

---

## 1. How to read this note

An **appliance OS** is an operating system that runs one product and that the owner never has to administer. Home Assistant OS, a router's firmware and a NAS's OS are appliance OSes. The owner switches it on, and it keeps itself patched, healthy and recoverable for years.

**Immutable** means the OS files (the **root**, the `/` filesystem) are read-only and are replaced as a whole by an update, never changed file by file. The owner's data lives on a separate, writable disk area (`/data` for us).

Each row below is one thing a production appliance OS must have. Each row has a mark:

| Mark | Meaning |
|---|---|
| **Have** | Built, wired in and tested in CI. Small leftovers may exist. |
| **Partly** | Some of it is built. A named piece is missing or wrong. |
| **Gap** | Not built in the image we will sign, or not built at all. |

And a "when":

| When | Meaning |
|---|---|
| **Fix now** | An open PR (#1604 to #1615) or a "final review 2" branch already takes it. The branches are `codex/fr2-os-upkeep-a` (A), `codex/fr2-os-upkeep-b` (B) and `codex/fr2-signing-upkeep` (S2, stacked on #1611). On 2026-12-02 they were still being built; read their PRs for what actually landed. |
| **Lane S** | The full Secure Boot path, 13 to 16 PRs, scheduled by the founder after the cluster move. One key ceremony then makes every key. |
| **Later** | Needed, but not before the first signed image. **No PR exists** unless one is named. |

Finding IDs (OS-xx, F-xx, S-xx, T-xx) point to the first review's reports. OS = OS and Debian (rv7), F = signing (rv8), S = security (rv6), T = tests, CI and docs (rv9).

## 2. How the big three do it (for comparison)

All of this column is UNVERIFIED (from knowledge, not checked in their sources for this note).

| Topic | Home Assistant OS | Fedora CoreOS / bootc | Ubuntu Core | OneMind OS |
|---|---|---|---|---|
| How the OS is replaced | RAUC A/B partitions | ostree deployments (two trees side by side) | snaps; A/B "try" boot for kernel and base | RAUC A/B partitions |
| Root filesystem | read-only squashfs/erofs | read-only, composefs in progress | read-only squashfs snaps | read-only ext4, **not verified** |
| Secure Boot | off by default | on through shim | on, own keys, part of the model | built, off in the first image (Lane S) |
| Disk encryption | none by default | opt-in (Ignition, TPM via Clevis) | TPM full-disk encryption sealed to Secure Boot measurements | LUKS2 by default, TPM PCR 7 |
| Health check after update | yes, fallback to old slot | greenboot (IoT); Zincati waits | snapd reverts a failed try | health gate with trial, mark-good, mark-bad |
| Update trust | signed RAUC bundles | signed ostree commits, update graph (Cincinnati) | signed snap assertions | TUF metadata plus signed RAUC bundles |
| Channels | stable, beta, dev | stable, testing, next | stable, candidate, beta, edge | security (built), stable (not published) |
| App isolation | Docker containers (add-ons) | podman / containers, SELinux | snap confinement, AppArmor | k3s pods, Pod Security "restricted", NetworkPolicy |
| Recovery when the OS will not boot | fall back to the other slot; reinstall | roll back to the previous deployment from the boot menu | a separate recovery system on its own partition | fall back to the other slot; installer stick |

The lesson: **nobody has everything.** HAOS skips Secure Boot and encryption. Ubuntu Core has the strongest chain of trust and a real recovery system. Fedora has the best update graph and SELinux. Our update gating and default encryption are already ahead of HAOS (rv7, closing paragraph; also UNVERIFIED in detail). Our weakest links are the boot chain, root verification and rescue when both slots fail.

## 3. The standard, row by row

### Part A: the chain of trust (who may run code on the box)

| # | A production appliance OS must have | OneMind today (evidence) | Mark | When |
|---|---|---|---|---|
| 1 | **Secure Boot**: the firmware runs only boot files the vendor signed. | The signed-UKI route is built and its QEMU tests SB1 to SB7 pass on nightlies. But the x86 board ships `route: grub-efi` (`os/boards/x86_64-efi/board.yaml:5`) and `os/assemble/release-image.sh:22` refuses `SECUREBOOT=1`. The CI step cannot fail today (T1). | **Gap** (in the signed image) | T1 blocking: #1607. Route, release signing, installer enrolment: **Lane S**. |
| 2 | **Verified root (dm-verity)**: every block of the OS is checked against a signed hash, so a changed file is caught. | Root slots are plain ext4 (`os/rauc/system.conf.in:21,26`). Root can remount it read-write and the change survives until the next update (OS-08). System extensions are already verity-signed only (`systemd-sysext.service.d/10-onemind-signed-only.conf`). | **Gap** | **Later.** The sizing pass deferred it (item N); it needs room in the root partition (UNVERIFIED). No PR. |
| 3 | **Disk encryption with a sound TPM policy**: the data key is released only to the expected boot, and re-sealed when firmware changes. | LUKS2 by default on TPM boxes (`data_encrypt.py:461`), recovery key as fallback. TPM is bound to PCR 7 only (`data_encrypt.py:480`), which with Secure Boot off protects a pulled disk, not a stolen box (OS-05). Nothing re-seals after a BIOS or dbx update. | **Partly** | **Lane S** (re-seal step, signed PCR 11 policy). |
| 4 | **Kernel hardening**: KSPP sysctls, hardening boot flags, kernel lockdown, signed modules only. | Strong sysctl set (`sysctl.d/91-onemind-hardening.conf`), `panic_on_oops`, boot flags on the GRUB line (`grub.cfg.in:92`). Lockdown is left out on purpose (`grub.cfg.in:91`). The UKI route loses the hardening flags (OS-09). No `io_uring` switch, no `module.sig_enforce` (OS-19). | **Partly** | OS-09 and lockdown: **Lane S**. `io_uring` and `module.sig_enforce`: **Later**, no PR. |
| 5 | **Userspace hardening**: mandatory access control (AppArmor or SELinux) for host daemons; systemd sandboxing on every service. | AppArmor is loaded but confines only pods (OS-23). 37 unit files set `ProtectSystem`. 12 `onemind-*` services set neither `ProtectSystem` nor `NoNewPrivileges`; most are root setup units (data layout, firewall, firstboot). | **Partly** | AppArmor profiles: PR #1490 (I28, queued). |

### Part B: updates and the supply chain (what reaches the box, and who vouches for it)

| # | Must have | OneMind today (evidence) | Mark | When |
|---|---|---|---|---|
| 6 | **A/B updates with a health gate and automatic rollback**, proven against power cuts. | RAUC built from a pinned commit, verity bundles only (`system.conf.in:10`). Health gate with trial, mark-good and mark-bad (`os/gate/`). Pre-registered QEMU tests T0 to T11 include a kernel panic, a hang and two power cuts (`test/qemu/CRITERIA.md`). A boot race can drop a healthy box into recovery mode (OS-01). | **Have** | OS-01: #1612. Real-hardware proof: see row 27. |
| 7 | **Signed updates (TUF + RAUC)**: the box checks who may publish, and that the bundle is signed by a trusted CA. | Box verifier on go-tuf v2 (`internal/update/tuf.go`), anti-rollback, every path including USB and LAN mirrors goes through TUF. Missing: the RAUC CA and signer procedure (F1, blocker), a mandatory CA keyring (F4), RAUC secrets limited to `main` (F3). The release image is not checked for the TUF root file (F16). | **Partly** | F1, F3, F4: #1611. F16: S2. |
| 8 | **Key custody, rotation and expiry**: offline root keys, a tested spare, expiry alarms, a renewal runbook for every key. | 2-of-3 TUF root on YubiKeys, root expiry alarm 60 days ahead (`os/update/root-expiry.py`), rotation tooling refuses CI. Missing: YubiKey C never test-signs (F5); signer expiry not watched (F13); a renewed root waits for a rebuild (F14); no clock check on the offline machine (F19); evidence wiped (F10); transfer drive unreadable on a Mac (F9). Secure Boot key custody contradicts itself (F7). Attestation chain on newer YubiKeys (F8). No catalogue root step (F15). Branch protection on `.github/workflows/**` is UNVERIFIED (F26). | **Partly** | F5: #1611. F9, F10, F13, F14, F19: S2. F7: **Lane S**. F8, F15, F26: **Later**, no PR. |
| 9 | **Reproducible builds and package pinning**: the same commit gives the same bytes; every package comes from a dated archive. | One snapshot.debian.org date (`os/versions.lock.yaml:14`, `20261111T000000Z`), `mmdebstrap` with Debian's keyring (`os/rootfs/sources/mkbase.sh`), byte-for-byte check `make repro-check` in `reproducible.yml`. It runs only when OS paths change, not on a schedule. | **Have** | Add a weekly run: **Later**. |
| 10 | **SBOM, CVE scan and licences**: a list of every package, a scan against known holes, and a licence record. | SPDX SBOM (syft) and a CVE scan with Debian's VEX in the signed path (`security-nightly.yml`, `os/update/scan-rootfs.sh`). Firmware licence list (`os/rootfs/firmware/licences.txt`). I found no whole-image licence report (UNVERIFIED that the SBOM carries it). | **Partly** | Licence report from the SBOM: **Later**, no PR. |
| 11 | **A security patch flow**: when Debian fixes a hole, the box gets it without a person rebuilding by hand. | `security-nightly.yml` checks for Debian fixes, picks a newer snapshot (`os/update/pick-snapshot.py`), rebuilds, signs and publishes behind a switch. Boxes take updates as owner-approved jobs (F20, matches "AI never actuates"). Publishing waits for the ceremony keys. | **Have** | Keys: the ceremony. |
| 12 | **Firmware updates** (BIOS, SSD, NIC) with an owner-approved path. | `fwupdmgr` is installed, automatic refresh is masked (sovereign, `Containerfile:331`). No screen or CLI drives it. Placeholder PR #1060 pins board firmware per release. | **Gap** | **Later** (#1060 is a placeholder; do not close it). |

### Part C: the box's basics (identity, time, disk, logs)

| # | Must have | OneMind today (evidence) | Mark | When |
|---|---|---|---|---|
| 13 | **First boot and identity**: one stable machine-id per box; host keys made on the box; a box CA with a lifetime and renewal; no secret printed where it is stored. | SSH host keys are made per box on `/data` (`sshd_config.d/00-onemind.conf:6-7`). Box CA lives 10 years, leaf certificates 1 year (`core/onemind_core/ca.py:38-41`); node renewal is a follow-up (`ca.py:40`). The machine-id changes at every boot (`assemble.py:196-211`, OS-07). The owner token and boot password go to the serial console (OS-03). The first-boot token stays a rescue credential for ever and cannot be rotated (S-03). | **Partly** | OS-03: #1612. OS-07: A. S-03 and node renewal: **Later**, no PR. |
| 14 | **Time sync before trust**: services that make certificates or check TLS wait for a good clock; time survives a reboot without a battery. | chrony runs. No unit uses `time-sync.target`, `chrony-wait` is off, nothing saves the last time (grep finds none; OS-11). NTP is unauthenticated (no NTS). | **Partly** | A. NTS: **Later**. |
| 15 | **Storage layout and snapshots**: labelled partitions, a writable data area, snapshots that cannot fill the disk. | Labelled GPT layout (`os/boards/x86_64-efi/layout.yaml`), btrfs `@` and `@storage`, snapper timeline. All snapper limits are single numbers, so free-space cleanup never runs and deleted files stay for 6 months (`snapper/configs/storage:24-28`, OS-06). | **Partly** | A. |
| 16 | **Disk-full protection**: logs, snapshots, crash files and app layers are all capped, and deleting files frees space. | Journal caps (`journald.conf.d/10-onemind.conf`), k3s evicts pods at low space. Not capped: snapshots (OS-06), core dumps (OS-10), `wtmp`/`btmp` and OneMind logs on `/data` (OS-15). | **Partly** | OS-06, OS-10: A. OS-15: B. |
| 17 | **Disk health**: TRIM, SMART alerts, periodic scrub. | smartd feeds Notifications (`smartd-notify`), monthly `btrfs-scrub.timer` (`Containerfile:343`), weekly fstrim on `/data` only. TRIM stops at the encryption layer, which is every TPM box (OS-12). | **Partly** | A. |
| 18 | **Persistent, capped logs**: the last boot's journal survives a crash or reboot. | `/var/log` is on `/data`, but `/var/log/journal` is never created, so logs stay in RAM and are lost at reboot (OS-02). | **Partly** | #1612 (with a per-boot trim until OS-07 lands in A). |
| 19 | **Crash handling**: a hardware watchdog, panic reboot, no core dumps on disk, and the last panic saved somewhere. | Watchdog `RuntimeWatchdogSec=30s` (`system.conf.d/onemind-watchdog.conf`), `panic=10` (`grub.cfg.in:87`), `panic_on_oops`. Core dumps are not off and k3s sets `LimitCORE=infinity` (`k3s.service:22`, OS-10). No pstore or kdump capture of the last panic (grep finds none). | **Partly** | Core dumps: A. Panic capture (systemd-pstore): **Later**, no PR. |
| 20 | **Power policy**: an appliance never suspends; it shuts down cleanly on UPS low battery. | No `logind.conf.d`, so a laptop or mini PC suspends when the lid closes (OS-14). UPS shutdown exists (`onemind-ups-shutdown.service`). | **Gap** (suspend) | B. |

### Part D: protecting the running box

| # | Must have | OneMind today (evidence) | Mark | When |
|---|---|---|---|---|
| 21 | **Network defaults and firewall**: deny by default, trust by interface not by address, fail closed, no service open before it is used. | Default-deny nftables (`os/rootfs/layers/onemind/usr/lib/onemind/host.nft`), SSH and Samba open their own chains only while running. Wrong today: pods count as the home LAN (S-01); the firewall table is deleted on stop (`onemind-firewall.service:21`, OS-21); carrier-NAT range in the LAN set (`host.nft:21`, OS-22); CUPS listens on every board (OS-20); 8444 always open (S-09); SMB encryption optional (S-08). | **Partly** | S-01: #1614. OS-20, OS-21, OS-22: B. S-08, S-09: **Later**, no PR. |
| 22 | **App sandboxing**: apps cannot reach the host, other apps or the home network unless the owner saw it and approved it. | Pod Security "restricted", no hostPath/hostNetwork/hostPort/NodePort, images pinned by digest (`sdk/policy/app-objects.yaml`). A manifest can open any network range and the approval card does not show it (S-02). | **Partly** | #1614. |
| 23 | **Secrets handling**: secrets encrypted at rest, never in logs, serial lines, core files or browser storage; signing secrets only where `main` runs. | k3s `--secrets-encryption` (`k3s.service:17`), app secrets sealed and never shown back (`core/onemind_core/appsecrets/`), TUF keys in a main-only environment. Leaks: serial console (OS-03), RAUC secrets repository-wide (F3), core dumps (OS-10), dashboard token in `sessionStorage` (S-13). | **Partly** | OS-03: #1612. F3: #1611. OS-10: A. S-13: **Later**, no PR. |

### Part E: recovering when things go wrong

| # | Must have | OneMind today (evidence) | Mark | When |
|---|---|---|---|---|
| 24 | **Recovery mode, factory reset and a rescue path when both slots fail.** | Recovery mode for a bad data disk (`os/recovery/`), rescue console on 7443 with passkey (`internal/rescue/`), factory reset that runs before data is opened. The 1 GiB recovery partition is empty ("empty in v0", `layout.yaml:12`, OS-16), so if both slots fail the only rescue is the installer stick, which erases the disk. A plain (non-TPM) reset leaves data readable (`internal/host/reset.go:102`, OS-17). | **Partly** | OS-16, OS-17: **Later**, no PR. |
| 25 | **Backups and restore drills**: a snapshot before every update, off-box backups, and a timed restore test on a clean machine. | restic pinned (`versions.lock.yaml:130`), pre-update snapshot required by the update engine (`internal/update/config.go:321`), backup routes and screen, a monthly whole-box restore drill (`restore-drill.yml`, informational). Missing: box export/import (#1287); per-destination backup status (founder follow-up 2026-11-28). | **Partly** | #1287: **Later**. |

### Part F: proving it, shipping it, supporting it

| # | Must have | OneMind today (evidence) | Mark | When |
|---|---|---|---|---|
| 26 | **Observability and health**: the box knows and shows when something is wrong, without a cloud. | Health gate, monitoring routes (`core/onemind_core/monitoring/`), SMART and alert notifications. No check that `systemctl --failed` is empty, and Debian timers that fail on a read-only root are not audited (OS-13). | **Partly** | OS-13: **Later**, no PR. |
| 27 | **Testing at four levels**: unit tests, a VM battery, real hardware, power cuts; and a gate that cannot pass by skipping. | Unit tests everywhere; pre-registered QEMU battery (`test/qemu/CRITERIA*.md`); power-cut tests F26 to F35 (`test/qemu/powercut.py`). The required gate counts `skipped` as a pass (T2) and e2e specs skip themselves (T7). 115 rows of the test register say "not run", including x86 metal (`docs/testing/TEST-REGISTER.md`, T15). No real-hardware power cut. | **Partly** | T1, T2 (release-time check), T7: #1607. Real hardware: the Dell session. |
| 28 | **Release process and channels**: one signed path, permanent signed downloads, release notes, a stable and a fast channel. | The only release-keyed image is the `security-nightly` installer; `release.yml` cannot publish an OS image (F2, founder decision pending). The installer lives 14 days as a workflow artifact (F17). No workflow publishes the `stable` channel (`os/update/CHANNEL.md:16` lists it; grep of `.github` finds no publisher). `CHANGELOG.md` is frozen at 2026-11-12 (T11). | **Partly** | F17: S2. F2: founder. Stable channel, changelog generation: **Later**. |
| 29 | **Documentation and runbooks**: user docs that match the code, an install guide for the real image, a runbook for every key and every failure. | Ceremony runbook and checklist, key table, recovery README. User docs said "no backups" (T3) and the alpha checklist was stale (T4); STEP5 is stale (F12). No "install from the image" page (T13). The CLI reference covers 12 of the command groups (T12). | **Partly** | T3, T4: #1607. F12: #1611. T12, T13: **Later**, no PR. |
| 30 | **Supportability**: a way to debug a box in the field without exposing it. | `onemind system diagnostics` exports a redacted support bundle (`cmd/onemind/cli/system.go:79`, `GET /v1/system/diagnostics`); rescue console journals; key-only SSH. Weak today: logs lost at reboot (row 18), machine-id changing (row 13), the troubleshooting link points at GitHub, which an offline box cannot open (T23). | **Partly** | Rows 13 and 18 fixes. T23: **Later**, no PR. |

## 4. The score

| Mark | Rows | Which |
|---|---|---|
| Have | 3 | 6 A/B and rollback, 9 reproducible builds, 11 patch flow |
| Partly | 23 | 3, 4, 5, 7, 8, 10, 13, 14, 15, 16, 17, 18, 19, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30 |
| Gap | 4 | 1 Secure Boot in the signed image, 2 verified root, 12 firmware updates, 20 suspend |

**30 rows: Have 3, Partly 23, Gap 4.** Rows 7 and 8 should move to Have once #1611 and S2 land; that is a forecast, not a mark.

What it means in plain words:
- The **update machine is solid** (rows 6, 9, 11). That is the hardest part, and it is the part that saves you from re-flashing boxes.
- Most "Partly" rows are **small upkeep fixes** that A, B and S2 already take (snapshots, clock, TRIM, logs, core dumps, firewall stop, suspend).
- The **real trust gaps** are rows 1 to 3: the boot chain, the unverified root and the weak TPM policy. Lane S takes 1 and 3. Row 2 has no plan yet.
- Rows 24, 26 and 30 are what a support call needs. They are weak and mostly have no PR.

## 5. Gaps with no fix planned anywhere

These are not in #1604 to #1615, not in A, B or S2, and not in Lane S. Each needs a decision: build later, or accept and document.

| Gap | Row | Why it matters |
|---|---|---|
| dm-verity on the root (OS-08) | 2 | Without it, the chain of trust stops at the kernel even after Lane S. |
| Rescue system when both slots fail (OS-16) | 24 | Today the only answer is the installer stick, which erases `/data`. |
| Plain-box factory reset leaves data readable (OS-17) | 24 | Selling or giving away a non-TPM box. |
| Firmware update path (fwupd), only placeholder #1060 | 12 | BIOS and SSD bugs are fixed only by firmware. |
| Panic capture (pstore) | 19 | A box that reboots from a panic leaves no clue. |
| `io_uring` off, `module.sig_enforce` (OS-19) | 4 | Cheap kernel attack surface cuts. |
| Owner token never rotates (S-03) | 13 | A token seen once over plain HTTP rolls the OS back for ever. |
| Node certificate renewal (`ca.py:40`) | 13 | Worker certificates expire after one year. |
| Headscale 8444 always open (S-09), SMB encryption optional (S-08) | 21 | Services exposed or in clear text on the LAN. |
| Dashboard token in `sessionStorage` (S-13) | 23 | Injected script could read it. |
| YubiKey attestation chain (F8), catalogue root (F15), branch protection on workflow paths (F26) | 8 | Ceremony-day failure; Market catalogue stays unsigned; anyone who can merge can read online keys. |
| Whole-image licence report | 10 | Needed before others redistribute the image. |
| `systemctl --failed` watch and Debian timer audit (OS-13) | 26 | Silent failures on a read-only root. |
| Stable channel publisher; changelog from fragments (T11) | 28 | Feature releases and release notes. |
| Install-from-image guide (T13), CLI reference (T12), offline troubleshooting page (T23) | 29, 30 | The first signed image has no install doc. |
| Real-hardware results and a real power-cut test (T15) | 27 | Only metal proves firmware, disks and power loss. |
| Weekly reproducibility run | 9 | A drift is found only when OS files change. |

The second review's medium triage (running in the same workflow) may pick some of these up. Check its result before planning.

## 6. Ten rules of thumb for running an OS project

1. **Never brick, never re-flash.** Every change must keep a path back: the other slot, the recovery key, the installer stick. If a change can only be undone by a person with a USB stick, it needs a founder yes.
2. **Ship the update machine first.** Features can arrive later through updates. A box that cannot update safely can never be fixed.
3. **Every key has a birth, a life and a death.** Write down where it lives, when it expires, who renews it and how a box learns the new one, before the key exists.
4. **Fail closed, not open.** A firewall that stops, a check that errors or a test that skips must refuse, not allow.
5. **Persist what you need to debug.** The journal of the boot that crashed is worth more than any log of a healthy boot.
6. **Cap everything that grows.** Logs, snapshots, crash files, caches, app layers. A full disk is the most common appliance failure.
7. **One stable identity per box, made on the box.** Nothing unique ships in the image; everything unique survives a reboot.
8. **Pin it, date it, rebuild it the same.** Same commit, same snapshot date, same bytes. Otherwise you cannot say what is on a box.
9. **A skipped test is not a passed test.** Pre-register what PASS means, and make the release check that the runs for the exact commit happened.
10. **The VM proves the logic; the metal proves the truth.** Firmware, disks, power cuts and Wi-Fi behave differently on real hardware. Record every hardware result.

## 7. Release readiness checklist (run before every signed release)

Print this. Each line needs a link or a name next to it. Any "no" stops the release.

**The commit**
- [ ] The release commit is on `main`, merged with a merge commit, every commit signed off.
- [ ] The required gate is green for this exact SHA, and no required workflow was skipped (`scripts/release/check-release-runs.py`, #1607).
- [ ] `image` and the full QEMU battery passed on this SHA, every verdict PASS, none BLOCKED without a reason. Secure Boot step included once Lane S lands.
- [ ] The e2e golden path ran with zero skipped specs.
- [ ] `make repro-check` passed on this SHA (two builds, same bytes).

**The contents**
- [ ] The snapshot date in `os/versions.lock.yaml` is recorded in the release notes.
- [ ] The SBOM and CVE scan are attached; every open high CVE has a VEX note or a fix.
- [ ] Licences: firmware list current; any new package licence checked.

**The keys**
- [ ] TUF root expires in more than 90 days (`root-expiry` job green).
- [ ] RAUC signer certificate expires in more than 60 days, and it chains to the RAUC CA in the image keyring (#1611, S2).
- [ ] Signing secrets are only in main-only environments (`tuf-signing`, `rauc-signing`), checked with `gh api`.
- [ ] The release image carries the committed TUF root and the CA keyring, read back from the tree (S2).

**The proof on a box**
- [ ] A clean install from the release-keyed installer on real hardware (the Dell) reaches a committed boot.
- [ ] An update from the previous release installs, passes the health gate and commits.
- [ ] A bad update rolls back by itself.
- [ ] A pre-update snapshot exists, and one file restores from it.
- [ ] `journalctl -b -1` shows the previous boot; `systemctl --failed` is empty after 24 hours.
- [ ] No secret appears on the serial console or in the diagnostics bundle.

**The release**
- [ ] The installer `.img.xz`, its signed SHA256SUMS and the CA certificate are attached to the release, not only a workflow artifact (S2).
- [ ] Fingerprints on the release page match the ceremony sheet.
- [ ] The changelog is generated from `changes/` and the docs install page matches this image.
- [ ] The rollback plan is written: which release is marked bad, and how boxes are told.
- [ ] The founder approves the publish switch.

## 8. Words used here

| Word | Meaning |
|---|---|
| Appliance OS | An OS that runs one product and keeps itself working without an administrator |
| Immutable | OS files are read-only and replaced whole by updates |
| A/B slots | Two copies of the OS; an update goes to the unused one, so the old one is the fallback |
| Health gate | Our check after an update boot: commit the new slot if healthy, roll back if not |
| RAUC | The A/B updater that installs signed bundles into a slot |
| TUF | The Update Framework: signed metadata that says who may publish which update, with expiry |
| CA / signer | The long-lived certificate authority, and the short-lived key it certifies |
| Secure Boot | Firmware runs only boot files signed by a key in its allow list |
| UKI | Unified kernel image: kernel, initrd and command line in one signed file |
| dm-verity | A kernel feature that checks every block of a read-only disk against a signed hash |
| TPM, PCR | Security chip; its registers record what booted, and keys can be sealed to those values |
| LUKS2 | The standard Linux disk encryption format |
| machine-id | A unique id per Linux system, used by the journal and networking |
| Snapshot (btrfs, snapper) | A frozen, space-sharing copy of files at one moment |
| TRIM | Telling an SSD which blocks are free, so it stays fast and wears evenly |
| SMART | The drive's own health counters |
| Scrub | Reading every block to find and repair silent corruption |
| Watchdog | A timer that reboots the box if the OS stops responding |
| Core dump | A file with a crashed program's memory; can be large and hold secrets |
| pstore | A small firmware memory area where the kernel can save its last panic message |
| KSPP | Kernel Self Protection Project: a list of recommended kernel hardening settings |
| Lockdown | A kernel mode that stops even root from changing the running kernel |
| AppArmor | Linux mandatory access control: per-program rules on what it may touch |
| systemd sandboxing | Unit settings (`ProtectSystem`, `NoNewPrivileges`, ...) that limit a service |
| SBOM | Software bill of materials: the list of every package in the image |
| VEX | A note per CVE saying whether it really affects this image |
| snapshot.debian.org | Debian's archive of every package as it was at any moment, used to pin builds |
| Reproducible build | Building the same commit twice gives the same bytes |
| Channel | A named update stream (security, stable) with its own TUF root |
| Pre-registered test | A test whose PASS and FAIL rules were written and hashed before the first run |
