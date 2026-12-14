---
pr: pending
branch: Zeus-Delacruz/ci-mobile-module-tests
---
Mobile CI now runs the plain-JVM unit tests of the app's own native modules (every `mobile/modules/*` with `android/src/test`), after the debug APK build. The first such tests are the phone's box-name certificate pin for the away-from-home relay path.
