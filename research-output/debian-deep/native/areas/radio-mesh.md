# Radio, mesh and off-grid comms: what Debian 13 gives OneMind

Area scope: ham radio, software-defined radio (SDR), packet and APRS, digital modes, LoRa, mesh routing, VPN and overlay networks, Tor and I2P, satellites.
Sources: the shared Debian index (trixie, trixie-backports, forky, queried 2026-12-07) and each package's own `debian/copyright` on sources.debian.org. Sizes are Installed-Size of the listed packages only, not their dependencies (so GUI and Python kits are bigger in real life, marked UNVERIFIED until a kit image is built). This is not legal advice.

## (a) Answer first: what Debian 13 gives us natively here

1. **Almost the whole ham radio world is in Debian 13 `main` (free software):** 149 packages in the `hamradio` section, plus 14 `hamradio-*` blend task bundles (Debian's own named package sets; 16 packages carry the `hamradio-` prefix, but `hamradio-files` and `hamradio-maintguide` are not bundles), hamlib 4.6.2, Dire Wolf 1.7, fldigi, WSJT-X 2.7.0, FreeDV, SoapySDR and the drivers for RTL-SDR, HackRF, Airspy, bladeRF, LimeSDR and UHD.
2. **Mesh routing and overlay tools are there too:** babeld, batctl and alfred (B.A.T.M.A.N. tools), Yggdrasil, Nebula, tinc, WireGuard tools, OpenVPN, strongSwan, FRR, BIRD, Tor and I2P (as `i2pd`). Our image already carries WireGuard tools, gpsd, chrony, iw, wpa_supplicant, bluez and the OneRadio core (hamlib tools, Dire Wolf, rtl-sdr, ax25, SoapySDR).
3. **LoRa is thin:** only `python3-meshtastic` (a Meshtastic client, 2.6.0) and `gtk-meshtastic-client`. MeshCore (our 1.0 LoRa messenger, D-024) reaches Debian only in forky (`meshcore-cli`, `python3-meshcore`). Reticulum, ChirpStack and LoRaWAN tools are not in Debian at all.
4. **The big gaps are sovereign-overlay servers and some SDR apps:** Headscale (our mesh coordinator), Tailscale client, NetBird, ZeroTier are not in Debian; SDRangel is forky-only; SDR++ is in trixie-backports only. We already ship Headscale from a vendor build (`os/rootfs/fetch-onemind.sh`).
5. **Licences are friendly:** everything we would add is GPL, LGPL, BSD, MIT or Boost, all in `main`. No AGPL found. Watch the non-free corners (odr-audioenc is `non-free`; bladeRF FPGA/firmware loaders are `contrib`) and patent-encumbered voice codecs (see section g).

## (b) Add to the base image (small, universally useful)

The base image is read-only and shipped to everybody, so only tiny, headless, useful-without-a-radio things go in. Total of the five rows below: **1.80 MB** (direct packages).

| Package | Version | Component | Size MB | Licence (from Debian copyright) | What it gives a OneMind box |
|---|---|---|---|---|---|
| `babeld` | 1.13.1+ds-1 | main | 0.20 | MIT (BSD-3 style licence on its bundled SHA code) | Multi-hop routing between boxes over Wi-Fi or cable with no router in the middle; the lightest routing daemon Debian has. Off until the owner turns it on. |
| `batctl` | 2025.0-2 | main | 0.20 | GPL-2 (MIT, ISC parts) | Control tool for B.A.T.M.A.N. advanced, the kernel layer-2 mesh. Needs the kernel module `batman-adv`: whether our kernel has it is UNVERIFIED (check `modinfo batman-adv` on a built image) |
| `pps-tools` | 1.0.2-2 | main | 0.09 | GPL-2+ | Reads a GPS "pulse per second" line; with gpsd and chrony (already in base) it gives an offline, accurate clock. |
| `multimon-ng` | 1.3.1+dfsg-1 | main | 0.13 | GPL-2+ (some files GPL-3+, LGPL-2.1+ or public domain) | Decodes pager, AFSK and similar data from `rtl_fm` (rtl-sdr is already in base). Receive only. |
| `rtl-433` | 25.02-1+deb13u1 | main | 1.18 | GPL-2+ (parts Apache-2.0, BSL-1.0) | Reads 433/868/915 MHz wireless sensors (weather stations, door sensors, tyre pressure) with the RTL-SDR dongle; offline sensor data for the map and Home. |

Considered and left out of the base:
- **`gpsd-clients`** (1.94 MB by itself): our own `debian-common.txt` comment says its dependencies add about 410 MB; the index shows `gpsd-clients` (not `gpsd-tools`) depends on Python, GTK and matplotlib; `gpsd-tools` itself needs only small C libraries. Keep out (comment claim not re-measured here, UNVERIFIED).
- **`hostapd`** (2.27 MB, BSD-3-clause): NetworkManager's hotspot mode already uses `wpasupplicant`, which is in base; add only if a test shows NM hotspot is not enough.
- **`tor`** (5.78 MB, BSD-3-clause): small, but owners who do not want it should not carry it; goes in the Private Network kit.
- **`libcodec2-1.2`** (16.12 MB, LGPL-2.1): large; it comes with FreeDV in the Digital kit.

## (c) Kits for this area

A kit is a named set of packages a user can add. Delivery follows the existing decision in `docs/learning/oneradio-debian.md`: a **signed tool pack (systemd-sysext)** built from the same Debian 13 snapshot as the image. Sizes are direct packages only (dependencies such as Qt, GTK, Python and NumPy come on top, UNVERIFIED).

| Kit | Packages | Direct size | Licences | Delivery |
|---|---|---|---|---|
| **K1 Packet and APRS (headless)** | `aprx`, `aprsdigi`, `uronode`, `linpac`, `pat`, `python3-aprslib`, `python3-pyhamtools`, `hamradio-files` (ax25-tools, ax25-apps, direwolf and hamlib are already in base) | **16.81 MB** | aprx BSD-3-Clause; aprsdigi GPL-2; uronode GPL-2+; pat MIT; aprslib GPL-2+; pyhamtools MIT; linpac licence not machine-readable, UNVERIFIED | Signed tool pack. Runs headless; the dashboard talks to it. |
| **K2 Digital modes and voice (screen)** | `fldigi`, `flrig`, `flmsg`, `flamp`, `flwrap`, `wsjtx`, `wsjtx-data`, `js8call`, `freedv` (+ `codec2`, `libcodec2-1.2`), `chirp`, `qsstv` | **90.35 MB** (73.97 MB without `codec2` and `libcodec2-1.2`) | fldigi/flrig/flmsg GPL-3+; wsjtx GPL-3 (+MIT parts); js8call GPL-3 (WSJT-X terms); freedv LGPL-2.1; codec2 LGPL-2.1; qsstv GPL-3; chirp GPL-2+/GPL-3+ | Signed tool pack, shown on the box's own screen or streamed (Qt/GTK programs). Needs the device grants in #854. |
| **K3 SDR and Satellites** | `gnuradio`, `gr-osmosdr`, `gqrx-sdr`, `cubicsdr`, `hackrf`, `airspy`, `soapysdr-module-hackrf` + `soapysdr0.8-module-hackrf`, `inspectrum`, `readsb`, `gpredict`, `gr-satellites`, `satdump`, `satdump-data` | **108.14 MB** (30.93 MB without the satellite half) | gnuradio GPL-3+ / LGPL-3+; gqrx GPL-3+ (+Apache-2.0, CC-BY-3.0 art); cubicsdr GPL-2+; hackrf GPL-2+; airspy GPL-2+/LGPL; inspectrum GPL-3+; readsb BSD-2/GPL-2+/GPL-3+; gr-satellites GPL-3+; satdump GPL-3 (many bundled MIT/BSD/Apache libraries); gpredict GPL (older, not machine-readable) | Signed tool pack. GNU Radio's own dependency list pulls Python, Qt5, NumPy, a terminal: real size UNVERIFIED, likely several hundred MB. Split into "SDR" and "Satellites" packs if too big. |
| **K4 Private network and mesh** | `babeld`/`batctl`/`alfred` (if not in base), `yggdrasil`, `tor`, `torsocks`, `obfs4proxy`, `snowflake-client`, `nyx`, `i2pd`, `python3-meshtastic`, `python3-bleak` | **74.20 MB** | yggdrasil LGPL-3 (+MIT); tor BSD-3-clause; torsocks GPL-2+; obfs4proxy BSD-2-clause; snowflake BSD-3-clause; i2pd BSD-3-clause; meshtastic client GPL-3.0-only; bleak MIT; batctl/alfred GPL-2 | Signed tool pack; every service off until the owner approves it. Python parts need the box's Python. Meshtastic here is client only (talks to a radio plugged in); `bluez` is already in base, so the older note "Meshtastic brings BlueZ" no longer blocks it. |

Notes on the kits:
- **The kit table in `sdk/schema/onemind.oneradio.json` already has 12 blend-task kits** (packet-aprs, digital-modes, rig-control, meshtastic, sdr, satellite, digital-voice, logging, morse, antenna, listening, training). The four kits above are a shorter, owner-facing regrouping of the same Debian packages plus the mesh and private-network half the blend does not cover. Zeus can keep the 12 as "advanced" and show these four as the front door.
- The Debian blend task metapackages (`hamradio-all`, `hamradio-sdr`, ...) exist in trixie (0.10) and each is 0.01 to 0.02 MB, but they only list recommended packages. Use them as the source list, not as a dependency.
- **Optional Z-Wave/Zigbee side (not radio-comms, noted so it is not lost):** Debian has `python3-zigpy` (0.80.1), `python3-zigpy-znp`, `libopenzwave1.6t64`. Our `70-onemind-radio.rules` already names Zigbee/Thread dongles; Home Assistant handles this better in a container.

## (d) Coming in Debian 14 (forky) or trixie-backports

| Package | In trixie | Newer | Where | Why it matters |
|---|---|---|---|---|
| `meshcore-cli` 1.5.7-2, `python3-meshcore` 2.3.19-2 | not present | yes | forky | MeshCore is our 1.0 LoRa messenger (D-024); the Debian client libraries only arrive in forky. |
| `sdrangel` 8.2.0 (155 MB) | not present | yes | forky | Full-featured SDR front end; huge. |
| `sdrpp` 0.0~git20260520 (6.90 MB) | not present | yes | trixie-backports | Lighter SDR receiver than GNU Radio's GUI apps. |
| `wsjtx` 3.0.2 (17.96 MB) | 2.7.0 | yes | trixie-backports (forky has 3.3.0~beta8) | Newer weak-signal modes. |
| `direwolf` 1.8.1 | 1.7 | yes | trixie-backports | Newer APRS/packet modem; our core ships 1.7. |
| `libhamlib4t64` 4.7.2 | 4.6.2 | yes | trixie-backports | Support for newer rigs; same library direwolf needs. |
| `js8call` 3.0.3, `pat` 1.0.0 | 2.2.0, 0.16.0 | yes | forky | Major-version jumps. |
| `gnuradio` 3.10.12.0-6, `gr-satellites` 5.8.0, `hackrf` 2026.01.3, `rtl-sdr` 2.0.3 | older | yes | forky | Refreshes. |
| `tor` 0.4.9.11 (bpo) / 0.4.9.16 (forky), `wireguard-tools` 1.0.20250521 (bpo), `openvpn` 2.7.10 (bpo), `bird3` 3.3.2 (bpo) | older | yes | backports/forky | Security-relevant refreshes. |
| `yggdrasil` 0.5.15, `i2pd` 2.59, `nebula` 1.11.0, `batctl` 2026.4 | 0.5.12, 2.56, 1.9.3, 2025.0 | yes | forky | Refreshes. |
| `python3-meshtastic` 2.7.11 | 2.6.0 | yes | forky | Newer firmware protocol. |

Rule of thumb: a backport is a Debian-built package of a newer version for trixie; it is still "Debian native" and signed by Debian. Prefer backports to our own builds when the base needs a fix. Tor in trixie already gets security updates (`+deb13u1`).

## (e) Not in Debian 13 (things people expect)

| Expected | Status in the index | Native alternative or our path |
|---|---|---|
| Meshtastic firmware and the `meshtasticd` daemon | absent (client `python3-meshtastic` only) | Talk to a radio running upstream firmware (GPL-3.0, own repo bridge per D-024). A Linux-native daemon would be a container or vendor build. |
| MeshCore firmware | absent; client libs forky only | Upstream MeshCore firmware (MIT per D-024) flashed on the radio; client from forky backport or vendored Python wheel. |
| Reticulum (`rns`), LXMF, NomadNet, Sideband | absent in all three suites | Python wheels from PyPI in a container or signed pack. Reticulum's licence UNVERIFIED here (it is not plain MIT as far as we know; check before bundling). |
| Headscale | absent | Already vendored (`fetch-onemind.sh`, BSD-3 per our unit file). Debian cannot supply it. |
| Tailscale client, NetBird, ZeroTier, Lokinet, cjdns | absent (Debian has only Tailscale API helper libraries) | D-044: our own hardened client build. Debian native options for the same job are WireGuard, Nebula, Yggdrasil, tinc. |
| `batman-adv` as a package | absent as a package (it is a Linux kernel module); `batctl` is present | Check the kernel config of our image; UNVERIFIED. |
| `olsrd` | absent | `babeld` or `bird`/`frr` do the same job natively. |
| dump1090 / tar1090 / dump1090-fa, OpenWebRX, SDR++ (trixie), SDRangel (trixie), URH, kalibrate-rtl, rtl_airband, acarsdec, dumpvdl2, Kismet, wsprd as its own package, ARDOP/VARA, SatNOGS client, radiosonde_auto_rx, Cloudlog, hamclock | absent in all three suites unless noted | For ADS-B use `readsb` (present). Others: rebuild Debian source (Debian packaging tooling), Flatpak, or a container. VARA is closed-source and Windows-only: no path. |
| LoRaWAN servers (ChirpStack, The Things Stack, Basics Station), Python LoRa libraries | absent | Containers (ChirpStack is MIT/Apache upstream; check before bundling). |
| `python3-rtlsdr` (pyrtlsdr) | absent | Use `python3-soapysdr` (present, 1.67 MB). |

## (f) Name traps

| Looks like | Actually |
|---|---|
| `hamlib` | There is no package `hamlib`; the library is `libhamlib4t64`, tools in `libhamlib-utils`, Python in `python3-hamlib`. |
| `soapysdr-module-X` vs `soapysdr0.8-module-X` | The first is a 0.01 MB metapackage; the second holds the real driver (our base lists the first for rtlsdr; apt pulls the second). |
| `gr-framework` | A plotting framework (GKS), not GNU Radio. |
| `multimon` vs `multimon-ng` | Two decoders; the second is the maintained one. |
| `rtla` | Real-time Linux analysis, not RTL-SDR. |
| `alfred` | B.A.T.M.A.N. data distribution daemon, not a launcher. |
| `bird*`, `babel*` | `bird2/bird3` is a routing daemon; `birdfont`, `birdtray` are not. `babeld` is the routing daemon; `babel-minify` is JavaScript tooling. |
| `nebula` | Slack's network overlay (matches), not a science package; 47.38 MB. |
| `yggdrasil` | The mesh network program (18.82 MB). `golang-github-yggdrasil-network-yggdrasil-go-dev` is only a library. |
| `i2pd` | The only I2P in Debian (C++); there is no Java `i2p` package. |
| `python3-meshtastic` | A client for a radio plugged in; it is not a Meshtastic node by itself. |
| `chirp` | Radio programming software, not a bird package. |
| `pat` | Winlink email client for ham radio. |
| `satdump-data` | 46.89 MB of data the 22.90 MB program needs; count both. |
| `gnuradio-doc` | 301.35 MB of documentation; never install on a box. |
| `tor-geoipdb` | 25.28 MB country database; not needed for a client. |
| `wireguard` | A 0.01 MB metapackage; the work is in `wireguard-tools`, and the module is in the kernel. |
| `dsdcc` | Library only (0.04 MB); the `dsd` program is absent. |

## (g) Licence flags for this area

Everything recommended is in `main`, so it is free software by Debian's rules. Items to watch:

| Item | Flag |
|---|---|
| `odr-audioenc` | **non-free** (DAB encoder); skip. The other `odr-*` tools are `main`. |
| `bladerf-fpga-*`, `bladerf-firmware-fx3` | **contrib** (free tools that load vendor bitstreams); keep out of the default pack. |
| Meshtastic client | **GPL-3.0-only**: keep our bridge in its own repo (as D-024 already does); do not link it into Apache-2.0 OneMind code. |
| `libhamlib`, `codec2`, `freedv`, `yggdrasil` | LGPL: fine to call as separate programs; do not statically link. |
| `yggdrasil` | LGPL-3 (a dependency that carries more terms than Apache-2.0 projects like). |
| `wsjtx`, `js8call`, `gnuradio`, `gqrx`, `satdump`, `fldigi` | GPL-3 family: run as separate programs/packs; never copy code into the gateway. |
| `openvpn` | GPL-2 with OpenSSL exception; fine as a separate program. |
| Voice codecs | `codec2` is an open codec by design. The AMBE/IMBE family (DMR, D-STAR, P25 voice) is patent-encumbered: Debian ships `dsdcc` and `qdmr` and we have not checked patent status. UNVERIFIED; treat as legal-review-before-shipping. |
| Radio transmit rules | Any transmitting kit (APRS, Winlink, FreeDV, JS8Call, fldigi) needs the owner's amateur licence and call sign; LoRa power/band rules are country-specific. A OneMind box must never key a transmitter without the owner's tap (D-024, "AI never actuates without human approval"). |
| AGPL | None found among recommended packages. (Headscale is BSD-3; ChirpStack and Reticulum licences UNVERIFIED.) |
| Research-only models | None in this area (no model weights involved). |

## (h) How it plugs into OneMind

| Debian piece | OneMind feature that uses it | Existing code | Front-end needed |
|---|---|---|---|
| hamlib tools, Dire Wolf, ax25, rtl-sdr, SoapySDR (base) | OneRadio: `GET /v1/oneradio` shows tools, receivers, radios, kits | `core/onemind_core/oneradio.py`, `routers/radios.py`, `internal/detect/radios.go` | A "Radio" screen listing tools, dongles and kits. Status exists in the API; the Install button waits on kit images. |
| LoRa radios (MeshCore/Meshtastic USB) | Messages module; radio card with owner confirm | `core/onemind_core/radios.py`, `sdk/schema/onemind.radios.json`, udev rules `70-onemind-radio.rules` | Messages thread view; "Transmit" button always asks the owner. |
| `aprx`/Dire Wolf KISS port, `python3-aprslib` | APRS positions on OneMap and TAK bridge (D-032) | not built (stated in `oneradio-debian.md`) | A OneMap layer for APRS stations; a reader that publishes `onemind.datapoint/v1`. |
| `rtl-433`, `readsb`, `multimon-ng` | Sensors and aircraft on OneMap; Home | not built | A "Sensors" list and a map layer; receive only, so no approval needed. |
| `gpsd` + `pps-tools` + `chrony` | Box position (`GET /v1/system/position`) and offline time | `os/rootfs/packages/debian-common.txt` comment, `core/onemind_core/geo/positions.py` | Already shown; add "time source: GPS" to the status card. |
| `babeld`/`batctl`/`yggdrasil`/`nebula`/`tinc` | Box-to-box reach with no internet (below the Headscale mesh) | `core/onemind_core/mesh.py`, `reach.py`, `netconf.py`, `docs/architecture/NETWORKING.md` | A "Local mesh" toggle on the Network screen with a plain "who can I see" list. |
| `tor`, `i2pd` | Optional anonymous reach and censorship fallback | not built | A switch under Network: off by default, owner approval, shows onion address. |
| WireGuard (base) | Fixed links to the owner's relay | `NETWORKING.md` section 4.4 | Already planned. |
| `gpredict`, `gr-satellites`, `satdump` | Satellite pass times and weather images (offline) | not built | A "Sky" card: next passes, last image; AI only reads. |

Where the AI comes in: Legacy (the assistant) may read receive-only data (sensors, aircraft, APRS) and draft messages, but only the owner's tap transmits (D-024). Robotics stays catalog only.

## (i) Five ordered next steps

1. **Add the five small base packages** (`babeld`, `batctl`, `pps-tools`, `multimon-ng`, `rtl-433`; 1.80 MB direct) to `os/rootfs/packages/debian-common.txt` with the usual masked-service pattern; prove with `modinfo batman-adv` and a first-boot check that nothing starts by itself.
2. **Build one kit image end to end**, K1 Packet and APRS (16.81 MB direct, headless), as the proof of the whole sysext path; the rest of the kits reuse it. Blocked on the release key (Step 5) for signing.
3. **Write the APRS/sensor reader** (Dire Wolf KISS or `aprx` to `onemind.datapoint/v1`, then `rtl-433` and `readsb`) and one OneMap layer. This turns the packages into something Zeus can see.
4. **Settle the LoRa path:** vendor MeshCore client libraries now (MIT) and take Debian's forky packages when available; keep Meshtastic as the separate GPL-3.0 bridge. Verify whether Reticulum is worth a container pack after reading its licence.
5. **Decide the local mesh engine** (babeld versus B.A.T.M.A.N. versus Yggdrasil) with a two-box lab test on the R530 VMs and the Dell, then ship a "Local mesh" switch; then a legal pass on codecs and transmit rules before any transmit-capable kit ships.

Checked against the Debian 13 index: 95 packages checked, 6 corrected.
