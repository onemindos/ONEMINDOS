# Medical, emergency and science: what Debian 13 gives OneMind

Area study for the native-packages research. Scope: Debian Med highlights for a household or field team, emergency and disaster tools, amateur science and astronomy, electronics design and logic analyzers, 3D printing and CAD, farm and greenhouse helpers.
Method: every name, version, section and size comes from the shared Debian index (trixie unless marked; `q.py`). Sizes are **installed size of the listed packages only, not their dependencies** (Qt, Python and Boost pulls add more; the closure was not measured, UNVERIFIED). Licences come from each source package's `debian/copyright` on sources.debian.org (fetched 2026-12-07); where I could not fetch one it says UNVERIFIED. This is not legal advice; a lawyer must re-read licences before anything ships.
Terms: **blend** = a Debian team's curated set of packages for one field (Debian Med, Debian Science, Debian Astro). **Metapackage** = an empty package whose only job is to pull in others. **sysext** = systemd-sysext, a signed overlay that lays extra programs over the read-only OS without touching the base image.

## (a) Answer first

1. Debian 13 already packages the whole bench: electronics (KiCad 9, ngspice, sigrok/PulseView), CAD and printing (FreeCAD 1.0, OpenSCAD, PrusaSlicer, CuraEngine), sky tools (Stellarium, KStars, Siril, SatDump) and a real medical stack (Orthanc, DCMTK, OSCAR, GNUmed). All of it is in `main`, so all of it is free software by Debian's rules.
2. Debian has **no first-aid or emergency-management program** and no household health records app. The useful offline first-aid material is *content* (WikiMed, MDWiki, a Water Treatment library), which OneMind already serves through Kiwix packs (`core/onemind_core/content/packs.py`, ids `medical` and `survival`).
3. Almost none of this is in our image today. Of about 70 packages checked, our x86_64 image carries only `gpsd`, `rtl-sdr`, `smartmontools`, `lm-sensors` and the radio tools. That is correct for a base: the right shape is a tiny wiring layer in the base and big tools as kits.
4. Big tools are large (KiCad 160 MB, PrusaSlicer 159 MB, Stellarium data 370 MB, KiCad 3D models 4.8 GB), so they belong in a **signed tool pack or offline pack**, never in the A/B slots.
5. Licence traps: PrusaSlicer and CuraEngine are **AGPL-3**; the Debian `cura` front end is LGPL-3+. Debian Med also contains `non-free` leftovers. Nothing here is a certified medical device, and OneMind must never present it as one.

## (b) Add to the base image (small, universally useful)

Total for this table: **4.03 MB** installed (`q.py size`), so about 8 MB across both slots. All `main`. These give a box the wiring layer for sensors, serial gear and PLC-style devices; none runs by itself.

| Package | Version | Component | Size MB | Licence | What it gives a OneMind box |
|---|---|---|---|---|---|
| i2c-tools | 4.4-2 | main | 0.31 | GPL-2+ / LGPL-2.1+ | scan and read I2C sensors (soil, temperature, air quality) on Pi, Jetson, Dell GPIO headers |
| gpiod | 2.2.1-2+deb13u1 | main | 0.21 | GPL-2+ / LGPL-2.1+ | the modern Linux GPIO tool (replaces the old sysfs way); relays, floats, door switches |
| python3-libgpiod | 2.2.1-2+deb13u1 | main | 0.15 | LGPL-2.1+ (library) | same, from the gateway's Python |
| python3-serial | 3.5-2 | main | 0.45 | Python Software Foundation licence (permissive, BSD-like; from `debian/copyright`, not BSD-3) | talk to USB-serial instruments and meters |
| python3-smbus | 4.4-2 | main | 0.05 | GPL-2+ / LGPL-2.1+ (source package i2c-tools) | I2C from Python |
| picocom | 3.1-4 | main | 0.11 | GPL-2+ | a plain serial terminal for field repair and console cables |
| python3-pymodbus | 3.8.6-2 | main | 0.54 | BSD-3-Clause / MIT | Modbus: pumps, inverters, greenhouse controllers; pairs with our `modbus-adapter` app |
| mbpoll | 1.5.2-1 | main | 0.08 | GPL-3+ | command-line Modbus check, handy for proving a wire works |
| digitemp | 3.7.2-2 | main | 0.24 | GPL-2+ | read 1-Wire temperature probes (freezer, greenhouse, water tank) |
| hunspell-en-med | 0.0.20140410-6 | main | 1.90 | GPL-3+ | medical words for spell check and for Legacy's offline answers |

