<!-- SPDX-License-Identifier: Apache-2.0 -->
# Map of the front ends: how a OneMind screen is built today

**Slice:** dashboard (`dashboard/src`), design system (`ui/`), phone (`mobile/`), desktop (`desktop/`, `desktop-mac/`), the Spaces and kits direction. Read-only survey of the checkout, 2026-12-07. Serves founder rule 2026-12-07 (one combined structure, a base for plugins, OneMind's enhanced versions on top), D-003, D-035, D-039.

## 1. The answer first

**There is one real structure on the web side, a different one on the phone, and a third, smaller one in the desktop tray. They are joined only by the box's app list and by the shared SDK and tokens, not by a common app format.**

- **Web (dashboard) has a genuine one-file-per-screen registry.** A screen is one `screen.ts` file, found at build time by a glob, and routes, dock, launcher, roles and Spaces panels all read it. `dashboard/src/screens/registry.ts:8`, `dashboard/src/screens/types.ts:11-46`, `dashboard/src/shell/wm/ScreenRoutes.tsx:19-33`. 57 such files exist.
- **The box has a second, separate registry: 43 `manifest.yaml` files** (`core/onemind_core/builtin_apps/<id>/manifest.yaml`, schema `core/onemind_core/builtin_apps/onemind.builtin-app.schema.json:7-27`). It carries name, icon, colour, route, panels, CLI group, MCP tools, NATS subjects, roles. It says nothing about how to draw the screen.
- **The two registries are matched by an id convention, not by a link.** About 25 ids match. 33 dashboard screens have no manifest (Map, Nodes, Plugins, Spaces, Stop, Work, World, and more). 18 manifests have no registered screen (notes, calendar, contacts, mail, messages, weather, ...); those are drawn by a generic fallback (`dashboard/src/pages/AppRoute.tsx:36-58`). Measured by comparing folder names with manifest folder names.
- **The phone shares no screen code with the dashboard.** It is React Native with a hand-written navigator (`mobile/App.tsx:266-300`, `mobile/src/nav.ts:23-63`). It shares the generated SDK (path alias, `mobile/tsconfig.json:7`), the colour tokens (a generated copy, `mobile/scripts/sync-tokens.mjs:8`) and a few copied files (`risk.ts` is byte-identical in both, checked with `diff`).
- **The desktop app is not a third screen set for apps.** The tray popover is plain HTML and JS with no bundler (`desktop/src/app.js`, 1539 lines); the "hub window" just shows the box's own dashboard through a pinned connection (`desktop/src-tauri/src/hub.rs:1-26`). On the box's own screen the shell is Chromium in a kiosk under cage, or labwc for the full desktop (`os/boards/x86_64-efi/packages-debian.txt:9-11`); Debian 13 has `chromium` 156, `cage` 0.2.0, `labwc` 0.8.3 and `libwebkit2gtk-4.1-0` 2.52.6 (checked with the package index tool).
- **Plugin extension points are declared, not rendered.** The Plugins page lists five places a plugin may add UI (`dashboard/src/pages/Plugins.tsx:22-28`), but no client draws a plugin's Home tile, Dock item, Map layer or Settings panel (grep finds the slot names only in `Plugins.tsx` and its tests), and there is no sandboxed plugin frame.

Plain words: for the web, "add an app" is nearly one file. For the phone it is five or six hand edits. For an outsider's plugin there is no screen door yet. The pieces to build one base already exist (the screen registry, the manifest schema, the generic records screen, deep links, the SDK); they are not yet one thing.

Terms: **registry** = a list the shell reads instead of hard-coded menus. **Manifest** = a small file describing an app. **Slot** = a named place in OneMind's UI where a plugin may show something. **Space** = a saved desktop layout of panels. **Kit** = today, a Space preset (see 5).

## 2. Building blocks that exist

| Name | What it does | File paths | Used by |
|---|---|---|---|
| Screen registry | One `screen.ts` per screen: id, path, title, icon, section, order, dock slot, Pro flag, lazy `load` | `dashboard/src/screens/*/screen.ts`, `registry.ts`, `types.ts` | Routes, dock, Launchpad, sidebar, role gate, Spaces panels |
| Settings-page registry | One file per Settings sub-page, keyed by a `@onemind/ui` section id | `dashboard/src/screens/settings-pages/*.ts` (29) | Settings screen |
| Route builder and window manager | Builds routes from the registry, lazy chunk per screen, Pro/Owner guards | `dashboard/src/shell/wm/ScreenRoutes.tsx` | Every web screen, also windows inside Spaces |
| Shell | Dock, Launchpad, run bar, status strip, lock, kiosk keyboard | `dashboard/src/shell/` (`DesktopShell.tsx`, `Shell.tsx`, `SpacesDock.tsx`) | Web, desktop hub window, kiosk |
| Built-in app registry (box) | 43 manifests; served at `GET /v1/builtin-apps`, filtered by account | `core/onemind_core/builtin_apps/*/manifest.yaml`; client `dashboard/src/apps/registry.ts:18-26` | Dashboard, phone launcher, CLI, agents |
| Generic records screen | List, search, create, edit, history, change requests for apps whose state is `records` (8 apps), with a presentation hook object | `dashboard/src/apps/BuiltinAppScreen.tsx:19-73`, `apps/*/presentation.tsx` (found by glob, `AppRoute.tsx:21`) | Notes, Calendar, Contacts, Mail, Messages, Boards, Recorder, Wellness, Legacy saved |
| Phone records screen | Same idea in React Native | `mobile/src/apps/records/RecordsApp.tsx` (219 lines), `mobile/src/sync/SyncedRecords` | Same apps on the phone, reads a local copy when sync is ready |
| Gateway client (generated) | Typed SDK client with step-up, verification and box-code handlers, shared transport (retry, coalescing, protocol check) | `dashboard/src/lib/gateway.ts:16-25`; guard test `dashboard/src/noOwnClient.test.ts:11` | 127 dashboard files use `useGateway` |
| Gateway client (hand-written) | Older `HttpApi` plus mock and fixtures, `useSignedIn().api` | `dashboard/src/api/client.ts` (844 lines), `mock.ts`, `fixtures.ts`, `wiring.ts` | Home, Market, Plugins, older pages |
| Data hooks | `usePoll` (interval fetch, keep stale data with error, sign out on 401) and `HubProvider` (one shared poll of instance, nodes, apps, actions) | `dashboard/src/lib/hooks.ts:31`, `dashboard/src/data/hub.tsx:67-80` | 194 files use `usePoll` |
| Page parts | `Load`, `useRun`, `useBusy`, `TextField` | `dashboard/src/pages/parts` | Most pages |
| Design system | Tokens (`tokens.ts` to `tokens.css`), 25+ components, plus domain modules: home, store, settings, shell, backups, network, secrets, customize | `ui/src/` (`index.ts`, `tokens/`, `components/`) | Dashboard (compiled from source by alias) |
| Tokens, copied | Generated TS for the phone; checked CSS copy for the desktop; generated brand CSS for web | `mobile/src/ui/tokens.generated.ts`, `desktop/src/tokens.css` (`desktop/tools/tokens.mjs`), `dashboard/src/brand.generated.css` | Phone, tray, web |
| Phone UI kit | Own components: Screen, H1, P, Loading, atlas, TwoPane, HoldButton | `mobile/src/ui/bits.tsx`, `atlas.tsx`, `TwoPane.tsx` | All phone screens |
| Phone navigation | 6 tabs plus about 45 stack screens, typed params | `mobile/App.tsx:164-177,266-300`, `mobile/src/nav.ts` | Phone |
| Phone launcher tables | Filing of each app into a group, which apps open natively, which tab or screen each opens | `mobile/src/apps/launcherModel.ts:19-27,46-50`, `launcher.ts:6-16` | Phone Apps tab |
| Deep links | `onemind://app/<id>/<route>` = web path `/apps/<id>/<route>` | `dashboard/src/lib/appLinks.ts`, desktop `deeplink.rs` | Web, phone, desktop, notifications |
| Spaces | A person's saved layouts (5 layouts, up to 4 panels, tabs per panel, wallpaper), stored on the box (`sdk.me.spaces`) | `dashboard/src/shell/spaces/` | Web desktop; phone has its own copy of the layout rules (`mobile/src/spaces/model.ts:19-25`) |
| Space kits | 11 built-in presets plus export and import of a kit file | `dashboard/src/shell/spaces/kits.ts:15-27`, `kitFile.ts` | Spaces picker, first run |
| Plugin slot listing | Five slots shown with approve/restart controls | `dashboard/src/pages/Plugins.tsx:22-28`, `PluginDetail.tsx` | Plugins screen only |
| Tray popover | Vanilla JS: status, approvals, manage, bar | `desktop/src/app.js`, `bar.js`, `src-tauri/src/*.rs` (50 commands in `lib.rs`) | Mac, Windows, Linux tray |
| Mac Finder location | Swift File Provider spike | `desktop-mac/` | Files only |
| i18n | Locale provider and strings | `dashboard/src/i18n/` only; no i18n module found under `mobile/src` | Web |

## 3. Patterns that repeat

1. **One file registers a screen.** `screens/<id>/screen.ts` with `load: () => import(...)`, enforced by `screens/registry.test.ts` (duplicate id or path, folder name equals id, missing field). Examples: `screens/files/screen.ts:4-15`, `screens/map/screen.ts:6-10`, `screens/tak/screen.ts:4-8`. This is the best candidate for the base.
2. **The box's list is the app directory on every client.** Dashboard `apps/registry.ts:19-26`, phone `launcherModel.ts:3-5` ("everything shown comes from the box's registry"). A test makes the phone file every manifest in a group and carry every icon (`mobile/src/apps/launcherRegistry.test.js:13-24`), so drift is caught, not prevented.
3. **Generic screen plus presentation hooks.** `BuiltinRecordPresentation` (`BuiltinAppScreen.tsx:19-42`): a record app supplies `List`, `subtitle`, `badge`, `empty`, `Detail`, `encodeBody` and gets search, create, history, request-for-approval for free. Same idea on the phone with `Records`.
4. **Components never fetch** (`ui/README.md:34`): the page fetches, maps, passes props. Domain widgets in `ui/` take a `now` from the hub clock.
5. **Honest empty states.** `EmptyState`, `StateView`, "unavailable on this hub" (`BuiltinAppScreen.tsx:55-60`); matches the real-data-only rule.
6. **Writes are requests.** Records and machine changes go through `requestRecordChange` or `hub.request`, which wait in Approvals (`apps/registry.ts:72-77`, `data/hub.tsx:46-47`).
7. **Pro and Owner guards by flag.** `pro: true` in `screen.ts`; `OwnerOnly` for `extra` paths (`ScreenRoutes.tsx:22-26`).
8. **Tests beside code, axe checks on screens**, plus drift tests (tokens in `mobile/src/ui/tokens.test.js`, `desktop` `check:ui`).

## 4. One-off solutions (the exceptions)

- **Per-app `if` chain in the web fallback** (`AppRoute.tsx:42-54`): find, weather, calculator, clock, media, calls and nearby are wired by id.
- **Same chain on the phone** (`mobile/src/apps/BuiltinAppScreen.tsx:40-56`), 17 branches.
- **Calls needs a fresh document load** to scope camera permission (`AppRoute.tsx:48-52`), unlike every other screen.
- **Hard-coded panel names** for TAK in Spaces: `cloudtak` and `tak-server` are special-cased (`SpacesWorkspace.tsx:23-26`) and are not screen ids.
- **Raw `fetch` outside the shared client** in four places: `pages/ContactSide.tsx:173`, `pages/Photos.tsx:44`, `pages/troubleshoot/LogViewer.tsx:53`, `pages/map/useAssetStream.ts:54`. A test forbids private SDK clients but not raw fetch.
- **Map, Files and Legacy each carry their own folder layout and CSS** (`pages/map/`, `pages/files/` + `files/api.ts`, `pages/legacy/` + `apps/legacy/`).
- **Popover UI outside React** (`desktop/src/app.js`), with its own render code and token copy.
- **Phone home-screen widgets, quick actions and status surfaces** have their own registry (`mobile/src/surfaces/registry.ts:19-32`), separate from apps.

## 5. The Spaces and kits direction (what is built, what is only planned)

- **Built:** Spaces desktop is the default on a real hub. A Space is a layout name plus up to four panels, each panel a tab list of screen ids (`shell/spaces/model.ts:14-23`). Panels reuse the screen registry (`panelScreen`, `model.ts:5`), so any registered screen can be a panel. Layout is stored on the box and follows the person. Space kits are presets of layout, wallpaper and panels (`kits.ts:15-27`) and can be exported as a file (`kitFile.ts`).
- **Gap 1:** several kit panels name things that are not screen ids (`notes`, `calendar`, `rooms`, `projects`, `wellness`, `cloudtak`, `tak-server`); they get a made-up title, and those without a registered screen resolve only through the `/apps/:id` fallback.
- **Gap 2:** "Market kits" (a bundle of apps installed together, `docs/leap/ROADMAP.md:27`) is a different thing from "Space kits" and is not built. Two meanings of "kit" need one word each in the base.
- **Direction from docs:** labwc plus the Spaces shell stays the desktop; KDE Plasma only as an optional kit (`docs/leap/ROADMAP.md:35,42`).

## 6. What an author touches today to add one feature end to end

For a new native app "Foo", in this order (each line is a separate place, minimum case):

1. **Box module and manifest:** `core/onemind_core/<foo>/` (routes, models) and `core/onemind_core/builtin_apps/foo/manifest.yaml`. State `records` gives the generic screen for free.
2. **API contract:** `make -C sdk gen` and commit `sdk/openapi/onemind-v1.json` (SDK code is not committed).
3. **CLI group:** Go code under `cmd/onemind/cli/`; manifest `cli_group` must name it. `builtin_records.go` covers record apps generically.
4. **MCP tools:** `mcp_tools` in the manifest (only for `existing` apps) and the gateway's MCP surface.
5. **Dashboard screen:** `dashboard/src/pages/Foo.tsx` plus `dashboard/src/screens/foo/screen.ts`. For a records app instead: `dashboard/src/apps/foo/presentation.tsx` only.
6. **Dashboard special case, only if custom:** add a branch in `AppRoute.tsx:42-54`.
7. **Dashboard data:** call through `useGateway` and `usePoll`; mock mode needs `api/mock.ts` and `fixtures.ts` if the older client is used.
8. **Phone:** a screen in `mobile/src/screens/`, a type in `nav.ts` `RootParams`, a `Stack.Screen` in `App.tsx`, a group in `launcherModel.ts` `FILED`, an entry in `NATIVE_EXISTING`, a row in `launcher.ts`, a branch in `mobile/src/apps/BuiltinAppScreen.tsx`, and an icon path in `appIconPaths.ts` (a test fails without it).
9. **Desktop tray:** nothing, unless it needs a tray view (then `app.js` plus a Rust command).
10. **Housekeeping:** `changes/<branch>.md` fragment, tests in every tree, spec doc, sovereignty answers.

Rough count: 10 to 14 touch points across 5 trees; 5 to 6 are hand-kept lists on the phone. The web side and the box side are the cheap part.

## 7. Extension points: existing and planned

| Point | State | Evidence |
|---|---|---|
| Screen registry glob (web) | **Exists**, build-time only: an outsider cannot add a screen without rebuilding the dashboard | `registry.ts:8` |
| Settings page registry | **Exists**, same limit; ids must be a `@onemind/ui` section | `screens/types.ts:48-56` |
| Built-in manifest schema | **Exists** for box-side facts (roles, MCP, NATS, moments); no UI entry point | schema `:7-27` |
| Records presentation hooks | **Exists**, in-tree only | `BuiltinAppScreen.tsx:19-42` |
| Deep link scheme | **Exists** | `lib/appLinks.ts` |
| Five plugin slots | **Declared, not rendered** by clients | `Plugins.tsx:22-28` |
| Typed widgets X2 and settings schema X4 | **Design only**: "Nothing here is in the schema yet" | `docs/design/PLUGIN-UI.md` lines 3-4 |
| Sandboxed plugin frame X3 | **Design only**; no plugin iframe in dashboard (only Files preview and Browser) | `PLUGIN-UI.md`, `docs/leap/dev/PLUGIN-SDK.md` goal G3 |
| Screen schema and phone renderer F2/F3 (#641, #642) | **Planned, "claimed, not built"**; D-035 limits it to simple screens | `docs/design/ONEMIND-APPS.md` section 3 table |
| App template F5 (`onemind app new --builtin`) | **Planned**; Reminders is the reference app, in unmerged PR #1299 | `docs/apps/README.md` section 1 |
| Shared app kit `clients/<id>/` (logic with no UI, used by web and phone) | **Proposed layout**; folder does not exist | `ONEMIND-APPS.md` section 5 |
| D-039: community apps are plugins using the same doors as ours | **Locked decision** | `docs/DECISIONS.md` D-039 |

No conflict with locked decisions found; D-003 (one app shell with modules), D-035 (every app on every platform, API, CLI, MCP) and D-039 all point at the base the founder described. Two docs are out of date and should be flagged, not edited here: `dashboard/README.md:91-96` (says `App.tsx` builds routes, and names a `coming` field that `screens/types.ts:49-55` does not have) and `ui/README.md:47-50` (lists form inputs, tabs, command palette as "planned" though a palette exists, `ui/src/shell/CommandPalette.tsx`).

## 8. The 8 biggest inconsistencies between apps

1. **Two registries, two id spaces.** Screens (`screens/*`) and manifests (`builtin_apps/*`) disagree: Map is screen `map` but manifest `onemap`; 33 screens have no manifest; 18 manifests have no screen. Nothing says which wins.
2. **Dashboard and phone register apps in unrelated ways.** Glob registry on the web; a hand-edited stack, tab list, group table and "opens natively" set on the phone (`App.tsx:266-300`, `launcherModel.ts:19-50`). A new app can exist on one and silently be missing from the other.
3. **Code copied between surfaces.** `risk.ts` identical, `time.ts`, `protocol.ts`, `uuid.ts` and `webauthn.ts` nearly the same in both; two API clients (844 and 1504 lines); two Spaces layout tables; no shared logic package (`clients/<id>/` is only proposed).
4. **Two data stacks inside the dashboard.** Generated SDK through `useGateway` (127 files) versus the hand-written `HttpApi` with mock and fixtures, plus four raw `fetch` calls. Errors, retries and step-up behave the same only on the first.
5. **Three ways to put a screen on the web.** A `screen.ts` page, a `presentation.tsx` over the generic records screen, or a branch in the `AppRoute` chain. The same app family (TAK: `screens/tak` hidden, `apps/tak/Tak.tsx`, manifest `tak`, phone `TakApp`) lives in four places.
6. **Page structure is a convention, not a contract.** `PageHeader`, `Load`, `StateView`, `EmptyState` are common but optional; apps carry their own CSS (30 CSS files in the dashboard); there is no required skeleton (header, states, empty text, "equivalent command") that the registry or a test checks.
7. **The design system is not one thing across surfaces.** `ui/` components are web-only; the phone rebuilds them (`mobile/src/ui/`), the tray uses raw CSS plus copied tokens. Some `ui/` domain modules have no consumer (`BackupsOverview`, `RestoreDialog` appear nowhere outside `ui/`; the dashboard built its own `pages/backups/`).
8. **Extension points promise more than clients deliver.** Plugin slots and Space kit panel ids (`notes`, `calendar`, `cloudtak`, `rooms`) name places that most clients cannot draw; "kit" means a layout preset in Spaces and a bundle of apps in the roadmap.

## 9. What this means for the base (inputs for the designers, no decision made)

- **Keep:** the one-file screen registry, the box manifest, the records presentation pattern, deep links, `useGateway`, tokens as one source. They already match "one structure for every app".
- **Join, do not add:** make the manifest the single list of apps and have every client read it, with the web `screen.ts` fields (dock, order, Pro, hue) as its UI half. Then a plugin author fills the same file.
- **Unify first on the contract, not the pixels:** web and phone cannot share React components, but they can share the manifest, the screen contract (header, states, empty text, command line, request-for-approval) and a logic package.
- **Close the plugin gap before promising it:** render the five slots and the sandboxed frame once, in the dashboard, before outsiders are told the base exists.
- **Debian-native angle:** the on-box shell already uses Debian's `cage`, `labwc` and `chromium`; nothing in the front-end slice needs a custom engine for that part.
