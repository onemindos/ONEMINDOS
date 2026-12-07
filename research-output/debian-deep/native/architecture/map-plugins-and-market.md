# Map of today's app structure: plugin sockets, Market, integrations, custom apps, pipeline

**Date:** 2026-12-07 · **Scope:** one slice (extension points and the Market). Read-only study of the repo; no code changed.
**Serves:** the founder call of 2026-12-07 ("ONE combined architecture structure ... a BASE for plugins ... our ENHANCED version"). It builds on D-003, D-026 and D-027 and reopens none of them.
Citations are `path:line` in this repo. "UNVERIFIED" marks anything not checked in code or on the Debian index.

## 1. The answer first

**There is no single app structure today. There are five descriptor shapes, three UI registries and two CLI styles, and the pieces that would join them are partly built.** What exists:

1. **Market app manifest** `onemind.app/v1alpha1`, kind `App` (`apps/immich/onemind.app.yaml:5-6`), schema `sdk/schema/onemind.app.schema.json` (2039 lines). 79 manifests in `apps/`. It is the richest shape: workload, permissions, backup, search, share, notifications, mapLayers, extensions.
2. **Built-in "full descriptor"** `core/onemind_core/<id>/onemind.app.yaml` (14 of them), schema `onemind.builtin.schema.json`. Its own text calls it "the same manifest as a Market app in its built-in profile" (`sdk/schema/onemind.builtin.schema.json:5`). Read only for ids on the signed list (`core/onemind_core/builtins.py:4-6`).
3. **Built-in "thin registry entry"** `core/onemind_core/builtin_apps/<id>/manifest.yaml` (43 of them), schema `onemind.builtin-app.schema.json` (`builtin_apps/__init__.py:13`, class `:30`). Eight lines: id, name, icon, color, route, panels, cli_group, state, kinds, roles. This is the only descriptor Legacy, Map, TAK, Calls, Devices and Terminal have (`builtin_apps/legacy/manifest.yaml`, `onemap/manifest.yaml`, `tak/manifest.yaml`).
4. **Integration** (lane J "one door"): not a new shape, an ordinary Market app with `spec.plugin` and `spec.extensions.bridge` (`sdk/contracts/integrations.md:11-14`).
5. **Custom app**: a Git repo holding a Market-shaped `onemind.app.yaml`, read as data and gated (`core/onemind_core/appstore/custom.py:1-18`). Same shape as 1.

**Evidence that the join is started:** `GET /v1/app-registry` already returns one row per app of every kind (`builtin | market | custom | community | desktop`) with `open`, `panels`, `verbs`, `search`, `mcp_tools` (`core/onemind_core/routers/app_registry.py:1-25,54`). The CLI reads it (`cmd/onemind/cli/builtin_records.go:29`). The gateway also states the goal in code: a built-in is "the same manifest as a Market app" (`onemind.builtin.schema.json:5`), and a test fails if a descriptor block stops validating against the App schema (`core/tests/test_builtin_conformance.py`).

**Evidence that it is not finished:**
- Most native apps use shape 3 only, so they declare no permissions, backup units, search provider or notification topics (shape 2 does).
- No Market app in `apps/` declares `spec.extensions` (grep found none), so the plugin sockets run only against test fixtures (`internal/plugin/validate/testdata`, `core/tests`).
- `GET /v1/surfaces` (what every app plugs into) has no consumer in dashboard, mobile, desktop or CLI source (grep found none). Only the MCP catalogue reads it (`core/onemind_core/surfaces/registry.py:1-29`).
- The UI layer is hand-wired per app (section 4).

**Verdict for the designers:** the base already has a good spine (a manifest, a signed system list, a surface registry, an approval gate, a dispatch token, a bridge). It has no *UI contract* and no *one descriptor*. Design the common structure as "one manifest, three profiles (builtin, market, community), one registry, and one screen contract", not as a new system.

## 2. The ten sockets (E1-E10): designed versus built

Defined in `research-output/29-PLATFORM-ECOSYSTEM-MARKETPLACE.md:19-31` (tenth, E10, added in `01` rev. 4). Phase-1 subset in `docs/leap/dev/PLUGIN-SDK.md:56-64`. Plain words: a **socket** is a fixed place in the OS where an add-on plugs in; the add-on never edits the OS.

