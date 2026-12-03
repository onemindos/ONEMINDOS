<!-- SPDX-License-Identifier: Apache-2.0 -->
# OneMind apps: start here

**For:** every builder (Claude, Codex, GPT, people) making a OneMind app, and Zeus · **Date:** 2026-11-29 · **Status:** founder-requested ("make sure this is documented somewhere for the apps. Because this would be the starting point for all the other one mind apps", 2026-11-29).
**Rules this page puts into practice:** D-035 (complete inside the OneMind app, API/CLI/MCP native), D-036 (open data export, forever), D-037 (sharing between hubs later), D-039 (community apps), D-033 (OneMind Sync). Full design: [`docs/design/ONEMIND-APPS.md`](../design/ONEMIND-APPS.md).

## 1. Reminders is the template every app copies

Reminders is the first full app built on the foundation, and it is built **on purpose as the template**. Every later OneMind app (Notes, Calendar, Contacts, Map, Weather, Scanner, Recorder and the rest), and every custom or community app made with `onemind app new`, starts from a copy of how Reminders is built.

**Why Reminders:** it is the smallest real app that still touches every hard part:
- data that must work offline and sync across devices without losing an edit;
- notifications at the right time, on the phone and the desktop;
- AI that can read the list and *ask* to add or change something, which a person approves;
- an export a person can take anywhere (iCalendar tasks plus JSON).

If the pattern holds for Reminders, it holds for every app. If something is awkward in Reminders, we fix the template before copying it, not in each app.

**Where it stands (2026-11-29):**
- the sync protocol, a Reminders prototype on the box and the device client kit are in the spike PR #1299 (`docs/design/SYNC.md`, `core/onemind_core/reminders/`, `core/onemind_core/sync/`, `clients/sync/`), not merged yet;
- spike 1 proved the sync path end to end (11 of 11 changes delivered exactly once through an outage, 100 reminders in 108 ms; `docs/design/ONEMIND-APPS.md` §3b);
- the full app (screens on every platform, CLI, MCP, export and import) is the next build step after F1 to F4 (`docs/design/ONEMIND-APPS.md` §7).

## 2. What every OneMind app has (the app contract)

An app is done only when it has every line below. Reminders shows each one first; the template (F5) generates the skeleton of each.

| # | Part | What it means | Where it lives |
|---|---|---|---|
| 1 | **Data on the box, offline everywhere** | The box keeps the true copy. Each device keeps a local copy and an outbox, so the app works with no connection and sends changes when it is back. Conflicts keep both copies; nothing is overwritten. | OneMind Sync (D-033): `core/onemind_core/sync/`, `clients/sync/` |
| 2 | **IDs ready for sharing between hubs** | Every record has an ID made on the device (a UUID) and names the hub it was created on (D-037). | the app's sync records |
| 3 | **A typed REST API** | In the public OpenAPI, so the SDK is generated from it | `core/onemind_core/<app>/`, `sdk/openapi/onemind-v1.json` |
| 4 | **A CLI group** | `onemind <app> list / add / ... / export / import`, with `--json`. Writes are requests a person approves. | `cmd/`, `internal/` |
| 5 | **MCP tools** | Read tools, plus request-only tools for changes; AI never actuates without approval | the gateway's MCP surface |
| 6 | **Screens on every platform** | Web and desktop, Android and iPhone, built from one shared app kit and the design system (`ui/` tokens) | `dashboard/`, `mobile/`, the app kit |
| 7 | **Device features through the bridge** | Notifications, camera, microphone, location, background sync, share sheet, each with a plain explanation before the phone asks for permission | `mobile/src/device/` |
| 8 | **Export and import (D-036)** | Everything the person has, in a documented open format, with a `manifest.json`; offline, from every surface. A test exports a full set and imports it back with nothing lost. | the app module plus its tests |
| 9 | **Backup** | The app's data is listed as backup units, so restic backs it up | the app's `onemind.app.yaml` |
| 10 | **Switch-off and permissions** | The owner can switch the app off (BuiltinGate). Each person sees only their own items unless they share. Agents and community apps get only what the owner grants (D-028, D-039). | `onemind.app.yaml`, the gateway |
| 11 | **A spec** | `docs/apps/<id>/SPEC.md`: what it does, the roadmap, the engine and licence, the data model and export format, the AI tools | this folder |
| 12 | **Quality gates** | Conformance tests, screenshot tests per platform, a release-APK launch test on the emulator, and the `android-live-test` steps on a real phone | CI, `test_builtin_conformance.py` |
| 13 | **Sovereignty check** | The eight questions of `docs/design/SOVEREIGNTY.md` answered in the PR; question 4 (open, exportable data) has no exceptions | the PR |
| 14 | **Its own way in** | Its own icon in the Android app drawer, a deep link, a widget, a long-press shortcut, and its own card in the recent apps; on iPhone a widget, Quick Actions and Siri/Spotlight (§5) | `mobile/` config plugin, `mobile/App.tsx` links |

## 3. How "the whole app inside the OneMind app" really works

The question (Zeus, 2026-11-29): to replace the apps people use today, the OneMind app has to be an amazing experience, not a box with links in it. In practice it works like this.

