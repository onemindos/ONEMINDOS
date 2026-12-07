# Proposal: contract-first app architecture (one manifest, one capability contract)

**Date:** 2026-12-07 · **Status:** PROPOSAL, research only, no code changed · **Angle:** contract-first.
**Serves:** the founder call of 2026-12-07 ("ONE combined architecture structure ... a BASE for plugins ... our ENHANCED version"). It builds on D-003 (one app with modules, each module a normal Market app), D-026 (custom apps), D-027/D-028 (approvals), D-035 (API/CLI/MCP native), D-036 (export), D-039 (community apps use the same doors) and BD-15 (third-party host plugins off). It reopens none of them.
**Inputs:** the four maps in this folder (`map-gateway-and-contracts.md`, `map-frontends.md`, `map-plugins-and-market.md`, `map-os-and-daemons.md`). Debian versions come from the trixie package index; anything not checked is marked UNVERIFIED.

## 0. The answer first

**Every OneMind app and every plugin becomes one signed bundle described by one file, `onemind.app.yaml` (apiVersion `onemind.app/v1`, kind `App`).** The file declares who the app is, which API operations it owns, the capability each operation needs, what it publishes, which screens it offers, which Debian engines run underneath and how it is tested. The gateway, the SDK, the CLI, MCP, the dashboard, the phone and the desktop all *read* that file; none of them keeps its own list. OneMind's own apps use exactly the same file and the same SDK as outsiders. "Enhanced" is not a different kind of app: it is an extra bundle that `extends` a base bundle and is signed with the OneMind key.

Terms used below, one line each:
- **Manifest:** the YAML file that describes an app. **Bundle:** the manifest plus its signed files (code, images, screens).
- **Capability:** a named permission such as `files.write` or `radio.transmit`, with an effect class (read, write, destructive, actuate).
- **Effect class:** how dangerous an operation is; it decides whether a person must approve (D-027).
- **Profile:** where a bundle comes from and how far it is trusted: `system`, `verified`, `community`, `local`.
- **Engine:** the Debian program underneath (restic, direwolf, Samba ...). **Adapter:** the thin OneMind code that drives the engine.

## 1. The architecture in one paragraph and one picture

A Debian package is the engine. A small adapter (a gateway module, an `onemindd` subcommand, or a container) drives it and is the only code that touches it. The adapter exposes **operations** that are listed in the app's manifest; each operation names one **capability**. The gateway is the single contract point: it registers the route scope, the approval rule, the audit name and the event name *from the manifest*, so an app cannot invent its own gate, queue or names. The OpenAPI document and the SDK are generated from the operations. Every surface (dashboard, desktop, phone, CLI, MCP) is a **shell** that reads `/v1/app-registry` and draws the app's declared screens: generic renderers for declared screens, and native screens only where an enhanced bundle supplies one.

```text
 SURFACES (shells)  dashboard/desktop (web)   phone (Expo)   CLI (`onemind <app> <op>`)   MCP (tools)
                    ── all read GET /v1/app-registry + /v1/surfaces; draw declared screens ──
                          generic renderer (onemind.screen/v1)  |  native screen from an ENHANCED bundle
 ──────────────────────────────────────────────────────────────────────────────────────────────────────
 SDK                @onemind/sdk (TS) + Go SDK, generated from OpenAPI, which is generated from manifests
 ──────────────────────────────────────────────────────────────────────────────────────────────────────
 GATEWAY CONTRACT   manifest loader → for each operation: route scope, capability check, effect class →
 (core/)            approval (ActionService, one queue) → audit name `<app>.<op>.<outcome>` → event subject
                    + app registry, surface registry, export/import, backup units, parity check
 ──────────────────────────────────────────────────────────────────────────────────────────────────────
 ADAPTER / DAEMON   gateway module (system only) | onemindd subcommand / host.sock kind | k3s container |
                    Flatpak | sysext tool pack (OneMind-signed only, BD-15)
 ──────────────────────────────────────────────────────────────────────────────────────────────────────
 DEBIAN ENGINE      restic, samba, direwolf, libhamlib-utils, flatpak, systemd-run ... (trixie packages)
```