| Socket | What it is | Status today (evidence) |
|---|---|---|
| E1 Market/app controller | Install, update, remove an app from its manifest | **Built.** `core/onemind_core/appstore/`, `executors.py`, actions `app.install/update/remove`; custom apps `appstore/custom.py`; 79 manifests |
| E2 Capability broker (host grants) | Declared, owner-approved exceptions: device node, GPU, host network, realtime | **Built for OneMind's own use.** `hostgrants/kinds.py:1-20`, `broker.py`. PLUGIN-SDK phase 1 gives third parties "nothing, restricted pods only" (`PLUGIN-SDK.md:59`) |
| E3 Host sysext/confext | Signed overlay images lay files over the read-only OS | **Built, OneMind-only.** `internal/hostext/` (ddi.go, pkcs7.go), `core/onemind_core/machines/extension.py`; third parties barred by BD-15 (brief 30:133) |
| E4 Driver packs | Per-vendor signed kernel-module sysext | **Designed**, CI step described in brief 30:240; no driver-pack code found in `os/` or `internal/` |
| E5 UI slot | Tiles, typed widgets, sandboxed iframe widgets, settings panels | **Half built.** Schema (`onemind.app.schema.json:334,404`) and validator (`internal/plugin/validate/ui.go`, `ui_bundle.go:34-42`) exist; Market-side card projection in `surfaces/registry.py:191`. **No client renders a plugin tile or iframe** (no `/v1/surfaces` consumer) |
| E6 Capability registry + approval | Plugin tools (`read`, `write`, `destructive`) projected to REST, MCP, CLI | **Built.** `plugins/tools.py`, `routers/plugin_tools.py:20` (`POST /v1/plugins/{id}/tools/{tool}`), `mcp/tools.py`; writes file a `plugin.invoke` request a person approves (`surfaces/registry.py:22-24`) |
| E7 NATS grants | Gateway-mediated subscribe/publish in `evt.app.<id>.*` | **Partly.** Webhook delivery, `spec.extensions.events`/`nats` in schema; direct per-plugin NATS users deferred (`PLUGIN-SDK.md:63`) |
| E8 Profiles | Signed bundle: confext + sysexts + app set | **Designed** (brief 30 line 171); `apps/_bundles/{monitoring,offline-knowledge}` are app bundles only |
| E9 Trust root | Signing, pinning, revocation | **Built for phase 1.** `internal/plugin/artifact/sign.go`, `internal/plugin/verify/revocations.go`, `core/onemind_core/plugins/owner_keys.py`, contracts `sdk/contracts/plugin-artifact-signing.md`, `plugin-owner-keys.md`, `plugin-revocations.md`; OneMind countersignature deferred |
| E10 Boot overlays | Firmware/overlay control through the release pipeline | **Designed**; only a Pi EEPROM check exists (`os/boards/rpi5/rootfs/usr/lib/onemind/rpi5-eeprom-check`) |

Doc drift to flag: `PLUGIN-SDK.md:84` still says "Plugin anything: nothing built". The code now contains a registry, signing, owner keys, revocations, credentials, settings and tool dispatch (`core/onemind_core/plugins/*`, 1309 lines; CLI `cmd/onemind/cli/plugin*.go`). Also `PLUGIN-SDK.md:90` notes the threat model also uses "E1-E5" for exploits.

## 3. Building blocks that exist

