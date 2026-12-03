# Lane H: the desktop twin

**Goal:** the desktop app (Tauri, a menu-bar app today) becomes a daily-use twin of the hub. Source: `TASKS-H.md`.

## Decisions already made

- Stay on Tauri. Test every screen in WebKit on the Mac.
- The box is the source of truth. No cloud, no outside account, no demo data.
- Native first: Samba, mDNS, the OS keychain and notifications, not new services.

## Tasks

| ID | What |
|---|---|
| H1 | Connect anywhere: home network or the box's mesh, with a clear badge and the certificate pinned on every path. |
| H2 | The full hub inside the app (Spaces, panels, dock, Modes, Stop, Legacy) with native menus and shortcuts. |
| H3 | The box's Files mounted in Finder through Samba. |
| H4 | Proof: builds for .dmg, .msi and .deb, and a recorded run on the founder's Mac. |
