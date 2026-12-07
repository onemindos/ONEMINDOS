<!-- SPDX-License-Identifier: Apache-2.0 -->
# One app architecture: one contract for every OneMind app and every plugin

**Date:** 2026-12-07 · **Status:** research synthesis, not a decision. Nothing is built or changed by this file.
**Answers:** founder call of 2026-12-07: "The OneMind apps have to have ONE combined architecture structure, and we will let people use plugins in the future: we will just create a BASE for them and we will have our ENHANCED version."
**Builds on:** D-003 (one app shell, each module a normal app with its own `onemind.app.yaml`), D-026, D-027/D-028, D-029, D-035, D-036, D-039, D-041 and BD-15 (`docs/DECISIONS.md`; `research-output/30-NEXT-ULTRACODE-BUILD-BRIEF.md:133`). It reopens none of them; section 9 lists the points that touch them.
**Inputs:** the four maps and three proposals in `native/architecture/`, the judges' verdicts, and spot checks in the repo. The judges picked **user-and-builder-first** as the base. This file is that proposal plus seven parts taken from the other two (listed at the end of section 1). Debian 13 versions come from the package index; anything not checked is marked UNVERIFIED.

## 0. The answer first

1. **One app = one signed folder with one manifest file, `onemind.app.yaml` (`apiVersion: onemind.app/v1`).** Files, Map, Legacy, Radio/TAK, Calls, Backups and every outside plugin all use this one shape.
2. The manifest lists **what the app adds**: API operations (each with a danger level), AI tools, screens, events, map layers, settings, backup units, export, and the **Debian engines** it runs on.
3. The gateway **registers everything from that file**: permission scopes, approval types, audit and event names. The CLI, MCP (the AI tool door), the dashboard, the phone and the desktop all **read one list** (`GET /v1/app-registry`) instead of keeping their own hand-written lists.
4. **BASE** = the contract, the SDK, the shell, the generic screens and a plain working version of every OneMind app. All Apache-2.0 (D-001), all in this repo, all usable by outsiders.
5. **ENHANCED** = OneMind's own extra layer on the **same app id**: hand-built screens (map canvas, file browser, Legacy chat), system-only powers (host socket, signed tool packs) and curated kits. It is an **overlay that may only add**: it can never loosen a danger level or skip the approval queue. The loader checks this.
6. **Debian-native first is built into the structure:** every engine entry must name a Debian 13 package, or a pinned upstream binary with the written reason Debian is not enough. CI checks it.
7. **What changes:** four declaration formats become one (43 thin manifests, 14 descriptors, the Market manifest, and the id list in `system-apps.json`, which stays as the signed trust root). Adding a feature drops from about 12 hand edits in 6 formats to one manifest entry plus the code (`map-gateway-and-contracts.md` §4).
8. **Proof app: Files.** It is used every day, it already has the richest descriptor, and it runs its own second approval queue, which this design must fold into the one gate.
9. **AI agents gain the most:** every operation in every app becomes a read tool or a request-only tool automatically, so "every app is MCP native" (D-035) holds by construction, not by hand.
10. **Nothing user-visible breaks:** the loader reads the old and new formats side by side, and each app moves when its manifest passes a drift test.

## 1. The structure in plain words

Terms, one line each:
- **Manifest:** a small YAML file that says what an app is and what it adds.
- **Engine:** the program that does the real work, a Debian package wherever one exists (Samba, restic, direwolf).
- **Adapter:** the thin piece of OneMind code that drives one engine; the only code that touches it.
- **Operation:** one API call an app offers, for example "list files" or "empty the trash".
- **Effect:** how dangerous an operation is: `read`, `write`, `sensitive`, `destructive`, `actuate` (the five risk classes the gateway already uses, `core/onemind_core/actions.py:711`).
- **Capability:** a named permission an operation needs, such as `files.write`.
- **Shell:** the frame every app runs inside (Spaces desktop, phone app, tray).
- **Overlay:** a second manifest that adds to a first one without copying it (`enhanced.yaml`).
- **Trust tier:** how far a signed bundle is trusted: `system`, `verified`, `community`, `local`.

How it works: a Debian engine does the work. An adapter wraps it: inside `onemindd` (the Go node agent), behind the root host socket, or in a k3s container for plugins. The **gateway is the only door**. Every operation in every manifest goes through one approval gate (`ActionService`, `actions.py:614`) and one hash-chained audit log. The generated SDK is the only client. Each shell draws what the registry says. What the user sees and what the builder writes are the same list.

