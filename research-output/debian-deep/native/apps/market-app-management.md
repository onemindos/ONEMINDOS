# Market, installed apps and plugins: daily-use audit

Audited 2026-12-07 against the `research-debian-deep` checkout. Read-only. Debian facts come from the shared package index (Debian 13 "trixie"). Licence facts come from each package's `debian/copyright` on sources.debian.org. This is not legal advice.

## The answer

**Daily-use ready: almost. Score 6 / 10.**

The machinery is much better than most home-server stores: every install, update, rollback, removal and secret change is a request an owner approves, with a risk card, a scan gate, kept releases, a pre-update data snapshot and a health-gated automatic rollback. The weak spot is not the code. It is **what you can actually install and how it feels**:

- **Only 21 of 79 catalogue apps carry a passing scan record** (49 have a scan that is not "pass", 9 have none; counted from each `apps/<id>/scan.json`). The gateway refuses an app with no passing scan under 7 days old (`apps/README.md:30`). So on day one most of the Market shows "cannot install yet".
- **There is no single "Updates" place.** Update proposals live on a sub-page of the Market (`dashboard/src/pages/market/MarketCatalogue.tsx:46`); the Installed page (44 lines) shows no update badge or "update all".
- **No screenshots, ratings or "what changed" text.** The catalogue row has an icon but nothing else visual (`core/onemind_core/catalog.py:207`).

Fix those three and a normal person can live in it. Everything else is polish.

## Plain-words primer (one line each)

- **Market**: the shop screen. **Catalogue**: the signed list of apps the box knows (`apps/<id>/onemind.app.yaml`).
- **Scan gate**: before install the box checks the app's container images for known security holes and malware.
- **Kit**: a named group of apps installed under one approval.
- **Flatpak / Flathub**: Debian's way to run desktop apps in a sandbox; Flathub is the public shop for them.
- **Plugin**: a small add-on that shows up in five fixed places (Home tile, Map layer, Settings panel, Commands, Dock item).

## Works today

Legend: **Works** = real data end to end. **Partly** = real but limited. **Hidden / stub** = exists but not reachable or not live. **Missing**.

| Feature | Status | Trace (screen -> call -> route -> effect) |
|---|---|---|
| Browse and search the catalogue | Works | `screens/market/screen.ts:11` -> Market page (`pages/Market.tsx`, rails `:31-35`) -> `GET /v1/apps` -> built from manifests (`sdk/contracts/poc-v0.md:61`). Mobile has the same list + search (`mobile/src/screens/AppsScreen.tsx:120`) |
| Install / remove / update an app | Works | Button -> `shell.requestApp('app.install'...)` -> `POST /v1/actions` -> Approvals -> executor (`appstore/service.py:357-379`). CLI: `onemind apps install|remove|update` (`cmd/onemind/cli/apps.go:100-102`) |
| Risk card and plan before approving | Works | `pages/AppRisk.tsx:11-22` -> `GET /v1/apps/{id}/risk` (`routers/risk.py:47`); `GET /v1/apps/{id}/plan` (`routers/apps.py:73`) |
| Scan gate, incl. on-box scan when the CI record is stale | Works | `appstore/boxscan.py:1-30` runs digest resolve, copy, Trivy + ClamAV in a no-network pod. Needs a scanner on the box; without one it does nothing |
| Offline installs of starter apps | Partly | 4 apps ship inside the image (`os/rootfs/starter-apps.txt`: memos, vikunja, adguard-home, ntfy); `appstore/preloaded.py:1-40` lets them install with no internet |
| Start / stop / restart / settings / logs | Works | `pages/AppManagement.tsx:45-48,68` -> `GET /v1/apps/{id}/settings`, `/logs` (`routers/appstore.py:380`, `routers/monitoring.py:127`) |
| Rollback, with optional data restore | Works | `pages/AppRollback.tsx:37` -> `app.rollback`; kept releases + pre-update snapshot (`appstore/releases.py:1-22`, `routers/app_releases.py:86`) |
| Auto-update (off by default) with health watch and auto-rollback | Works | `routers/app_autoupdate.py`, `appstore/autoupdate.py:1-45`; only apps marked `updates.auto: true`, inside the owner's window |
| Market update proposals ("the box says apps X, Y have updates") | Works, hard to find | `data/marketCatalogue.ts:17,21` -> `GET /v1/market/updates`, `POST .../propose`; CLI `onemind market updates --propose` (`cmd/onemind/cli/market.go:46`) |
| App secrets (write-only, sealed) | Works | `pages/ControlHubSecrets.tsx:18`, asked inside the approval (`pages/Approvals.tsx:180`) -> `routers/secrets.py:40,50`; CLI `secrets.go` |
| Per-app backup status | Partly (read-only) | `pages/AppNodeBackup.tsx:30` -> `GET /v1/backups/apps/{id}` (`routers/backups.py:395`); shows state, cannot restore from here |
| Kits (many apps, one approval) | Works, 1 real kit | `appstore/kits.py`, `kitinstall.py`; only `apps/_bundles/offline-knowledge` has a bundle file, `monitoring` has a README only |
| Custom apps (Git, Compose, Helm), community sources | Works | `/custom`, `/bring`, `/sources` routes (`screens/market/screen.ts:16-24`); `appstore/bringany.py`, `sources.py` pin a commit, scan on the box |
| Plugins list, places used, restart/disable/update/rollback | Works | `pages/Plugins.tsx:40-110` -> `GET /v1/plugins` (`routers/plugins.py`); CLI `onemind plugins list|show|settings|keys|host-grants` (`cmd/onemind/cli/plugins_box.go:22`) |
| Desktop apps from Flathub | Works if the host service is up | `pages/DesktopApps.tsx:62-63,110` -> `/v1/desktop-apps/search` -> `desktopapps.py` -> `onemindd host serve` -> Flatpak; says `available:false` with a reason if not |
| Phone Market | Partly | List, detail, risk card, install request (`AppDetailScreen.tsx:51-55`); no plugin or Flathub view seen (UNVERIFIED beyond these files) |
| Ratings, reviews, screenshots, changelog | Missing | No code path found (`grep` of `appstore/` and `pages/market/` for rating/review finds none) |

