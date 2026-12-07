# Daily-use audit: Home, Spaces and the Desktop shell

Scope: the front door (Home, Spaces and kits, dock, launchpad, command bar, widgets, kiosk, and the labwc desktop that boots on the PC image). Read from the repo checkout only, no code changed. Package facts come from the shared Debian 13 index; licences from Debian's own `debian/copyright` files. This is not legal advice.

## The answer

**Almost. Score 6 / 10.**

You can sit at the Dell, sign in, see what needs you, open Files, a terminal and a browser, lock the screen and have it follow your idle settings. That part is real. It is not yet a daily driver for three reasons:

1. **Half of the built-in Space kits open empty panels.** Five of the eleven kits name panels (calendar, notes, rooms, wellness, projects, cloudtak, tak-server) that no screen provides, so they show "Panel is not connected yet."
2. **Your layout is stored per browser, not on the box.** The box already has a place for it, but Home and the dock do not use it, so the phone and the desktop disagree.
3. **The native session bar is thin.** No volume, battery, Bluetooth, brightness or power menu, and the bar cannot show "something needs you" because it cannot sign in.

Most fixes are small because Debian already ships the engine and the image already installs half of it.

Plain words: a **Space** is a saved workspace (a layout of panels). A **kit** is a ready-made Space. **labwc** is the window manager (the thing that draws windows). **waybar** is the top bar. **fuzzel** is the app launcher. **mako** shows pop-up notifications. **kiosk** means the box's own monitor shows the dashboard full screen.

## What it really does today (screen, SDK, route, effect)

| Feature | Status | Trace (file:line) |
|---|---|---|
| Home for owners (approvals, system, trust, storage, backups tiles) | Works, real data | `pages/Home.tsx:91-211` reads the hub hook, backups, storage, weather; approve/deny calls `hub.decide` (Home.tsx:123-138) |
| Simple Home for child/guest, fail-closed while role unknown | Works | Home.tsx:79-89 |
| Home greeting, box health, moments, devices, recent visits | Works | `HomeFooter` Home.tsx:214; recent reads `sdk.me.home.get()` in `pages/HomeRecent.tsx:20` |
| Home weather | Partly: local sensor only, no forecast | Home.tsx:109-111 |
| Per-person Home layout (widgets) | Partly: saved in this browser only | `homeLayoutStore()` `data/prefs.ts:62` used at Home.tsx:99-101, 146-149; the hub field exists (`core/onemind_core/home.py:134-137`, `GET/PUT /v1/me/home`) |
| App-provided widgets | Stub: always empty | `appWidgets: {}` Home.tsx:73 |
| Command bar on Home | Works, small | "Run a command" opens palette; "Ask an agent" only if Hermes installed, owner only (`pages/HomeCommandBar.tsx:37-45`) |
| Palette (Ctrl/Cmd K), Launchpad (Ctrl/Cmd /), keymap | Works | `shell/Shell.tsx:92-117, 190-203`; `shell/keys/keymap.ts:14-33`; `shell/Launchpad.tsx` (apps, screens, machines, commands with exact CLI line, "asks a person" marking) |
| Search inside the palette | Partly: commands plus Tips; file/app item search is in the Search screen and Ask | Shell.tsx:96; `pages/Search.tsx`; `shell/ask/hubSearch.ts` |
| Dock (pins, recents, run bar, "More") | Works; pins saved per browser only | `shell/dock.ts:66-90`; `shell/dockPrefs.ts:94,104` (localStorage) |
| Spaces: panels, 5 layouts, split, tabs, saved layouts, pop-out | Works, real hub document | `shell/spaces/SpacesWorkspace.tsx:36-60`; `core/onemind_core/spaces.py:28-60`; `routers/spaces.py` (`me.spaces.get/save`) |
| Spaces on/off, classic desktop switch | Works, follows the person | `shell/spacesDesktop.tsx:36-45` |
| Built-in kits | Partly: 5 of 11 reference missing panels | `shell/spaces/kits.ts:16-26`; panel lookup `shell/spaces/model.ts:5`; empty text SpacesWorkspace.tsx:54. Real screens exist for cameras, agents, fabric, browser, files, machines, approvals, health, activity, updates; none for calendar, notes, rooms, wellness, projects, cloudtak. `tak-server` is an app (`apps/tak-server`), not a screen |
| Import/export a kit file | Works | `shell/spaces/kitFile.ts:9-34` |
| Phone Spaces | Partly: summary cards, not live screens | `mobile/src/spaces/panels.tsx:80`, `summaries.ts` |
| Kiosk on/off (owner) | Works | `pages/KioskCard.tsx:109-145` (`instance.kiosk.get/set`); CLI `cmd/onemind/cli/kiosk.go:166-218` writes the flag file the units test |
| Box code and pairing QR on the kiosk screen | Works (the "not built" list is out of date here) | `shell/KioskScreenCode.tsx:1-18` |
| Kiosk idle lock (5 min, cannot be switched off) | Works | `shell/lock/state.ts:36-40` |
| Screen lock, blank, monitor profiles, brightness | Works in code; real-monitor behaviour "checked on the Dell" | `os/.../onemind_display.py:4-30` runs swayidle, kanshi, wlopm, brightnessctl, swaylock; `GET/PUT /v1/system/display` (`routers/display.py:35-42`) |
| labwc desktop: greeter, bar, launcher, notifications, Files/Terminal/Browser | Works | `etc/greetd/config.toml:9-15`; `onemind-labwc/autostart:5-11`; `onemind-labwc/rc.xml:5-16`; `waybar/onemind.conf:11-41`; `onemind-desktop:56-63` (Chromium, foot, Thunar) |
| Flatpak desktop apps in the launcher, approved launches | Works | `onemind-desktop:36-48,85-88`; autostart:7 |
| Touch edge swipes (launchpad, approvals, spaces) | Works | `onemind-desktop:21`, autostart:11 (`onemind-lisgd`) |
| macOS/Windows floating bar (global key, brief line, what needs you) | Works | `desktop/src-tauri/src/bar.rs:1-40` |
| Native bar "needs you" count | Missing | waybar conf header says approvals cannot be read without a sign-in |
| Volume, battery, Bluetooth, brightness, power menu in the bar | Missing (sign-out only) | waybar/onemind.conf:15,41 |
| Wallpaper behind native windows | Missing | no swaybg anywhere under `desktop-pc`; wallpaper id lives only in the Home/Spaces documents (`home.py:87`, `spaces.py:18`) |
| Non-Latin text, emoji | Missing | image installs only `fonts-dejavu-core` (`os/rootfs/packages/debian-common.txt:63`) |