## 2. The unit of composition: what an app or plugin IS

An app is **one manifest with these sections** (all optional except identity; a section an app does not use is simply absent):

| Section | What it says | Replaces today |
|---|---|---|
| `metadata` | id, name, icon, colour, publisher, version, licence, `compat.onemind` range | thin `builtin_apps/*/manifest.yaml` (43 files) |
| `profile` | `system` / `verified` / `community` / `local` (who may install it, which signature counts) | the signed list `system-apps.json` (12 ids) stays the authority for `system` |
| `extends` | base bundle id and version range (only enhanced bundles) | nothing (new) |
| `runtime` | `gateway-module` (system only), `daemon`, `container`, `flatpak`, `toolpack`, or `declarative` (no code at all) | spread over router modules, `onemindd` slots, Market `spec.workload` |
| `engines` | Debian packages with a minimum version; or a pinned upstream binary **with the reason Debian is not enough** | `deploy/engines.yaml` (30 entries, 9 shipped engines missing, per map 4) |
| `operations` | one row per API operation: `operationId`, method + path, `capability`, `effect`, optional `mcp: read/request` | 306 regex route scopes, 86 hand `register_type` calls, `HUMAN_ONLY` list |
| `capabilities` | `provides:` what other apps may call; `needs:` data grants, other apps' capabilities, host grants (E2) | three authorization vocabularies (map 1 §6) |
| `events` | subjects it publishes and subscribes, in one grammar `onemind.app.<id>.<event>` | 109 free-text `publish_event` sites, three subject grammars |
| `screens` | per screen: `kind: declared` (an `onemind.screen/v1` file) or `kind: native` (a named component an enhanced bundle ships), plus where it appears (launcher, Spaces panel, settings, map layer, card) | `screen.ts` glob, phone `launcher.ts` tables, `AppRoute` branches |
| `surfaces` | search, share, notifications, map layers, backup units, export format | the 14 full descriptors' blocks (Files has them; Map, TAK, Legacy do not) |
| `roles` | which household roles see it | thin-manifest `roles` |
| `tests` | conformance suite to run: export/import round trip (D-036), parity, adapter contract | the 14-row human checklist in `docs/apps/README.md` §2 |

**Example: the base Radio bundle (proposed, not in the repo).** It uses the real OneRadio table (`sdk/schema/onemind.oneradio.json`, served by `core/onemind_core/oneradio.py:2`) and real trixie packages (`direwolf 1.7+dfsg-2+deb13u1`, `libhamlib-utils 4.6.2-1+b1`).

```yaml
apiVersion: onemind.app/v1
kind: App
metadata: {id: radio, name: Radio, icon: Radio, publisher: onemindos, version: 1.0.0, licence: Apache-2.0,
           compat: {onemind: ">=1.0 <2.0"}}
profile: system
runtime: {kind: daemon, unit: onemind-radio.service}      # adapter drives the engines below
engines:
  - {debian: libhamlib-utils, min: "4.6", purpose: rig control (rigctld)}
  - {debian: direwolf, min: "1.7", purpose: APRS / AX.25 soundcard modem}
operations:
  - {id: radio.status,   http: GET /v1/oneradio,          capability: radio.read,     effect: read,    mcp: read}
  - {id: radio.tune,     http: POST /v1/radio/tune,       capability: radio.control,  effect: write,   mcp: request}
  - {id: radio.transmit, http: POST /v1/radio/transmit,   capability: radio.transmit, effect: actuate} # RF out = physical: per-command approval (D-027)
capabilities:
  provides: [radio.read, radio.control, radio.transmit]
  needs:    [{host: device, match: {subsystem: usb, tag: ID_SOFTWARE_RADIO}}]   # E2 host grant, owner approves
events:
  publishes: [onemind.app.radio.packet_received, onemind.app.radio.tuned]
screens:
  - {id: radio.home,     kind: declared, file: screens/home.json, places: [launcher, spaces]}
  - {id: radio.settings, kind: declared, file: screens/settings.json, places: [settings]}
surfaces:
  map_layers: [{id: aprs, source: {event: onemind.app.radio.packet_received}}]
  backup: [{kind: table, name: radio_profiles}]
  export: {format: json, schema: onemind.radio.export/v1}
roles: [owner, adult]
tests: [conformance/export-roundtrip, conformance/parity, adapter/hamlib-dry-run]
```

