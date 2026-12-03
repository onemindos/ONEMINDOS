<!-- SPDX-License-Identifier: Apache-2.0 -->
# Tablet and foldable layouts

The phone app is one code base for phones, tablets (S24 Ultra is a phone; Tab S, iPad) and foldables. Layout follows the
window's width, not the device: `src/ui/layout.ts` uses Android's window size classes, which also cover split screen and a
half-folded Fold.

| Width (dp) | Class | What changes |
|---|---|---|
| under 600 | compact | The phone layout everywhere. |
| 600 to 839 | medium | Unfolded Fold in portrait, small tablets. List and detail side by side. |
| 840 and up | expanded | Tablets in landscape, DeX. Same two panes, wider detail. |

## Built
- `TwoPane` (list left, detail right) and `useTwoPane()`.
- Needs you: waiting requests as rows beside the request being reviewed. Same cards and rules; a row only selects,
  Approve and Refuse (hold to approve, passkey, biometrics) stay in the detail pane.
- Other screens keep one column but stop at a 720 dp reading width instead of stretching across a tablet (`Screen`).
- Tests start in a phone-sized window (`jest.after-env.ts`) and set their own width for the wide cases.

## Next screens for the same pattern
Inbox (alerts and notifications with the request beside them), Files (folders and the file), Apps (list and the app page).
Each is a small change once its detail is a component of its own; do them one per PR with a screenshot on a tablet.

## Honest limits
- `app.json` still sets `"orientation": "portrait"`. Android 16 documents that it ignores that lock on windows of 600 dp
  and up for apps that target API 36; on iPad the lock gives up multitasking. Whether to unlock rotation for tablets only
  needs a native config (expo-screen-orientation) and a look at every screen in landscape; not decided here.
- Not yet seen on a tablet, an unfolded Fold, an iPad simulator or the Android emulator at 840 dp; the arrangement is
  covered by Jest only. Screenshots on the Android tablet emulator and the iPad simulator come with the next device run.