## What people expect (reference products)

- **GNOME / macOS Spotlight-style shell** (and umbrelOS, the stated bar): one key opens a search that finds apps, files, settings and runs calculations; a notification centre with history; a system menu with volume, Wi-Fi, Bluetooth, battery, brightness, night light and power; a calendar and clock you can click.
- **Home Assistant dashboards / Synology DSM**: widgets that the same person sees on every device, and apps that bring their own widgets.
- **Omarchy / Sway setups** (power-user crowd): screenshots to a region, clipboard history, one keybind for everything, workspaces.

Missing here against those: the system menu, calendar, notification history, screenshots and clipboard history, a native-session search that reaches the hub, and layout that follows the person.

## Gaps

Sizes: S under a day, M a few days, L a week or more. "In image" means already installed on the x86_64-efi image (`os/boards/x86_64-efi/packages-debian.txt`).

| # | Gap | Why it matters daily | Size | Debian package or engine | Front-end work | Back-end work |
|---|---|---|---|---|---|---|
| 1 | Kits open empty panels (calendar, notes, rooms, wellness, projects, cloudtak, tak-server) | First thing a new person tries is a kit; five of eleven look broken | S to hide, M to fill | Calendar engine: `radicale` 3.5.3 (CalDAV server, GPL-3+, 0.19 MB), `khal` 0.11.4 (GPL-3+/Expat) for reading. Notes: no package needed, store markdown in Files. Projects: alias to the existing Work screen | Map kit ids to real screens (`projects` to `/work`); drop or mark unbuilt ids; test that every kit id resolves | none for the alias; Radicale behind the gateway for calendar (L) |
| 2 | Home layout and dock pins are per browser | Phone and desktop differ; a browser clear loses your Home | S-M | none (box API exists: `/v1/me/home` has `dock`, `widgets`) | Swap `homeLayoutStore` and `dockPrefs` for a hub-backed store with local cache and ETag handling | Possibly allow the richer widget kinds (`approvals`, `system`, `trust`...) in the Home schema, now `regular/large` only (`home.py:105-108`) |
| 3 | Native bar has no system controls | No volume, battery, Bluetooth or power menu: unusable on a laptop or AIO without opening the dashboard | S-M | `waybar` (in image; its built-in pulseaudio, battery, bluetooth, backlight modules, MIT/ISC), `wlogout` 1.2.2 (Expat, power menu), `wob` 0.14.2 (ISC/GPL-3 pieces, volume pop-up), `pavucontrol` 6.1 (GPL-2+, full mixer). PipeWire, BlueZ, brightnessctl in image | none in dashboard; edit waybar config and CSS | none; check polkit: `polkitd` is deliberately not installed (`debian-common.txt:98`), so test Bluetooth and power actions on the Dell (UNVERIFIED) |
| 4 | Native session cannot show "needs you" | The AI-never-acts-without-approval promise needs a visible nudge outside the dashboard | M | `mako` + `libnotify-bin` 0.8.6 (notify-send, in index) | Waybar custom module (count badge, click opens approvals via `onemind-desktop open approvals`) | Loopback-only "screen account" endpoint returning counts, same pattern as `instance/kiosk/screen` (`KioskScreenCode.tsx:1-8`) |
| 5 | Launcher key reaches apps only | Super+Space opens fuzzel (apps); the richer Launchpad/Ask is only by edge swipe | S | in image: labwc keybinds, `onemind-desktop open launchpad` already exists (`onemind-desktop:21`) | none | Add keybinds in `rc.xml` for launchpad, approvals, spaces, lock |
| 6 | Fonts: no CJK, Arabic, Indic, emoji | Names, files, web pages show boxes; blocks any non-English owner | S | `fonts-noto-core` 41.55 MB, `fonts-noto-color-emoji` 10.75 MB, `fonts-noto-cjk` 89 MB (size is the cost; CJK optional). Licence OFL-1.1 | none | add to package list; image size check |
| 7 | Wallpaper and desktop behind native windows | Thunar or Chromium over a flat colour; the Space wallpaper choice is ignored natively | S | `swaybg` 1.2.1 (Expat, 0.06 MB, not in image) | none | Read wallpaper id from the display/home document and launch swaybg |
| 8 | Screenshots, clipboard history, night light | Everyday habits; cheap | S each | `grim` (in image) + `slurp` 1.5.0 (Expat) for region shots; `cliphist` 0.5.0 (GPL-3); `wlsunset` 0.3.0 (Expat) or `gammastep` 2.0.9 | Keybinds only | Where shots are saved: `/data` quota check |
| 9 | App widgets on Home | Apps cannot show a tile (e.g. camera, calendar next event) | M | none | Fill `appWidgets` (Home.tsx:73) from the app manifest | Add `widgets` to the app manifest schema, gateway route for widget data |
| 10 | Search inside the palette reaches only commands and Tips | Cmd K should find files and app items like Spotlight | M | Engine already in hub (`core/onemind_core/search`). For desktop file search: `tinysparql` 3.8.2 (in trixie; its `localsearch` miner is not), `plocate` 1.1.23, or `recoll` 1.43 | Merge `search.query` hits into palette results (Ask already does: `ask/hubSearch.ts`) | none |
| 11 | Notification history | `makoctl restore` shows one at a time | M | `mako` has history; `swaync` is not in Debian 13 | Bell already in dashboard; add bar menu | Mirror hub notifications to notify-send for the native session |
| 12 | Phone Spaces are summaries | The phone is meant to be the twin of the desk | L | none | Live panels per screen in RN | none |
| 13 | Accessibility and input methods | Screen reader and non-Latin typing | M | `orca` 48.1 (15 MB), `fcitx5` 5.1.12; `squeekboard` (in image) | Not tested with the dashboard | Test on the Dell (UNVERIFIED) |
| 14 | Calendar clock popup and timers | Clicking the clock does nothing | S | `gnome-clocks`, `gnome-calendar` need Evolution data server (`evolution-data-server` 3.56.2); heavy | Prefer a small dashboard popup | Reuse gap 1 calendar |

