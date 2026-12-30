<!-- SPDX-License-Identifier: Apache-2.0 -->
# "OneMind is starting": how the box's screen gets from the waiting page to the dashboard

When a box starts, its screen is often ready before the **hub** (the OneMind gateway, the service behind the dashboard). The screen then shows a page, "OneMind is starting", and that page must open the dashboard by itself as soon as the hub answers. This note says how that works and why one small answer of the hub is marked differently from all the others (WO-135, 2026-12-25).

## The words
- **The starting page**: a file in the image, `/usr/share/onemind/screen/starting.html`. It is a file on purpose: the hub cannot serve it, because the hub is what we are waiting for.
- **Origin**: how a browser names where a page comes from, for example `http://localhost:8080`. A page opened from a file has none; browsers call that an opaque origin.
- **`/healthz`**: the hub's smallest question. The answer is always `{"ok": true}` and says nothing about the box.
- **`Cross-Origin-Resource-Policy`**: a line the hub adds to every answer. `same-origin` tells the browser: give this only to a page that comes from me. It keeps other websites from pulling the hub's answers into their own pages.

## What went wrong
The page asks `/healthz` every second and opens the dashboard at the first answer. The hub answered, but marked the answer `same-origin`. The starting page has no origin, so the browser threw the answer away, and the page went on waiting for ever. The box looked stuck although the hub was running.

A fast start hid this: when the hub answers before the screen is ready, the dashboard opens directly and the page is never used.

## What the hub does now
`/healthz` is marked `cross-origin`, "any page may have this", only when all of these are true (`asked_on_the_box` in `core/onemind_core/routers/instance.py`):

1. The connection comes from the box itself. The hub looks at the connection's own address, never at a header, because anyone can write a header.
2. The question was for `localhost` or `127.0.0.1`, over plain HTTP.
3. No header says that a proxy (a program that passes questions on) asked for somebody else.

Everybody else still gets `same-origin`, and so does every other address of the hub.

## Why not simply everywhere?
With that mark, any website open in a browser can find out that a OneMind box answers at an address. On the home network that would help a website search for boxes. On the box itself it says only what the person at the screen already sees: OneMind runs here. We also did not switch a browser protection off: that would weaken every page the screen shows, not one answer.

## The window keeps its first name
On Wayland, Chromium names a window after the address it was opened with, and keeps that name when the page moves on. So the dashboard's window has three possible names: opened at once, opened on the starting page, or opened on the short form of a sign-in at the lock. The one list is `DASHBOARD_WINDOWS` in `onemind_desktop_lifecycle.py`; labwc's `rc.xml` has the same three, and a test compares them with the addresses the code opens. The name alone does not say what the window shows, but the title does: the box's own bar goes away only when the title is `OneMind`. On the starting page it stays, so a hub that never answers does not leave a screen without a bar.

## How it is tested
- `core/tests/test_healthz_starting_page.py`: who gets which mark.
- `core/tests/test_starting_page_browser.py`: a real browser opens the image's own page against a running hub, with the new mark and, as a control, with the old one. It is skipped where no Chromium is installed.
- F96 in `test/qemu/CRITERIA-FIRSTBOOT.md`, section 74: on a virtual machine the hub is held back until the starting page is on the screen, then let go. F36 and F44 (g) accept a browser that began on the starting page only when the hub's log shows that it reached the dashboard.

## Check yourself
1. Why can the hub not serve the starting page itself?
2. Why does the hub look at the connection's address and not at a header such as `X-Forwarded-For`?
3. Why did a fast box never show the fault?