From that file, without hand edits elsewhere: the route scopes, the three approval rules, the audit and event names, the MCP tools (`radio_status`, `request_radio_tune`; never a plain tool for `transmit`), the CLI group (`onemind radio status|tune|transmit`, generated from the operations), the launcher and Spaces entries on every surface, the backup unit, the export, and the parity rows.

## 3. BASE versus ENHANCED

**The base (open, everyone gets it, Apache-2.0 in this repo):**
- The manifest schema, the capability contract and its conformance tests.
- The gateway contract (loader, one approval queue, audit, events, registry), the SDKs, the generated CLI and MCP.
- The shells and the **generic screen renderers** for `onemind.screen/v1` on web and phone. The schema already exists (`sdk/schema/onemind.screen.schema.json`, 356 lines); no client renders it yet (a grep for it matched only unrelated `onemind.screen*` names).
- A **base bundle for every native app**: its operations, capabilities, declared screens and engines. A base Files works on any surface with the generic renderer.

**What OneMind adds (the enhanced version):** an extra bundle per app, `extends: files@^1`, signed with the OneMind key, that may add:
- native hand-built screens (the editor, the map canvas, the photo grid: the list in `docs/design/ONEMIND-APPS.md`),
- extra operations and AI tools (still declared, still gated),
- system-only runtimes (a gateway module, a host-socket kind, a sysext tool pack).

An enhanced bundle **may not** loosen anything in the base: it cannot change an operation's effect class or skip the approval queue. The loader checks this.

**How they stay one codebase:** both live in one folder per app (proposed `apps-native/<id>/base/` and `.../enhanced/`, or the existing `core/onemind_core/<id>/` plus `dashboard/src/screens/<id>/`), in one repo (D-035), built in one CI. The enhanced part is only *more* declarations and code on the same contract, so a test that passes on the base must still pass with the enhanced bundle loaded.

**Flag for Zeus:** this proposal reads "enhanced" as *trusted and richer*, not *closed source*. ONEMIND-APPS principle 1 says everything a person touches is in this repo under Apache-2.0 (`docs/design/ONEMIND-APPS.md:37`). If "enhanced" is meant to be a paid or closed layer, that touches D-001 (open core) and D-035/D-036 ("no paid edition can switch export off"), and needs a founder decision. The structure works either way: the enhanced bundle is a separable signed file.

## 4. The plugin model

**What a plugin can add**, and the runtime that carries it:

| Adds | Runtime | Isolation | Who may ship it |
|---|---|---|---|
| Screens, cards, settings pages | `declarative` (screen files only, no code) | rendered by the host; data only through declared read operations | anyone |
| API operations, AI tools, automations | `container` on k3s (E1), tools via E6 | own namespace, network policy, app principal + dispatch token (`routers/plugin_tools.py:68`) | anyone (signed) |
| Device or engine adapters | `container` with a bridge (integration door, `sdk/contracts/integrations.md`) + E2 host grant | grant is exact and owner-approved; actuation is per-command (`integration.actuate`) | anyone (signed); host grants for third parties stay closed until opened (`PLUGIN-SDK.md:59`) |
| Map layers | `declarative` (`surfaces.map_layers`) fed by the plugin's own events | host draws the layer; the plugin never touches the map code | anyone |
| Desktop GUI programs (e.g. a ham-radio GUI kit) | `flatpak` (trixie `flatpak 1.16.6`) | Flatpak sandbox (bubblewrap 0.12.0 underneath) | anyone; launch is an approved request (existing `.path` handshake) |
| Host tools and drivers (kernel modules, udev rules, CLI tools from Debian) | `toolpack` = signed systemd-sysext image (E3/E4) | read-only overlay, signature checked at merge | **OneMind only** (BD-15) until LT-VM-01 passes (brief 30:133, :362) |
| Code inside the gateway process | `gateway-module` | none beyond Python | **OneMind `system` only, never a plugin** |

