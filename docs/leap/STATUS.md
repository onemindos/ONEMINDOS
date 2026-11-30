<!-- SPDX-License-Identifier: Apache-2.0 -->
# Leap status tracker

**Last updated:** 2026-11-30 (generated UTC from committed main `37737d00562f2e1a7b4f539c60774f457ee8d4f6`; not a full row truth audit).

> **Explain it like I am the founder**
> One row per epic, saying where it stands: `todo`, `in-progress` (someone is building it on a branch), `in-review` (a PR is open), `done` (merged), `parked` or `superseded`.
> Every PR that finishes an epic updates its row here, in the same PR, and adds a line to the repo-root [CHANGELOG.md](../../CHANGELOG.md).
> Today: more than 60 PRs are merged (see [CHANGELOG.md](../../CHANGELOG.md) and `git log --first-parent main`). The state of each epic is in its row below.

## Summary

| State | Rows |
|---|---|
| done | 29 |
| in-progress | 47 |
| in-review | 60 |
| parked | 5 |
| superseded | 1 |
| todo | 212 |

(Counted from the rows below on 2026-11-30 UTC: 354 rows, 345 unique IDs; 9 duplicate row(s) retained. 38 row(s) updated by 645 main fragment(s). States are fragment declarations or inherited baseline, not independently audited acceptance. Merged partial work is not automatically done; unmerged approvals are excluded. Historical prose below is not refreshed.)

"in-progress" on a branch with no PR means work exists only in a local worktree or on an unpushed branch. Push it so it is not lost.

## Already merged (foundation, before the leap)

