---
pr: pending
branch: codex/h7b-desktop-updates-from-box
---
Desktop app updates now come from the owner's own box instead of an outside host: the app asks only the box it joined by link (GET /v1/desktop/update/<channel>/<platform>) over the pinned connection and downloads the file from that same box, and the box serves only what sits in its update folder (204 when it has nothing). The app still checks the Ed25519 signature with its built-in key and installs only a newer version after a click. Until the update-signing key exists (key ceremony, Step 5) the popover says plainly that updates are off.
