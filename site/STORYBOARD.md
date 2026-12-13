# Bringing the cloud home

Direction for the final cut after the first camera tests. See `src/data/film.ts` for the transcript and claim sources, `src/components/Film.astro` for the screen imports and `src/data/field-colors.mjs` for the lighting gels. This is a silent product film. No voice, face, live data or actual approval is recorded.

## Shot list for scroll and trailer

The scroll version gives the viewer control of time. Each numbered title settles at the pin, then passes through the camera as the subject comes into focus. Move from a wide view into the UI in the middle beat. Leave the result and status in view before the cut. At reduced motion, arrange the same shots as a readable sequence of stills.

The standalone 50-second cut uses ten shots of five seconds each. In each, hold the number and title for the opening beat, bring up a short caption and the status by 1.25 seconds, make the action legible by second four and cut on the last beat. Film the native scenes at 1280 × 720. Keep controls out of shot.

| Time | Shot and camera | Light and motion | Picture and status |
| --- | --- | --- | --- |
| 00–05 | 01 Scattered. Drift between disconnected panes. | Violet fog. Separate Files and Notes as the phone slips forward. | Dashboard demo and Atlas phone home. The problem, an illustration. |
| 05–10 | 02 One box. Push in, pivot over the lid. | Turquoise edge light. Lift the enclosure and separate the layers. | Procedural Three.js cutaway. Developer build, concept hardware. |
| 10–15 | 03 Your desktop. Reverse the axis toward a widescreen display. | Electric blue. Lift Files and Notes off the desktop, then show the Market trust card. | DesktopShell, FilesAtlas, Notes and the store app detail. Working, demo screens. |
| 15–20 | 04 A photo. Track across the gap from phone to box. | Amber to vermilion. Send a model thumbnail home and reveal the recovery screen. | Mobile photos progress and dashboard backups. Photo transfer works, recovery in development. |
| 20–25 | 05 Your call. Push the approval phone into the foreground. | Pink. The request arrives and an owner decision lights up. | Dashboard and Atlas approvals. Scripted Zeus decision. Approvals work, phone app in development. |
| 25–30 | 06 The gateway. Swing around a series of gates. | Cyan. A request moves through the rings after the decision. | Illustrated event flow, working gateway. |
| 30–35 | 07 OneMap. Pull back from the home marker. | Blue contour light. Reveal pins, then trace a volunteer route beside the phone. | Atlas map design and a model landscape. Desktop map works, ATAK tracks planned. |
| 35–40 | 08 Six fields. Orbit a set of miniature worlds. | Green canopy, then each field’s own light. Bring all six into view in turn. | Procedural dioramas. Illustrative scenarios, individual status on field pages. |
| 40–45 | 09 The Fabric. Pull back to follow the links. | Violet. Light each peer and draw the connecting paths. | Box renders, Fabric in development and village planned. |
| 45–50 | 10 OneMind. Reverse to a final close-up. | Aqua. Resolve into the product signature. | Brand mark and invitation to work together. Open source developer build. |

The opening preview is a separate 10.5-second loop. Give each of five beats 2.1 seconds. Open the box, fan out the desktop, pull back to the concept map, reveal peers and reverse the box shot to close the loop. The poster comes from the opening cutaway. Offer the entire captioned cut on explicit play.

## Provenance

The supplied Atlas, Photos, Market, approvals and backups captures live under `mobile/docs/screenshots`, `docs/design/screens` and `docs/design/atlas-phone`. The desktop, files and notes WebP plates were captured from the local dashboard demo (`dashboard/src/shell/DesktopShell.tsx`, the fixture in `dashboard/src/pages/files/FilesAtlas.test.tsx` and `dashboard/src/apps/notes/presentation.tsx` with an illustrative checklist). The star field, cloud mask and projected planes are graphics. No stock footage or actual locations were filmed.

## Recutting the film

Build the site with `npm --prefix site run build` and start a local production preview with `npm --prefix site run preview -- --port 4321`. With Playwright and its Chromium installed in a separate tools folder and FFmpeg with x264 and VP9 on PATH, run `NODE_PATH="$TOOLS/node_modules" node site/review/render-film.mjs http://localhost:4321/` from the repository root. The script replaces the four local media files in `site/public/film` (three videos and one poster). Rebuild to include the new files. Check that both long cuts are 50 seconds, the loop is 10.5 seconds and no file has an audio track. A recut is needed when changing the name, shot order, screenshots or status copy.
