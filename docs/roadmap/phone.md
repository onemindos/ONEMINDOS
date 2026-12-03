# Lane G: the phone twin

**Goal:** the phone app becomes a daily-use twin of the hub, on Android first and iPhone from the same code. Source: `TASKS-G.md`, founder decisions of 2026-12-02.

## Decisions already made

- The box is the source of truth. The phone keeps a local copy only to work offline and sync back. No cloud account.
- No demo data. Real data from the box, or an honest "not set up yet".
- Map: MapLibre Native drawing the box's own tiles. Offline areas come from the box, never from a company tile server.
- Pairing: scan the `onemind-join:v2` QR code shown on the box. No typing.

## Tasks

| ID | What |
|---|---|
| G1 | Bottom bar: Spaces, Map, Ask, Apps, Me. Swipe between Spaces, rearrange panels, a "Needs you" badge, Modes and Stop one tap away. |
| G2 | The map with MapLibre and offline areas downloaded from the box. Live layer for nodes, people and TAK positions. |
| G3 | One local store (expo-sqlite) and sync with a queue for offline changes. Conflicts are shown, never dropped silently. |
| G4 | Android widgets (Needs you, Stop, a Space, mini map, push-to-talk), app shortcuts, and pin a Space or app as its own icon. |
| G5 | First-run pairing by QR, finding the box on the LAN or over the mesh, and more than one box. |
| G6 | Each built-in app screen uses the shared phone components. A share sheet into OneMind. |
| G7 | Tests per screen and a recorded run on the founder's phone. |
| G8 | The phone as a light node: reports battery, storage and position, and lends sensors only with an approval each time. |
| G9 | An owner-only terminal over the mesh, with a key in the phone's secure store and every session audited. |

**Not in scope:** running containers on the phone, and the box controlling Android remotely.

## The mesh

Headscale (open-source) runs on the box, on loopback only. A device gets a one-time join key only after an approved `mesh.device.add` or `node.join`. What must still be proven: phone reaches the dashboard and map tiles over the mesh with Wi-Fi off, a guest role cannot reach what policy denies, and revoking the phone cuts it off at once.