| Block | What it does | Files | Used by |
|---|---|---|---|
| App manifest + schema | One YAML says what an app is, needs and adds | `sdk/schema/onemind.app.schema.json`; Go copy `sdk/schema/embed.go` | all 79 Market apps, custom apps, integrations |
| `validate-apps` | 14 checks: schema, ids, icon, kustomize, digest pins, limits, namespace, host ports, plugin rules, desktop streaming, provenance, update fields | `sdk/tools/validate-apps` (header lines 3-31) | CI for every `apps/<id>` |
| App gate | CI sets `tier` (verified / community / blocked) from scan results | `sdk/tools/app-gate`; tiers: 20 verified, 9 community, 50 blocked of 79 | Market apps |
| Plugin validator, packer, signer | `onemind plugin init/validate/pack/sign/inspect/card` | `internal/plugin/{validate,artifact,scaffold,verify}`, `cmd/onemind/cli/plugin*.go` | plugin authors |
| Plugin runtime | Principal, dispatch token, credentials, settings, tools | `core/onemind_core/plugins/*`, `routers/plugin_*.py` | installed plugins |
| Router modules | Every feature is one file with `register()` and `ORDER` | `core/onemind_core/routers/__init__.py:4-37` (135 modules) | all gateway features |
| Route scopes | Per-route permission scope | `identity/scopes.py:89`, 418 call sites in `routers/` | all |
| Signed system list | Which ids are "Built in", cannot be faked by a manifest | `os/rootfs/layers/onemind/usr/lib/onemind/system-apps.json`, `systemlist.py:32` | 12 native apps |
| BuiltinGate / descriptors | One switch-off gate, MCP tools, Settings pages, backup units from a descriptor | `core/onemind_core/builtins.py:135,183` | 12 apps (14 descriptors) |
| Built-in registry + records | Generic records API (notes, contacts, ...) | `builtin_apps/__init__.py`, `records.py`, `routers/builtin_apps.py:31`; CLI `apps records` | ~15 record-style apps |
| One app registry | One row per app of every kind | `routers/app_registry.py:38` | CLI `registry --all`, launcher |
| Surface registry | What each enabled app plugs into; refuses what it cannot prove | `surfaces/registry.py`, `routers/surfaces.py:39` | MCP catalogue only |
| Host grants broker | Owner-approved device/GPU/host-network/realtime | `hostgrants/*`, sandbox policy | OneMind apps |
| Bridge intake | App posts events/assets through gateway | `routers/bridges.py:15`, `bridges.py` | integrations, connectors |
| Integration door | Device registry, `integration.actuate` (physical, per-command approval), stop | `integrations.py:94`, `routers/integrations.py:24`, `sdk/contracts/integrations.md`, `sdk/integrations/{adapters,conformance}` | MAVLink, MQTT, camera, mapped adapters |
| Connectors | Pull from outside accounts (GitHub, Drive, Todoist) | `core/onemind_core/connectors/`, `spec.extensions.connector` | Files/Work imports |
| Custom app pipeline | Git ref to commit, validate, static check, image scan, revision, approve | `appstore/custom.py:1-18`, `appstore/imagescan.py:1-15` | custom apps (D-026) |
| On-box sandbox | transient systemd unit: no network, memory cap, read-only FS | `core/onemind_core/sandbox.py:34,50` | file parsers (not apps) |
| Dashboard screen registry | One `screen.ts` per screen, found by glob | `dashboard/src/screens/registry.ts:6-12`, `types.ts` | ~60 screens |
| Phone launcher | Opens a built-in by id | `mobile/src/apps/launcher.ts:6-30` | phone |

## 4. Patterns that repeat versus one-offs

**Repeats (good, keep as the base):**
- *Router module with `ORDER`* (`routers/__init__.py:4`): add a file, no shared list. All 135 modules follow it.
- *Screen file with glob discovery* (`dashboard/src/screens/registry.ts:6`; "How to add a screen" `dashboard/README.md:72`).
- *Everything that changes something files an action an owner approves* (`plugin.invoke`, `app.install`, `integration.actuate`; D-027).
- *Descriptor to derived surfaces* (MCP tools, Settings pages, backup units come from the descriptor, `builtins.py:6-13`).
- *Signed list beats self-declaration* (`systemlist.py:3-9`; `validate-apps` check 11 for `_system`).
- *Records apps*: one generic API, per-app panels (`builtin_apps/records.py`, `dashboard/src/apps/registry.ts:29-70`).

**One-offs (each is a place a new app author must also touch):**
- *Hand-kept phone map* `tabs` and `screens` objects in `mobile/src/apps/launcher.ts:6-15`: a new native app needs an edit here to open natively.
- *Per-app dashboard folders* under `dashboard/src/apps/<id>/` and pages under `dashboard/src/pages/` (279 files), unrelated to `screens/<id>/screen.ts`.
- *CLI*: 177 hand-written Go files in `cmd/onemind/cli/`; only record apps get `apps records <id>` for free (`builtin_records.go:43-46`).
- *Route prefix choice*: `/files`, `/map`, `/tak` versus `/apps/legacy` (`builtin_apps/*/manifest.yaml` `route:`; `dashboard/src/apps/ownScreens.test.tsx:23`).
- *TAK*: bespoke router `routers/tak.py:35` (ORDER 344) plus `core/onemind_core/tak/`, a CoT bridge and enrol code, not built on `spec.extensions.bridge` although that shape exists for it.
- *Legacy*: `core/onemind_core/legacy/` runtime with its own provider/model layer, while the manifest says `state: records` (`builtin_apps/legacy/manifest.yaml`).
- *Map*: `maptwin.py`, `geo/`, `routers/map_twin.py` (ORDER 254) and a separate mobile `MapLibreMap.tsx`; the Market-side `mapLayers` block only reaches clients through the unconsumed surface registry.

