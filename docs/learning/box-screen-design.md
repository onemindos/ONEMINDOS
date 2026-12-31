<!-- SPDX-License-Identifier: Apache-2.0 -->
# The box's screen: the dashboard always appears on the right screen

Issue #2347 (design), #1952 (the Latitude bug), #2339 (part 1: a closed lid turns the built-in panel off).
Founder, 2026-12-12: the screen must be designed properly, not quick-fixed.

## Words used here

- **Output**: one screen as the compositor sees it, named after its connector: `eDP-1` (a laptop or all-in-one's
  built-in panel; older ones are `LVDS-1`, tablets `DSI-1`), `HDMI-A-1`, `DP-2`.
- **Compositor**: the program that draws windows on the outputs. OneMind uses two, both built on wlroots:
  **labwc** for the PC desktop and **cage** for kiosk mode (one app, full screen).
- **Output layout**: one big coordinate plane on which every enabled output sits at a position (`0,0`,
  `1920,0`, ...). The pointer moves on this plane; a window belongs to the output under it.
- **wlr-output-management**: the Wayland protocol a program uses to turn outputs on and off and move them on the
  layout. `wlr-randr` (Debian package) speaks it; labwc and cage both implement it.
- **Main screen**: the one output where the dashboard, the setup code, the claim card and sign-in appear.

## What went wrong

Tested on the Latitude 5540 (2026-12-12, AMT KVM): with the lid closed, `wlr-randr` showed `eDP-1` enabled at `0,0`
and `HDMI-A-1` at `1920,0`. The dashboard and claim card were on the dark panel; the monitor showed only the bar.

Read from code (Debian 13 ships labwc 0.8.3 and cage 0.2.0):

