<!-- SPDX-License-Identifier: Apache-2.0 -->
# 06 · Native master plan: Debian packages, kits, the AI structure and the apps, combined

**Date:** 2026-12-07 · **Status:** research synthesis, not a decision. Nothing is built by this file.
**Inputs:** the 14 area reports (`native/areas/`), the 4 pattern reports (`native/patterns/`), the 12 app audits (`native/apps/`), reports 01 to 05 and 07, and the founder calls of 2026-12-07.
**Ties to:** D-007 (Debian 13 base), the Debian-native-first rule (2026-12-06), the sovereign rule, D-027 (a person approves every physical action), D-035 (engine rules), D-041 (Spaces and kits), founder calls 2026-12-07 items 2, 5, 7 and 8.
**Evidence:** every package name, version, size and section comes from the Debian 13 index through the shared query tool, and every package below appears in an area report that was re-checked against that index. Sizes are "Installed-Size" of the named packages only; dependencies come on top (UNVERIFIED until a real build). Licences are the ones the area researchers read from Debian's copyright files; UNVERIFIED where marked. **This is not legal advice.**
**Machine-readable twin:** [`native/kits.json`](native/kits.json) (52 kits, same data as the catalogue below).

## 1. The answer first

**What we were missing.**
1. **The small tools.** Our image ships about 218 named Debian packages. Every area found cheap, free tools a box needs on day one that we do not ship: GPU checks, OCR, field-bus and GPS tools, security auditing, disk rescue, network diagnostics, codecs, fonts. None of the 109 packages in section 3 is in the image today (checked against our package list).
2. **A way to add Debian package sets after install.** The read-only image means `apt install` never runs on a box. The parts for add-ons exist (signed sysext support in the image, Flatpak, Market kits), but there is no kit manifest, no pack builder and no Software screen. So the 69,912 packages in Debian 13 are out of reach once a box is installed.
3. **Native local AI.** Debian 13 has the AI building blocks (PyTorch, ONNX Runtime, FAISS, Tesseract, open GPU drivers) but not the engines: `llama.cpp` and `whisper.cpp` are only in Debian 14 ("forky", the next release); `ollama` is in no Debian suite.
4. **Daily-use comfort in our own apps.** The 12 app audits average about 5 out of 10. The engines are mostly real; the everyday layer (search, alerts, voice, history, sync) is not.

**What changes.**
- **One base addition** of 109 small packages (280.04 MB direct, all but two firmware packages in `main`), in three groups: every box, desktop boards, firmware. Section 3.
- **One kit catalogue** of 52 de-duplicated kits (6,827 MB if someone installed all of them), every package in Debian 13 `main`, delivered as signed tool packs, offline packs or app containers. Section 4 and `kits.json`.
- **One AI structure** on the box, from GPU to approval queue, with Debian pieces where Debian has them and a rebuild of Debian's own source for the engines. Section 5.
- **One kit engine** (manifest, pack builder, Software screen, own small apt repository for what Debian lacks). Section 10.
- **A build order of 38 PR-sized tasks in 3 waves** for Codex agents; wave 1 needs no new architecture. Section 11.

## 2. System software in plain words

- **System software** is everything between the hardware and the apps you click: the kernel (talks to the chips), drivers and firmware, the boot chain, services (network, clock, disks, backups), shared libraries, and the desktop.
- An **operating system** is a chosen, tested stack of system software. Nobody writes it all: Ubuntu, Proxmox and Raspberry Pi OS all start from Debian's packages.
- A **package** is one piece of software plus its install rules (a `.deb` file). **APT** is Debian's tool that downloads packages and everything they depend on.
- **Yes, we are becoming an OS maker.** We do not write the kernel or APT. We pick, pin, test, sign and ship Debian parts as one product, plus our own layer (gateway, daemon, dashboard, Legacy). That makes OneMind a **Debian derivative**.
- On a OneMind box **APT runs only when we build the image**. The box swaps whole signed images (A/B with RAUC). People add software through four layers instead: kits, Flatpak apps, settings overlays (confext) and signed tool packs (sysext).
- A **kit** is a named list with a purpose ("Map Maker"); a **pack** is the signed thing a kit becomes; a **sysext** is a signed add-on image that lays extra programs over the read-only system and can be removed.
- Full explainer with a picture of the layers: [`native/patterns/package-management-system.md`](native/patterns/package-management-system.md) Part 1.

## 3. Base image additions (one table)

All 109 are absent from our image today. No service is switched on by default (babeld, batctl, usbguard enforcement and auditd rules wait for the owner or for a later PR). Install with Recommends off, as the image does now. Licence column is the Debian copyright reading from the area report.

