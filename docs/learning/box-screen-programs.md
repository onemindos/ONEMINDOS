<!-- SPDX-License-Identifier: Apache-2.0 -->
# How OneMind opens the box's own programs on the box's screen

A OneMind PC has a screen of its own. On it runs a small Linux desktop: OneMind's page fills one window, and three programs of the computer itself sit beside it: a browser (Chromium), a terminal (foot) and a file manager (Thunar, which also shows a USB stick). This page explains how a press in OneMind opens one of them. It was built in WO-75.

## Why it is not simply "start the program"

OneMind's page talks to the **gateway**, the program that answers everything on the box. The gateway runs under its own account and has no access to the screen. That is on purpose: whoever tricked the gateway could otherwise start programs on the screen. So the gateway cannot start anything. It leaves a note, and the **desktop session** (another account, the one that draws the screen) reads the note and decides for itself.

| Step | Who | What |
|---|---|---|
| 1 | the session, once its lock is up | writes which of the three programs it has into `/run/onemind-session/programs` |
| 2 | OneMind's page | asks `GET /v1/instance/screen` what to show: programs, battery, and one word for the network |
| 3 | a person presses Browser | the page sends `POST /v1/instance/screen/open` |
| 4 | the gateway | checks who asks and from where, writes the audit log, then writes the note `/data/onemind/display/program-request` |
| 5 | systemd, in the session | notices the note (`onemind-desktop-program.path`) and runs `onemind-desktop program-request` |
| 6 | the session | checks the note, brings the program to the front or starts it, and answers in `/run/onemind-session/program-answer` |
| 7 | the gateway | tells the page: opened, came to the front, or did not open. This takes at most five seconds |

The note holds a name, a time and a number used once. The name is one of three words and is only looked up in a list. Nothing from the note ever becomes part of a command.

## Who may do it

- **Only OneMind's page on the box's own screen.** The gateway asks the kernel which account opened the connection. A web page open in the box's browser has the same account, so the gateway also looks at what the browser itself says about the asking page (`Sec-Fetch-Site`, `Origin`) and at the name it used for the box (`Host`). Everyone else gets "not found".
- **Only a person signed in on that screen**, with the screen unlocked. The terminal is for owners.
- **The session checks again.** The note must belong to the gateway's account, be at most ten seconds old and carry a number it has not seen, and the screen must have shown its lock first.

An app an owner approved (`desktop.app.launch`) does not use any of this. It keeps its own file, which only root can write.

## How it knows that a program is already open

Every window tells the desktop which program it belongs to (its *app id*): `chromium`, `foot`, `thunar`. Chromium names OneMind's own window after its address (`chrome-<host>__-Default`), so it is never taken for the browser. The small Debian program `wlrctl` asks the desktop for a window with that name. If there is one, it comes to the front, also when it was minimised. If not, the program is started. Two presses give one window, also while the program is still starting: the session remembers a start for up to 30 seconds, until its window is there, and a second press waits for it.

## What a person sees of it

Only at the box's own screen, and only after the hub has said that the page is there. A `?kiosk=1` in the address changes nothing.

- **The dock** has a tile "Browser", also for a person who arranged their dock earlier. They can take it out; the page remembers that. The tile "Terminal" opens the box's terminal there, and OneMind's Terminal page everywhere else. If that page is open at the box, it has a tile of its own, "Terminal page".
- **The Apps list** starts with "On this computer": Browser, Terminal and "Files on this computer" (USB sticks and the folders of the machine). OneMind's own Files is something else and keeps its name.
- **The bar** shows the network as an icon and the battery as an icon with its percentage, where "Online" stands on other devices. Below 15 percent the battery turns red and says "Battery low, plug in". A PC without a battery shows none. When the hub stops answering, the bar says so there too.
- **When a program does not open**, one sentence says so within five seconds, for example "The browser did not open."

The page asks every 15 seconds while it is visible. On any other device it gets "not found" and asks only every five minutes. The code is `dashboard/src/shell/boxScreen.tsx`.

## When something does not work

- The tiles and the battery are missing at the box's screen: the page got "not found" or no answer. It shows them only after a real answer.

- Every press is refused with `not_signed_in_here`: the person's sign-in does not count as one on this screen. OneMind's page has to sign in as a browser, not as an app; that comes with WO-79.
- `onemind-desktop-program.path` and `.service` are *user* units of the account `onemind-kiosk`: look with `systemctl --user -M onemind-kiosk@ status onemind-desktop-program.path`.
- No programs offered: `/run/onemind-session/programs` is missing. The session writes it in its autostart and removes it when the desktop ends. The full-screen kiosk has no window manager, so it never offers programs.
- "Did not open": the program ended within two seconds without a window, or the session did not answer. The program's own messages are in the journal of its unit, `onemind-program-<name>-….service`.
- The battery comes from the box's own report (every ten seconds). A battery of a wireless mouse does not count.
