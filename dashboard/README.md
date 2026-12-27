<!-- SPDX-License-Identifier: Apache-2.0 -->
# OneMind dashboard (v2)

The web screen you open to see and control your OneMind: a Home launcher, the Market, your
installed apps, the Approvals queue, Activity, Nodes and Settings. It is a React + TypeScript
single-page app built with Vite, drawn entirely with the design system **`@onemind/ui`** (`ui/` in
this repo: shell, home, store, settings, customize). The hub's gateway (`core/`) serves the built
files from `dashboard/dist` at `/` (contract §3 "Static").

**Build steps:** brief 30 **B11 · Dashboard MVP** (v0, PR #8), then **CORE-DASH-2** (move the
screens onto `@onemind/ui`, `docs/leap/core/DASHBOARD.md` §7) with parts of CORE-DASH-1/4/8, against
the binding contract [`sdk/contracts/poc-v0.md`](../sdk/contracts/poc-v0.md) §2, §3, §5, §11.4.
Fixes design CRITIQUE #19–#26 (`docs/design/CRITIQUE.md`).

## What changed in v2 (plain English)

- **One design system.** Every screen is a `@onemind/ui` component; the dashboard only fetches data,
  maps it (`src/data/adapters.ts`) and handles clicks. Light and dark themes, accent, wallpaper and
  density come from Settings → Appearance and are saved **per person** in this browser.
- **One poll of the hub** (`src/data/hub.tsx`) feeds every screen, the bell, the palette and the
  jobs tray, so they always agree. While a request is moving, it is polled every 2 s
  (`GET /v1/actions/{id}`), which is the live install progress.
- **Honest about what the hub cannot do yet.** Widgets and settings whose API is not on `main`
  (backups, updates, mesh, people, tokens, notification routes, logs, restart/stop/update) say which
  work stream brings them and send nothing. Activity says it is built from actions, not the
  hash-chained audit log. Nothing is invented to fill a card.
- **`@onemind/ui` is compiled from source** (`../ui/src`, a Vite and TypeScript alias), so there is
  no separate ui build or publish step yet; React is resolved once, from `dashboard/node_modules`.
  `deploy/install.sh` copies `ui/src` next to the dashboard for the on-box build.

## How to run

Needs Node.js 20.19+ (v2 tested with Node 26.13.0, npm 11.20.0 on macOS arm64).

```sh
cd dashboard
npm ci

# Demo with made-up data, no hub needed:
npm run dev:mock            # http://localhost:5173, sign in with owner-demo / agent-demo / adult-demo

# Against a real gateway on :8080 (dev server proxies /v1 and /healthz to it):
npm run dev
# Against the lab box (pin its CA once; docs/learning/lab-live-loop.md):
ONEMIND_DEV_HUB=https://<lab-box-address> npm run dev:hub-pin
ONEMIND_DEV_HUB=https://<lab-box-address> npm run dev

# What the gateway serves:
npm run build               # → dashboard/dist
npm run build:mock && npm run preview   # the built demo on http://localhost:4173

npm test                    # vitest + Testing Library + axe-core (no ui install needed)
npm run lint                # eslint, 0 warnings allowed
npm run typecheck           # tsc --noEmit
```

`VITE_MOCK=1` is read at **build** time, so a mock build and a real build are different bundles.

## Layout

| Path | What |
|---|---|
| `src/api/` | Contract types, `HttpApi` (bearer token, §3 errors → `ApiError`, hub clock from `Date`), `MockApi` + fixtures for `VITE_MOCK=1` (10 apps incl. legacy category slugs; the noop executor steps every 1.5 s in the demo) |
| `src/data/adapters.ts` | Pure mappings: catalog → Market/Home/Installed, actions → approvals, progress, notifications, activity; TAXONOMY legacy slugs |
| `src/data/hub.tsx` | Shared poll of `/v1/instance`, `/v1/nodes`, `/v1/apps`, `/v1/actions`; `request` (idempotency key per app until a definite answer) and `decide` |
| `src/data/prefs.ts` | Per-person localStorage (appearance, Home layout, read notifications, recent commands). The slot is the principal id, or on a v0 gateway (no `GET /v1/me`) a short fingerprint of the token. A hub copy is not in §12; the switch to it waits behind a PROPOSED `me.preferences` feature |
| `src/shell/` | `AppShell`, ⌘K palette, notification bell (fed by actions until the notifications API), jobs tray; ui hash links → routes |
| `src/screens/` | The screen registry: one `screen.ts` per screen, one file per Settings sub-page, `registry.ts` that reads them |
| `src/pages/` | Home, Market (+ app page), Installed (+ manage), Approvals, Activity, Fabric, Settings, Sign-in |
| `src/*.test.ts(x)` | vitest: adapters, routes, API client, mock rules, every screen with axe (63 tests) |

