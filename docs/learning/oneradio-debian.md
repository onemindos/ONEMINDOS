# OneRadio: ham radio and LoRa from Debian 13

Founder asks, 2026-12-06: "One radio would be ham radio packages and LoRa" and "add all the ham radio packages if possible if it's simple". The rule is Debian native first: if Debian 13 has a package or feature for it, use it.

This page records what was checked in Debian, what the image now carries, and how the larger groups (kits) will install.

## Words used here

- **Hamlib**: the library most ham programs use to control a radio over its serial or USB "CAT" port. `rigctl` is its command line, `rigctld` its network daemon, and `rotctl` controls antenna rotators.
- **Dire Wolf**: a software modem. It turns a sound card into a packet radio TNC (terminal node controller), so it can decode and send APRS position reports and AX.25 packets.
- **APRS**: Automatic Packet Reporting System, a ham radio network that carries positions, short messages and weather.
- **AX.25**: the packet radio link protocol. Linux has it in the kernel, and `ax25-tools` attaches a modem to it as a network port.
- **RTL-SDR**: a cheap USB TV dongle (Realtek RTL2832U chip) used as a wide-band software-defined receiver.
- **SoapySDR**: a common driver layer for SDR hardware. `SoapySDRUtil --info` lists the drivers that can be used.
- **Debian Pure Blend**: a set of Debian metapackages for one field. The Hamradio blend has `hamradio-*` "task" packages, each recommending the programs of one area.
- **systemd-sysext**: a systemd feature that lays a signed disk image over `/usr`, so a read-only system can gain programs without being changed.

## What was checked in Debian 13 (trixie)

Checked on packages.debian.org (suite trixie, amd64) on 2026-12-06. The full list of each kit, with every package's version and own installed size, is in `sdk/schema/onemind.oneradio.json`.

- **Blend tasks.** Debian 13 has the hamradio blend at version 0.10: `hamradio-antenna`, `-datamodes`, `-digitalvoice`, `-logging`, `-morse`, `-nonamateur`, `-packetmodes`, `-rigcontrol`, `-satellite`, `-sdr`, `-tools` and `-training`, plus `hamradio-all`.
- **Programs.** All of these are in trixie: hamlib (`libhamlib-utils` 4.6.2-1), direwolf 1.7, fldigi 4.2.06, wsjtx 2.7.0, js8call 2.2.0, jtdx, chirp (20250502), gpredict, xastir 2.2.0, qsstv 9.5.8, freedv 1.8.11, gqrx-sdr 2.17.6, rtl-sdr 2.0.2, soapysdr 0.8.1, the ax25 tools, and pat 0.16.0 (Winlink email).
- **Meshtastic.** Debian 13 has it: `python3-meshtastic` 2.6.0-1, listed in the `hamradio-rigcontrol` task. Its Bluetooth library (`python3-bleak`) depends on `bluez`, the Bluetooth daemon, so it is a kit and not part of the base image.
- **Not checked.** arm64 was spot-checked for `direwolf` and `libhamlib-utils` only. The other packages are assumed to exist on arm64 because Debian builds them for every architecture, but this is UNVERIFIED until a Raspberry Pi image builds. The sizes are each package's own size. The real size a kit adds (with Qt, GTK and other libraries) is UNVERIFIED until a kit image is built.

## What the image carries: the OneRadio core

These are headless tools that are useful on a box with no screen. They come from Debian 13 with recommends off, at the versions in the pinned snapshot. They are listed in `os/rootfs/packages/debian-common.txt`, on the Debian leg only.

