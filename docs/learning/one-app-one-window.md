<!-- SPDX-License-Identifier: Apache-2.0 -->
# One app, one window

The OneMind desktop uses one window ID per app under D-016. Addresses keep the page and its permission checks. Opening another address of the same app brings the existing window forward and changes the page within it.

| App | Window ID | Addresses |
| --- | --- | --- |
| Legacy | `legacy` | `/legacy`, `/apps/legacy`, and saved records at `/apps/legacy/records/…` |
| OneMap | `map` | `/map`, `/onemap`, `/apps/map`, `/apps/onemap` |
| Projects | `work` | `/work`, `/projects`, `/apps/work`, `/apps/projects` |
| Library | `library` | My books at `/apps/library` and Offline at `/library` |

Every other app at `/apps/<id>`, and each Market browser at `/browser/<id>`, shares a page with the others and still has its own window: `app:notes`, `browser:firefox`. An address that only leads on to a screen, such as `/apps/files`, uses that screen’s window. `windowIdForScreen` in `dashboard/src/screens/registry.ts` is the one place that decides this. Saved windows keep only their address, so windows saved by an older version come back in the right one.

My books appears when the gateway reports the native Library app as available. Offline remains a Pro screen. The dock recognizes the old `app:library` pin at its saved position and uses one tile for both tabs. Library’s engines keep their existing interfaces. My books uses Calibre-Web at `/v1/native-library/library`, and Offline uses Kiwix at `/v1/content`. The OneMap and Projects commands remain `onemind map` and `onemind work`.

## Debian

Debian 13 supplies the session and browser. The desktop image uses greetd 0.10.3-4, labwc 0.8.3-1, Cage 0.2.0-2 and Chromium 156.0.8078.159-1~deb13u1. The route and tab code is shared by the browser UI across desktop, phones and iPads.

## Access

The gateway authorizes records and catalogue requests as before. The browser uses the route’s existing view rule and asks for catalogue content only from the selected eligible tab. Library pin compatibility changes the display of saved preferences. It does not grant access to catalogue data.