## How to add a screen: one file, no shared lists

Create `src/screens/<id>/screen.ts` (the folder name is the id) and nothing else shared:

```ts
import type { ScreenDef } from '../types';
const screen: ScreenDef = {
  id: 'photos', path: '/photos', title: 'Photos', icon: 'apps',
  section: 'Your box',            // 'primary' | 'Your box' | 'System' (sidebar group and Launchpad section)
  order: 75,                      // position among screens; the existing ones step by 10
  hue: ['#6d84ff', '#3340c4'],    // dock and Launchpad tile gradient
  // dock: 7,                     // only to put it in the dock; omit and it lives in Launchpad
  // pro: true,                   // owners and adults only (guarded by ProOnly, hidden from guests)
  load: () => import('../../pages/Photos').then((m) => ({ default: m.Photos })),
  // partOf: 'files', hidden: true, // one page of another app: same window, name and tile, its own address and `pro` gate
  // words: ['pictures'],         // more words that find it
  // extra: [{ path: '/photos/:albumId' }], redirects: [{ from: '/old', to: '/photos' }],
};
export default screen;
```

`src/screens/registry.ts` finds every `screen.ts` with `import.meta.glob`; `App.tsx` builds the
routes, `Shell.tsx` the sidebar and Launchpad, `roles.ts` the Pro set and `DesktopShell.tsx` the dock
and tile colours from it. A Settings sub-page is likewise one file, `src/screens/settings-pages/<id>.ts`
(`load` for a page this hub serves, `coming` for the work stream that brings it); the id must be a
`@onemind/ui` settings section. `src/screens/registry.test.ts` fails when a field is missing, an id
or a path is claimed twice, or a folder name differs from its id. Pages load lazily, one chunk each.

Routes: `/`, `/market`, `/market/<app>`, `/installed`, `/installed/<app>`, `/approvals?highlight=<id>`,
`/activity`, `/nodes`, `/settings/<section>`.

## Fabric: one app for everything that belongs to this OneMind

`/fabric` is one window with a side list (`src/pages/fabric/app/`). `parts.ts` is the list: what each part is called, who
may open it, and which old address leads to it. The pages are the ones that were there before; `/nodes`, `/machines`,
`/devices`, `/onefleet`, `/control-hub`, `/add-machine` and `/migrate` keep working and open their part, because each is
still a screen of its own with `partOf: 'fabric'`. So a permission is never moved by moving a page.

- **Overview** counts what `GET /v1/fleet` says joined, on a map or in a list. The hub's own web app is in that answer
  too; it is part of the hub, so it is not counted (`isHubsOwn` in `pages/OneFleet.tsx`). "Not heard from yet" is said
  only of things that should report; the hub never says how a browser is.
- **A thing's page** (`/fabric/joined/<id>`) shows what the hub knows and only the actions the hub offers for it.
- **Messages** reads what NATS says about itself (`GET /v1/engine`). Nothing can be changed there.
- **Add** is one page for a computer, a virtual machine, a phone, a device or an old cluster, each with the way it had.

## What a window is called
Every app opens at `/apps/<id>`, and to the router that is one screen, titled "App". So a window never uses the
screen's title directly: `src/shell/windowIdentity.tsx` has one function, `identifyWindow`, that turns an address into
a name and an icon. The title bar, the window menu, the dock, the "Closed ... to make room" message and a panel that is
taken out into a window all ask it. For an app it looks in the two lists the hub already filters for this person
(built-in apps, then Market apps), in the same order as the app page. The classic desktop asks for the
built-in list only while an app window is open. Until the names are loaded the name is empty; an app
that is in neither reads "App not found", so the name of an app someone may not see is never shown.

## On the box's own screen

At the screen of the box itself the dock has a Browser and the box's own Terminal, the Apps list a group "On this
computer", and the bar the network and the battery. `src/shell/boxScreen.tsx` asks the hub whether this page is on that
screen (`GET /v1/instance/screen`) and opens the programs; `useBoxScreen()` is undefined everywhere else and until the
hub has answered, so nothing else may decide it, least of all the address. How a press reaches the screen:
[docs/learning/box-screen-programs.md](../docs/learning/box-screen-programs.md).