| Package | Gives | Own size (KiB) |
|---|---|---|
| `libhamlib-utils` | `rigctl`, `rigctld`, `rotctl` | 1,663 |
| `libhamlib4t64` (dependency) | the Hamlib library | 12,198 |
| `direwolf` | the APRS and packet soundcard modem | 1,812 |
| `libasound2t64` + `libasound2-data` (dependencies) | ALSA sound | 1,265 + 197 |
| `rtl-sdr` + `librtlsdr0` | `rtl_fm`, `rtl_tcp`, `rtl_power`, `rtl_test` | 254 + 115 |
| `ax25-tools` + `ax25-apps` + `libax25` | `kissattach`, `axlisten`, `axcall` | 845 + 313 + 97 |
| `soapysdr-tools` + `libsoapysdr0.8` | `SoapySDRUtil` | 116 + 410 |
| `soapysdr-module-rtlsdr` + `soapysdr0.8-module-rtlsdr` | SoapySDR's RTL-SDR driver | 6 + 113 |

That is about 19 MB together, if none of the dependencies is in the image already. Most of it is `libhamlib4t64`, which `direwolf` needs anyway. Some of these libraries may already be in the image, so the real number is whatever `packages.txt` shows after the next image build.

Why some packages stay out of the base image:
- **GUI programs** (WSJT-X, Fldigi, JS8Call, Gqrx, Gpredict, Xastir and others) need a screen and bring Qt or GTK.
- **Meshtastic** brings BlueZ.
- **pat** is 12.9 MB on its own and is only useful with a Winlink account.

Debian's `direwolf.service` is masked. It needs an `/etc/direwolf.conf` the image does not have, and a modem must never start by itself. Nothing in the core keys a transmitter or listens to a radio until a person sets it up.

Proof on a booted image: first-boot checks F60 and F61 (`test/qemu/CRITERIA-FIRSTBOOT.md` section 45).

## Kits: the larger groups

A **OneRadio kit** is one blend task. The kits are: Packet and APRS, Digital modes, Rig control, Meshtastic and LoRa, Software-defined radio, Satellites, Digital voice, Logging, Morse code, Antennas and coverage, Listening beyond amateur radio, and Licence training. `GET /v1/oneradio` lists each one, with the packages this image already has.

**Decision (recommended option, taken under "make recommended decisions"; Zeus may change it).** Kits will install as **signed system extensions (systemd-sysext)**, built from the same pinned Debian 13 snapshot as the image:

- **It is Debian native.** systemd-sysext is part of systemd in Debian 13, and the files are Debian's own packages. Nothing is rebuilt.
- **The read-only system stays unchanged.** An A/B update or a rollback still swaps the whole system. A kit built for one OS version is refused on another, because systemd checks the extension's release file.
- **The box already has the safe install path.** `onemind ext stage` takes only an image signed by a OneMind key and built for this box's extension level (Z-22, `test/qemu/CRITERIA-SYSEXT.md`).
- **Why not an app container.** A Market app must pin an image that is already built (validate-apps check 5), and passing a radio, sound card or SDR into an app pod needs the device grants of #854. Those grants are not built yet.
- **Why not Flathub.** Flathub builds are not Debian's packages, and only some of the programs are there.

**What is not built yet** (follow-ups):
1. A kit image build. For each kit, take its packages and their dependencies from the pinned snapshot, leave out what the image already has, and write a signed DDI named `onemind-oneradio-<kit>.raw`.
2. Signing those images with the release key, after the key ceremony (Step 5).
3. A host helper operation that stages a verified kit image, and a gateway action `oneradio.kit.install` with owner approval. When those exist, the screen's Install button appears and `kit_install.available` turns true.
4. Running the GUI members on the box's own screen (labwc desktop) or streamed. That needs the kit images first.

Until then, the gateway says plainly that kits cannot be installed yet, and no request is filed that could not run.

## Messages on OneMap (follow-up)

No data path exists yet. Showing APRS and LoRa positions on OneMap needs a small reader for Dire Wolf's KISS TCP port (and for Meshtastic or MeshCore radios) that publishes each position as an `onemind.datapoint/v1` asset on the bus, plus a OneMap layer for it. Dire Wolf must also be set up first: an owner-approved config naming the sound card, the call sign and receive-only or transmit. A transmit setting needs the owner's licence and an explicit approval, because AI never actuates without a person.
