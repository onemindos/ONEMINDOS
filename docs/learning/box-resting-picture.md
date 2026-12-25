<!-- SPDX-License-Identifier: Apache-2.0 -->
# The resting picture on the box's own screen

After two quiet minutes the box's screen shows a ring, one plain line and the clock. The code is in [`dashboard/src/shell/ambient/`](../../dashboard/src/shell/ambient/Ambient.tsx).

**Resting means nobody is there.** The OneMind window is a page in a browser. It hears only the touches and keys that go to that page. While you type in a terminal or choose from the app list, it hears nothing, which looks the same as an empty room. So the page also asks who has the keyboard:

| What happens | What OneMind does |
|---|---|
| The OneMind window has the keyboard and nobody touches it for two minutes | It rests |
| The app list, a terminal or another program gets the keyboard | It does not rest. If it was resting, the picture goes away |
| The OneMind window gets the keyboard back | The two minutes start again |
| The kiosk, where OneMind is the only window | It never loses the keyboard, so it rests after two minutes |

**How it knows.** The desktop (labwc) gives the keyboard to one window at a time. The browser turns that into three things a page can read: the events `blur` (lost it) and `focus` (got it back), and `document.hasFocus()`, which answers yes or no at any moment. Nothing else runs on the box for this.

**The one catch: a page inside the page.** A browser window or the office editor inside OneMind is a frame. When you click into a frame, the OneMind page also gets `blur`, but `document.hasFocus()` still says yes. From then on the page hears nothing when a terminal comes to the front, so it asks once a second until it has the keyboard itself again.

This is only the picture. The screen lock and switching the screen off have their own timers.