A pin that is added to the dock after people have arranged theirs goes into `LATER_PINS` (`src/shell/dockPrefs.ts`):
it appears at the end of an arranged dock and stays away once the person has removed it.

## The desktop comes first

A Space of the kind "desktop" is the wallpaper, the dock and the windows a person opened, nothing else. A new person
starts in the one the hub hands out, "Desktop" (`DESKTOP_ID` in `src/shell/spaces/model.ts`). It can be changed, not
removed. The dashboard never makes this Space up: a hub that does not have it yet shows its own list, as before. The
Spaces that came with every account and are only a page (Overview, Home, System, Health, Apps) are left out of the menu
while nobody changed them; `src/shell/spaces/shownSpaces.ts` says exactly which, and they stay in the saved document.

**Windows** are solid, so what lies behind never mixes with what a person reads. A window is pulled by any free place of
its title bar and resized at every side and corner. `src/shell/wm/geometry.ts` holds the sums: a window can go partly off
the screen, but its title bar can always be reached.

## The one bar

There is one bar at the top (`src/shell/PreviewMenuBar.tsx`). Left: the OneMind menu, the name of the Space, the app in
front. Right: how the box is, the control centre, STOP, and the clock.

- **Everything is a button with a panel under it.** `src/shell/bar/barItem.tsx` is the one rule for all of them: one
  panel at a time, the pointer or the left and right arrow keys open the next one, Esc closes and gives the focus back.
- **What the box cannot do yet is drawn, but switched off,** with "Not connected yet". `src/shell/bar/controls.ts` is
  the one list. The change that brings a control to the hub fills in its `connect` there and touches nothing else.
- **The name of the Space is a menu:** every Space with its shortcut, New Space, and "Edit this Space" with its name,
  picture, layout and saved layouts. `src/shell/spaces/SpaceMenu.tsx` is the menu; `SpacesWorkspace.tsx` decides what is in it.
- **Why that menu works while an app is in front.** The Space's page is then locked (`inert`), so nothing on it can be
  clicked. The Space draws its name, its menu and its messages somewhere else: into two places the desktop frame
  keeps for it, in the bar and right under it. What you choose acts on the Space behind; the app stays open. A saved
  layout is the exception it always was: it brings back the windows it was saved with.
- **Saving is quiet.** A screen reader hears every step. The eye sees "Saving…" only when the hub takes longer than a
  second. When the hub refuses, the name turns red with a mark, a line under the bar says why, and the menu starts
  with "Try again" and "Reload from hub".
- **When the bar is full** the Space's name gets shorter first. STOP, the clock with what needs you, and the app's name
  keep their size. On a phone the panels are a sheet under the bar and STOP leads to the Stop page.
  `ui/test/e2e/preview-menu-bar.spec.ts` and `tests/e2e/specs/03e-one-bar.spec.ts` measure this in a real browser.

**STOP** opens a list: AI agents, apps, virtual machines, things that move, waiting requests, for how long, and one
button that sends all of it at once (`src/shell/stop/useStops.ts`). They are the same calls as on the Stop page. A line
says "stopped" only when the hub confirmed that very part. Resume asks first. Signing out sessions, taking back tokens
and cutting the network stay on the Stop page, because Resume does not bring them back.

**Lock and Switch person** are the same lock: the page forgets its sign-in and the hub is told to end it. Switch person
only starts at the sign-in for somebody else.

## A page fits its window

A page asks how wide its own window is, not how wide the screen is. So the same page can stand in three columns in a
large window and in one column in a small one, on the same screen. The browser does this by itself, without a script; it
is called a container query.

- **Who tells the page.** Five places carry the name `om-page`: a window, a panel of a Space, the desktop layer, the
  Console view and a panel on a display. In a page's CSS write `@container om-page (max-width: 720px)`, not `@media`,
  and `cqw` or `cqh` instead of `vw` or `vh`. The number is the room inside the padding, not the outer size.
- **A list beside the page** moves above it in a narrow window. If it is so long that it would push the page's heading
  out of view, fold it behind one button, as `MarketSidebar.tsx` does.
- **What stays on the screen's width:** the frame around the pages (bar, dock, side menu) and full-screen pages such as
  sign-in. The note beside `.om-main` in `ui/src/styles/components.css` says which is which.
