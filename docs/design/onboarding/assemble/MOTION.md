# The desktop assembles: motion storyboard

Concept for the animated OneMind OS first run (founder ask, 2026-11-21: "an onboarding screen with animations, to make it more dynamic"). Built on the final design (`../../final`): Atlas layout, Sovereign colours, Console wallpapers, today's logo, red buttons.

**The idea in plain words.** Setup does not end on a "done" card. The OneMind desktop starts empty, just the logo on the background colour. Each answer the person gives adds one real piece of that desktop. The top strip drops in, the place name appears in it, the wallpaper washes in when a theme pack is picked, the map pins the box, the dock rises, and app tiles land in it as *pending* requests. The last step is the finished desktop, already theirs, with the first live value arriving in the menu bar.

**Why it works for an OS.** People learn where things live by watching them arrive. Strip, dock, map and Approvals are where they will look every day after setup. Nothing animates that the product does not do: install requests stay pending, the backup stays "no copy yet", and planned features carry a `planned` tag.

Files:

- `onboarding.html`: the prototype. One file, 69,635 bytes, no external requests. It starts with `<style>`, all CSS is scoped under `.ob-assemble`, and it exposes `window.OB_ASSEMBLE_INIT(root)`.
- `preview.html`: a small wrapper page used for the screenshots.
- `frames/`: 16 screenshots (1440x900 and 400x860, light and dark, with and without reduced motion).
- `source/`: the readable source and the build script. The build inlines icons and the logo, then minifies with esbuild.

## Layout

- **Wide (760 px and up):** the desktop is drawn at 1440 logical pixels and scaled to fit. The setup card floats on the left (Atlas window style, glass panel). Every piece the person adds lands on the right of the card, where it stays visible. On the last step the card shrinks into a short "ready" panel and the Needs-you panel appears under it.
- **Phone (under 760 px):** the scaled desktop is a live preview strip at the top (about 250 px tall), with the card below it as a sheet. On the last step the preview stays and the ready panel takes the sheet. "Start using OneMind" turns the preview into the whole screen.
- **Always visible:** Back, Skip and Next (Skip is shown but disabled, with a reason, on Owner and Ready), the 10-segment progress bar (visited steps can be jumped to), Replay for the current step, and the Reduce motion switch in the top corner.

## Storyboard

Times are durations. "Emph" is the emphasized decelerate curve `cubic-bezier(.05,.7,.1,1)`, "out" is the system ease-out `cubic-bezier(.2,.7,.2,1)`, "exit" is `cubic-bezier(.3,0,.8,.15)` and "draw" is `cubic-bezier(.65,0,.35,1)`. Only `transform`, `opacity` and `stroke-dashoffset` (with `stroke-dasharray`) are animated. "Reduced" is what happens when Reduce motion is on.

Between every pair of steps, the card body leaves in 160 ms (exit, opacity 1 to 0, translateX 12 px toward where it came from), then the new body enters in 320 ms (emph, translateX 16 px to 0, opacity 0 to 1). Total 480 ms. Reduced: the content changes instantly. Focus moves to the step heading, and a polite live region announces "Step N of 10: name".

