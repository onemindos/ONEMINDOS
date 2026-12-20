<!-- SPDX-License-Identifier: Apache-2.0 -->
# First Android build: the OneMind app live on a real phone

**For:** Zeus · **Date:** 2026-11-26 · **Founder-requested learning entry** ("save this, it is our first time building on Android").
**Serves:** M-LIVE (OneMind running live on the phone, #234), D-021 (1.0 ships with Android), [`mobile/docs/install-android.md`](../../mobile/docs/install-android.md).

## Before the first live phone connection

These are Android 14 emulator results. Neither run established a connection to a live hub. For an installation today, use the [current Android instructions](../../mobile/docs/install-android.md).

| Build date | Source baseline | What the emulator showed |
| --- | --- | --- |
| November 22, 2026 | [ca6faa66](https://github.com/onemindos/ONEMINDOS/commit/ca6faa66b24cb2c72d74caef39c8897b9fddb62a) | [Connect with manual hub entry](android-first-build/onemind-android-dev-ca6faa66.png) offered a passkey, an access token or demo roles. The demo used sample data. |
| November 23, 2026 | [533f20cd](https://github.com/onemindos/ONEMINDOS/commit/533f20cdf102ad00299f3df5f950edd31fd576fa) | [Connect with a pairing code](android-first-build/onemind-android-dev-533f20cd.png) added scanning and pasting a code. The emulator could not reach the development hub, so this captures the new controls only. |

Both local build notes report an extra Room keep rule in the generated Android project. That explains how these builds could reach Connect while the nightly APK below still crashed. A clean checkout of either baseline alone does not capture the local change. [PR #1238](https://github.com/onemindos/ONEMINDOS/pull/1238) later put the rules in the [app configuration](../../mobile/app.json).

**What to test next time.** Launch the exact release APK on a clean emulator, then pair a physical phone and check that Home shows live hub data. Record these two results separately. A successful launch proves only the first step.

<details>
<summary>Identify the two original builds by SHA-256</summary>

Both APKs use the package `com.onemindos.mobile` and version name `0.1.0`. The version code advanced from `1` on November 22 to `2` on November 23. Both carry the same Android debug signature. Use the file hashes to distinguish the builds. The original guides were both called `INSTALL.md`. Their archive names include the build date. The installers and old instructions are retained for historical comparison and should stay unpublished.

```text
24f78b8dc892abc2f57fb56554d0d18605fdfd30ed49a53a70c5def920f69f69  onemind-android-dev-ca6faa66.apk
2065eb37d5e5e7312690a4df2fe3757c1ba6808891833acd72c488edaf3f44e2  onemind-android-dev-ca6faa66.png
8cba26ca5022e1818a268e1f31846ef6dc89c44dbd92cc191fb50458f5acf88b  INSTALL-2026-11-22.md
af370e5f58b9184f7f3f9cd12cf29f3cd059579381bc5d7ee2b7a048eed5541e  onemind-android-dev-533f20cd.apk
ab232d1cfe134506c11c2dd326ceb7a277f3b783665a01c1560208824c7bfeb5  onemind-android-dev-533f20cd.png
4e1214c655915ef880bb124025d10791d0884de7b5584952bd3fe84c44b1c9f0  INSTALL-2026-11-23.md
```

</details>

## November 26, 2026 · Live phone test

1. The nightly APK `onemind-android-0.1.0-dev.954-dev-unsigned.apk` (release `dev-20261122-96333e9`) installed on a Samsung Galaxy S24 Ultra (Android 17) and **crashed the moment it opened**. The phone's crash log showed the same failure a day earlier.
2. The cause, from the log: `NoSuchMethodException: androidx.work.impl.WorkDatabase_Impl.<init>`.
3. With the fix (below), a local build opened, connected to a OneMind box and showed live data.

Screenshots from that run (status and navigation bars cropped): [home](../../mobile/docs/screenshots/android/01-home.png), [OS updates](../../mobile/docs/screenshots/android/02-os-updates.png), [More](../../mobile/docs/screenshots/android/03-more.png).

## Words you need

- **APK:** the Android app file you install by hand ("sideload").
- **R8:** the tool that shrinks a release app by deleting code it thinks is unused and renaming the rest.
- **WorkManager:** Android's library for background jobs (the app's background tasks use it). It keeps its job list in a small database built with **Room**, which generates a class `WorkDatabase_Impl` that is only created by name at runtime.
- **adb:** Android Debug Bridge, the USB tool that installs apps, reads logs and forwards ports.

## Why it crashed, in plain words

R8 saw that nothing in the code calls `new WorkDatabase_Impl()`, because Room creates it by name when the app starts. So R8 deleted its constructor. At startup Android asked for that constructor, found none, and the app died before showing anything. Tests did not catch it because no test opens the release APK on a phone or emulator.

## The fix

Two "keep" rules for R8, set through `expo-build-properties` in [`mobile/app.json`](../../mobile/app.json):

```text
-keep class * extends androidx.room.RoomDatabase { <init>(); }
-keep class androidx.work.impl.WorkDatabase_Impl { *; }
```

"Keep" tells R8 not to delete or rename those classes. The first rule protects every Room database, so a later library with the same pattern does not break the same way.

## How to repeat it on the Mac

You need Android Studio (it brings Java and the Android SDK), a phone with **USB debugging** on (Settings → About phone → tap Build number 7 times → Developer options → USB debugging), and a USB cable. No emulator image is needed for a real phone.

```sh
# 1. Build the release APK (from mobile/, about 5-10 minutes the first time)
export ANDROID_HOME=$HOME/Library/Android/sdk
export JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home"
npm ci
bash scripts/android-release-build.sh ./out 955 0.1.0-dev.955-local

# 2. Install it on the phone
adb devices                      # the phone must say "device"
adb install -r out/onemind-android-0.1.0-dev.955-local-dev-unsigned.apk

# 3. A throwaway box on the Mac (repo root; port 8080 may be taken, so 8099)
ONEMIND_PORT=8099 make -C core run

# 4. Let the phone reach the Mac's box through the cable
adb reverse tcp:8099 tcp:8099
```

In the app: **Hub address** `http://127.0.0.1:8099`, then **Use an access token instead**, token `dev-owner-token-change-me`, then **Connect with the token**. That token is public in the repo (`core/examples/tokens.example.yaml`): use it only on a throwaway box.

Why `adb reverse`: it makes `127.0.0.1:8099` on the phone point to port 8099 on the Mac, through the USB cable. The box then never has to listen on your Wi-Fi.

If the app crashes, read why with `adb logcat -d -b crash | tail -40`.

## Is this the official design?

Mostly, with one real mismatch. The official look is the founder's design picks of 2026-11-21 (Atlas base, Sovereign colours, today's logo), written down in [`DESIGN.md`](../../DESIGN.md) and design issue #757. Checked against the code on 2026-11-26:

| Part of the look | Phone app | Matches? |
|---|---|---|
| Colours | Generated from the same source as the dashboard (`ui/src/tokens/tokens.ts` → `mobile/src/ui/tokens.generated.ts`); `npm run tokens -- --check` says up to date | **Yes** |
| Dark background and surfaces (stone `#151311`, `#191715`) | Used | **Yes** |
| Teal for selection, links and focus | Used | **Yes** |
| Logo | Today's logo, original drawing | **Yes** |
| **Primary buttons red** ("red is the general button colour", DESIGN.md "Primary action" `#d11826` / `#fb605a`) | **Teal.** `mobile/src/ui/bits.tsx` paints a primary button with `accent`; the dashboard's `.om-btn-primary` uses `action` (red). The phone's code comment still points at the old dashboard rule | **No: drift** |
| Contour wallpaper, ten theme packs, Appearance settings | Not on the phone; the phone follows the system light or dark mode only | Not built for the phone (DESIGN.md describes the desktop) |

**The bigger gap is the layout, not the colours.** The agreed design includes five phone screens (renders 13a to 13e in the founder's final design pack, kept outside the repo): a greeting ("Good afternoon, Maya. 3 things need you"), a "Needs you" card with a red **Review and decide** button and hold-to-approve for physical actions, app tiles with their icons, live sensor cards with sparklines, a machines row, the Contour wallpaper, and five tabs **Home, Map, Approvals, Apps, Me**. The built app is a plain list of health rows with tabs Home, Apps, Approvals, Activity, More, and has no Map. The app was built before the picks (phone wave P). Moving it to them is now tracked in #1225 (Home, merged in #1228), #1226 (Approvals) and #1227 (app page), with the spec in `docs/design/atlas-phone/`.

So "Scan the box's code" and "Connect" are teal on the phone but would be red on the dashboard. The fix is small (primary buttons use `action` and `action-text`, plus a test), and it is a separate change from the crash fix.

## What this teaches us

- **A green build is not a working app.** Every nightly built and passed its checks, and every one crashed on open. The next step is a CI smoke test that starts the release APK on an Android emulator and fails if it crashes.
- **Release builds differ from debug builds.** R8 only runs in release, so a crash like this never shows up while developing. Test the release APK.
- **Libraries that create classes by name need keep rules** (Room, WorkManager, anything using reflection).

## Check yourself

1. Why did the app build fine but crash on open?
2. What does a "keep" rule tell R8?
3. Why does `adb reverse` mean the box does not need to be on your Wi-Fi?
4. Which test would have caught this before it shipped?
