<!-- SPDX-License-Identifier: Apache-2.0 -->
# Real Safari check for WK-1

Playwright's Linux WebKit sometimes stops producing frames on Home (docs/testing/CI-MATRIX.md 1.5). `check.py` asks whether real Safari does the same. It drives Safari through `safaridriver` (Apple's WebDriver) and, per round: opens Home fresh, counts animation frames for one second, clicks Apps in the main menu, checks the page moves to `#/apps`, and counts frames again. A round stalls when Home gives fewer than 20 frames or the click does not navigate. It needs a Mac with Safari, so CI does not run it and it has no unit test.

One-time setup on the Mac:
1. `sudo safaridriver --enable`
2. Safari, Develop menu, Allow Remote Automation (turn on the Develop menu in Safari Settings, Advanced, first).
3. For the iPhone simulator only: in the simulator, Settings, Safari, Advanced, Remote Automation.

Run:
```
cd ui && npm ci && npx vite build --config vite.demo.config.ts     # builds ui/dist-demo
node ui/test/serve.mjs ui/dist-demo 4173 &                          # the page the check opens
safaridriver -p 4444 &
python3 -I ui/test/real-safari/check.py 4444 mac 50                 # Mac Safari, 50 rounds
python3 -I ui/test/real-safari/check.py 4444 ios 30                 # iOS simulator Safari (needs a booted simulator)
```
It prints one line per round and `SUMMARY <target>: <n> stalled of <rounds>`.