| # | Step (truth) | What the person does | Piece that joins the desktop | Motion | Reduced |
|---|---|---|---|---|---|
| 1 | Welcome (exists: box address, no cloud) | Reads, presses Start | **Logo** in the middle of the empty desktop | Signature, played once: the logo's outline draws in (stroke-dashoffset 1 to 0, 1000 ms, draw), then the fill fades in (opacity, 60 % to 100 % of 1400 ms, out). The outline fades as the fill arrives. | Logo fades in, 160 ms |
| 2 | Language (planned) | Picks a language; the heading switches live | **Top strip** with clock and language chip; the logo leaves | Strip drops from above (translateY -100 % to 0, 320 ms, emph). Logo fades out (160 ms, exit). | Strip fades in, logo disappears |
| 3 | Your place (exists: name, time zone; hub role) | Types the place and box name | **Place name and box name** in the strip, updated as they type | Slides in 8 px from the left with a fade (240 ms, out). Typing updates text with no motion. | Fade 160 ms |
| 4 | Owner (exists: password ≥ 12, setup code; passkey exists) | Fills the owner form; opens the passkey stand-in | **Person** in the strip and the **greeting** "Good evening, Maya." | Avatar pops (scale .6 to 1 with a fade, 160 ms). Greeting rises 10 px (320 ms, emph, 120 ms delay). The passkey stand-in fades in (200 ms). The real browser dialog cannot be animated, so setup only shows its answer: created, failed or not supported. | All fades |
| 5 | Devices (box exists; phone QR is planned) | Sees the box; can simulate a phone scan and approve the phone | **Map window** with the plan outline and the box's pin; **Machines window**; after approving, the **phone pin** and a phone row | Map rises 16 px (320 ms, emph). Plan outlines draw in (700 ms, draw, 60 ms between shapes). The hub pin drops 14 px (220 ms, emph, 760 ms delay). Machines rises (320 ms, 140 ms delay). The phone pin drops on approval. | Windows fade in; outlines already drawn; pins fade |
| 6 | Look (theme exists; packs and wallpapers planned) | Picks a pack (Atlas Night, Atlas Day, OneMind, Village) | **Wallpaper** and pack colours | Wallpaper washes in: opacity 0 to 1 with scale 1.04 to 1 (600 ms, out), over the old one. Colours switch at once (colour is never animated). | Crossfade 160 ms |
| 7 | Apps (exists: ticked apps become install requests) | Ticks apps | **Dock** rises; each ticked app **lands** in it with a dashed outline and a clock pip that mean "waiting for approval" | Dock rises from below (translateY 130 % to 0, 420 ms, emph). Tile lands (translateY -22 px, scale .9 to 1, 200 ms, emph). Untick: tile lifts out (140 ms, exit). | Fades |
| 8 | Protect (exists as a plan only) | Chooses USB disk, another box, S3 or decide later | **Protect window** says "Plan: USB disk, no copy yet" (or "Not set up yet") | Rises 16 px (320 ms, emph) | Fade |
| 9 | Approvals (explanation; hold rule) | Reads the rule; can practise hold to approve | **Badge** on Approvals with the number of requests | Badge pops (160 ms). Practice hold fills left to right (scaleX 0 to 1, 2000 ms, linear); letting go early cancels with no approval. | Fill moves in 4 steps (`steps(4)`), and the text counts down "Keep holding: 1.4 s left" |
| 10 | Ready (exists: summary, requests wait in Approvals) | Lands on the finished desktop | Setup card leaves; **Needs you** panel appears with the pending installs; the **menu bar live indicator** goes from "Waiting" to "Live" when the first value arrives | Card leaves (opacity and scale to .98, 220 ms, exit). Ready panel rises (320 ms). Needs-you rows stagger in (50 ms apart, at most 6). The live dot beats (ring scale 1 to 2.4, opacity .7 to 0, 600 ms) on each new value, **only for the first 5 s**. After that values update in place with no motion. Pause sits on the indicator. | No beat; values still update; Pause still works |

## Rules the prototype keeps

- **No state depends on motion.** Every piece is placed in its final state first, and animations only play *from* a hidden start (`fill: backwards`). With Reduce motion on, or if animations never run, the page is complete.
- **Esc finishes every running animation** (Web Animations API `finish()`). Replay plays the current step's pieces again without changing any answer.
- **Nothing loops forever.** The live beat stops after 5 s, and values update as text every 2 s with a Pause control. No decorative loop, no parallax, no full-view zoom above 4 % (the wallpaper wash; only small elements such as tiles and badges scale more). Nothing flashes: one small 10 px pulse every 2 s at most.
- **Honesty:** starter apps land as pending requests, never as installed. The backup never shows a copy or an emergency kit. The phone is a design preview of S-8. The map is a `planned` preview. The setup code is never drawn, and the QR is labelled "Placeholder drawing, not a real code". No cloud account appears anywhere.
- **Reduce motion** follows `prefers-reduced-motion` until the person flips the corner switch. Their choice is remembered in `localStorage` (inside try/catch). It replaces every movement with a 160 ms opacity fade or an instant change.