Licences of the most useful picks (Debian copyright files): labwc GPL-2 and MIT-like; waybar Expat, ISC, BSL-1.0 and X11-type; fuzzel Expat; mako Expat with BSD-3-clause; swaylock, swayidle, kanshi, swaybg, wlsunset, grim, slurp, brightnessctl Expat (swayidle also LGPL-2.1+); wob ISC/GPL-3; cliphist GPL-3; radicale GPL-3+; khal GPL-3+; blueman GPL-3+; pavucontrol GPL-2+; mate-polkit LGPL-2+; Noto fonts OFL-1.1. Flags: none is AGPL or non-free; GPL-3 tools (`cliphist`, `radicale`, `blueman`) are fine as separate programs the box runs, but do not link them into our Apache-2.0 code. The Noto CJK package is large, not a licence issue.

## The 5 most valuable fixes, as Codex tasks

### 1. Make every built-in kit honest (S, do first)
- **Goal:** no kit opens "Panel is not connected yet."
- **Files:** `dashboard/src/shell/spaces/kits.ts`, `dashboard/src/shell/spaces/model.ts`, `dashboard/src/shell/spaces/SpacesWorkspace.tsx:54`.
- **Do:** map `projects` to the Work screen; remove `calendar`, `notes`, `rooms`, `wellness`, `cloudtak`, `tak-server` from kits until their screens exist (or swap in Files, Activity, Health); in the empty-panel message say what is missing and link the Market.
- **Done when:** a test walks `SPACE_KITS` and every panel id resolves with `panelScreen`; the first-run Spaces step shows no dead kit.
- **Test:** `kits.test.ts` plus `SpacesWorkspace.test.tsx` (extend existing).