## Compared with what people expect

Reference products: **Umbrel App Store** (one-tap install, big icons and screenshots, "Update all"), **GNOME Software + Flathub** (screenshots, permissions list, "Updates" tab, restart-needed hints), **Synology Package Center / CasaOS** (installed list with update badges, per-app backup and restore).

What a person would miss here: screenshots and a long description; one Updates tab with "update all" and a plain "what changed"; seeing the permissions a desktop app gets before install; restoring one app's data from a backup (not only the pre-update snapshot); an install that just works for most apps; a "this app is using too much space" view.

## Gaps

Sizes: S under a day, M a few days, L a week or more. Packages are from the index (trixie unless stated).

| # | Gap | Why it matters daily | Size | Debian package / engine | Front-end work | Back-end work |
|---|---|---|---|---|---|---|
| 1 | Most catalogue apps are not installable (scan fail / stale / none) | The Market looks empty-handed; 50 manifests carry a blocked-tier line (grep count) | L | **skopeo** 1.18.0 (main, Apache-2.0 per copyright) can resolve image digests and copy images, replacing the `regctl` step. **Trivy, syft, grype, regctl/regclient: Not in Debian 13** (no row in the index); keep Trivy as our own pinned build. **clamav** 1.4.6 (main) is native for malware. **debsecan** 0.4.20.1 only covers Debian packages, not container contents | Show "why blocked" and "fix = bump to digest X" on the app card | Re-pin and rescan the 49 apps; ship an offline vulnerability DB with the image and refresh it on update; one nightly rescan job |
| 2 | No single Updates tab, no "update all" | Updates are the daily job of an app manager | S | Pattern only: **apt-listchanges** 4.8 (GPL-2+) shows "what changed" for Debian packages; nothing equivalent exists for container apps | Updates tab on Installed (badge per row, "update all" = one `market/updates/propose`) | Add a short `changelog` field to the manifest and signed catalogue; return it in `GET /v1/market/updates` |
| 3 | No screenshots / long text / "what you get" | People install what they can picture | M | **appstream** 1.0.5 (LGPL-2.1+) is Debian's metadata standard (screenshots, descriptions, release notes); **appstream-compose** 1.0.5 builds catalogues from folders | Gallery strip and "What's new" on the app page | Optional `screenshots:` in `onemind.app.yaml`, validated by `sdk/tools/validate-apps`; served as static files from the catalogue |
| 4 | Restore one app's data from a backup | Backup is only useful if you can restore one thing | M | **restic** 0.18.0 (main, BSD-2-clause per copyright; already the stack's backup tool) | "Restore from..." on App > Backups with a snapshot list | `GET /v1/backups/apps/{id}/snapshots`, `app.restore` action (stop, keep current data as a snapshot, restore, start), same shape as `app.rollback restore_data` |
| 5 | Desktop apps: see the sandbox permissions before install | Trust for non-container apps | S-M | **flatpak** 1.16.6 (LGPL-2.1+) already prints permissions; **xdg-desktop-portal** 1.20.3 and **bubblewrap** 0.12.0 are its sandbox; **malcontent** 0.13.0 (GPL-2.0+/LGPL-2.1+) is Debian's parental-control framework and flatpak depends on its library | Permission list on the Flathub result row | Extend `desktopapps.py` to return the app's declared permissions in the install plan |
| 6 | Family age limits for desktop apps | Parents expect the same rule as container apps | M | **malcontent** (above) enforces per-user app limits for Flatpak natively | "Age limit applies" note on the row | Map `/v1/family` limit to malcontent per user; today's coverage of Flathub apps is UNVERIFIED |
| 7 | Flathub needs internet; no offline desktop catalogue | Core promise is offline | M-L | **flatpak** local repo (ostree: **ostree** 2025.2, LGPL-2+) can serve a mirrored subset. **apt-cacher-ng** 3.7.5 (GPL-2) is the OS-package analogue | "Offline set" badge | Build step that mirrors a short list of Flatpaks onto the image or `/data`, like `starter-apps.txt` does for containers |
| 8 | Only 4 starter apps and 1 real kit | First hour is the demo | M | None (our catalogue) | Kit cards for "Notes + Tasks", "Home", "Safety" | Fill `apps/_bundles/*` (monitoring has only a README); grow `starter-apps.txt` by size budget |
| 9 | Disk use per app and "delete data" in one view | Boxes fill up | S | **needrestart** 3.11 is the pattern for "who needs attention"; metrics already exist | Size column on Installed; Delete-data button (typed app id) | `app.delete_data` exists (`actions.py:78,202`); add per-app volume size to `/v1/apps/{id}/metrics` (check first whether it is there: UNVERIFIED) |
| 10 | Plugin install is "go to Market with ?plugins=1" and signing keys are not live | Plugins feel second-class | S-M | None | Real "Install a plugin" tile and a "signed by" chip | Update-signing key ceremony is a founder step, not code |
| 11 | Phone Market: no Updates, plugins or desktop apps | Daily use is on the phone | M | None | Updates list + Approve shortcut on mobile | Reuses existing routes |
| 12 | CLI gaps | Power users and agents | S | None | None | `apps logs/start/stop/settings` not seen in `cmd/onemind/cli/apps.go` (only list, info, install, remove, update plus rollback, releases, backup, access, auto-update) |

