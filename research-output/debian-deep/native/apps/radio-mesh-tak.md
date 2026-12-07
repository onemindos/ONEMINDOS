# Daily-use audit: OneRadio, Mesh and TAK

Scope: radio and mesh networking, nearby devices and the TAK bridge. Read from the repo checkout only, no code changed. Package facts come from the shared Debian 13 index; licences from Debian's own `debian/copyright` files. This is not legal advice.

## The answer

**Not yet. Score 3 / 10.**

The plumbing is careful and safe. The things a person would use every day are missing. Nothing receives a radio message, shows it on the map or lets you reply. TAK has a secure link to a TAK Server, but the TAK screen is hidden, and there is no TAK Server on the box to link to. The one thing that works end to end is the private VPN mesh that lets phones reach the box away from home.

1. **OneRadio lists tools, it does not run them.** Dire Wolf and friends are installed but masked, and no code reads them (`oneradio.py:44-46`).
2. **No LoRa chat.** A LoRa radio can be recognised and confirmed by an owner. Nothing talks to it, so there are no messages and no nodes on a map.
3. **TAK works only as a client of someone else's server.** TAK Server is a Market app that is blocked and has no real image. The TAK screen is hidden and never lists markers.

Plain words: **LoRa** is a long-range, low-power radio that sends small messages with no internet. **Meshtastic** and **MeshCore** are two open LoRa chat systems. **APRS** is amateur radio for sending positions and short messages. **TAK** (Team Awareness Kit) is the team map used by ATAK on Android, iTAK on iPhone and WinTAK on Windows. **CoT** (Cursor on Target) is the small XML message TAK uses. **Mesh** here means the box's private VPN (Headscale), not a radio mesh. **Headscale** is an open-source control server for the WireGuard VPN that Tailscale apps use.

## What it really does today (screen, SDK, route, effect)

| Feature | Status | Trace (file:line) |
|---|---|---|
| Radio tools list with installed versions | Works, real data | `pages/OneRadio.tsx:51-62` reads `GET /v1/oneradio`; `oneradio.py:119-146` reads the image package list |
| USB radio cards, owner confirms what a LoRa radio is | Works, but dead end | `pages/nodes/Radios.tsx:36-65`; `radios.py:123-170`; confirming opens and sends nothing |
| RTL-SDR dongle found by USB id | Works, found only | `oneradio.py:107-117`; `OneRadio.tsx:63-70` says "does not open or probe" |
| OneRadio kits (Debian Hamradio groups) | Listed, install not built | `oneradio.py:40-43`, `:144` `kit_install.available: false` |
| APRS and LoRa messages on the map | Stub, says so | `oneradio.py:44-46`, `:145`; `OneRadio.tsx:76-78` |
| Dire Wolf, hamlib, AX.25 | Installed, masked, no unit | `os/rootfs/packages/debian-common.txt:131-137`; no systemd unit or code uses them |
| MeshCore passive link check | Test tool only | `test/lora/link-check/link_check.py:1-14` sends 3 read-only commands, not part of the product |
| Box GPS position (gpsd, loopback) | Works | `os/rootfs/layers/onemind/usr/lib/systemd/system/onemind-gpsd.service:1-20` |
| Box VPN mesh on/off, devices list, add device (approval) | Works | `pages/MeshSettingsCard.tsx:25-57`; `pages/MeshDevicesCard.tsx`; `mesh.py:1-30` |
| Reach from anywhere (UPnP, domain, relay) | Works, with honest test | `reach.py:1-30`; `desktop/src-tauri/src/meshd.rs:1-30` and `mobile/src/mesh/mesh.ts:1-30` join the phone and Mac |
| Fabric screen | Hidden, a live NATS event viewer, not a radio mesh | `screens/fabric/screen.ts:12`; `pages/fabric/FabricScreen.tsx:61` TODO for counts and latency |
| Nearby Share | Works, but it is signed-in file offers over the gateway, not radio or Bluetooth discovery | `apps/nearby/NearbyScreen.tsx:19-72`; `routers/nearby.py:16` |
| TAK Server link (on/off, certificate, enroll, share list) | Works, owner approves | `routers/tak.py:184-248`; `apps/tak/TakLink.tsx:20-79`; `tak/bridge.py:1-30` |
| TAK markers coming in | Backend works, no screen | `routers/tak.py:250-255`; `Tak.tsx` never calls it, only a count shows (`TakLink.tsx:56`) |
| Send box position to TAK, people never sent | Works | `tak/bridge.py:57-58` (`PEOPLE_CLASSES`), `:8-12` |
| TAK chat, tasking | Counted and dropped on purpose | `tak/bridge.py:14-15`, `:362-368`; approval cards are phase P5 |
| TAK screen | Hidden from the menu | `screens/tak/screen.ts:7` `hidden: true` |
| TAK Server app (Market) | Blocked, placeholder image | `apps/tak-server/README.md`: tier `blocked`, image digest all zeros, 8 GiB RAM |
| LAN CoT multicast (ATAK on same Wi-Fi sees the box) | Library only, not wired | `internal/cot/doc.go:25-28`; used only by `onemind cot validate` (`cmd/onemind/cli/cot.go`) |
| Phone TAK map layer | Draws `tak` assets if any exist | `mobile/src/lib/mapLayers.ts:17-18` |
| CLI | Works for status, markers, bridge, radios, nearby, mesh | `cmd/onemind/cli/{radios,mesh,tak_bridge,nearby}.go` |

