<!-- SPDX-License-Identifier: Apache-2.0 -->
# OneMind phone splash check

Refs #762. Use an Android 14 phone, an iPhone and a paired lab box. Install release-mode test binaries from the PR head alongside the live app where possible. The splash image and colour are compiled into the native binary. Use the staged Android build and the signed iOS test build, since Expo Go and debug builds may use a different splash.

1. With the lab box reachable, force-stop OneMind on Android or quit it from the iPhone app switcher. Cold launch it. Verify that the OneMind mark is centred on black and that Home opens after the initial refresh without a blank flash.
2. Take the phone off the lab network and the mesh, then cold launch again. Verify the native splash yields to the in-app loader, with the mark at the same position and size. Verify the app opens its navigation within ten seconds even if Home is still loading. Open **You** from the avatar, then return to Home and wait for the unreachable-box notice. Reconnect and confirm it recovers. Background and foreground the app to check that the splash stays dismissed.
3. Turn on Reduce Motion in iOS Accessibility or remove animations in Android Accessibility. Repeat the offline cold launch and verify that the in-app mark and indicator stay still. Restore the original accessibility setting afterward.
4. On an unpaired lab install, cold launch and verify the Connect screen appears without waiting for a hub.

| Device | OS version and app commit | Reachable | Offline and recovery | Reduced motion | Unpaired |
| --- | --- | --- | --- | --- | --- |
| Android 14 phone | Pending | Pending | Pending | Pending | Pending |
| iPhone | Pending | Pending | Pending | Pending | Pending |

Record both handoff frames if possible. Keep account names, box addresses and other private information out of shared evidence.