Not in Debian 13 (checked in the index): trivy, syft, grype, regctl, regclient, helm, kompose. Our Compose and Helm imports therefore use our own code or vendored binaries; say so in the PR (founder rule).

## Licence notes (per `debian/copyright`)

| Package | Licence | Flag |
|---|---|---|
| flatpak, bubblewrap, appstream, packagekit | LGPL-2.1+ family (packagekit mixes GPL-2+) | Fine to ship and to call |
| malcontent, apt-listchanges, unattended-upgrades | GPL-2.0+ / GPL-2+ | Copyleft: call as separate programs, do not link |
| needrestart | GPL-2 | Same |
| skopeo | Apache-2.0 (one file Expat) | Fine |
| restic | BSD-2-clause (also GPL-3+ and OFL-1.1 items inside) | Fine; check the GPL-3+ part is docs or a helper (UNVERIFIED) |
| clamav | Apache-2.0-Expat, BSD-3, Zlib and more (core is GPL-2, UNVERIFIED) | Signature databases have their own terms; read them before shipping a copy |
| apparmor | GPL-2 | Separate program |
| App catalogue itself | AGPL apps exist (Vaultwarden, Nextcloud, Immich, Grafana, SearXNG) | Fine as separate containers; the source link duty is already honoured on the app page (`pages/AppPage.tsx`, "source" link) |

