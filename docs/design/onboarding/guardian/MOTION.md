# Guardian onboarding: "You are in charge". Motion storyboard

Concept file: `onboarding.html` (69,713 bytes, self-contained). Readable source: `onboarding.src.html`. Test page: `wrapper.html` (accepts `?step=N`, `?theme=dark|light`, `?rm=1`). Frames: `frames/`.

## The idea

One idea makes OneMind different: **AI can ask, and only a person approves.** This onboarding teaches it by doing, at step 2. After a calm opening, Hermes the house agent asks for something harmless: open a *simulated* greenhouse vent. The approval card slides in, the person holds for 2 seconds, and the practice vent opens. A one-tap Stop follows, with no hold. The rest of setup is framed as "your box, your rules". A **seal**, a ring of nine segments around today's logo, gains one segment per finished step. It closes on the Home screen, where the person lands.

Why the demo uses a simulated vent: the founder's rule says hold-to-approve is only for actions that cannot be undone or that move something physical. A practice action that "moves" a simulated device follows that rule honestly. It also uses the simulated style DESIGN.md already defines (ink-2, dashed, hatched, "simulated" tag, never red), and it points at the Map and digital twins. Nothing on the real box changes.

## Global rules this concept follows

- Only `transform` and `opacity` animate. `stroke-dashoffset` is used for drawing the seal and the welcome ring. No colours, sizes, blur or shadows animate.
- Nothing loops. There is no ambient drift, spinner or pulse, so no pause control is needed. The passkey wait shows a stand-in, not a spinner.
- Nothing flashes. The largest light change is the practice vent's air lines fading in once.
- **No state depends on motion.** Every result is also written as words (chips, timeline, summary) and announced through an `aria-live` region. Under reduced motion the page is complete.
- Back, Skip and Next are always in the footer. On the welcome step, Esc skips the intro. Every step heading takes focus after the transition, and the step list in the rail lets a person jump to any step without animation.
- **Reduce motion** is a switch in the top corner. It starts from `prefers-reduced-motion` and follows it live until the person flips it; their choice is then remembered in `localStorage`, wrapped in try/catch. Under reduce, the helper `A()` drops every keyframe except opacity. Each movement becomes a 160 ms linear fade, or an instant change when there is nothing to fade. Turning the switch on also finishes any running animation at once.

## Storyboard

Times are from the moment the step appears. "Reduced" is what plays when Reduce motion is on.

