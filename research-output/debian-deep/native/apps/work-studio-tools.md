# Audit: Work, Studio and everyday tools (daily-use check)

Scope: Work (tasks and projects), Boards, Studio, Recorder, Media/News/Library views, Weather, Calculator, Clock, Wellness, Vault. Read-only audit of the research worktree. Debian facts come from the shared Debian 13 index; licences from Debian's own copyright files. This is not legal advice (said once).

## The answer first

**Daily-use ready: ALMOST for Work, NO for the rest. Overall score 5 / 10.**

- **Work is the one real daily app (6.5).** Quick-add line ("Pay rent tomorrow 5pm #Home @bills p1"), Today/Upcoming/Inbox views, repeating tasks, projects, people, sections, comments, history, inbox reminders. It lacks search, label and priority filters, a board view, and a calendar view.
- **The small tools are thin (3 to 5 each).** Calculator is plain arithmetic. Clock alarms only ring while the page is open. Weather shows temperatures only and needs your own Open-Meteo server. Media/News/Library only list 24 titles from other apps. Studio has one template and is hidden.
- **Why 5:** the data layer is solid (real storage, versions, approvals). The "daily comfort" layer is missing. Most fixes reuse Debian packages that are one install away.

Terms: **gateway** = our Python server (`core/`); **CalDAV** = the standard calendar/task sync protocol phones understand; **iCalendar/VTODO** = the file format for events and tasks; **STT** = speech to text; **TOTP** = the 6-digit codes from an authenticator app.

## Works today (traced screen -> SDK -> gateway route -> effect)

| Feature | Status | Trace (file:line) |
|---|---|---|
| Quick-add with date, project, labels, priority, repeat | Works, real data | `dashboard/src/pages/Work.tsx:114-134` -> `POST /v1/work/quick-add` `core/onemind_core/routers/work.py:246`; parser `work/parse.py:10,62` |
| "Check how it reads" preview | Works | `Work.tsx:137-146` -> `POST /v1/work/parse` `routers/work.py:275` |
| Task views Today / Upcoming / Inbox / All, mark Done | Works | `Work.tsx:16-21,102-110,148-161`; `TaskView` `work/service.py:43`; `routers/work.py:199-220` |
| Repeating tasks with zone | Works | `Work.tsx:36-78`; parse `work/parse.py:62` (only day/week/month/year, not "every monday", `parse.py:11`) |
| Projects: create, rename, place, delete, members | Works | `dashboard/src/apps/projects/Projects.tsx:55-130`; routes `routers/work.py:226-333` |
| Task edit (title, status, due, assignee, section), paging | Works | `Projects.tsx:195-241` (PATCH with If-Match `Projects.tsx:212`) |
| Comments, history, dependency count (read only) | Works | `dashboard/src/pages/work/ProjectExtras.tsx:201-260`; `routers/work.py:335-360` |
| Delete task, safe against stale edits | Works | `pages/work/Manage.tsx:17-46` |
| Due and overdue reminders to the inbox | Works (assigned tasks only) | sweep `work/service.py:726-750`; loop `routers/work.py:172-194` |
| Todoist import | Works (owner) | link `Projects.tsx:80`; `connectors/todoist.py` |
| CLI `onemind work` (add, done, parse, sections, notes) | Works | `cmd/onemind/cli/work.go:23-397` |
| Boards: Excalidraw drawings saved as records | Works, size cap 64 KB, no images | `apps/boards/BoardCanvas.tsx:17-44`; `scene.ts:7,15-22`; `presentation.tsx:25-34` |
| Recorder: mic -> upload to Files -> Note, optional transcript | Partly: needs a Whisper container you set up | `apps/recorder/Recorder.tsx:65-128`; `routers/recorder.py:82,196`; `builtin_apps/recorder/whisper.py:23-47` (loopback only) |
| Clock: world clocks, timers, alarms stored on the box | Partly: ring only with page open | `apps/clock/ClockScreen.tsx:122` ("Keep Clock open"), `:58-69,83` |
| Calculator | Works, tiny | `apps/calculator/CalculatorScreen.tsx:24-27` -> `routers/calculator.py:32`; digits and `+-*/%()` only `builtin_apps/calculator/__init__.py:11` |
| Weather: local sensor reading plus 5-day min/max | Partly: forecast needs your own Open-Meteo server | `apps/weather/WeatherScreen.tsx:26-36`; `builtin_apps/weather/__init__.py:33-40,104-107` |
| Media / News / Library | Partly: read-only list of 24 recent items from Jellyfin, FreshRSS, Calibre-Web | `apps/media/NativeLibrary.tsx:16-31`; `builtin_apps/media/catalogue.py:15-16`; owner only `routers/native_library.py:30` |
| Wellness: daily sleep, steps, heart rate, JSON import | Works, manual only | `apps/wellness/WellnessList.tsx:15-39`; `summary.ts:5-13` |
| Vault: list, sealed add and rotate, owner approval | Works for add/rotate; no reveal, no search, no import screen | `apps/vault/Vault.tsx:34,78-101`; importer exists in core (`routers/vault.py:47-48,83`) with no screen |
| Studio: check one bundled template, request install | Stub: one NGINX template, hidden, pro only | `screens/studio/screen.ts:5-6`; `builtin_apps/studio/templates.py:16,27-28`; `apps/studio/Studio.tsx:20-39` |

