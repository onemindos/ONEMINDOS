# Devices, IoT and home: what Debian 13 gives OneMind natively

Area: MQTT, Zigbee/Z-Wave/Thread/Matter, Bluetooth, 1-Wire/I2C/SPI/GPIO, microcontroller tools, home automation, UPS, energy and zeroconf.
Evidence: Debian 13 "trixie" package index (plus trixie-backports and forky), queried 2026-12-07. Sizes are Installed-Size of the named packages only, not their dependencies. Licences come from Debian's copyright files for the source package. This is research, not legal advice.

## (a) Answer first

1. **The low-level plumbing is all in Debian 13 `main`:** MQTT broker and clients, GPIO/I2C/SPI tools, 1-Wire, CAN, Modbus, Bluetooth and mDNS (the "find devices on the local network" system), UPS, and the ESP32/AVR/STM32 flashing tools.
2. **We already ship** `bluez`, `avahi-daemon`, `avahi-utils`, `libnss-mdns`, `nut-client`, `nut-server`, `lm-sensors`, `gpsd`, `rtl-sdr`, `usbutils`, `smartmontools`, `socat`. UPS works today (`onemind-ups.service`).
3. **The big home-automation hubs are not in Debian:** Home Assistant, Zigbee2MQTT, Z-Wave JS, Node-RED, ESPHome, openHAB, Domoticz, and any Matter/Thread controller are all absent from Debian 13, trixie-backports and forky. We already package them as app containers in `apps/`.
4. **Debian does carry the Python libraries those hubs sit on:** `python3-zigpy` (+ radio drivers), `python3-aioesphomeapi`, `python3-bleak`, `python3-zeroconf`, `python3-python-otbr-api`, `python3-pymodbus`. Good for OneMind's own gateway code, not a replacement for the hubs.
5. **Licensing is clean for a sovereign box:** nearly everything is GPL/LGPL/BSD/MIT/EPL in `main`. No `non-free` package is needed (one non-free firmware package, `bluez-firmware`, exists for some Bluetooth adapters; which ones is UNVERIFIED). Nothing here is AGPL in the shipped programs.

Terms in one line each: **MQTT** = a small publish/subscribe message system that cheap sensors speak. **GPIO / I2C / SPI** = wires and buses on a circuit board that sensors and relays hang off. **1-Wire** = a one-cable sensor bus (mostly temperature probes). **CAN** = the vehicle/machine bus. **Modbus** = the old factory and solar-inverter protocol. **Zigbee / Z-Wave / Thread / Matter** = home smart-device radios and the new cross-vendor standard. **BLE** = Bluetooth Low Energy, used by small sensors. **mDNS** = how devices announce themselves on a LAN without a server. **NUT** = Network UPS Tools, one program that talks to hundreds of UPS models. **sysext** = systemd's signed add-on image that layers extra programs onto the read-only base.

## (b) Add to the base image

Small, universally useful, and none is in our image today (checked against `ours.txt`). Combined: **2.30 MB** (two of the nine, `python3-libgpiod` and `python3-serial`, are Python libraries; the rest are command-line tools).