| # | Step | What moves | From to | Duration, delay | Easing | Reduced |
|---|---|---|---|---|---|---|
| 0 | Welcome (first load only) | Contour background | opacity 0 to 1 | 700 ms, 0 | linear | 160 ms fade |
| 0 | Welcome | Today's logo inside the seal | opacity 0 to 1, scale 0.96 to 1 (4 %, under the 5 % zoom ceiling) | 700 ms, 100 ms | emphasized | 160 ms fade, no scale |
| 0 | Welcome | Seal ring draws itself | stroke-dashoffset 100 to 0 | 900 ms, 250 ms | ease-out | ring appears with a fade |
| 0 | Welcome | "You are in charge." then the line, then the small line | translateY 12 px to 0, opacity 0 to 1 | 200 ms each, at 700 / 820 / 940 ms | ease-out | 160 ms fades |
| all | Scene change, forward | Old scene out | opacity 1 to 0, translateX 0 to -16 px | 220 ms | exit (accelerate) | removed instantly |
| all | Scene change, forward | New scene in | opacity 0 to 1, translateX 24 px to 0 | 360 ms, 100 ms (total 460 ms) | emphasized | 160 ms fade |
| all | Scene change, Back | Same as forward, mirrored | +16 px out, -24 px in | same | same | same |
| all | Step contents | Header, heading, lede, groups | translateY 12 px to 0 + fade, 50 ms stagger, capped at 6 items | 200 ms each, 250 ms max stagger | ease-out | 160 ms fades, stagger capped at 120 ms |
| all | Finishing a step | That seal segment draws (rail seal, phone seal, phone progress bar) | stroke-dashoffset L to 0; progress bar scaleX 0 to 1 | 480 ms | ease-out | segment fades in over 160 ms; bar changes instantly |
| 1 | Language | Preview greeting changes | opacity to 1 | 120 ms | linear | same (already a fade) |
| 2 | **You decide (signature)** | Practice greenhouse card | rise 12 px + fade | 200 ms, 0 | ease-out | fade |
| 2 | | Hermes's message | translateY 10 px to 0 + fade | 200 ms, 250 ms | ease-out | fade |
| 2 | | **Approval card slides in** | translateY 32 px to 0, opacity 0 to 1 | 420 ms, 750 ms | emphasized | 160 ms fade |
| 2 | | **Hold to approve fill** | darker fill scaleX 0 to 1 from the left; label counts down "Keep holding · 1.4 s" every 100 ms | exactly 2000 ms | linear | fill fades 0 to 1 over 2000 ms (no movement); the countdown words carry the progress |
| 2 | | Let go too early | fill scaleX back to 0; words "Let go too soon. Hold for the full 2 s." | 200 ms | exit | fill vanishes; words stay |
| 2 | | Practice vent opens | flap rotate 0 to -28° around its hinge | 600 ms | ease-out | flap fades 0.3 to 1 in its open position |
| 2 | | Air lines above the vent | opacity 0 to 1 | 400 ms, 300 ms | linear | fade |
| 2 | | Timeline rows and "Hermes asked. You decided." | rise + fade, 50 ms stagger | 200 ms, from 350 ms | ease-out | fades |
| 2 | | Stop now and close (one tap) | flap rotate -28° to 0; words "Stopped by you" | 600 ms | ease-out | instant close with a fade |
| 4 | Owner, passkey | Stand-in for the browser's passkey window, then the result chip | rise 8 px + fade | 200 ms | ease-out | fade |
| 5 | Devices | Hub pin drops onto the plan | translateY -18 px to 0 + fade | 360 ms, 300 ms | emphasized | fade |
| 5 | Devices | Placeholder pairing code appears | scale 0.97 to 1 + fade | 200 ms | ease-out | fade |
| 5 | Devices | Phone pin (design only) drops | translateY -18 px to 0 + fade | 360 ms | emphasized | fade |
| 6 | Look | Theme pack preview crossfades | new desktop opacity 0 to 1 over the old one | 200 ms | linear | same fade |
| 7 | Apps | Ticked app joins "Approvals · waiting for you" | translateX -24 px to 0 + fade | 200 ms | ease-out | fade |
| 7 | Apps | Unticked app leaves the list | opacity 1 to 0 | 120 ms | exit | fade |
| 9 | Ready | Summary rows | stagger rise | 200 ms, 50 ms apart | ease-out | fades |
| 10 | **Home (where you land)** | **Seal closes**: every finished segment redraws in sequence around the logo | stroke-dashoffset L to 0, 50 ms apart | 480 ms each, from 150 ms (about 1.05 s in all) | ease-out | the whole seal fades in complete |
| 10 | Home | Logo settles inside the seal | scale 0.96 to 1, opacity 0.6 to 1 | 480 ms, 200 ms | emphasized | none (fade of the seal only) |
| 10 | Home | Waiting install requests | stagger rise | 200 ms, from 500 ms | ease-out | fades |

**Replay** (in every step header) replays that step's entrance. On the signature step it also resets the practice, so the hold can be felt again. On Welcome and Home it rebuilds the step and plays its opening once more.

## Timing budget

- The intro ends at about 1.14 s (last line visible). Begin and Skip intro are visible and focusable from the first frame. That is well under the 5 s ceiling the pattern scout set (WCAG 2.2.2 and Windows "brief and fleeting").
- Scene change: 460 ms in total, inside the 300 to 700 ms brief. Exits (220 ms) are about 40 % shorter than entrances (360 ms).
- Small responses: 120 to 200 ms. The signature moments are the approval card (420 ms), the hold (2000 ms, set by DESIGN.md) and the seal closing on Home (about 1 s). Each plays once per visit.
- At most about 8 elements animate at once (the step stagger is capped at 6, plus the scene and the seal). That stays under the scout's budget of about 10 layers.