| PR | Merged (UTC) | Branch | What it delivered | Maps to |
|---|---|---|---|---|
| [#15](https://github.com/onemindos/ONEMINDOS/pull/15) | 2026-11-12 | `feat/onemindd-updater` | onemindd OS updater and `onemind update` | OS-UPDATER |
| [#12](https://github.com/onemindos/ONEMINDOS/pull/12) | 2026-11-12 | `contract/wave2-interfaces` | Contract §11: scan record, agent principals, MCP, catalog fields | wave 2 interfaces |
| [#13](https://github.com/onemindos/ONEMINDOS/pull/13) | 2026-11-12 | `fix/main-ci` | Actions pinned by commit, SPDX headers; `main` green | CI |
| [#11](https://github.com/onemindos/ONEMINDOS/pull/11) | 2026-11-12 | `feat/apps-wave1` | App manifest schema, validator, CI; 3 seed apps | wave 1 apps |
| [#10](https://github.com/onemindos/ONEMINDOS/pull/10) | 2026-11-12 | `build/core-v0` | OS image build (BM0/BM1): Debian 13, RAUC, health gate, QEMU battery | image stream |
| [#8](https://github.com/onemindos/ONEMINDOS/pull/8) | 2026-11-12 | `feat/dashboard-mvp` | Dashboard MVP: Home, Nodes, Market, Approvals | dashboard v0 |
| [#7](https://github.com/onemindos/ONEMINDOS/pull/7) | 2026-11-12 | `feat/onemindd-node-agent` | onemindd node agent and `onemind` CLI v0 | node agent v0 |
| [#9](https://github.com/onemindos/ONEMINDOS/pull/9) | 2026-11-12 | `feat/core-gateway-v0` | FastAPI gateway v0: owner-only approvals, ledger, audit chain | gateway v0 |
| [#6](https://github.com/onemindos/ONEMINDOS/pull/6) | 2026-11-12 | `founder/app-pipeline-and-updates` | Contract §9–§10: app pipeline and automatic updates | contract |
| [#5](https://github.com/onemindos/ONEMINDOS/pull/5) | 2026-11-12 | `founder/hermes-app-spec` | Contract §7–§8: Hermes app and wave-2 seed apps | contract |
| [#4](https://github.com/onemindos/ONEMINDOS/pull/4) | 2026-11-12 | `founder/hardware-bringup` | Lesson 06 and BD-DO-1 hardware bring-up | hardware |
| [#1](https://github.com/onemindos/ONEMINDOS/pull/1) | 2026-11-12 | `research/ultracode-foundation` | Research mission 01: foundation and 10-year plan | research |
| [#3](https://github.com/onemindos/ONEMINDOS/pull/3) | 2026-11-11 | `mission/one-mind-fabric` | Research mission 02 brief (fabric) | research |
| [#2](https://github.com/onemindos/ONEMINDOS/pull/2) | 2026-11-11 | `founder/base-os-lesson-03` | Learning lessons 03–05 | learning |

## Every epic

### S0: land the in-flight work (weeks 0–2)

| Id | Title | State | Branch | PR |
|---|---|---|---|---|
| TEST-CI-A3 | CI test matrix: 3-engine browser tests (axe + visual baseline), weekly amd64+arm64 app gate, mobile builds, site link check | review | `feat/test-ci-matrix` | [#42](https://github.com/onemindos/ONEMINDOS/pull/42) |
| OS-UPDATER | onemindd OS updater: TUF-verified, policy and window, restic pre-sn… | done | `feat/onemindd-updater` | [#15](https://github.com/onemindos/ONEMINDOS/pull/15) |
| OS-SECPIPE | OS security pipeline: nightly Debian check, rebuild, SBOM/CVE+VEX/C… | done | `feat/os-security-pipeline` | [#14](https://github.com/onemindos/ONEMINDOS/pull/14) |
| CORE-UPDATE-1 | Land both update branches with CI green | done | (both update branches) | #15 and [#14](https://github.com/onemindos/ONEMINDOS/pull/14) merged |
| QUALITY-SLOP-FIX | Re-verify the slop audit (code, docs, drift) against current `main` and fix what is still valid | done | `docs/slop-audit` | [#67](https://github.com/onemindos/ONEMINDOS/pull/67) |
| QUALITY-SLOP-2 | Slop pass 2 (Wave G #4): re-run code, docs and drift audits on current `main`, with owner column; fix orchestrator-owned docs/site/apps findings | review | `docs/slop-audit-2` | [#81](https://github.com/onemindos/ONEMINDOS/pull/81) |
| W2-GW | Gateway wave 2: scan gate, app agent principals, `/mcp` with 3 tool… | done | `feat/gateway-agent-mcp` | [#24](https://github.com/onemindos/ONEMINDOS/pull/24) |
| W2-PIPE | App pipeline: scaffolder, app-gate (§9.4), `scan.json` (§11.1), k3d… | done | `feat/app-pipeline` | [#25](https://github.com/onemindos/ONEMINDOS/pull/25) |
| CI-APP-PATHS | Narrow app-gate triggers without weakening §9.4 checks | done | `ci/narrow-app-gate-paths` | [#74](https://github.com/onemindos/ONEMINDOS/pull/74) |
| CI-APP-FASTER | Faster app scans, same gate: licence-matrix PRs gate only changed apps, daily rescan fans out per app, registry pulls retry with backoff and log in | review | `ci/faster-app-scans` | PR pending |
| W2-DEPLOY | Developer install: `install.sh --role hub` or `node`, compose dev hub… | done | `feat/deploy-v0` | [#26](https://github.com/onemindos/ONEMINDOS/pull/26) |
| W2-HERMES | Hermes packaged as `apps/hermes-agent`, an agent principal | done (acceptance not met: 4 of 9 apps fail their scan) | `feat/app-pipeline` | [#25](https://github.com/onemindos/ONEMINDOS/pull/25) |
| W2-SEEDS | Wave-2 seed apps | done (acceptance not met: 4 of 9 apps fail their scan) | `feat/app-pipeline` | [#25](https://github.com/onemindos/ONEMINDOS/pull/25) |
| PA-ALIGN | Core alignment against the leading self-hosted OSes | done | `docs/core-architecture` | [#17](https://github.com/onemindos/ONEMINDOS/pull/17) |
| PA-ARCH | Phase-B architecture docs and `CONTRACT-12-DRAFT.md` | done | `docs/core-architecture` | [#17](https://github.com/onemindos/ONEMINDOS/pull/17) |
| PA-THREAT | Threat model and ranked hardening backlog (H-ids) | done | `docs/security-threat-model` | [#18](https://github.com/onemindos/ONEMINDOS/pull/18) |
| PARITY-RESCORE | Parity re-score against `main` (Wave G #5): umbrel-parity and umbrel2 rows marked done / open PR / not started, next streams proposed | review | `docs/parity-rescore` | PR pending |
| SEC-REREVIEW | Security re-review (Wave G #3): threat model refresh, route/authz inventory, fresh P0/P1/P2 backlog, P0 fixes | review | `docs/threat-model-refresh` | PR pending |
| SEC-REREVIEW | Security re-review (Wave G #3): threat model refresh, route/authz inventory, fresh P0/P1/P2 backlog, P0 fixes | done | `docs/threat-model-refresh` | [#71](https://github.com/onemindos/ONEMINDOS/pull/71) |
| PA-UI | Design system `@onemind/ui`: tokens and components, light and dark | done | `feat/design-system` | [#20](https://github.com/onemindos/ONEMINDOS/pull/20) |
| PA-SITE | Website (Astro + Starlight) committed | done | `feat/website` | [#19](https://github.com/onemindos/ONEMINDOS/pull/19) |
| PA-MOBILE | Mobile shell (Expo) committed | done | `feat/mobile-shell` | [#21](https://github.com/onemindos/ONEMINDOS/pull/21) |
| MKT-CANDIDATES | Ranked Market candidate list from 7 competitor stores | done | `feat/app-candidates` | [#22](https://github.com/onemindos/ONEMINDOS/pull/22) |
| MKT-BATCH-2-3 | Market batches 2 and 3: 17 apps; the 12 the CI gate failed are `tier: blocked` with the reason in manifest and README; Stirling-PDF, Docmost, Duplicati queued as licence-blocked | in-progress (agent A) | `feat/market-batch-2-3` | [#49](https://github.com/onemindos/ONEMINDOS/pull/49) |
| CORE-NET-P1 | Mesh (Headscale + DERP), NATS leaf, app proxy, box CA, NAT lab (+ UMB-APP-7, UMB-APP-8) | done | `feat/core-net` | [#37](https://github.com/onemindos/ONEMINDOS/pull/37) |
| UI-LEAP | Parity audit, customization, Home widgets, Store + app management, shell, Settings (+ UMB-DESK-2, -3, -4, -8) (step 0 on sign-in) | in-review | `claude/p0-trust-this-box-passkeys` | [#589](https://github.com/onemindos/ONEMINDOS/pull/589) |
| MKT-TAXONOMY | App and deployment categories | done | `feat/app-taxonomy` | [#28](https://github.com/onemindos/ONEMINDOS/pull/28) |
| E2E-GOLDEN | Golden-path e2e: `install.sh` hub in a VM (Lima, QEMU/KVM), Playwright dashboard + MCP agent + audit, `verify.sh`; `e2e.yml` on PRs and nightly. Green in Lima 2026-11-12 | done | `feat/e2e-golden-path` | [#54](https://github.com/onemindos/ONEMINDOS/pull/54) |
| MKT-BATCH-1 | Market batch 1: 10 apps from CANDIDATES.md (§9.5); apps the CI gate failed are `tier: blocked` with the reason in manifest and README | done | `feat/market-batch-1` | [#61](https://github.com/onemindos/ONEMINDOS/pull/61) |
| E2E-GOLDEN | Golden-path e2e: `install.sh` hub in a VM (Lima, QEMU/KVM), Playwright dashboard + MCP agent + audit, `verify.sh`; `e2e.yml` on PRs and nightly. Green in Lima 2026-11-12 | in-progress | `feat/e2e-golden-path` | – |
| MKT-BATCH-1 | Market batch 1: 10 apps from CANDIDATES.md (§9.5); apps the CI gate failed are `tier: blocked` with the reason in manifest and README | in-progress (agent A) | `feat/market-batch-1` | [#61](https://github.com/onemindos/ONEMINDOS/pull/61) |
| MKT-UNBLOCK-1 | Market unblock part 1 (Wave G #7): per blocked app, is a fixed image published? Only verified pins bumped (uptime-kuma 2.5.11, paperless-ngx postgres Alpine); `apps/_intake/UNBLOCK.md` lists every blocked app | review | `apps/market-unblock-1` | [#80](https://github.com/onemindos/ONEMINDOS/pull/80) |
| MKT-BATCH-4-5 | Market batches 4 and 5: 17 apps; the 15 the CI gate failed are `tier: blocked` with the reason in manifest and README | in-progress (orchestrator) | `feat/market-batch-4-5` | [#62](https://github.com/onemindos/ONEMINDOS/pull/62) |
| CORE-NET-P1 | Mesh (Headscale + DERP), NATS leaf, app proxy, box CA, NAT lab (+ UMB-APP-7, UMB-APP-8) | in-progress | `feat/core-net` | – |
| UI-LEAP | Parity audit, customization, Home widgets, Store + app management, shell, Settings (+ UMB-DESK-2, -3, -4, -8) (step 0 on sign-in) | in-review | `claude/p0-trust-this-box-passkeys` | [#589](https://github.com/onemindos/ONEMINDOS/pull/589) |
| MKT-TAXONOMY | App and deployment categories | in-progress | `feat/app-taxonomy` | – |
| PLAN-E1 | Workbench (G0) and gate content re-synced to D-007 | todo | founder lab kit | – |
| LEAP-DOCS | Leap specs, workstreams, backlog, status, decisions, CHANGELOG | done | `docs/leap` | [#16](https://github.com/onemindos/ONEMINDOS/pull/16) |

### S1: contract §12, plumbing, sandbox, SDK/CLI/MCP foundations (weeks 1–5)

| Id | Title | State | Branch | PR |
|---|---|---|---|---|
| C12-A | Contract §12-a: conventions, error codes (`rate_limited`, `policy_r… | todo | – | – |
| C12-H | Contract §12-h: MCP additions (scopes in `spec.agent`, preview, wit… | todo | – | – |
| DEV-API-1 | Route inventory, conventions, `routes.py` registration seam | todo | – | – |
| DEV-API-3 | Error model v1: `request_id`, `details`, opt-in new codes, size limits | todo | – | – |
| DEV-SDK-1 | Spec readiness: response models, stable operation ids, open enums… | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| DEV-API-2 | OpenAPI compat gate (oasdiff) and `x-onemind` extension linter | todo | – | – |
| DEV-SDK-2 | Generation toolchain and CI staleness check | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| DEV-API-4 | Pagination (Link), filters, ETag/If-Match, `Idempotency-Key` header | todo | – | – |
| DEV-API-5 | Scopes, role defaults, `/v1/me`, step-up hook | todo | – | – |
| CORE-SANDBOX-1 | Rule file and pure-Python checker with fixtures | in-progress (merged in #40; rest unverified) | `feat/sec-p0` | [#40](https://github.com/onemindos/ONEMINDOS/pull/40) |
| CORE-SANDBOX-2 | Gateway renders, checks and stores the plan; `apply -f -` with the… | in-progress (merged in #40; rest unverified) | `feat/sec-p0` (local; render, check, `apply -f -`, `policy_refused` done; stored plan and `plan_sha256` open) | [#40](https://github.com/onemindos/ONEMINDOS/pull/40) |
| CORE-SANDBOX-3 | PSA `restricted` in the image and `install.sh` | in-progress (merged in #40; rest unverified) | `feat/sec-p0` (local; `install.sh` and app namespaces done; image change recorded in SECURITY.md §7a) | [#40](https://github.com/onemindos/ONEMINDOS/pull/40) |
| CORE-SANDBOX-4 | Gateway RBAC, `ValidatingAdmissionPolicy`, short-lived bound token | in-progress (merged in #40; rest unverified) | `feat/sec-p0` | [#40](https://github.com/onemindos/ONEMINDOS/pull/40) |
| CORE-SANDBOX-5 | Default-deny NetworkPolicy per app, host nftables, `spec.network.eg… | in-progress (merged in #40; rest unverified) | `feat/sec-p0` (local; host nftables open) | [#40](https://github.com/onemindos/ONEMINDOS/pull/40) |
| CORE-SANDBOX-6 | app-gate uses the same checker; `scan.json` gains `policy_version`… | todo | – | – |
| CORE-AUTO-1 | Risk classes on action types, enforced in the approve path | todo | – | – |
| DEV-API-7 | Actions v1: risk, `plan_sha256` binding, preview, cancel, action-ty… | todo | – | – |
| CORE-SEC-1 | HTTPS with a per-box CA, loopback-only HTTP, pairing QR | todo | – | – |
| CORE-SEC-2 | Owner passkey, sessions, passkey-signed approvals (`approve-options`) | in-progress (merged in #41; rest unverified) | `feat/identity` | [#41](https://github.com/onemindos/ONEMINDOS/pull/41) |
| CORE-SEC-3 | Token lifecycle: create, rotate, expire, revoke, CLI | in-progress (merged in #41; rest unverified) | `feat/identity` | [#41](https://github.com/onemindos/ONEMINDOS/pull/41) |
| CORE-SEC-4 | NATS nkeys and TLS | todo | – | – |
| CORE-SEC-6 | `onemind audit verify`, signed checkpoints, agent kill switch (agent kill switch built; signed audit checkpoints still to do) | in-review | `claude/159-agent-kill-switch` | [#358](https://github.com/onemindos/ONEMINDOS/pull/358) |
| CORE-SEC-7 | Pending cap, plan card fields, "written by agent" label | todo | – | – |
| CORE-SEC-8 | Signing keys in GitHub environments, split jobs | todo | – | – |
| CORE-SEC-9 | CSP and security headers, body and rate limits | todo | – | – |
| DEV-API-6 | Tokens API and per-plugin tokens from manifest `spec.api` scopes | todo | – | – |
| DEV-API-8 | Events stream over SSE with resume and scope filtering | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| DEV-API-9 | Audit read, verify and signed off-box checkpoints | todo | – | – |
| DEV-SDK-3 | TypeScript `@onemind/sdk` core: client, auth, typed errors, retries… | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| DEV-SDK-5 | Go SDK module | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| DEV-SDK-6 | Python `onemind-sdk`, sync and async | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| DEV-SDK-8 | Shared conformance suite and mock gateway | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| DEV-CLI-1 | CLI skeleton: command tree, global flags, `--json`, exit codes, con… | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| DEV-CLI-2 | `login`, `logout`, `context`; keychain and 0600 file store; TLS pin | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| DEV-CLI-3 | Read commands: `status`, `nodes`, `apps`, `actions`, `version` | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| DEV-CLI-4 | Action flow: install/remove, approve/deny/watch, `--wait`, effects… | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| DEV-CLI-5 | `audit verify` (file, gateway, checkpoint) and `audit tail` | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| DEV-CLI-13 | Completion, generated reference and man pages, signed releases, ima… | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| DEV-MCP-1 | Read catalogue v1 and resources; `mcp.py` becomes the `mcp/` packag… | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| DEV-MCP-2 | Per-agent scopes and grants, filtered `tools/list`, pause and revok… | todo | – | – |
| DEV-MCP-4 | Rate limits per principal and the pending cap | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| DEV-MCP-7 | `onemind mcp` stdio bridge with login (keychain, CA pin), `doctor`… | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| DEV-CLI-12 | `onemind mcp` acceptance | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| CORE-DASH-1 | `ui/` components v0 and dark mode | todo | – | – |
| CORE-DASH-3 | Approvals plan card with passkey approve | todo | – | – |
| CORE-DASH-4 | Activity (audit) and Agents (suspend) screens | todo | – | – |
| DEV-MCP-5 | Prompt-injection defences: `<untrusted>` marking, `AgentNote` on th… | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| CORE-UPDATE-2 | Local socket, `/v1/os/*`, `os.update` and `os.rollback` actions (/v1/os/updates read routes and the os.update.install approval landed; the local update socket is still missing) (the gateway reaches the host executor, so an approved OS install runs through onemindd host serve; restart, shutdown and factory reset use the same link once their routes merge) | in-progress | `claude/146-host-socket-link` | [#493](https://github.com/onemindos/ONEMINDOS/pull/493) |
| CORE-UPDATE-4 | Metal runs for G1 on the x86 mini PC; start the Pi soak (kit only; the metal run is the founder's step) (power-pull harness for G1 (manual, Redfish, IPMI, smart-plug backends); not run on metal) | in-review | `claude/215-g1-rollback-power-harness` | [#471](https://github.com/onemindos/ONEMINDOS/pull/471) |
| DEV-CLI-6 | `update status/check/apply` via the onemindd socket on the box, `os… | todo | – | – |
| DEV-CLI-14 | Headless local context over the onemindd socket with peer-uid check | todo | – | – |
| PLAN-E6 | Manifest v1 freeze: merge with research 29 §6, converter, one valid… (first slice: one validator and the v1alpha1 to v1 converter; the v1 flip of apps and the extended section 6 rules are still open) | in-review | `feat/175-manifest-v1-validator` | PR pending |
| PLAN-E5 | App factory: 15 apps by week 6, 30 by week 13, trust cards | todo | – | – |
| CORE-WEB-1 | Commit `site/`, CI build, link check, axe, deploy to GitHub Pages | todo | – | – |

### S2: fabric, backups, notifications, dashboard redesign, mobile v1 (weeks 5–9)

| Id | Title | State | Branch | PR |
|---|---|---|---|---|
| C12-B | Contract §12-b: fabric routes, heartbeat `fabric` | todo | – | – |
| C12-D | Contract §12-d: backups, manifest `backup:`, heartbeat `backup` | todo | – | – |
| C12-E | Contract §12-e: notifications, activity, repairs | todo | – | – |
| C12-G | Contract §12-g: approval challenge and iOS relay contract | todo | – | – |
| CORE-SEC-5 | LUKS2 data, k3s secrets encryption, WireGuard pod traffic | todo | – | – |
| CORE-SEC-10 | Identity floor: on-box IdP, roles, retire v0 tokens | todo | – | – |
| CORE-FABRIC-1 | `node.join` action, join tickets and requests, `onemind fabric join… (Add a machine window: join ticket and QR, mesh, box CA download) | in-review | `claude/ui-add-machine` | PR pending |
| DEV-API-10 | Fabric route shapes | todo | built inside CORE-FABRIC-1 | – |
| CORE-FABRIC-2 | Per-node identity (nkey, cert, principal) and revocation | todo | – | – |
| CORE-FABRIC-3 | `node.remove` with drain | todo | – | – |
| CORE-FABRIC-4 | Capability labels, affinity from `requires`, Market verdict (labels from heartbeats, placement from spec.requires, GET /v1/apps/{id}/placement) (placement now pins pods to the chosen machine, enforces GPU count and card memory, keeps big apps off the hub) | in-review | `claude/171-capability-labels`, `claude/p1-ram-gpu-fit-placement` | PR pending |
| CORE-FABRIC-5 | Leaf mode in onemindd (no k3s) (first slice: JetStream outbox on the leaf, hub source stream, onemind fabric outbox) (node events and heartbeats of record go through the leaf outbox) | in-review | `claude/170-leaf-mode`, `claude/lab-node-events-store-forward` | PR pending |
| CORE-NET-1 | Headscale adapter and config/DERP-map renderer | todo | – | – |
| CORE-NET-2 | Mesh policy generated from OneMind roles | todo | – | – |
| CORE-NET-3 | Node mesh enrollment and LAN-first coordinator resolver | todo | – | – |
| CORE-NET-4 | NATS hub users + leaf listener and node leaf config renderers | todo | – | – |
| CORE-NET-5 | `onemind-edge`: SNI/host routes, forward-auth, upgrades, ACME | todo | – | – |
| CORE-NET-6 | LAN names: avahi hosts, conflict check, mesh extra records | todo | – | – |
| CORE-NET-7 | Relay: SNI router, setup endpoint, WireGuard link, derper build | todo | – | – |
| CORE-NET-8 | Gateway mesh routes, forward-auth, `mesh.*` handlers (app proxy says when an app is stopped or starting; HTTPS open tested end to end (#139 part 1)) (app proxy honours the exposure tier and per-app sharing (#285)) (app exposure tier enforced by network path, not only Host (#285 follow-up)) | in-review | `feat/285-path-tier` | PR pending |
| CORE-NET-9 | Lima lab NT-1…NT-8, NT-17 | todo | – | – |
| CORE-NET-10 | Contract §12.22 networking PR | todo | – | – |
| CORE-NET-11 | Installer and image wiring | todo | – | – |
| CORE-NET-12 | Gateway + onemindd registration; join bundle `mesh` | todo | – | – |
| CORE-NET-13 | Dashboard Network page, Add a device, app links | todo | – | – |
| CORE-NET-14 | Pi budget, throughput and phone matrix on hardware (VM budget + perf-smoke CI: `feat/perf-budget`; Pi numbers wait on F-25) (lab findings: audit log rotation and retention, boot-ready probe fix) | in-progress | `claude/perf-audit-growth-boot-ready` | PR pending |
| CORE-NET-15 | Public app exposure through the relay | parked | – | – |
| DEV-CLI-8 | `fabric qr/join/leave/remove` and `node join` alias | todo | – | – |
| CORE-BACKUP-1 | `onemind-local` Retain StorageClass as default | review | `feat/backups-on` | [86](https://github.com/onemindos/ONEMINDOS/pull/86) |
| CORE-BACKUP-2 | `internal/backup` agent: restic, schedule, three keys, emergency kit (image now ships restic and wires the agent) | in-review | `claude/lab-image-backups-on` | PR pending |
| CORE-BACKUP-3 | k3s datastore online backup with integrity gate | review | `feat/backups-on` | [86](https://github.com/onemindos/ONEMINDOS/pull/86) |
| CORE-BACKUP-4 | Destinations: USB, another OneMind box (append-only), S3 | review | `feat/backups-on` | [86](https://github.com/onemindos/ONEMINDOS/pull/86) |
| CORE-BACKUP-5 | Manifest `backup:` hooks | review | `feat/backups-on` | [86](https://github.com/onemindos/ONEMINDOS/pull/86) |
| CORE-BACKUP-6 | Restore file, app or box, approval-gated; restore at onboarding | review | `feat/backups-on` | [86](https://github.com/onemindos/ONEMINDOS/pull/86) |
| CORE-BACKUP-7 | Verified-restore badge (daily check, weekly scratch restore) | review | `feat/backups-on` | [86](https://github.com/onemindos/ONEMINDOS/pull/86) |
| CORE-NOTIFY-1 | Alert record and store, `/v1/alerts`, NATS subjects, in-app inbox | in-progress (merged in #44; rest unverified) | `feat/notify-monitor` | [#44](https://github.com/onemindos/ONEMINDOS/pull/44) |
| DEV-API-12 | Notifications route shapes | in-progress (merged in #44; rest unverified) | built inside CORE-NOTIFY-1 (`feat/notify-monitor`) | [#44](https://github.com/onemindos/ONEMINDOS/pull/44) |
| BACKUP-WIRE-1 | One backup service inside onemindd, signed jobs, heartbeat `backup`, Debian 13 proof (extends CORE-BACKUP-2) | review | `feat/backups-on` | [86](https://github.com/onemindos/ONEMINDOS/pull/86) |
| DB-SHARED-1 | Shared PostgreSQL for apps with `spec.database` | review | `feat/backups-on` | [86](https://github.com/onemindos/ONEMINDOS/pull/86) |
| CORE-BACKUP-8 | Backups API, screen and alerts | review | `feat/backups-on` | [86](https://github.com/onemindos/ONEMINDOS/pull/86) |
| DEV-API-11 | Backups and restores route shapes | review | `feat/backups-on` | [86](https://github.com/onemindos/ONEMINDOS/pull/86) |
| DEV-CLI-7 | `backup status/list/now/verify` and `restore` | todo | – | – |
| CORE-NOTIFY-2 | Sources: approvals, nodes, updates, backups, scans, audit (H-28) | in-progress (merged in #44; rest unverified) | `feat/notify-monitor`: all but the audit-chain check (H-28) | [#44](https://github.com/onemindos/ONEMINDOS/pull/44) |
| CORE-NOTIFY-3 | Web Push and Android UnifiedPush via the box's ntfy; push registrat… | in-progress (merged in #44; rest unverified) | `feat/notify-monitor`: gateway side done (VAPID, RFC 8291, registrations); browser and phone sides open | [#44](https://github.com/onemindos/ONEMINDOS/pull/44) |
| CORE-NOTIFY-4 | iOS APNs relay | todo | – | – |
| CORE-NOTIFY-5 | Repairs with fix actions | todo | (alert `fix` → request already works in `feat/notify-monitor`) | – |
| CORE-NOTIFY-6 | Email, webhook, Matrix, Telegram channels; routing and quiet hours | in-progress (merged in #44; rest unverified) | `feat/notify-monitor`: email, webhook, ntfy, routing, quiet hours, digest; Matrix and Telegram open | [#44](https://github.com/onemindos/ONEMINDOS/pull/44) |
| CORE-MON-1 | Monitoring: app health, restarts, logs, app and node metrics, thresholds (contract §12.15) | in-progress (merged in #44; rest unverified) | `feat/notify-monitor` | [#44](https://github.com/onemindos/ONEMINDOS/pull/44) |
| CORE-UPDATE-3 | Updates screen and "What's new" (Updates screen reads real heartbeat data) | in-review | `claude/142-os-updates` | [#357](https://github.com/onemindos/ONEMINDOS/pull/357) |
| CORE-UPDATE-5 | App updates through approval (catalog diff, `app.update`) | todo | – | – |
| CORE-UPDATE-6 | Health-gated app updates with snapshot and revert | todo | – | – |
| CORE-UPDATE-7 | Offline grace and USB/LAN mirror installs | todo | – | – |
| CORE-UPDATE-8 | Rescue console in onemindd (onemindd rescue, owner token, rollback with k3s stopped) | in-review | `feat/rescue-console` | [#268](https://github.com/onemindos/ONEMINDOS/pull/268) |
| CORE-DASH-2 | Move the 5 existing screens onto `@onemind/ui` (dashboard v2: Home, Market, Installed, Approvals, Activity, Nodes, Settings, ⌘K, bell; CRITIQUE #19–#26 fixed; PR open) | done | `feat/dashboard-v2` | [#73](https://github.com/onemindos/ONEMINDOS/pull/73) |
| CORE-DASH-5 | Alerts, Updates and Backups screens | todo | – | – |
| CORE-DASH-7 | PWA and per-app subdomain launcher | todo | – | – |
| CORE-DASH-2 | Move the 5 existing screens onto `@onemind/ui` (dashboard v2: Home, Market, Installed, Approvals, Activity, Nodes, Settings, ⌘K, bell; CRITIQUE #19–#26 fixed; PR open) | review | `feat/dashboard-v2` | – |
| CORE-DASH-5 | Alerts, Updates and Backups screens | review | `feat/dashboard-wiring` | – |
| CORE-DASH-9 | Dashboard wiring pass (HANDOFF B5): pages for every API on main, first-run wizard, passkey sign-in, PWA, i18n scaffold; "coming soon" for APIs not on main | review | `feat/dashboard-wiring` | – |
| CORE-DASH-7 | PWA and per-app subdomain launcher | review | `feat/dashboard-wiring` | – |
| CORE-DASH-8 | Typed widgets on Home; "show the equivalent call" toggle | todo | – | – |
| DEV-SDK-4 | Dashboard and mobile moved onto `@onemind/sdk` | todo | – | – |
| DEV-SDK-7 | SSE in all three SDKs, polling fallback, React Native transport | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| CORE-MOBILE-1 | Shell on the generated `sdk/ts`; icon and splash | todo | – | – |
| CORE-MOBILE-2 | QR pairing with CA pinning, HTTPS only | todo | – | – |
| CORE-MOBILE-3 | Passkey sign-in and signed approvals; plan card | in-review | `feat/mobile-v1` | [#63](https://github.com/onemindos/ONEMINDOS/pull/63) |
| CORE-MOBILE-4 | Android UnifiedPush | in-review | `feat/mobile-v1` | [#63](https://github.com/onemindos/ONEMINDOS/pull/63) |
| CORE-MOBILE-5 | iOS service extension and relay registration (with NOTIFY-4) | in-progress (merged in #63; rest unverified) | `feat/mobile-v1`: phone-side relay client; the hub refuses `apns` until CORE-NOTIFY-4 | [#63](https://github.com/onemindos/ONEMINDOS/pull/63) |
| CORE-MOBILE-6 | Alerts and Activity tabs, offline cache, checkpoint store | in-review | `feat/mobile-v1` | [#63](https://github.com/onemindos/ONEMINDOS/pull/63) |
| CORE-NOTIFY-7 | Actionable notifications open the approval card | todo | – | – |
| DEV-MCP-3 | Request-only writes: `withdraw_request`, `preview_action`, `plan_sh… | todo | – | – |
| DEV-MCP-6 | MCP audit entries, read summaries, trace context, audit tools | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| DEV-MCP-8 | Conformance CI with official TS, Python, Go clients and the bridge | in-progress (merged in #48; rest unverified) | `feat/devsurface` | [#48](https://github.com/onemindos/ONEMINDOS/pull/48) |
| DEV-MCP-9 | MCP revision 2025-11-25 and the `versions.py` adapter split | todo | – | – |
| DEV-MCP-11 | Prompts, `onemind://docs`, `llms.txt`, `search_docs`, status tools | todo | – | – |
| CORE-WEB-2 | Generated references: CLI, API, schema, errors | todo | – | – |
| CORE-WEB-3 | Apps catalog with scan history | todo | – | – |
| PLAN-E10 | Pi 5 image (G2): RAUC + tryboot, signed image, wizard | todo | – | – |

### S3: automation, plugin SDK v0, website launch, dogfood migration (weeks 9–13)

| Id | Title | State | Branch | PR |
|---|---|---|---|---|
| C12-C | Contract §12-c: deployments, manifest `health`, `settings`, `secret… | todo | – | – |
| C12-F | Contract §12-f: automation | todo | – | – |
| C12-PLG | Contract plugins amendment: `kind: plugin`, `plugin.invoke`, `plugi… | todo | – | – |
| CORE-AUTO-2 | Scheduler and event/webhook triggers that create actions (schedule and event rules built; webhook triggers and the NATS JetStream consumer not yet) | in-review | `feat/automation` | [#75](https://github.com/onemindos/ONEMINDOS/pull/75) |
| CORE-AUTO-3 | Standing approvals with ledger-counted limits (built with windows, F-6 and kill switch; passkey step-up waits for identity) | in-review | `feat/automation` | [#75](https://github.com/onemindos/ONEMINDOS/pull/75) |
| CORE-AUTO-4 | Dry run, CLI (`auto`, `policy`) and Automations page (dry run and enable gate built; CLI and page not yet) | in-review | `feat/automation` | [#75](https://github.com/onemindos/ONEMINDOS/pull/75) |
| CORE-AUTO-5 | Failure and recovery notifications, repairs hook-up (breaker publishes automation.breaker.opened; notification routing not yet) | in-review | `feat/automation` | [#75](https://github.com/onemindos/ONEMINDOS/pull/75) |
| DEV-API-13 | Automation and OS update route shapes (automation routes of contract 12.17) | in-review | `feat/automation` | [#75](https://github.com/onemindos/ONEMINDOS/pull/75) |
| DEV-CLI-9 | `notify test`, `tokens list/create/revoke`, `rules` alias | todo | – | – |
| CORE-DASH-6 | Settings (sessions, tokens, pairing) and Automations screens | todo | – | – |
| CORE-DEPLOY-1 | `onemind deploy` (kustomize, Helm, Compose) → private app | todo | – | – |
| CORE-DEPLOY-2 | On-box scan Job bound to digests (first slice: sandboxed Trivy and cosign Job, pinned by digest, offline after first sync; community sources and migrate use it; ClamAV, scheduled DB refresh and a CLI verb are left) | in-review | `claude/p0-onbox-image-scan` | PR pending |
| CORE-DEPLOY-3 | Revisions, history and rollback | todo | – | – |
| CORE-DEPLOY-4 | Write-only secrets (app secret store built (spec.secrets, sealed owner input, AES-256-GCM at rest, server-side apply, rotation); dashboard wiring still to do) | in-review | `feat/app-secrets` | PR pending |
| CORE-DEPLOY-5 | Watched Git source with a diff card | todo | – | – |
| CORE-DEPLOY-6 | Migration kit (`onemind migrate check/import/pin`) (onemind migrate role/plan/import/copy/cutover/revert) | review | `feat/migrate-kit` | [#76](https://github.com/onemindos/ONEMINDOS/pull/76) |
| DEV-CLI-10 | `app scaffold/validate/gate/dev`, one validator shared with Python | todo | – | – |
| DEV-PLG-1 | Manifest `extensions`, `permissions`, `plugin`, `compat` + Go valid… | todo | – | – |
| DEV-PLG-2 | TypeScript `@onemind/plugin` (server and widget) | todo | – | – |
| DEV-PLG-3 | Gateway plugin registry, `kind: plugin` principal, `/v1/plugins/*` | todo | – | – |
| DEV-PLG-4 | Tool projection to `/mcp` and the CLI | todo | – | – |
| DEV-PLG-5 | Widget host: typed templates, sandboxed iframe, postMessage bridge… | todo | – | – |
| DEV-PLG-6 | Settings panel (JSON Schema form) and secrets API | todo | – | – |
| DEV-PLG-7 | OCI pack, private-tier signing, install by digest, `plugin verify` | todo | – | – |
| DEV-PLG-8 | `onemind plugin dev` (mock hub, harness, hot reload) and `init` tem… | todo | – | – |
| DEV-PLG-9 | Revocation list client (phase 1); TUF delegation and countersignatu… | todo | – | – |
| DEV-CLI-11 | `plugin init/dev/pack/publish` acceptance | todo | built inside DEV-PLG-7, -8, -14 | – |
| CORE-UPDATE-9 | Fleet-staged updates (gateway release service (fleet view, staged rollout, pause and owner-approved resume); node-side update.apply consumer still open) | in-review | `claude/156-fleet-staged-updates` | [#383](https://github.com/onemindos/ONEMINDOS/pull/383) |
| CORE-FABRIC-6 | Read-only fleet view | todo | – | – |
| CORE-MOBILE-7 | Store releases (TestFlight, Play internal → public) with privacy la… (iPhone release lane built, waits for Apple secrets) | in-progress | `claude/ios-release-ready` | PR pending |
| DEV-SDK-9 | Publish to npm, PyPI and the Go proxy with trusted publishing and p… | todo | – | – |
| DEV-SDK-10 | API reference and quickstarts on the website | todo | – | – |
| CORE-WEB-4 | GitHub Discussions and giscus (click-to-load) | todo | – | – |
| CORE-WEB-5 | Blog and launch posts L1/L2/L3 | todo | – | – |
| CORE-DOGFOOD-1 | `onemind doctor --wave N` gate checker | todo | – | – |
| CORE-DOGFOOD-2 | Migration fixtures and docs | todo | – | – |
| CORE-DOGFOOD-3 | Remote access app and exposure review | todo | – | – |
| CORE-DOGFOOD-4 | Per-app metrics and logs; metrics stack as a Market app | todo | – | – |
| CORE-DOGFOOD-5 | GPU enablement (toolkit, device plugin, placement) | todo | – | – |
| CORE-DOGFOOD-6 | Run migration waves 0–5; log gaps against the owning spec | todo | – | – |
| PLAN-E11 | Jetson and platform floor (G3) | todo | – | – |

### S4+: phase 2 and parked

| Id | Title | State | Branch | PR |
|---|---|---|---|---|
| DEV-PLG-10 | Gateway-mediated plugin events, alerts with actions, automation tri… | todo | – | – |
| DEV-PLG-11 | Plugin data volume and backup hooks | todo | – | – |
| DEV-PLG-12 | Scan gate for plugin artifacts | todo | – | – |
| DEV-PLG-13 | Testing harness (TS, Python, Go) and `onemind plugin test` | todo | – | – |
| DEV-PLG-14 | Publish from CI (OIDC), public plugin index, review checklist, Mark… | todo | – | – |
| DEV-PLG-15 | Mobile plugin cards (typed templates, native) | todo | – | – |
| DEV-PLG-16 | Plugin docs: tutorial, reference, bridge spec, also over MCP | todo | – | – |
| DEV-MCP-10 | MCP revision 2026-07-28: discover, stateless calls, tasks for appro… (first slice: server/discover, stateless calls, header checks, ttlMs, tasks for approval waits, per-tool scopes) | in-review | `claude/169-mcp-2026-07-28` | PR pending |
| DEV-MCP-12 | OAuth façade: RFC 9728 metadata, audience-bound tokens, browser log… | todo | – | – |
| CORE-WEB-6 | Self-host the site on OneMind; Discourse forum | todo | – | – |
| PH2-DESKTOP | Desktop shell and module host (research 12, D-003) | parked | – | – |
| PLAN-E7-LAB | Typed capabilities and actuation behind the lab flag | parked | – | – |
| PLAN-E14 | TAK field kit preview | parked | – | – |
| PLAN-E15 | Robot in simulation | parked | – | – |
| DEV-API-14 | Superseded by DEV-SDK-1…10 | superseded | – | – |

### Fabric follow-through (Wave G #8)

Plan: [fabric/EPICS.md](fabric/EPICS.md). First stream: [fabric/STREAM-1.md](fabric/STREAM-1.md).

| Id | Title | State | Branch | PR |
|---|---|---|---|---|
| FAB-PLAN | Fabric epics and first build stream (docs) | done | `docs/fabric-epics` | [#69](https://github.com/onemindos/ONEMINDOS/pull/69) |
| FAB-1 | Fabric contract PR: `site_id`, heartbeat `fabric`, naming reservation | todo | – | – |
| FAB-2 | F1 conformance suite (FT/NT list plus negative tests) | todo | – | – |
| FAB-3 | Leaf soak, 7 days, production permissions | todo | – | – |
| FAB-4 | Installer mode on stock Debian and Ubuntu | todo | – | – |
| FAB-5 | AI-door rules A1 to A10 in the gateway | todo | – | – |
| FAB-6 | 24-hour WAN-cut lab | todo | – | – |
| FAB-7 | Re-run fabric refuters with separate agents | todo | – | – |
| CORE-ADAPT-1…4 | Adapter profile, MQTT/Sparkplug, Modbus, capability registry | todo | – | – |
| MULTI-CLUSTER-1…8 | Sites, summaries, rings, Sites view, grants, scale | todo | – | – |
| CORE-ROBOT-1…3 | Jetson companion leaf, MAVLink missions, ROS 2 bridge | todo | – | – |
| CORE-FDO-1 | FDO zero-touch front end | todo | – | – |

### UMB: umbrelOS 2 study epics

From [`docs/umbrel2/`](../umbrel2/README.md). Order and acceptance in [BACKLOG.md](BACKLOG.md#umb-umbrelos-2-study-epics); study epics merged into existing rows are listed there and have no row here. 116 rows: 3 in-progress (build slices on unpushed branches), 113 todo. UMB-MACH rows wait on founder decision F-57.

#### UMB in S1

| Id | Title | State | Branch | PR |
|---|---|---|---|---|
| UMB-STOR-0 | Contract: storage reads, storage.* action types, heartbeat storag… | todo | – | – |
| UMB-STOR-3 | onemindd storage inventory and health collector (lsblk, smartctl, nv… | done | `feat/onemindd-storage` | [#31](https://github.com/onemindos/ONEMINDOS/pull/31) |
| UMB-FILES-0 | Contract 12-files: roots, file API, action types, MCP tools, manifes… | todo | – | – |
| UMB-ACCT-1 | Kanidm spike: host service, offline first boot, groups, OIDC client,… (run 2 is lab evidence for F-33 option (a), F-33 stays open; TOTP replay still fails) | in-review | `claude/lab-umb-acct-1` | [#1141](https://github.com/onemindos/ONEMINDOS/pull/1141) |
| UMB-ACCT-2 | Contract: role child, access:* and sessions:self scopes, acce… | todo | – | – |
| UMB-ACCT-13 | Lab: passkey across LAN and mesh names; hybrid sign-in from a TV bro… | todo | – | – |
| UMB-AGT-1 | Contract: agents, pairings, new request types, request_access, tr… | todo | – | – |
| UMB-AGT-3 | Agent pairing (device-code shape): `/v1/agent-pairings*`, limits, pa… | todo | – | – |
| UMB-AGT-4 | Persistent MCP client identity, capped agent_clients, agent.ident… | todo | – | – |
| UMB-APP-0 | Contract: app lifecycle action types, /v1/apps/{id} detail, /plan… | review | `feat/app-lifecycle` | – |
| UMB-APP-2 | Signed catalog: CI builds `catalog.json` with a cosign signature; ga… | todo | – | – |
| UMB-APP-12 | Logs endpoint, redacted | todo | – | – |
| UMB-APP-3 | Plan endpoint with dependency resolution, alternatives and dependant… | review | `feat/app-lifecycle` | – |
| UMB-APP-18 | Schema: tagline, category, tags, developer, gallery, rela… | todo | – | – |
| UMB-CLIENT-0 | Contract 12-clients: discovery, devices, photo sources, shares, even… | todo | – | – |
| UMB-CLIENT-1 | Discovery: `_onemind._tcp` advert and `GET /v1/discovery` with the C… | todo | – | – |
| UMB-CLIENT-3 | Client kit (TypeScript and Rust) with shared test vectors | todo | – | – |
| UMB-PHOTO-0 | Photos licence rows and contract §12-p | todo | – | – |
| UMB-DESK-0 | Contract: `/v1/me/home`, `/v1/wallpapers`, shortcut preview, widget… | todo | – | – |
| UMB-DESK-1 | Home document store and routes (per person, ETag) (store and routes for the Home document; the phone applies the theme (#144)) | in-review | `feat/144-me-home` | PR pending |
| UMB-DESK-7 | `Sheet`, `ImmersiveDialog`, `TargetPicker` | todo | – | – |
| UMB-SYS-13 | Yank a published OS release | todo | – | – |

#### UMB in S2

| Id | Title | State | Branch | PR |
|---|---|---|---|---|
| UMB-CLIENT-2 | Device registry, `device.add` action, DPoP tokens, revoke | todo | – | – |
| UMB-STOR-2 | Initrd assembly and recovery mode markers (boot assembly of the data set (onemindd storage assemble) built; image patch for LUKS2 data not applied (F-61, F-62)) | in-review | `feat/storage-actions` | PR pending |
| UMB-STOR-4 | Storage operation engine: protect, add, replace, remove, scrub, sepa… (journaled operation engine in onemindd storage serve built and lab-proven with power cuts; off unless the service runs) | in-review | `feat/storage-actions` | PR pending |
| UMB-STOR-5 | Gateway storage API and action executor (gateway storage routes and the five storage.mirror action types built on the feature action registry; off by default (ONEMIND_STORAGE_ENABLED)) | in-review | `feat/storage-actions` | PR pending |
| UMB-STOR-6 | Scrub scheduler and health alerts | todo | – | – |
| UMB-STOR-7 | App snapshots: one subvolume per PV, snapshot before app and OS upda… | todo | – | – |
| UMB-STOR-8 | Storage page, disk detail, protect flow, recovery screen, node-card… | todo | – | – |
| UMB-STOR-9 | Storage CLI and MCP tools | todo | – | – |
| UMB-STOR-13 | External USB disks: auto-mount by filesystem UUID as `usb:<uuid>` ro… | todo | – | – |
| UMB-FILES-1 | Node file server: confined operations, trash, resumable (tus) upload… (resumable uploads (tus, sha256 checks) and confined paths built in the gateway; the node file server in onemindd is not yet) | in-review | `feat/files` | [#77](https://github.com/onemindos/ONEMINDOS/pull/77) |
| UMB-FILES-2 | Gateway file API, roots, shares; data plane vs action split (gateway file API built: Home and Shared spaces by role, browse, preview, ranged downloads, moves, trash, quotas) | in-review | `feat/files` | [#77](https://github.com/onemindos/ONEMINDOS/pull/77) |
| UMB-FILES-3 | File index, search, thumbnails and previews in a sandbox | todo | – | – |
| UMB-FILES-4 | Files page (list, grid, upload queue, preview, search, trash) | todo | – | – |
| UMB-FILES-6 | Folder grants for apps and agents (folder grants to apps and agents behind owner approval built; executor mount hook and MCP tools not yet) | in-review | `feat/files` | [#77](https://github.com/onemindos/ONEMINDOS/pull/77) |
| UMB-FILES-7 | Rewind: restore points per path, `files.restore` with undo | todo | – | – |
| UMB-PHOTO-1 | Photos service skeleton and catalog | todo | – | – |
| UMB-PHOTO-2 | Photo ingest and indexer | todo | – | – |
| UMB-PHOTO-3 | Photo backup protocol server, receipts with digest check (includes U… | todo | – | – |
| UMB-PHOTO-4 | Phone photo backup, iOS and Android (includes UMB-CLIENT-6, -7, UMB-… | in-progress (merged in #34; rest unverified) | `feat/mobile-photos` | [#34](https://github.com/onemindos/ONEMINDOS/pull/34) |
| UMB-PHOTO-5 | Dashboard Photos (timeline, viewer, albums, favourites, Trash) | todo | – | – |
| UMB-PHOTO-8 | Photos storage safety and backups (includes UMB-CLIENT-5) | todo | – | – |
| UMB-ACCT-4 | People API: `/v1/users`, enrolment links, disable, tombstoned delete… | todo | – | – |
| UMB-ACCT-5 | App access and forward-auth policy | todo | – | – |
| UMB-ACCT-6 | OIDC clients for apps at install; header mapping for header apps | todo | – | – |
| UMB-ACCT-7 | Child policy and access requests | todo | – | – |
| UMB-ACCT-8 | CLI groups `users`, `access`, `sessions` | todo | – | – |
| UMB-ACCT-9 | MCP tools for people and access requests | todo | – | – |
| UMB-ACCT-10 | Dashboard: sign-in, first boot, People, Access card, child Home, My… | todo | – | – |
| UMB-ACCT-11 | Phone: OIDC sign-in in the system browser, secure refresh token, chi… | todo | – | – |
| UMB-ACCT-12 | Identity in backups and restore | todo | – | – |
| UMB-APP-1 | App gate computes install size, archs, release notes, gallery checks | todo | – | – |
| UMB-APP-4 | Lifecycle actions start, stop, restart, update, configure with progr… | review | `feat/app-lifecycle` | – |
| UMB-APP-5 | Remove keeps data; separate owner-only data delete with typed confir… | review | `feat/app-lifecycle` | – |
| UMB-APP-9 | Host ports with conflict check in the plan; avahi name per app (host port declarations, CI and per-node conflict checks; avahi names with CORE-NET) | in-review | `feat/appstore-depth` | [#57](https://github.com/onemindos/ONEMINDOS/pull/57) |
| UMB-APP-13 | App page and Market polish: facts band, permissions, notes, related… | todo | – | – |
| UMB-AGT-5 | `onemind mcp pair` and `onemind mcp setup <client>`; keychain; confi… | todo | – | – |
| UMB-AGT-6 | Troubleshooting tools: app status and logs, node logs, system health… | todo | – | – |
| UMB-AGT-10 | Agents page, Connect wizard, pairing card, agent activity, "Agent at… | todo | – | – |
| UMB-AGT-9 | `request_access` deep links and the access landing | todo | – | – |
| UMB-AGT-11 | Agent tokens wiped on restore; conformance for pairing and new tools | todo | – | – |
| UMB-CLIENT-8 | Desktop app v1 (Tauri): tray, discovery, pairing, status, open in br… | done (skeleton #33, v1 #51; owner-approved device pairing CLIENT-2/3, CA pin and Ubuntu CI still open) | `feat/desktop-client`, `feat/desktop-v1` | [#33](https://github.com/onemindos/ONEMINDOS/pull/33), [#51](https://github.com/onemindos/ONEMINDOS/pull/51) |
| UMB-CLIENT-10 | Desktop approvals, alerts and events | done (passkey approvals hand off to the browser; native passkeys a follow-up spike) | `feat/desktop-v1` | [#51](https://github.com/onemindos/ONEMINDOS/pull/51) |
| UMB-CLIENT-13 | MCP read tools `list_devices`, `photo_backup_status` | todo | – | – |
| UMB-CLIENT-14 | Dashboard Devices page | todo | – | – |
| UMB-DESK-6 | Jobs tray bound to `action.progress` | todo | – | – |
| UMB-DESK-9 | Home and Edit Home wired to the hub | todo | – | – |
| UMB-DESK-10 | Shortcuts with a fenced icon fetch | todo | – | – |
| UMB-DESK-11 | Welcome tips on a new Home | todo | – | – |
| UMB-DESK-16 | Rendered accessibility and performance gate for Home | todo | – | – |
| UMB-SYS-6 | Wi-Fi and static IP with automatic revert | todo | – | – |
| UMB-SYS-8 | Factory reset as a critical action | todo | – | – |
| UMB-SYS-10 | Restart and shut down a node | todo | – | – |
| UMB-MACH-1 | Machines lab kit and feasibility (LT-MACH-1…3) | done | spike/machines | [#70](https://github.com/onemindos/ONEMINDOS/pull/70) |

#### UMB in S3

| Id | Title | State | Branch | PR |
|---|---|---|---|---|
| UMB-STOR-10 | Raspberry Pi 5 storage lab: dual-NVMe and NVMe + USB mirror, power-c… | todo | – | – |
| UMB-STOR-12 | Decision: HDD + SSD acceleration and a ZFS "NAS tier" licence review | todo | – | – |
| UMB-STOR-14 | NAS mounts in: SMB with mDNS discovery and NFS; credentials sealed | todo | – | – |
| UMB-FILES-5 | SMB and WebDAV out, per-person and per-device users (includes UMB-CL… (part 2: Samba in the image (off until a share is approved), host calls that write and check its config, per-person SMB passwords, a separate Time Machine folder, a lab kit; real Mac and Windows proof pending) (share model, owner approval and File sharing screen landed (part 1); Samba and the host operation are part 2) | in-progress | `claude/235-smb-shares-2`, `claude/235-smb-shares` | [#446](https://github.com/onemindos/ONEMINDOS/pull/446), [#443](https://github.com/onemindos/ONEMINDOS/pull/443) |
| UMB-FILES-8 | Cloud import with rclone: Google Drive, Dropbox, OneDrive, WebDAV; i… | todo | – | – |
| UMB-FILES-9 | Cloud account as a backup target (restic `rclone:` backend; extends… | todo | – | – |
| UMB-FILES-10 | Migrate files in from a NAS, old server or another self-hosted OS | todo | – | – |
| UMB-PHOTO-6 | Household photo sharing | todo | – | – |
| UMB-PHOTO-7 | Map and places, offline | todo | – | – |
| UMB-PHOTO-9 | Photos MCP tools and request-only actions | todo | – | – |
| UMB-PHOTO-10 | Photos CLI | todo | – | – |
| UMB-PHOTO-11 | Importers: USB and SD card, folder, Google Takeout, iCloud Photos ex… | todo | – | – |
| UMB-PHOTO-13 | Immich Market app with read-only attach to the OneMind library | todo | – | – |
| UMB-APP-10 | Community sources pinned to a commit, `source.*` actions, on-box sca… (pinned community sources and source actions; install needs the CORE-DEPLOY-2 image scanner) | in-review | `feat/appstore-depth` | [#57](https://github.com/onemindos/ONEMINDOS/pull/57) |
| UMB-APP-14 | CLI `onemind app` lifecycle verbs and `onemind source` (extends DEV-… | todo | – | – |
| UMB-APP-17 | Image cleanup on nodes after update and remove | todo | – | – |
| UMB-AGT-8 | Files read tools and `files.apply_plan` with snapshot and Undo | todo | – | – |
| UMB-CLIENT-9 | Desktop mounts of SMB shares with per-device credentials | todo (WebDAV mount plan: `desktop/docs/FILES.md`; waits on UMB-FILES-5) | – | – |
| UMB-CLIENT-11 | Laptop folder backup with restic to the box (includes UMB-PHOTO-14) | todo | – | – |
| UMB-CLIENT-12 | Desktop release: signing, notarization, MSIX, DMG, AppImage, signed… | todo (updater design: `desktop/docs/UPDATER.md`; waits on F-59, F-61) | – | – |
| UMB-DESK-12 | Live usage across fleet, node and app (includes UMB-SYS-5) | todo | – | – |
| UMB-DESK-13 | CLI `onemind home` and `onemind usage` | todo | – | – |
| UMB-DESK-14 | MCP `get_usage` and `home.change` requests | todo | – | – |
| UMB-MACH-0 | Contract: machine routes, scopes, action types, events | todo | – | – |
| UMB-MACH-2 | KubeVirt + CDI as a signed OS extension; `kvm` and `iommu` capabilit… (KubeVirt and CDI pinned in an optional image layer; Turn on is an owner-approved action; real-KVM result of LT-MACH-2 still gates a release) | in-review | `claude/vm-extension-install` | PR pending |
| UMB-MACH-3 | Gateway machines module: records, render, executor hook, health gate | todo | – | – |
| UMB-MACH-4 | Console broker and dashboard console (noVNC) (gateway console broker; the dashboard noVNC screen and a run on KVM hardware are left) | in-progress | `claude/281-vms-x86` | PR pending |
| UMB-MACH-5 | Machine template catalog and image import or upload | todo | – | – |
| UMB-MACH-13 | Machines dashboard: list, wizard, plan card, settings, Home tile | todo | – | – |

#### UMB in S4+

| Id | Title | State | Branch | PR |
|---|---|---|---|---|
| UMB-PHOTO-12 | Opt-in semantic search and face grouping on the box | todo | – | – |
| UMB-CLIENT-15 | macOS File Provider and Windows Cloud Files instead of SMB | todo | – | – |
| UMB-MACH-6 | Windows guests: TPM, secure boot, own answer-file generator, virtio… | todo | – | – |
| UMB-MACH-7 | Machine networking: NAT with forwards, NetworkPolicy, wired LAN bridge | todo | – | – |
| UMB-MACH-8 | USB passthrough (applied on restart) | todo | – | – |
| UMB-MACH-9 | GPU passthrough (VFIO) on the Pro box | todo | – | – |
| UMB-MACH-10 | Machine backups with guest freeze and a restore that boots | todo | – | – |
| UMB-MACH-11 | MCP machine tools and the agent control lease | todo | – | – |
| UMB-MACH-12 | Machine quotas and sharing for the household | todo | – | – |
| UMB-MACH-14 | Machine desktop extras: clipboard, sound, virgl, touch console | todo | – | – |
| UMB-MACH-15 | CLI `onemind machines` | todo | – | – |
| UMB-MACH-16 | Android template (Linux guest + Waydroid, own provisioning) | todo | – | – |

## How to update this page

- Claiming an epic: open a draft PR titled with the epic id; you may set the row to `in-progress` with the branch name in that PR.
- When the PR opens for review: `in-review` and the PR link.
- When it merges: `done`. The same PR adds a CHANGELOG entry.
- Re-check against reality with `gh pr list -R onemindos/ONEMINDOS --state all` and `git log --first-parent main`.