## Motion tokens proposed for DESIGN.md

The existing tokens stay (`quick` 120 ms, `window` 200 ms, `hold-to-approve` 2000 ms linear). Add:

```yaml
motion:
  enter:      { duration: 240ms,  timingFunction: "cubic-bezier(.2,.7,.2,1)" }    # a small element arrives (label, chip)
  exit:       { duration: 160ms,  timingFunction: "cubic-bezier(.3,0,.8,.15)" }   # leaves about a third faster than it came
  scene:      { duration: 320ms,  timingFunction: "cubic-bezier(.05,.7,.1,1)" }   # step content, a window rising 16 px
  assemble:   { duration: 420ms,  timingFunction: "cubic-bezier(.05,.7,.1,1)" }   # shell parts: dock rises, strip drops (320)
  wash:       { duration: 600ms,  timingFunction: "cubic-bezier(.2,.7,.2,1)" }    # wallpaper crossfade, scale 1.04 to 1
  draw:       { duration: 700ms,  timingFunction: "cubic-bezier(.65,0,.35,1)" }   # line drawing, stroke-dashoffset only
  pin:        { duration: 220ms,  timingFunction: "cubic-bezier(.05,.7,.1,1)" }   # map pin drops 14 px
  land:       { duration: 200ms,  timingFunction: "cubic-bezier(.05,.7,.1,1)" }   # tile lands in the dock
  pop:        { duration: 160ms,  timingFunction: "cubic-bezier(.2,.7,.2,1)" }    # badge, avatar
  signature:  { duration: 1400ms, timingFunction: "cubic-bezier(.65,0,.35,1)" }   # first-run logo, once per box, never on resume
  beat:       { duration: 600ms,  timingFunction: "cubic-bezier(.2,.7,.2,1)" }    # live dot, first 5 s only
  stagger:    { step: 50ms, max-items: 6 }
  reduced:    { duration: 160ms,  timingFunction: linear, property: opacity }     # replaces every movement
```

Why these numbers: step changes stay between 300 and 500 ms (Material uses 300 ms and Fluent 333 ms at the top end), exits are shorter than entrances, and one signature moment is allowed once, at 1.4 s. Sources are in `../scout-patterns.md`.

## Honest limits

- **Stand-ins:** the passkey window is a styled stand-in. The real WebAuthn dialog belongs to the browser and cannot be animated. The phone QR is a drawn placeholder and the 6-digit code is fixed. The live CPU value is random (9 to 16 %). The setup code accepts any 6 characters. "Start over" and the language switch are prototype controls. Only the heading is translated.
- **Planned features shown as designs:** language step, theme packs and wallpapers (theme and accent exist), the asset map, phone pairing (S-8), restore from backup.
- **Cut to stay under 70 KB:** four theme packs instead of ten (Night Watch, Greenhouse, Harbor, OneMind Light, Field and Mono are left out), no highlight-colour picker, no resume after reload (the scouts recommend it, and the product should do it), and the role choice is shown as a statement ("this box will be the hub") rather than a hub/worker/leaf picker.
- **The logo** paths are numerically identical to `final/brand/onemind-mark-*.svg`, with trailing ".0" removed (for example 601.0 written as 601). The colours follow the two official variants: black and red on light, red and white on dark.
- **Not verified:** only Chromium (Playwright) was used. Safari and Firefox were not run. CSS nesting needs Chrome 120, Safari 17.2 or Firefox 117 or newer. No screen-reader pass was done, only keyboard-only navigation and focus moves. Frame timing was not measured on integrated graphics. `backdrop-filter` blur on the card is static but may cost frames on weak GPUs while the card fades.