- wlroots does not read the lid switch, so nothing turns the closed panel off (#2339 now does).
- labwc places each new window on `output_nearest_to_cursor()`
  ([labwc 0.8.3 src/xdg.c](https://github.com/labwc/labwc/blob/0.8.3/src/xdg.c)). The wlroots cursor starts at
  `0,0`, and outputs are added to the layout left to right in the order the kernel lists them, so the built-in
  panel usually wins.
- labwc keeps a window on its output when outputs move, and moves it only when its output goes away
  ([labwc 0.8.3 src/view.c](https://github.com/labwc/labwc/blob/0.8.3/src/view.c), `view_adjust_for_layout_change`).
- cage sizes its one window to the bounding box of the **whole** layout
  ([cage v0.2.0 view.c](https://github.com/cage-kiosk/cage/blob/v0.2.0/view.c), `view_position` and
  `view_maximize`), so with two screens on, the kiosk dashboard is stretched across both. Its `-m last` option uses
  only the last monitor plugged in ([cage(1)](https://github.com/cage-kiosk/cage/blob/v0.2.0/cage.1.scd)), which is
  not a rule a person can predict.
- The kiosk launcher waits up to 60 s for `/healthz`, then opens `localhost:8080` once
  (`os/rootfs/layers/onemind/usr/lib/onemind/onemind_kiosk.py`, `wait_for_gateway` and `main`). If the gateway is
  slower, Chromium shows its error page and nothing reloads it: the all-in-one's blank "localhost" page.

## How proven desktops do it

**GNOME (mutter).** `find_primary_monitor` picks, in order: the monitor the system reports as primary, the built-in
panel, then the external monitor with the highest preferred resolution. A built-in panel counts as "not available"
while the lid is closed, so it is skipped unless nothing else is connected
([meta-monitor-config-manager.c](https://gitlab.gnome.org/GNOME/mutter/-/blob/main/src/backends/meta-monitor-config-manager.c),
[meta-monitor.c `meta_monitor_is_available`](https://gitlab.gnome.org/GNOME/mutter/-/blob/main/src/backends/meta-monitor.c)).
A lid change re-runs the whole configuration (`meta_monitor_manager_lid_is_closed_changed` in
[meta-monitor-manager.c](https://gitlab.gnome.org/GNOME/mutter/-/blob/main/src/backends/meta-monitor-manager.c)).
Saved layouts are keyed by the set of connected monitors (vendor, product, serial).

**KDE Plasma 6 (KWin).** The kscreen daemon's job moved into KWin's `OutputConfigurationStore`
([kwin src/outputconfigurationstore.cpp](https://github.com/KDE/kwin/blob/master/src/outputconfigurationstore.cpp)).
A saved setup is matched on the set of outputs **and** on whether the lid is closed. With no saved setup,
`generateConfig` enables every output except an internal one while the lid is closed, unless it is the only output;
`generateLidClosedConfig` takes the open-lid setup and turns only the internal panel off. Outputs carry a priority
order; the first is the primary.

**kanshi** (already in the OneMind image for saved monitor layouts). Profiles are matched on the set of connected
outputs, by connector name or by "make model serial" (names may change across reboots or docks), and re-applied on
every hotplug ([kanshi(5)](https://git.sr.ht/~emersion/kanshi/tree/master/item/doc/kanshi.5.scd)). It has no lid
handling of its own; sway users add `bindswitch lid:on output eDP-1 disable` to sway's config.

What OneMind takes: mutter's priority order, KWin's "the lid is part of the state", kanshi's matching by make,
model and serial with re-apply on hotplug. kanshi keeps applying the owner's saved modes and rotations (I17).

## The OneMind rule

The dashboard always opens full screen on one main screen. First match wins:

1. The screen the owner chose in Settings, when it is connected (matched like kanshi: make, model, serial; the
   connector name only when the monitor reports none).
2. Lid closed and an external monitor connected: the first external monitor.
3. A built-in panel with the lid open (laptops, all-in-ones).
4. Only external outputs: the first connected one, in connector order.

The pointer starts on the main screen. The choice lives in `/data/onemind/display`, which reboots and RAUC updates
never touch. Unplugging the main screen moves the dashboard to the next screen by the rule within one poll (3 s);
plugging one in applies the rule again.

## How it is built

One decision-maker, `onemind-display` (it already runs beside both compositors as the kiosk user):

- `main_screen(...)` is a pure function of the outputs (`wlr-randr --json`), logind's `LidClosed` and the owner's
  choice. Every case has a unit test.
- Desktop (labwc): the main screen goes to `0,0`, the others to its right; a closed panel goes off (#2339).
  labwc 0.8.3 keeps an open window on its output and has no command to move one (its window rules act only when a
  window first opens, and its foreign-toplevel fullscreen request ignores the output). It does move the windows of an
  output that goes away. So when the main screen changes while the old one is still on, `onemind-display` turns the
  old one off for one poll, in the same call that puts the new one at `0,0`, and turns it back on to the right: the
  dashboard lands on the new main screen.
- Kiosk (cage): only the main screen is on, because cage would stretch the dashboard across all of them. When it
  goes, the next one by the rule is turned on.
- labwc's autostart and the kiosk launcher run `onemind-display arrange` once before the first window, so the
  first window already lands on the main screen.
- First boot: the browser starts on a "Starting OneMind" page that ships in the image and retries until the
  dashboard answers. The kiosk's Chromium policy allows only that one exact `file://` path, and everything else
  stays blocked.

## A worker's screen

A worker or leaf box (it joined a hub and runs no gateway of its own) used to show a plain text console reading "ONEMIND
IS STARTING", even when the hub listed it online. Seen on the all-in-one on 2026-12-12 (the founder's photo). Read from
code: the text screen asks `127.0.0.1:8080/healthz`, and first boot starts the gateway only on hubs, so a worker always
looked as if it were still starting. Open PR #1865 teaches the text screen the worker's facts: role, name, address, hub,
the live link to the hub (the local NATS `/leafz` endpoint) and the join match code.

The design builds on it. A worker with a monitor shows a proper OneMind screen, full screen on the main screen by the
rule above:

- the box's name and address, and the hub it belongs to (name and address);
- the live state, updating on its own: **joining** (with the match code to compare on the hub), **connected**, or
  **hub unreachable** (since when, and that it keeps retrying);
- what to do next, in plain words: approve the join on the hub, or manage the box from the hub's dashboard;
- read-only, with no sign-in and no secrets. The text screen stays the fallback when there is no compositor or browser.

A worker has no gateway, so a small read-only page on loopback serves this screen from the same state #1865 reads.

How it is built (stacked on #1865):

- `onemind-worker-screen.service` runs only on a worker or leaf (an `ExecCondition` reads first boot's role), as a
  throwaway system user with no capabilities, reachable from loopback only. It answers on `127.0.0.1:8080`, the
  address a hub's gateway uses, so the screen's browser opens `http://localhost:8080/?kiosk=1` on every box and finds
  the right page. It serves three paths: `/` (the page), `/status.json` (the facts) and `/healthz`; anything else is
  refused, and so is any other host name (a guard against DNS rebinding).
- The page (`/usr/share/onemind/screen/worker.html`) asks `/status.json` every 2 seconds and sets every value as
  text, never as HTML. The state comes from the text screen's own `gather()`, so both screens always agree.
- On a PC, the launcher gives a worker the one-window kiosk (cage), never the hub's desktop: the desktop locks at
  boot and only a gateway can unlock it.
- When it is on (decision D-048, 2026-12-12): a worker with the compositor gets the screen flag when it joins, and a
  worker joined before gets it once on the next update, so the all-in-one shows the new screen without a reinstall.
  `onemind kiosk disable` on the box turns it off for good.

## How it is tested

- Unit tests for every rule, every arrangement, hotplug sequences, the saved choice and every worker state.
- A QEMU check on the R530 runners: a two-head virtio GPU covering first boot with a late gateway, unplug and
  replug of the main screen, and a closed lid simulated with a uinput `SW_LID` switch, which logind reads.
- Hardware: Latitude 5540 (lid closed, HDMI), the all-in-one (built-in panel, HDMI when a monitor is plugged; it is
  also the worker proof box), the Beelink's screen read-only.
