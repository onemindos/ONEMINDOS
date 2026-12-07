# Proposal: one app structure, designed from the user and the builder outward

**Angle:** start from what a daily user and a community builder experience, then derive the technical structure.
**Serves:** D-003 (one app shell with modules), D-035 (apps complete in the OneMind app; API/CLI/MCP native; app template F5), D-036 (export), D-039 (community apps through the plugin doors), D-041 (Spaces and kits), sockets E1-E10 (`research-output/01-FOUNDATION-DECISION.md:109`), and the founder call of 2026-12-07: one combined structure, an open BASE, and OneMind's ENHANCED version on top.
**Status:** research proposal. It changes no locked decision; conflicts are flagged in section 7.

**Answer first:** every OneMind app and every outside plugin is the same thing: **one signed folder with one manifest** (`onemind.app/v1`, the Market manifest promoted out of alpha). The manifest lists what the app **contributes**: screens, API operations, AI tools, device types, map layers, automations, settings, backup units and export. The shell, the CLI, MCP and the phone read those contributions from one list (`/v1/app-registry`) instead of from hand-kept tables. The BASE is the contract, the SDK, the shell and a plain version of each app, all under Apache-2.0. ENHANCED is OneMind's own richer screens and host-level powers, shipped as an **overlay manifest on the same app id**, in the same repo, signed with the system key. A builder runs `onemind app new`, `onemind app dev` and `onemind app pack`, and the result installs offline from a USB stick.

Terms used below:
- **Manifest:** a small YAML file that says what an app is and what it adds.
- **Contribution:** one thing an app adds to OneMind (a screen, a tool, a map layer).
- **Contribution point:** a named place that accepts contributions (the launcher, the map, the AI tool list).
- **Shell:** the frame every app runs inside (the Spaces desktop, the phone app, the tray).
- **Overlay:** a second manifest that adds to a first one without copying it.

---

## 1. The architecture in one paragraph and one picture

A **Debian engine** does the real work wherever Debian has one (Samba, restic, chrony, CUPS, Flatpak). A thin **adapter** wraps it: inside `onemindd`, or behind the root host socket for the 11 fixed host kinds (`internal/host/host.go:33-47`), or in a container on k3s for apps and plugins. The **gateway** is the only door. Every app's operations, scopes, action types, audit names and events are **declared in its manifest** and registered from it. Every change goes through the one `ActionService` approval gate (`core/onemind_core/actions.py:527`). The **generated SDK** (TS, Go, Python) is the only client. The **shell** on each surface renders the app's contributions from the registry. The surfaces are the Spaces desktop (web, Tauri hub, box screen), the phone, the `onemind` CLI and MCP for AI. What the user sees and what the builder writes are the same list.

```text
  USER sees                        BUILDER writes                 TRUST decides
  ───────────────────────────────  ─────────────────────────────  ───────────────────
  Spaces desktop · phone · tray    screens:   (schema or code)    system / verified /
  onemind <app> CLI · MCP tools    commands:  (from operations)   community / local
        ▲  renders contributions        │
  ┌─────┴───────────────────────────────▼───────────────────────────────────────┐
  │ SHELL  launcher · Spaces panels · command bar · settings · search · share   │
  │        map layers · approvals inbox · export · notifications   (BASE, open) │
  └─────▲───────────────────────────────────────────────────────────────────────┘
        │ @onemind/sdk (generated TS / Go / Python; one client per surface)
  ┌─────┴───────────────────────────────────────────────────────────────────────┐
  │ GATEWAY CONTRACT  /v1/app-registry (one list) · OpenAPI · scopes · events   │
  │   ONE approval gate (ActionService) · ONE audit chain · capability grants   │
  │   registered FROM manifests: operations, actions, audit/event names, tools  │
  └─────▲────────────────────▲───────────────────────────▲──────────────────────┘
        │ in-process module   │ k3s container (E1/E6)      │ host socket / sysext
  ┌─────┴──────────┐   ┌──────┴───────────────┐   ┌────────┴──────────────────────┐
  │ built-in app   │   │ plugin / Market app  │   │ system adapters (onemindd,    │
  │ (Python, ours) │   │ (any language)       │   │ host.sock kinds, E3 sysext)   │
  └─────▲──────────┘   └──────▲───────────────┘   └────────▲──────────────────────┘
        └────────────── DEBIAN 13 ENGINES (samba, restic, chrony, flatpak, cups…) ┘
```

