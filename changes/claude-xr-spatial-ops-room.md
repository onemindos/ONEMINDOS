---
pr: pending
branch: claude/xr-spatial-ops-room
---
The spatial operations room (issue #817): /spatial now shows three read-only windows on an arc around the viewer, for system status (hub name and version, how fresh the answers are, machines online, requests waiting for an owner), the hub's assets (machines and installed apps) and the live event stream (GET /v1/events through @onemind/sdk, newest first). Each window turns, lifts and resizes with its own buttons, by dragging its title bar or by its corner, and Save layout keeps the arrangement in this browser only, so it comes back on the next visit and after an immersive session. The room has no action controls and never writes to the hub, and it loads in its own chunk without three.js. The windows are page panels, not yet drawn inside an immersive session, and proof that the room holds the frame budget on a Quest Pro is still a hand step for the founder.
