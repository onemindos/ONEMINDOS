# Hardware support and the OS base: what Debian 13 gives OneMind natively

Area: firmware, kernels, microcode, power, graphics, printers and scanners, laptop and tablet parts, sensors, memory-pressure tools, boot and image tools, installers.
Evidence: every name, version, section and size below comes from the shared Debian index (trixie, trixie-backports, forky); sizes are "Installed-Size" of the package itself, not download size and not dependencies. Licences were read from Debian's own `debian/copyright` files. This is not legal advice. Anything not checked is marked UNVERIFIED.

## (a) Answer first

1. Debian 13 already covers almost all hardware we need: 40 `firmware-*` packages, a normal kernel (6.12.117), a realtime kernel (PREEMPT_RT) and a small cloud kernel, CPU microcode for Intel and AMD, `fwupd` for device firmware, Mesa for Intel/AMD graphics, and 25 `printer-driver-*` packages.
2. The image already uses the right core: systemd, `systemd-repart`, `systemd-zram-generator`, `fwupd`, `thermald`, `power-profiles-daemon`, both microcodes, six firmware packages, `smartmontools`, `nvme-cli`, `rasdaemon`, `cups`. The gap is small: sensors and USB safety, more wifi/audio/Bluetooth firmware, memory-pressure protection, and hardware inventory.
3. Almost all of the firmware is NOT free software (section `non-free-firmware`): it works and Debian ships it, but it is binary only. Sovereign rule: ship it, label it, let the owner see it, never depend on a vendor account.
4. Debian has native building blocks for everything in our image pipeline (`mkosi`, `systemd-ukify`, `sbsigntool`, `dracut`, `rauc`, `systemd-repart`, `erofs-utils`, `ostree`, `swupdate`, `live-build`, `debos`, `calamares`). We use only some on purpose; the rest are options, not gaps.
5. What Debian lacks here: current NVIDIA driver branch (only 550), Intel NPU / OpenVINO / oneAPI compute runtime, Coral and Hailo accelerators, Intel IPU6 webcam stack, several gaming-hardware drivers (see (e)).

## (b) Add to the base image (small, useful on every box)

Total of this table: 97.2 MB installed, of which 93.2 MB is firmware (the six firmware packages); the non-firmware tools are 4.0 MB.

