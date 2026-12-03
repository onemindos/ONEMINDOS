# Onboarding round: hand-back (2026-11-21)

Founder ask (Zeus, 2026-11-21): "Consider an onboarding screen with animations, to make it more dynamic, as far as the OS."
Built on the final design (`../final/`: Atlas base with the asset map, Sovereign colours, today's logo unchanged, Console wallpapers, red buttons, hold only for actions that cannot be undone or that move something). This round reopens none of those picks.

- **Play all three:** `onboarding-chooser.html` (one file, 226,944 bytes, no network requests). It has tabs, a Computer/Phone stage size, a page theme switch, and one Reduce motion switch that every concept follows. Screenshots are in `frames/chooser-*.png`.
- **Concept files:** `map/onboarding.html`, `guardian/onboarding.html` and `assemble/onboarding.html`. Each has its own `frames/` folder, re-taken after the fixes.
- **Rebuild the chooser:** `node _chooser_build.mjs [path to the esbuild package]`. Without esbuild it still builds, but the file is larger.

## 1. Recommendation

**Build "The map draws itself"** (`map/`), unless Zeus picks another one.

- **Why it fits:** it is the only concept that puts his stated reason for Atlas at the centre ("all assets will be in the map in the future ... digital twins"). The map starts empty. Every answer adds one honest thing to it. Setup ends in the real desktop Map window, so the person finishes already looking at their own digital twin.
- **Its weak spots are fixed:**
  - focus no longer drops;
  - 9 animations run at once instead of 83;
  - the map now draws as its own short beat instead of playing while the person types;
  - the passkey is its own step;
  - the box has one address everywhere;
  - phones show a thin map strip.
- **The safe alternative:** "You are in charge" (`guardian/`) scored highest with the critics (accessibility 7.5, speed 9, clarity 8, against 7, 7.5 and 7 for the map). Pick it if the first thing a person learns should be the approval rule.
- **The concepts are not merged.** Zeus picks one.

Measured after the fixes (Chromium with 4x CPU throttle on a Mac, not on the hub): the map's 1.6 s signature has at most 9 animations running, a worst frame of 33.3 ms, p95 of 16.8 ms, and no frames over 34 ms, at both 1440 and 400 wide.

## 2. What was fixed in each concept (every must-fix from the three critics)

**Map** (`map/_src.html`, built with `node _build.mjs`)
- **Focus is kept when the card redraws.** This covers the device scan, the Reduce motion switch, the mode buttons, the practice approval and the end of a hold. Focus goes back to the same control, or else to the heading. After an approval it goes to the "Practice done" row.
- **Cannot hold?** A "Tap, then confirm" path was added. The practice is marked optional.
- **The Owner step's Skip message now shows inside the card on phones,** where the bottom message line is hidden.
- Progress segment buttons are 24 px tall.
- **The grid is one path revealed by one masked circle** (1 animation instead of 70). There is no re-render or layout during the draw.
- **The wallpaper crossfade swaps two layers,** so each image is drawn once.
- **The hold countdown comes from the animation's `currentTime`** in requestAnimationFrame, in a fixed-width box.
- **Welcome now says what the box does** (files, photos, backups, apps in containers, private mesh, AI asks and you approve). It says honestly "about five minutes, most steps can be skipped". The empty map shows a faint logo.
- **The signature plays as its own beat** ("Drawing your map", Esc skips) before the owner form appears.
- **Passkey is split into its own optional step,** so there are now 12 steps.
- **The setup code wording matches the real box:** it is printed once on the console and shown once on the setup page, never on the box screen.
- **One address everywhere:** the default box name is `onemind`, so the address is `onemind.local`.
- **Devices are labelled a design preview** with scripted demo data, in the title, the text and every map pin.
- **On phones the map is a 130 to 170 px strip** (taller only during the draw beat).

**Guardian** (source `guardian/onboarding.src.html`)
- **Keyboard hold:** after a hold with Enter, focus goes to the "Approved" chip. It moves to "Stop" only after the key is released, so key auto-repeat can no longer open and close the vent at once (tested).
- **Esc finishes running animations on every step,** never a hold. It also ignores the concept when it is hidden.
- The outgoing step is `inert` and `aria-hidden` while it fades out.
- **Added "Cannot hold? Tap, then confirm",** and the practice is marked optional.
- **The countdown comes from `currentTime`** via requestAnimationFrame, in a contained label box. `.dec` has a fixed minimum height.
- **Hermes is introduced** as "an example AI agent, the house agent in this demo".
- **Not done:** the third critic's Guardian notes were cut off in the brief, so any clarity items after the Hermes point were not seen.

**Assemble** (source `assemble/source/onboarding.src.html`)
- **The Ready panel has a real 44 px "Pause live values" button.**
  - Live values pause by themselves after 5 s, and both timers stop while paused.
  - The tiny Pause inside the scaled desktop is now 24×24, is out of the tab order and is hidden from screen readers. The desktop preview is described in words instead.
- No dead Skip on Ready. Disabled buttons announce their reason.
- **When Reduce motion is turned on,** running animations finish at once. The reduced-motion hold fill is a fade instead of four steps.
- **No `backdrop-filter`:** the panels are opaque.
- The wallpaper fades in with opacity only (no zoom).
- **Welcome says what OneMind does.** Its status rows are tagged "design data". It says honestly "about five minutes, ten short steps".
- The approvals practice moved before Apps.
- Requests wait "for your approval" (not "for your passkey").
- The setup code wording matches the box.
- The phone Look step shows only a 96 px strip of the desktop.

## 3. Motion tokens to add to DESIGN.md

Keep `quick` 120 ms and `window` 200 ms with ease-out. Add these:

| Token | Value | Use |
|---|---|---|
| `motion.enter` | 240 ms `cubic-bezier(.2,0,0,1)` | something arrives: a card block, a pin, the dock |
| `motion.exit` | 140 ms `cubic-bezier(.4,0,1,1)` | something leaves |
| `motion.scene` | 400 ms total (exit 140 + enter 260), at most 700 | moving from one step to the next |
| `motion.stagger` | 50 ms, at most 6 items | lists arriving one after another |
| `motion.draw` | 620 to 900 ms `cubic-bezier(.45,0,.2,1)` | line drawing (`stroke-dashoffset` with `pathLength=1`) or one masked reveal |
| `motion.signature` | 1600 ms at most, once per visit | the one memorable moment; Replay plays it again, Esc skips it |
| `motion.settle` | 240 ms, 8 to 14 px of travel | a pin or tile dropping into place |
| `motion.crossfade` | 320 ms linear, opacity only | wallpaper or theme pack change (swap two layers) |
| `motion.reduced` | 160 ms linear opacity, no delay | what every movement becomes with Reduce motion on |
| `motion.hold` | 2000 ms linear (unchanged) | hold to approve; with Reduce motion on, the fill fades in; a text countdown shows in both modes |

**Rules that go with the tokens:**
- **Allowed properties:** animate only `transform`, `opacity` and `stroke-dashoffset`.
- **At most 10 animations running at once.**
- **No `backdrop-filter`** over a layer that is moving.
- **Nothing loops forever.** Live values pause by themselves after 5 s and always have a Pause button.
- **Esc finishes every running animation except a hold,** so Esc can never approve anything.
- **No state ever depends on motion.**

## 4. Build slices in the repo

**Where the code goes:**
- `dashboard/src/pages/FirstRun.tsx` wraps `ui/src/shell/Onboarding.tsx`.
- The steps live in `ui/src/shell/firstRun.ts`.
- The current reduced-motion rules are in `ui/src/styles/components.css`.

**Rules for every slice:**
- Each slice is one PR of about 600 changed lines or fewer, with tests and a `changes/` fragment.
- Code uses `@onemind/sdk`, never hand-written API types. No new mock backend.

**The frame check used below** is Playwright in CI Chromium with the CPU throttled 4x. It passes when, during the named moment:
- the worst frame is at most 50 ms;
- p95 is at most 20 ms;
- at most 10 animations are running.

The probe script is `_perf_probe.mjs` in this folder; chooser screenshots come from `_chooser_shoot.mjs`.

**O1. Motion tokens and helper (ui/)**
- **What:** add the tokens above as CSS variables. Add `ui/src/motion/` with a `useReducedMotion()` hook (it starts from `prefers-reduced-motion` and the user can override it) and an `animate(el, keyframes, token)` helper. With Reduce motion on, the helper turns any keyframes into a 160 ms opacity fade. Add a registry so Esc can finish every running animation except holds.
- **Acceptance:**
  - Vitest with `matchMedia` mocked to `reduce`: the helper sends only opacity keyframes, with duration 160 and delay 0.
  - Esc finishes registered animations and leaves one tagged `hold` running.
  - Frame check: not applicable (no visuals). Lint guard: a test greps `ui/src` and fails on `backdrop-filter` inside animated components.

**O2. Setup shell: split layout, step transitions, focus (ui/)**
- **What:** `Onboarding` gets the step card plus a map pane (on a phone, a 130 to 170 px strip above the step), 24 px progress segments, and the scene transition (exit 140, then enter 240 with a 50 ms stagger). Focus rules:
  - the heading gets focus on every step change;
  - focus goes back to the same control after any re-render;
  - after a re-render the step's message shows inside the card on narrow screens.
- **Acceptance:**
  - React Testing Library:
    - after Next, `document.activeElement` is the new `h2`;
    - toggling a list item keeps focus on it;
    - under 760 px the Skip reason is visible in the card.
  - Reduced-motion test: with `reduce`, no animation has `transform` keyframes and every step renders the same text.
  - Frame check on a step change at 1440 and 400 wide.

**O3. `SetupMap` and the signature beat (ui/)**
- **What:** `ui/src/shell/onboarding/SetupMap.tsx` draws the map from state only: the grid as one path revealed by one masked circle, 4 contours, the place name, address, north arrow and scale, then the hub pin and a single opacity ring. It plays once per visit as its own beat after "Draw my map". Replay and Esc work. It is tagged "Asset map preview · planned" until the asset map ships. The same component is used later in the desktop Map window.
- **Acceptance:**
  - Snapshot: the final DOM is identical with full motion, with reduced motion, and after Esc.
  - Reduced-motion test: no `stroke-dashoffset` or transform animation runs; the map fades in within 160 ms.
  - Frame check on the signature at 1440 and 400 wide (today's prototype measures at most 9 animations, worst frame 33.3 ms).

**O4. Real FirstRun steps wired to the gateway (dashboard/)**
- **What:** `FirstRun.tsx` uses the new shell for the steps that exist today:
  - name your place and box, with the regex `^[a-z0-9]([a-z0-9-]*[a-z0-9])?$`, max 63, and a live `.local` address;
  - time zone, saved through PUT `/v1/onboarding/settings` with the existing readback check;
  - passkey through `/v1/auth/passkeys/register`, hidden when the browser cannot make one;
  - look (`applyTheme`, with the packs that exist);
  - starter apps, where each tick becomes one `app.install` request in Approvals;
  - backup choice, where `backup_choice` records only an intention and the emergency kit is not shown as made;
  - Ready.

  The owner is still created on `SignIn.tsx` with the setup code, worded as "printed once on the console and shown once on the setup page".
- **Acceptance:**
  - Extend `FirstRun.test.tsx`:
    - settings save and read back;
    - N ticked apps create N install requests and install nothing;
    - an invalid box name blocks Next with the error in the card.
  - Reduced-motion test: the whole flow passes with `reduce` set.
  - Playwright keyboard-only walk from Welcome to Ready with Enter (the prototype passes one today).
  - Frame check on the place-to-passkey hand-off.

**O5. Approvals practice and `HoldToApprove` (ui/)**
- **What:** a practice card with a normal "Approve with passkey" button (can be undone), and a `HoldToApprove` component:
  - 2000 ms linear;
  - releasing cancels;
  - Space or Enter hold it, ignoring auto-repeat;
  - the countdown is derived from `currentTime`;
  - focus moves to the next control only after the key is released;
  - a "Cannot hold? Tap, then confirm" alternative;
  - Esc never completes it.

  It is used only for actions that cannot be undone or that move something physical (founder pick). Practice actions call no API.
- **Acceptance:**
  - Unit tests: hold completes at 2000 ms; release at 1000 ms cancels; a held Enter followed by auto-repeat does not press the next button; the tap-then-confirm path approves; Esc during a hold does nothing.
  - Reduced-motion test: the fill animates opacity only and the countdown text is present.
  - Frame check during a hold, with no layout from the label (contained box).

**O6. Hand-off to the desktop Map window (dashboard/ + ui/)**
- **What:** Ready shows an honest summary (requests waiting, nothing installed or backed up). Then "Open my map" lands on the desktop with the status strip, the Map window holding the same `SetupMap` state, "Open Approvals" with the real waiting count from the gateway, and the dock.
- **Acceptance:**
  - Test: the Approvals count equals the requests created in O4.
  - Reduced-motion test: the strip, window and dock fade in within 160 ms with no transform.
  - Frame check on the hand-off at 1440 and 400 wide.

**Not sliced yet (they need the founder's answers or features that are not built):**
- device discovery;
- phone pairing (S-8, QR on the box needs a physical keypress and a 30-minute window);
- translations;
- restore on a fresh box;
- the box screen (tty1, UX-07) and the phone app telling the same story.

Until then each stays a tagged preview, or is left out.

## 5. Questions for Zeus

These are also on the chooser page.

1. Which concept?
2. Sound or silent? (All three are silent. A sound would need a mute switch, would follow the OS, and could never be the only signal.)
3. How long may the opening moment be? (1.6 s, 1.1 s and about 1 s today; Esc skips.)
4. Should the box's own screen and the phone show the same story?
5. Should planned features appear as tagged previews, or be hidden until they are built?
6. Keep 9 to 12 steps (about five minutes), or cut to the six that are real today?
7. In the practice, keep "Hermes, an example AI agent", or say a neutral "an AI agent"?

## 6. Honest limits

- **Checked only in Chromium (Playwright)** at 1440×900 and 400×860, light and dark, with and without reduced motion: no console errors, no network requests, no horizontal scroll.
- **Not checked:** Safari, Firefox, a screen reader, frame timing on the hub or a phone.
- **The critics' scores are from before this round.** Nobody re-scored the concepts after the fixes.
- **Stand-ins:**
  - the passkey window and the QR code are stand-ins;
  - device discovery is scripted demo data;
  - phone pairing, the place map, translations, restore and 6 of the 10 packs are planned and tagged;
  - practice approvals do nothing.
- **Wallpapers** are small versions of Console's generators, not the final art.
- **The logo path data** is today's mark from `final/brand`. Each concept embeds it at its own rounding (1 decimal place in a 1191 viewBox).
- **The chooser** has to be published inside a page skeleton. Screenshots used a doctype harness.
- **What was written:** only `design-v2/onboarding/`. Nothing in `final/` or the repo was touched.