### 2. Home layout and dock follow the person (S-M)
- **Goal:** change a widget or pin on the desktop, see it on the phone browser.
- **Files:** `dashboard/src/pages/Home.tsx:99-101,146-149`, `dashboard/src/data/prefs.ts:62`, `dashboard/src/shell/dockPrefs.ts:94-104`, `core/onemind_core/home.py:105-137`, `sdk/openapi` (regenerate with `make -C sdk gen`).
- **Do:** store the `HomeLayout` and dock pins in the person's hub Home document (add widget kinds and sizes to the schema), keep localStorage as an offline cache, send `If-Match`.
- **Done when:** two browsers signed in as the same person show the same layout; a hub error falls back to cache with a visible note; no secrets stored.
- **Test:** `Home` and `dockPrefs` unit tests with a fake SDK; `core` test for the new schema and 412 handling.

### 3. Native bar: sound, battery, Bluetooth, brightness, power (S-M)
- **Goal:** a laptop/AIO owner never needs a terminal to change volume or shut down.
- **Files:** `os/rootfs/layers/desktop-pc/etc/xdg/waybar/onemind.conf`, `onemind.css`, `os/boards/x86_64-efi/packages-debian.txt` (add `wlogout`, optionally `pavucontrol`, `wob`).
- **Do:** add waybar `pulseaudio`, `battery`, `bluetooth`, `backlight` modules and a `wlogout` power menu (lock, sign out, restart, shut down; the last two go through the owner-approved path, not a bare `systemctl`).
- **Done when:** the image builds, first-boot check F-series still passes, and on the Dell each control works from the bar.
- **Test:** config lint (`waybar` JSON parse in an existing os test), package-pin check (`python3 -I deploy/check-pins.py`), manual Dell check.

### 4. "Needs you" on the native bar (M)
- **Goal:** an approval waiting shows as a badge on the box's own screen, and click opens Approvals.
- **Files:** `core/onemind_core/routers/` (new loopback-only route like the kiosk screen one), `os/.../waybar/onemind.conf` (custom module), `os/.../onemind-labwc/rc.xml`.
- **Do:** a read-only endpoint answering only the screen account over loopback with counts (no titles, no tokens); waybar polls it; click runs `onemind-desktop open approvals`. The bar never approves anything.
- **Done when:** a pending action raises the badge within a minute; any non-loopback caller gets 404.
- **Test:** `make -C core test` route test (loopback vs not); wiring test for the waybar module.

### 5. One key for everything: launcher, approvals, spaces, lock, screenshot (S)
- **Goal:** keyboard parity with the dashboard keymap.
- **Files:** `os/.../onemind-labwc/rc.xml`, `os/boards/x86_64-efi/packages-debian.txt` (add `slurp`, `cliphist`).
- **Do:** bind Super+/ to `onemind-desktop open launchpad`, Super+A approvals, Super+S spaces, Super+L lock (`onemind_display.py lock`), Print to `grim -g "$(slurp)"` saving under the person's folder, Super+V to cliphist via fuzzel.
- **Done when:** each key does its job on the Dell; keys are listed in the shortcuts sheet.
- **Test:** rc.xml schema/parse test; no collision with `shell/keys/keymap.ts` (extend `keymap.test.ts`).

## Open questions for the founder

1. Calendar: build on Radicale (a calendar server you own, GPL-3+, works offline) or skip until after daily use? Notes: just markdown in Files?
2. Should the native bar show only counts ("2 waiting"), or titles too? Titles on a shared screen can leak private things.
3. Is the box's own screen (the Dell) a shared family screen or only yours? That decides whether the bar shows who is signed in.
4. Fonts: include CJK (89 MB) in the image, or offer it as an optional download?
5. Are 11 kits too many? I suggest ship 5 that fully work (Desk work, Cameras, Health, TAK ops, Full desktop) and add the rest as screens appear.
6. Polkit is off on purpose. Do you want a reviewed exception for Bluetooth and power buttons, or keep them going through the owner-approved gateway only?
