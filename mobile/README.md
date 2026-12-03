# OneMind mobile (Android + iPhone app shells)

The phone app for a OneMind hub. It shows what is happening — instance, nodes, apps, approvals, activity, alerts — and lets an owner approve or deny changes from anywhere. **v1** (`feat/mobile-v1`) adds passkey sign-in, owner-approved device registration, approvals bound to the plan with a passkey step-up, the notifications inbox, live updates over the event stream, content-free push (UnifiedPush on Android, an APNs relay on iPhone) and the OneMind design tokens and logo. Every v1 feature switches itself on only when the hub serves its route (contract §12: "absent from `/openapi.json` until its module ships"), so a v0 hub keeps working exactly as before.

- **Serves:** founder focus 2026-11-12 (phone shells that show everything happening), contract §3/§5/§11/§12 (`sdk/contracts/poc-v0.md`), D-005 (alerts), F-2 (passkey on every owner approval), F-12, brief 30 B11; CORE-MOBILE-1…6 in `docs/leap/core/MOBILE.md`.
- **Rule kept:** the phone never decides anything itself. Every change is an action on the hub, and only an owner can approve it. The gateway enforces that; the app only avoids offering what will be refused.

## Screens

| Screen | Shows | API (§3) |
|---|---|---|
| **Connect** | OneMind mark; hub address; **Sign in with a passkey** (§12.6) first, an access token as the fallback for v0 hubs; "sign in again" with the hub kept after a session ends. No demo: the app shows only your own hub's data | `/openapi.json`, `POST /v1/auth/login/options`, `/login`; `GET /v1/instance` (checks the sign-in before anything is saved) |
| **Home** | Instance name, version, hub node; nodes by status; installed apps; pending approvals; recent activity | all four lists |
| **Nodes** (under More) | One card per node: status, `last_seen`, board, arch, OS, k3s, A/B slot, memory, disk, TPM / Secure Boot, OS update state when the heartbeat has one | `GET /v1/nodes` |
| **Apps** + app page | Catalog with tier, last scan date, licence, links (docs, GitHub, website, support). **Ask to install / remove** creates an action; disabled with the reason when the scan is missing, failed or older than 7 days (§10.3, §11.4) | `GET /v1/apps`, `POST /v1/actions` |
| **Needs you** | Review the exact request, requester, risk, reason, plan, age, and expiry. Approve with a passkey or refuse. A failed refresh disables both decisions. | `GET /v1/events`, `GET /v1/actions`, `POST /v1/actions/{id}/approve-options`, `/approve`, `/deny` |
| **Activity** | Every action, newest first, with requester, decider, result and how it was approved (passkey, without a passkey, standing approval, console) | `GET /v1/actions` |
| **More** | Inbox, Nodes, Photo backup, Settings (docs/design/IA.md: four tabs plus More on phones) | — |
| **Inbox** (under More, `onemind://inbox`) | Open alerts with Acknowledge and "Ask to fix". Tap a notification about a request to open it in Needs you. | `GET /v1/alerts?state=open`, `/ack`, `/fix`; `GET /v1/notifications`, `/read`, `/read-all` |
| **Settings** (under More) | You (role from `/v1/me`, sign-in method, passkeys; add a passkey), This phone (ask the owner to add it), Push, local notifications, connection (whether updates are live) and Disconnect | `/v1/me`, `/v1/auth/passkeys/*`, `/v1/devices/*`, `/v1/push/*` |
| **Photo backup** (from Home, `onemind://photos`) | Honest status, live progress, Wi-Fi-only and charging-only rules, album choice, what the box reports (received / in a box backup / restore-checked), what happens while the app is closed, items that could not be sent | `/v1/photos/...` (interim, [docs/photos-backup-api.md](docs/photos-backup-api.md)) |
| **App page: Manage** (§12.40) | On an installed app: Start, Stop, Restart, Update, Remove. Each shows the plan first (files nothing), then files the request bound to the plan hash; it waits in Needs you. Hidden on hubs without the plan route. Delete-data stays on the dashboard | `GET /v1/apps/{id}/plan?type=`, `POST /v1/actions` `{plan_sha256}` |
| **Backups** (under More, `onemind://backups`) | Protected / out of date / failing, last backup and restore check, destinations, recent runs. **Back up now** and **Check latest backup** only file a request (`approve: false`); restore stays on the dashboard (always needs a passkey) | `GET /v1/backups/status`, `/destinations`, `/runs`; `POST /v1/backups/runs`, `/verify` |
| **Automation** (under More) | Rules with their trigger in words, the pause switch, recent runs. Turning off and pausing is one tap; turning on and resuming is owner only and asks twice. Rules are created on the dashboard | `GET /v1/automation/state`, `/rules`, `/runs`; `POST .../enable`, `/disable`, `/pause`, `/resume` |
| **Files** (under More) | Browse the folders shared with you; "Save or share" fetches a file and opens the OS share sheet; "Add a file from this phone" uploads into a folder you may write (tus, resumable, sha-256 checked); the box-wide backup badge shows when the backups route is served. Each part is hidden unless the hub serves its route. No share links yet (the hub has no route) and no per-file backup state (the hub reports none) | `GET /v1/files/roots`, `/list`, `/download`; tus `POST`/`HEAD`/`PATCH /v1/files/uploads`; `GET /v1/backups/status` |
| **Migration** (under More) | Migration plans and their state. Read only: a copy or cutover needs a kubeconfig, which never goes through a phone | `GET /v1/migrate/plans` |
| **People** (under More, `onemind://people`) | Owner only. Everyone with their role (Owner, Adult, Teen, Child, Guest); a young person's limits read from the hub (age rating, allowed apps, hours; edited on the dashboard). Add a person or change a role with a two-tap confirm; the hub enforces owner-only and asks for a fresh passkey (`step_up_required` is explained, nothing is changed). Hidden unless the hub serves `GET /v1/users` | `GET /v1/users`, `POST /v1/users`, `PATCH /v1/users/{id}`, `GET /v1/family/profiles/{id}` (FAM-01) |
| **Ask a parent** (app page) | NOT DONE. No hub route lets a Teen or Child file a request (on main their sign-ins lack `actions:request`, so `POST /v1/actions` returns 403). For them the app page shows no install button and tells them to ask a parent. The Apps list shows the age rating when the hub has one | none |
| **Agents** (under More, `onemind://agents`) | Each agent (Hermes) with its token scopes, its recent asks and what was decided; the owner's kill switch stops or restarts every agent (two taps to stop). There is no per-agent pause on the hub yet. Hidden unless the hub serves the kill switch | `GET`/`PUT /v1/agents/kill-switch` (CORE-SEC-6), `GET /v1/tokens`, `GET /v1/actions` |
| **System** (under More) | **OS updates** (running version, slot, update on offer; **Ask to install** files `os.update.install`), **About this box**, **Live usage** (CPU, memory, disk per machine, per app when served), **Network** (read only: names and HTTPS; interfaces, gateway and DNS are not reported by the hub yet) and **System controls** (Restart, Shut down, Troubleshoot as requests with the plan shown first; UNVERIFIED route `GET /v1/system/plan`, hidden until the hub serves it). Each hides when its route is absent | `GET /v1/os/updates`, `/history`, `/v1/monitoring/summary`, `/v1/nodes/{id}/metrics`, `/v1/apps/{id}/metrics`, `/v1/mesh`; `POST /v1/actions` |
| **Settings: This box** (§12.41) | Owner only: box name, time zone, backup choice and destination. Saving starts no backup and issues no kit | `GET`/`PUT /v1/onboarding/settings`, `GET /v1/backups/destinations` |