## The five most valuable fixes, as Codex tasks

### 1. Make the catalogue installable (gap 1)
- **Goal:** at least 40 of 79 apps pass the gate on a fresh box, offline after first sync.
- **Files:** `apps/*/onemind.app.yaml` and `scan.json` (re-pin digests), `core/onemind_core/appstore/boxscan.py`, `imagescan.py`, `os/rootfs/` (vulnerability DB step), `apps/README.md` table.
- **Done when:** a CI job rescans every app weekly and commits results; the Market card says why an app is blocked and what fixes it; `onemind apps list` shows the scan column.
- **Test:** unit tests for digest resolve through skopeo (fake binary), the stale-then-box-scan path, and a "blocked" card; one image-boot case with the scanner and no network.

### 2. One Updates tab (gap 2)
- **Goal:** Installed page shows an update badge per app, a "what changed" line and an "Update all" button that files one request per app.
- **Files:** `dashboard/src/pages/Installed.tsx`, `data/marketCatalogue.ts`, `pages/market/MarketCatalogue.tsx`, `core/onemind_core/appstore/upstream.py`, `sdk/tools/validate-apps`.
- **Done when:** the badge matches `GET /v1/market/updates`; "Update all" calls propose once and shows filed/skipped; nothing runs without approval.
- **Test:** React tests with mocked updates (none, some, skipped with reason); a Python test that `changelog` is returned and length-limited.

### 3. Screenshots and plain "What you get" (gap 3)
- **Goal:** each app page shows up to 4 screenshots and a short description; official apps get theirs first.
- **Files:** `core/onemind_core/catalog.py` (read `screenshots`), manifest schema + `validate-apps`, `ui/` AppDetail, `mobile/src/screens/AppDetailScreen.tsx`.
- **Done when:** a manifest with 2 screenshots shows them on web and phone, offline, from the box; a missing file is refused by `validate-apps`.
- **Test:** schema test (size and count limits, file must exist), UI snapshot test, route test that no remote URL is accepted.

### 4. Restore one app from a backup (gap 4)
- **Goal:** the App > Backups tab lists restic snapshots and offers "Restore this one".
- **Files:** `core/onemind_core/routers/backups.py`, `appstore/releases.py` (reuse the stop, snapshot, restore, start flow), new action `app.restore` in `actions.py`, `dashboard/src/pages/AppNodeBackup.tsx`, `cmd/onemind/cli/appBackupCommand`.
- **Done when:** restore files an approval, keeps current data as a snapshot, brings the app back healthy; failure puts the old data back.
- **Test:** executor test with a fake backup agent (success, mid-failure rollback), UI test for the list, CLI test.

### 5. Desktop apps: permissions and family limit (gaps 5 and 6)
- **Goal:** before asking to install a Flathub app the owner sees what it can touch; a child's age limit blocks the install and the launch.
- **Files:** `core/onemind_core/desktopapps.py`, `desktopapp_params.py`, `internal/flatpak/flatpak.go`, `dashboard/src/pages/DesktopApps.tsx`, `core/onemind_core/family.py`.
- **Done when:** the plan lists permissions in plain words; a limited profile cannot launch a too-old app; Debian's malcontent is wired if it works with our sandbox, otherwise say why we do our own (rule: Debian native first).
- **Test:** Go test on permission parsing, Python test for the family rule, UI test for the permission list.

## Open questions for Zeus

1. Is it acceptable that the first-hour catalogue is **small but all green** (about 20 apps) rather than 79 mostly blocked? This decides fix 1's scope.
2. Do we want **community ratings**? They need an outside service, which breaks "no outside account". Local-only notes ("I use this") would stay sovereign.
3. Should Flathub stay the only desktop shop, or do we mirror a fixed list onto the image (gap 7) so desktop apps work offline?
4. Is "auto-update" meant to be **on by default** for green apps? Today it is off by default (`appstore/autoupdate.py`).
5. Plugins: do we open third-party plugin install before the update-signing key ceremony? Today signing keys exist as a feature but the real key does not.
