# Surfaces: every place OneMind runs

Founder decision of 2026-12-02. This table is the map for deployments beyond the desktop, and it is kept current as lanes land.

| Surface | What it gives | Status / when |
|---|---|---|
| Hub (web dashboard on the box) | The full OS: Spaces, apps, Stop, Legacy | Built |
| Phone app (Android and iPhone, one Expo code base) | Twin of the hub: OneMind disc, Spaces, Map, Apps, Inbox, offline copies, mesh client | Building (twin and experience waves, G10 mesh) |
| Desktop app (Mac, Windows, Linux, one Tauri app) | Cockpit: menu-bar disc, Ctrl+Space OneMind bar, hub window, Files in Finder or Explorer | Building (H and experience waves) |
| Tablets and foldables (S24 Ultra, Fold, iPad) | Same phone app with the hub's two-pane layout | Building (experience wave E7) |
| Trial box VM images (UTM, OVA, Hyper-V, qcow2) | Try the real OS in minutes. See [Try OneMind](../guide/try-onemind.md) | Lane L (started) |
| CLI and OneMind terminal shell | Power users, SSH, scripts, slash commands | Built (K1 to K4) |
| Watch (Wear OS, Apple Watch) | Needs you, Stop (hold), push-to-talk on the wrist | Groundwork now (placeholders and API), full app later |
| Car (Android Auto, CarPlay) | Read-only brief and voice | Groundwork now (placeholders and API), full app later |
| TV and wall displays | Ambient hub, cameras, Spaces on a big screen | Kiosk exists; polish later |
| XR and spatial (headsets) | Spaces and OneMap in 3D | Spatial view exists; later |
| TAK clients (ATAK, iTAK) | Field teams on your map | Bridge built; offline map packages Lane I (I5) |

## Rules for every surface

- Real data only.
- The box is the source of truth.
- Biometric step-up for deeper actions.
- Voice never approves or stops.
- Same names, order and icons: OneMind, Spaces, Map, Apps, Inbox.

## Paving the road for watch and car

Watch and car are "later" as full apps, but the groundwork starts now: placeholder surfaces and the API they will read from (Needs you, Stop, the brief), so the full apps can drop in without reworking the box.