| Package | Version | Debian component | Size MB | Licence | What it gives a OneMind box |
|---|---|---|---|---|---|
| `gpiod` | 2.2.1-2+deb13u1 | main | 0.21 | GPL-2+ (library LGPL-2.1+) | Read and switch GPIO pins by name. The modern replacement for the old sysfs files; needed on RPi 5 and Jetson boards |
| `python3-libgpiod` | 2.2.1-2+deb13u1 | main | 0.15 | GPL-2+ / LGPL-2.1+ | Same, for the gateway's Python code |
| `i2c-tools` | 4.4-2 | main | 0.31 | GPL-2+ / LGPL-2.1+ | `i2cdetect` shows which sensors are plugged on the I2C bus; first step in every sensor bring-up |
| `spi-tools` | 0.8.4-1 | main | 0.04 | GPL-2 | Command-line SPI access for displays and ADCs |
| `can-utils` | 2023.03-1 | main | 0.71 | GPL-2 (many files dual BSD-3-clause) | Look at and send CAN frames; the `can-adapter` app and any vehicle/robot bus need it |
| `picocom` | 3.1-4 | main | 0.11 | GPL-2+ (some BSD-2-clause) | Tiny serial terminal to talk to a board or radio over USB |
| `mosquitto-clients` | 2.0.21-1 | main | 0.28 | EPL-2.0 or EDL-1.0 (Eclipse's BSD-3-style licence); one bundled file BSD-1-clause | `mosquitto_sub` / `mosquitto_pub`: the support tool for "is my sensor talking?" without installing a broker |
| `python3-serial` | 3.5-2 | main | 0.45 | BSD-style (pyserial's own text) | Python serial port access (radios, UPS, Modbus RTU) |
| `mdns-scan` | 0.5-5+b1 | main | 0.03 | GPL-2.0+ | Lists what is announcing itself on the LAN; proof the box's own mDNS works |

Already in the image and kept: `bluez` 5.82-1.1 (GPL-2+ / LGPL-2.1+), `avahi-daemon` + `avahi-utils` 0.8-16 (LGPL-2.1+ mostly), `libnss-mdns` 0.15.1-4+b1, `nut-client` + `nut-server` 2.8.1-5+deb13u1 (GPL-2 and GPL-3 parts), `lm-sensors`, `gpsd` 3.25-5+deb13u2.

Not added to the base on purpose: the `mosquitto` broker itself. OneMind already has its own message bus (NATS, with an MQTT listener the `mosquitto` app can bridge to), and a second always-on broker in the base would be a second thing to secure. It stays an app (see kit 2).

## (c) Kits for this area

A kit is a named set of packages a user can add. Sizes are `q.py size` totals of the listed packages, direct only.

| Kit | Packages | Size | Licences | Delivery |
|---|---|---|---|---|
| **1. Maker Bench** (build and flash microcontrollers) | `esptool` 4.7.0, `micropython` 1.25.0, `micropython-mpremote` 1.24.1, `dfu-util` 0.11-3, `avrdude` 7.1, `openocd` 0.12.0-3, `stlink-tools` 1.8.0-1.1 | **12.95 MB** | GPL-2+ (esptool, openocd, avrdude), MIT/Expat (micropython), GPL-2+ (dfu-util), BSD-3-clause (stlink-tools) | Signed tool pack (systemd-sysext); the read-only base stays small and the owner turns it on in Plugins |
| **2. Home Bridge** (talk to home devices, from OneMind's own code) | `mosquitto` 2.0.21, `python3-paho-mqtt` 2.1.0, `python3-zigpy` 0.80.1 + `-znp`, `-deconz`, `-zigate`, `python3-aioesphomeapi` 25.1.0, `python3-bleak` 0.22.3, `python3-zeroconf` 0.147.0, `rtl-433` 25.02-1+deb13u1, `python3-python-otbr-api` 2.7.0, `wpan-tools` 0.9-1 | **5.17 MB** | EPL-2.0 or EDL-1.0 (mosquitto), EPL-1.0 or BSD-3 (paho), GPL-3+ (zigpy), MIT (bleak, aioesphomeapi), LGPL-2.1+ (zeroconf), GPL-2+ (rtl-433), ISC/GPL-2+ (wpan-tools), otbr-api and zigpy radio drivers UNVERIFIED | Offline pack of `.deb` files, installed by a signed tool pack. The hubs themselves (Home Assistant, Zigbee2MQTT, ESPHome, Node-RED, Mosquitto 2.1) stay **app containers** already in `apps/` |
| **3. Power and Energy** (UPS, solar, battery, meters) | `nut-snmp`, `nut-modbus`, `nut-xml` (2.8.1-5+deb13u1), `python3-nut` 2.8.1, `upower` 1.90.9, `mbpoll` 1.5.2, `python3-pymodbus` 3.8.6, `solarpowerlog` 0.25-2, `python3-pysma` 0.7.5, `python3-forecast-solar` 4.1.0, `python3-aiosolaredge` 0.2.0, `prometheus-mqtt-exporter` 0.1.7 | **18.49 MB** (12.56 of it is the exporter; drop it for 5.9 MB) | GPL-2/3 (NUT), GPL-2+ (upower), GPL-3+ (mbpoll, solarpowerlog), BSD-3/MIT (pymodbus), pysma/forecast-solar/aiosolaredge/exporter UNVERIFIED | Signed tool pack. Network UPS and Modbus drivers are only needed on a few boxes. `nut-server` and `nut-client` stay in the base |
| **4. Wired Field Bus** (1-Wire, CAN, IIO, serial servers, KNX) | `owfs` + `owfs-fuse` 3.2p4, `digitemp` 3.7.2, `python3-can` 4.5.0, `libiio-utils` + `iiod` 0.26-2, `ser2net` 4.6.4, `knxd` 0.14.73, `python3-smbus` 4.4, `python3-spidev` 3.6, `libcoap3-bin` 4.3.4 | **4.30 MB** | GPL-2 and LGPL-2 mix (owfs), LGPL-3 (python-can), LGPL-2.1+ (libiio), GPL-2/GPL-3 (ser2net, with OpenSSL exception), GPL-2+ (knxd; see flags), BSD-2-clause (libcoap) | Signed tool pack. For industrial/robot-adjacent installs; pairs with the `modbus-adapter`, `can-adapter`, `bacnet-adapter`, `opcua-adapter` apps |

Why not one big kit: each is installed for a different reason, and the signed-pack model lets the owner see and remove one without touching the others.

Note on UPS: use NUT, not `apcupsd`. Both are in Debian 13 (`apcupsd` 3.14.14-5, GPL-2+), but only NUT covers non-APC UPSes and is already wired. Shipping both would make two programs fight over the same USB device.

## (d) Coming in Debian 14 ("forky") or backports

`trixie-backports` carries **none** of this area's packages today (zero hits). Forky gives newer versions of the same things:

| Package | Debian 13 | forky | Why it matters |
|---|---|---|---|
| `mosquitto` | 2.0.21-1 | 2.1.4-1 | MQTT 2.1 line; our app container is already on 2.1.2 |
| `bluez` | 5.82-1.1 | 5.88-1+b1 | Newer BLE and LE Audio fixes |
| `arduino-cli` | not in 13 | 1.6.0+ds1-2 (29.96 MB) | The modern Arduino build tool; trixie has only the old 1.8 IDE (`arduino` 1.8.19) |
| `python3-zigpy` | 0.80.1-2 | 2.3.0-1 | Big version jump; zigpy radio drivers also move |
| `python3-aioesphomeapi` | 25.1.0-2 | 45.5.2-3 | Much newer ESPHome protocol |
| `python3-bleak` | 0.22.3-1 | 3.1.0-1 | Major version |
| `python3-pymodbus` | 3.8.6-2 | 3.15.0-2 | Newer Modbus |
| `rtl-433` | 25.02-1+deb13u1 | 26.07-1 | More sensor protocols decoded |
| `libmodbus5` | 3.1.11-2 | 3.2.0-1 | Library update |
| `gpiod` | 2.2.1-2+deb13u1 | 2.2.5-1+b2 (also adds `gpiod-sysfs-proxy` 1.0.2) | Compatibility for old GPIO scripts |
| `python3-meshtastic` | 2.6.0-1 | 2.7.11-1 | Mesh radio client (GPL-3.0-only) |
| `python3-python-otbr-api` | 2.7.0-1 | 3.1.0-1 | Thread border router client |

Also new in forky: `python3-home-assistant-intents` 2026.3.3 (11.19 MB, voice-command data for Home Assistant, **not** Home Assistant itself).

Plan: stay on trixie; build any wanted forky package from Debian's source on our own build machine (rebuild Debian's source) so the signed image keeps one Debian base.

## (e) Not in Debian 13 (checked: not in trixie, trixie-backports, forky)

| Expected | Native alternative / our path |
|---|---|
| Home Assistant (Core/OS) | App container `apps/home-assistant` (already there). Debian only has helper libraries (`python3-home-assistant-bluetooth`, `python3-hassil`, `python3-hass-nabucasa`). Note `hass-nabucasa` is the client for a paid cloud service; never ship it enabled |
| Zigbee2MQTT | App container `apps/zigbee2mqtt` (GPL-3.0). Native option: `python3-zigpy` stack, which would mean writing our own bridge |
| Z-Wave JS / Z-Wave JS UI | Debian has only `libopenzwave1.6t64` 1.6.1914 (the OpenZWave library, version 1.6; upstream health UNVERIFIED) and `python3-zwave-js-server-python` (a client with no server). Our path: Z-Wave JS UI as a container; Z-Wave is a radio standard with licensing on the hardware side, so ask before promising it |
| Matter controller (`chip-tool`, `python-matter-server`) and OpenThread border router (`ot-br-posix`) | Not in Debian at all. Path: container for Matter server; build OTBR from upstream source if we want Thread. Debian has only the REST client `python3-python-otbr-api` |
| Node-RED | App container `apps/node-red` (already there) |
| ESPHome (the tool that builds firmware for ESP chips) | App container `apps/esphome`. Debian has `esptool` (flasher) and `python3-aioesphomeapi` (client) only |
| PlatformIO | Not in Debian. Native path: `arduino-cli` from forky, or `esptool` + `micropython` + `gcc-arm-none-eabi` tool chains already packaged (`binutils-arm-none-eabi`, `binutils-avr`, `binutils-riscv64-unknown-elf` are in 13) |
| openHAB, Domoticz | Containers if ever wanted; no Debian package |
| EMQX, NanoMQ (heavy MQTT brokers) | Not needed; `mosquitto` + NATS cover it |
| Telegraf, Grafana | Not in Debian (`influxdb` 1.6.7 is, but ancient). Grafana is already an app container (`apps/grafana`) |
| ChirpStack (LoRaWAN) | Not in Debian; container. Our LoRa path is MeshCore (D-decision), not LoRaWAN |
| Meshtastic firmware | Only the Python client is in Debian (`python3-meshtastic`) |

## (f) Name traps

| Looks like | Actually is |
|---|---|
| `nut` | Network UPS Tools (good). But `nutsqlite` is a diet tracker, `nutcracker` a Redis proxy, `nuttcp` a network tester |
| `libopenthreads*` | C++ thread wrapper ("OO thread interface for C++"), **not** OpenThread (the Thread networking stack) |
| `openzwave` | Sample program of a dead library, not a Z-Wave hub |
| `python3-home-assistant-bluetooth` | Helper models only; does not install Home Assistant |
| `python3-hass-nabucasa` | Home Assistant's cloud-service client ("secure access to cloud services"); conflicts with our "no outside account" rule |
| `arduino` | The old 1.8.19 desktop IDE (8.72 MB), not `arduino-cli` |
| `micropython` | Runs MicroPython on the host computer; the firmware for chips is separate |
| `wpan-tools` | Configures 802.15.4 radios (Zigbee/Thread layer 1); not a Thread stack |
| `bluetooth` | Metapackage that pulls `bluez` plus extras; we install `bluez` directly |
| `bluez-source` | 100.64 MB of source code, not a tool |
| `pigpio-tools`, `python3-gpiozero` | Raspberry Pi only, built on an old pin interface; use `gpiod` |
| `piper` (other area) | A mouse tool in Debian, not the speech engine |
| `libgpiod` | Not a package name; the runtime is `libgpiod3`, tools are `gpiod` |

## (g) Licence flags for this area

| Item | Flag |
|---|---|
| `knxd` 0.14.73 | Debian's copyright file lists AGPL-3.0+ for two build files (`m4/compileroption.m4`, `m4/features.m4`); the program itself is GPL-2.0+. AGPL is on our flag list. Build files only, but check upstream before bundling; put KNX in an optional pack |
| `python3-zigpy` | GPL-3+. Fine to ship; if linked into our Apache-2.0 gateway code, the combined work must be GPL-compatible. Keep it behind a process boundary (a bridge) |
| `mbpoll`, `solarpowerlog`, `python3-meshtastic` | GPL-3 family; same process-boundary rule |
| `python3-can` | LGPL-3: fine as a separate library |
| `ser2net` | GPL-2 with OpenSSL exception: fine |
| `owfs` | Mixed GPL-2, LGPL-2, BSD, Apple and "TINL-2" files: read before redistributing |
| `mosquitto` (broker, 2.0.21) | EPL-2.0 or EDL-1.0 (EDL-1.0 is the Eclipse Distribution Licence, BSD-3-clause in substance): pick EDL; EPL is weak copyleft |
| `python3-paho-mqtt` | EPL-1.0 or BSD-3-Clause: pick BSD-3 |
| `bluez-firmware` | **non-free-firmware** (Debian describes it as "Firmware for Bluetooth devices"; which adapters need it is UNVERIFIED). Leave out of the free image; offer in a separate "non-free firmware" pack |
| `python3-hass-nabucasa` | Licence not checked (UNVERIFIED) and it targets an outside cloud service: skip |
| Patent/codec | Nothing here is a media codec. Z-Wave, Zigbee and Thread/Matter radios and logos have their own certification terms; the Debian software is free but selling a "Zigbee certified" product is a separate legal matter |
| Not fetched | Licences for `python3-pysma`, `python3-forecast-solar`, `python3-aiosolaredge`, `prometheus-mqtt-exporter`, zigpy radio drivers, `python3-python-otbr-api` are UNVERIFIED |

## (h) How it plugs into OneMind

| Package group | Existing OneMind feature | What the front end needs |
|---|---|---|
| `gpiod`, `i2c-tools`, `spi-tools`, `python3-libgpiod` | The node daemon (`cmd/`, `internal/detect`) already reports USB serial radios and capabilities in its heartbeat; gateway shows them via `/v1/radios` | A "Hardware buses" card in the Devices screen: list I2C/GPIO/SPI/CAN buses found, with a human-approved "grant this bus to app X" (same shape as radio grants). AI may read, never switch a pin without approval |
| `can-utils`, `python3-can`, `owfs`, `libiio` | Apps `can-adapter`, `modbus-adapter`, `bacnet-adapter`, `opcua-adapter`; registry `/v1/integration-devices`; map | Sensor devices appear in Devices (already built); add "bus health" and a live reading with a Real/Simulated badge |
| `mosquitto-clients`, `mosquitto` | App `mosquitto` with optional NATS bridge (issue #199); gateway Fabric bridge intake `POST /v1/bridges/<app>/events` | An "MQTT inspector" panel in the Fabric screen: topics seen, last message, who may publish (publisher can control devices, so age-rated 18 already) |
| `python3-zigpy*`, `wpan-tools`, `python3-python-otbr-api` | `/v1/radios` already lists Zigbee/Thread dongles; `apps/zigbee2mqtt` handles them today | Dongle card with "assign to Zigbee2MQTT or Home Assistant"; one owner per dongle |
| `bluez`, `python3-bleak` | Bluetooth is off by default, pairing only on owner action (`bluetooth/main.conf`); direct-mode MeshCore over BLE (#865) | "Bluetooth" settings toggle plus BLE scan list with owner-approved pairing; show battery of sensors |
| `nut-*`, `upower` | `onemind-ups.service` + `onemind_ups.py`, `GET /v1/system/ups`, UPS monitor | UPS card in Health (battery %, runtime, "box will shut down at X"); add a field for a network (SNMP) UPS |
| `avahi`, `libnss-mdns`, `python3-zeroconf`, `mdns-scan` | `onemind.service` avahi record, `onemind-mdns-aliases.service`, device discovery on join | "Found on your network" list in Add machine/Devices |
| `esptool`, `micropython`, `avrdude`, `openocd`, `dfu-util` | Plugins screen (signed tool packs), Spaces kits | A "Flash a board" wizard: pick a plugged-in board, pick firmware, confirm (physical change means a human click) |
| `rtl-433`, `rtl-sdr` | `rtl-sdr` already in image; radios screen | "Weather and sensors on 433 MHz" feed listing decoded devices |
| Energy (`solarpowerlog`, `pymodbus`, `forecast-solar`) | Prometheus node exporter already in the image; Grafana app | Energy tab on Health: inverter power, battery, solar forecast, UPS runtime together |

Rules that apply: AI never actuates (switching a relay, flashing a board, opening a bus) without a human approval; every device card must say real vs. simulated; no outside account (so no cloud-linked helpers); robotics build work stays parked, so CAN/Modbus kits here are catalogue entries and readers, not robot control.

## (i) Five ordered next steps

1. **Add the nine base tools** in (b) to `os/rootfs/packages/debian-common.txt` (2.30 MB), rebuild, and boot-test `i2cdetect -l`, `gpiodetect`, `mosquitto_sub --help` on the x86 image and on the RPi 5 board. Cite Debian-native-first in the PR.
2. **Hardware buses card**: extend the node daemon heartbeat with I2C/GPIO/SPI/CAN buses (read-only), gateway route, and a Devices card with the same approve-to-grant flow radios have. Failing test first.
3. **Build the first signed tool pack, "Maker Bench" (12.95 MB)** through systemd-sysext and list it in Plugins; this proves the kit pipeline that all four kits use. Check the sysext signing path already marked "ALREADY NATIVE" in the Debian-native audit (item 79).
4. **Home Bridge offline pack**: put the `.deb` files for kit 2 in the offline pack, with a license record for each (fill the UNVERIFIED rows first). Wire `python3-zigpy` and `python3-bleak` behind a small bridge process, not inside the gateway.
5. **Decide with Zeus** (flag, do not reopen): whether OneMind ships its own Thread/Matter path (needs an OTBR source build; not in Debian) or leaves Matter to Home Assistant in its container for 1.x. Also try forky `bluez` and `mosquitto` in a lab build only if a trixie bug forces it.

Checked against the Debian 13 index: 61 packages checked, 8 corrected.