## What people expect (reference products)

- **Meshtastic and MeshCore apps:** a nodes list with signal and battery, group and direct chat, nodes on a map, a channel QR, delivery ticks. Missing here: all of it.
- **ATAK, iTAK and WinTAK with a TAK Server:** a team map, chat rooms, markers and routes, data packages that enrol a new phone in one tap. Missing here: the box as the server, chat, a marker list, a data package for a teammate.
- **Xastir, YAAC and APRSdroid (APRS), Fldigi, WSJT-X and Winlink Express (digital modes and radio email):** stations on a map, a message inbox, rig control, a log. Missing here: stations on the map, inbox, any window to run them.
- **Tailscale's admin page (the mesh):** each device with online status, path (direct or relay) and last seen. Missing here: only a device list, no path or last-seen.

## Gaps

Sizes: S under a day, M a few days, L a week or more. Package versions are Debian 13 (trixie) from the index.

| # | Gap | Why it matters daily | Size | Debian package or engine | Front-end work | Back-end work |
|---|---|---|---|---|---|---|
| 1 | APRS and packet messages never reach the map or an inbox | The whole "radio on the box" promise | M | `direwolf` 1.7 (in image, GPL-2+), `python3-aprslib` 0.7.2 (main) to decode packets, `python3-serial` 3.5 | OneRadio "Messages" card, map layer | Unit that starts Dire Wolf only on owner request, reader of its KISS port, publish positions and messages, store inbox |
| 2 | No LoRa chat or nodes (Meshtastic) | Off-grid texting is the use case people buy LoRa for | L | `python3-meshtastic` 2.6.0 (main; source licence GPL-3.0-only, run as a separate process) | Nodes list, chat, send box (approval to transmit) | Serial or TCP bridge on the confirmed radio, message store, map positions |
| 3 | No MeshCore chat | The radio the confirm card is built for | L | **Not in Debian 13.** `python3-meshcore` 2.3.19 and `meshcore-cli` 1.5.7 are forky only. Protocol is MIT (per `link_check.py:6-7`) | Same as 2 | Own small Python client written from the protocol, as the link check does |
| 4 | Kits cannot be installed | Every window program (Fldigi, WSJT-X, Gqrx) is a kit, so none can be used | L | `systemd` sysext (already in image); the kit packages come from Debian Hamradio tasks | Install button and progress | Build and sign one sysext per kit; waits on the key ceremony (`oneradio.py:40-43`) |
| 5 | TAK has no screen of its own | TAK link works but is hidden and shows only a number | M | none (own `tak/cot.py`) | Un-hide; markers table, last seen, "Open on map", share list picker | None needed; add a marker-per-team filter |
| 6 | TAK Server is not available on the box | Teams need a server for chat and routes | L | **Not in Debian 13** (`tak-server`, `opentakserver` absent). Upstream TAK Server is GPL-3.0, Java, 8 GiB | Install card exists | Build and pin the image; today the digest is zeros; or make the native bridge the server for small teams |
| 7 | No "add a teammate's phone" data package | Zeus's TAK demo needed hand-made packages | M | none (zip of config + box CA) | "Make a package" button, QR or file | Endpoint building the iTAK/ATAK package from the box CA and enrol info |
| 8 | ATAK on the same Wi-Fi cannot see the box | The simplest TAK test: no server | M | `avahi-daemon` (in image) for discovery only | Toggle with plain explanation | `internal/cotbridge` service in onemindd (P1 in `TAK-NATIVE-COT-BRIDGE.md` §12) |
| 9 | TAK chat and tasking are dropped | Chat is half of why teams use TAK | M | none | Chat view, approval cards for tasking | Phase P5: tasking becomes an approval; chat stored and sent |
| 10 | Radio control has no screen | Set frequency, read signal, push to talk | M | `libhamlib-utils` 4.6.2 (`rigctld`; LGPL-2.1+/GPL-2+), `python3-hamlib` 4.6.2, `flrig` 2.0.05 | Rig card (frequency, mode, S-meter) | Owner-started `rigctld` unit, loopback only, key-down only with a human tap |
| 11 | RTL-SDR only found, not used | Cheap, useful sensor feeds | M | `rtl-433` 25.02 (weather and 433 MHz sensors), `readsb` 3.14 (aircraft), `mosquitto` 2.0.21 (broker; EPL-2.0 or EDL-1.0) | "Listening" card, sensors as devices, aircraft on map | Receive-only units, publish to the event bus |
| 12 | Radio events never reach Needs you or notifications | Nobody watches a screen | S | none | Toggle per source | Publish `radio.*` alerts to the existing alert route |
| 13 | VPN mesh shows devices but not path or last seen | "Is my phone reaching the box?" | S | none (Headscale API already read in `mesh.py`) | Add status columns | Return path and last seen in `/v1/mesh/devices` |
| 14 | No mesh that works with no internet and no router | The doomsday case | L | `batctl` 2025.0 (GPL-2, MIT, ISC), `babeld` 1.13.1 (MIT), `yggdrasil` 0.5.12 (LGPL-3) | Research first | Pick one; prototype on two Wi-Fi boxes; `iw` 6.9 and `hostapd` 2.10 are in main |
| 15 | Nearby Share is not nearby | "Nearby" suggests Bluetooth or Wi-Fi proximity | M | `bluez` 5.82, `avahi-daemon` | Show who is physically near | Discovery announce on the LAN; keep the existing offer and accept flow |
| 16 | Fabric screen is a developer view | Users cannot read it | S | none | Rename "Live events", add the counts the TODO names | Gateway reports counts and latency |
| 17 | Radio kits miss a working log | Hams must log contacts | S | `cqrlog` 2.5.2 | Kit tile | None beyond gap 4 |