**One app on the phone, many apps inside it.** The phone gets one OneMind app (D-003). Reminders, Notes, Map, Photos and the rest are modules inside it, each with its own screens, the way Apple's Settings or Google's Files hold many tools in one app. The bottom bar today has Home, Map, Approvals, Apps and Me (`mobile/App.tsx`); each app opens from Apps or Home, and also from its own home-screen icon, widget and link (`onemind://reminders`), so it feels like a separate app (§5 says how, per platform).

**Fast because the data is already on the phone.** The screen never waits for the box. It reads the local copy (SQLite on the phone), so opening a list is instant, and sync runs in the background. Measured on the S24 Ultra: a 1,000-row list scrolls with 0.18% janky frames (FlashList; spike 3 in `docs/design/ONEMIND-APPS.md`).

**Offline is normal, not an error.** Adding, ticking off or editing a reminder at a cabin with no signal works the same; the outbox sends it when the phone sees the box again, through the home network or the mesh. The app shows how old a cached item is instead of failing.

**Real phone features, not a web page.** Notifications, camera, microphone, location and the share sheet go through small native modules (Kotlin on Android, Swift on iPhone). Notifications come through the box's own push (UnifiedPush on Android), so nothing depends on Google.

**The same app on every screen.** Domain logic and the local store live in one shared TypeScript app kit used by both the web desktop and the phone, so a reminder behaves the same on the Mac's desktop app (Tauri), the browser and the phone. On the desktop, apps live in Spaces (a Space holds a place, its apps and widgets, and kits).

**What makes it "amazing" and not just complete,** and therefore what the gate checks:
- every common action in one or two taps, and the whole app usable with a keyboard on the desktop;
- instant screens (no spinner for data that is already on the device);
- one design system, so every app looks and behaves like one family;
- the same features on every platform: a feature that exists only on the web is not done;
- AI as a helper inside each app ("plan my week", "remind me when I get home"), always asking before it changes anything.

**Honest limits to design around:**
- iPhone limits background work and needs Apple's push service for notifications (`docs/design/SOVEREIGNTY.md` S3);
- some jobs stay with the phone's own apps on iPhone (the default phone dialler and SMS app, for example). For calendars and contacts the box also offers the standard CalDAV and CardDAV doors, so the phone's own apps can show the same data;
- a full replacement of every phone app is the long-term goal of a OneMind mobile OS (D-040), not of the app alone.

## 4. Starting a new app

1. Read this page and `docs/design/ONEMIND-APPS.md` §2 to §4.
2. Copy Reminders (until the template exists: its module, descriptor, sync use, CLI group, MCP tools, screens and tests).
3. Write `docs/apps/<id>/SPEC.md`, including the export format (D-036) and the engine and licence (D-035).
4. Fill every row of the app contract (§2) in the same PR, or say under "Not done" which row is missing and why.

## 5. How each app gets its own icon on the home screen

The founder's biggest worry about one app with many apps inside (2026-11-29): will Reminders really feel like its own app? Here is how, per platform. The aim: a person who never opens "OneMind" can still tap a **Reminders** icon, land straight in Reminders, and press Back to leave.

### Android: real separate icons from one install
- **Its own icon in the app drawer.** Android lets one app put several icons in the app drawer (an `<activity-alias>` in the manifest, each with its own name and icon). One install of OneMind can show **Reminders**, **Notes** and **Maps** as their own icons next to every other app. A person drags them to the home screen like any app.
- **Only the apps you use.** The phone turns an app's icon on or off at runtime (`PackageManager.setComponentEnabledSetting`), so an icon appears when the owner switches that app on and disappears when they switch it off.
- **It opens straight into the app** through the deep links the phone app already has (`onemind://photos` and others today, `mobile/App.tsx`).
- **Its own card in the recent apps,** so switching between Reminders and Notes works like switching between two apps. This needs a thin separate entry screen per app rather than an alias alone (UNVERIFIED until the spike below).
- **Long-press shortcuts** on each icon ("New reminder"), **pinned shortcuts** for one list or note (`ShortcutManager.requestPinShortcut`), and **home-screen widgets** per app (today's reminders, a note).
- **How it is built:** an Expo config plugin (like the ones in `mobile/plugins/`) writes the manifest entries from each app's descriptor, so a new app gets its icon with no hand-written Android code.

### iPhone: one icon, so the app lives in widgets, long-press and Siri
- iOS gives each installed app **exactly one** home-screen icon; one app cannot add more (UNVERIFIED for future iOS versions). So on iPhone each app gets:
  - **its own widgets** (home screen, lock screen, StandBy): tapping one opens straight into that app;
  - **Quick Actions** when the OneMind icon is long-pressed (up to four: "New reminder", "New note");
  - **Siri, Spotlight and the Action button** through App Intents ("Add a reminder in OneMind"), and Control Center controls.
- A separate Reminders icon on iPhone would mean a separate app in the App Store that shares OneMind's code. That is possible later if people ask for it. It is not the plan for 1.0.

### Desktop and web
- **Desktop app (Tauri):** each app opens in its own window inside a Space, and has a link (`onemind://reminders`). Separate dock icons per app are UNVERIFIED and need a check of what Tauri allows on macOS and Windows.
- **Browser:** each app can be installed from the browser as its own icon (a web app with its own name and start page). This is the same OneMind app underneath.

### When
- **Not "later" in the vague sense:** this is row 14 of the app contract, so it ships with Reminders, and the template gives it to every app after that.
- **First, a small spike on the S24:** one alias icon for Reminders, its own recents card, one widget and one long-press shortcut, to prove the Android path before the template copies it.