**Isolation and permissions.** One gate for all: every operation of every bundle goes through the same `ActionService` (`core/onemind_core/actions.py:614`). Effect `read` needs only the capability grant; `write` and `destructive` file a request a person approves (bypass only for low-risk digital, D-027); `actuate` always needs a person or a certified safety control, per command. A new plugin starts on "Always ask" (D-028/D-039). A plugin gets **only** the capabilities in `needs:` that the owner granted at install; asking for more means a new version and a new approval. AI reaches a plugin exactly like a person's client: through its declared operations, read tools plus request-only tools.

**Signing and trust tiers.** Reuse the built E9 signer and verifier (`internal/plugin/artifact/sign.go`, `internal/plugin/verify/revocations.go`, owner keys in `core/onemind_core/plugins/owner_keys.py`):
- `system`: OneMind key **and** listed in the signed `system-apps.json` (a manifest cannot claim this itself).
- `verified`: publisher key plus OneMind countersignature plus a passing app gate (countersignature is deferred today, map 3 §2).
- `community`: publisher key the owner enrolled.
- `local`: the owner's own key, for custom apps (D-026). This closes the gap "custom apps have no signing policy" (`appstore/custom.py:18`).
Debian has `cosign 2.5.0` for container image signatures; whether to adopt it beside the repo's own signer is UNVERIFIED and not proposed here.

**Surviving OS updates.** The rule: **no bundle ever writes into the read-only image.**
- Containers live on k3s storage; declarative bundles live in the gateway database; Flatpaks in `/var`. A RAUC A/B update does not touch them.
- Tool packs are tied to one OS release (systemd-sysext refuses an image whose `extension-release` does not match; whether `systemd-sysext` ships in the trixie `systemd 257.13` package is UNVERIFIED). OneMind rebuilds and signs tool packs per release and ships them next to the update.
- Before an update installs, the gateway compares every bundle's `compat.onemind` range with the new version and lists any that will be switched off, so the owner sees it before rebooting, and the health-gated rollback brings the old set back.

**Offline install.** A bundle is one file (proposed `<id>-<version>.onemind`): manifest, signature, OCI image layout for containers, sysext `.raw` or Flatpak bundle if any, screen files. It can be carried on USB and imported from the dashboard, phone or `onemind app import <file>`. Verification is fully offline: pinned keys, plus the revocation list that rides along with each OS update. This fits the sovereign rule (no outside account) and the box-first offline goal.

## 5. Reusing what exists, and what must change

| Existing piece | Reuse | Must change |
|---|---|---|
| Market manifest `onemind.app/v1alpha1` (`sdk/schema/onemind.app.schema.json`, 79 apps) | becomes the one schema, promoted to `v1` | add `profile`, `extends`, `operations`, `engines`, `screens`; keep `spec.plugin` / `spec.extensions` as aliases for one release |
| Built-in descriptor (`onemind.builtin.schema.json`, says it is "the same manifest as a Market app", map 3 §1) | merge into the `system` profile | stop reading only signed-list ids; `messages`/`reminders` descriptors stop being ignored (`builtins.py:4-6`) |
| Thin manifests (43) | generated from the new manifest during migration | removed at the end |
| Sockets E1, E2, E6, E9 (built) | carry `container`, host grants, tools, signing | E2 opened to third parties only by founder decision; E6 tools become ordinary `operations` |
| E5 UI slot (schema + validator, no renderer) | becomes `screens` + `onemind.screen/v1` | **build the renderers** (web first, phone second): the largest missing piece |
| E3/E4 sysext (OneMind-only), E8 profiles, E10 | `toolpack` runtime; a profile = a bundle of bundles | E4/E8/E10 stay designed until needed; BD-15 unchanged |
| E7 NATS | `events` section | one subject grammar `onemind.app.<id>.*`; flag that this touches `sdk/schema/onemind.subjects.json` and D-029 naming |
| `/v1/app-registry` (`routers/app_registry.py:1-25`) | the **only** "what apps exist" list | built from manifests; `/v1/builtin-apps` and per-kind lists become views of it |
| `/v1/surfaces` (`surfaces/registry.py`, read only by MCP) | the list of slots each app fills | every shell reads it (dashboard, phone, desktop, CLI) |
| Surface parity (`sdk/tools/surface-parity`, ratchet) | stays the guard | derives its rows from `operations`; exemptions shrink as screens become declared |
| `ActionService` + `register_type` (`actions.py:711`) | the one gate | action types registered from manifests; Files' own `files_requests` queue (`routers/files.py:515`) and other private approve paths fold in |
| Route scopes (`identity/scopes.py:89`) | stay the enforcement | registered from `operations.capability` instead of 306 hand regexes |
| SDK (`@onemind/sdk`, Go SDK) | stays the only client (D-039) | generate the TS and Go clients, not only types (map 1 §10) |
| `onemind app new` (Market scaffolds) | becomes F5 for every profile | `--profile system` makes the base bundle, tests and screens |