## Licence and safety flags

- **AGPL:** none found in the packages above. (`pat` 0.16.0, Winlink email, is Expat per its `debian/copyright`.)
- **GPL-3.0:** `python3-meshtastic` (source "meshtastic" 2.6.0-1: GPL-3.0-only) and upstream TAK Server. Keep both as separate programs the core talks to, never linked into the Apache-2.0 core.
- **BSD-4-clause files** (with the advertising clause) sit inside `direwolf`, next to its GPL-2+ code. It ships as a program, so this is fine, but note it in the licence list.
- **Permissive:** `gpsd` BSD-2-clause, `aprx` BSD-3-Clause, `babeld` MIT, `batctl` GPL-2 with MIT and ISC parts, `yggdrasil` LGPL-3 and MIT, `mosquitto` EPL-2.0 or EDL-1.0, `hamlib` LGPL-2.1+ and GPL-2+.
- **Patent-encumbered voice:** the `digital-voice` kit lists `dsdcc` and Debian has `libserialdv1` (AMBE hardware). AMBE codecs are patented in some places; UNVERIFIED which of the kit's packages are affected. Keep that kit off the default image.
- **Law:** sending on amateur bands needs a licence, and LoRa has regional power and duty-cycle limits. Receive-only is safe everywhere we looked; transmitting is always a human tap, never AI (founder rule).

## The 5 most valuable fixes, in order

### 1. TAK screen: show the team (gap 5, size M)

- **Goal:** the owner sees who is on the TAK map, when they last reported, and can jump to the map.
- **Files:** `dashboard/src/screens/tak/screen.ts` (drop `hidden`), `dashboard/src/apps/tak/Tak.tsx`, new `dashboard/src/apps/tak/TakMarkers.tsx`, `TakMarkers.test.tsx`.
- **Done when:** the TAK entry is in the menu; the page lists callsign, type, position, age and group from `GET /v1/tak/markers` (a plain empty state when the link is off); a stale marker disappears; no demo data.
- **Test:** vitest with a mocked gateway for empty, three markers and a 403; `make lint` and `npm test` in `dashboard/`.

