<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian 13: what is in the archive that OneMind could use and does not yet

**For:** Zeus and builders · **Date:** 2026-11-29 · **Why:** the founder rule "check for a Debian package or a Linux feature first, and build only what is missing" (2026-11-26, sovereignty checklist question 8). Founder question: "what else is in the archive we can that we dont have?"

**How it was checked:** each name against Debian's archive index for trixie (`qa.debian.org/madison.php?...&s=trixie`) on 2026-11-29; "have" means in `os/rootfs/packages/` or already a Market app under `apps/`. Licences are **not** checked here: check each one before it is used (D-035; Samba, D-017, shows a GPL program can run on the box as a separate program).

**Debian is a toolbox, not the product.** A package gives a proven engine with security updates. OneMind still wraps it behind its own API, CLI, MCP and screens (D-035), and keeps the data exportable (D-036).

## The best fits, by app

| Use | Debian 13 package (version) | What it gives | Today |
|---|---|---|---|
| **Calendar and Contacts doors** | `radicale` 3.5.3 | CalDAV and CardDAV, so the phone's own apps sync | planned (`ONEMIND-APPS.md` §3b), not in the image |
| **Scanner** | `tesseract-ocr` 5.5.0, `ocrmypdf` 16.7.0, `sane-utils` 1.3.1 | text from photos, searchable PDFs, real scanners on the network | not in the image (`cups` printing is) |
| **Export in more formats** (D-036) | `pandoc` 3.1.11 | Markdown notes to Word, PDF, HTML, EPUB and back | not in the image |
| **Documents** | `libreoffice-core` 25.2.3 | the office engine (founder decision still open) | not in the image |
| **Recorder, Photos video** | `ffmpeg` 7.1.5 | audio and video conversion | not in the image |
| **Photos** | `libvips-tools` 8.16.1, `libimage-exiftool-perl` 13.25 | fast thumbnails, photo details (date, place) | not in the image |
| **Offline speech out** | `espeak-ng` 1.52.0 | text to speech with no cloud | not in the image |
| **Offline knowledge** | `kiwix-tools` 3.7.0, `zim-tools` 3.5.0 | all of Wikipedia and more, offline | Market app (container) |
| **Maps** | `gdal-bin` 3.10.3, `osmium-tool` 1.18.0, `postgis` 3.5.2, `mapnik-utils` 4.0.7 | preparing and drawing our own offline base map | `offline-maps` Market app; base map not built |
| **GPS on the box, TAK** | `gpsd` 3.25 | a USB GPS shared to every app | not in the image |
| **LoRa** (D-024) | `meshtastic`, `python3-meshtastic` 2.6.0 | the Meshtastic bridge planned for 1.1 | not in the image |
| **Folder sync to computers** | `syncthing` 1.29.5 | whole-folder sync | Market app (container); could become a host service |
| **Smart home messages** | `mosquitto` 2.0.21 | MQTT broker | Market app (container) |
| **Sending mail** (D-034 codes and notices) | `msmtp` 1.8.28 | a tiny SMTP sender for the owner's mail account | not in the image |

## Security and the network

| Use | Package (version) | What it gives |
|---|---|---|
| **Own DNS resolver** (fixes S10 in `docs/design/SOVEREIGNTY.md`) | `unbound` 1.26.2 | the box resolves names itself instead of asking 1.1.1.1 |
| **Time** | `chrony` 4.6.1 | more accurate time; it can also serve time to the house and the mesh (we use `systemd-timesyncd` today) |
| **Key ceremony** (D-031) | `yubikey-manager` 5.6.1, `pcscd` 2.3.3, `tpm2-tools` 5.7 | YubiKey and TPM tools |
| **Signed and encrypted exports** | `age` 1.2.1, `minisign` 0.12 | an export someone can encrypt with their own key and check later |
| **Calls and remote desktop through firewalls** | `coturn` 4.6.1 | a TURN relay on the box, so no outside relay is needed |
| **Hardening checks** | `lynis` 3.1.4, `aide` 0.19.1, `ssh-audit` 3.3.0, `fail2ban` 1.1.0 | audits, file-change checks, blocking repeated bad logins |

## The desktop on the box's own screen

| Use | Package (version) | What it gives |
|---|---|---|
| Kiosk and desktop session | `cage` 0.2.0, `labwc` 0.8.3, `sway` 1.10.1, `greetd` 0.10.3 | small Wayland compositors and a login manager (the kiosk exists today, `onemind-kiosk.service`) |
| Screen sharing in and out | `wayvnc` 0.9.1, `tigervnc-standalone-server` 1.15.0 | reach the box's screen from the Mac |
| Sound | `pipewire` 1.4.2, `wireplumber` 0.5.8 | audio for Recorder, calls and media |

### How the typefaces work (in the PC image since WO-102)

A **typeface** file holds the drawings of letters, and no single file holds every script. Each program on the box's screen names one: Inter for the bar, the launcher, messages and GTK programs such as Thunar, and JetBrains Mono for the terminal. When a name has a letter that typeface lacks, **fontconfig** (Debian's typeface finder) picks another installed one for that letter: Noto for most scripts, Noto Color Emoji for emoji, Unifont for Chinese, Japanese and Korean. An empty box means no installed typeface has the letter, so the cure is a package, not code.

- The packages are in `os/boards/x86_64-efi/packages-debian.txt`; the settings are in `os/rootfs/layers/desktop-pc/etc/xdg/`.
- A misspelt name gives no error, only another typeface. So the image build asks `fc-match` for each name and stops when the answer is wrong (`os/boards/x86_64-efi/post-install.sh`).
- The terminal `foot` has no right-to-left support ([its issue 756](https://codeberg.org/dnkl/foot/issues/756)), so Arabic and Hebrew names do not read from right to left there.

## Hub-to-hub sharing later (D-037)

`prosody` 13.0.1 (XMPP, a long-proven protocol where separate servers talk to each other) is worth a look when hub-to-hub transport is researched. It is a candidate only, not a choice.

## Not in Debian 13: these need our own build or a container

`llama.cpp` (local AI), `whisper.cpp` (speech to text), `piper-tts` (natural voices) and `vosk-api` (offline speech recognition): none is in trixie.

## Already there, so no need to add

- In the image: Samba, CUPS printing, NUT power, Avahi, NetworkManager, Flatpak, nftables, snapper.
- Fetched by the build, not from Debian: k3s, restic and NATS (`os/rootfs/fetch-onemind.sh`). Debian has `restic` 0.18.0, older than the 0.19.1 the build fetches.
- Not to add: Cockpit and Podman. They overlap the dashboard and k3s, which are already chosen.