## 2. The unit of composition: what an app or plugin IS

**From the user's side,** an app is one icon that appears everywhere it should: in the launcher, as a Space panel, in the command bar, in Settings, in search and share, on the map, in the approvals inbox, in "export my data", and as an `onemind <app>` command and AI tools. Today that is 12 places in 6 formats (`map-gateway-and-contracts.md` item 12). The phone needs 5 or 6 hand edits (`map-frontends.md` item 13), so apps silently go missing on one surface.

**From the builder's side,** an app is one folder:

```text
radio/
  onemind.app.yaml        # the ONE manifest (profile, contributions, permissions)
  service/                # code: Python module (builtin) or container image source (plugin)
  screens/                # optional hand-built React/RN screens; else schema screens
  export/                 # D-036 exporter + round-trip test fixture
  tests/                  # conformance kit runs these + the contract checks
  enhanced.yaml           # OPTIONAL overlay, only in OneMind's own apps (section 3)
```

**Manifest fields.** These are the existing Market schema fields (`sdk/schema/onemind.app.schema.json`), with three additions marked NEW:
- `metadata`: id, name, version, licence, tier. The tier is set by CI (`schema:214`).
- `spec.profile` (NEW): `builtin` (in the gateway process), `container` (k3s), `plugin` (container plus extensions) or `desktop` (Flatpak GUI).
- `spec.operations` (NEW, replaces `routes.owns`/`calls`): each REST operation with its OpenAPI id, scope and **effect** (`read`, `write`, `actuate`, `sensitive`, `destructive`). From this one line the gateway registers the scope and the action type, the CLI gets a command, MCP gets a read tool or a `request_` tool, and surface parity knows the operation exists.
- `spec.events` (NEW): the audit and event names the app may emit. This gives the catalogue that is missing today (346 free-text `audit.append` sites, `map-gateway-and-contracts.md` item 8).
- Already in the schema: `spec.extensions` (widgets, tiles, settings, alerts, tools, bridge, connector, nats), `mapLayers`, `search`, `share`, `jobs`, `backup`, `data`, `permissions`, `requires`, `compat`, `web`, `desktop`, `notifications`.
- `spec.screens` (from the builtin descriptor): each screen has an id, a kind (`schema` | `records` | `code` | `frame`) and its Space panel size.

**Example (Radio/TAK, real ids from the repo).** It covers screens, a device type, a map layer, AI tools and approvals in one file.

```yaml
apiVersion: onemind.app/v1
kind: App
metadata: {id: radio, name: Radio, version: 1.0.0, license: Apache-2.0}
spec:
  profile: builtin
  screens:
    - {id: radio, kind: code, panel: [2, 2]}          # the hand-built TAK screen (enhanced)
    - {id: radio-markers, kind: records}               # base: generic records screen
  operations:
    - {id: tak.bridge.get,         effect: read}       # routers/tak.py:184
    - {id: tak.markers.list,       effect: read}       # routers/tak.py:250
    - {id: tak.bridge.enroll,      effect: sensitive, action: tak.cert.enroll}    # tak/bridge.py:58
    - {id: tak.bridge.certificate, effect: sensitive}
  actions:
    - {type: tak.bridge.connect, class: actuate}       # tak/bridge.py:556, approval required
  events: [tak.bridge.connected, tak.marker.seen]
  devices: [{kind: tak-endpoint, shows_on_map: true}]
  mapLayers: [{id: cot, source: {emits: tak.marker.seen}}]
  extensions: {tools: [{name: list_markers, effect: read}]}
  backup: {units: [{kind: table, name: tak_markers}]}
  export: {formats: [cot-xml, geojson]}                # D-036
  roles: [owner, adult]
```