```text
 USER sees                               BUILDER writes                        TRUST decides
 Spaces desktop · phone · tray           onemind.app.yaml  (+ enhanced.yaml)   system · verified ·
 onemind <app> CLI · MCP tools for AI    service/  screens/  export/  tests/   community · local
        ▲ draws what the registry lists          │
 ┌──────┴────────────────────────────────────────▼──────────────────────────────────────────┐
 │ SHELL (BASE)  launcher · Spaces panels · command bar · settings · search · share ·       │
 │               map layers · approvals inbox · export · notifications · generic screens    │
 └──────▲───────────────────────────────────────────────────────────────────────────────────┘
        │ @onemind/sdk  (generated TS / Go / Python, the only client)
 ┌──────┴───────────────────────────────────────────────────────────────────────────────────┐
 │ GATEWAY CONTRACT  GET /v1/app-registry (ONE list) · OpenAPI · scopes · events · audit    │
 │   manifest loader → per operation: capability + effect → ONE approval gate (ActionService)│
 │   overlay rule: may only ADD · engines rule: Debian package, or pinned + written reason  │
 └──────▲─────────────────────────▲──────────────────────────────▲──────────────────────────┘
        │ in-process module        │ k3s container (E1, E6)        │ host socket · signed sysext
 ┌──────┴──────────┐   ┌───────────┴─────────────┐   ┌─────────────┴───────────────────────┐
 │ OneMind app     │   │ plugin / Market app     │   │ system adapters (onemindd, host     │
 │ (system tier)   │   │ (any language, sandbox) │   │ kinds, tool packs) — OneMind only   │
 └──────▲──────────┘   └───────────▲─────────────┘   └─────────────▲───────────────────────┘
        └──────── DEBIAN 13 ENGINES: samba · restic · chrony · gpsd · direwolf · cups · flatpak ┘
```