Already in our image (direct): `gpsd`, `rtl-sdr`, `smartmontools`, `lm-sensors`, `usbutils`, `bluez`, `nut-client`, `nut-server`, `libhamlib-utils`, `direwolf`, `sqlite3`.

## (c) Kits

A kit is a named set of packages the owner can add. Sizes are `q.py size` totals, direct packages only. Delivery words: base image, signed tool pack (sysext), offline pack (data on `/data`), app container (Market).

| Kit | Packages | Size MB | Licences | Delivery |
|---|---|---|---|---|
| **K1 Electronics Bench** (design, test, flash) | kicad 9.0.2+dfsg-1, kicad-symbols, kicad-footprints, kicad-templates, ngspice 44.2+ds-1, gerbv 2.10.0-1+b1, gtkwave 3.3.121-1, sigrok-cli 0.7.2-1+b2, pulseview 0.4.2-3+b4, libsigrok4t64, libsigrokdecode4, sigrok-firmware-fx2lafw 0.1.7-3, avrdude 7.1+dfsg-3+b2, openocd 0.12.0-3+b2, esptool 4.7.0+dfsg-0.1, micropython-mpremote 1.24.1, python3-pyvisa 1.14.1, lxi-tools 2.8 | 593.41 | GPL-2+/3+ (KiCad code, sigrok, OpenOCD, avrdude, gerbv); BSD-3-clause (ngspice); CC-BY-SA-4.0 with a stated exception (KiCad symbol and footprint libraries; exception text is in their `debian/copyright`) | **Signed tool pack.** Optional **offline pack**: `kicad-packages3d` 9.0.2-1 = 4789 MB of 3D part models (skip unless the owner wants rendered boards) |
| **K2 Make and Print** (CAD, slicing, CNC prep) | openscad 2021.01-8, openscad-mcad, freecad 1.0.0 (metapackage) + freecad-common + freecad-python3, prusa-slicer 2.9.2+dfsg-1, cura-engine 1:5.0.0-5, meshlab 2022.02+dfsg1-1, admesh 0.98.5, python3-opencamlib | 336.90 | LGPL-2+ and LGPL-2.1+ (FreeCAD); GPL-2+ with CGAL exception (OpenSCAD); **AGPL-3 (PrusaSlicer, CuraEngine)**; GPL-2+/MPL-2.0 (MeshLab) | **Signed tool pack.** Optional heavy add: `linuxcnc-uspace` 2.9.4 (86.59 MB, real-time machine control; see robotics file, parked) |
| **K3 Sky and Weather** (astronomy, satellites, field science) | stellarium 24.3-1 + stellarium-data (370 MB), kstars + kstars-data (123 MB), gpredict 2.3, astrometry.net 0.97, siril 1.2.6-1+b1, satdump 1.2.2, python3-skyfield 1.53, python3-astropy 7.0.1, indi-bin 1.9.9, gnome-weather 48.0 | 610.01 | GPL-2+ (Stellarium, KStars, INDI, gpredict upstream); GPL-3+ (Siril, SatDump, astrometry.net parts); MIT/Expat parts; BSD-3 (KStars parts) | **Signed tool pack** (apps) + **offline pack** (star catalogs: `astrometry-data-tycho2-*` are in `main`, 35 to 134 MB each; the 2MASS index files are `contrib` and up to 13.5 GB, do not ship) |
| **K4 Care Desk** (household health, small clinic) | oscar 1.5.3-2, edfbrowser 2.12, sigviewer 0.6.4, orthanc 1.12.7+dfsg-4, dcmtk 3.6.9 + dcmtk-data, python3-pydicom 2.4.3, hunspell-en-med, cronometer 0.9.9, nutsqlite 2.0.6, workrave 1.10.53 | 49.95 | GPL-3 (OSCAR); GPL-3+ (Orthanc, SigViewer, hunspell-en-med); OFFIS e.V. licence (DCMTK's own permissive text; also Apache-2.0 and BSD-3 parts); mixed GPL/LGPL/ISC (EDFbrowser); CPL-1.0 + LGPL parts (Cronometer) | **Signed tool pack** for desktop viewers; **app container** for Orthanc (a DICOM server that listens on a network port, so it should sit behind the gateway). Optional clinic add: `gnumed-client` 1.8.21 + `gnumed-server` 22.31-1 (49.6 MB, needs PostgreSQL; client GPL-2+ with some GPL-3+ files, server GPL-2+) |

Offline content that goes with K4 and the emergency story (not Debian packages, already built in OneMind): Kiwix packs `medical` (WikiMed 1.9 GB, MDWiki 2.3 GB, Medical Library 70 MB) and `survival` (Post Disaster Resource Library 645 MB, Water Treatment Library 21 MB). Sizes are the founder-side comments in `packs.py` dated 2026-11-19 and were not re-checked.

Debian Med, which blends all of this, is a set of metapackages in trixie: `med-bio` 3.9.0 (hundreds of genome tools, research use), `med-imaging`, `med-practice`, `med-tools`, `med-physics`, `med-epi`, `med-pharmacy`. Do **not** install the metapackages: `med-bio` alone pulls hundreds of research packages. Pick single packages as above.

## (d) Coming in Debian 14 ("forky") or backports

| Package | trixie | trixie-backports | forky | Why it matters |
|---|---|---|---|---|
| kicad | 9.0.2+dfsg-1 | **9.0.8+dfsg-1~bpo13+1** | 10.0.8+dfsg-1 | backports gives a safe bug-fix jump within 9.x; 10 is a major release |
| ngspice | 44.2+ds-1 | **47+ds-1~bpo13+1** | 47+ds-1 | newer simulator, available now |
| freecad | 1.0.0+dfsg-8+deb13u3 | none | 1.1.3+dfsg-3 | 1.1 is a notable CAD upgrade; wait or rebuild |
| prusa-slicer | 2.9.2+dfsg-1 | none | 2.9.6+dfsg-2+b1 | slicer fixes for newer printers |
| stellarium | 24.3-1 | none | 26.3-1 | two years newer sky data and ui |
| siril | 1.2.6-1 | none | 1.4.2-1+b2 | big astro-photo release |
| oscar | 1.5.3-2 | none | 2.1.1+ds-1 | newer CPAP device support; matters if a household uses it |
| orthanc | 1.12.7+dfsg-4 | none | 1.13.1+dfsg-2 | DICOM server update |
| gnumed-client | 1.8.21+dfsg-1 | none | 1.8.25+dfsg-1 | patch releases |
| gpredict | 2.3-115-g0f3beb6-4 | none | 2.6-1 | satellite tracking, a stable 2.6 |
| dcmtk | 3.6.9-5+deb13u3 | none | 3.7.0+really3.7.0-7 | |
| blender | 4.3.2+dfsg-2 | none | 5.2.3+dfsg-1+b1 | |
| **openscad** | 2021.01-8 | none | **not in the forky index** (only `openscad-mcad`) | forky does not carry it, but sid still has 2021.01-14 (sources.debian.org), so it may only be held back; reason UNVERIFIED. Plan for it possibly missing from 14 |

Rule from our own stance: take backports only for a named reason, one package at a time, and never inside the signed base image without a test run.

## (e) Not in Debian 13 (things people expect)

Checked against trixie, trixie-backports and forky; all returned "not found".

| People expect | Debian status | Our path |
|---|---|---|
| OctoPrint, Klipper, Moonraker (print-farm control) | none | **Container** (Market app) later; both are AGPL-3 or GPL-3, check at packaging time (UNVERIFIED). Physical action, so human approval per D-027 |
| OrcaSlicer, SuperSlicer, `slic3r`, Printrun/Pronterface | none | PrusaSlicer is the Debian slicer; OrcaSlicer via **Flatpak** (licence UNVERIFIED) |
| CadQuery, PlatformIO | none | **Python wheel / container**; PlatformIO is Apache-2.0 (UNVERIFIED) |
| GNU Health, OpenMRS, OpenEMR-class records | `gnuhealth*`, `openmrs`, `fhir` not found; `gnumed-*` is there | GNUmed (K4) is the only packaged clinic record. Anything else is a **container**, subject to D-023: nothing that sends health data off the box |
| Phone and wearable sync (Fitbit etc.) | `galileo` and `python3-fitbit` exist but talk to a vendor cloud | **Do not package** (breaks sovereign rule) |
| WeeWX weather station, Telegraf, Grafana, Home Assistant, Node-RED, Zigbee2MQTT | none in Debian | already Market apps in `apps/` (grafana, home-assistant, node-red, zigbee2mqtt, esphome, mosquitto) |
| Sahana / Ushahidi (disaster response suites) | none | no native path; a **container** only if a field team asks (UNVERIFIED licences) |
| Seismology (ObsPy, SeisComP), radiation/geiger loggers, XTide tide tables | none | ObsPy via **Python wheel**; geiger/tide data via sensors plus our own small reader |
| `noaa-apt` (weather-satellite decode) | none | `satdump` 1.2.2 is in `main` and does the same job |
| Celestia, PHD2 (autoguiding) | none | **Flatpak** or skip; Stellarium and KStars cover the use |
| ZWO camera drivers | `indi-asi` is `contrib` (needs a vendor blob, UNVERIFIED) | keep out of free kits; offer as an opt-in |
| Offline Wikipedia content | content is not a package | Kiwix packs (built) |

## (f) Name traps

| Looks like | Actually | Careful |
|---|---|---|
| `prusa-slicer` (section `perl`) | the PrusaSlicer 3D print slicer; source package is `slic3r-prusa` | the section label is misleading; there is no plain `slic3r` package |
| `freecad` | 0.11 MB metapackage | real files are `freecad-common` (131 MB) and `freecad-python3`; count them together |
| `sigrok` | 0.01 MB metapackage | the tools are `sigrok-cli` and `pulseview` |
| `cura` vs `cura-engine` | front end is LGPL-3+, engine is **AGPL-3+** | different licences in one product |
| `oscar` | Open Source CPAP Analysis Reporter | nothing to do with other "Oscar" tools |
| `orthanc` | a DICOM image server (scan storage) | not an electronic health record |
| `gnumed-client` / `gnumed-server` | a clinic's patient record system | the server needs PostgreSQL; it is for a practitioner, not a household notebook |
| `kstars` vs `kstars-data` | 18 MB app vs 123 MB catalogs | the app alone is nearly empty |
| `metar` | downloads aviation weather from the internet | not offline, skip |
| `galileo`, `python3-fitbit` | Fitbit cloud sync | breaks "no outside account" |
| `weather`-named apps (`gnome-weather`, `kweather`, `meteo-qt`) | fetch forecasts online | useless offline; our `weather` built-in is the one to wire |
| In our repo: built-in **Health** vs **Wellness** | Health = readings from the box's *nodes* (`builtin_apps/health`); Wellness = a person's sleep, steps, heart rate (`builtin_apps/wellness`) | same word, different meaning; the front end should say "Box health" and "Personal health" |

## (g) Licence flags

| Flag | Where | What to do |
|---|---|---|
| **AGPL-3** | PrusaSlicer (`slic3r-prusa`), CuraEngine (`cura-engine` source lists AGPL-3+) | Running these on a person's own box is fine. Offering them as a **network service to others**, or bundling in a product we ship, brings source-offer duties. Keep them in a separate sysext and keep the source offer; never link them into the gateway |
| GPL server on a network | Orthanc (GPL-3+), GNUmed server (GPL-2+) | fine as separate programs behind the gateway; do not copy their code into Apache-2.0 OneMind code |
| LGPL-2+ / 2.1+ | FreeCAD | fine as a separate tool; modifications to FreeCAD itself must be shared |
| GPL-2+ with CGAL exception | OpenSCAD | fine as a tool; generated models are the user's own |
| CC-BY-SA-4.0 data | KiCad symbols/footprints (CC-BY-SA-4.0-with-exception per `debian/copyright`; 3D models UNVERIFIED) | credit must travel with any redistributed library pack |
| OFFIS e.V. licence | DCMTK | permissive but has its own notice text; keep it with the pack |
| `non-free` / `contrib` | `mssstest` (non-free), `picon-weather` (non-free), `astromenace-data-src` (non-free), `indi-asi` and the 2MASS astrometry data (contrib) | not in any kit; the licence-watch process in `os/update/licence-watch.txt` should list them as "never auto-include" |
| Medical-device law | every health tool above | none is a certified device (CE/FDA). OneMind must label them "information only, not for diagnosis" and the AI must never act on a reading without a person. This is a product-law point, not a licence |
| Patents | none of these packages carries a patent-encumbered codec in my sweep | `satdump`, `gnuradio` and `kstars` pull media libraries; UNVERIFIED |

## (h) How it plugs into OneMind

| Piece | Existing OneMind hook | What the front end would need |
|---|---|---|
| Base wiring (gpiod, i2c, pymodbus, digitemp) | `modbus-adapter`, `esphome`, `home-assistant`, `mosquitto` apps; the gateway's device and node model; `Health` built-in for nodes | a **Sensors** screen: "found on this box", last reading, rename, alert threshold; one "Test this wire" button that runs the read-only probe |
| K1 Electronics Bench | E3 host sysext (`internal/hostext/`, OneMind-only per BD-15); desktop labwc shell | a **Tools** shelf in Spaces showing installed packs with size, licence and a Remove button; USB logic analyzer shows up as a device card |
| K2 Make and Print | printers are *physical actuation*: D-027 says a person or a certified safety control approves | a **Print** screen with "Start print" going through the approval card, never AI-started; file hand-off from Files |
| K3 Sky and Weather | `weather` built-in (event `onemind.event.weather.forecast_updated`), `onemap`, `gpsd` (already ours) for location and time | "Tonight" card (Moon, planets, satellite passes) computed offline with `python3-skyfield` and `gpredict` data; works with the box's own GPS time |
| K4 Care Desk | `wellness` built-in app (`WellnessDay`: sleep, steps, heart rate); Kiwix packs `medical` and `survival`; Library Chat; D-023 | a **Care** space: Wellness days, a "When help is far" page that opens the medical and survival Kiwix books, and a household emergency card (blood type, allergies, contacts) kept in the encrypted vault |
| Emergency story | box export/recovery kit, TAK and mesh/radio (other files), `gpsd`, `smartmontools` | one **Emergency** screen: kit checklist, offline library status, radio/mesh status, battery/UPS from `nut`, and a printable card |
| AI (Legacy) | read-only data grants (`ai_policy.py`); never actuates | AI may *read* Wellness and the library to answer; any "turn on the pump / start the print" goes to an approval, and health data stays on the box |

## (i) Next steps (ordered)

1. **Decide the sysext tool-pack contract** (founder question already raised in the architecture notes): where do K1 to K4 live, how are they signed, and is a third party allowed to ship one. Nothing below ships until this is answered.
2. **Add the 4.03 MB base wiring set** (table b) to `os/rootfs/packages/debian-common.txt` in one PR with a boot test that `gpiodetect` and `i2cdetect -l` run on the QEMU image; Debian-native wins over writing our own GPIO code.
3. **Build K4 Care Desk first** (49.95 MB, smallest, most useful): OSCAR and EDFbrowser as the first signed pack, plus a Wellness-to-Care front-end page that links the existing Kiwix `medical` and `survival` packs. Add the "not for diagnosis" label and keep health data on the box (D-023).
4. **Build K1 Electronics Bench** next (KiCad from trixie-backports 9.0.8, ngspice 47 from backports, sigrok from trixie), with the 4.8 GB 3D models as a separate optional offline pack.
5. **Hold K2 and K3** until the AGPL source-offer process is written (K2) and the Tonight card is designed (K3). For K2, ship the slicers only after a licence review; for robotics, `linuxcnc-uspace` stays catalogued but unbuilt (parked since 2026-11-14).

Checked against the Debian 13 index: 98 packages checked, 17 corrected.