## Compared with what people expect

| App | Reference products | What people would miss here |
|---|---|---|
| Work | Todoist, Things, Apple Reminders | search, filters by label/priority, kanban board, calendar view, subtasks, reminders on the phone, task attachments, "every Monday" |
| Boards | Miro, Excalidraw, Apple Freeform | images, export PNG/SVG, sharing, big boards (64 KB cap) |
| Recorder | Apple Voice Memos, Otter | live waveform, trimming, a recordings list, search inside transcripts, working offline STT out of the box |
| Clock | iOS/Android Clock | alarms that ring when the screen is off, repeat days, stopwatch |
| Calculator | GNOME/Apple Calculator | decimals-only is fine, but no functions, units, history, currency |
| Weather | Apple Weather, Yr | rain, wind, "now" conditions, hourly view, alerts, a place picker |
| Media/News/Library | Jellyfin app, Feedly, Calibre | play, read and open inside OneMind (today: a list) |
| Vault | Bitwarden, 1Password | search, copy, autofill, TOTP codes, import screen, sharing |
| Wellness | Apple Health | auto import from devices, charts, trends |

## Gaps

Size: S under a day, M a few days, L a week or more. Licences from Debian copyright files unless marked.

| # | Gap | Why it matters daily | Size | Debian package or engine | Front-end work | Back-end work |
|---|---|---|---|---|---|---|
| 1 | Task search plus label, priority, project filters | Past 30 tasks you cannot find anything | S | Own SQL; no package needed | search box and filter chips in `Work.tsx` | `q`, `label`, `priority` params on `routers/work.py:199` |
| 2 | Work on the phone and other apps: CalDAV | Tasks and calendar show in any phone app, offline-first, no outside account | L | `radicale` 3.5.3-1 (main, GPL-3+); `python3-icalendar` 6.0.1-2 (main, BSD-2-clause); `python3-caldav` 1.3.9-1 (main, GPL-3+/GPL-2+) | a "Connect your phone" card | map tasks to VTODO, run Radicale behind the gateway |
| 3 | Alarms and timers that ring without the page | An alarm that is silent is a broken alarm | M | `systemd` timers (already the init); `libnotify-bin` 0.8.6-1 (main) and `ntfy` 2.11.0-2 (main, Apache-2.0 or GPL-2) for push to phones | remove "keep open" note; show next ring | server-side alarm scheduler that writes to the inbox like Work reminders |
| 4 | Kanban board view for projects | Statuses exist (`Projects.tsx:224`) but only a list shows them | M | none (own React) | columns by status, drag to move | none (PATCH exists) |
| 5 | Recorder transcription that works out of the box | Today needs a hand-built container | M | `whisper.cpp` 1.9.6+dfsg-2 is in **forky only**, not trixie (`libwhisper1` same). Current pinned container MIT (`deploy/engines.yaml:390-394`). Plan already says swap on backports or Debian 14 | show setup state and a one-tap enable | ship the loopback worker in the image; keep the container as the bridge |
| 6 | Calculator upgrade (functions, units, history) | People outgrow `+-*/` in a week | S-M | `libqalculate23` / `qalc` 5.5.2-1 (main; licence UNVERIFIED, upstream is GPL-2+); `python3-pint` 0.24.4-2 (main, unit maths) | history list, unit hints | call `qalc` in a sandbox with a time cap, keep the regex guard for plain mode |
| 7 | Weather works with no server of your own | Most boxes will never run Open-Meteo, so the forecast stays empty | M | `python3-open-meteo` 1.0.1-1 is **forky only**; `gir1.2-gweather-4.0` 4.4.4-1 (main) for place names; local sensors via `digitemp` 3.7.2-2 / `libow-3.2-4t64` (main) | rain, wind, hourly | accept a user-chosen source; add more daily fields (`weather/__init__.py:104`) |
| 8 | Vault: search, copy, TOTP codes, import screen | A password tool you cannot read back is a vault with no door | M | `python3-pyotp` 2.9.0-2 (main; licence UNVERIFIED); `age` 1.2.1-1 (main) for sealed files; `oathtool` 2.6.12-1 (main) | reveal-with-approval, copy, TOTP, import dialog | reveal action in `vault/service.py`; wire existing importer |
| 9 | Calendar view and "every Monday" in Work | Dates are most of what a task app does | M | `python3-dateparser` 1.2.1-1 (main); `python3-recurring-ical-events` 3.3.3-2 (main, LGPL-3+); `python3-parsedatetime` 2.6-3 (main) | month/week view | extend `work/parse.py:62` |
| 10 | Media/News/Library: open inside OneMind | A list of titles is not a player or reader | L | `mpv` 0.40.0-3 (main), `ffmpeg` 7:7.1.5 (main, LGPL-2.1+ with GPL parts); `minidlna` 1.3.3 (main); `calibre` 8.5.0 (main); `kiwix-tools` 3.7.0 (main) | player/reader pane | stream proxy from engines. Jellyfin and FreshRSS are **not in Debian 13** (Market containers only) |
| 11 | Boards: images and export | A whiteboard you cannot export stays a toy | M | `inkscape` 1.4-6, `poppler-utils` 25.03.0 (main) for SVG/PDF export; Excalidraw is **not in Debian 13** (npm library) | enable export, image tool | allow bigger board files than 64 KB |
| 12 | Studio beyond one template | "Build me an app" needs more than one NGINX page | L | `kdenlive` 24.12.3 (GPL-2+), `audacity`, `ardour` exist for media studio. Real "studio" here means app templates, so no Debian package fits | template picker, unhide screen | more bundled templates |
| 13 | Wellness: auto import and charts | Typing steps by hand stops in a week | M | none; devices feed it through the phone app | charts | device import route |
| 14 | Documents (write, sheet, slides) next to tasks | Founder's "work" screens imply documents | L | `libreoffice-writer-nogui` 4:25.2.3 (main, MPL-2.0 family; UNVERIFIED); `pandoc` 3.1.11.1 (main); `python3-uno` 4:25.2.3 (main) | document tile | convert/preview service |

