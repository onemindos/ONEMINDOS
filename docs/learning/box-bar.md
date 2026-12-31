<!-- SPDX-License-Identifier: Apache-2.0 -->
# The bar on the box's own screen

On a box with a desktop there is one bar, 36 pixels high, over every program. It shows the OneMind menu, the Space, the program in use, Notes, health, network, sound, battery, the control centre, STOP, the time and the messages. A press on an item opens its small panel right under it, and the program behind stays where it is. The same press again, Esc or a click outside closes the panel.

Phones, tablets, other computers and boxes that show only OneMind have no part in this: there OneMind's page draws its own bar as before.

## Who does what

| Part | What it does |
|---|---|
| **Waybar** (Debian) | Draws the bar over every program. Network, sound and battery are its own modules, so they work without OneMind. |
| **labwc** (Debian, the window manager) | Keeps 36 pixels free at the top and puts each panel under its item. |
| **OneMind's page** (Chromium) | Knows the rest: the Space, health, messages, what is stopped. The panels are the page's own, each in a small window. |
| **The gateway** | Carries words from the page to the bar and presses from the bar to the page (`core/onemind_core/routers/screen_bar.py`). |
| **`onemind-bar`** (ours, small) | Stands between Waybar and the gateway. One for all screens; `onemind-panel` starts it with the bar and starts it again when it ends. |

## The line between the page and the bar

- The page says what each item shows: short plain text, a number, a colour name and a picture name from a fixed list.
- The bar can say one thing: which of eleven items was pressed. It cannot stop, approve, sign in or carry a password. STOP in the bar opens the STOP panel; the button in that panel is pressed in the page.
- After a choice in a panel that leads to OneMind (Settings, "Sign out…"), the page says "front" and `onemind-bar` brings OneMind's window before the program. The browser cannot do that itself here. The page can name no other window.
- Only OneMind's own page, with the session of the person at the screen, may be the page's end. Only a program of the screen's account that is not a web page may be the bar's end.
- Nothing is written to a log or kept. At a lock, a sign-out, another person or the end of the session the words are gone and the open panel closes.
- **The limit:** programs of one Linux account cannot be kept apart. Another program that runs on this desktop can read what the bar shows and open a panel, as it can with the mouse.

## When something is missing

| What happened | What the bar shows | What a press does |
|---|---|---|
| Nobody is signed in, or the page is loading | "OneMind", health grey, no Notes, no count; network, sound, battery and time go on | STOP and the control centre open a window of their own; the rest brings OneMind to the front |
| The page hangs | The same, after about 4 to 5 seconds | The same. When the page answers again its words are back |
| The browser is gone | The same | OneMind is opened again, behind the lock |
| The gateway is gone | The same | The same; if nothing can be opened, a message says so |
| The bar itself stops | A black strip of 36 pixels until it is back, 1 to 10 seconds between two tries | Nothing in the strip. OneMind's own STOP page still works |

## Why a panel is a window of the page

A bar cannot draw OneMind's panels, and writing them a second time in another toolkit would give two that drift apart. So the page opens a small window and shows its own panel there. labwc has no "put this window at x, y", but its rules can read a window's title and move it by a number of pixels. The page therefore writes the distance into the address of the window, as twelve ones and zeros, and `rc.xml` has one rule for each of the twelve.

## Why the window manager keeps the room free

Waybar can keep its own room free. Then the room disappears when Waybar restarts, and labwc tells every window its new size twice within a moment. A page that is slow to answer the first (0.1 seconds) never heard of the second and stayed 36 pixels too tall. With `<margin top="36" />` in `rc.xml` nothing changes when the bar comes back.

## Why one item waits until the button is let go

The item of the program in front opens labwc's own menu, and labwc keeps the pointer to itself while a menu is open. Opened at the press, the menu would keep the release too: Waybar would take the button for held and give every later click to that item. So this item acts at the release. Such a menu closes at a click anywhere else, and that click does nothing more: with it open, STOP takes two clicks.

## Why Waybar does not start `onemind-bar`

Waybar can run a program for an item, but it draws one bar for each screen and starts that program once for each. When a screen is plugged in or out it ends them, at times also the one of the bar that stays, and does not start it again. The bar would keep its last words and no press would do anything, STOP included. So `onemind-panel`, which already keeps Waybar running, keeps one `onemind-bar` running beside it, and every item only shows a file. When that program ends, it is back after about a second.

## Changing it

- An item: `etc/xdg/waybar/onemind.conf`, `onemind-bar`, `StripBridge.tsx` and `screen_bar.py` name the same items; `test/unit` holds them together.
- A picture: `scripts/bar-icons.tsx` draws them from the design system.
- On a booted image F99 checks the bar (`test/qemu/CRITERIA-FIRSTBOOT.md`, section 78).
