# Onboarding, saved 2026-11-28 (for later review and changes)

> **Founder decision (2026-12-02):** the first run follows **"The map draws itself"** (`map/`), with a small part of **"Desktop assembles"** (`assemble/`: dock tiles dropping in as apps are picked), plus a Spaces step and a short, skippable setup of the new features (phone pairing, reach from anywhere, the brief, theme). Guardian (`guardian/`) is kept for reference only. `map/_src.html` is the readable source of the map concept.

## The design you can open in a browser (HTML)
- `onboarding-chooser.html`: all three concepts in one page, playable. Double-click to open.
- `map/onboarding.html` ("The map draws itself"), `guardian/onboarding.html` ("You are in charge"), `assemble/onboarding.html` (desktop assembles).
- `HANDBACK.md`: the design team's notes and the accessibility fixes.

## What was built (the founder's mix)
Base = map draws itself, plus Guardian's "You decide" and "Your place", an address step, and the desktop assembling as apps are picked.
- PR #1343 (flow + address + first place): branch `claude/atlas-onboarding-experience`
- PR #1344 (assembling + animations): branch `claude/atlas-onboarding-experience-b`
- The real code lives in the repo (`ui/src/shell/Onboarding.tsx`, `ui/src/shell/onboarding/`, `dashboard/src/pages/FirstRun.tsx`); the copy of it kept with the saved designs is not repeated here.
The built version is React code inside the OS, not a single HTML file. To see it live: the dashboard's first-run screen (demo build: `cd ui && npm run build:demo`), or the Dell's first boot.

## Known limits to revisit
- A typed street address is saved but does not move the map yet (no offline address directory). Coordinates, a pasted map link, or "use this device's location" do.
- The browser tests for onboarding have not run yet (CI is their first run).
- Founder decisions made: location button kept with an honest disclosure; address visible to the owner only; the practice says "an example AI agent".