## 5. What an author touches today to add one feature end to end

**A. A native OneMind app (example: a new "Radio" screen).**
1. `core/onemind_core/<id>/` code and `routers/<id>.py` (`register`, `ORDER`, `register_route_scope`).
2. `builtin_apps/<id>/manifest.yaml` (thin entry); optionally `core/onemind_core/<id>/onemind.app.yaml` plus an entry in `system-apps.json` (image change, so an OS update).
3. Run `make -C sdk gen` and commit `sdk/openapi/onemind-v1.json` (CLAUDE.md rule); SDK code is generated, not committed.
4. Dashboard: `screens/<id>/screen.ts` plus a page in `pages/` (or `apps/<id>/`).
5. Phone: a screen under `mobile/src/` and an edit to `launcher.ts`.
6. CLI: a new Go file in `cmd/onemind/cli/` and its registration in `root.go`.
7. MCP tool: an action type plus `mcp_tools` name; a `changes/` fragment; tests in all of the above.
That is 6 or 7 parts, in 4 languages, with no checklist generated from one source. Only step 1 and 4 are discovery-based.

**B. A Market app (container).** Create `apps/<id>/` with `onemind.app.yaml`, `icon.svg`, `manifests/` (kustomize), digests pinned; run `validate-apps`; CI runs the app gate; the owner approves `app.install`. It then appears in `/v1/app-registry` and opens through `spec.web` (a proxied web UI). **It cannot add a native screen**: its UI is its own web page.

**C. A plugin (declarative).** `onemind plugin init`, edit `spec.extensions`, `onemind plugin validate/pack/sign`, owner enrols a key, owner approves install. It can add tools (E6), events (E7), settings, alerts, tiles/widgets (E5 schema only).

## 6. How a third party adds a screen, a driver, an AI tool, a map layer

| Want | Path that exists today | Built? | Missing |
|---|---|---|---|
| **A screen** | `spec.web` (own web UI behind the gateway proxy), or `spec.extensions.widgets/tiles/settings` (declarative cards; iframe widget under `ui/`) | Web proxy: yes. Cards: schema + validator + surface projection, no client renders them | A dashboard/phone "plugin slot" renderer; a per-plugin origin (UX-P2); phone iframe decision (`PLUGIN-SDK.md:87`) |
| **A device driver** | Integration: app + `spec.plugin` + `bridge` with `dataClass: public`, device identity, `integration.actuate`, Stop (`sdk/contracts/integrations.md` sections 1-4); SDK adapters in Python (`sdk/integrations/adapters`) | Gateway + registry + SDK + conformance: yes | Host-level driver (kernel module, udev) only via E3/E4, OneMind-only (BD-15); third-party host grants not open |
| **An AI tool** | `spec.extensions.tools` with `effect: read/write/destructive`; REST `POST /v1/plugins/{id}/tools/{tool}`, MCP projection; write needs approval; `actuate` never a plain tool | Yes (E6) | Agent Skills projection (deferred); no real Market app uses it yet |
| **A map layer** | `spec.mapLayers` with source `emits` from the app's own bridge (`onemind.app.schema.json:1539`, `surfaces/registry.py:191-268`); a device asset with a position shows on OneMap automatically (`integrations.md` section 2) | Server side yes | Clients do not read `/v1/surfaces`; the device-asset path is the only live one |

## 7. The pipeline (scan gate, sandbox)

