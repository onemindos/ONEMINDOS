<!-- SPDX-License-Identifier: Apache-2.0 -->
# F11 Media, News and Library engines

2026-12-01 · D-001 and D-035

Use Jellyfin for video and music, FreshRSS for feeds, and Calibre-Web for
books. Each is already a Market entry with a separate container. Navidrome
and Audiobookshelf are also already in the Market. The recorded gate results
allow Jellyfin and Navidrome and still block Audiobookshelf, FreshRSS and
Calibre-Web. The native apps report the recorded blocked tiers and installed status. By
December 1 all five checked-in scan reports were older than the seven-day
fresh-install gate, including the two recorded passes. An approved scan must
be refreshed before a new install. An engine's installed data remains its source of truth.

The gateway uses read-only queries to the installed k3s service with a
separate service credential. Only the owner can see catalogue entries. News
summaries are converted to plain text before rendering. The box resolves fixed
Market service names and uses no outside discovery service or client SDK.

For an installed test engine, the operator can configure a credential file
readable only by the gateway using one of these environment settings.

- `ONEMIND_NATIVE_LIBRARY_JELLYFIN_CREDENTIAL_FILE` carries its API token.
- `ONEMIND_NATIVE_LIBRARY_FRESHRSS_CREDENTIAL_FILE` carries the Google Reader
  API login response's Auth value.
- `ONEMIND_NATIVE_LIBRARY_CALIBRE_WEB_CREDENTIAL_FILE` carries a dedicated
  reader's username and password separated with a colon.

The app does not play, download or sync engine items. It reads recent
catalogue metadata or article summaries inside OneMind. Existing Market
app setup and scan requirements apply before connecting a library.

Licences are the existing Market declarations and upstream source terms.
Jellyfin is GPL-2.0, FreshRSS is AGPL-3.0 and Calibre-Web is GPL-3.0.
They run as separate programs. The gateway uses their protocols and carries
no third-party engine code.

[Jellyfin API](https://api.jellyfin.org/) ·
[FreshRSS Reader API](https://freshrss.github.io/FreshRSS/en/developers/06_GoogleReader_API.html) ·
[Calibre-Web OPDS source](https://github.com/janeczku/calibre-web/blob/master/cps/opds.py)
