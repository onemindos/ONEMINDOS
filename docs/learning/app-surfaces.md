<!-- SPDX-License-Identifier: Apache-2.0 -->
# App surfaces: every place OneMind runs (founder, 2026-12-02)

Keep this table current. It lists the places OneMind is deployed beyond the desktop, so each new surface is added here first.
Source: the founder's surfaces map (`research/SURFACES.md`, Codex-OneMind workspace), saved here so it lives in the repo.

| Surface | What it gives | Status / when |
|---|---|---|
| Hub (web dashboard on the box) | The full OS: Spaces, apps, Stop, Legacy | Built (lanes merge #1458) |
| Phone app (Android + iPhone, one Expo code base) | Twin of the hub: OneMind disc, Spaces, Map, Apps, Inbox, offline copies, mesh client | Building (twin + experience waves, G10 mesh) |
| Desktop app (Mac, Windows, Linux, one Tauri app) | Cockpit: menu-bar disc, Ctrl+Space OneMind bar, hub window, Files in Finder/Explorer | Building (H + experience waves) |
| Tablets and foldables (S24 Ultra, Fold, iPad) | Same phone app with the hub's two-pane layout | Building (experience wave E7) |
| Trial box VM images (UTM, OVA, Hyper-V, qcow2) | Try the real OS in minutes | Lane L (started) |
| CLI and OneMind terminal shell | Power users, SSH, scripts, slash commands | Built (K1-K4) |
| Watch (Wear OS, Apple Watch) | Needs you, Stop (hold), push-to-talk on the wrist | Groundwork now (placeholders + API), full app later |
| Car (Android Auto, CarPlay) | Read-only brief and voice | Groundwork now (placeholders + API), full app later |
| TV and wall displays | Ambient hub, cameras, Spaces on a big screen | Kiosk exists; polish later |
| XR / spatial (headsets) | Spaces and OneMap in 3D | Spatial view exists; later |
| TAK clients (ATAK, iTAK) | Field teams on your map | Bridge built; offline map packages Lane I (I5) |

**Rules for every surface:** real data only, the box is the source of truth, biometric step-up for deeper actions, voice never approves or stops, same names/order/icons (OneMind, Spaces, Map, Apps, Inbox).

## Watch and car groundwork (what exists now)

- **Box:** `GET /v1/glance` (`core/onemind_core/routers/glance.py`) gives one compact answer for a small screen: what needs you (count and the top three), Stop state, mode, the brief line and the next calendar event. It reads through the same role- and scope-checked views as the rest of the box. Approvals and Stop are the owner's; an agent is refused; a part that cannot be read is `null`.
- **Phone code:** `mobile/src/surfaces/` has the typed glance client, the rules as code (Stop on a watch needs a 1.5 s hold, the car never offers Stop, voice never approves, denies, stops or resumes) and an honest registry (no surface is shown until it is `live`).
- **Build switch:** `ONEMIND_SURFACES=android-auto` (config plugin) or `EXPO_PUBLIC_ONEMIND_SURFACES` (app code). Unset means nothing is added. See `mobile/docs/surfaces.md` for what each surface still needs.
