<!-- SPDX-License-Identifier: Apache-2.0 -->
# Deeper native experience: what is built and what waits

Source: founder decisions in TASKS-G ("Deeper native experience"), ONEMIND-EXPERIENCE P1 and P10. Rule for all of it: a
vibration, a tile, a notification line, a shortcut or a voice command can only OPEN something or tell the person
something. It never approves, stops or resumes by itself (the hold sheet and the owner's rights decide), and deeper
actions keep the fresh biometric check.

## Built (Android and shared code)

| Piece | Where | Notes |
|---|---|---|
| Haptics on Stop and approval holds and decisions | `src/device/haptics.ts` (PR N1) | `expo-haptics` 58.0.8, MIT. |
| Quick Settings tiles: Stop, Needs you | `modules/onemind-home/.../Tiles.kt` | Tap opens `onemind://stop` (the two-second hold sheet) or `onemind://approvals`. Add them from the Quick Settings editor. |
| Status line notification | `modules/onemind-home/.../StatusSurface.kt`, Settings, Status line | Off until switched on. Ongoing, low importance, lock screen shows only "OneMind". Button "Stop..." opens the hold sheet. |
| Link contract | `src/lib/intents.ts`, `src/lib/stopIntent.ts` | `onemind://stop`, `onemind://assistant?feature=<word>` (stop, ask, needs you). Unknown words (approve, resume) open nothing. |
| Long-press menu "Stop everything" | `src/lib/homeScreen.ts` | Android long-press and iPhone quick action. |

The state words come from `src/lib/statusSurface.ts` (Stopped, then Needs you, then Calm; `off` until the box was read).
Stop state is written by one call, `setStopActive(active.length > 0)` from `src/lib/stopState.ts`, which the Stop sheet
provider of G1c (#1532) makes after each read. Until that PR merges the surfaces never claim "Stopped".

## Follow-ups, with why

1. **iOS Live Activity (running Stop, Move-in).** Feasible in Expo: `expo-widgets` 58.0.31 (MIT, first-party) builds iOS
   widgets and Live Activities from Expo UI components; `expo-live-activity` 0.4.2 (MIT) is the community alternative.
   Not built here because it needs an iOS extension target, an App Group on the Apple Developer account (F-4) and a run in
   the iOS Simulator and on an iPhone to be trusted. Do it with the widget extension work (P10).
2. **Siri and App Shortcuts ("Ask OneMind", "Stop everything").** Needs an App Intents extension (Swift). The intents would
   only open `onemind://stop` and `onemind://ask` through the link contract above. Candidate generator: `@bacons/apple-targets`
   5.0.0 (MIT, already audited in `share-in-device-check.md`). Same Apple account and simulator requirement.
3. **Google App Actions.** The `shortcuts.xml` capability (`actions.intent.OPEN_APP_FEATURE`) can be added as an Expo config
   plugin that maps `feature` to `onemind://assistant?feature=...` (already parsed). It only works for a Google Play build
   with Play Services, and the sovereign build strips them (`withoutPlayServicesCredentials`), so it is left until a Play
   track exists; it needs the App Actions Test Tool on a real phone. A static shortcut id must differ from the dynamic ids
   in `homeScreen.ts` or the dynamic ones fail to publish.
4. **On-device proof for tiles and the notification.** The Kotlin compiles (`./gradlew :onemind-home:compileDebugKotlin`,
   Expo prebuild on the Mac). Seeing the tile and the notification on the S24 and the Android emulator is the next device
   run (android-live-test).
