<!-- SPDX-License-Identifier: Apache-2.0 -->
# Roadmap after the sprint (founder, 2026-12-05)

The order is fixed by the founder: **first the alpha list, then the standing tasks, then everything else.** How work is tested and released: [PIPELINE.md](PIPELINE.md).

## 1. Alpha (now)
| # | Item | Who |
|---|---|---|
| 1 | Power-cut image-store repair always works (F39, about 1 run in 5 fails today) | AI |
| 2 | App-install approvals no longer refused as "plan changed" when placement data moves (F-42) | AI |
| 3 | Build the alpha image, install it on an R530 lab VM, live tests with the S24 and the Mac desktop app | AI + founder |
| 4 | One live desktop-app join over the mesh | AI + founder |
| 5 | Key ceremony on three YubiKeys | founder |
| 6 | First signed release, install on the Dell, prove update and rollback there | AI + founder |
| 7 | The 7-day live week on the Dell | founder |

Before anyone else uses it:
- Remembered approval rules pin every parameter unless the owner opens one (G-8).
- Phone approver key attestation, so the phone can "approve and remember" with fingerprint or face (#1697; D-028 unchanged).
- Desktop mesh helper signed and notarized (needs the founder's Apple and Windows signing secrets).
- Copyparty app rescan; Safari/iPhone Home screen stall (WK-1); test flakes NS1, F15, F08.
- Pipeline tooling: daily-task suite on the lab ring, version check between clients and box, "Report a problem".

## 2. Standing tasks (after the alpha)
- **Port onto main:** permissions engine and its Settings screens (#1200–#1205, #1271–#1276); fabric signed jobs and the stop/revoke snapshot (#1165, #1210, then #1222); recovery kit leftovers (#1193, #1319); config export and sovereign copies (#1324, #1328, #1330); Sync (#1299, D-033); TAK bridge (D-032).
- **Screens for built features:** 61 gateway features with no screen or command; 48 client-only API operations (#1661); signed catalogue and app registry screens.
- **Not built yet:** Map twin, scenes, base map and placing the box on the map; Market kits and one-step image installs; Files copy count; plugin rollback; offline address lookup; passkeys on the Dell's screen; box code while kiosk is on; Talk to Legacy view (#1558, keep both Ask screens); Model Manager (#371, issue #240); Phone Hands; arm64 Mac VM (founder's go).
- **Performance and clean-up:** dashboard reads per page load (55–70); six API contract findings; Tailscale fallback when Headscale is unreachable (#1648); Work audit events and quick-add follow-ups.
- **Placeholders #1009–#1060:** planned future work, never closed.

## 3. Later (founder picks the time)
- **Before beta: desktop app signing.** Apple Developer ID (Apple Developer Program, $99 a year; 5 GitHub secrets the founder sets) and Windows signing (Azure Trusted Signing, about $10 a month, needs a small build change; or a classic certificate on a hardware token). Without them the alpha app runs on the founder's own Mac after one right-click, Open.
- **Radio kit (ham radio).** Debian 13 already packages the tools (DebConf25 talk "Ham Radio in Debian"): WSJT-X, JS8Call and fldigi (digital text modes), direwolf (APRS positions onto OneMap and TAK), hamlib `rigctl` (transceiver control), GNU Radio and SDR receivers, gpredict (satellites), logging and Morse training. Ships as Market apps (most are GPL, so separate apps, never linked into OneMind code). D-024's guard rails apply: transmit only on the owner's tap, agents only draft, OneMind never writes RF settings. Receiving needs no licence; transmitting needs the owner's amateur licence.
  - **Box-to-box messages over ham radio** (founder, 2026-12-05): a radio link between OneMind boxes for when internet and cell are down. Software modems Debian packages (direwolf packet/APRS, JS8Call, Winlink-style modes) carry short texts, positions, "box alive" status and emergency alerts; never files, photos or video (about 300 to 9,600 bit/s). VHF reaches tens of km, HF hundreds to thousands, with no towers. Amateur rules shape it: **no encryption** (messages are signed so a box knows the sender, never hidden; private data and keys never go over it; signature rules per country UNVERIFIED), the licensed owner stays in control and every transmission carries the callsign. Built as one more swappable link in the fabric (D-044 mesh engine direction), next to LoRa (MeshCore, D-024) and the internet mesh.
- **PC kit (KDE Plasma), optional.** For owners who also want the box as a full computer (browser, office, games). Installed on top of the OneMind desktop (labwc and the Spaces shell), never instead of it. Screenless images stay headless.
- **Air-gapped updates** (signed release on a USB stick, verified and approved at the box). See PIPELINE.md.
- **XR** (decision entry first; open formats, WebXR, OpenXR).
- **Other boards:** Pi 5, Jetson, cloud images, each with its own bug pass.

## Founder calls recorded 2026-12-05
- Debian 13 stays the base (re-checked against Ubuntu on 2026-12-05: sovereignty, no snaps, no account for long-term fixes; the gaps are newest hardware, met with the backports kernel, and NVIDIA/AI tooling, met by L4T on Jetson and the Ubuntu CI hedge).
- The desktop stays labwc with the Spaces shell; headless for screenless images; KDE Plasma only as an optional kit.
- Key ceremony: plan A (offline laptop and the guided script, #1715); tuf-on-ci scouted and not used (it counts one signer per GitHub account and keeps online keys in cloud vaults).
- The DigitalOcean Kubernetes cluster is gone; nothing to migrate.
- Gateway idle memory budget: raise it (already 150 MiB since 2026-12-03, `test/perf/budget.json`); no lazy-loading project.
- No total feature freeze: fixes first, features when the founder picks them.