## 6. Migration without a rewrite

The order keeps every app working at every step: the loader reads old and new files side by side, and each app moves when its manifest passes conformance.

1. **Schema and loader (no app changes).** Promote the schema to `onemind.app/v1` with the new sections. Teach the loader to read the 43 thin manifests and 14 descriptors and **produce** the new form in memory. Add one conformance test that every app's in-memory manifest validates. Nothing user-visible changes.
2. **Shells read the registry.** Phone launcher and dashboard launcher read `/v1/app-registry`; the hand tables in `mobile/src/apps/launcher.ts:6-15` become a fallback, then go. This removes the "exists on web but not phone" drift (map 2 §16).
3. **Generators.** From `operations`: route scopes, action types, MCP tools, the CLI group, parity rows. Hand-written Go CLI files stay for enhanced behaviour only.
4. **First proof: Radio (OneRadio).** Why Radio: it is new (2026-12-06), small, read-mostly, already Debian-native (direwolf, hamlib), has no stored user data to migrate, and it touches every section (engine, daemon, host grant, actuate effect, map layer, CLI, MCP). Done means: one manifest, no hand registration anywhere else, all surfaces show it, conformance green.
5. **Second proof: Files.** The hard case: it already has a full descriptor, so it proves the merge; and folding `files_requests` into the one approval queue proves the "one gate" claim.
6. **Then by daily use:** Backups, Settings, Approvals, Photos, the records apps (Notes, Contacts, Calendar ... these already share one generic API, so they move as a group), then Reminders (#1299) on the finished template.
7. **Last, the rich apps:** Map, TAK, Legacy, Calls. Each gets a base bundle (operations, declared screens, bridge) and an enhanced bundle (its native screen). TAK moves onto `spec.extensions.bridge` that already exists for it (map 3 §4). **Terminal is flagged:** it lives in the rescue console with its own TLS and audit (`rescue.go:27-52`) on purpose; it should get a manifest for the launcher and CLI, but its shell stays outside the gateway path.

## 7. Risks, and what this proposal is worst at

- **Rich native screens.** Contract-first is weakest exactly where OneMind wants its moat: the map canvas, the editor, the photo grid. The manifest only *names* a native screen; building it on web, phone and desktop is still hand work, three times. The generic renderer helps settings, lists and forms, not the flagship screens.
- **Schema grows into a language.** Every new need tempts a new manifest field. Guard: a field is added only when two apps need it, and the schema has an owner.
- **Big-bang temptation.** Step 1 must truly change nothing visible; if generators and migration land in one train, a failing CI will hide the cause (the "train is not a debugger" rule).
- **Generated gates are only as good as the generator.** A bug in the scope or approval generator opens every app at once. The loader and generator need the strongest tests in the repo, written first, and an Opus review.
- **Third-party reach is limited for a while.** BD-15 keeps host tool packs OneMind-only and E2 host grants are closed to outsiders, so early plugins are declarative or container only. That is a deliberate safety limit, not a flaw, but it means the "open base" is smaller than the word suggests at first.
- **Performance.** Every operation now passes a generic capability check; on the Pi-class box the cost is UNVERIFIED and should be measured in step 3.
- **Event grammar change** touches D-029's subjects and every subscriber; it should land with aliases and a deprecation window, and Zeus should see it as a flagged change.