## Proposed motion tokens for DESIGN.md

The `quick`, `window` and `hold-to-approve` tokens already exist in DESIGN.md and stay as they are. These are added:

```yaml
motion:
  quick:            { duration: 120ms, timingFunction: "cubic-bezier(.2,.7,.2,1)" }   # existing: small responses, value changes
  window:           { duration: 200ms, timingFunction: "cubic-bezier(.2,.7,.2,1)" }   # existing: element enter, list item enter
  scene:            { duration: 360ms, timingFunction: "cubic-bezier(.05,.7,.1,1)" }  # new: step or page enters (emphasized decelerate)
  scene-exit:       { duration: 220ms, timingFunction: "cubic-bezier(.3,0,.8,.15)" }  # new: step or page leaves (accelerate), ~40 % shorter
  arrive:           { duration: 420ms, timingFunction: "cubic-bezier(.05,.7,.1,1)" }  # new: an approval card or other "needs you" surface arriving
  reveal:           { duration: 700ms, timingFunction: "cubic-bezier(.05,.7,.1,1)" }  # new: the one cinematic opening (logo), once per first run
  seal:             { duration: 480ms, timingFunction: "cubic-bezier(.2,.7,.2,1)" }   # new: line drawing (stroke-dashoffset) of progress rings and seals
  stagger:          { step: 50ms, maxItems: 6 }                                        # new: list reveals, capped at 300 ms total
  hold-to-approve:  { duration: 2000ms, timingFunction: linear }                      # existing
  reduced-fade:     { duration: 160ms, timingFunction: linear }                       # new: what every movement becomes under Reduce motion
```

Suggested sentence for DESIGN.md's Motion section: "Small responses 120 ms, elements 200 ms, scenes 360 ms in and 220 ms out, arrivals that need a person 420 ms, the first-run reveal 700 ms once. Only transform and opacity move (stroke-dashoffset for drawn lines). Nothing loops, nothing flashes, no zoom over 5 %. Under Reduce motion every movement becomes a 160 ms fade or an instant change."

## Honest status of each step (what the product does today)

| Step | Status | Source the scout read |
|---|---|---|
| Welcome, offline, no cloud account | matches the product | os-completeness PLAN rejects a required cloud account |
| Language | **planned**: only English today (tagged) | no language step exists |
| Reduce motion choice | the setting exists in the design; the onboarding switch is new | final/screens/08 |
| You decide (practice approval) | the approval model exists; the practice itself is a design (simulated, tagged) | DESIGN.md Approvals; ui/src/shell |
| Place, box name, time zone, role | matches the product (box name regex `^[a-z0-9]([a-z0-9-]*[a-z0-9])?$`, 63 max) | dashboard FirstRun, onemind_setup.py |
| Owner, setup code, password of 12 or more | matches; the setup code is never drawn or animated | SignIn.tsx, identity/service.py |
| Passkey | matches; the browser's own window is shown as a labelled **stand-in** with success, cancelled and "no passkeys" states | FirstRun.tsx (hidden when unsupported) |
| Devices: the box itself | matches | onemind_screen.py |
| Devices: phone by QR | **planned (S-8)**, tagged; the QR is a drawn placeholder; the result says "Design only: the phone is not paired" | pair.md, ConnectScreen.tsx |
| Devices: asset map pin | **planned**, tagged "asset map preview" | none yet |
| Look: theme packs and wallpapers | **planned**, tagged (theme and accent work today) | FirstRun "Make it yours" |
| Apps | matches: each tick becomes an install request in Approvals; nothing installs | routers/onboarding.py, FirstRun.test.tsx |
| Backups | matches: records the choice only; says "Nothing is backed up yet"; no emergency kit is shown as done | Onboarding.tsx lines 171, 309, 560-566 |
| Ready, then Home | matches the destination (Approvals or Home); the Home map tile is tagged planned | FirstRun finish |