- **A wide table** goes into `TableScroll` from `@onemind/ui`: it scrolls inside itself, with the keyboard too.
- **No `position: fixed` inside a page.** Some browsers then measure it from the page and not from the screen. Draw it
  into `<body>` with a portal, as a dialog does.
- **The test** is `ui/test/e2e/pages-fit.spec.ts`. It opens every page and pulls its window from 1600 to 480 px. A new
  page needs one line there, or the test fails.

## A field needs no class

Write a plain `<input>`, `<select>` or `<textarea>` with a label. It gets the height, edge, letters and focus ring of
every other field, in both themes, from `ui/src/styles/fields.css`.

- **How it works.** The rules there name the elements themselves and stand in `:where()`, which gives them no weight.
  So any rule of your page wins, and a special field (a search bar, a sign-in code) keeps its own drawing.
- **In your page's CSS** write only what is different, most often a width. Do not repeat the edge or the height.
- **Wrong answers:** set `aria-invalid` and say in words beside the field what is wrong. The red edge and the sign come
  by themselves.
- **The test** is `ui/test/e2e/fields.spec.ts`. It opens every page in a real browser and names the field that looks
  otherwise.

## Roles in the UI

- **owner**: can request installs and approve or deny.
- **agent**: can request, but approve/deny buttons are disabled (the gateway also returns 403).
- **adult / guest**: can look; request and approve buttons are disabled.

Against a real gateway the UI cannot know your role in advance (see gaps). It leaves the buttons
on, the gateway enforces owner-only, and after a `403 permission_denied` the buttons switch off.
The gateway is the security boundary; the UI only avoids offering what will be refused.

## How opening an app works

An installed app opens at its own name below the box's name, `<app>.<box>.local`, behind the OneMind sign-in, never at a raw port.
An IP address or a public name has no names below it, so from there the app cannot open. One function gives the answer,
`appOpening` in `src/data/adapters.ts`, and one hook carries it out, `useOpenApp` in `src/lib/appOpener.tsx`:

| Answer | What the person gets |
|---|---|
| `here` | the app in a new tab, after the app sign-in |
| `window` | a browser app in its OneMind window |
| `elsewhere` | the reason, a link to the same app on the box's own name (from `GET /v1/instance/address`), and the help page `/help/box-name` |
| `own-screen` | the reason (the page runs on `localhost`) |
| `not-running`, `no-page` | the app's page in OneMind, with the reason on its card |

A new list of installed apps filters with `onBox` (stopped apps count as installed) and opens with `useOpenApp().open(app)`.
Do not call `openUrl` in a screen: it returns nothing for half of the cases above.

## v0 shortcuts (from the contract, listed as required)

- **Auth is a static bearer token** typed into a sign-in field (contract "Deliberate v0 shortcuts").
  Owner passkeys, the recovery-kit step and Kanidm (BD-03) come later.
- **Mock mode** uses fixtures that match §2–§4; it runs the `noop` executor path instantly.
- Nodes publish straight to the hub's NATS (no leaf nodes), so the dashboard just reads `/v1/nodes`.

## Known gaps (each waits on a stream or a contract route)

- **No "who am I" route.** Against a real gateway the UI learns the role only from a 403 (§12 adds `GET /v1/me`).
- **No plan preview or passkey** on approvals: the card says so (§12.3 CORE-SEC-2, §12.4 CORE-SANDBOX).
- **Removal and data.** The v0 executor deletes the app's namespace on `app.remove`; data survives
  only where the storage class retains released volumes. The UI says this. Guaranteed keep-data
  removal (`delete_data: false`) is §12.5 and needs the gateway stream.
- **Install progress** is the action state only (approved → applying → done); the executor reports
  no steps or health in v0. "Installed" is shown, never "Running".
- **No placement plan:** the install review skips the node step and says the hub picks the node.
- **Open** works on a page served by a `.local` name (see "How opening an app works"). On the box's own screen (`localhost`) apps do not open yet.
- **Notifications** are derived from actions and offline nodes; read state is per person, in this browser only.
- **Bundle size** is ~530 kB (168 kB gzip) in one chunk; route-level code splitting is a follow-up.
- Colour contrast is not measurable in jsdom (axe's `color-contrast` is off in unit tests); the ui
  package tests token contrast in both themes.

## Design

Original look built on `@onemind/ui`. No assets or code were copied from umbrelOS (PolyForm
Noncommercial) or any other product.
