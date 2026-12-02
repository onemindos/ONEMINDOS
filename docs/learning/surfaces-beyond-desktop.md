<!-- SPDX-License-Identifier: Apache-2.0 -->
# Every place OneMind runs, beyond the desktop

Saved from the founder table of 2026-12-02 so the deployment surfaces beyond the desktop stay in the repo. Keep it current. The Watch and Car rows were "Later"; the founder asked to pave the road now (placeholders and the API), so the full apps can follow without rework (Lane M owns that groundwork).

| Surface | What it gives | Status / when |
|---|---|---|
| Hub (web dashboard on the box) | The full OS: Spaces, apps, Stop, Legacy | Built (lanes merge #1458) |
| Phone app (Android + iPhone, one Expo code base) | Twin of the hub: OneMind disc, Spaces, Map, Apps, Inbox, offline copies, mesh client | Building (twin + experience waves, G10 mesh) |
| Desktop app (Mac, Windows, Linux — one Tauri app) | Cockpit: menu-bar disc, ⌃Space / Ctrl+Space OneMind bar, hub window, Files in Finder/Explorer | Building (H + experience waves) |
| Tablets and foldables (S24 Ultra, Fold, iPad) | Same phone app with the hub's two-pane layout | Building (experience wave E7) |
| Trial box VM images (UTM, OVA, Hyper-V, qcow2) | Try the real OS in minutes | Lane L (started) |
| CLI and OneMind terminal shell | Power users, SSH, scripts, slash commands | Built (K1–K4) |
| Watch (Wear OS, Apple Watch) | Needs you, Stop (hold), push-to-talk on the wrist | Groundwork now (placeholders + API), full app later |
| Car (Android Auto, CarPlay) | Read-only brief and voice | Groundwork now (placeholders + API), full app later |
| TV and wall displays | Ambient hub, cameras, Spaces on a big screen | Kiosk exists; polish later |
| XR / spatial (headsets) | Spaces and OneMap in 3D | Spatial view exists; later |
| TAK clients (ATAK, iTAK) | Field teams on your map | Bridge built; offline map packages Lane I (I5) |

Rules for every surface: real data only, the box is the source of truth, biometric step-up for deeper actions, voice never approves or stops, same names/order/icons (OneMind · Spaces · Map · Apps · Inbox).

**Lane L, trial box:** the VM images in the Trial row come from the `trial` job of `.github/workflows/image.yml` (`os/assemble/trial-images.py`): UTM bundle (Apple-silicon Mac), OVA (VirtualBox, VMware), VHDX (Hyper-V) and qcow2. They are development images; the OVA and UTM files are UNVERIFIED until imported once on a real machine.
