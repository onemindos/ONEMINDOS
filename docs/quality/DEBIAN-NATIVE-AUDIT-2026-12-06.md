<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian-native audit: where OneMind built something Debian 13 already ships

**Date:** 2026-12-06 · **Audited:** `main` at `1d6ca0360` · **Job:** #58 · **Ties to:** D-007 (Debian 13 is the shipping base), the founder rule of 2026-12-06 below, and [docs/learning/debian-13-toolbox.md](../learning/debian-13-toolbox.md) (the archive survey of 2026-11-29, which this audit builds on and does not repeat).

> **Founder rule (2026-12-06):** "The more native the Debian feature the better. If there is no native way with Debian then we build; if there is, we use the packages."

> **In plain words for Zeus**
> We checked every OS-level part of OneMind (time, network, firewall, disks, users, logs, power, printing, sound, the desktop on the box's screen, updates, backups and more) and asked one question each time: *did we write our own code for something Debian 13 already ships?*
> **Short answer: almost never.** In 83 places we checked, 53 already use the Debian package or the systemd feature directly. 15 are custom on purpose, because the read-only image, an A/B update or a founder decision needs something the Debian tool cannot do (for example `timedatectl` and `localectl` want to write into `/etc`, which is read-only on OneMind). Only **4 are clear switches**, all small, and **11 need a short investigation**, four of them areas not built yet where the native package should be the starting point. The biggest of those is the gateway's Python, which comes from a separate download instead of Debian's own `python3`.
> Nothing changes in this PR. It is a list for the next build trains.

## How this was checked

| What | How |
|---|---|
| What the image installs | `os/rootfs/packages/debian-common.txt`, `debian-amd64.txt`, `networkmanager.txt`, each board's `packages-debian.txt`, and every `RUN` in `os/rootfs/Containerfile` (what is enabled, masked, fetched or built from source) |
| What OneMind wrote itself | every file in `os/rootfs/layers/*` (units, scripts, configs), `os/gate`, `os/rauc`, `os/recovery`, the Go packages in `internal/` and `cmd/`, and the OS-facing modules in `core/onemind_core/` |
| Debian 13 versions | `qa.debian.org/madison.php?...&s=trixie` (Debian's own archive index), queried 2026-12-06 for every package named below. A package missing from that answer is **not in trixie** (headscale, tailscale, k3s, kubernetes-node). |
| systemd features | systemd **257.13** is the trixie version (madison). Feature claims cite the systemd man pages; anything not checked against a primary source is marked **UNVERIFIED**. |
| Not done | no image build, no VM run, no package installed. Sizes are not measured here. |

**Verdicts:** **ALREADY NATIVE**: Debian's package or systemd's feature does the work; OneMind adds only config or a thin wrapper that calls it. **SWITCH**: a clear win, swap the custom part for the native one. **KEEP CUSTOM**: native cannot meet a founder decision or the read-only A/B design (the reason is given). **INVESTIGATE**: native looks possible, but a risk or an open question needs a check first. Effort: S (under a day), M (a few days), L (a week or more).

## The table

### Time, names, network

| # | Area | What OneMind does today | Debian-native way (trixie) | Verdict | Effort | Risk |
|---|---|---|---|---|---|---|
| 1 | NTP | chrony from Debian, own LAN drop-in (`os/rootfs/packages/debian-common.txt:8`, `os/rootfs/layers/debian-services/etc/chrony/conf.d/20-onemind-lan.conf`, enabled `os/rootfs/Containerfile:418`) | `chrony` 4.6.1-3+deb13u2 | ALREADY NATIVE | n/a | n/a |
| 2 | Time zone | `tzdata`; `/etc/localtime` is a symlink to `/data/state/localtime` (`os/rootfs/Containerfile:433`); Go re-reads the zone (`internal/boxclock/boxclock.go`) | `tzdata`; `timedatectl set-timezone` rewrites the `/etc/localtime` link | ALREADY NATIVE (zone data and link format are Debian's; only the link target is on /data because `/etc` is read-only) | n/a | n/a |
| 3 | Wait for a good clock | own script `os/rootfs/layers/onemind/usr/lib/onemind/clock-wait` (43 lines) and unit `onemind-clock-wait.service` | Debian's `chrony-wait.service` (ships with `chrony`) with a drop-in that sets `ExecStart=-/usr/bin/chronyc -n waitsync 60 1.0 0 1` (Unix socket, so `cmdport 0` is no obstacle) and a shorter timeout; on the Ubuntu hedge `systemd-time-wait-sync.service` (systemd 257) | **SWITCH** | S | Low: same `chronyc waitsync` call, now in a Debian unit. The unit comment (`onemind-clock-wait.service:7-8`) rejects `chrony-wait` because its stock line uses UDP and waits 180 s; a drop-in fixes both. Exact stock `ExecStart` line UNVERIFIED. |
| 4 | Host name | name kept on `/data`, set by `onemindd host apply-hostname` (`os/rootfs/layers/onemind/usr/lib/systemd/system/onemind-hostname.service`) | `hostnamectl` (systemd-hostnamed) | KEEP CUSTOM: hostnamed writes `/etc/hostname`, which is read-only; the rename is an owner-approved action (P-05) | n/a | n/a |
| 5 | mDNS (`onemind.local`) | `avahi-daemon` from Debian (`debian-common.txt:25`, enabled `Containerfile:351`); old names kept with `avahi-publish -a -R` (`internal/host/aliases.go:90`) | `avahi-daemon` 0.8-16, `avahi-utils` | ALREADY NATIVE | n/a | n/a |
| 6 | systemd-resolved's own LLMNR/mDNS | drop-in sets only `DNS=127.0.0.1` and `Domains=~.` (`os/rootfs/layers/debian-services/etc/systemd/resolved.conf.d/20-onemind-unbound.conf`) | `resolved.conf` `LLMNR=no`, `MulticastDNS=no`, so Avahi is the only responder | **SWITCH** (one native setting) | S | Low. The compiled-in defaults are not stated in `resolved.conf(5)` for v257, so whether resolved answers LLMNR on UDP 5355 today is UNVERIFIED; the host firewall drops 5355 either way (`host.nft`), so this is clarity, not a hole. |
| 7 | Network config | systemd-networkd on server boards, NetworkManager on desktop boards (`Containerfile:399-403`); static IP changes use NetworkManager's own checkpoint and rollback over `nmcli` (`internal/netset/netset.go:6-14`) | `systemd` networkd 257, `network-manager` 1.52.1 | ALREADY NATIVE | n/a | n/a |
| 8 | "Online" on NetworkManager boards | own `nm-wait-online` (18 lines, `os/rootfs/layers/networkmanager/usr/lib/onemind/nm-wait-online`) | `nm-online` / `NetworkManager-wait-online.service` | KEEP CUSTOM: `nm-online -s` waits for every device, so a second NIC with link and no DHCP held boot for the whole timeout (firewall battery FW5, file header) | n/a | n/a |
| 9 | Wi-Fi | NetworkManager + `wpasupplicant`, `wireless-regdb`, `iw`, `rfkill` (`packages/networkmanager.txt`) | same | ALREADY NATIVE | n/a | n/a |
| 10 | DNS resolver | `unbound` + `dns-root-data` behind systemd-resolved (`debian-common.txt:10`, `Containerfile:418`) | `unbound` 1.26.2 | ALREADY NATIVE | n/a | n/a |
| 11 | Router port forward | `miniupnpc`, `natpmpc` called by `core/onemind_core/reach.py` | same packages | ALREADY NATIVE | n/a | n/a |
| 12 | Firewall | `nftables`: one ruleset file loaded by `nft -f` (`os/rootfs/layers/onemind/usr/lib/systemd/system/onemind-firewall.service:18-20`, `usr/lib/onemind/host.nft`); read back with `nft -j list ruleset` (`internal/firewall`) | `nftables` 1.1.3 (the kernel's own firewall tool). `firewalld` 2.3.1 and `ufw` 0.36.2 exist but add a daemon and Python and would fight the k3s and flannel tables | ALREADY NATIVE (`nft` is the most native layer; firewalld/ufw would be less native) | n/a | n/a |
| 13 | Check my connection | `mtr --report --json` in a sandboxed unit (`internal/mtr`) | `mtr-tiny` | ALREADY NATIVE | n/a | n/a |
| 14 | Wake-on-LAN | magic packet built in Python (`core/onemind_core/wake.py`, 132 lines incl. target checks) | `wakeonlan` / `etherwake` | KEEP CUSTOM: the packet is a few bytes; most of the file is the allow-list of known targets, which no package gives | n/a | n/a |

### Disks, encryption, snapshots

| # | Area | What OneMind does today | Debian-native way (trixie) | Verdict | Effort | Risk |
|---|---|---|---|---|---|---|
| 15 | Mounts | `/etc/fstab` binds from `/data`, `.mount` units (`os/rootfs/layers/base/etc/fstab`, `data-storage.mount`) | fstab + systemd-fstab-generator | ALREADY NATIVE | n/a | n/a |
| 16 | Encrypt `/data` (first boot) | `data_encrypt.py` (868 lines) drives `cryptsetup`, `systemd-cryptenroll` (TPM2 on PCR 7, recovery key) and `/usr/lib/systemd/systemd-cryptsetup` (`os/rootfs/layers/base/usr/lib/onemind/data_encrypt.py:79,397-407,489`) | engines: `cryptsetup` 2.7.5, `systemd-cryptsetup` 257, `tpm2-tools` 5.7. `systemd-repart` 257 can also create a LUKS2 + TPM2 partition (`Encrypt=tpm2`) | KEEP CUSTOM for the decisions (D-020: TPM means encrypt, no TPM means plain unless opted in; fail closed when firmware says TPM 2.0 but `/dev/tpmrm0` is late; recovery key shown once and never written; OneMind LUKS token for factory reset; re-seal after a PCR 7 change). The engines underneath are already Debian's. | n/a | n/a |
| 17 | Unlock `/data` (every boot) | the same script calls `systemd-cryptsetup attach` itself | `/etc/crypttab` line (`onemind-data PARTLABEL=onemind-data none tpm2-device=auto,nofail`) read by `systemd-cryptsetup-generator` | **INVESTIGATE** | M | Medium: the crypttab line must ship in the read-only `/etc` and must not fire on a plain (no TPM) box, the console prompt must keep its wording (QEMU battery), and recovery mode must still take over when unlock fails. |
| 18 | Grow `/data` to the disk | `data_extend.py` (177 lines): rewrites one GPT entry, then `cryptsetup resize`, `btrfs filesystem resize max` or `resize2fs` (`os/rootfs/layers/base/usr/lib/onemind/data_extend.py`) | `systemd-repart` 257.13 (grows a partition at boot from a `repart.d` definition) plus the `x-systemd.growfs` fstab option (`systemd-growfs`). Clouds already use `cloud-guest-utils` growpart (`os/boards/cloud/rootfs/etc/cloud/cloud.cfg:15`) | **INVESTIGATE** | M | Medium-high (the owner's data partition). Needs: a `repart.d` file for every partition so repart only grows the last one; proof that `systemd-growfs` also grows the LUKS2 mapping (UNVERIFIED); the Pi's MBR layout stays custom (repart is GPT only, `os/boards/rpi5/rootfs/usr/lib/onemind/rpi5-grow`). |
| 19 | Durable mount options | `data-durable` remounts with `nodelalloc` (ext4) or `flushoncommit` (btrfs) once the type is known (`os/rootfs/layers/base/usr/lib/onemind/data-durable`) | fstab options | KEEP CUSTOM: the fstab line is `auto` (old ext4 and new btrfs boxes) and each filesystem refuses the other's option | n/a | n/a |
| 20 | Snapshots | `snapper` timeline and cleanup timers, Debian units with drop-ins (`Containerfile:375`, `os/rootfs/layers/base/etc/snapper/configs/storage`) | `snapper` 0.10.6 | ALREADY NATIVE | n/a | n/a |
| 21 | Scrub, trim | `btrfsmaintenance` scrub timer, `fstrim.timer` from util-linux (`Containerfile:365,375`) | same | ALREADY NATIVE | n/a | n/a |
| 22 | Swap | `systemd-zram-generator` with `zram-generator.conf` (`os/rootfs/layers/base/etc/systemd/zram-generator.conf`) | `systemd-zram-generator` 1.2.1 | ALREADY NATIVE | n/a | n/a |
| 23 | Removable media | `udisks2`, auto-mount off by a udev rule (`os/rootfs/layers/base/usr/lib/udev/rules.d/60-onemind-udisks-noautomount.rules`) | `udisks2` 2.10.1 | ALREADY NATIVE | n/a | n/a |
| 24 | SMART | `smartmontools` (`smartd` with `/etc/smartd.conf`, hook `usr/lib/onemind/smartd-notify` through smartd's own `-M exec`); `internal/storage/smart.go` calls `smartctl` | `smartmontools` 7.4 | ALREADY NATIVE | n/a | n/a |
| 25 | NVMe, TPM, FIDO tools | `nvme-cli`, `tpm2-tools`, `fido2-tools` (`debian-common.txt`) | same | ALREADY NATIVE | n/a | n/a |

### Users, logs, crash dumps, secrets

| # | Area | What OneMind does today | Debian-native way (trixie) | Verdict | Effort | Risk |
|---|---|---|---|---|---|---|
| 26 | System accounts | `groupadd`/`useradd` in the Containerfile for `onemind`, `onemind-nats`, `onemind-headscale`, `onemind-radio`, `onemind-kiosk` (`Containerfile:332-350`); `onemind-kiosk` is **also** declared in `os/rootfs/layers/onemind/usr/lib/sysusers.d/onemind-kiosk.conf` with a different home (`/var/empty` vs `/nonexistent`) | `systemd-sysusers` with `sysusers.d` files (systemd 257); already used for `onemind-pim-dav` (`Containerfile:373`) | **SWITCH** | S | Low: keep the fixed UIDs/GIDs 961-965 in the sysusers lines so files on `/data` keep their owner. Removes the duplicate kiosk definition. |
| 27 | Owner and Samba accounts on `/data` | `libnss-extrausers`, `/var/lib/extrausers` linked to `/data` (`Containerfile:385-388`) | `libnss-extrausers` 0.6 (systemd-userdbd JSON records would be the other native route) | ALREADY NATIVE | n/a | n/a |
| 28 | Login, session | `greetd` + `tuigreet` (`os/rootfs/layers/desktop-pc/etc/greetd/config.toml`), `libpam-systemd`, `login`; `polkitd` deliberately not installed | `greetd` 0.10.3, `tuigreet` 0.9.1 | ALREADY NATIVE | n/a | n/a |
| 29 | sudo | `sudo` with `os/rootfs/layers/onemind/etc/sudoers.d/admin` | `sudo` | ALREADY NATIVE | n/a | n/a |
| 30 | Machine id | `machine-id-keep` saves the first boot's id on `/data` and bind-mounts it over `/etc/machine-id`, then restarts journald (`os/rootfs/layers/base/usr/lib/onemind/machine-id-keep`, `onemind-machine-id.service`) | PID 1 can take the id from the `system.machine_id` credential, which `systemd-stub` can load from a companion `*.cred` file beside the UKI; or `systemd.machine_id=` on the kernel command line (GRUB route, from grubenv) | **INVESTIGATE** | M | Medium: the UKI command line is signed and the same on every box, so only a per-box credential file works there; whether stub-loaded credentials reach PID 1 early enough for the journal on a firmware-direct UKI boot is UNVERIFIED. Win: PID 1, journald and D-Bus all start with the right id, no journald restart. |
| 31 | Journal | `journald.conf.d/10-onemind.conf` (size caps), `/var/log` on `/data` | journald | ALREADY NATIVE | n/a | n/a |
| 32 | Journal folder upkeep | `journal-keep` makes `/var/log/journal` and prunes old per-machine-id folders (`os/rootfs/layers/base/usr/lib/onemind/journal-keep`) | journald `Storage=persistent` creates the folder; `SystemMaxUse=` vacuums | **INVESTIGATE** | S | Low. Its pruning exists because the machine id changed every boot; row 30's fix (`machine-id-keep`) already stops that, so the pruning only matters for folders left by older boxes. `Storage=persistent` was avoided so recovery mode keeps the journal in RAM (file header); check whether a recovery-mode drop-in can set `Storage=volatile` instead. |
| 33 | Log rotation | Debian `logrotate` with `os/rootfs/layers/onemind/etc/logrotate.d/onemind`, timer enabled (`Containerfile:363`) | `logrotate` | ALREADY NATIVE | n/a | n/a |
| 34 | Crash dumps | turned off: `DefaultLimitCORE=0` and `kernel.core_pattern = \|/bin/false` (`os/rootfs/layers/base/etc/systemd/system.conf.d/20-onemind-no-coredump.conf`, `sysctl.d/91-onemind-hardening.conf`) | `systemd-coredump` 257.13 | KEEP CUSTOM (rv7 OS-10: a crash loop must not fill `/data` with memory images that hold secrets). Follow-up idea, not a switch: `systemd-coredump` with `Storage=none` logs a backtrace to the journal and keeps no memory image; its effect on secrets in the log needs a look first. | n/a | n/a |
| 35 | App secrets key | the gateway makes key files on `/data` (`core/onemind_core/keyfile.py`); it already reads a systemd credential `onemind-secrets-key` when present (`core/onemind_core/appsecrets/service.py:51,66-77`) but no unit provides one | `systemd-creds encrypt --with-key=tpm2` + `LoadCredentialEncrypted=` in `onemind-gateway.service` | **INVESTIGATE** | M | High: a credential sealed to the TPM is lost when the TPM is cleared or the board is replaced. The LUKS recovery key opens `/data`, but it would not bring back a TPM-sealed secrets key, so every stored secret would be gone. Needs a recovery copy (in the emergency kit) before it can ship. `/data` is already TPM-encrypted, so the extra protection is small. |
| 36 | Service sandboxing | systemd hardening in every unit (or a `20-onemind-hardening.conf` drop-in) and OneMind AppArmor profiles compiled at build (`Containerfile:353`, `os/rootfs/layers/onemind/etc/apparmor.d/onemind*`) | systemd sandboxing directives; `apparmor` 4.1.0. `apparmor-profiles` 4.1.0 holds profiles for desktop programs OneMind does not run | ALREADY NATIVE | n/a | n/a |

### Power, hardware, printing, sound

| # | Area | What OneMind does today | Debian-native way (trixie) | Verdict | Effort | Risk |
|---|---|---|---|---|---|---|
| 37 | Never sleep | logind drop-in ignores the lid (`os/rootfs/layers/onemind/usr/lib/systemd/logind.conf.d/10-onemind-no-suspend.conf`), sleep targets masked (`Containerfile:362`) | logind and target masking | ALREADY NATIVE | n/a | n/a |
| 38 | Power profiles, thermals | `power-profiles-daemon`, `thermald` (amd64) | `power-profiles-daemon` 0.30, `thermald` 2.5.9 | ALREADY NATIVE | n/a | n/a |
| 39 | UPS | NUT's own daemons (`upsdrvctl`, `upsd -F`, `upsmon -F`) in OneMind units; `onemind_ups.py` (287 lines) finds a USB UPS with `nut-scanner`, writes the NUT config on `/data` and runs the shutdown order (`os/rootfs/layers/onemind/usr/lib/onemind/onemind_ups.py`) | `nut-server`, `nut-client` 2.8.1 | ALREADY NATIVE for the UPS work; KEEP CUSTOM for config generation (read-only `/etc/nut`) and the ordered shutdown (apps, k3s, then the LUKS volume within a time budget) | n/a | n/a |
| 40 | Watchdog | `RuntimeWatchdogSec=30s` (`os/rootfs/layers/base/etc/systemd/system.conf.d/onemind-watchdog.conf`), drivers in the initramfs (`usr/share/initramfs-tools/modules.d/onemind-watchdog`) | PID 1's hardware watchdog support | ALREADY NATIVE | n/a | n/a |
| 41 | Hardware errors, sensors | `rasdaemon`, `lm-sensors` | `rasdaemon` 0.8.3, `lm-sensors` 3.6.2 | ALREADY NATIVE | n/a | n/a |
| 42 | Firmware updates | `fwupd` (and `fwupd-signed` on amd64), refresh timer masked so updates stay owner-approved (`Containerfile:361`) | `fwupd` 2.0.20 | ALREADY NATIVE | n/a | n/a |
| 43 | Metrics | Debian's `prometheus-node-exporter` binary in a OneMind unit on loopback only (`os/rootfs/layers/onemind/usr/lib/systemd/system/onemind-node-exporter.service`) | `prometheus-node-exporter` 1.9.0 | ALREADY NATIVE | n/a | n/a |
| 44 | Device rules | udev rules for radios, GNSS, backlight, touchscreen, data crypt (`usr/lib/udev/rules.d/7*-onemind-*.rules`) | udev | ALREADY NATIVE | n/a | n/a |
| 45 | GPS | `gpsd` started by a udev rule (`onemind-gpsd.service`, `71-onemind-gnss.rules`) | `gpsd` 3.25 | ALREADY NATIVE | n/a | n/a |
| 46 | Printing | CUPS, driverless IPP, `ipp-usb`; `cups-browsed` refused (`Containerfile:313-326`) | `cups` 2.4.10, `ipp-usb` 0.9.23 | ALREADY NATIVE | n/a | n/a |
| 47 | Scanning | not built (no `sane` in the image; `core/onemind_core/scan.py` is the app security scan, not paper scanning) | `sane-utils` 1.3.1 + `sane-airscan` 0.99.35 (driverless eSCL/WSD, the scanner twin of IPP Everywhere) | INVESTIGATE (build on these when the Scanner app starts, never a custom driver) | M | Low |
| 48 | Audio | PipeWire + WirePlumber (`os/boards/x86_64-efi/packages-debian.txt`, `rpi5`), one OneMind drop-in (`usr/share/pipewire/pipewire.conf.d/50-onemind-stream-sink.conf`) | `pipewire` 1.4.2, `wireplumber` 0.5.8 | ALREADY NATIVE | n/a | n/a |
| 49 | Bluetooth | `bluez` with `usr/lib/onemind/bluetooth/main.conf` and unit drop-ins | `bluez` 5.82 | ALREADY NATIVE | n/a | n/a |
| 50 | Speech alerts | `espeak-ng` called by `internal/say` | `espeak-ng` 1.52.0 | ALREADY NATIVE | n/a | n/a |
| 51 | Console keyboard | own loader `onemind-console-keyboard` using Debian's `ckbcomp` + `loadkeys` with a file on `/data`; layout list read from `xkb-data` (`internal/keymap/keymap.go:3-10`) | `console-setup` / `localectl` | KEEP CUSTOM: `setupcon --save` and `localed` write under `/etc`, which is read-only (their units are masked, `Containerfile:356`). The tools doing the work are Debian's. | n/a | n/a |

### The box's own screen (desktop and kiosk)

| # | Area | What OneMind does today | Debian-native way (trixie) | Verdict | Effort | Risk |
|---|---|---|---|---|---|---|
| 52 | Kiosk | `cage` + `chromium` with a managed policy, started by `onemind_kiosk.py` (`os/rootfs/layers/onemind/usr/lib/onemind/onemind_kiosk.py`) | `cage` 0.2.0, `chromium` 156 | ALREADY NATIVE | n/a | n/a |
| 53 | Desktop session | `labwc`, `waybar`, `fuzzel`, `xwayland` (`os/rootfs/layers/desktop-pc/etc/xdg/*`) | `labwc` 0.8.3 and friends | ALREADY NATIVE | n/a | n/a |
| 54 | Display layout, brightness | the gateway writes `kanshi.conf` and `swayidle.conf`; `onemind_display.py` (149 lines) restarts `kanshi`, `swayidle`, and calls `wlr-randr`, `wlopm`, `brightnessctl`, `grim` | `kanshi` 1.5.1, `wlr-randr`, `wlopm` 0.1.0, `brightnessctl` | ALREADY NATIVE (glue only) | n/a | n/a |
| 55 | Idle and screen off | `swayidle` | `swayidle` 1.8.0 | ALREADY NATIVE | n/a | n/a |
| 56 | Notifications | `mako-notifier` with `etc/xdg/mako/onemind.conf` | `mako-notifier` 1.10.0 | ALREADY NATIVE | n/a | n/a |
| 57 | On-screen keyboard, touch gestures | `squeekboard`, `lisgd` (wrapper `usr/lib/onemind/onemind-lisgd`) | `squeekboard` 1.43.1, `lisgd` 0.3.7 | ALREADY NATIVE | n/a | n/a |
| 58 | Clipboard, screenshots, portals | `wl-clipboard`, `grim`, `xdg-desktop-portal-wlr` (`etc/xdg/xdg-desktop-portal/labwc-portals.conf`) | `wl-clipboard` 2.2.1, `grim` 1.4.0, `xdg-desktop-portal-wlr` 0.7.1 | ALREADY NATIVE | n/a | n/a |
| 59 | Remote desktop | `wayvnc` | `wayvnc` 0.9.1 | ALREADY NATIVE | n/a | n/a |
| 60 | QR code on the text screen | its own QR encoder (Reed-Solomon, masks, about 190 lines) in `os/rootfs/layers/onemind/usr/lib/onemind/onemind_screen.py:23-214`, written "so the image needs no QR package" (line 13) | `qrencode` 4.1.1 (`qrencode -t UTF8 -l M`, a small C program and `libqrencode4`) | **SWITCH** | S | Low: `test/unit/test_screen.py` pins today's output; swap it for a check that the screen shows `qrencode`'s matrix and that a decoder reads it back. Under the new founder rule a QR package is the right call. |
| 61 | Fonts | `fontconfig`, `fonts-dejavu-core`; map glyphs ship inside the dashboard (a different thing: PBF tiles for MapLibre) | `fontconfig` | ALREADY NATIVE | n/a | n/a |
| 62 | Thumbnails, photo details | `libvips-tools`, `mediainfo`, `exiftool` in `onemind-media@.service` | `libvips-tools` 8.16.1 and friends (`tumbler` 4.20 is a D-Bus thumbnailer for desktop file managers; Files is a web app, so it does not fit) | ALREADY NATIVE | n/a | n/a |
| 63 | Archives | Python `zipfile`/`tarfile` inside the gateway (`core/onemind_core/files/downloads.py`, `backups/units.py`, `boxbundle/sovereign.py`) | `libarchive-tools` 3.7.4 (`bsdtar`) | KEEP CUSTOM: standard library of the runtime OneMind already ships, no extra process; no OS-level duplication | n/a | n/a |
| 64 | File types | own magic-byte table plus Python `mimetypes` (`core/onemind_core/files/preview.py:21-40`) | `media-types` 13.0.0 (`/etc/mime.types`, which Python's `mimetypes` reads) and `file`/libmagic 5.46; `shared-mime-info` 2.4 for desktop apps | **INVESTIGATE** | S | Low. Recommends are off, so whether `media-types` is in the image today is UNVERIFIED (read `/usr/lib/onemind/packages.txt` from a built image). If not, adding it gives Python Debian's full type list. Keep the small sniffing table for a few formats. |
| 65 | Input methods | none | `fcitx5` 5.1.12 or `ibus` 1.5.32 | INVESTIGATE (not built; when the desktop needs CJK input, use one of these) | M | Low |
| 66 | Accessibility | none on the box's screen | `orca` 48.1 + `at-spi2-core` 2.56.2 (Chromium speaks AT-SPI); `espeak-ng` is already in | INVESTIGATE (not built; never write a custom screen reader) | M | Low |

### Sharing, remote access, apps

| # | Area | What OneMind does today | Debian-native way (trixie) | Verdict | Effort | Risk |
|---|---|---|---|---|---|---|
| 67 | SMB shares | Debian `smbd` run by `onemind-smb.service` with a config generated from approved shares (`internal/smb`); Debian smbd/nmbd units masked (`Containerfile:355`) | `samba` 4.22.11 | ALREADY NATIVE (D-017); the generator is the approval layer | n/a | n/a |
| 68 | Windows network discovery | `wsdd2 -L` in `onemind-wsdd2.service` | `wsdd2` 1.8.7 | ALREADY NATIVE | n/a | n/a |
| 69 | NFS / SMB client | `nfs-common`, `cifs-utils`; NFS server deliberately absent | same | ALREADY NATIVE | n/a | n/a |
| 70 | SSH | `openssh-server` with `sshd_config.d/00-onemind.conf` (key-only, `AllowUsers admin`) | `openssh-server` 10.0p1 | ALREADY NATIVE | n/a | n/a |
| 71 | SSH host keys | one-line `ssh-keygen` per key type into `/data/onemind/ssh` (`onemind-ssh-hostkeys.service`) | `ssh-keygen -A` (writes under `<prefix>/etc/ssh`) | KEEP CUSTOM: the image ships no host keys and `/etc/ssh` is read-only; it already uses Debian's `ssh-keygen` | n/a | n/a |
| 72 | Calendar, contacts | `radicale` via `gunicorn` on a private socket | `radicale` 3.5.3 | ALREADY NATIVE | n/a | n/a |
| 73 | Outgoing mail | `msmtp` | `msmtp` | ALREADY NATIVE | n/a | n/a |
| 74 | Desktop apps | `flatpak` with one system installation on `/data` (`os/rootfs/layers/onemind/etc/flatpak/installations.d/onemind.conf`) | `flatpak` 1.16.6 | ALREADY NATIVE | n/a | n/a |

### Image, updates, boot, first boot, the platform stack

| # | Area | What OneMind does today | Debian-native way (trixie) | Verdict | Effort | Risk |
|---|---|---|---|---|---|---|
| 75 | Package security updates | none on the box: the whole read-only image is replaced through RAUC A/B; CI rebuilds from a pinned snapshot and checks CVEs with `debsecan`/VEX (`os/update/debian-vex.py`, `Containerfile:487`) | `unattended-upgrades` 2.12 (used only for `deploy/install.sh` boxes, `docs/leap/core/UPDATES.md:32`) | KEEP CUSTOM, see "Why the image model wins" below | n/a | n/a |
| 76 | A/B updates and rollback | RAUC 1.15.2 built from the pinned tag (`Containerfile:57-62,268`); Debian's `rauc` refused in the build | `rauc` 1.13-3+deb13u1 | KEEP CUSTOM: locked stack decision (RAUC A/B with health-gated rollback, `CLAUDE.md`), the 1.15 `efi` backend features used by the signed-UKI route (D-019, D-043) are newer than 1.13 | n/a | n/a |
| 77 | Boot counting, health gate | RAUC marks a slot good after `onemind-health-gate` passes; firmware `BootNext`/`BootOrder` through `efibootmgr` (`os/rauc/onemind-efi-entries`), grubenv on the GRUB route | `systemd-boot` 257 boot counting + `systemd-bless-boot` + `boot-complete.target` | KEEP CUSTOM for the mechanism (D-019/D-043 chose RAUC's `efi` route with firmware-direct UKIs; `systemd-bless-boot` only works with `systemd-boot`). **INVESTIGATE** a small part: order the health gate `Before=boot-complete.target` so other systemd units can use the standard "this boot is good" hook. | S | Low |
| 78 | First boot | `onemind_firstboot.py` (2,111 lines): role, per-box secrets, box CA, NATS keys, Headscale, backups, kiosk default; `systemd-firstboot` masked (`Containerfile:426`); a small NoCloud seed reader for bare metal; cloud boards use Debian `cloud-init` | `systemd-firstboot` 257 (locale, zone, root password into `/etc`), `cloud-init` 25.1.4, `systemd-tmpfiles` | KEEP CUSTOM: nearly all of it is OneMind's own setup, and `systemd-firstboot` writes `/etc`. Pulling `cloud-init` (Debian `python3` and its modules) onto every bare-metal box just to read a seed is heavier than the reader. Part worth a look: the folders made by `ensure_*` functions could move to `tmpfiles.d`, as `onemind-backup.conf`, `onemind-flatpak.conf` and others already do. | n/a | n/a |
| 79 | Host extensions | `systemd-sysext` and `systemd-confext`, signed images only (`Containerfile:425`, drop-ins `10-onemind-signed-only.conf`) | systemd 257 | ALREADY NATIVE | n/a | n/a |
| 80 | Containers, Kubernetes | k3s v1.37.2 from upstream, sha256-pinned (`Containerfile:277`, `os/versions.lock.yaml:48`) | not in trixie (only `kubernetes-client` 1.32.3 and `containerd` 1.7.24) | KEEP CUSTOM: no k3s package exists; locked stack decision; Debian's client is five minor versions behind | n/a | n/a |
| 81 | Message bus, mesh | NATS v2.15.3, Headscale and a hardened Tailscale client, all from pinned upstream (`Containerfile:81-104,296-299`) | `nats-server` 2.10.27 in trixie; headscale and tailscale not in trixie | KEEP CUSTOM: NATS must equal the `go.mod` version (`os/versions.lock.yaml:121`) and the stack decisions D-029/D-042 rely on newer JetStream; mesh is D-025/D-044 (own hardened client build) | n/a | n/a |
| 82 | Backups engine | restic 0.19.1 from upstream, the agent refuses any other sha256 (`Containerfile:301`) | `restic` 0.18.0-1+b4 (`borgbackup` 1.4.0 also packaged, but restic is the chosen engine) | **INVESTIGATE** | S | Medium: list what 0.19 gives that OneMind uses; if nothing, take Debian's package (security fixes through the snapshot) and pin its sha256 per snapshot instead. |
| 83 | Gateway runtime | Python 3.12.16 from python-build-standalone, fetched and hash-checked by `uv` (`Containerfile:176-190`), plus wheels from PyPI | `python3` 3.13.5-1 | **INVESTIGATE** | L | Medium: biggest single "not Debian" piece in the image. Debian's interpreter would get Debian security updates and share one Python with `cloud-init` on cloud boards. Needs: every locked wheel available for 3.13 (native ones like `pydantic-core`), the venv built on Debian's `python3-venv`, and the reproducible `.pyc` step kept. Wheels stay from PyPI either way (Debian does not package most of them at the locked versions). |

(83 rows; row 77 is counted once, as KEEP CUSTOM, below.)

## Why the image model wins over unattended package updates

`unattended-upgrades` installs new `.deb` files into the running system one package at a time. On OneMind that cannot work and would be worse if it could:

1. **The root is read-only.** There is nowhere for `dpkg` to write. That is a feature: nothing on the box can change the OS by accident or by an attack.
2. **All or nothing.** A RAUC update writes a whole new, tested image into the other slot. If it fails to boot or the health gate says no, the box goes back to the old slot by itself. A half-finished `apt upgrade` after a power cut has no such way back.
3. **Every box runs exactly what CI tested.** The image is built from one pinned Debian snapshot and checked (boot battery, CVE scan with `debsecan` and VEX). Package-by-package updates make every box a little different.
4. **The security fixes are the same.** The image is rebuilt from a newer Debian snapshot, so Debian's security fixes still arrive, through the signed update channel instead of `apt`.

Where unattended updates do win: a OneMind install on someone's own Debian machine (`deploy/install.sh`), which has a writable root. That path already uses them (`docs/leap/core/UPDATES.md:32`).

## Counts

| Verdict | Count | Rows |
|---|---|---|
| ALREADY NATIVE | 53 | 1, 2, 5, 7, 9-13, 15, 20-25, 27-29, 31, 33, 36-46, 48-50, 52-59, 61, 62, 67-70, 72-74, 79 |
| KEEP CUSTOM | 15 | 4, 8, 14, 16, 19, 34, 51, 63, 71, 75, 76, 77, 78, 80, 81 |
| SWITCH | 4 | 3, 6, 26, 60 |
| INVESTIGATE | 11 | 17, 18, 30, 32, 35, 82, 83; plus areas not built yet or unconfirmed, to build on native: 47, 64, 65, 66 |
| **Total** | **83** | |

Row 39 (UPS) counts once, as ALREADY NATIVE. Row 77 counts once, as KEEP CUSTOM; its small `boot-complete.target` follow-up appears in the switch list below.

## Ranked switch list

**Landed since the audit:** [#1748](https://github.com/onemindos/ONEMINDOS/pull/1748) wired the health gate to `boot-complete.target` (row 77) and kept the existing machine ID, journal and unlock paths (rows 17, 30 and 32). [#1752](https://github.com/onemindos/ONEMINDOS/pull/1752) adopted `systemd-repart` and `systemd-growfs` on boards with the OneMind data partition type (row 18). [#1753](https://github.com/onemindos/ONEMINDOS/pull/1753) switched the clock wait, resolved settings, system accounts and QR codes (rows 3, 6, 26 and 60) and kept upstream restic 0.19.1 (row 82).

### Clear switches (do in the next OS clean-up train)

| Rank | Switch | Packages to add / remove | Custom files that go or shrink |
|---|---|---|---|
| 1 | **System users through `sysusers.d`** (row 26) | none (systemd) | the `groupadd`/`useradd` block in `os/rootfs/Containerfile:332-350` becomes `os/rootfs/layers/onemind/usr/lib/sysusers.d/onemind.conf` (uids/gids 961-965 unchanged); the duplicate `onemind-kiosk` line is reconciled (one home dir) |
| 2 | **Clock wait through Debian's `chrony-wait.service`** (row 3) | none (`chrony` already in); Ubuntu hedge uses `systemd-time-wait-sync.service` | `os/rootfs/layers/onemind/usr/lib/onemind/clock-wait` and `onemind-clock-wait.service` go; new drop-in `chrony-wait.service.d/10-onemind.conf` (socket `chronyc -n waitsync 60 1.0 0 1`, `-` prefix, 80 s timeout, same sandbox); `onemind_firstboot.py` `wait_for_clock` starts the unit instead of the script; `test/unit` tests for `clock-wait` are replaced by unit-file checks |
| 3 | **QR from `qrencode`** (row 60) | add `qrencode` (pulls `libqrencode4`) to `os/rootfs/packages/debian-common.txt` | about 190 lines of `onemind_screen.py:23-214` (`_gmul`, `_rs`, `_codewords`, `_bch`, `_penalty`, `qr_matrix`) become one `subprocess.run(["qrencode", "-t", "UTF8", ...])`; `test/unit/test_screen.py` vectors are replaced with a round-trip check |
| 4 | **Explicit `LLMNR=no` and `MulticastDNS=no` in resolved** (row 6) | none | two lines in `os/rootfs/layers/debian-services/etc/systemd/resolved.conf.d/20-onemind-unbound.conf` (and a NetworkManager-board equivalent if resolved is configured there separately) |

### Candidates after a short investigation, ranked by value

| Rank | Candidate | Native target | What it would replace | First check | Status |
|---|---|---|---|---|---|
| 5 | Gateway on Debian `python3` 3.13.5 (row 83) | `python3`, `python3-venv` | the python-build-standalone download in `os/rootfs/Containerfile:176-190` and `fetch-onemind uv` for the target interpreter | `uv lock` against 3.13 and a wheel-availability check for every locked package | open |
| 6 | Grow `/data` with `systemd-repart` + `x-systemd.growfs` (row 18) | `systemd-repart` 257.13 | most of `os/rootfs/layers/base/usr/lib/onemind/data_extend.py` (GPT boards only; the Pi keeps `rpi5-grow`) | does `systemd-growfs` resize the LUKS2 mapping (UNVERIFIED); repart.d for every partition in `os/boards/*/layout.yaml` | open |
| 7 | restic from Debian (row 82) | `restic` 0.18.0 | the `fetch-onemind restic` step and its pins | list the 0.19 features OneMind uses | open |
| 8 | Machine id as a systemd credential (row 30) | `system.machine_id` credential / `systemd.machine_id=` | `machine-id-keep`, `onemind-machine-id.service`, then most of `journal-keep` (row 32) | when `systemd-stub` companion credentials reach PID 1 on a firmware-direct UKI boot | **Checked 2026-12-06: KEEP CUSTOM.** No native source reaches PID 1 before `/data` is unlocked; see "Results of the checks" below |
| 9 | Unlock `/data` through `/etc/crypttab` (row 17) | `systemd-cryptsetup-generator` | the attach path of `data_encrypt.py` (first-boot formatting and re-seal stay) | a `nofail` crypttab line that is harmless on a plain-btrfs box and keeps recovery mode working | **Checked 2026-12-06: KEEP CUSTOM.** A crypttab line would need three drop-ins and still the custom script, and would break pre-registered E2/E3/ES2/ES3; see below |
| 10 | Health gate before `boot-complete.target` (row 77) | systemd's standard target | nothing removed; one `Before=` and a `WantedBy=` in `os/gate/onemind-health-gate.service` | that no Debian unit misbehaves when `boot-complete.target` is reached late | **Done 2026-12-06** (PR for branch `alpha/deb-systemd-ways`): `Before=` + `RequiredBy=boot-complete.target`; QEMU F45 |

Lower value, look when nearby: `media-types` for file types (row 64), `tmpfiles.d` for the first-boot folders (row 78), `systemd-coredump` with `Storage=none` (row 34), TPM-sealed app-secret key with a kit copy (row 35).

### Results of the checks for ranks 8-10 (2026-12-06, founder: "Debian native first", "get on it now")

Sources: systemd v257 source (`src/core/import-creds.c`, `src/shared/machine-id-setup.c`, `src/core/main.c`, `units/boot-complete.target`, `man/systemd.special.xml`), RAUC v1.15.2 (`data/meson.build`) and meta-rauc (`recipes-core/rauc/files/rauc-mark-good.service`), all read on GitHub at those tags; and this repo's units and scripts named below. Nothing was booted for this note; the QEMU cases named are what CI runs.

**Rank 10, health gate before `boot-complete.target`: done.** `os/gate/onemind-health-gate.service` now has `Before=boot-complete.target` and `[Install] RequiredBy=boot-complete.target` (the Containerfile's `systemctl enable` makes the link), exactly the wiring `systemd.special(7)` asks of a unit that decides whether the boot succeeded. The gate is `Type=notify` and sends `READY=1` only after its decision, and a bad trial reboots or fails, so the target is never reached on a bad boot. RAUC stays the A/B decider (the gate runs `rauc status mark-good`; RAUC 1.15.2 installs no `rauc-mark-good.service`, and the image ships none). The target is not part of the boot transaction unless a unit pulls it in, and none does yet, so no boot changes; units such as `systemd-bless-boot.service` or meta-rauc's `rauc-mark-good.service` (`After=` + `Requires=boot-complete.target`) can now rely on it. Proof: `test/unit/test_boot_complete.py`; QEMU F45 (`test/qemu/CRITERIA-FIRSTBOOT.md` section 42) checks the loaded wiring and starts the target after the gate's result; the T-battery's trial and rollback cases keep proving the gate itself. Same unit file on the signed-UKI route and the GRUB route.

**Rank 8, machine id from a systemd source: keep `machine-id-keep` (and `journal-keep`).** PID 1 sets up the machine id as its first act (`main.c` calls `machine_id_setup()` before any unit), and `/data` is unlocked much later, by `onemind-data-encrypt.service` in the real root (the initrd is Debian's initramfs-tools, with no systemd in it). The native sources PID 1 reads are: `/etc/machine-id`, the kernel command line (`systemd.machine_id=`) and the `system.machine_id` credential. None works here:
- `systemd.machine_id=`: the signed UKI's command line is fixed at build time and the same on every box (the stub ignores a loader's command line under Secure Boot). Only the GRUB route could pass a per-box value, from grubenv, so the two routes would differ and Raspberry Pi and Jetson have neither.
- `system.machine_id` credential from a `*.cred` file beside the UKI: `systemd-stub` puts it in the initrd at `/.extra/credentials/`, but PID 1 imports from there only when it runs inside the initrd (`import-creds.c`, `import_credentials_boot()` returns early when `!in_initrd()`). With initramfs-tools there is no systemd in the initrd, so the credential never reaches PID 1. The other credential sources are SMBIOS type 11 (VMs) and the signed command line.
- `/etc/machine-id` as a link to `/data`: at PID 1 start the link dangles (`/data` is locked), and on a read-only root `machine_id_setup()` then fails ("System cannot boot: Missing /etc/machine-id and /etc is mounted read-only"), leaving no id for journald and D-Bus until `/data` opens. Worse than today.
- `systemd-machine-id-commit` writes the transient id into `/etc/machine-id`, which is read-only here. `ConditionFirstBoot` is false on every boot of this image (PID 1 counts a first boot only when `/etc/machine-id` is missing or says `uninitialized`, `main.c`; the image ships an empty file, `os/assemble/assemble.py` `reset_machine_id`), so it cannot mark the box's first start either.
Moving the id out of `/data` (say, onto the unencrypted ESP) would add a second per-box state store and a migration that writes the ESP, for the same result as today. So the box's id stays on `/data`, put back by `machine-id-keep` with one journald restart; the box name from #1720 (derived from that id) is unchanged by this note. `journal-keep` stays too: journald's `Storage=auto` needs the folder it makes, and its pruning of old per-boot folders matters for boxes made before `machine-id-keep`.

**Rank 9, unlock `/data` through `/etc/crypttab`: keep `onemind-data-encrypt.service` as the unlock.** The engine is already Debian's: `data_encrypt.py` calls `/usr/lib/systemd/systemd-cryptsetup attach onemind-data <dev> none luks,tpm2-device=auto,headless=true,discard`, the same program and options a crypttab line would give the unit `systemd-cryptsetup-generator` makes for `onemind-data`. What the generated unit cannot do, each found in the current code:
- **Plain boxes.** ext4 boxes (before #152) and btrfs boxes without a TPM have the same partition label. A `luks` crypttab line on them fails the generated unit, and a failed unit fails the health gate. Avoiding that needs an `ExecCondition=` drop-in that runs OneMind's own check.
- **Armed factory reset.** `reset_armed()` refuses to open the disk when a reset is waiting on the ESP (a passphrase box would otherwise ask for a passphrase of data the owner just chose to erase, and a headless box would wait for ever). A second `ExecCondition=` drop-in, again OneMind's code.
- **First boot.** The partition is blank until `data_encrypt.py` formats it; an ordering drop-in is needed.
- **TPM refused, re-seal.** After a firmware, dbx or Secure Boot change the TPM refuses; today the box asks once (`RECOVERY_PROMPT`, the wording the pre-registered E3/ES3 cases wait for), opens the disk with that key and re-seals the TPM with it. The generated unit would ask with systemd's own wording and keep the key to itself, so no re-seal: the box would ask at every start. Keeping the re-seal means `headless=true`, a failed generated unit, and the custom flow after it.
- **The device name.** The only box-independent name for the partition, `PARTLABEL=onemind-data`, is moved to the unlocked mapper by `70-onemind-data-crypt.rules` so `/etc/fstab` stays one line for every kind of box. A crypttab source with that name would see the link move to its own output once unlocked (the generated unit has `BindsTo=` that device; what systemd then does was not booted here, UNVERIFIED); a per-box `PARTUUID=` cannot be written into the read-only `/etc`.
- **Console lines the battery judges.** E2/ES2 wait for `data disk unlocked (tpm2)` and E4 for `the data disk is locked`, both printed by `data_encrypt.py`; these criteria are pre-registered and cannot change.
- **#1733.** `onemind-data-rollback.service` (branch `alpha/update-snapshot-rollback`) orders `After=onemind-data-encrypt.service`; it would have to move to the generated unit.
So the crypttab route is three drop-ins plus the same script, not simpler, and riskier for the owner's data. The first-boot encryption and the re-seal have no native equivalent either way (systemd has no "format if blank by a TPM rule" or "re-seal after a refused unlock" step; `systemd-repart Encrypt=tpm2` formats, but knows neither the no-TPM rule of D-020 nor the fail-closed late-TPM case).

## Custom code that duplicates a Debian tool

Only three real duplicates were found. Everything else that looks custom either drives the Debian tool (`nft`, `nmcli`, `avahi-publish`, `smartctl`, `systemd-cryptenroll`, `mtr`, `kanshi`, `upsmon`) or exists because the root is read-only.

| Custom code | Debian tool it duplicates | Row |
|---|---|---|
| QR encoder in `onemind_screen.py:23-214` | `qrencode` | 60 |
| `clock-wait` loop | `chrony-wait.service` / `systemd-time-wait-sync.service` | 3 |
| `useradd`/`groupadd` in the Containerfile, plus a second kiosk definition | `systemd-sysusers` | 26 |

Smaller overlaps that stay, with the reason: the GPT entry rewrite in `data_extend.py` (repart, row 18, investigate first); the NoCloud seed reader in `onemind_firstboot.py` (`cloud-init` is too heavy for bare metal, row 78); `grub_pbkdf2` in `onemind_firstboot.py:437-442` (`grub-mkpasswd-pbkdf2` from `grub-common` is interactive, and the Python version is five lines with the password never on a command line); the Wake-on-LAN packet in `wake.py` (row 14).

## What this does not cover

- Package sizes and closures: not measured here (no image build). Any switch that adds a package checks `/usr/lib/onemind/packages.txt` in CI, as the package list comments ask.
- Licences of the packages to add (`qrencode` is LGPL-2.1 according to Debian's copyright file, UNVERIFIED here; check under D-035 before adding).
- Board-specific images (Jetson L4T, Raspberry Pi firmware) beyond their package lists.