Today the same app is a 13-line thin entry with only `[list_apps, get_app]` as MCP tools (`core/onemind_core/builtin_apps/tak/manifest.yaml`), and it lives in four places on the web (`map-frontends.md` item 19).

## 3. BASE versus ENHANCED

**The BASE is what everyone gets,** OneMind and outsiders alike. All of it is Apache-2.0 (D-001) and all of it is in this repo:
1. **The contract:** the manifest schema, the contribution points, the effect classes and the approval rules.
2. **The shell and its slots:** launcher, Spaces panels, command bar, settings host, map-layer host, search, share and the approvals inbox. These are the five E5 slots that exist on paper today (`map-frontends.md` item 10), plus the shell points listed above.
3. **The generic renderers:** the records screen (`dashboard/src/apps/BuiltinAppScreen.tsx:19-73`), schema screens (#641 web, #642 phone) and the sandboxed frame for plugin UI (D-039).
4. **The SDK and tools:** `@onemind/sdk`, `onemind app new|dev|check|test|pack` (the verbs exist in `cmd/onemind/cli/app_source.go:17-42`), the conformance kit and the export round-trip test.
5. **A base edition of each native app,** built only from base contribution points. Example: Files-base is list, upload, trash and quotas on schema screens. It must work with the overlay removed.

**ENHANCED is what OneMind adds,** in the same app folder:
- Hand-built screens, where schema screens are not good enough. D-035 already names them: Notes, Calendar, Map, Recorder, Scanner, Approvals and Photos (`docs/design/ONEMIND-APPS.md`, section "Which apps get hand-built screens").
- **System-tier powers** that only the OneMind key may claim: host kinds through `host.sock`, E3 sysexts (BD-15), E4 driver packs, E10 boot overlays, and `onemindd` subcommands.
- Curated kits: Space presets (D-041) that bundle apps and panels.

**How the two stay one codebase:**
- `enhanced.yaml` is an **overlay** with `extends: radio`. It may only **add** contributions. It never replaces an operation, and it never declares a private one.
- Each enhanced screen is still just a `code` screen bound to **public** operations. The rule: no enhanced feature calls an operation that is missing from the OpenAPI document.
- One CI check, `base-holds`, builds every native app twice: with the overlay and without it. The base build must pass the conformance kit. This proves outsiders can build what we build, minus the system tier.
- One release. The system list (`system-apps.json`) signs base and overlay together.

## 4. The plugin model

**What a plugin can add, and where it runs.** Each contribution runs in the lowest-privilege runtime that works. Package versions below are from the Debian 13 package index.

| Contribution | Runtime | Socket | Why this runtime |
|---|---|---|---|
| Screen | Schema screen (renders on every surface), or a frame on its own origin with CSP from declared domains | E5 | No plugin code runs inside the shell (D-039, `docs/design/PLUGIN-UI.md:3`) |
| API operations, background work | Container on k3s; calls back through signed plugin tools | E1 + E6 | Already built, with exact grants (`routers/plugin_tools.py:68`) |
| AI tool | `extensions.tools` with an effect; writes are request-only | E6 | The approval gate applies unchanged |
| Device or engine adapter (userland) | Container with host grants (device node, GPU, host network) | E2 | Survives OS updates; no host write access |
| Host driver, OS tool pack | systemd-sysext image (systemd 257.13 in trixie; the exact package that ships the `systemd-sysext` binary is UNVERIFIED) | E3 / E4 | **System tier only** (BD-15). Must match `compat` with os-release |
| Desktop GUI program | Flatpak (flatpak 1.16.6, xdg-desktop-portal 1.20.3) | (new: E1 `desktop` profile) | Debian-native sandbox for windowed apps on labwc; portals mediate files and camera |
| Map layer | `mapLayers` with source `emits` (an event subject) or a GeoJSON operation | E6 | Served server side today; the shell host is the new part |
| Automation | Declared trigger plus an action request; never a direct actuation | E6 + ActionService | "AI never actuates without approval" applies to plugin automations too |
| Bus access | Gateway-mediated subjects | E7 | Per-plugin NATS users stay planned (D-029) |

**Isolation and permissions.**
- Every plugin action type goes through `plugin.invoke` into the same `ActionService` queue. It never gets a private queue. The second queues of today, such as Files' `files_requests` (`routers/files.py:515`), move into it during migration.
- Installation shows the manifest's `permissions`, `egress` and the effect of each tool in plain words. A new app starts on "Always ask" (D-028).
- A physical effect (`actuate` on a device) always needs a person (D-027).

**Trust tiers.** These map onto what exists: the app-gate tiers (`schema:214`) and the private-tier trust keys (`core/onemind_core/plugins/key_models.py:2`).

| Tier | Signed by | May contribute | Who installs |
|---|---|---|---|
| system | OneMind release key (E9, after the D-031 ceremony) | everything, including host kinds, sysext, onemindd | ships in the image |
| verified | author key, countersigned by the catalogue after CI and review | container, tools, schema screens, frame UI, map layers, E2 grants | owner, one approval |
| community | author key only | the same, minus E2 grants; writes are always request-only | owner, with a warning |
| local | the owner's own key (D-026 custom apps) | the same as community; `dev` mode only on the lab ring | owner |

**Signing tools in Debian 13:** cosign 2.5.0 (OCI images), minisign 0.12, signify-openbsd 32 and sq 1.3.1. The existing E9 trust root signs the manifest and the system list. Signing container images with Debian's cosign is a suggestion only; its fit with the E9 format is UNVERIFIED.

**Surviving OS updates.**
- Containers and Flatpaks live on the data partition, so a RAUC A/B swap does not touch them.
- Sysexts declare `compat` (already in the schema). After an update, the gateway refuses to merge a sysext whose compat does not match. The RAUC health gate rolls back if a system sysext breaks boot.
- Manifests carry `compat.contract: v1`. The gateway serves at least one older contract version.

**Offline install.**
- `onemind app pack` makes one `.omapp` file: the manifest, its signature, the OCI archive and any Flatpak bundle.
- `onemind app install ./radio.omapp` works from USB with no network.
- The **plugin registry is a git repository** of manifests, signatures and image digests. `apps/` is already one, with 79 apps. An owner can mirror it to the box, so catalogue browsing works offline too.

**The builder's day:**
1. `onemind app new radio --profile plugin --template records|map-layer|device|tool`. The existing templates are declarative, telemetry and container (`app_source.go:33`).
2. `onemind app dev` against a lab VM. It hot-reloads schema screens and re-registers operations on save.
3. `onemind app check` runs the conformance kit, the export round-trip and the parity checks.
4. `onemind app pack`, then open a PR to the git registry. CI sets the tier.

The generator stays in the Go CLI. Debian has cookiecutter 2.6.0, but builders also work on Mac and Windows, and the templates must ship inside the one `onemind` binary. The PR that changes the generator must say so.

## 5. Reusing what exists, and what must change

**Reuse unchanged:**
- The router `register()` + `ORDER` pattern (`routers/__init__.py:1-10`).
- `ActionService` and the audit chain.
- `/v1/app-registry` (`routers/app_registry.py:1-54`), which already returns one row per app of every kind.
- `screen.ts` glob discovery on the web.
- E1, E2, E6 and E9 as built.
- `validate-apps` and app-gate tiers.
- The surface-parity ratchet.
- Kanidm roles.

**Must change:**
1. **One manifest.** Merge the 43 thin `builtin_apps/*/manifest.yaml`, the 14 `<id>/onemind.app.yaml` and the Market `v1alpha1` into `onemind.app/v1` with `profile`. `system-apps.json` stays as the signed list of which ids are system tier. Fix the `messages` and `reminders` descriptors, which are ignored today (`builtins.py:5-7`).
2. **Register from the manifest.** The gateway reads `operations`, `actions` and `events` and calls `register_route_scope` and `register_type` itself. Hand calls stay legal during migration, and a test fails if a hand call is not in the manifest.
3. **One list for clients.** The dashboard, phone, desktop tray and CLI read `/v1/app-registry` plus `/v1/surfaces`, which has no client consumer today (`map-plugins-and-market.md` item 8). The phone's hand lists (`mobile/src/apps/launcher.ts:6-15`, `launcherModel.ts:19-50`) become generated.
4. **Generated clients.** TS and Go clients are generated from OpenAPI, not hand-written (`client.ts`, 899 lines). The CLI generates a default command group from `operations`, and hand-written Go files only override it.
5. **The shell renders the E5 slots** and the sandboxed frame. Spaces kits reference manifest ids, so a kit can say "install these apps" (with approval). This settles the double meaning of "kit" (`map-frontends.md` item 11).
6. **One id per app** across all layers. For example, `onemap`/`map`/`Map` becomes `map`, and `oneradio`/`tak` becomes `radio`, with aliases for one release.

## 6. Migration without a rewrite

The order is chosen so that each step ships alone, behind the parity ratchet:
1. **Contract first (no app code moves):**
   - Publish `onemind.app/v1` with `profile`, `operations`, `events` and `screens`.
   - Write a converter that turns every existing thin entry and descriptor into a v1 manifest.
   - Add a conformance test that compares what each manifest declares with what the gateway really registered. Today's drift shows up as a list, not as broken apps.
2. **Generate the client lists:** the phone launcher, the dashboard dock fallback and the CLI help, all from `/v1/app-registry`. This deletes hand tables and changes no screens.
3. **The proof app is Files.**
   - It already has the richest descriptor (`core/onemind_core/files/onemind.app.yaml`) and sits in two descriptor formats.
   - It has its own approval queue to fold into `ActionService`.
   - It is used daily, so drift is noticed fast.
   - Done means: one manifest, operations registered from it, a base build that passes without `enhanced.yaml`, the phone launcher entry generated, and the export round-trip green.
   - Reminders (#1299) stays the D-035 reference for new apps; it does not need conversion because it is being built on the template.
4. **First base-plus-enhanced split with plugin-shaped parts: Radio/TAK.** It exercises a device type, a map layer, AI tools and actuate approvals. It depends on #1306 and #1260 being green first.
5. **Then, in order of daily use:** Backups (it sits in two onemindd slots), Map, Devices, Calls, Legacy, Settings.
6. **Terminal comes last, and may stay outside.** The owner shell lives in the rescue console with its own TLS and audit chain (`cmd/onemindd/rescue.go:27-52`). Section 7 explains why.

Each converted app removes its parity exemptions, and the ratchet locks the gain.

## 7. Risks, and what this proposal is worst at

- **Worst at deep OS features.** Terminal and rescue, the installer, Secure Boot (Lane S) and host kinds do not fit "an app is a manifest" well. They need their own trust path, and forcing them in would weaken the rescue console's independence. Proposal: they appear in the registry as read-only system entries, with no plugin contribution points.
- **Worst at rich, fast screens.** Schema screens will feel limited for the map, editors and media. That is why ENHANCED exists. But it means outsiders building a rival map get a frame on its own origin, not native rendering. The "outsiders can build what we build" promise holds for function, not for polish.
- **A public contract freezes us.** Once outsiders build on v1, renaming fields costs a version bump. Mitigation: keep v1 small, every object closed (the schema already is), and two contract versions served at once.
- **Too many tiers for a solo founder to run.** Four tiers plus catalogue countersigning is review work. Mitigation: the community tier needs no human review, only CI.
- **Signing depends on the ceremony.** The system and verified tiers need the D-031 keys. No production keys exist yet (`map-gateway-and-contracts.md` item 14).
- **Frames on the phone.** React Native webviews are a weaker sandbox than a browser origin. Plugin frame UI on the phone should start read-only (UNVERIFIED how strong Expo's webview isolation is).
- **Flags for Zeus (nothing reopened):**
  - Flatpak as the runtime for third-party desktop GUI apps is a **new choice**, not in DECISIONS.md. It fits Debian-native-first, but it needs a decision.
  - A shared `radio` id would rename `tak` across layers. D-032 names TAK, so the user-facing name stays his call.
  - Sysext stays system-tier only, consistent with BD-15.