The Needs you tab and the app icon show the pending count. The tab updates via `GET /v1/events` while open and polls when the stream is unavailable. Open Notification settings from Needs you to check the phone's UnifiedPush registration and the last ping this phone received.

**Honesty rules (copied from the dashboard):**
- A node is never shown as live when it is not. Status is the gateway's (§3: stale after 30 s, offline after 120 s) and can only get worse on the phone: if the last poll is old, or `last_seen` aged on the hub's clock (from the HTTP `Date` header) crosses a threshold. Non-online cards say "Not live" and when the values are from.
- When a refresh fails, the old data stays on screen with a banner that says how old it is.
- With `/v1/me` (§12.6) the hub says who you are and whether you may approve. On a v0 hub (no "who am I" route) Approve stays enabled until the hub answers 403, and then the buttons turn off.

## How v1 talks to the hub

| Piece | What the phone does | Where |
|---|---|---|
| **Feature detection** | Reads `/openapi.json` (open, before sign-in) and uses a §12 route only if it is listed. Sends `OneMind-API-Version: 1`; keeps §12.2 `reason` and `retry_after_s`; handles unknown error codes by HTTP status class | `src/api/client.ts` |
| **Passkey sign-in** | Login options → platform passkey (Face ID, fingerprint, screen lock) → bearer + refresh token, saved in the secure store. A session renews itself once after a 401: first with this phone's device key (DPoP), then with `/v1/auth/refresh` if the hub lists it (§12.6 returns a refresh token but names no refresh route: flagged) | `src/lib/signin.ts`, `src/session.tsx` |
| **Device registration** | "Ask the owner to add this phone" sends the phone's public key and files `device.add`; the owner approves it like any request. Approved phones renew with an RFC 9449 DPoP proof (ES256). Routes follow docs/umbrel2/clients.md §4.4 (CLIENT-2), not yet in the contract | `src/lib/device.ts`, Settings → This phone |
| **Approvals** | Gets the challenge bound to the action and plan, refuses locally if the hub's plan hash differs from the card, signs with a passkey when the risk or the owner's setup needs it (destructive and actuate always; every approval once the owner has a passkey, F-2), retries once on `step_up_required`. Deny never needs a passkey | `src/lib/approvals.ts`, `src/lib/webauthn.ts` |
| **Inbox** | The hub's notifications and open alerts; when the hub has an inbox, phone notifications come from it instead of the phone diffing polls | `src/screens/InboxScreen.tsx`, `src/data.tsx` |
| **Live updates** | `GET /v1/events` (SSE) over XMLHttpRequest: resume with `Last-Event-ID`, backoff, a 45 s dead-connection watchdog, reconnect after 1 MB; an event refreshes within 300 ms and polling drops to 60 s while the stream is open | `src/lib/events.ts` |
| **Push** | Content-free pings: Android UnifiedPush (native module, ntfy as distributor), iPhone raw APNs token for the OneMind relay. Flows and the relay interface: [docs/push.md](docs/push.md) | `modules/onemind-unifiedpush/`, `src/lib/push.ts`, `src/pushPings.ts` |
| **Design tokens and brand** | Colours, spacing, radii and type come from `ui/src/tokens/tokens.ts` (`npm run tokens` copies them; a test fails on drift). The logo is the brand mark from `brand/logo`. The accent is OneMind Red as `brand/brand.json` sets it, carried by the UI tokens with its lightness adjusted for WCAG AA in light and dark. App name, icon and splash are not generated by `scripts/brand-sync.py` yet (brand/README.md, "Not wired yet") | `src/ui/` , `assets/` |