- **In CI:** `validate-apps` (14 checks, `sdk/tools/validate-apps:3-31`) then `app-gate` writes `tier`. Today 20 verified, 9 community, 50 blocked (most blocked by fixable CRITICAL CVEs, e.g. `apps/immich/onemind.app.yaml` tier note). Market gates are informational for OS merges (founder rule 2026-12-02).
- **On the box:** `imagescan.py` runs a pinned Trivy as a hardened k3s Job (`imagescan.py:1-15`); `custom.py` refuses an install without a passing scan newer than 7 days (`custom.py:10-14`). Pod rules come from `sandbox`/policy (no hostNetwork/hostPath/privileged unless a host grant, `hostgrants/kinds.py:14-16`).
- **Gap:** custom apps have no signing policy (`custom.py:18`, `SigningPolicy` at `:56`); building a Containerfile and private repos are not built.
- **Debian-native check:** `systemd-run` sandbox (`sandbox.py:34`) and sysext are systemd features; the index lists `systemd-container 257.13-1~deb13u1`, `bubblewrap 0.12.0`, `flatpak 1.16.6`, `apparmor 4.1.0`, `python3-jsonschema 4.19.2` in trixie. Trivy and kustomize have no Debian package (index returned none, only Go libraries for kustomize), so the repo's own pinned binaries stand, which fits "build only when Debian has none" but the PR should say so. Whether `systemd-sysext` ships in `systemd` or `systemd-container` on trixie: UNVERIFIED.

## 8. The eight biggest inconsistencies between apps

1. **Three descriptors for "a built-in".** Thin `builtin_apps/*/manifest.yaml` (43), full `<id>/onemind.app.yaml` (14), signed list (12). Legacy, Map, TAK, Calls, Devices, Terminal have only the thin one, so they declare no search, share, backup units or permissions.
2. **Descriptors without a list entry.** `messages` and `reminders` have full descriptors but are not in `system-apps.json`, so their descriptor is ignored (`builtins.py:4-6`; checked by script).
3. **Route prefixes differ:** `/files`, `/map`, `/tak` versus `/apps/legacy` and `/apps/<id>` for record apps.
4. **Three UI registries in the dashboard:** `screens/<id>/screen.ts`, `apps/registry.ts` record screens, and 279 loose `pages/` files. The phone has a fourth, hand-kept (`launcher.ts:6-15`); whether the desktop shell (`desktop/src/`) reads the registry was not found (UNVERIFIED).
5. **Ids differ across layers:** the built-in id `onemap` versus the dashboard screen id `map` (`screens/map/screen.ts`) versus the phone tab `Map` (`launcher.ts:6-8`); `oneradio` versus `tak` for radio.
6. **CLI is hand-built per app** (177 files) with `cli_group` only a label in the descriptor; record apps alone get generated commands.
7. **Different bus and subject grammar.** Built-ins use `onemind.event.*` (`onemind.builtin-app.schema.json` `nats_subjects`), integrations use `onemind.asset.device.*` and `onemind.plugin.<id>.*`, plugin events use `evt.app.<id>.*` (`PLUGIN-SDK.md:88` flags the mismatch with research 29's grammar).
8. **State vocabulary and data model:** `state: records | existing | unavailable` (builtin schema) versus Market `tier` and `spec.system.class` (container | native) versus plugin "kind" in research 29 versus `kind: App` in the contract (`PLUGIN-SDK.md:89`). A "record" app stores JSON revisions (`records.py:1`); Files, Backups, Legacy, TAK each own tables and routes with no shared storage contract.

## 9. Recommendation for the designers (no decision made here)

- Keep `kind: App`, one manifest, with **profiles**: `builtin` (ships in image, signed list), `market`, `community`. Build on #604's direction.
- Make `/v1/app-registry` plus `/v1/surfaces` the only list every client reads (dashboard, phone, desktop, CLI, MCP). Retire the hand-kept lists (`launcher.ts`, thin manifests).
- Define one **screen contract** (a ScreenDef-like block in the manifest) so a plugin slot renders the same way for OneMind and outsiders. This is the largest missing piece.
- Generate CLI groups and MCP tools from the manifest for every app; hand-written Go stays only for "enhanced" behaviour.
- Decide whether Legacy, Map, TAK and Calls are "base plus enhanced" apps: the base is a manifest with tools, tiles and a bridge; the enhanced part is OneMind's own screen on top. Flag for Zeus: BD-15 keeps host plugins OneMind-only, so "outsiders on the base" means container and declarative plugins first.
