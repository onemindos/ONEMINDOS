# Cross-cut: apps, plugins and developers (read 2026-12-07)

Question: how do competitors let other people build and ship apps for their system, which models grew a real ecosystem, and what should OneMind's "open base + enhanced version + community plugins" copy and avoid?
Sources: the 14 group files in `../groups/` (already fact-checked), our `02-competitors/` profiles, and primary pages fetched today (URLs inline). UNVERIFIED = not confirmed today. Licences matter: we copy patterns, never code (D-001).

## 1. The answer first

1. **Ecosystems grow where adding an app is cheap and the rules are published.** Home Assistant (add-ons plus the community store HACS), Flathub (Flatpak) and Umbrel/CasaOS (Docker Compose files) all let a developer ship with one text file. The ones with a heavy, closed path (Apple, Huawei, Snap's classic confinement) either have scale already or struggle.
2. **Almost nobody in our space reviews or signs community apps well.** Home Assistant says its Supervisor does not yet check app signatures and that community-store projects are "not tested, audited, or supported" by the project. Umbrel's community stores have "no review and no queue". Only Start9 (signed `s9pk` packages) and Flathub (human review, domain-verified IDs) do real work here. **This is our opening: "every app and plugin is scanned, pinned and signed, and you approve what it asks for" is rare.**
3. **Nobody in the home/edge camp has solved paying developers.** Flathub explicitly allows donations and reasonable paid apps but runs no revenue-share store that we found. Apple takes 15% to 30% (page confirms 15% small-business rate; the standard 30% is not on that page), Google Play 15% to 30%. Home-box stores are free catalogues. D-001 and PLUGIN-SDK both defer paid plugins and revenue share: correct, keep it deferred.
4. **Our plan is architecturally the strongest on paper and the weakest in shipped fact.** The plugin system (`DEV-PLG-1..14`) is all `todo`; 4 of 9 of our own seed apps fail our own scan (STATUS: W2-SEEDS, W2-HERMES). Competitors already have catalogues of hundreds. Ship the boring path (Compose-style apps, owner catalogs, signed) before the clever one (plugin widgets).
5. **Biggest pattern to copy:** a *two-lane* store. Umbrel runs a curated official store plus open "community stores"; Home Assistant runs official apps plus HACS. The open lane makes the ecosystem grow; the curated lane makes it safe. D-026 and D-039 already point this way.

## 2. Comparison table across camps

| Camp / project | Package format | Where apps live | Review and signing | Plugin or extension model | Money to developers | Dev onboarding | Licence of the platform |
|---|---|---|---|---|---|---|---|
| **Home box: umbrelOS** | Docker Compose plus app file ([group home-server-os](../groups/home-server-os.md)) | Official store (README "over 300", site "400 more": numbers differ) plus community stores | Official: Umbrel packages and tests apps itself and does not merge PRs for new or personal projects; community: "no review and no queue" ([umbrel-apps README](https://github.com/getumbrel/umbrel-apps), read 2026-12-07) | Apps only; MCP door for agents (2.0) | None found | Request an app (thumbs-up) or package it yourself from `AGENTS.md` | PolyForm Noncommercial (not open source) |
| **Home box: CasaOS/ZimaOS** | Compose with an `x-casaos` block | App store plus community stores | Not found | Apps only | None found | Published format | Apache-2.0 platform per earlier profile (UNVERIFIED today) |
| **Home box: StartOS** | `s9pk`: signed, merkle-archived package, built with `start-cli` and a TypeScript SDK ([repo](https://github.com/Start9Labs/start-os), read 2026-12-07) | Registry; owner can add other registries | Packages signed; owner picks trusted keys; submission/review process not described (UNVERIFIED) | Services only | $200/year support is Start9's revenue, not developers' | Package guide; `AGENTS.md` | MIT |
| **Home box: Olares** | Helm-style apps with a strict manifest | Market ("200+" vendor claim, UNVERIFIED) | Manifest rules; review UNVERIFIED | Agent Skills for external agents | None found | Developer guide exists | AGPL (patterns only) |
| **Home box: YunoHost, Cloudron** | Script-based package (YunoHost); Cloudron package | Community catalogue (YunoHost); Cloudron store | Community levels (YunoHost, earlier profile) | Apps only | Cloudron is subscription-licensed | Packaging docs | AGPL-3.0; Cloudron Subscription licence |
| **Smart home: Home Assistant** | Apps (containers, `config.yaml`) plus Python integrations | Official apps; HACS is now the built-in Marketplace since 2026.11 ([2026.11 notes](https://www.home-assistant.io/blog/2026/11/04/release-202611/)) | Security rating 1 to 8 shown to users; Cosign signing exists in builder but "the Supervisor doesn't check these signatures yet" ([HA security guide](https://contributors.home-assistant.io/apps/guides/security/), read 2026-12-07); no review process described there | Integrations, apps, dashboards (the deepest extension model in the set) | None; Nabu Casa sells cloud ($6.50/month) and hardware | Public docs; HACS needs a public GitHub repo, `hacs.json`, releases ([HACS](https://hacs.xyz/docs/publish/start/), read 2026-12-07) | Apache-2.0 |
| **Desktop Linux: Flatpak/Flathub** | Flatpak manifest, built offline from declared sources | Flathub | Human review case by case; domain-verified app IDs; permissions minimal, portals required; AI-generated manifests banned ([Flathub requirements](https://docs.flathub.org/docs/for-app-authors/requirements), read 2026-12-07) | Apps; desktop shell extensions and system utilities are rejected | Donations excluded from policy; mandatory payments allowed if reasonable and disclosed (same page) | GitHub PR plus Matrix; clear written rules | Permissive for manifests; apps must be redistributable |
| **Ubuntu: Snap** | Snap; Canonical-run store; private "Dedicated Snap Store" for fleets ([group ubuntu-and-canonical](../groups/ubuntu-and-canonical.md)) | Snap Store (single, Canonical-controlled) | Store review/confinement exists; today's fetch of the review page failed (404), so details UNVERIFIED | Gadget and kiosk snaps for devices | UNVERIFIED | `snapcraft` tool | Server side closed (UNVERIFIED today) |
| **Fedora/atomic, Pop, elementary, Mint, Zorin** | Flatpak first; elementary AppCenter is Flatpak-only since OS 6 ([group ubuntu-based-desktops](../groups/ubuntu-based-desktops.md)); Mint blocks Snap by default (UNVERIFIED) | Flathub plus distro repos | Flathub's rules | Desktop themes and applets (Cinnamon) | Zorin sells a Pro edition; elementary AppCenter pay-what-you-want (UNVERIFIED today) | Distro guides | Open |
| **Atomic/Nix/Arch** | Nixpkgs (MIT, 27.1k stars per [group fedora-and-atomic](../groups/fedora-and-atomic.md)); AUR for Arch | Community-maintained repos | Maintainer review (Nix); AUR is unreviewed user scripts (general knowledge, UNVERIFIED today) | Declarative config modules | None | Steep | MIT, LGPL |
| **Edge / immutable: Talos, Kairos, Flatcar, Bottlerocket, balena, Rancher** | Kubernetes manifests, containers, Helm, "sysext" host add-ons | No consumer store; Rancher has a Helm catalogue ([group enterprise-linux](../groups/enterprise-linux.md)) | Operator's job | Cluster-level (CRDs, operators) | Vendors sell support | Strong docs, no one-click | Mostly Apache-2.0 |
| **Big platforms: Apple, Google, Microsoft, Amazon, Samsung** | App bundles, APKs, Store packages | Their own stores | Apple notarisation; Google developer verification phasing in from 2026-09-30 in four countries, global in 2027 ([group privacy-and-mobile](../groups/privacy-and-mobile.md)) | Rich SDKs; Alexa Skills; SmartThings Edge drivers run locally | Apple 15% small-business rate ([page](https://developer.apple.com/app-store/small-business-program/), read 2026-12-07); Google Play 15% on the first $1M, 30% above, subscriptions 15% outside a few regions ([page](https://support.google.com/googleplay/android-developer/answer/112622), read 2026-12-07) | Best tools, paid accounts, review queues | Closed |
| **Tactical: ATAK/TAK** | Android plugins; Mission API | Plugin sharing via TAK server and community ([group offgrid-and-tactical](../groups/offgrid-and-tactical.md)) | Plugins must be built against the matching ATAK version (general knowledge, UNVERIFIED) | Plugin ecosystem is the product's strength | Government programmes | SDK, community | Mixed (public-release licence for ATAK, UNVERIFIED) |
| **AI-native: Open WebUI, Jan, LocalAI, Ollama ecosystem, ClawBox/OpenClaw** | Python/JS functions, MCP servers, "skills" | Community hubs, ClawHub skills marketplace | Mostly none ([group ai-native-boxes](../groups/ai-native-boxes.md)) | MCP is becoming the shared tool door | Mostly none | Very easy | Mixed |
| **Robotics: ROS, Viam, Foxglove, Formant, balena** | apt/containers; Viam modules registry (`meta.json`); Foxglove panel extensions (`.foxe`) | Registries | Vendor-run | Modules, panels, SDKs | Mostly vendor platform fees | SDK-first | Mixed; Boston Dynamics SDK proprietary |

## 3. Recurring patterns

**P1. One text file is the real "app format".**
Compose-based stores (Umbrel, CasaOS) and Flathub (one manifest) let a motivated developer ship in an afternoon. Heavier formats (Helm manifests in Olares, Kubernetes operators in Rancher/OpenShift) give more control but no consumer ecosystem. Sources: group home-server-os, edge-and-immutable, enterprise-linux; Flathub requirements.

**P2. Two lanes: curated official plus open community.**
Umbrel official store vs community stores; Home Assistant official apps vs HACS (now inside the product, with a disclaimer); Flathub (reviewed) vs other Flatpak remotes (general knowledge). The open lane does the growing; the official lane builds trust. Source: umbrel-apps README; HA 2026.11 notes.

**P3. "Reviewed" usually means the vendor packaged it themselves.**
Umbrel says it packages and tests apps that fit its criteria and does not merge PRs for new or personal projects; developers are told "request it". That keeps quality but caps the catalogue at what a small team can do, and gives third parties no path to ship in the official lane. Source: umbrel-apps README. Contrast: Flathub lets anyone submit, with written rules and human reviewers.

**P4. Signing exists, enforcement lags.**
Home Assistant can sign images but the Supervisor does not verify them yet; its apps are not signed per our teardown. Umbrel's 2.1 betas added signed update manifests and reproducible builds for the OS, not for apps. StartOS signs packages and lets the owner pick which keys to trust. Sources: HA security guide; group home-server-os, smart-home-and-iot. **Signing the OS is common; verifying every third-party app on the box is rare.**

**P5. Permission ratings beat silent trust.**
Home Assistant shows a 1 to 8 security rating per app and blocks the most dangerous options unless the owner turns off Protection mode. Flathub requires minimal permissions and portals. Both put "what does this app want?" in front of the user. Sources: HA security guide; Flathub requirements. This matches our approval card (D-028, PLUGIN-SDK).

**P6. Stable base, wild edge fails when updates break add-ons.**
Home Assistant's monthly releases produce the loudest user complaints ("Stop breaking my sh*t"; integrations fail after updates) because thousands of community integrations track Core. Source: group smart-home-and-iot (forum links there). Lesson: an extension API needs versioned compatibility and a deprecation policy, not "latest only".

**P7. Closed distribution is tightening, which is our argument.**
Google's developer-verification rollout (from 2026-09-30 in four countries, global in 2027) and Apple's single-store model push developers toward self-hosted channels. Sources: group privacy-and-mobile, big-platforms (both cite Google's own posts; Apple EU alternative stores UNVERIFIED current). Sovereign users want a store they can leave: StartOS lets you add registries; Umbrel lets you add community stores.

**P8. Money flows through hardware and support, not the app store.**
Umbrel sells boxes, Start9 sells hardware and $200/year support, Nabu Casa sells cloud and hardware and passes most profit to a foundation, Canonical sells Ubuntu Pro (group ubuntu-and-canonical). None of the open-box camp runs a developer revenue share. The platform stores (Apple, Google) do, at 15% to 30%. Source: group files above.

**P9. Agent doors are the new plugin API.**
Umbrel 2.0 ships an MCP server; Home Assistant ships an MCP server (admin-only tools, read-only option); Olares ships Agent Skills; ClawBox/OpenClaw has a skills marketplace; Open WebUI, Jan and Foundry-style tools all speak MCP or similar. Almost all give agents broad power without per-action human approval (StartOS MCP claim UNVERIFIED). Sources: group home-server-os, smart-home-and-iot, ai-native-boxes.

**P10. Platform licence decides who can build on you.**
Umbrel's PolyForm Noncommercial means a hardware maker needs Umbrel's permission; StartOS (MIT) and Home Assistant (Apache-2.0) invite OEMs; Cloudron requires a subscription for production. This shapes who builds a business on the platform and therefore how big the ecosystem gets. Source: group home-server-os; Flathub's licence rules for hosted content.

## 4. What this means for OneMind

What we have today (checked against STATUS and DECISIONS on 2026-12-07): the app manifest, validator and scan gate are merged (PRs #11, #24, #25); 83 entries under `apps/`, many marked `tier: blocked` after failing the gate; the Market screen, owner approval flow, signed OS updates (TUF) and a custom-app path (D-026, #643) exist; the plugin SDK is spec only ("Not built", DEV-PLG-1 to 14 all `todo`); the owner-added catalog is not built (SOVEREIGNTY S2 and S3: catalog is GitHub-only). Open per D-039: how community apps are published and found, and review and signing for a community catalog.

### TAKE (copy the pattern)

| Pattern | From | Repo today | Next step |
|---|---|---|---|
| Two lanes: curated Market plus open owner catalogs | Umbrel community stores, HA + HACS, StartOS extra registries | Market exists; owner catalogs listed as missing (SOVEREIGNTY S3) | Build owner-added catalogs (signed by the owner's key) before any plugin work; decide the "community lane" label wording ("not reviewed by OneMind") now |
| Published, written acceptance rules | Flathub requirements | Contract §9.4 gate and manifest schema exist, but there is no one-page public "how to get in" | Write a public `how-to-ship` page from §9.4 plus the Flathub-style rules (minimal permissions, redistributable licence, offline builds) |
| Domain-verified publisher identity | Flathub verification (`.well-known` token) | Publisher signature in plugin spec, no identity rule | Add a "publisher proves domain or repo" rule to DEV-PLG-7 |
| Per-app permission rating shown before install | Home Assistant 1 to 8 rating, Flathub permissions | Approval card design exists; trust cards are in PLAN-E5 | Make the rating one number plus plain-language list on the install card |
| Owner chooses whose signatures to trust | StartOS | Owner-held keys listed as locked sovereignty goal; catalog host fixed to GitHub | Same work as owner catalogs: configurable trust roots |
| Human-readable package guide plus `AGENTS.md` | StartOS, Umbrel | `docs/leap/dev/PLUGIN-SDK.md` exists | Add an `apps/AGENTS.md`-style packaging guide that an AI agent can follow |

### ADAPT (copy the idea, change it for us)

| Idea | Why change it | Repo today | Next step |
|---|---|---|---|
| Verify signatures on the box (HA does not yet) | We can do what HA lists as future work, because we own the gateway | Plugin spec: install by digest, two signatures, revocation in 6 h (DEV-PLG-7, -9); not built | Enforce digest pinning for Market apps first (cheap), plugin countersignature second |
| HACS-style open store, but still gated | HA's "not tested or audited" disclaimer is the opposite of our promise | D-026: custom apps pass OneMind's own gate with owner approval | Community lane runs the same scan gate (DEV-PLG-12) and shows a verdict; it differs only in that OneMind does not vouch for it |
| MCP as plugin door | Competitors give agents admin power; ours is request-only | D-042, PLUGIN-SDK G4 | Keep the rule; publish it as a comparison point ("their agent can install apps; ours can only ask") |
| Compose-first packaging | Fastest developer path, but our base is k3s | Phase 1 plugins install via OCI reference; Helm deferred | Offer a Compose-to-manifest import in `onemind plugin init` so Umbrel/CasaOS developers can port in minutes (patterns only; their app files are not ours to copy wholesale: licences vary) |
| Revenue: hardware, support, enhanced edition | P8 | D-001 lists revenue lines but "which features are pro" ADR is still to write | Write the pro/open ADR before any paid feature; draft a donation-and-tip path for developers (Flathub-style) as the safe first step |
| Versioned compatibility | HA breakage (P6) | Manifest `compat` field planned (DEV-PLG-1); contract versioning §10 | Publish a deprecation promise (for example, N months notice for API changes) with the SDK |

### AVOID

| Trap | Seen at | Why | Repo guard |
|---|---|---|---|
| Closed or single-company-only store with source-available licence | Umbrel (PolyForm NC), Cloudron | Blocks OEMs, contradicts D-001 and sovereignty | Keep Apache-2.0; owner catalogs |
| "Reviewed" meaning only the vendor packages | Umbrel official store | Caps growth; frustrates developers | Offer a documented submission path with review SLA, even if small |
| Unsigned community code that runs privileged | HA add-ons, HACS | One bad add-on owns the box | Pod Security `restricted`, default-deny network, digest pinning (CORE-SANDBOX-2 to 5) |
| Agents with admin tools and no approval | Umbrel/HA MCP (as documented) | Violates "AI never actuates without human approval" | Keep request-only tools |
| Store lock-in and permissions creep | Apple/Google | Developers leave; verification rules change | Keep export (D-036) and owner trust roots |
| Paid plugins before trust is proven | Platform stores | Revenue share creates fraud incentives and support load | Stay deferred (PLUGIN-SDK non-goals; D-001 ADR) |
| Shell/desktop plugins running in our own JS | Flathub also rejects shell extensions and system utilities | Cannot be sandboxed | Already rejected in PLUGIN-SDK §6.3 |

## 5. The five biggest risks to us on this axis

1. **Catalogue gap is real and visible.** Umbrel shows hundreds of apps; ours has 83 folders, many blocked by our own gate; a buyer compares counts. Mitigation: a short list of 30 apps that actually pass, honest labels, and an import path from Compose apps. Next step: close the gate failures in `apps/_intake/UNBLOCK.md` first.
2. **We promise verified safety but the plugin system is unbuilt.** Home Assistant, Umbrel and StartOS already ship something. If community apps appear before DEV-PLG-7 and -12, we become the thing we criticise. Mitigation: no public community lane until digest pinning and the scan gate cover it.
3. **Nobody can add their own catalog yet (SOVEREIGNTY S2, S3).** Our "owner holds the keys" claim fails on the catalog today; StartOS already does this. Mitigation: owner-added catalogs and mirrors before launch copy says "sovereign".
4. **Developer onboarding and incentive are thin.** Platforms with money (Apple, Google) and platforms with ease (HA, Flathub) both beat "a spec". No revenue path and no SDK in users' hands means few builders. Mitigation: ship `onemind plugin init` to a working hello-plugin in under 15 minutes (PLUGIN-SDK G6) and a donation path; recruit 5 to 10 named launch developers (UNVERIFIED that they exist: needs founder outreach).
5. **Extension breakage destroys trust, as it did for Home Assistant (P6).** Once third parties depend on our API, our fast release cadence hurts them. Mitigation: versioned API with deprecation notice, contract tests (DEV-SDK-8 conformance suite) and a "plugin compatibility" check in the update flow (CORE-UPDATE-5, -6).

## 6. Gaps in this note (do not treat as facts)

- Snap Store review rules, Nix review workflow, AUR rules, Helm/Artifact Hub, Olares and CasaOS store review, TAK plugin signing: pages not fetched or returned errors today; filled from group files or marked UNVERIFIED.
- Apple's standard commission (30%) is not stated on the page fetched; only the 15% small-business rate is confirmed.
- App counts differ between sources; do not quote any count externally without rechecking.
- No developer revenue figures for any home-box store were found; "none found" means not on the pages read.

## 7. Decisions touched (flag only)

D-001 (open core; pro/open ADR still to write), D-026 and D-039 (community apps are plugins; publishing and review open), D-035 and D-036 (own apps, open export), D-042 (agent protocol). No conflict found; this note recommends doing owner catalogs and the pro/open ADR before the plugin store opens. Those are Zeus's decisions.