### Passkeys: one decision needed before they work on a real phone
iOS and Android let an app use a passkey only for a name (the WebAuthn relying-party id) that the app is **linked to**: iOS checks `webcredentials:<name>` in the app's Associated Domains against `https://<name>/.well-known/apple-app-site-association` through Apple's servers; Android checks `https://<name>/.well-known/assetlinks.json`. A box at `onemind.local` (or any private name) cannot be checked that way, and a store build cannot list every household's own domain. Options for the founder: (a) one OneMind-owned public name used as the phone relying-party id, serving only those two static files (no user data passes through it; each box verifies its own assertions); (b) passkeys only for boxes with a public domain (`tls.acme.set`), with the dashboard's browser passkey elsewhere; (c) sign-in in the system browser (`ASWebAuthenticationSession` / Custom Tabs) against the box, which needs the box certificate trusted on the phone. **Where the app stands (A1):** `app.json` lists no associated domain and none is invented here. `src/lib/passkeyLink.ts` therefore reports an iPhone build as "no usable passkey": the Approvals screen drops the "Approve with passkey" label, says the phone cannot approve yet, and uses the Secure Enclave approval key (read, write and sensitive requests) where it is set up; Refuse always works. Destructive and physical requests still need a passkey, so on iPhone they are approved in the dashboard until option (a), (b) or (c) is chosen. Once a name is chosen, add `"associatedDomains": ["webcredentials:<name>"]` under `ios` in `app.json` and the passkey path switches on by itself. Until one is chosen, the app reports "not linked to this name" and the token and dashboard paths keep working. The code paths are built and tested with a fake authenticator.

## Run it

Requirements: Node ≥ 22.13, Xcode (iOS), JDK 17 + Android SDK (Android). No signing keys or store accounts are needed for simulator and debug builds.