| Package(s) | Area | Size MB | Licence | Why every box wants it |
|---|---|---|---|---|
| **Group A: every box (90 packages, 133.45 MB)** | | | | |
| libvulkan1, vulkan-tools | ai-llm | 2.11 | Apache-2.0 / MIT | Proves the GPU works; feeds the Hardware card |
| ocl-icd-libopencl1, clinfo | ai-llm | 0.35 | BSD-2 / Apache-2.0; GPL-3+ (clinfo) | The OpenCL door plus a one-line compute check |
| nvtop | ai-llm | 0.22 | GPL-3+ | Live GPU load and memory for any vendor |
| tesseract-ocr, tesseract-ocr-eng | ai-llm, knowledge | 6.16 | Apache-2.0 | Offline text from photos and scans; Files and Legacy search |
| zbar-tools | ai-llm | 0.10 | LGPL-2.1+ | Reads QR codes: pairing, kit codes, box codes |
| can-utils | robotics, iot-home | 0.71 | GPL-2 (BSD-3 parts) | See and test a CAN bus (generators, batteries, vehicles) |
| gpiod, python3-libgpiod | robotics, iot-home, health | 0.36 | GPL-2+ / LGPL-2.1+ | Read and switch GPIO pins (Pi 5, Jetson, relays) |
| i2c-tools, python3-smbus, spi-tools | iot-home, health | 0.41 | GPL-2+ / LGPL-2.1+; GPL-2 | Find and read sensors on I2C and SPI |
| python3-serial, picocom | robotics, iot-home, developer | 0.55 | pyserial permissive; GPL-2+ | Talk to serial devices: GPS, radios, UPS, a dead box's console |
| python3-pymodbus, mbpoll | health, robotics | 0.62 | BSD-3 / MIT; GPL-3+ | Modbus for inverters, pumps, meters; one-line wire test |
| digitemp | health | 0.24 | GPL-2+ | 1-Wire temperature probes (freezer, greenhouse, tank) |
| v4l-utils | robotics, media | 2.67 | GPL-2 / GPL-2+ | List and test USB cameras and capture cards |
| linuxptp, pps-tools, gpsd-tools | gps-maps | 2.13 | GPL-2+; GPL-2+; BSD-2 | GPS as an exact offline clock (founder call 5) |
| mosquitto-clients, mdns-scan | iot-home | 0.31 | EPL-2.0 or EDL-1.0; GPL-2+ | "Is my sensor talking?" and "what is on my LAN?" |
| babeld, batctl | radio-mesh | 0.40 | MIT; GPL-2 | Box-to-box mesh routing, off until the owner turns it on |
| multimon-ng, rtl-433 | radio-mesh | 1.31 | GPL-2+ (GPL-3+, Apache parts) | Receive-only pager and 433/868 MHz sensor data with the RTL-SDR we already ship |
| kiwix-tools, libkiwix14, libzim9 | knowledge | 3.22 | GPL-3+ | Serve offline Wikipedia and manuals with no container |
| sane-utils, sane-airscan | knowledge | 1.12 | GPL-2+ (SANE exception) | Scanning, the twin of the printing we already ship |
| qpdf | knowledge | 0.33 | Apache-2.0 | Merge, split, repair PDFs |
| hunspell, hunspell-en-us | knowledge | 2.21 | MPL-1.1 / GPL-2 / LGPL-2.1 | Offline spell check for Notes and Legacy |
| manpages | knowledge, developer | 1.63 | GPL-2+ and man-pages copyleft | The Linux manuals, readable offline |
| auditd | security | 0.73 | GPL-2 (LGPL libs) | Kernel audit trail of logins, sudo and key changes |
| usbguard | security, hardware | 0.57 | GPL-2+ | Unknown USB devices wait for a person to allow them |
| apparmor-utils | security | 0.55 | GPL-2 | Health check proves our AppArmor profiles enforce |
| debsums, debsecan, debian-security-support | security | 0.37 | GPL-2+; GPL-2.0-only / GPL-3+ | File check, known CVEs, honest end-of-support list |
| libpam-u2f | security | 0.09 | BSD-2 / GPL-2+ | YubiKey sign-in on the box's own screen and sudo |
| age | security | 6.66 | BSD-3 | Simple file encryption for recovery kits and exports |
| gddrescue, testdisk, par2 | storage | 2.18 | GPL-2+; GPL-2 | Rescue a dying disk, find lost files, repair exports |
| hdparm | storage, hardware | 0.24 | GPL-2+ (BSD-2 parts) | Spin-down and secure erase for the factory wipe |
| btrfs-compsize, exfatprogs, ntfs-3g, libarchive-tools | storage | 2.07 | GPL-2 / GPL-2+; BSD-2 | Real compression savings; camera and Windows disks; "extract here" |
| tcpdump, iperf3, bind9-dnsutils, traceroute | network | 2.07 | BSD-3; BSD-3-iperf; MPL-2.0; traceroute UNVERIFIED | See packets, measure speed, prove DNS, find where a path breaks |
| vnstat, lldpd, conntrack | network | 1.04 | GPL-2; ISC / BSD; GPL-2+ | Data use per link, switch port, firewall table |
| systemd-journal-remote, systemd-container | network | 2.26 | LGPL-2.1+ | Node logs to the hub without a log stack; the tool to build and test packs |
| earlyoom, irqbalance | hardware | 0.24 | MIT; GPL-2 | Kill a runaway program before the box freezes; spread interrupts |
| upower, iio-sensor-proxy, bolt | hardware | 0.95 | GPL-2+; GPL-2; LGPL-2.1+ | Battery, screen rotation, Thunderbolt dock approval |
| lshw, hwinfo | hardware | 1.03 | GPL-2+; GPL-2 | Hardware inventory as JSON for the "this box" screen |
| libinput-tools, evtest | hardware | 1.00 | MIT; GPL-2+ | Prove touch, pen and buttons work on new hardware |
| git | developer | 48.00 | GPL-2 | Config-as-code (#1324); every agent assumes it (the largest row: see question 1) |
| tmux, ripgrep, fd-find | developer | 9.75 | ISC / BSD; Unlicense or MIT; MIT or Apache-2.0 | A shell that survives a dropped link; fast search for people and agents |
| strace, lsof, tree, xxd | developer | 3.76 | LGPL-2.1+; Purdue; GPL-2+; Vim | "What is it doing", "who holds this file" |
| ffmpeg | media | 2.62 | GPL-2+ binary (patent note, section 8) | Convert, trim, thumbnail any audio or video |
| alsa-utils, pipewire-alsa | media | 2.80 | GPL-2; MIT / LGPL-2.1+ | Prove speakers and microphone work |
| gstreamer1.0-tools, -plugins-base, -plugins-good, gstreamer1.0-pipewire | media | 11.04 | LGPL-2+; MIT / LGPL-2.1+ | Camera and stream pipelines, screen capture |
| libheif1 | media | 2.65 | LGPL-3+ | Open iPhone and Android HEIC photos |
| gphoto2, libgphoto2-6t64 | media | 3.62 | GPL-2+ / LGPL-2+ | Pull photos off a plugged-in camera |
| **Group B: desktop boards only (15 packages, 66.93 MB)** | | | | |
| fonts-noto-core, fonts-noto-color-emoji | desktop | 52.31 | OFL-1.1; Apache-2.0 | No empty boxes for world scripts; colour emoji |
| fonts-liberation, fonts-jetbrains-mono | desktop | 11.47 | OFL-1.1; Apache-2.0 | Office files lay out right; a good terminal font |
| lxpolkit | desktop | 0.05 | GPL-2+ | The missing password prompt for privileged desktop actions |
| cliphist, slurp, swappy, wf-recorder | desktop | 2.38 | GPL-3.0; Expat | Clipboard history, region screenshots, markup, screen recording |
| wlsunset, wob, wdisplays | desktop | 0.26 | Expat; ISC; GPL-3+ | Night light, volume bar, drag-and-drop screen layout |
| xdg-terminal-exec, xdg-user-dirs, libnotify-bin | desktop | 0.47 | GPL-3+; GPL-2+; LGPL-2.1+ | Swap terminals; standard folders; script notifications |
| **Group C: firmware (4 packages, 79.66 MB)** | | | | |
| firmware-sof-signed | hardware | 34.18 | non-free-firmware (Intel SOF licence) | Sound on most 2019+ Intel laptops and all-in-ones |
| firmware-mediatek | hardware | 45.23 | non-free-firmware (binary redistributable) | Wi-Fi and Bluetooth on many 2022+ mini PCs |
| firmware-linux-free, firmware-ath9k-htc | hardware | 0.24 | free (`main`) | Free firmware, including the one free USB Wi-Fi chip |

**Total: 109 packages, 280.04 MB direct** (A 133.45 + B 66.93 + C 79.66). Each byte is stored twice (A/B slots) and travels with each full update, so plan about 560 MB of disk; real size with dependencies is UNVERIFIED until a single-leg image build. Founder call 7 already approved Wi-Fi and audio firmware. Left out on purpose: `firmware-intel-misc` and `bluez-firmware` (chips UNVERIFIED; offer as an "everything firmware" offline pack), `python3-gps`, `gpsd-clients` (pulls GTK), `mosquitto` broker (we run NATS), `debian-reference-en` and `dict` (moved to kits).

## 4. Kit catalogue (52 kits, merged and de-duplicated)

Merges: GPU Compute (ai-llm + hardware), Field Bus (robotics + iot-home), Print, Scan and OCR (knowledge + hardware), Rescue, Recovery and Wipe (storage + security), Terminal Pro (desktop + developer). Base-image packages and packages already in our image were removed from every kit; a package shared by two kits lives in one and the other "requires" it (see `kits.json`). **All 52 kits are Debian 13 `main` only** (Power Desktop adds 10 `main` packages from trixie-backports, never in the base). Robotics kits are catalogue entries only: robotics build work is parked. NVIDIA is not a kit; it stays the separate opt-in `x86_64-efi-nvidia` board image (non-free). Delivery words: **tool pack** = signed sysext; **offline pack** = `.deb` set on `/data` or USB; **app container** = Market/k3s.

| Kit | What it is for | Pkgs | Size MB | Licences | Delivery | Area file |
|---|---|---|---|---|---|---|
| Local AI Core | Talk to a local model, search by meaning, small machine learning; also the gateway's Python AI layer | 15 | 121.47 | BSD-3, Apache-2.0, MIT, PostgreSQL | tool pack | areas/ai-llm.md |
| Ears, Eyes and Voice | Offline OCR, searchable PDFs, camera vision basics, simple speech in and out | 8 | 51.91 | Apache-2.0, BSD-3, GPL-3+, GPL-2+, MPL-2.0 | offline pack | areas/ai-llm.md |
| GPU Compute (open drivers) | Vulkan and OpenCL for AMD and Intel GPUs, GPU health tools; no closed code | 10 | 236.52 | MIT, Apache-2.0, GPL-2, GPL-3 | tool pack | areas/ai-llm.md + areas/hardware-base.md |
| AI Workbench | Train and tinker: CPU PyTorch, notebooks, data science | 12 | 493.10 | BSD-3, Apache-2.0, MIT, BSL-1.0, LGPL-3 | offline pack / container | areas/ai-llm.md |
| Robot Brain (ROS 1 + motion) *(catalog only)* | ROS 1 base, URDF, path planning, arm maths, collision and physics libraries | 16 | 31.21 | BSD-3, LGPL-2.1+, LGPL-3, Apache-2.0, Zlib | tool pack | areas/robotics.md |
| Robot Eyes (3D and vision) *(catalog only)* | Pi and robot cameras, AprilTags, point clouds, 3D maps, depth cameras | 7 | 48.77 | BSD-3, MIT, Apache-2.0, GPL-2, UNVERIFIED | tool pack / app container | areas/robotics.md |
| Factory Floor (PLC + real-time) *(catalog only)* | OPC UA, Siemens S7, IEC 60870 tools, real-time test tools | 5 | 10.49 | MPL-2.0, LGPL-3+, GPL-3, GPL-2 | tool pack | areas/robotics.md |
| Field Bus (CAN, 1-Wire, KNX, IIO, serial servers) | Wiring beyond the base tools: Python CAN, SPI, Modbus library, 1-Wire, KNX, industrial I/O, CoAP | 12 | 4.17 | LGPL-3, GPL-2, LGPL-2.1+, GPL-2+, BSD-2 | tool pack | areas/robotics.md + areas/iot-home.md |
| Maker Bench (flash microcontrollers) | Flash and talk to ESP32, AVR, STM32 and MicroPython boards | 7 | 12.95 | GPL-2+, MIT, BSD-3 | tool pack | areas/iot-home.md |
| Hardware Diagnostics and Modems | USB hubs, LTE modems, HDMI-CEC, stress and memory tests, performance counters | 10 | 43.00 | GPL-2, GPL-2+, LGPL-2.1+ | tool pack | areas/hardware-base.md |
| Electronics Bench (design and test) | KiCad PCB design, circuit simulation, logic analyser, lab instruments | 14 | 581.59 | GPL-2+, GPL-3+, BSD-3, CC-BY-SA-4.0 | tool pack | areas/health-emergency.md |
| Make and Print (CAD, slicing) | 3D CAD, slicing for 3D printers, mesh repair | 10 | 336.91 | LGPL-2+, GPL-2+, **AGPL-3 (prusa-slicer, cura-engine)**, MPL-2.0 | tool pack | areas/health-emergency.md |
| Home Bridge | MQTT broker and the Python libraries for Zigbee, ESPHome, Bluetooth LE, mDNS, 433 MHz and Thread; the hubs stay app containers | 11 | 3.99 | EPL-2.0 OR EDL-1.0, EPL-1.0 OR BSD-3, GPL-3+, MIT, LGPL-2.1+, UNVERIFIED | offline pack | areas/iot-home.md |
| Power and Energy | UPS over network and Modbus, battery facts, solar inverters and forecasts | 9 | 17.56 | GPL-2, GPL-3, GPL-3+, UNVERIFIED | tool pack | areas/iot-home.md |
| Packet and APRS (headless) | APRS digipeater and iGate, packet nodes, Winlink email over radio | 8 | 16.81 | BSD-3, GPL-2, GPL-2+, MIT, UNVERIFIED | tool pack | areas/radio-mesh.md |
| Digital Modes and Voice (screen) | FT8, JS8, fldigi, FreeDV digital voice, radio programming, SSTV | 13 | 90.35 | GPL-3, GPL-3+, LGPL-2.1, GPL-2+ | tool pack | areas/radio-mesh.md |
| SDR and Satellites | Software radio, spectrum view, aircraft tracking, weather-satellite pictures | 14 | 108.15 | GPL-2+, GPL-3+, LGPL-3+, BSD-2 | tool pack | areas/radio-mesh.md |
| Private Network and Mesh | Overlay mesh (Yggdrasil), Tor and I2P, censorship bypass, Meshtastic client | 9 | 73.32 | LGPL-3, BSD-3, GPL-2+, BSD-2, GPL-3-only, MIT | tool pack | areas/radio-mesh.md |
| Time and Position: survey add-on | Centimetre GNSS processing, GPS sharing, track conversion | 4 | 13.72 | BSD-2, GPL-3+, GPL-2+, LGPL-2.1+, IERS-Conventions-Software | tool pack | areas/gps-maps.md |
| Map Maker | Turn OpenStreetMap data into vector tile packs on the box; projections and GPS file formats | 17 | 95.97 | MIT, BSD-3, Apache-2.0, GPL-2+, GPL-3+, LGPL-2.1+, FTWPL | tool pack | areas/gps-maps.md |
| GIS Workstation | QGIS and GRASS desktop GIS plus PostGIS and pgRouting spatial database (native routing fallback) | 12 | 253.87 | GPL-2+, GPL-3+, LGPL, BSD-3, Apache-2.0, CC-BY-SA | app container / offline pack | areas/gps-maps.md |
| Tile Server add-on | Classic raster tile server and WMS proxy (low priority: PMTiles + MapLibre already draw the map) | 7 | 38.92 | GPL-2+, LGPL-2.1+, Apache-2.0 | app container | areas/gps-maps.md |
| Weather Data | Read forecast files (GRIB, NetCDF) delivered by USB or mesh; METAR; sun and moon times | 13 | 92.52 | Apache-2.0, MIT, GPL-3, BSD-3, GPL-2, UNVERIFIED | tool pack | areas/gps-maps.md |
| Library | Offline books and Wikipedia-style ZIM files; e-book manager and reader with speech | 6 | 84.53 | GPL-3+, LGPL-2.1+, CC-BY-SA | tool pack | areas/knowledge.md |
| Office and Notes | LibreOffice Writer, Calc, Impress, PDF viewer, handwriting notes, outliner, Markdown editor | 13 | 286.94 | MPL-2.0, GPL-2+, GPL-3+, LGPL, OFL-1.1 | tool pack | areas/knowledge.md |
| Print, Scan and OCR | Printer drivers, scanning app, PDF tools and OCR beyond the driverless base | 16 | 24.21 | GPL-2+, GPL-3+, LGPL-3+, MPL-2.0, **AGPL-3+ (ghostscript)** | tool pack | areas/knowledge.md + areas/hardware-base.md |
| Learn and Language | Children's learning, typing tutors, flashcards, offline dictionaries and translation | 24 | 190.29 | GPL-2+, GPL-3+, CC-BY-SA, GPL-2, **AGPL-3 (mnemosyne)**, UNVERIFIED | tool pack | areas/knowledge.md |
| Box Guard | Brute-force banning, file-integrity baseline, hardening report, example AppArmor profiles | 6 | 5.21 | GPL-2, GPL-2+, GPL-3+ | tool pack | areas/security.md |
| Owner Keys and Vault | YubiKey and smart-card tools, OpenPGP, password stores, Shamir secret sharing, authenticator codes | 12 | 57.82 | BSD-2, Apache-2.0, BSD-3, GPL-3+, LGPL-2.1+, LGPL-2+, GPL-2 OR GPL-3, UNVERIFIED | tool pack | areas/security.md |
| Sovereign Boot and TPM | Sign boot files with the owner's keys, enrol Secure Boot keys, seal disk keys to TPM or a Tang box | 9 | 1.95 | GPL-3+ WITH OpenSSL-exception, GPL-2+, LGPL-2.1+, GPL-3+, UNVERIFIED | tool pack | areas/security.md |
| Rescue, Recovery and Wipe | Copy a dying disk, recover files, test disks, securely wipe, forensic and malware checks | 16 | 54.75 | GPL-2, GPL-2+, GPL-3+, BSD-3, Apache-2.0, CPL-1.0, UNVERIFIED | rescue image + tool pack | areas/storage-backup.md + areas/security.md |
| Backup Choices | More backup engines next to our pinned restic; restic REST server for box-to-box append-only backups | 5 | 76.87 | BSD-3, GPL-3+, GPL-2+, MIT, BSD-2 | tool pack | areas/storage-backup.md |
| Pool and Space | Many disks into one pool, parity, dedupe, btrfs snapshot shipping | 7 | 7.60 | GPL-2+, LGPL-2.1, ISC, GPL-3+, GPL-2, MIT | tool pack | areas/storage-backup.md |
| Share, Sync and Vault | NFS shares, WebDAV and SSH mounts, automount, encrypted folders, Mac/exFAT disks, fast file search | 9 | 14.52 | GPL-2+, GPL-3+, MIT, UNVERIFIED | tool pack | areas/storage-backup.md |
| Local Network Services | DHCP and local names, Wi-Fi access point for field devices, a private certificate authority | 7 | 6.06 | GPL-2 OR GPL-3, BSD-3 OR GPL-2, MPL-2.0, GPL-2+, UNVERIFIED | tool pack | areas/network-server.md |
| Data and Message Bus | A real SQL database, vector search, database backups and a cache for the owner's own projects | 6 | 66.35 | PostgreSQL, MIT, BSD-3, UNVERIFIED | tool pack | areas/network-server.md |
| Watch and Alert | History graphs and alerts on the box, offline | 4 | 167.14 | Apache-2.0, MIT | tool pack / app container | areas/network-server.md |
| Containers and Virtual Machines | Ordinary containers outside k3s and full virtual machines (a lab inside the box) | 14 | 227.62 | Apache-2.0, GPL-3+, GPL-2, LGPL-2.1+, BSD-2-Patent, UNVERIFIED | tool pack | areas/network-server.md |
| Terminal Pro | A pleasant power-user terminal: shells, prompt, fuzzy find, jump, monitors, extra terminals and fonts, shell checks | 31 | 172.37 | MIT, ISC, Apache-2.0, Unlicense, GPL-2, GPL-3+, OFL-1.1, WTFPL | tool pack | areas/desktop-custom.md + areas/developer.md |
| Look and Theme | Icon, GTK and Qt themes, cursors, theme tools, wallpaper setter | 14 | 231.61 | GPL-3, GPL-3+, LGPL-2.1+, GPL-2+, OFL-1.1, Apache-2.0, CC-BY-SA-4.0 | tool pack | areas/desktop-custom.md |
| Access and Input | Screen reader, braille, magnifiers, on-screen keyboard, dyslexia-friendly fonts, input methods for Japanese, Korean and Chinese | 18 | 149.66 | LGPL-2.1+, GPL-2+, GPL-3+, BSD-3, CC-BY-3.0, OFL-1.1, UNVERIFIED | tool pack | areas/desktop-custom.md |
| Power Desktop (tiling choice) | Tiling desktops: sway set from Debian 13, Hyprland set from trixie-backports; one pack per compositor, picked at the greeter | 19 | 53.28 | MIT, LGPL-2.1+, GPL-3, BSD-3, LGPL-3-only, HPND | tool pack | areas/desktop-custom.md |
| Laptop and Tablet | Pen tablets, fingerprint, power tuning, on-screen keyboard, touch calibration, webcam tools | 6 | 5.90 | GPL-2+, LGPL-2.1+, MIT | tool pack | areas/hardware-base.md |
| Cameras and Capture | Plug in any camera, see it, stream it (RTSP, SRT, RTMP), record motion, alert | 10 | 9.21 | GPL-2+, GPL-3, LGPL-2+, BSD-2, MPL-2.0 | tool pack | areas/media-nvr.md |
| Media Room | Players, music server, DLNA, AirPlay audio, multi-room audio, internet-radio style streaming | 12 | 63.43 | GPL-2+, GPL-2-only, MIT, GPL-3+ | tool pack | areas/media-nvr.md |
| Talk and Share | Family and crew talk offline: XMPP chat server, voice rooms, IRC, SIP, remote desktop | 9 | 22.77 | MIT, BSD-3, GPL-2+, GPL-3+, Apache-2.0, ISC | tool pack | areas/media-nvr.md |
| Studio: Audio and Photos | Recording studio and RAW photo editing | 7 | 165.27 | GPL-2+, GPL-3+, CC-BY-3.0, LGPL | offline pack / Flatpak | areas/media-nvr.md |
| Sky and Astronomy | Planetarium, telescope control, astro photo processing, plate solving | 9 | 583.64 | GPL-2+, GPL-3+, MIT, BSD-3 | tool pack | areas/health-emergency.md |
| Care Desk | Sleep-apnea data, biosignal viewers, a DICOM image server, nutrition and break reminders | 11 | 49.96 | GPL-3, GPL-3+, Apache-2.0, BSD-3, OFFIS, CPL-1.0, LGPL | tool pack | areas/health-emergency.md |
| Toolchains and Debuggers | Compile and debug C, C++, Rust, Go, Python and Node | 38 | 938.33 | GPL-3+ WITH GCC-exception-3.1, Apache-2.0 WITH LLVM-exception, BSD-3, MIT, Apache-2.0, GPL-2+ | tool pack | areas/developer.md |
| Package and Image Builder | Build Debian packages, root filesystems and images the way Debian does; local mirrors | 18 | 20.88 | GPL-2+, GPL-3+, MIT, LGPL-2.1+, GPL-2 | tool pack | areas/developer.md |
| AI Agent Workbench | What a coding agent needs on a box with no internet: language servers, linters, rootless containers, local-model clients, offline docs | 23 | 311.68 | Apache-2.0, BSD-3, MIT, GPL-2+, GPL-3, LGPL-3, CC-BY-SA-3.0 AND GFDL | tool pack | areas/developer.md |

Biggest: Toolchains (938 MB), Sky and Astronomy (584), Electronics Bench (582), AI Workbench (493). Smallest: Sovereign Boot (1.95), Home Bridge (3.99), Field Bus (4.17). Sizes are direct packages; GNU Radio, QGIS, ROS and the GPU drivers pull much more (UNVERIFIED).

## 5. Personal-AI-native OS: one structure on the box

Founder call 8: local AI is major, the API key is fine for now, NVIDIA machines are planned. The structure below keeps every layer swappable and puts the person's approval at the top.

```
  FRONT END   Legacy chat + mic | Ask bar | Models screen | Hardware card | Approvals | "works offline" badge
      |
  TOOLS       app registry (07) -> every app operation is a read tool or a request-only tool (MCP)
              -> approval queue -> audit chain.  AI never actuates without a person (D-027)
      |
  BRAIN       gateway provider layer: (a) owner's API key (today's default)  (b) on-box engine
      |
  MEMORY      SQLite (in image) | python3-faiss, python3-hnswlib (Local AI Core) | postgresql-17-pgvector (Data Bus)
      |
  SENSES      ears: whisper.cpp (Debian 14 source, rebuilt) | pocketsphinx (fallback)
              voice: espeak-ng (in image) | flite      eyes: tesseract-ocr (base), python3-opencv, zbar-tools (base)
      |
  ENGINES     llama.cpp + llama.cpp-services (Debian 14 source, rebuilt on trixie-backports libggml1)
              python3-onnxruntime, python3-torch (CPU)  |  Ollama container stays until the rebuild passes
      |
  MODELS      signed, hashed model packs through modelkit.py + licence-gate.py (Apache-2.0, MIT, BSD, CC0, CC-BY only)
      |
  ACCELERATION  base: libvulkan1, ocl-icd-libopencl1, clinfo, nvtop | GPU Compute kit (AMD, Intel, open)
                | NVIDIA board image (non-free, opt-in)
```

How the pieces fit, in plain words:
- **Engines** run models. Debian 14 has `llama.cpp` (1:1.1.0) and `whisper.cpp` (1.9.6); trixie-backports already has their shared engine `libggml1` (1.1.1, CPU, BLAS, RPC and Vulkan backends). The Debian-native path is to rebuild Debian's own source on Debian 13 in CI and ship it from our own small apt repository, then as a pack. Until that passes the Recorder tests, the pinned containers stay.
- **Models** are not Debian packages. They come as signed, hashed packs with a licence row; the gate already refuses Llama and Gemma community licences.
- **Senses** turn sound, pictures and paper into text the brain can use, all offline.
- **Memory** lets Legacy find your notes and files by meaning and keep it after a restart.
- **Brain** is a switch, not a rewrite: the provider layer picks the owner's API key or the on-box engine; offline boxes fall back to the box (question 3).
- **Tools** come from one registry (report 07): every app operation becomes an AI tool automatically, read-only or request-only.

What the front end must show (from the Legacy and Settings audits): where the model runs ("this box" or "cloud key") with a plain "works offline" label; a Models screen (name, size, licence badge, hash check, load and unload); a Hardware card (GPU, memory, driver, "AI ready yes/no"); a microphone button with its state; "meaning search on/off" and index size; Stop, Markdown and reopenable history in the chat; every AI request visible in Approvals.

## 6. Native apps: daily-use score and gaps

Scores are from the 12 app audits (read-only traces of screen to effect). "Work size" is the size of the top three fixes (S/M/L).

| App (audit file) | Score /10 | Top 3 gaps | Debian engine underneath | Work size |
|---|---|---|---|---|
| Settings, Security, Approvals (`settings-security-approvals.md`) | 7.5 | Timed Stop blocked in the screen; audit search and export; new sign-in alerts | auditd, libpam-u2f (base); lynis, aide (Box Guard); fprintd (Laptop kit) | S, M, S-M |
| Files, Photos, Library (`files-photos-library.md`) | 6.5 | No search inside files; no thumbnails in the list; no folder download, copy or multi-select | tesseract-ocr, libarchive-tools (base); recollcmd, plocate (Share kit); libreoffice -nogui (Office kit) | M, S, M |
| Backups, Updates, Recovery (`backups-updates-recovery.md`) | 6.5 | No whole-box restore; no schedule or retention choice; no NAS, SFTP or cloud-drive destination | restic (pinned upstream 0.19.1); rclone, restic-rest-server (Backup Choices); btrfs-compsize (base) | L, M, M |
| Home, Spaces, Desktop (`home-spaces-desktop.md`) | 6 | Half the Space kits open empty panels; layout stored per browser; native bar lacks sound, battery, power | waybar (in image); wob, slurp, cliphist, wlsunset, fonts (base B); wlogout (Power Desktop); swaybg (Look) | S, S-M, S-M |
| Market (`market-app-management.md`) | 6 | Most catalogue apps not installable (scan gate); no single Updates tab; no screenshots or "what changed" | skopeo (Containers kit); clamav (Rescue kit); debsecan (base) | L, S, M |
| Terminal and developer tools (`terminal-developer-tools.md`) | 6 | Browser terminal is one line with no full-screen programs; shell tools missing; no history graphs | tmux, strace, lsof, tcpdump, ripgrep (base); btop (Terminal Pro); prometheus (Watch and Alert) | M, S, L |
| Devices, Automation, Fleet (`devices-automation-fleet.md`) | 5 | Rules cannot notify; rules cannot command devices (request only); no webhook or "run now" | mosquitto, python3-zigpy (Home Bridge); motion (Cameras kit); prometheus-alertmanager (Watch and Alert) | M, M, S-M |
| Work, Studio, tools (`work-studio-tools.md`) | 5 | No task search or filters; no phone sync (CalDAV); alarms ring only with the page open | systemd timers, libnotify-bin (base B); whisper.cpp rebuild for Recorder; oathtool (Owner Keys) | S, L, M |
| OneMap (`onemap.md`) | 4 | No street or address search; phone map has no labels; no tracks, waypoints, GPX | osmium-tool, python3-shapely, python3-pyproj (Map Maker); gpsbabel, python3-gpxpy (survey kit); pgRouting (GIS) | L, S, M |
| Legacy AI, Ask, Agents (`legacy-ai.md`) | 3 | No on-box model (needs internet and a cloud account); thin chat (no Stop, Markdown, history); cannot read your files | llama.cpp, whisper.cpp (Debian 14 source); Local AI Core; tesseract-ocr (base); espeak-ng (in image) | M, S-M, L |
| Calls, Messages, Mail (`calls-messaging-mail.md`) | 3 | No alert or ring for calls, messages, mail; Calendar and Contacts not on CalDAV; mail fetches only on a button | prosody, baresip-core (Talk and Share); coturn (in image); Matrix server not in Debian | M, L, L |
| Radio, Mesh, TAK (`radio-mesh-tak.md`) | 3 | APRS messages never reach the map; no LoRa chat; kits cannot be installed | direwolf (in image), python3-aprslib (Packet kit), rtl-433 (base), python3-meshtastic (Mesh kit) | M, L, L |

Average about 5.0. The pattern is the same everywhere: the engine and the safety layer are real; search, alerts, history, voice and sync are missing.

**Engines the app audits name that no area report covered.** Checked in the Debian 13 index today (all `main`), but not yet in the kit catalogue; add them to an area report or a kit before a PR relies on them: `apprise` 1.9.3 (3.38 MB, notify to many services), `radicale` 3.5.3 (already in our image), `python3-icalendar` 6.0.1 and `python3-caldav` 1.3.9 (calendar sync), `isync` 1.5.1 (mail fetch), `node-xterm` 5.3.0 (browser terminal), `appstream` 1.0.5 (screenshots and release notes), `malcontent` 0.13.0 (family limits for Flatpak), `python3-pyotp` 2.9.0 (TOTP), `python3-utm` 0.8.1 (grid coordinates), `lnav` 0.12.4 (log viewer). `routino` 3.4.3 carries AGPL-3+ files (flag).

### How the app gaps and the kits combine

| Kit or base group | Unlocks this app feature |
|---|---|
| Base A: tesseract-ocr, poppler-utils (in image) | Files search inside scans and PDFs; Legacy "summarise this PDF" |
| Base A: libheif1, ffmpeg, gstreamer, libarchive-tools | Photos open HEIC; video posters and thumbnails in Files; "extract here", folder download |
| Base A: auditd, usbguard, libpam-u2f | Settings "Host events" tab; USB approval (AI-never-actuates fits); YubiKey sign-in on the Dell |
| Base A: gpsd-tools, pps-tools, linuxptp | GPS clock for offline boxes; OneMap "where has the box been" tracks |
| Base A: rtl-433, multimon-ng | Radio receive-only sensors and pager alerts on the map |
| Base A: tmux, strace, lsof, tcpdump, ripgrep | Terminal tools; Control Hub diagnostics |
| Base B: cliphist, slurp, swappy, wlsunset, wob, fonts, lxpolkit | Home native bar habits, screenshots, night light, world scripts, privileged prompts |
| Local AI Core + Data and Message Bus | Legacy meaning search that survives restarts; Model Manager |
| Ears, Eyes and Voice + whisper.cpp rebuild | Legacy mic in the chat; Recorder transcription out of the box |
| Print, Scan and OCR (ocrmypdf) | Files "make searchable"; Library scans |
| Office and Notes (-nogui variant) | Files: a docx opens on a fresh box (preview first, editing later) |
| Share, Sync and Vault (recollcmd, plocate) | Files full-text search at scale |
| Home Bridge | Devices: "add a sensor" over MQTT and Zigbee |
| Cameras and Capture (motion) | Built-in Cameras with motion events feeding rules |
| Watch and Alert | Terminal history graphs; Fleet "offline for 10 minutes" alerts |
| Map Maker | OneMap street index (osmium-tool to SQLite search), region packs, measure and draw |
| Time and Position survey (gpsbabel, python3-gpxpy) | OneMap GPX and KML import and export |
| GIS Workstation (database part: pgRouting) | OneMap directions, Debian-native |
| Packet and APRS; Private Network and Mesh | Radio: APRS messages to the map; Meshtastic LoRa chat |
| Backup Choices (rclone, restic-rest-server) | Backups to a NAS, SFTP or another box, append-only |
| Containers and VMs (skopeo); Rescue kit (clamav) | Market digest resolution without regctl; offline malware scan (needs an offline signature feed) |
| Owner Keys and Vault (oathtool, ssss) | Vault TOTP codes; split recovery key |
| Talk and Share (prosody) | Messages engine if the founder picks XMPP (question 6) |
| Laptop and Tablet (fprintd) | Fingerprint approval on Linux desktops |

## 7. Patterns we take from Ubuntu and other Debian derivatives

Ubuntu is Debian plus a product layer: it imports Debian packages every six months, lists what a product contains in "seeds", builds images, adds a newer-kernel track, stages updates, and sells support. OneMind does the same with a different top layer. D-007 stands: nothing here makes Ubuntu a better base. Full detail: [`ubuntu-from-debian.md`](native/patterns/ubuntu-from-debian.md), [`debian-derivatives.md`](native/patterns/debian-derivatives.md).

| Pattern | Who does it | Verdict | OneMind form |
|---|---|---|---|
| Take Debian packages unchanged, from a pinned snapshot | Ubuntu, Proxmox, Raspberry Pi OS | Take (done) | `os/versions.lock.yaml`, dated snapshot |
| Seeds and metapackages: one short list per product | Ubuntu, Debian Pure Blends | Take (next) | The kit manifest generates package list, offline pack and licence report |
| Our additions in one separate signed apt repo; minimal forks | Raspberry Pi OS, Proxmox, Kali | Take | `reprepro` repo with a `+onemind` suffix; first use: llama.cpp, whisper.cpp rebuilds |
| Image factory per board | Ubuntu livecd-rootfs | Done | `os/assemble`, `os/boards/*` |
| Newer-kernel track for new hardware (HWE) | Ubuntu, Tails | Adapt | Optional trixie-backports kernel UKI, proven on the lab ring first |
| Staged rollout to a percentage | Ubuntu phased updates | Adapt later | Rings now; percentage inside the live ring when many boxes exist |
| Detect drivers, ask the owner, log the licence; separate NVIDIA image | ubuntu-drivers, Pop!_OS | Take (partly done) | "GPU found" prompt; `x86_64-efi-nvidia` board |
| Whole-system A/B with rollback; add-ons over a read-only root | Vanilla OS, Endless OS, SteamOS | Done / adapt | RAUC; four user layers (founder call 2) |
| Board support tiers with a named maintainer | Armbian | Take | Supported / best-effort / community label per board |
| Recovery that refreshes the OS and keeps files | Pop!_OS | Take | Recovery kit and whole-box restore |
| Certified hardware list | Ubuntu | Adapt | Signed tested list: Dell AIO, R530, Pi 5, Jetson |
| Light edition for old hardware | MX Linux / antiX | Adapt | The **node** profile (founder call 3) |
| Snaps, Ubuntu Pro, paid repo, default telemetry, bundled proprietary apps | Canonical, Proxmox, deepin | **Avoid** | Not sovereign; local diagnostics the owner sends |
| Track testing/unstable; in-place major upgrades | Kali, PureOS | **Avoid** | Debian 13 stable; a major jump is a new image |

Debian also asks derivatives for a vendor identity ("origins") file, a version-suffix rule and a way to give fixes back; none is in the repo yet (UNVERIFIED that no origins file exists).

## 8. Licence traffic light (summary)

Not legal advice. Full table and lawyer questions: [`licensing-sovereignty.md`](native/patterns/licensing-sovereignty.md) §13 and §15.

| Light | What | In this plan |
|---|---|---|
| **Green** | Debian `main` permissive (MIT, BSD, ISC, Apache-2.0), LGPL used as shared libraries, GPL programs run as separate programs, OFL fonts, Apache/MIT/BSD/CC0/CC-BY models | All base packages except the two firmware packages (and the codec note on ffmpeg); all 52 kits apart from the yellow items below. Rule: never link GPL code into our Apache-2.0 binaries; ship notices and a source offer |
| **Yellow** | `non-free-firmware`; AGPL programs; GPL-3 on a locked, signed box; patent-encumbered codecs; ODbL and CC BY-SA data; OpenRAIL, Llama and Gemma model terms | firmware-sof-signed, firmware-mediatek (licence row each, `FIRMWARE=no` build stays); ghostscript (AGPL-3+, already pulled by cups-filters), prusa-slicer and cura-engine (AGPL-3), mnemosyne (AGPL-3, optional), colmap and routino AGPL files (excluded); H.264, H.265, AAC in ffmpeg and libavcodec (counsel before selling); OSM tiles and Wikipedia ZIM (attribution) |
| **Yellow (own board)** | NVIDIA driver 550 | Opt-in board image only; its licence forbids "critical applications" such as navigation and autonomous vehicles; never in robotics or TAK marketing |
| **Red** | `contrib` and `non-free` apps, Redis 8 (RSALv2, SSPLv1 or AGPLv3), "research only" models, cloud-speech wrappers, Microsoft or Apple fonts, "Debian" as our brand | `llm` 0.23 is `contrib` in trixie (see question 2); use Valkey, not Redis; `python3-gtts` breaks sovereignty; NVIDIA CUDA toolkit stays user-installed until its licence is read (UNVERIFIED) |

## 9. Not in Debian 13, and our path

| Expected | Debian status | Our path |
|---|---|---|
| llama.cpp, whisper.cpp | Debian 14 only; libggml1 in trixie-backports | Rebuild Debian's source on trixie in CI, ship from our apt repo, then as a pack; containers until then |
| Ollama, vLLM, LM Studio | None | Ollama Market container (exists); GPU boxes only for the rest |
| Hugging Face transformers, tokenizers, hub | Debian 14 only | Workbench container with pinned, hashed wheels; native on Debian 14 |
| Neural voices (Piper and similar), Vosk | None (Debian's `piper` is a mouse tool) | espeak-ng now; a licence-checked voice kit if the founder accepts (question 5) |
| ROS 2, MoveIt, Nav2, Gazebo, PX4, ArduPilot | None (ROS 1 only; pymavlink Debian 14) | Catalogue only; container when robotics is unparked |
| Home Assistant, Zigbee2MQTT, Node-RED, ESPHome, Z-Wave JS, Matter | None | Market containers (exist); Home Bridge kit for our own code |
| Frigate, go2rtc, MediaMTX | None | Frigate container; `motion` native in Cameras kit |
| Jellyfin, Navidrome, Immich, PhotoPrism | None | Containers (Immich and PhotoPrism are AGPL-3.0) |
| Matrix server, Jitsi, Asterisk | None | Container, or `prosody` native (question 6) |
| Headscale, Tailscale client, k3s, newer NATS | None / older NATS | Pinned upstream binaries with a written "not_debian" reason (done for some) |
| MeshCore, Reticulum | MeshCore Debian 14 only; Reticulum none | Own small MIT client for MeshCore (D-024) |
| TAK Server | None | Container (GPL-3.0, Java, 8 GiB) or our native bridge for small teams |
| OSRM, Valhalla, GraphHopper, Nominatim, Photon | OSRM Debian 14 only; rest none | pgRouting now; OSRM on Debian 14; street search built from OSM data into SQLite |
| pmtiles, planetiler, martin, tileserver-gl | None | go-pmtiles built by us (done); tilemaker native |
| Grafana, Grafana Loki, Netdata | None (Debian's `loki` is a genetics tool) | Grafana Market app; systemd-journal-remote for logs |
| Trivy, syft, grype, regctl | None | Our pinned Trivy; skopeo for digests |
| SOPS, Vault, OpenBao, Vaultwarden, sbctl, step-ca | None | age, pass, gnupg; sbsigntool and efitools; easy-rsa; Vaultwarden container |
| kopia, MinIO, Nextcloud, Paperless-ngx, LibreTranslate, Collabora | None | restic; containers (LibreTranslate AGPL-3.0) |
| Ghostty, WezTerm, Zellij, Helix, uv, VS Code, agent CLIs | None | Not in base or signed packs; Flatpak or container; proprietary or account-bound ones never in a signed pack |
| Hyprland, Quickshell; SDR++; SDRangel | trixie-backports; backports; Debian 14 | Power Desktop pack only; never base |
| Current NVIDIA branch, Intel NPU and OpenVINO, Coral, Hailo | 550 only; others none | NVIDIA board image; containers when needed |

## 10. The package-management system in 12 lines

1. **Base image list:** the packages inside the signed A/B image; changes only with an OS release.
2. **Kit:** a YAML manifest in git (`kits/<id>.yaml`, schema `onemind.kit/v1`): id, purpose, delivery, packages with minimum versions, hardware, tests.
3. **Pack:** what a kit is built into (sysext, confext, Flatpak, offline bundle), signed, matched to one OS version.
4. **Inventory:** one machine-built table of everything installed: package, needed by, licence, size, security status.
5. CI resolves every kit package name against the frozen Debian index; a missing or wrongly described name fails (stops name traps).
6. Licences and sizes are filled by tooling, never by hand; `contrib` and `non-free` fail unless the board declares them.
7. Packs are built with mkosi and systemd-repart from the same snapshot as the image, then signed.
8. The pack index travels in the existing TUF update channel; the box verifies signature and OS match before merging.
9. Every install, removal and rollback is an approved action with a risk card; a failed health test unmerges the pack.
10. A stale pack switches off instead of breaking boot (founder call 2).
11. What Debian lacks goes into our own small apt repo (`+onemind` suffix, Debian wins when both exist, a `why.md` per package).
12. People reach it from the Software screen, the `onemind kit` CLI, the API, the SDK and MCP (AI can only propose an install). Usage counts stay on the box.

## 11. Build order: 3 waves of PR-sized tasks for Codex agents

Every task: one issue, one PR under about 600 lines, tests in the same PR, a `changes/` fragment, `git commit -s`, Debian-native first (say why in the PR otherwise), real data only, boot changes proven on a single-leg run before a train. No robotics build work. Heavy builds run on the lab workers, not a Mac.

**Wave 1: the most power from first boot for the least work (no new architecture)**

| # | Task | Goal | Files | Done when |
|---|---|---|---|---|
| 1.1 | Base group A, part 1: diagnostics and field | Every box can check its GPU, sensors, buses, GPS, network and hardware | `os/rootfs/packages/debian-common.txt`, licence rows in the notices and watch lists | Single-leg image builds and boots; `onemind selftest` finds clinfo, tcpdump, gpiod; size delta written in the PR; no new service enabled |
| 1.2 | Base group A, part 2: security, storage, knowledge, media, shell | Audit trail, USB guard (learning mode), rescue tools, Kiwix, scanning, codecs, git and tmux on every box | same files | Same as 1.1; `debian-security-support` output readable by the gateway |
| 1.3 | Base group B: desktop finishing | Fonts, emoji, polkit agent, clipboard, screenshots, night light on desktop boards | `os/boards/x86_64-efi/packages-debian.txt`, `os/rootfs/layers/desktop-pc/` (labwc `rc.xml` keybinds) | Desktop QEMU leg shows emoji and CJK test page without boxes; screenshot key works |
| 1.4 | Base group C: Wi-Fi and audio firmware | Sound and Wi-Fi on 2019+ Intel and 2022+ MediaTek machines | `os/boards/x86_64-efi/packages-firmware-debian.txt`, `os/rootfs/firmware/licences.txt` | `resolve.sh` accepts with licence rows; the `FIRMWARE=no` build stays green |
| 1.5 | GPS time | chrony takes time from gpsd and PPS when a receiver is present (founder call 5) | `os/rootfs/layers/debian-services/etc/chrony/conf.d/` | Config parses in CI; lab box with a receiver shows the GPS source in `chronyc sources` |
| 1.6 | Kit manifest schema, validator and Debian-name resolver | One file format for kits; seed it from `native/kits.json` | `sdk/schemas/kit-v1.json`, `scripts/kits/validate.py`, `scripts/kits/resolve.py`, `kits/*.yaml` | CI fails on a made-up package, a name trap, or `contrib` without a flag; the 52 kits validate |
| 1.7 | Licence gate: deny-list and archive-area check | The build refuses AGPL, NC, SSPL, BUSL and undeclared `contrib`/`non-free` | next to `scripts/check-engines.py`, `os/update/licence-gate.py` | Unit tests: a denied licence and an undeclared contrib package both fail |
| 1.8 | Legacy chat basics | Stop button, Markdown, reopen and continue saved chats | `dashboard/src/pages/legacy/LegacyChat.tsx`, `core/onemind_core/routers/legacy.py` | Tests for stop, render and reopen; no demo data |
| 1.9 | Hardware card with "AI ready" | GPU model, memory, driver from onemindd using the new base tools; `gpufit` enforces memory | `internal/` heartbeat, `core/onemind_core/gpufit.py`, dashboard card | Real numbers on the lab box; honest "no GPU" state |
| 1.10 | Settings: timed Stop | 15-minute and 1-hour Stop that resumes by itself | `dashboard/src/pages/Stop.tsx`, `core/onemind_core/stop.py` tests | Expiry releases and audits the resume |
| 1.11 | Work search and filters | Find tasks by text, label, priority, project | `Work.tsx`, `core/onemind_core/routers/work.py` | Route and screen tests |
| 1.12 | Files thumbnails and copy | Thumbnails in the list (video and PDF posters); "Copy to" | `core/onemind_core/routers/files.py`, `core/onemind_core/files/media.py`, `Files.tsx` | Tests with real sample files; quota checked |
| 1.13 | Honest Space kits and one-key launcher | No kit opens an empty panel; keybinds for launchpad, approvals, lock | `dashboard/src/shell/spaces/`, labwc `rc.xml` | Every kit id resolves to a real screen (test) |

**Wave 2: the kit engine and the first kit-powered features**

| # | Task | Goal | Files | Done when |
|---|---|---|---|---|
| 2.1 | Pack builder | A manifest becomes a signed sysext (test key) with its own SBOM | `scripts/kits/build-pack.sh`, `os/kits/mkosi.conf.d/` | CI VM builds a tiny pack; `internal/hostext` accepts it and refuses a wrong OS version |
| 2.2 | Pack index in the update channel | Packs travel signed through TUF | `os/update/tuf-repo.py`, `os/update/CHANNEL.md` | Tampered hash and index rollback both fail |
| 2.3 | Gateway kit API, CLI and MCP | List, propose install, remove, roll back; AI can only propose | `core/onemind_core/kits_api.py`, `cmd/onemind/` kit command, `internal/mcpbridge/` | Install without approval does nothing; denied licence refused; failed health test unmerges |
| 2.4 | Software screen | Installed, Browse, Updates, Base tabs with licence, size and security badges | `dashboard/src/screens/software/` | Honest empty state; approval card shows licence before install |
| 2.5 | Own apt repo and the engine rebuilds | Rebuild Debian 14's llama.cpp and whisper.cpp source on trixie with backports libggml1; publish with `+onemind` | `os/apt-repo/`, `scripts/apt-repo/build.sh` | Lab CI VM builds both; Recorder tests pass with native whisper.cpp; Debian wins a version tie |
| 2.6 | Real browser terminal | Full-screen programs (vim, htop, tmux) in the rescue console | `internal/rescue/terminal.go`, console page (xterm view) | Resize and escape codes work; proof chain and audit unchanged |
| 2.7 | Rules that notify and request device commands | "Door opened: tell my phone"; device commands stay requests a person approves | `core/onemind_core/automation/registry.py`, `dashboard/src/pages/automation/RuleEditor.tsx` | Tests: notify is rate limited; a device command never runs without approval |
| 2.8 | Files search | Search by name and by text inside documents and scans | `core/onemind_core/files/`, `Files.tsx` | Finds a word inside a scanned PDF on the lab box |
| 2.9 | OneMap waypoints, tracks and GPX | Save, import and export GPX and KML; phone map labels | `routers/` map routes, `packStyle`, map screens | Round-trip GPX test; labels visible on the phone build |
| 2.10 | Radio: APRS and 433 MHz to the map | Dire Wolf positions and messages, rtl_433 sensors, receive only | OneRadio units, `core/onemind_core/oneradio.py` | Recorded sample decodes to map points; nothing transmits |
| 2.11 | Backups: schedule, retention, failure alert | Choose how often and how long; alert on a failed or stale backup | `internal/backup/config.go`, `dashboard/src/pages/Backups.tsx` | Dead-destination test raises the alert |
| 2.12 | Host events in Activity | auditd and usbguard events, read-only, in the owner's log | `core/onemind_core/auditread.py`, Activity screen | Test ingest of sample audit lines |

**Wave 3: first signed kits and the big daily features**

| # | Task | Goal | Files | Done when |
|---|---|---|---|---|
| 3.1 | First pack: GPU Compute | Prove the pack road with open GPU drivers, lab ring then live ring | `kits/gpu-compute.yaml` | Installs, works, rolls back on the R530 lab box |
| 3.2 | Packs: Local AI Core, Ears Eyes and Voice, Box Guard | The AI and safety kits as signed packs | `kits/*.yaml` | Each installs and removes cleanly; licence shown before install |
| 3.3 | Legacy on-box model and voice | "This box" provider card; mic in the chat on native engines | `dashboard/src/pages/AISettings.tsx`, `core/onemind_core/legacy/provider.py`, `LegacyChat.tsx` | Chat and dictation work with the network unplugged |
| 3.4 | Models screen | Any model enters through one door: size, licence, hash, load and unload | dashboard Models screen, `legacy/modelkit.py` | A Llama-licence model is refused; an Apache-2.0 model loads |
| 3.5 | Home Bridge and MQTT door | Add a cheap sensor; its events feed rules | `kits/home-bridge.yaml`, `core/onemind_core/integration_devices/` | A test sensor message appears as a device event |
| 3.6 | Built-in Cameras | motion events into the event bus | `kits/cameras-capture.yaml`, Cameras screen | A test camera's motion event triggers a rule (observe only) |
| 3.7 | OneMap street search and region packs | Type a street; pick an area and build its pack on the box | `kits/map-maker.yaml`, `os/rootfs/build-gazetteer.py`, `/v1/map/places` | A street from the lab extract is found offline |
| 3.8 | OneMap directions | Foot, bike, car routes with pgRouting | GIS database part as a pack, routing route | Route between two lab points; licence row recorded |
| 3.9 | Calendar and Contacts on CalDAV | Phones sync with the box | `builtin_apps/calendar/`, `contacts/` | A phone app syncs an event both ways in the lab |
| 3.10 | Backups to NAS, SFTP, box; whole-box restore | Real destinations and a guided restore on a fresh box | `dashboard/src/pages/backups/Destinations.tsx`, `internal/backup/boxrecovery.go` | Restore a lab box from a second box end to end |
| 3.11 | Installable Market | skopeo digests and an offline malware-signature feed | `core/onemind_core/appstore/imagescan.py` | Most catalogue apps pass the scan gate offline |
| 3.12 | Inventory and support status | One `inventory.json` with licence, size, "needed by", support end | `os/update/inventory.py` | Fixture test; About screen shows it |
| 3.13 | Derivative identity and source mirror | Origins file, `+onemind` suffix rule, snapshot source mirror per release | `os/rootfs/`, release scripts | Release notes carry the mirror URL and hash |

## 12. Open questions for the founder

1. **Base image size.** The three groups add 280 MB direct (about 560 MB across both slots, more with dependencies). *Recommendation:* take group A and C on every board and group B on desktop boards only; keep git (48 MB) because config-as-code (#1324) needs it.
2. **`llm` is `contrib` in Debian 13.** Your note says add it with contrib enabled, but our licence gate denies contrib (this conflicts; flagged, not changed). *Recommendation:* rebuild Debian 14's `llm` 0.37.1, which is `main`, into our apt repo with task 2.5, instead of opening contrib.
3. **Legacy default model.** API key stays the default (2026-12-06 decision). *Recommendation:* keep it, and switch to the on-box engine automatically when there is no internet or no key, with a visible "works offline" label.
4. **Pack-signing key.** *Recommendation:* a separate pack key certified by the release root, made in the key ceremony, so a pack key can be rotated without touching OS releases.
5. **A nicer voice from outside Debian.** *Recommendation:* allow one optional, licence-checked voice kit; espeak-ng stays the default.
6. **Messages engine.** Matrix (AGPL, not in Debian, more apps) or Prosody (XMPP, in Debian, MIT). *Recommendation:* Prosody for 1.0 under the Debian-native rule; Matrix as a Market option.
7. **Directions engine.** *Recommendation:* pgRouting now (Debian, separate program), OSRM when Debian 14 ships; skip routino (AGPL files).
8. **Patent-encumbered codecs in a sold box.** *Recommendation:* keep Debian's ffmpeg for decoding, default to open codecs for recording, and get counsel before the first sale.
9. **LoRa first.** Debian has only the Meshtastic client (GPL-3.0); D-024 picked MeshCore. *Recommendation:* keep D-024 (own MIT MeshCore client), offer Meshtastic as an optional kit.
10. **Transmit in the first release.** *Recommendation:* receive-only for 1.0; transmit later behind the owner's licence and a tap.
11. **Robotics kits in the catalogue.** *Recommendation:* list the three robotics kits as "catalogue only" in `kits.json`, hidden from the Software screen until robotics is unparked.
12. **D-035 wording.** It says GPL engines run "in their own container", which could be read as banning Debian's GPL base tools. *Recommendation:* a founder-approved wording fix to "app engines".

Checked against the Debian 13 index: 109 base packages and 52 kits (all packages resolved; components and sizes from the index on 2026-12-07).

## 13. Known gaps and corrections (completeness critic, 2026-12-07)

Full review with evidence: [`native/CRITIC.md`](native/CRITIC.md). Not legal advice.
- **D-041 clash:** the Power Desktop kit (sway and Hyprland tiling) goes against "no new tiling window manager". Hold it until Zeus decides.
- **Task 1.7 correction:** do not *deny* AGPL. ghostscript (AGPL-3+) already ships through `cups`, and D-035 allows AGPL engines run unmodified in a container. Make AGPL a "review and notice" verdict instead.
- **kits.json fixes:**
  - The ten Power Desktop names carry " (trixie-backports)" inside the name. Use a `suite` field instead.
  - Remove gnome-weather and xinput-calibrator.
  - Mark metar, python3-forecast-solar, geoclue-2.0 and the cloud-LLM clients "needs internet".
  - Add `"status": "parked"` to the three robotics kits.
  - Move the 7 dependency-pulled kit packages to `already_in_image`.
- **Section 3 correction:** 7 of the 109 base additions are already in the image as dependencies (gstreamer1.0-plugins-base and -good, libgphoto2-6t64, libheif1, libvulkan1, lsof, ocl-icd-libopencl1). The real size change is below 280.04 MB. The direct package count is 200 in the index, not "about 218".
- **MeshCore:** Debian 14 ships python3-meshcore 2.3.19 and meshcore-cli 1.5.7. Weigh rebuilding them, like llama.cpp, before writing our own client (Debian-native first).
- **Unsourced claims to cite or mark UNVERIFIED:**
  - the NVIDIA "critical applications" clause
  - the Redis 8, Immich, PhotoPrism, LibreTranslate, Matrix and TAK Server licences
  - the firmware hardware coverage
  - the "founder calls of 2026-12-07", which are not in `docs/DECISIONS.md`
  - whether llama.cpp's build dependencies resolve on trixie
- **Missing niches (all Debian 13 `main`):**
  - money: gnucash, grisbi, hledger, beancount
  - family history: gramps
  - labels: glabels, barcode
  - console screen reader for a screenless box: fenrir
  - speech aid: kmouth
  - talking books: daisy-player
  - HF propagation: voacapl, pythonprop
  - Morse: cwcp
  - weather stations: python3-pywws
  - kids' coding: basic256, qlogo
  - CD/DVD import: whipper, abcde, handbrake (patent flag)
  - offline news: newsboat
  - boot-time RAM test: memtest86+
  - monitor brightness: ddcutil
  
  Candidate kits: "Home Admin" and "Ham Shack Extras". Add the rest to Access and Input, Learn and Language, and Rescue.