| Package | Version | Component | Size MB | Licence | What it gives a OneMind box |
|---|---|---|---|---|---|
| earlyoom | 1.8.2-1 | main | 0.09 | MIT (Expat) | Kills the biggest runaway program before the box freezes; pairs with zram. Protect k3s and the gateway by name |
| upower | 1.90.9-1 | main | 0.31 | GPL-2+ | Battery and AC facts over D-Bus for laptops, tablets, and a "running on battery" banner |
| iio-sensor-proxy | 3.7-3 | main | 0.13 | GPL-2 / GPL-2+ | Tablet orientation, ambient light, compass over D-Bus (screen auto-rotate, auto-brightness) |
| usbguard | 1.1.3+ds-3 | main | 0.57 | GPL-2+ | Blocks unknown USB devices until the owner approves (stops "BadUSB" sticks); fits our approval rule |
| bolt | 0.9.8-1 | main | 0.50 | LGPL-2.1+ | Thunderbolt/USB4 device authorisation (docks, external GPUs) |
| irqbalance | 1.9.4-1+deb13u1 | main | 0.15 | GPL-2 | Spreads hardware interrupts across CPU cores on many-core servers (R530, mini PCs) |
| lshw | 02.19.git.2021.06.19.996aaad9c7-2.1 | main | 0.95 | GPL-2+ | Full hardware inventory as JSON: feeds a "this box" hardware screen |
| hwinfo | 21.82-1.1+b2 | main | 0.08 | GPL-2 | Second opinion inventory, good for support bundles |
| libinput-tools | 1.28.1-1+deb13u1 | main | 0.93 | MIT (Expat) | `libinput` debug tools: proves touch, pen and mouse work on a new device |
| evtest | 1:1.35-1 | main | 0.07 | GPL-2+ | Raw input-event check for buttons, touchscreens, scanners |
| hdparm | 9.65+ds-1.1 | main | 0.24 | BSD-2-Clause-style (own "hdparm" licence) and GPL-2+ | Old-disk and USB-disk tuning (SMART is already covered by `smartmontools`) |
| firmware-linux-free | 20241210-2 | main | 0.09 | GPL-2+ and others (free) | The few firmware blobs Debian can ship as free software |
| firmware-sof-signed | 2025.01-1 | non-free-firmware | 34.18 | Intel SOF Firmware Release Licence (not free; Debian's copyright file says so) | Audio on most 2019-and-newer Intel laptops and mini PCs (speakers, mic) |
| firmware-mediatek | 20250410-2 | non-free-firmware | 45.23 | binary-redistributable (see (g)) | Wifi/Bluetooth on many 2022+ mini PCs and routers' parts (MediaTek, Ralink) |
| firmware-intel-misc | 20250410-2 | non-free-firmware | 13.20 | binary-redistributable (see (g)) | Misc Intel chips (description only; which chips: UNVERIFIED) |
| bluez-firmware | 1.2-13 | non-free-firmware | 0.35 | proprietary Broadcom (UNVERIFIED text) | Bluetooth for older Broadcom dongles |
| firmware-ath9k-htc | 1.4.0-110-ge888634+dfsg1-0.1 | main | 0.15 | free (built from source): BSD-3-Clause / BSD-3-Clause-Clear, some dual with GPL-2, plus Expat | The one wifi firmware that is FREE: AR9271 USB adapters, loved by radio hobbyists and sovereign builds |

Already in our image (do not re-add): amd64-microcode, intel-microcode, fwupd, fwupd-signed (our image lists this name, but the index has no `fwupd-signed` in any suite; the Debian 13 binary is `fwupd-amd64-signed`: check the image list), thermald, power-profiles-daemon, systemd-zram-generator, smartmontools, nvme-cli, rasdaemon, lm-sensors, firmware-iwlwifi, firmware-realtek, firmware-atheros, firmware-brcm80211, firmware-intel-graphics, firmware-amd-graphics, firmware-misc-nonfree, wireless-regdb, mesa-va-drivers, intel-media-va-driver, cups and friends.

Decision to ask Zeus: `firmware-linux` (0.36 MB metapackage, non-free-firmware) pulls in all the common firmware at once, for a "boots on anything" image. It is large; do it as an "Everything firmware" offline pack, not in the base (see kits).

Choose ONE power manager: we ship `power-profiles-daemon`; `tlp` (1.8.0-1) is the laptop-battery alternative. Debian's tlp lists no Conflicts in the index (only Depends), but TLP's own docs warn against running both: UNVERIFIED, test in the lab before offering both.

## (c) Kits for this area

A kit is a named set of packages a user can add. Sizes are `q.py size` totals (direct packages, not dependencies).

| Kit | Packages | Total | Licences | Delivery |
|---|---|---|---|---|
| 1. Laptop and Tablet Kit | upower, iio-sensor-proxy, libwacom-common, fprintd, libinput-tools, bolt, powertop, geoclue-2.0, xinput-calibrator, onboard, libcamera-tools, v4l-utils | 11.7 MB (without tlp) | GPL-2+, LGPL-2.1+, MIT, mostly GPL; all main | Base image (upower, iio-sensor-proxy, bolt already in (b)); rest as signed tool pack (sysext) |
| 2. Print and Scan Kit | printer-driver-gutenprint, printer-driver-escpr, printer-driver-brlaser, printer-driver-hpcups, hplip-data, sane-airscan, sane-utils, simple-scan, system-config-printer, printer-driver-cups-pdf, printer-driver-ptouch, printer-driver-dymo, foomatic-db-compressed-ppds | 23.2 MB | GPL-2+ (gutenprint, hplip also BSD-3/MIT), CUPS itself Apache-2.0 with GPL/LGPL exception; all main | Signed tool pack (sysext) plus offline pack. `ipp-usb`, `cups`, `avahi` are already in the image, so driverless (IPP Everywhere, eSCL) printers and scanners need nothing |
| 3. GPU and Compute Kit | mesa-vulkan-drivers, vulkan-tools, clinfo, mesa-opencl-icd, nvtop, radeontop, intel-gpu-tools, mesa-utils-bin, vdpauinfo | 235.8 MB | MIT/BSD for Mesa, GPL-3 for nvtop (a tool, not linked into anything); all main | Signed tool pack (sysext), Vulkan layer is big so keep out of base. NVIDIA stays a separate board (see below) |
| 4. Field Hardware and Diagnostics Kit | can-utils, i2c-tools, dfu-util, uhubctl, usb-modeswitch, libqmi-utils, libmbim-utils, modemmanager, cec-utils, stress-ng, memtester, linux-perf, sysstat | 44.2 MB | GPL-2, GPL-2+, LGPL-2.1+; all main | Signed tool pack (sysext) now; app container for the heavy diagnostics later. Catalog only for robotics: CAN, I2C, DFU talk to hardware but no robot work is started |

NVIDIA is not a kit; it is a board: `nvidia-kernel-dkms`, `nvidia-kernel-support`, `nvidia-modprobe`, `nvidia-smi`, `libcuda1`, `libnvidia-ml1`, `firmware-nvidia-gsp` = 160.1 MB, mostly `non-free` or `non-free-firmware` (`nvidia-modprobe` is `contrib`, version 570.133.07-1), driver branch 550.163.01-2. Our repo already does this in `os/boards/x86_64-efi-nvidia` (DKMS at build time, closed code opt-in, own RAUC compatible string). Keep it that way. Debian also has an open kernel module (`nvidia-open-kernel-dkms`, section contrib, 239.5 MB, MIT/GPL-2 dual per Debian copyright) which still needs the closed GSP firmware.

## (d) Coming in Debian 14 ("forky") or backports

The index lists only the `main` component for these two suites, so non-free items (NVIDIA, microcode, firmware) cannot be compared: UNVERIFIED.

| Item | Debian 13 | trixie-backports | forky (Debian 14, testing) |
|---|---|---|---|
| Kernel (`linux-image-amd64` meta) | 6.12.117-1 | 7.3.4-1~bpo13+1 | 7.3.6-1 |
| Mesa Vulkan (`mesa-vulkan-drivers`) | 25.0.7-2+deb13u1 | 26.1.6-1~bpo13+1 | 26.2.8-2 |
| fwupd | 2.0.20-1~deb13u1 | 2.1.7-4~bpo13+1 | 2.1.10-1 |
| thermald | 2.5.9-1 | 2.5.13-1~bpo13+1 | 2.5.13-1 |
| tlp | 1.8.0-1 | 1.10.2-2~bpo13+1 | 1.10.2-2 |
| libcamera | 0.4.0-7 | 0.5.2-3~bpo13+1 and 0.7.1-1~bpo13+1 (bpo; package names `libcamera0.5`, `libcamera0.7`) | 0.7.2-1 |
| nvidia-vaapi-driver | 0.0.13-1 | 0.0.18-1~bpo13+1 | 0.0.18-1 |
| systemd (ukify, repart, boot) | 257.13 | not listed | 262.2-1 |
| mkosi | 25.3-7 | not listed | 27.1-1 |
| tuned | 2.25.1-1 | not listed | 2.27.0-1 |
| libinput | 1.28.1 | not listed | 1.32.0-1 |
| iio-sensor-proxy | 3.7-3 | not listed | 3.9-1 |
| bluez | 5.82-1.1 | not listed | 5.88-1+b1 |
| dracut | 106-6 | not listed | 113-5 |
| rauc | 1.13-3+deb13u1 | not listed | 1.15.2-1 |
| `kiwi` image builder | not in 13 | not listed | 11.1.19-1 |

What it means: a bpo kernel 7.x is the cheap answer when brand-new hardware (new Wi-Fi, new GPUs) does not work on 6.12; Mesa 26.1 from backports does the same for new graphics. Rule: stay on stock 13 by default, offer "Newer hardware support" as a separate, tested board or RAUC slot, never mixed in.

## (e) Not in Debian 13 (people expect them)

| Thing | Status in index | Native alternative or our path |
|---|---|---|
| Current NVIDIA driver | only 550.163.01 (and Tesla 535) | NVIDIA's own repo, already used for the container toolkit with pinned hashes; keep it opt-in |
| CUDA (current) | `nvidia-cuda-toolkit` 12.4.131 exists (non-free); no package named `cuda` | Container images from NVIDIA for the model runner; Debian 12.4 for dev only |
| ROCm (full) | only parts: `libamdhip64-5` 5.7.1, `rocm-opencl-icd` 5.7.1 | AMD container images or AMD repo; Vulkan via Mesa for most inference |
| Intel NPU, OpenVINO, `intel-compute-runtime` | not found | Vendor repo or container; `libze1` 1.20.6 (Level Zero loader) is in Debian |
| Coral Edge TPU, Hailo | `edgetpu`, `libedgetpu`, `coral`, `hailo` not found | Vendor repo, sysext driver pack (our E4 extension point), CATALOG ONLY |
| Intel IPU6 webcams | `ipu6`, `intel-ipu6` not found | Rebuild vendor source into a signed driver sysext; `libcamera` 0.4 is in Debian |
| `tuxedo-drivers`, `ryzenadm` | not found | Rebuild upstream source as a sysext; niche laptop parts |
| `rtl8812au`, `rtl88xxau-dkms` (Wi-Fi monitor adapters) | not found | Use `firmware-ath9k-htc` (free) or `firmware-realtek` in-kernel drivers |
| Gaming pads/mice | `xpadneo`, `xone`, `openrazer` not found by those names (`openrazer-driver-dkms` 3.10.2 is in trixie main; `xpadneo-dkms` and `xone-dkms` exist only in forky, not trixie) | `openrazer-driver-dkms` in 13; xpadneo/xone only via forky or upstream source; the Debian "piper" is the mouse tool (see (f)) |
| `bootc`, `rpm-ostree`, `apt-ostree` | not in any suite | We chose RAUC A/B; `ostree` 2025.2-1 and `ostree-boot` exist if ever needed |
| `mender` | not found (only `mender-artifact`) | RAUC already chosen; `swupdate` 2024.12.1 is the other native option |
| `firecracker`, `cloud-hypervisor` | not found | `qemu-system-x86` 10.0.13 (62.9 MB) and `incus` 6.0.4 exist; microVMs are a later question |
| Nix (as `nix`), Guix | `nix-bin` 2.26.3 exists; `guix` not found | Not needed; Flatpak 1.16.6 is in the image |
| `systemd-sysext` / `systemd-sysupdate` as packages | no separate packages | These are parts of `systemd` 257.13; which binary package holds each: UNVERIFIED in the index. Our own lab (research-output/29) says sysext works on Debian 13 |
| `mkinitcpio` | not found | `initramfs-tools` 0.148.4 (default, in image) or `dracut` 106-6 |
| `hamradio` / `debian-iot` blends | not in trixie | Pick packages by name (see other area files) |

## (f) Name traps

| You may think | Debian's package is |
|---|---|
| `piper` = speech engine | `piper` 0.8-1 = a GTK app to configure gaming mice. Not a voice |
| `orca` = an AI or build tool | `orca` 48.1 = a screen reader for blind users (useful for accessibility, not an AI) |
| `psi` = a system tool | `psi` 1.5 = an XMPP chat client |
| `ink` = a drawing tool | `ink` 0.5.3 checks printer ink levels; the drawing app is `inkscape` |
| `systemd-boot` = the boot loader | `systemd-boot` = integration scripts; the loader file is `systemd-boot-efi` (+ `systemd-boot-efi-amd64-signed`) |
| `fwupd` = one package | `fwupd` is the daemon; `fwupd-amd64-signed` / `fwupd-unsigned` hold the UEFI binaries (Secure Boot) |
| `firmware-linux` = free firmware | `firmware-linux` = non-free metapackage; the free one is `firmware-linux-free` |
| `linux-image-6.12.107+deb13-amd64` | an older kernel still in the archive; use `linux-image-amd64` (6.12.117) |
| `nvidia-open` | no such package; use `nvidia-open-kernel-dkms` (contrib) |
| `nvidia-modprobe` | contrib (not non-free), version 570.133.07-1, newer than the 550 driver branch |
| `intel-media-va-driver` | free (main); `intel-media-va-driver-non-free` is a separate non-free build (what extra it adds: UNVERIFIED) |
| `shim-signed` vs `shim-helpers-amd64-signed` | different signed pieces of Secure Boot; do not swap |
| `tuned` | the power/latency profile daemon; `tuned-utils` are extras. It depends on `polkitd` |
| `i965-va-driver-shaders` | non-free, for very old Intel video; skip |
| `dracut-live`, `dracut-squash`, ... | optional parts of dracut, not separate tools |

## (g) Licence flags (not legal advice)

| Item | Section | What the licence says | Flag |
|---|---|---|---|
| `intel-microcode` | non-free-firmware | Intel text: redistribute in binary form unmodified, keep notices, do not use Intel's name, no modification | NOT FREE, keep unmodified; fine to ship, cannot be rebuilt by us |
| `amd64-microcode` | non-free-firmware | AMD binary-redistribution licence, shipped unaltered | NOT FREE, same as above |
| `firmware-nonfree` source (all firmware-* with 20250410 versions) | non-free-firmware | Dozens of vendor licences ("binary-redist-Intel", "-Qualcomm-Atheros", "-Realtek-permissive", etc.); 11 stanzas include "no reverse engineering, decompilation or disassembly" | NOT FREE; keep the licence texts in the image (`/usr/share/doc/*/copyright`) and in the owner-visible notice list |
| `firmware-linux-free`, `firmware-ath9k-htc`, `firmware-carl9170` | main | GPL-2+/GPL-2/CC0/MPL (mixed, free) | Free: the sovereign choice where it works |
| NVIDIA driver 550 (`nvidia-kernel-dkms`, `libcuda1`, `nvidia-smi`) | non-free | Proprietary; Debian's copyright file could not be fetched (`nvidia-modprobe` is contrib, a separate source) | NOT FREE; Debian's section says so; UNVERIFIED text |
| `nvidia-open-kernel-dkms` | contrib | MIT (Expat), BSD-3, Zlib, GPL-2.0+ | Free code, but needs closed GSP firmware (`firmware-nvidia-gsp`, non-free-firmware) |
| `displaylink-driver`, `broadcom-sta-dkms`, `r8168-dkms`, `intel-media-va-driver-non-free` | non-free | proprietary | NOT FREE: skip unless a user asks |
| Mesa (`mesa-vulkan-drivers`, `libgl1-mesa-dri`) | main | MIT, SGI, Khronos, BSD-3, some GPL-2 parts | Free. Video codec patents (H.264/H.265 hardware decode) are a legal, not licence, question: UNVERIFIED how Debian builds it |
| `power-profiles-daemon` 0.30-1.1, `nvtop`, `sbsigntool` | main | GPL-3 / GPL-3.0+ / GPL-3+ (sbsigntool also LGPL, CC0) | Strong copyleft. Run as separate programs, never link into Apache-2.0 OneMind code |
| `fwupd` | main | LGPL-2.1-or-later | Fine as a separate daemon |
| `cups` | main | Apache-2.0 with GPL-2/LGPL-2 exception | Compatible with our Apache-2.0 |
| `hplip` | main | BSD-3, GPL-2+, MIT | Free parts only; HP's proprietary plugin is not in Debian's package (the plugin's effect on some scanners: UNVERIFIED) |
| AGPL | none found in this area | | |

## (h) How it plugs into OneMind

| Thing | OneMind piece that would use it | Screen or control needed |
|---|---|---|
| lshw/hwinfo inventory | gateway `devices` router and node daemon heartbeat (`core/onemind_core/machines/devices.py`) | Devices screen: a "This box" card with CPU, RAM, disks, GPU, wifi, firmware blobs in use |
| fwupd | host helper `hostlink` runs approved actions (owner approves, AI never acts alone) | New "Firmware updates" row in Updates (`routers/osupdates.py` is for OS slots; device firmware needs its own action, e.g. `firmware.update`, with approval and a battery check) |
| upower, iio-sensor-proxy | display settings (`routers/display.py`) and the desktop shell | Battery chip in the top bar; rotate lock and auto-brightness toggles on the Display screen |
| usbguard | host helper + approvals | "New USB device: allow?" prompt, owner-only, same approval path as other actions |
| bolt | host helper | Same prompt for Thunderbolt docks |
| earlyoom + zram | `rasdaemon` already in image; gateway status | "Memory pressure" line in Health and a log entry when something is stopped |
| smartmontools, nvme-cli (ours) | `routers/storage_care.py` | Already built (TRIM, SMART, safe eject) |
| CUPS, `sane-airscan`, `ipp-usb` | none yet in gateway | A "Printers and scanners" Settings page: list, add by driverless address, test page, scan to Files. Needs gateway router + Files hook |
| Mesa/Vulkan/NVIDIA | `core/onemind_core/gpufit.py` (does this box have the GPU an app needs) | Show GPU, memory, driver and "fits / does not fit" in the app install sheet and Devices |
| can-utils, i2c, DFU, modems | plugin sockets E2/E3 (capability broker, sysext); driver packs E4 | Plugins screen: "Hardware tools pack" toggle, signed, with a plain-words permission list |
| systemd-ukify, sbsigntool, systemd-repart, dracut | image build and Lane S (signed UKI, D-019/D-043) | Build-time only; the box shows "Secure Boot: on/off, keys" in Security |
| linux-image-rt-amd64 | existing `x86_64-efi-rt` board | Board label in About; a notice "realtime kernel" |

Existing facts that limit us: `polkitd` is deliberately NOT in the image (first-boot check F24: only root, the host helper, may mount or flash). Three packages here depend on it: `fprintd` (fingerprint), `tuned`, `modemmanager`. Using them needs a deliberate exception or a different path (our passkeys and the host helper), so fingerprint login stays out of Kit 1's default for now. The NVIDIA DKMS modules are unsigned, and Secure Boot lockdown refuses unsigned modules: the GPU board needs module signing in the ceremony or a signed driver pack.

## (i) Next steps, in order

1. Add the (b) tool rows (4.1 MB, no firmware) to `os/rootfs/packages/debian-common.txt`, wire `lshw -json` into the Devices screen, and run first-boot checks (needs real hardware proof, not just a VM).
2. Decide the firmware rule with Zeus: base gets the (b) firmware (93 MB, +`firmware-ath9k-htc` free) and an "Everything firmware" offline pack (`firmware-linux` metapackage) for rescue USBs; show the non-free list in the owner notices.
3. Build the memory-pressure line: `earlyoom` with protected names (k3s, gateway), plus a Health entry; test with `stress-ng` from Kit 4 in the lab ring.
4. Build a `firmware.update` approved action over `fwupd` (already installed) and a "Printers and scanners" page over CUPS; both need approvals, tests and a screen, so hand them to the Codex agents as two separate issues.
5. Package Kits 1 to 4 as signed sysext tool packs; run a one-off check of sysext on the Debian 13 image; test a trixie-backports kernel 7.3 slot as "Newer hardware support" in the lab. NVIDIA module signing is decided in the key ceremony work.

Checked against the Debian 13 index: 110 packages checked, 11 corrected.