```sh
cd mobile
npm ci
npm test            # jest: API client, events stream, identity, approvals, inbox, push, photos, app shell
npm run typecheck
npm run tokens      # after a change in ui/src/tokens/tokens.ts (`-- --check` only compares)

# iPhone simulator (generates ios/, installs pods, builds, launches; needs Metro for Debug)
npx expo run:ios
# or a self-contained Release build without Metro:
npx expo prebuild --platform ios
xcodebuild -workspace ios/OneMind.xcworkspace -scheme OneMind -configuration Release \
  -sdk iphonesimulator -destination 'platform=iOS Simulator,name=iPhone 17' \
  -derivedDataPath ios/build/dd build

# Android debug APK
export JAVA_HOME=<JDK 17> ANDROID_HOME=<Android SDK>
sdkmanager "platform-tools" "platforms;android-37.0" "build-tools;37.0.0" "ndk;27.1.12297006" "cmake;3.22.1"
npx expo prebuild --platform android
(cd android && ./gradlew assembleDebug)   # → android/app/build/outputs/apk/debug/app-debug.apk
```

`ios/` and `android/` are generated by `expo prebuild` from `app.json` and are not committed (Expo's "continuous native generation"). A debug APK loads its JavaScript from Metro (`npx expo start`); a release build embeds it.

**No demo mode (wave P, #827):** the app talks only to your own hub. The in-memory gateway (`src/api/mock.ts`, fixtures in `src/api/fixtures.ts`) and the in-memory Photos box (`src/photos/mockServer.ts`) are for tests only; tests hand them in through `SessionDeps.makeApi` (`src/test/mockHub.ts`), and `src/test/noMockAtRuntime.test.ts` fails if an app file imports them. A demo sign-in saved by an older build loads as signed out.

**Deep links:** `onemind://home`, `nodes`, `apps`, `apps/<id>`, `approvals`, `activity`, `settings`. Tapping a notification opens the matching tab.

## Security notes

- **Token storage:** `expo-secure-store` → iOS Keychain (`AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY`, so it is never synced to iCloud or restored to another phone) and Android Keystore-encrypted storage. The token is never written to AsyncStorage, logs or the demo.
- **Plain HTTP:** v0 hubs often run on `http://<lan-address>:8080`. The app allows it (iOS `NSAllowsLocalNetworking`, Android `usesCleartextTraffic`) and **warns on the Connect screen** that the bearer token is then readable on the network path. Use HTTPS, or reach the hub over a private VPN. **Passkey sign-in refuses plain HTTP** to anything but this device (§12.7: a hub with passkeys serves HTTPS and takes HTTP only on loopback), because its answer carries a long-lived refresh token. Per-box local CA + QR pairing (research 12, "Per-box local CA" row, C-W11-033) replaces this later.
- **Sign-in:** passkey sessions (§12.6) where the hub offers them; the v0 static token stays as a fallback. Session, refresh token, device key and device link live in the secure store only, this-device-only; Disconnect signs out on the hub, turns push off there and deletes them.
- **Device key:** P-256 from a CSPRNG (`expo-crypto`), `software` storage for now (Keychain / Keystore-encrypted); the box shows that, and a hardware key (Secure Enclave, StrongBox) is a follow-up. Only the public JWK is ever sent.
- **Approvals:** bound to the plan hash shown on the card; a passkey assertion with user verification when required; a notification never approves.
- **No Google Play Services for passkeys:** `plugins/withoutPlayServicesCredentials.js` excludes `credentials-play-services-auth` (it pulls the proprietary `play-services-auth`), so passkeys need Android 14+. CI checks the release classpath for it.
- **Links** from the catalog open only if they are absolute `http(s)` URLs (`safeHttpUrl`).
- **Android permissions are trimmed** (`app.json` `blockedPermissions`): no FCM `c2dm.RECEIVE` (D-005: no Google push by default), no storage or overlay permissions. The camera (join-code scanning, no microphone) is allowed since wave P. `USE_BIOMETRIC` (and `USE_FINGERPRINT` for Android 9 and older) stay allowed: `expo-local-authentication` needs them for Lock OneMind and the unlock before a lock-screen Deny (issue #704), and the approval key (`modules/onemind-approval-key`, #703) signs each approval inside the system biometric prompt. The debug APK still lists `SYSTEM_ALERT_WINDOW`, which React Native's debug manifest adds for the developer menu; release builds do not.
- **Requests time out after 10 s**, so an unreachable LAN address fails fast instead of hanging.

## Photo backup

Serves PH-4 of the photos study (`docs/umbrel2/photos.md`, decision C: a built-in OneMind Photos service, Immich only as an optional Market app). The server side (PH-3) does not exist yet, so the phone is built against a documented **interim API**, [docs/photos-backup-api.md](docs/photos-backup-api.md), and tested against an in-memory mock of it.

- **Where it uploads:** the app finds Photos in the OneMind catalog (`GET /v1/apps`, app id `photos`) and uploads to the hub's origin. If Photos is missing, not installed or not running, the screen says so and sends nothing.
- **HTTPS only** (B3, DN-1): an `http://` hub gets "Backup needs a secure connection" and no request. This is stricter than the rest of the v0 app on purpose.
- **Resumable chunks:** IETF resumable-upload draft (`POST` to create, `HEAD` for the offset, `PATCH` to append). A dropped connection, a lost Wi-Fi, a killed app or the OS ending background time all continue from the box's offset next time; tests cover three drops in one file with every byte sent once.
- **Dedupe by hash:** SHA-256 of each file (computed natively), and the box's `check` answers `have` or `need` before any upload. Duplicates on the phone are sent once. `check` only matches this phone's own receipts, so it cannot tell one person what another holds.
- **Rules:** backup off by default; Wi-Fi only (default on); charging only (default off); all photos or chosen albums.
- **Background:** `expo-background-task` (iOS BGTaskScheduler, Android WorkManager) runs the same engine when the OS allows, at best every 15 minutes, for up to 8 minutes. The screen says plainly that the phone decides when, and says so if Background App Refresh is off.
- **Honest status:** "on your OneMind" is never called "backed up"; the box's backup and restore-check counts are shown separately, and there is no "Free up space" until PH-8 (it will list restore-checked items only).

Code: `src/photos/` (engine, protocol client, mock server, ledger, status wording, Expo glue, screens); tests: `src/photos/*.test.ts(x)`.

**Gaps (honest):**
- No server yet (PH-3); the API shape is a proposal for contract §12-p. The `Upload-Draft-Interop-Version` value is UNVERIFIED until PH-3 picks a draft.
- Background uploads go through JavaScript chunks inside the OS background window, not an iOS background `URLSession`. A large video may take several background turns. Moving chunk sends to `expo-file-system`'s background `UploadTask` is the next step.
- Live Photos upload the still image only (the motion part is a separate resource; not handled yet). Edited photos are re-sent as a new version.
- iCloud-only originals are downloaded by the OS before upload; if that fails the item is listed under "Could not send".
- No browse tab, no "Free up space", no restore to a new phone yet.
- Android ≤ 12 needs `READ_EXTERNAL_STORAGE` for the photo library, so it is no longer in `blockedPermissions`; `ACCESS_MEDIA_LOCATION` is requested so photo GPS data is not stripped.

Screenshots: `docs/screenshots/photos/` (demo mode, made with the same tour as below).

| | | |
|---|---|---|
| ![Backup off](docs/screenshots/photos/01-off.png) | ![Backing up](docs/screenshots/photos/02-progress.png) | ![Done](docs/screenshots/photos/03-done.png) |
| ![Albums](docs/screenshots/photos/04-albums.png) | ![Waiting for Wi-Fi](docs/screenshots/photos/05-wifi.png) | ![Home card](docs/screenshots/photos/06-home.png) |

## Notifications

**While the app is open:** with the event stream, an event refreshes the screens within a moment; without it, the app polls every 10 s (the heartbeat interval, §1). New items from the hub's inbox become local notifications with text read from the box over HTTPS. On a v0 hub (no inbox) the app diffs its polls and raises: a new action awaiting approval, an action that finished, a node going offline or coming back, a node joining. The first refresh after launch raises nothing (no burst of old news on every start). The logic is pure (`src/lib/alerts.ts`) and unit-tested.

**While the app is closed: content-free push** (D-005). The box sends a ping that holds only an id; the phone fetches the text from the box.

| Platform | Path | What the vendor sees | State |
|---|---|---|---|
| **Android** | **UnifiedPush**: the ntfy app as distributor, the box's own ntfy (seed app `apps/ntfy`) as server, connector 3.3.5 (Apache-2.0) in an Expo native module | Nothing (self-hosted end to end) | built; not yet compiled on a device (CI job `ci-mobile` / android builds it) |
| **iPhone** | **APNs ping-then-fetch** through the stateless OneMind relay; the raw APNs token (`getDevicePushTokenAsync`), never Expo's push service | That a ping arrived, never what | phone side built; relay (`feat/push-relay`) and Notification Service Extension need the Apple developer account (F-4) |
| **Home Wi-Fi (both)** | A direct connection from the box while on the home network (Home Assistant's "Local Push" pattern) | Nothing | later; iOS allows it only on configured networks (C-W11-017) |

The full flows and the relay interface are in [docs/push.md](docs/push.md).

## How this compares (patterns only, no code copied)

- **Home Assistant** ships separate native Swift and Kotlin companion apps and sends remote pushes through Google's Firebase Cloud Messaging, where the notification **content is not encrypted** and can be read by Google (TLS protects only the transport; research 12, C-W11-015/016). OneMind keeps one TypeScript codebase for both phones and never puts alert content in a vendor push.
- **Olares** ships its phone app (LarePass) from one web codebase (C-W11-011). Same one-codebase idea here, on React Native instead of a WebView.
- **umbrelOS** has no phone push at all; its notifications are text lines on the box (C-W11-003/004). Studied only: umbrelOS is PolyForm Noncommercial, so nothing is copied from it.
- **What the phone adds that none of them show on a phone:** every change is an approval card with the exact request and whether a **person or an AI agent** asked, and an agent can never approve.

**Flag for the founder (research vs this task):** research 12 REC-W11-09 recommends **Capacitor** shells over the one web dashboard. This shell is **Expo / React Native**, as the 2026-11-12 task asked. The API client and types are shared with the dashboard by copy (below), so the two clients stay in step either way; which shell technology wins long-term is a decision for Zeus, not this PR.

## Code shared with the dashboard

`src/api/{types,client,mock,fixtures}.ts` and `src/lib/{scan,time}.ts` started as **copies** of `dashboard/src/` (the §11.4 version from the gwmcp stream) so both clients use one contract definition. Each file says so in its header, and mobile-specific changes are marked "Mobile change/addition":
- `HttpApi` requires a hub URL (`normalizeHubUrl`) and has a 10 s timeout.
- `requested_by` / `decided_by` are `PrincipalRef` with an optional `role` (the gateway stores `{id, kind}` for the requester).
- Heartbeats may carry the optional `update` object from the updater stream (not yet in contract §2).

- v1 adds the §12 routes, types and demo routes the phone uses (marked "Mobile addition"); the dashboard has not caught up, so the copies have diverged on purpose until the generated `@onemind/sdk` replaces both (DEV-SDK-4).

## Dependencies and licences

All direct runtime dependencies are **MIT** (the dev dependency TypeScript is **Apache-2.0**) and all are pinned to exact versions in `package.json` (Expo SDK 58, React Native 0.88, React 19.3, React Navigation 7, `expo-secure-store`, `expo-notifications`, `expo-build-properties`, and for photo backup `expo-media-library` 58.0.14, `expo-file-system` 58.0.13, `expo-document-picker` 58.0.5, `expo-sharing` 58.0.23, `expo-background-task` 58.0.13, `expo-task-manager` 58.0.14, `expo-network` 58.0.5, `expo-battery` 58.0.4 and `@noble/hashes` 2.4.0, and for v1 `react-native-passkey` 3.6.2 (no dependencies), `@noble/curves` 2.4.0 and `expo-crypto` 58.0.7, all MIT; dev: jest 30, jest-expo, React Native Testing Library 14, `test-renderer`, TypeScript 6). The transitive tree is permissive (MIT, ISC, BSD, Apache-2.0); the non-MIT entries (`lightningcss` MPL-2.0, `caniuse-lite` CC-BY-4.0, `argparse` Python-2.0, `node-forge` BSD-3-Clause OR GPL-2.0) are Expo CLI build tools that do not ship inside the app. No third-party code is copied into this directory, so there is no NOTICE entry.

**Native (Gradle) dependencies added by v1:** `org.unifiedpush.android:connector` 3.3.5 (Apache-2.0, Maven Central POM; brings `kotlin-stdlib` and Google Tink, both Apache-2.0) in `modules/onemind-unifiedpush`; `androidx.credentials` 1.6.0 (Apache-2.0) through react-native-passkey, with its Play Services bridge excluded (above).
**Pre-existing, not changed here:** `expo-notifications` links Firebase Cloud Messaging on Android, which depends on proprietary Play Services libraries, even though the app never uses FCM (the permission is blocked). Removing it needs a build without FCM in `expo-notifications` or a different local-notification library; flagged as a follow-up.

## Known gaps

- **Passkeys need the relying-party decision** above before they work on a real phone; until then token and dashboard approval paths stay.
- **Not run on a device yet:** v1 is unit- and screen-tested in jest (with fakes for the authenticator, push and the hub); the UnifiedPush Kotlin module and the passkey library are compiled only by the `ci-mobile` android job. Real-phone tests from `docs/leap/core/MOBILE.md` §6 (push with the app closed, approve in under 10 s, replayed link fails) are still to do.
- **Gateway side missing:** none of the §12 identity, inbox, event or push routes, nor the device registry, are on the gateway yet; the app lights each up when its route appears.
- **iPhone push text:** until the Notification Service Extension ships (F-4), a closed iPhone shows "Something new on your box".
- **No QR pairing or per-box CA pinning** (CORE-MOBILE-2), so plain HTTP is still allowed with a warning; **no offline cache or audit checkpoint store** (CORE-MOBILE-6); **no splash screen** (needs `expo-splash-screen`).
- **Device key in software**, not in the Secure Enclave or StrongBox.
- One hub at a time.

## Screenshots

`docs/screenshots/` — iPhone 17 simulator (iOS 27), Release build, demo mode as Owner, downscaled to 1200 px high. **These predate v1** (old colours, five tabs, no inbox); retake them by hand on a phone signed in to a test hub (the screenshot tour that opened the demo was removed in #827).

| | | |
|---|---|---|
| ![Connect](docs/screenshots/01-connect.png) | ![Home](docs/screenshots/02-home.png) | ![Nodes](docs/screenshots/03-nodes.png) |
| ![Apps](docs/screenshots/04-apps.png) | ![App with a pending request](docs/screenshots/05-app-ollama.png) | ![App with a stale scan](docs/screenshots/06-app-blocked.png) |
| ![Approvals](docs/screenshots/07-approvals.png) | ![Activity](docs/screenshots/08-activity.png) | ![Settings](docs/screenshots/09-settings.png) |

**How they were made:** with a screenshot tour (`EXPO_PUBLIC_SCREENSHOT_TOUR`, `src/tour.ts`) that opened the demo. Both were removed in #827, so new screenshots come from a phone signed in to a test hub; `xcrun simctl io <device> screenshot` still captures each screen.

**Simulator note:** build with the simulator's default ad-hoc signing (do not pass `CODE_SIGNING_ALLOWED=NO`). Without a signature the app has no keychain entitlement, the secure store fails with `-34018`, and the app connects for the session only (Settings shows "Remembered: no"); it never falls back to plain storage.

## iPhone native modules (UNVERIFIED until built in Xcode)

- `modules/onemind-approval-key/ios`: Secure Enclave P-256 key, `.biometryCurrentSet` (Face ID / Touch ID on every use, no passcode, key dies when a face or finger is added). Same JS interface and `onemind-approve-v1` payload as Android; `securityLevel` is `secure-enclave`.
- `modules/onemind-box-trust/ios`: `probe`, `claimPhone`, `pin`, `clear`, `pinned` for the box CA from the pairing QR. **What works on iPhone today:** the probe and the pairing claim trust the pinned box CA. **What does not (final-review item A3 stays OPEN):** every later API call, upload and event stream goes through React Native's fetch, which does not use that CA, so an iPhone cannot use a box with a private CA after pairing; a box with a publicly trusted certificate, or a CA the phone already trusts, works. **Remaining work (named follow-up `iphone-private-ca-requests`):** a native `URLSession` request module with the pinning delegate, plus a JS `fetch` replacement that routes the gateway calls (SDK, tus uploads, SSE) through it. **Gap detail:** iOS has no app-wide trust hook like Android's, so React Native's fetch does not use the pinned CA (`pinsAppTraffic: false`, app reports mode `system`). Pairing reaches a private-CA box; later API calls to it still need a public certificate or a CA the phone trusts, until a native request path is added.
- Swift was written without Xcode. Build with `npx expo run:ios` on a real iPhone (the Simulator has no Secure Enclave) and test one approval and one private-CA pairing.