Name trap checked: Debian's `piper` 0.8-1 is a gaming-mouse tool, not a speech engine. Debian's `python3-whisper` is a Graphite database, not speech.

Not in Debian 13: Jellyfin, FreshRSS, Vaultwarden, Excalidraw, Vosk, Open-Meteo server. `whisper.cpp` and `python3-open-meteo` are in forky (next Debian) only.

Licence flags: `ffmpeg` mixes LGPL-2.1+ and GPL parts, and codecs may carry patents; keep it a separate process. `radicale`, `khal` and `python3-caldav` are GPL-3 family, so call them as separate programs or over the network, not link them into the gateway. No AGPL or non-free package appears in the picks.

## The 5 most valuable fixes, as Codex tasks

### 1. Work search and filters (gap 1, S)
- **Goal:** find any task by words, label, priority or project.
- **Files:** `core/onemind_core/routers/work.py` (`list_tasks`), `core/onemind_core/work/service.py` (`list_tasks`), `dashboard/src/pages/Work.tsx`, `cmd/onemind/cli/work.go`, `changes/` fragment, `sdk/openapi/onemind-v1.json` via `make -C sdk gen`.
- **Done when:** `GET /v1/work/tasks?q=rent&label=bills&priority=1` returns only matches the caller may read; the page has a search box and chips; `onemind work list --q rent` works.
- **Test:** pytest with three projects, one the caller cannot see (must never appear); Vitest for the box; Go test for the flag.

