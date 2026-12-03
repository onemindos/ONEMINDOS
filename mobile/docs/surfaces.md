<!-- SPDX-License-Identifier: Apache-2.0 -->
# Watch and car surfaces: the groundwork

Table of every surface: [docs/learning/app-surfaces.md](../../docs/learning/app-surfaces.md). This page is the road for the four small ones. None is a screen yet, and the app shows nothing for them until a surface is marked `live` in `src/surfaces/registry.ts`.

## What is built

| Piece | Where | State |
|---|---|---|
| Box glance API | `GET /v1/glance` in `core/` | Built, tested, in the OpenAPI spec |
| Typed client + strict parser | `src/surfaces/glance.ts` | Built, tested. Hand-written types until the SDK is regenerated on the branch that carries the route; then `contract.ts` should check them like the other types |
| Rules as code | `src/surfaces/rules.ts` | Built, tested |
| Honest registry + build switch | `src/surfaces/registry.ts` | Built, tested |
| Config plugin | `plugins/withSurfaces.js` | Off unless `ONEMIND_SURFACES` is set. Android Auto: Car App Library dependency + app descriptor. The others only report |

## The rules every screen keeps

1. **Real data only.** A watch or car screen renders a `Glance`; a part that is `null` is shown as unavailable, never filled in.
2. **Stop on the wrist is a hold** (`WATCH_STOP_HOLD_MS`), applied through `POST /v1/stop`; releasing a Stop stays on the phone with step-up.
3. **Voice never approves, denies, stops or resumes** (`voiceMayDo`). Voice may ask and read the brief.
4. **The car is read-only:** brief and voice, no Stop, no decisions.

## What each surface still needs

- **Wear OS** (Android): a Wear module in the Android project (Compose for Wear OS, Apache-2.0), pairing through the phone, a short-lived token from the phone, a Needs you list, a hold-to-Stop control, push-to-talk. Needs a real watch to test. The plugin only reports it today.
- **Apple Watch** (iOS): a watchOS target (an Xcode target added at prebuild, for example through a target-generation plugin; not chosen yet), WatchConnectivity to hand over the session, the same three screens. Needs a Mac build and a real watch.
- **Android Auto**: a `CarAppService` using Car App Library templates (list and message templates only, so it stays read-only), reading `/v1/glance`. The plugin already adds the library and the app descriptor; the service class and screens are the next PR. Test with the Desktop Head Unit.
- **CarPlay**: a `CPTemplateApplicationScene` with `CPListTemplate` and `CPInformationTemplate`. Apple grants CarPlay only by entitlement request for an app category; which category fits a read-only brief is UNVERIFIED and must be confirmed with Apple before any build work. Needs a Mac build.

## Try it

```
ONEMIND_SURFACES=android-auto npx expo prebuild --platform android   # adds the descriptor and library only
EXPO_PUBLIC_ONEMIND_SURFACES=android-auto                              # what enabledSurfaces() reads in app code
```
