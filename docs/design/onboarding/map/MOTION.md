# "The map draws itself": motion storyboard

Concept file: `onboarding.html` (one file, 68,677 bytes, no network, no libraries; CSS plus the Web Animations API). Frames: `frames/`. Rebuild: `node _build.mjs` (inlines `_icons.js`, Iconoir MIT, and `_logo.js`, the two paths of today's mark from `final/brand/onemind-mark-color.svg`, unchanged). Screenshots: from `design-v2/final`, `node ../onboarding/map/_shoot.mjs`; keyboard walk-through: `node ../onboarding/map/_flow.mjs`.

Embedding: the file starts with `<style>` (all rules under `.ob-map`), then a `<div class="ob-map-mount">` and a script. The script defines `window.OB_MAP_INIT(rootElement, {fresh})` and starts itself in that div unless `window.OB_MAP_NOAUTO` is set first. A host page that wants to start it in its own element sets `OB_MAP_NOAUTO = 1` and calls `OB_MAP_INIT(el)`, which returns `{go, next, state, set}`.

## The idea

Setup is a split screen: the step on the left (on the top half of a phone, the map; below it, the step), and the person's own Atlas map on the right. The map starts empty. When the person names their place, the survey grid strokes in from the box outwards, contour lines draw around it (they echo the Contour wallpaper), and the hub drops in as the first pin. Every later step leaves one more thing on the map: the owner, the devices found on the network, the phone, the look, waiting install requests, the backup target and the approval gateway ring. The last step does not fade to a "done" page: the same map moves into the real Map window on the desktop, so the person ends up looking at their own digital twin.

## Rules this follows

- Only `transform`, `opacity` and `stroke-dashoffset` (line drawing) are animated. No blur, no shadow, no layout properties, no `will-change` left on.
- Scene change 400 ms in total (exit 140 + enter 260, items staggered 50 ms, capped at 6 items). Small responses 120 ms. The signature moment takes 1.6 s and plays once per step visit (Replay plays it again).
- Nothing loops. The only repeating thing is the network scan, which stops after 4 results (about 2 s). The pulse ring under the hub plays once (opacity only, no scale).
- No flashes: the brightest change is the one-off ring (opacity 0 → 0.7 → 0 over 640 ms, one luminance change).
- Esc finishes every running animation at once ("Animation skipped"). Hold to approve is excluded from Esc, so Esc can never approve anything.
- Reduce motion: the corner switch starts from the OS setting (`prefers-reduced-motion`) and follows it until the person changes it. With it on, every movement becomes a 160 ms opacity fade with no delay, and CSS transitions are set to 0 s. Every step looks the same at the end either way (frames 17 to 20).
- No state depends on motion. Map items are drawn from state (`renderMap()`), then animated; finishing or skipping an animation shows the same final picture. Resuming a saved session (localStorage, wrapped in try/catch) does not replay the signature.

## Storyboard

| # | Step | What moves | From → to | Duration, delay | Easing | Reduce motion |
|---|---|---|---|---|---|---|
| all | Step change | Old step content | opacity 1 → 0, x 0 → -12 px (back: +12) | 140 ms | exit `cubic-bezier(.4,0,1,1)` | Instant swap |
| all | Step change | New heading, text, fields (each `[data-in]` block) | opacity 0 → 1, x 16 px → 0 (back: -16) | 260 ms, stagger 50 ms, max 6 | enter `cubic-bezier(.2,0,0,1)` | 160 ms fade, all together |
| all | Progress segments | Filled segment | scaleX 0 → 1 (origin left) | 240 ms | `cubic-bezier(.2,.7,.2,1)` | Instant |
| all | Reduce motion switch knob | Knob | x 0 → 16 px | 120 ms | `cubic-bezier(.2,.7,.2,1)` | Instant |
| 1 | Welcome | Logo, greeting, two lines, restore box | as "new step content" | 260 ms + 50 ms stagger | enter | Fade |
| 2 | Language | Heading text when a language is picked | opacity 0 → 1, y 6 px → 0 | 240 ms | enter | Fade |
| 3 | Name your place | Nothing on the map yet ("Your map starts empty") | | | | |
| 4 | Owner: **signature** | Survey grid, 70 lines | stroke-dashoffset 1 → 0, from the hub outwards | 620 ms each, delay 28 ms per line from centre (max 560 ms) | draw `cubic-bezier(.45,0,.2,1)` | Whole map fades in 160 ms |
| 4 | Owner: signature | Four contour lines around the hub | stroke-dashoffset 1 → 0 | 900 ms, delay 260 + 90 ms each | draw | Fade |
| 4 | Owner: signature | Place name, address, north arrow, scale bar | opacity 0 → 1 | 220 ms, delay 650 ms | linear | Fade |
| 4 | Owner: signature | Hub pin (first pin) | opacity 0 → 1, y -14 px → 0 | 240 ms, delay 1000 ms | enter | Fade |
| 4 | Owner: signature | Ring under the hub, once | opacity 0 → 0.7 → 0 | 640 ms, delay 1180 ms | ease-out | Not shown |
| 4 | Owner | Passkey stand-in box | opacity 0 → 1 | 200 ms | linear | Fade |
| 5 | Devices | Owner badge (from step 4) | opacity 0 → 1, y -12 px → 0 | 240 ms | enter | Fade |
| 5 | Devices | Each found device settles near the box, with its name | opacity 0 → 1, y -12 px → 0; its list row y 8 px → 0 | 240 ms per arrival; arrivals 520 ms apart (scripted demo) | enter | Fade; arrivals 150 ms apart |
| 6 | Phone | Phone pin after the owner approves | opacity 0 → 1, y -12 px → 0 | 240 ms | enter | Fade |
| 6 | Phone | Dotted mesh link hub → phone | opacity 0 → 1 | 300 ms | linear | Fade |
| 7 | Look | Wallpaper crossfade to the new pack | top layer opacity 0 → 1 | 320 ms | linear | Instant |
| 7 | Look | Map, panels, highlight | token swap (no motion) | instant | | Instant |
| 8 | Apps | Each ticked app as a waiting tile under the hub | opacity 0 → 1, y 8 px → 0 | 240 ms, stagger 50 ms, max 6 | enter | Fade |
| 8 | Apps | "N install requests · waiting for you" | opacity 0 → 1 | 240 ms | linear | Fade |
| 9 | Backups | Backup target (USB, link to another box, off-site) drawn dashed, "not set up" | opacity 0 → 1 | 240 ms, delay 120 ms | linear | Fade |
| 10 | Approvals | Gateway ring around the hub, "AI asks, you approve" | opacity 0 → 1 | 240 ms, delay 120 ms | linear | Fade |
| 10 | Approvals | Hold to approve fill (practice card) | scaleX 0 → 1 | 2000 ms, release cancels | linear | Fill fades in over 2000 ms (no movement) plus the countdown "Keep holding · 1.2 s"; the countdown shows in both modes |
| 11 | Ready | Summary rows | as new step content | 260 ms + stagger | enter | Fade |
| end | Desktop: the Map window | Strip | opacity 0 → 1 | 200 ms | linear | Fade |
| end | Desktop: the Map window | Map window with the same map | opacity 0 → 1, y 16 px → 0 | 320 ms | enter | Fade |
| end | Desktop: the Map window | Dock | opacity 0 → 1, y 12 px → 0 | 240 ms, delay 160 ms | enter | Fade |

## Proposed motion tokens for DESIGN.md

Keep `quick` (120 ms) and `window` (200 ms) as they are. Add these:

| Token | Value | Use |
|---|---|---|
| `motion.enter` | 240 ms, `cubic-bezier(.2,0,0,1)` | Something arrives: a pin, a card block, a dock |
| `motion.exit` | 140 ms, `cubic-bezier(.4,0,1,1)` | Something leaves (about 40 % shorter than enter) |
| `motion.scene` | 400 ms total (exit 140 + enter 260) | Step to step, page to page; never above 700 ms |
| `motion.stagger` | 50 ms per item, at most 6 items | Lists and groups arriving |
| `motion.draw` | 620 to 900 ms, `cubic-bezier(.45,0,.2,1)`, stroke-dashoffset on `pathLength="1"` | Map lines, plans and links drawing in |
| `motion.signature` | at most 1600 ms in total, once per visit | The one "the map draws itself" moment; nothing else may be this long |
| `motion.settle` | 240 ms, 8 to 14 px of travel | A pin landing on the map |
| `motion.crossfade` | 320 ms linear | Wallpaper and pack change |
| `motion.reduced` | 160 ms linear opacity, no delay, no movement | What every token turns into with reduce motion on |
| `motion.hold-to-approve` | 2000 ms linear (exists) | Unchanged; with reduce motion the fill fades in rather than sliding |

Rules to add next to them: only transform, opacity and stroke-dashoffset move; nothing loops without a pause control and nothing auto-plays for more than 5 s; Esc finishes running animations and never completes a hold; no state, error or approval depends on motion.

## Honest limits

- Asset map, place name, device discovery, phone pairing by QR (S-8), ten theme packs, translations and restore are planned features. They carry a "planned" tag (or "design") in the prototype. Discovery results are scripted demo data, labelled as such.
- The passkey step is a labelled stand-in for the browser's own window ("Simulate: saved" / "Simulate: cancelled"); the real dialog cannot be animated.
- The QR is a drawn placeholder and cannot be scanned. The setup code field is pre-filled with a dummy value and is never drawn on the map.
- Devices sit around the box by network, not by room: the box cannot know a floor plan. Placing assets in rooms comes with the asset map.
- Four of the ten packs are shown (Atlas, which follows light or dark, Greenhouse, Harbor, Field). Their wallpapers are smaller versions of Console's Contour, Mycelium and Ember generators.
- Checked in Chromium (Playwright) only, at 1440 × 900 and 400 × 860, light and dark, with and without reduced motion. Not tested in Safari or Firefox, with a screen reader, or on integrated graphics for frame timing.