### 2. Server-side alarms and timers (gap 3, M)
- **Goal:** Clock alarms ring and notify even when no page is open.
- **Files:** `core/onemind_core/builtin_apps/clock/` (new scheduler beside `record.py`), `core/onemind_core/routers/` (startup loop like `routers/work.py:172-194`), `dashboard/src/apps/clock/ClockScreen.tsx`.
- **Done when:** an alarm created for +2 minutes writes one inbox item at the right time with the dashboard closed, once only, and survives a gateway restart.
- **Test:** pytest with a fake clock covering restart, duplicate suppression, and a timer cancelled before it fires.

### 3. Kanban board for a project (gap 4, M)
- **Goal:** show a project's tasks as columns by status and move them by drag or keyboard.
- **Files:** `dashboard/src/apps/projects/Projects.tsx` (list/board toggle), new `dashboard/src/apps/projects/Kanban.tsx`.
- **Done when:** dragging a card sends the existing PATCH with `If-Match`; a 409 reloads and tells the person; keyboard users can move cards; no new API.
- **Test:** Vitest for move, 409 handling and an empty column; axe check for keyboard use.

### 4. Vault reveal, copy and import screen (gap 8, M)
- **Goal:** read a secret back safely and import a password-manager export.
- **Files:** `core/onemind_core/builtin_apps/vault/service.py`, `core/onemind_core/routers/vault.py`, `dashboard/src/apps/vault/Vault.tsx`, `cmd/onemind/cli/vault.go`.
- **Done when:** reveal needs a fresh owner approval each time and is audited; value clears from the screen after 30 seconds; import dialog sends sealed rows to the existing importer (`routers/vault.py:83`).
- **Test:** pytest that a non-owner and a guest are refused and the audit row exists; Vitest that the value is cleared; no secret in logs.

### 5. Phone-ready tasks over CalDAV (gap 2, L)
- **Goal:** tasks appear in a standard phone app, working offline, with no outside account.
- **Files:** new `core/onemind_core/work/caldav.py`, deploy entry for `radicale` as a separate process (Debian-native: `apt` package, not a container), a connect card in `Work.tsx`.
- **Done when:** a task made in Work shows as VTODO in a CalDAV client, and a completion made on the phone syncs back; per-person collections; PR states why Radicale beats building our own (Debian native first).
- **Test:** integration test with `python3-caldav` against Radicale; conflict test (both sides edit); a guest cannot read another person's collection.

## Open questions for the founder

1. Should Work stay the one "daily" app, with Clock, Calculator and Weather as small utilities, or do you want each to compete with a phone's own app?
2. Is it acceptable that the Recorder's speech engine stays a container until Debian 14 (`whisper.cpp` is forky only), or should we put it in the image now and swap later?
3. Weather: should the box call a public forecast service by default when online (breaks "no outside account"), or stay empty until you set your own source?
4. Studio: is it "build an app from a template" (today) or "make things" (video, audio, drawings)? The Debian tools differ completely.
5. Vault reveal: is a fresh approval per reveal right, or is a short unlock window fine?
6. Do you want CalDAV (phone sync) before or after the kanban and search fixes? It is the largest task but the biggest daily win.
7. Documents (write, sheet): in scope for "Work", or left to Market apps?