**Parts taken from the other proposals** (as the judges asked):
1. A required `engines` field with a reason for each non-Debian choice, checked against `deploy/engines.yaml` and `services.yaml` (from engine-adapter §2).
2. One shared hardened runner (`systemd-run` transient units) for host engines, and one new generic host kind, `engine-action`, **restricted** as section 4 says (engine-adapter §2, §5; judge 2's privilege warning).
3. The overlay may only add, and the loader rejects one that changes an effect or skips the gate (contract-first §3).
4. No bundle ever writes into the read-only image, and before an OS update the box lists the bundles that will be switched off (contract-first §4).
5. `effect` plus a named `capability` on every operation, and `mcp: read | request`, with never a plain MCP tool for an `actuate` operation (contract-first §2).
6. The loader reads old and new formats side by side, and a field joins the schema only when two apps need it (contract-first §6, §7).
7. Start with Files, not Radio. No id renames and no event-name changes in the first wave (judges).

## 2. The base and the enhanced version

| Layer | In the open BASE (everyone, Apache-2.0, this repo) | In OneMind's ENHANCED version (same app id, OneMind-signed) |
|---|---|---|
| Contract | `onemind.app/v1` schema, effect classes, capability names, approval rules, conformance kit | Nothing private: the same contract. An overlay may only add declarations |
| Gateway | Manifest loader, one approval gate, audit, events, registry, export/import (D-036) | Extra operations and AI tools, still declared and still gated |
| SDK and tools | `@onemind/sdk`, generated CLI groups and MCP tools, `onemind app new / dev / check / pack` | Hand-written CLI behaviour that overrides a generated default |
| Screens | Generic renderers: records screen (`dashboard/src/apps/BuiltinAppScreen.tsx:19-73`), schema screens (`onemind.screen/v1`, #641 web, #642 phone), sandboxed frame for plugin UI (D-039) | Hand-built screens where schema screens are not enough: Map, Files browser, Legacy chat, Radio console, Photos, Notes, Calendar, Recorder, Scanner, Approvals (`docs/design/ONEMIND-APPS.md`) |
| Shell | Launcher, Spaces panels, command bar, settings host, map-layer host, search, share, approvals inbox | Atlas design polish, curated Space kits (D-041) |
| Engines | One working adapter per app; container engines for plugins | Host adapters through the host socket, signed tool packs (E3/E4, BD-15), tuned defaults, second engines |
| AI | Read tools and request-only tools for every operation | Legacy skills that combine apps ("back up the photos I shared today"), prompts, summaries |
| Each native app | A **base edition** built only from base parts. Example: Files-base = list, upload, trash, quotas on schema screens. It must work with the overlay deleted | `enhanced.yaml` with `extends: files`, adding the hand-built browser and system powers |

**How they stay one codebase:** both halves live in one app folder in one repo (D-035). One CI check, **`base-holds`**, builds every native app twice, with and without its overlay, and the base build must pass the conformance kit. That proves outsiders can build what OneMind builds, minus the system tier. The honest limit: function matches, polish may not (a rival map gets a sandboxed frame, not native rendering).

## 3. The manifest

| Field | Required | What it says | What the gateway and shells generate from it |
|---|---|---|---|
| `metadata` | yes | id (one id across every layer), name, icon, colour, version, licence, publisher | registry row, launcher, dock, phone entry, AppStream metainfo (`appstream` 1.0.5 in trixie, optional) |
| `spec.profile` | yes | `builtin` (gateway module), `container` (k3s), `plugin` (container plus extensions), `desktop` (Flatpak GUI), `declarative` (no code) | which runtime and sandbox applies |
| tier | never self-declared | set by signature: `system` only if OneMind-signed **and** listed in `system-apps.json` | which powers the bundle may use (section 4) |
| `extends` | overlays only | base app id and version range | overlay merge; loader enforces "add only" |
| `compat` | yes | `onemind` version range, `contract: v1` | pre-update switch-off list |
| `spec.engines[]` | yes if any engine | `debian: <pkg>` + `min`, or `pinned:` + `reason`, or `image:` digest; unit, adapter, licence, swap note | checked against `deploy/engines.yaml` and `services.yaml` |
| `spec.operations[]` | yes if any API | `id` (= OpenAPI operationId), `http`, `capability`, `effect`, `mcp: read/request`, optional `action` type | route scope, approval type, MCP tool, CLI command, parity row |
| `spec.events` | if it emits | event and audit names, in today's grammar (D-029, `sdk/schema/onemind.subjects.json`) | notify catalogue, Legacy context, audit name check |
| `spec.screens[]` | if it has UI | id, kind (`schema` / `records` / `code` / `frame`), places (launcher, Spaces panel, settings, card, map) | routes on web and phone |
| `spec.extensions` | optional | what it adds to other apps: widgets, tiles, tools, map layers, automations (E5-E7, existing schema `sdk/schema/onemind.app.schema.json:329`) | slots on Home, Map, Commands |
| `search`, `share`, `backup`, `data`, `export` | as needed | as in today's Files descriptor; `export` = formats plus round-trip test (D-036) | search provider, share target, backup units, `onemind <app> export` |
| `permissions` / `needs` | as needed | data grants, other apps' capabilities, E2 host grants | install screen in plain words; owner approves |
| `requires.kits` | optional (NEW) | Debian tool kits the app needs switched on (section 6) | "switch on kit" request at install |
| `roles`, `tests` | yes | household roles that see it; conformance suites to run | role gate; CI |

**Real example: Files** (operation ids and paths are the real ones in `core/onemind_core/routers/files.py`; today's descriptor is `core/onemind_core/files/onemind.app.yaml`):

```yaml
apiVersion: onemind.app/v1
kind: App
metadata: {id: files, name: Files, icon: Folder, version: 1.0.0, licence: Apache-2.0, publisher: onemindos}
compat: {onemind: ">=1.0 <2.0", contract: v1}
spec:
  profile: builtin
  engines:
    - {id: files-store, adapter: library:files}              # OneMind's own tables + the files root
    - id: samba                                               # D-017; Debian 13: samba 2:4.22.11
      debian: samba
      unit: smbd.service
      adapter: host:smb                                       # today internal/smb/manager.go
      licence: GPL-3.0-or-later                               # runs unmodified as a Debian package (D-035)
  operations:
    - {id: files.list,           http: GET /v1/files/list,       capability: files.read,  effect: read,        mcp: read}
    - {id: files.ops,            http: POST /v1/files/ops,       capability: files.write, effect: write,       mcp: request}
    - {id: files.quotas.set,     http: PUT /v1/files/quotas/{person_id}, capability: files.admin, effect: write}
    - {id: files.grants.request, http: POST /v1/files/grants,    capability: files.share, effect: sensitive,   action: files.grant}
    - {id: files.trash.empty,    http: POST /v1/files/trash/empty, capability: files.write, effect: destructive, action: files.trash.empty}
  events: [files.uploaded, files.trashed, files.grant.changed]   # names to be read from today's publish_event calls, not invented
  screens:
    - {id: files,        kind: code,    places: [launcher, spaces]}   # enhanced browser (from enhanced.yaml)
    - {id: files-base,   kind: records, places: [launcher]}           # base edition, works with the overlay removed
    - {id: files-quotas, kind: schema,  places: [settings]}
  search: {provider: files, types: [file, folder]}
  share:  {accepts: [file], verbs: [open, add]}
  backup: {units: [{kind: dir, name: ONEMIND_FILES_ROOT}, {kind: table, name: files_grants}, {kind: table, name: files_quotas}]}
  data:   {owns: [private], reads: []}
  export: {formats: [original-files], manifest: true}
  roles: [owner, adult]
  tests: [conformance/export-roundtrip, conformance/parity, conformance/drift]
```

The effects and capability names above are a first proposal for the PR to confirm against today's handlers. The `action:` on `files.grants.request` is where today's private `files_requests` queue (`routers/files.py:515`) moves into the one gate.

## 4. What a plugin can add, and how it is kept safe

| A plugin adds | Runtime | Socket | Kept safe by |
|---|---|---|---|
| Screens, cards, settings pages | schema screen, or a frame on its own origin with a CSP built from declared domains | E5 | no plugin code inside the shell (D-039, `docs/design/PLUGIN-UI.md`) |
| API operations, background work | container on k3s, calls back through signed plugin tools | E1 + E6 | exact grants and a dispatch token (`routers/plugin_tools.py:68`) |
| AI tools | operations with `mcp: read` or `mcp: request` | E6 | writes are request-only; never a plain tool for `actuate` |
| Device or engine adapter | container plus the integration bridge (`sdk/contracts/integrations.md`) | E1 (+ E2 later) | E2 host grants stay closed to outsiders until a founder decision (`docs/leap/dev/PLUGIN-SDK.md:59`) |
| Map layers | `extensions.mapLayers` fed by its own declared events | E6 | the host draws the layer; the plugin never touches map code |
| Automations | trigger on a declared event, target a declared operation | E6 + gate | lands as an approval request; policies stay owner-authored (D-027) |
| Desktop GUI program | Flatpak (flatpak 1.16.6, xdg-desktop-portal 1.20.3) | new `desktop` profile | Flatpak sandbox and portals; **new choice, needs Zeus (section 9)** |
| Host drivers, OS tool packs | signed systemd-sysext image | E3 / E4 | **OneMind only** (BD-15) until LT-VM-01 passes (brief 30:362) |
| Code inside the gateway process | gateway module | none | **never a plugin**, system tier only |

**The approval gate.** Every operation of every bundle, ours or a plugin's, goes through `ActionService`. `read` needs only the granted capability. `write`, `sensitive` and `destructive` file a request a person approves (bypass only for low-risk digital, D-027). `actuate` always needs a person or a certified safety control, per command. A new plugin starts on "Always ask" (D-028). Private queues are folded in: Files' `files_requests`, Legacy's 17 private `_deny` calls (`routers/legacy.py:170`), Recovery, Fabric and Domains (`map-gateway-and-contracts.md` §3). The approval strength rules of D-045/D-046 apply unchanged.

**Isolation.** A plugin never gets the host socket. It runs as a Pod Security `restricted` pod with its own namespace and network policy, and talks to the gateway only through signed tool calls. In 1.0 its events go through the gateway relay; its own bus account comes in 1.1 (D-029).

**The `engine-action` host kind** (new, OneMind only): one generic kind beside today's 11 (`internal/host/host.go:33-47`), so new host engines do not each need a new socket. Judge 2 warned that a generic root door is a bigger target, so three rules apply: (a) the engine and action pair must be listed in a signed system file shipped in the image, (b) the host side validates `args` against a JSON Schema from that file, (c) the existing journal-before-act rule stays. Every call runs through one shared runner as a transient `systemd-run` unit with strict flags (the pattern in `internal/flatpak/flatpak.go:90-135`), replacing 16 separate run-a-program types (`map-os-and-daemons.md` §4).

**Signing and trust tiers** (reusing the built E9 signer: `internal/plugin/artifact/sign.go`, `internal/plugin/verify/revocations.go`):

| Tier | Signed by | May use | Installed by |
|---|---|---|---|
| system | OneMind release key **and** listed in signed `system-apps.json` | everything: host kinds, `engine-action`, tool packs, gateway modules | ships in the image |
| verified | publisher key, countersigned by OneMind after CI (countersigning deferred today) | container, tools, schema screens, frames, map layers; E2 grants once opened | owner, one approval |
| community | publisher key the owner enrolled | the same minus E2; writes always request-only; CI only, no human review | owner, with a warning |
| local | the owner's own key (D-026 custom apps) | like community; closes the gap "custom apps have no signing policy" (`appstore/custom.py:18`) | owner |

The system and verified tiers need real keys from the D-031 ceremony; no production keys exist yet.

**Offline install.** `onemind app pack` makes one `.omapp` file: manifest, signatures, OCI image archive, any Flatpak bundle, screen files, scan result. `onemind app install ./x.omapp` works from a USB stick with no network; digest, signatures and the revocation list (carried in each OS update) are checked offline. The catalogue is a git repository of manifests and digests (`apps/` already is one, 79 apps), so an owner can mirror it to the box. (Command spellings are proposals.)

**Surviving OS updates.** No bundle ever writes into the read-only image. Containers and Flatpaks live on the data partition; declarative bundles in the gateway database. Tool packs are tied to one OS release and rebuilt by OneMind per release. Before an update installs, the gateway compares every bundle's `compat` range with the new version and **lists what will be switched off, before the reboot**; the health-gated RAUC rollback brings the old set back. The gateway serves contract `v1` and the version after it side by side for one release.

## 5. How each native app maps onto it

Engine versions are Debian 13 (trixie) from the package index. "Contract today" = which declaration format the app has now.

| App | Engine underneath (Debian package) | Adapter | Contract today | Screens | What is missing |
|---|---|---|---|---|---|
| Files | `samba` 2:4.22.11 (D-017); own tables | `internal/smb/manager.go`; library store | full descriptor + thin manifest; **own approval queue** | enhanced browser; base = records | operations in manifest; fold `files_requests`; `samba` absent from `deploy/engines.yaml` |
| Backups | `restic` 0.18.0 in Debian, image pins upstream 0.19.1 (`os/rootfs/Containerfile:343-344`) | `internal/backup/restic.go` | full descriptor; lives in two `onemindd` slots | enhanced Backups page | one daemon slot; engine-swap conformance test (0.18.0 vs 0.19.1) |
| Map | no vector tile server in trixie (`tileserver-gl`, `martin` absent); `tilemaker` 3.0.0 for building tiles; gateway serves PMTiles | gateway tile serving (`go-pmtiles` in engines register) | thin manifest only (`onemap`); screen id is `map` | enhanced map canvas, phone MapLibre | operations, map-layer host in clients, id mismatch noted (no rename yet) |
| Radio / TAK | `direwolf` 1.7, `libhamlib-utils` 4.6.2, `gpsd` 3.25; CoT bridge is our own code | `core/onemind_core/tak/`, `oneradio.py` | thin manifest `tak` with only `[list_apps, get_app]` | enhanced Radio/TAK console | operations, map layer, request tools; waits on #1306 and #1260 |
| Legacy AI | `python3-ollama` 0.5.1 (client), `tesseract-ocr` 5.5.0; `llama.cpp` and `whisper.cpp` are forky only, so pinned with a reason | `core/onemind_core/legacy/` | thin manifest says `state: records` | enhanced chat | 17 private `_deny` calls onto the gate; MCP tools |
| Calls | `coturn` 4.6.1 (TURN) | gateway calls module | thin manifest | enhanced call screen (special-cased in `AppRoute.tsx:48-52`) | operations; phone entry generated |
| Devices | `gpsd` 3.25, `udisks2` 2.10.1, `usbguard` 1.1.3 | integration door (`integrations.py`, `sdk/integrations/`) | no own manifest | device list | manifest; device types on the map |
| Settings | `network-manager` 1.52.1 (D-Bus), `chrony` 4.6.1, `systemd` 257.13 | host socket kinds, `internal/netset/netset.go:541-574` | full descriptor | settings pages | `engine-action` kind; `chrony` and NetworkManager in engines register |
| Photos | `libimage-exiftool-perl` 13.25, `ffmpeg` 7.1.5 | sandboxed `onemind-media` socket | full descriptor | enhanced grid | operations, events |
| Notes, Calendar, Contacts | `radicale` 3.5.3 (CalDAV/CardDAV) for sync; generic record store | `builtin_apps/records.py` | thin manifests, `state: records` | records screen (web and phone) | move as a group; Sync (D-033, #1299) |
| Updates | RAUC built from source, Debian package deliberately not used (`Containerfile:310-316`) | `onemindd update` | full descriptor | updates page | stays system tier, never a plugin; reason recorded in engines register |
| Market | k3s (pinned upstream, in engines register) | `appstore/`, E1 | full descriptor | Market screens | becomes the installer for `.omapp` bundles |
| Terminal | `openssh-server` 1:10.0p1, `foot` 1.21.0 on the box screen (`ttyd` is forky only) | rescue console (`cmd/onemindd/rescue.go:27-52`) | thin stub | rescue terminal | **stays outside the gateway path** (D-008 rescue independence); read-only registry entry only |

## 6. How this combines with the Debian kits

Two different things are both called "kit" today (`map-frontends.md` §5): a **Space kit** (a layout preset, D-041) and a **tool kit** (a group of Debian packages, `05-DEBIAN-FULL-CATALOG.md` "Suggested kits", for example kit 4 "Ham radio shack": `wsjtx`, `fldigi`, `pat`, `chirp`). This architecture keeps them apart and joins them by reference:

- **A tool kit is only packages.** OneMind builds and signs it as a systemd-sysext tool pack (under about 3 GB) or an offline `.deb` pack. It has no screens and no API. Only OneMind builds tool kits (BD-15).
- **An app or plugin is a bundle that can require tool kits:** `requires.kits: [ham-radio-shack]`. At install, the box files one "switch on this kit" request next to the app install; the owner approves both on one screen.
- **The engine rule still holds:** an `engines` entry inside a kit points at a Debian package in that kit, so the CI check sees it.
- **A Space kit can name app ids,** so a Space kit can say "install these apps" (with approval). That ends the double meaning without a new word.
- **Example:** a community Winlink plugin (container, community tier) declares `requires.kits: [ham-radio-shack]` and an operation `winlink.send` (`effect: actuate`, because it transmits on radio). The plugin cannot ship `pat` itself; it asks for OneMind's signed kit, and every send needs a person.

## 7. What already exists versus what is new

| Piece | Exists today (evidence) | New in this architecture |
|---|---|---|
| Manifest schema | Market `onemind.app/v1alpha1`, 79 apps (`sdk/schema/onemind.app.schema.json`); built-in descriptor already says it is "the same manifest" (`onemind.builtin.schema.json:5`) | promote to `v1`; add `profile`, `extends`, `operations`, `events`, `screens`, `engines`, `requires.kits` |
| Trust root | signed `system-apps.json` (12 ids), E9 signer, owner keys, revocations | `local` tier signing; countersigning for `verified` |
| One app list | `GET /v1/app-registry` joins five kinds (`routers/app_registry.py`) | built from manifests; every client reads it; `/v1/builtin-apps` becomes a view |
| Approval gate | `ActionService`, 86 `register_type` calls | types registered from `operations`; private queues folded in |
| Scopes | 306 hand regex registrations (`identity/scopes.py:89`) | registered from `operations.capability` |
| MCP | about 42 read tools; ~560 routes `HUMAN_ONLY` (`surfaces/parity.py`) | read and request tools generated from every operation |
| CLI | 177 hand Go files; only record apps generated | default group generated from operations; hand files only override |
| Screens | web `screen.ts` registry, records screen; `onemind.screen.schema.json` exists but nothing renders it | schema renderer web (#641) and phone (#642); E5 slots and sandboxed frame rendered |
| Host door | host socket, 11 fixed kinds, journal first | `engine-action` kind (allowlisted, schema-checked) and one shared runner |
| Engine register | `deploy/engines.yaml`, 30 entries; Samba, chrony, CUPS, avahi, Flatpak, labwc missing | generated or checked from every manifest's `engines` |
| Builder tools | `onemind app new` (Market only, `cmd/onemind/cli/app_source.go:17`), `onemind plugin pack/sign` | `new --profile builtin/plugin`, `dev`, `check`, `pack` → `.omapp`; offline install |
| Base proof | none | `base-holds` CI check; drift conformance test |

## 8. Migration plan: three waves of PR-sized tasks for Codex agents

Rules for every task: one issue per PR, under about 600 changed lines, tests in the same PR, a `changes/` fragment, DCO sign-off (`docs/leap/AGENT-QUEUE.md` §4). Heavy tests run on the lab machines, not the Mac. Each wave is its own train; nothing in wave 1 changes what a user sees except Files' approvals moving into the Approvals inbox.

**Why Files is the proof app:** it is used daily, so drift shows up fast; it already has the richest descriptor in two formats, so it proves the merge; it runs its own approval queue, so folding that in proves "one gate"; and Samba is a real Debian engine, so it proves the engines rule. Radio is too new to prove anything (no users, no data to migrate).

### Wave 1: the contract, and Files end to end

| # | Goal | Files | Done when | Test |
|---|---|---|---|---|
| 1.1 | Promote the schema to `onemind.app/v1` with the new fields; keep `v1alpha1` and `spec.plugin`/`spec.extensions` valid as aliases | `sdk/schema/onemind.app.schema.json`, `sdk/schema/embed.go`, fixtures | all 79 Market manifests still validate; new fixtures cover every new field | `python3 -I sdk/tools/validate-apps`; `go test ./sdk/...` |
| 1.2 | Manifest loader that reads the 43 thin manifests, 14 descriptors and Market files and produces `v1` in memory; nothing user-visible | new `core/onemind_core/appmanifest/`, `builtins.py`, `builtin_apps/__init__.py` | every app converts; `messages` and `reminders` descriptors are reported, not silently ignored | new `core/tests/test_app_manifest_loader.py` |
| 1.3 | Drift test: compare what each manifest declares with what the gateway really registered (route scopes, action types, event names); today's gaps become a ratchet list | new `core/tests/test_app_manifest_drift.py`, ratchet file beside it | the list exists and may only shrink | the test itself, run in `make -C core test` |
| 1.4 | Engines rule: every `engines` entry must exist in `deploy/engines.yaml` and its unit in `services.yaml`; non-Debian needs `reason`; add the missing shipped engines | `scripts/check-engines.py`, `deploy/engines.yaml` | Samba, chrony, CUPS, avahi, Flatpak, labwc, foot entries present with licence and swap note | `python3 -I scripts/check-engines.py`; a fixture with a pinned engine and no reason fails |
| 1.5 | Full Files manifest; Files scopes and action types registered **from** the manifest, hand calls still allowed | `core/onemind_core/files/onemind.app.yaml`, `routers/files.py`, loader | the generated registration equals the old hand registration | differential test: old vs generated scopes and types identical, byte for byte |
| 1.6 | Fold `files_requests` into `ActionService`; old approve/deny routes kept as aliases for one release | `core/onemind_core/files/`, `routers/files.py`, `make -C sdk gen` (spec only) | Files grant requests appear in the one Approvals inbox; no second queue | `make -C core test`; existing Files tests unchanged and green |
| 1.7 | `base-holds` check for Files: the base edition renders and its flows pass with the enhanced overlay removed | dashboard Files screens, new CI step | Files-base lists, uploads, trashes with no enhanced code loaded | dashboard `npm test`; the new CI job |
| 1.8 | Phone and web launchers built from `/v1/app-registry` for every app; hand tables become a fallback | `mobile/src/apps/launcher.ts`, `launcherModel.ts`, `dashboard/src/apps/registry.ts` | Files opens natively on the phone with no hand edit | `npx jest --ci` in `mobile/`; `launcherRegistry.test.js` |

### Wave 2: generators, the overlay rule, the shell slots, the host engines

| # | Goal | Files | Done when | Test |
|---|---|---|---|---|
| 2.1 | Generate MCP read and request tools from `operations` | `core/onemind_core/surfaces/`, `mcp/` | Files has app tools; no plain tool for any `actuate` operation | `surfaces/parity.py` tests; a fixture `actuate` op gets no plain tool |
| 2.2 | Generate a default CLI group from `operations` | `cmd/onemind/cli/` | `onemind files list` works with no hand Go file | `go test -race ./cmd/...` |
| 2.3 | Overlay loader with the "add only" rule | `core/onemind_core/appmanifest/` | an overlay that changes an effect or drops an `action` is refused at load | loader tests with refusal fixtures |
| 2.4 | Shared hardened runner for host engines | new `internal/runner/`, first users `internal/mtr`, `internal/flatpak` | one runner type with timeout, stdin, env, output cap, `systemd-run` mode | `go test -race ./internal/...` |
| 2.5 | `engine-action` host kind, allowlisted from a signed file, args schema-checked, journal first | `internal/host/`, `core/onemind_core/hostlink.py`, image file under `os/rootfs/layers/onemind/usr/lib/onemind/` | chrony time-source change runs through it | host tests: unlisted pair refused, bad args refused |
| 2.6 | Backups on the manifest; restic swap conformance test (Debian 0.18.0 vs pinned 0.19.1) | `core/onemind_core/backups/`, `internal/backup/` | the test says whether Debian's restic is enough; Backups in one daemon slot | conformance test on the lab ring |
| 2.7 | Schema screen renderer on the web, then E5 slots (Home tiles, map layers, settings panels) | `dashboard/src/`, #641 | Files settings page drawn from `onemind.screen/v1` | dashboard tests with axe checks |

### Wave 3: builders, plugins, and the remaining apps

| # | Goal | Files | Done when | Test |
|---|---|---|---|---|
| 3.1 | `onemind app new --profile builtin/plugin`, `dev`, `check` (F5 template) | `cmd/onemind/cli/app_source.go`, `internal/plugin/scaffold/` | a new app scaffolds with manifest, tests and export round-trip | Go tests; a scaffolded app passes `check` |
| 3.2 | `.omapp` pack and offline install, revocation list honoured | CLI, `core/onemind_core/appstore/` | install from a USB file with networking off | lab test with the network unplugged |
| 3.3 | Pre-update switch-off list from `compat` | update flow in `core/`, Updates screen | the owner sees which bundles stop before reboot | gateway test with an out-of-range fixture |
| 3.4 | `local` tier signing for custom apps | `appstore/custom.py` | custom apps signed by the owner's key | appstore tests |
| 3.5 | Sandboxed plugin frame (web first; phone read-only) | `dashboard/src/`, `docs/design/PLUGIN-UI.md` follow-up | a fixture plugin renders on its own origin | dashboard tests |
| 3.6 | Convert in order of daily use: Radio/TAK (after #1306, #1260), Map, Devices, Calls, Legacy, Settings, Photos, records apps | each app's folder | each app's parity exemptions removed | drift test shrinks; `base-holds` per app |
| 3.7 | Phone schema renderer (#642) | `mobile/src/` | base screens draw on the phone | `npx jest --ci` |

## 9. Conflicts with existing decisions or documents (flagged, not overridden)

1. **"Enhanced" must not mean paid or closed without a decision.** D-001 leaves "which features are pro" open; D-035 forbids "features locked to a paid edition"; D-036 forbids switching export off. This file reads ENHANCED as open and OneMind-signed. If Zeus means paid or closed, he decides it in the D-001 ADR first.
2. **Event names stay as they are.** Three grammars exist today (`onemind.event.*`, `onemind.plugin.<id>.*`, `evt.app.<id>.*`; `PLUGIN-SDK.md:88`). Contract-first wanted one new grammar; that would touch D-029 and `sdk/schema/onemind.subjects.json`. Not done here; any new grammar only as aliases, and only if Zeus approves.
3. **No id renames in the first waves.** Merging `tak`/`oneradio` into `radio` or `onemap` into `map` touches D-032's naming and causes churn. Ids are recorded as they are; renames are a separate founder call.
4. **Flatpak for outside desktop GUI programs is a new choice,** not in `docs/DECISIONS.md`. It fits Debian-native first but needs a decision.
5. **BD-15 stays:** outsiders cannot ship host engines, tool kits or use `engine-action`. "Plugins can add engines" means container engines for now.
6. **Terminal stays outside the gateway path** (rescue console, D-008). Forcing it into the manifest path would weaken rescue independence.
7. **Trust tiers wait on the D-031 ceremony** for real keys.
8. **Stale documents** (fix as separate `fix(docs):` commits with evidence): `docs/leap/dev/PLUGIN-SDK.md:84` still says "Plugin anything: Nothing built" although `core/onemind_core/plugins/` exists; "E1-E10" means extension points here but epics in `docs/leap/PLAN-90-DAYS-2026-11-12.md`; `dashboard/README.md:91-96` describes routing that no longer exists.
9. **D-003 is fulfilled, not changed:** it already says each module has its own `onemind.app.yaml`. D-029's "apps get bus accounts in 1.1" holds: plugin events go through the gateway relay in 1.0.

## 10. Open questions for the founder, each with a recommendation

1. **Is ENHANCED ever paid or closed?** Recommend **no**: open Apache-2.0 like the base, set apart by OneMind's signature, polish and system powers. Revenue stays hardware, support and pro services (D-001).
2. **Radio and TAK: one app id or two?** Recommend **keep `tak` and `oneradio` as they are** through wave 2, then decide with the Radio conversion.
3. **Flatpak for third-party desktop GUI programs?** Recommend **yes, desktop only, never box services** (flatpak 1.16.6 is already driven by `internal/flatpak`).
4. **May the community tier skip human review (CI only)?** Recommend **yes**, because writes stay request-only, there are no host grants, and the owner sees a warning. This keeps review work small for a solo founder.
5. **When do outsiders get E2 host grants or host engines (BD-15)?** Recommend **not before LT-VM-01 passes and the verified tier exists** (after the ceremony).
6. **Debian restic 0.18.0 or the pinned 0.19.1?** Recommend **keep the pin until task 2.6's conformance test runs**; switch to Debian if it passes, and write the reason in the engines register if not.
7. **Terminal: join the gateway approval path?** Recommend **no**; it stays in the rescue console, with a read-only registry entry so it still shows in the launcher.
8. **Emit Debian AppStream metainfo from each manifest?** Recommend **yes, generated and optional**: cheap Debian-native interop for launchers, Flatpak and stores (`appstream` 1.0.5).
9. **Keep OneMind's own host gate instead of polkit?** Recommend **yes**: polkit (`polkitd` 126) has no approval queue, journal or audit chain; each PR that adds a host action says so, per the Debian-native rule.