### 2. "Add a teammate" TAK data package (gap 7, size M)

- **Goal:** one button makes the file or QR an ATAK or iTAK phone needs to join this box.
- **Files:** `core/onemind_core/routers/tak.py` (new `POST /v1/tak/packages`, owner only, approval for the box CA export), `core/onemind_core/tak/enroll.py`, `cmd/onemind/cli/tak_bridge.go` (`onemind tak package`), `TakLink.tsx`, `core/tests/test_tak_bridge.py`.
- **Done when:** the zip holds the connection preference file and the box CA only (no private key, no secrets in the ledger); it is made once per request; a child or teen account is refused.
- **Test:** pytest unzips the package and checks the contents; a leak test greps for `PRIVATE KEY`; `make -C sdk check-stale` after the spec change.

### 3. Dire Wolf reader: APRS positions and messages to OneMap (gap 1, size M)

- **Goal:** with a soundcard or TNC attached, heard APRS stations appear on the map and in an inbox; nothing transmits.
- **Files:** new `core/onemind_core/aprs.py` (KISS reader, `python3-aprslib`), `core/onemind_core/oneradio.py` (replace `MESSAGES_REASON` with real state), a `onemind-direwolf.service` unit in `os/rootfs/layers/onemind/usr/lib/systemd/system/` started only on owner request, `pages/OneRadio.tsx` Messages card, `core/tests/test_aprs.py`.
- **Done when:** a recorded KISS capture in `core/tests/fixtures/` decodes to positions on `onemind.asset.aprs.*`; the card shows stations with age; the unit has no transmit path; first-boot check F60/F61 still pass.
- **Test:** pytest on the capture, including a hostile packet that must be dropped and counted.

### 4. Alerts and receive-only sensors: `rtl_433` first (gaps 11 and 12, size M)

- **Goal:** a plugged RTL-SDR becomes a real feed of 433 MHz sensors on Home and Needs you, as the first radio feature a non-ham uses.
- **Files:** `core/onemind_core/oneradio.py` (receive state), new `onemind-rtl433.service` (owner starts it, `rtl-433` 25.02, JSON to loopback), `core/onemind_core/rtl433.py`, `OneRadio.tsx` "Listening" card, tests; add `rtl-433` to the image only as the `listening` kit if base size forbids.
- **Done when:** a recorded JSON line becomes a device with last seen; an unknown sensor needs an owner "adopt" tap; the receiver is never used for transmit.
- **Test:** pytest with recorded `rtl_433` lines; vitest for the card.

### 5. LoRa chat for Meshtastic over USB (gap 2, size L)

- **Goal:** a confirmed LoRa radio shows nodes and a group chat; sending needs a human tap.
- **Files:** new `core/onemind_core/lora/meshtastic.py` (separate process wrapper over `python3-meshtastic`), `routers/oneradio.py` routes, `pages/OneRadio.tsx` or a new `pages/LoraChat.tsx`, `core/onemind_core/radios.py` (a second confirm profile beside `meshcore-companion-usb`), tests.
- **Done when:** nodes with signal, last heard and position show; a message sends only after the person taps send; a received message never triggers an action; MeshCore is left for a follow-up.
- **Test:** pytest against a fake serial device that speaks recorded frames; vitest for the chat; an AI-may-not-send test.

Not in the top five but next: LAN CoT multicast (gap 8), then the TAK Server image (gap 6).

## Open questions for the founder

1. **Which LoRa system first, Meshtastic or MeshCore?** Debian 13 ships only Meshtastic; MeshCore is not in Debian 13. The confirm card is built for MeshCore.
2. **Is a TAK Server on every box a goal, or is the native bridge enough for small teams?** The Java server needs 8 GiB and has no Debian package.
3. **Is the no-internet mesh (gap 14) part of 1.0?** It needs research before Codex agents can build it.
4. **Do we want transmit at all in the first release?** Receive-only avoids licence and regulatory work and keeps the "AI never actuates" rule trivial.
5. **Should "Nearby Share" be renamed or made truly nearby?** Today it is a household file hand-off.
