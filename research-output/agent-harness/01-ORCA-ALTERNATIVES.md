# Orca vs the open-source alternatives (checked 2026-12-08)

Build step: agent-harness choice (follows `00-AGENT-HARNESS-OPTIONS.md`). Decision stays with Zeus. All facts below come from GitHub's API and the repos' own files, read today. "UNVERIFIED" means no primary source confirmed it.

## The answer in 5 lines

1. **Yes, Orca is the right route today.** No other open-source tool I found covers all eight needs as well (worktrees, lead-steers-workers CLI, several accounts per CLI, phone app, PR flow, bots/automations, MCP/skills, daily releases).
2. **One correction:** Orca is MIT, but the MIT copyright line names **Lovecast Inc.**, not Stably AI. The hosted extras (bot connectors for Slack/Linear/GitHub, push-notification service, relay hosting) run on the company's servers and are **not** fully in the open repo.
3. **Closest rival: Paradev (formerly Superset)**, MIT, same shape, has a phone app. But it has a **CLA** and paid plans. It is the best fallback.
4. **Not rivals:** Vibe Kanban is sunsetting (hosted parts), Conductor is winding down (and is closed), Terragon is dead, Omnara's old repo is unmaintained, Claude Squad is AGPL and terminal-only.
5. **Switching cost is low** because agents work in ordinary git worktrees and use the Claude/Codex logins already on the Mac. Pair Orca with nothing required; Happy (MIT) is the optional phone-side insurance.

## Comparison table

Legend: Y = confirmed in a primary source, N = confirmed absent, ? = UNVERIFIED.

| Tool | Licence | Local-first | Official Claude Code + Codex, own login | Lead steers workers | Multi-account | Phone | GitHub PR flow | Automations / MCP / skills | Maintenance (2026-12-08) | Verdict vs Orca |
|---|---|---|---|---|---|---|---|---|---|---|
| **Orca** | MIT (Lovecast Inc.) | Y | Y (uses `~/.claude`, `~/.codex`) | Y (CLI orchestration) | Y (isolated homes) | Y (iOS, Android, in repo) | Y | Y (automations, bots, MCP) | v1.4.299, 8 Dec | Baseline |
| **Paradev** (was Superset, `superset-sh/superset`) | MIT, plus CLA.md | Y (cloud paid) | Y ("plans you already have") | Y (CLI, MCP, SDK drive agents) | ? | Y (iOS, Android, web) | Y | Y (paid plans add automations) | desktop v2.0.16, 8 Dec; 17.3k stars | Best fallback; CLA and paid tiers are the catch |
| **Emdash** (`generalaction/emdash`) | Apache-2.0 | Y (SSH too) | Y (detects installed CLIs) | ? | ? | ? (not in README) | Y | ? | v1.2.17, 8 Dec; 6.4k stars | Good desktop fallback; no phone confirmed |
| **Nimbalyst** (was Crystal) | MIT | Y | Y | ? | ? | Y (iOS companion) | Y (git built in) | Y (MCP, extensions) | v0.85.2, 7 Dec; sync server is separate, not in repo | Strong; heavier on docs/editing, weaker on agent-led orchestration |
| **Happy** (`slopus/happy`) | MIT | Y (E2E encrypted relay, self-hostable server in repo) | Y (reuses subscriptions) | Y (subagents) | ? | Y (core purpose) | ? | ? | desktop v2026.12.2, 9 Dec | Best phone client; not a worktree manager |
| **Claude Squad** | AGPL-3.0 | Y | Y (runs the CLIs in tmux) | N | N | N | Y (needs `gh`) | N | v1.0.20, Aug 2026; last push 13 Nov | Alive but slow; terminal only |
| **ccmanager** | MIT | Y | Y | N | N | N | ? | N | v4.4.11, Oct 2026 | Small terminal tool; fine as tmux-style backup |
| **Vibe Kanban** | Apache-2.0 | Y (local only after shutdown) | Y | ? | ? | ? | Y | ? | Announced "sunsetting" 10 Apr 2026; hosted data deleted; "open source, community maintained"; releases still came 29 Nov and 5 Dec | Avoid as a base. I found no named community fork (search returned none) |
| **Multica** | Apache-2.0 **plus extra conditions** (no hosted-service use without licence; `ee/` folders separate) | Y (self-host) | Y | Y (board assigns agents) | ? | ? | ? | Y | v0.14.2, 8 Dec; 59.6k stars | Team board, not a local harness; licence is not plain open source |
| **Paperclip** | MIT | Y | Y (any agent) | Y (org-chart style) | ? | Y (claims phone) | ? | Y | v2026.1207.0 | Business-goal manager, not worktree/PR focused |
| **OpenHands** | MIT | Y (Docker/local) | N (own agent; not the official CLIs, UNVERIFIED for logins) | ? | N | N | Y | Y | v1.51.0, 8 Dec | Different product: its own agent |
| **Gas Town + Beads** (`gastownhall/*`) | MIT | Y | Y (Claude Code, Copilot, Codex...) | Y (the "Mayor" plus worker "polecats", git worktrees) | ? | ? | ? | Y | Gas Town v1.2.1 Jun 2026, last push 14 Nov; Beads v1.3.4, pushed 8 Dec | Powerful but cli-only, steep; Beads is a useful add-on |
| **Sculptor** (Imbue) | MIT | Y (Mac, Linux) | Claude Code and Imbue's Pi; Codex ? | ? | ? | ? | Y (merge to main) | Y (skills) | v0.50.0, 16 Nov; "research preview", few outside contributions | Not a match yet |
| **Terragon** | Apache-2.0 | N (cloud) | Y | Y | ? | Y | Y | ? | **Shut down; snapshot of 16 Jan 2026** | Dead |
| **Omnara** | Apache-2.0 | Y | Y | N | ? | Y | ? | ? | Old CLI repo says "no longer maintained"; new platform pushed 9 Dec (state of its code UNVERIFIED) | Phone idea only |
| **opencode** (`anomalyco/opencode`) | MIT | Y | N (it is its own agent) | Y (subagents) | N | ? | ? | Y | v2.4.6, 8 Dec; 232k stars | A different agent, not a harness for Claude/Codex |
| **Zed + ACP** | Zed repo: mixed (NOASSERTION) | Y | Y (Claude Agent, Codex via ACP) | N | N | N | N | Y | v1.31.0, 2 Dec | Editor, not a fleet manager |
| **Conductor** | Not stated on site; no public repo found (UNVERIFIED) | Mac app | ? | ? | ? | ? | ? | ? | Orca's own migration doc says Conductor Cloud ended 20 Nov 2026, desktop "supported until early 2027" | Closed and winding down |
| **Cursor cloud agents** | Closed | N (cloud VMs) | N (Cursor's models, billed at API rates) | ? | N | ? | Y (branch and PR) | Y | Active | Contrast only |
| **GitHub Copilot coding agent / Agent HQ** | Closed | N (cloud) | Claude and Codex agents run inside GitHub (preview Feb 2026; Pro+ and Enterprise) | Y (assign issue to several agents) | N | Y (GitHub mobile, UNVERIFIED) | Y (draft PRs) | Y | Active | Good PR flow, not your logins, not local |
| **Devin** | Closed | N | N | ? | N | ? | Y | ? | Active | Contrast only |
| **claude-code-router** | MIT | Y | **Not allowed** | n/a | n/a | n/a | n/a | n/a | 38.5k stars | Its purpose is to route agent traffic to other models and providers. That puts a middle layer between the CLI and its own login. It breaks requirement 2 |

## Orca facts

| Item | Fact | Source |
|---|---|---|
| Licence | MIT. LICENSE text: "Copyright (c) 2026 Lovecast Inc." then standard MIT grant. `cloud/README.md` says the cloud source "is covered by the repository's root MIT license" | S1, S2 |
| Latest release | v1.4.299, published 2026-12-08 10:23 UTC | S3 |
| Cadence | 100 releases in the last 11 weeks (since 23 Sep), on 65 distinct days. Near daily | S3 |
| Size | 166k stars, 10.7k forks, about 1,000 contributors; repo created 17 Mar 2026. The star count is unusually high for a 9-month-old repo; I could not verify how it was reached | S1 |
| Owner | GitHub org `stablyai` (Stably, stably.ai); top committer nwparker (9.5k commits) | S1, S4 |
| CLA | None found: no CLA file at repo root, CONTRIBUTING.md has no CLA or DCO text. (Paradev, by contrast, ships `CLA.md`.) | S5, S6 |
| Open core? | No paid feature is listed in the repo. But **not in the open repo**: the hosted Slack/Linear/GitHub connector service ("run by Orca and is not in this repository"), push-gateway deployment (private `stablyai/orca-cloud`), cloud sandboxes. Only their wire contracts are public | S7 |
| Mobile | Mobile app source is in the repo (`mobile/`, React Native). Pairing by Relay needs a sign-in; LAN or Tailscale address pairing is documented without it. Self-hosting the relay is UNVERIFIED | S7, S8 |
| Bots from Slack/GitHub/Linear | Need an Orca sign-in; chat, schedules need none | S9 |
| Price | I found no pricing page (orca.dev/pricing returned 404). Paid tiers: UNVERIFIED | S10 |
| Telemetry | Opt-out, on by default in packaged builds: random install IDs, to PostHog US. Off with `DO_NOT_TRACK=1` or `ORCA_TELEMETRY_DISABLED=1`. Claude usage polling calls Anthropic with your existing login token (switchable off) | S11, S12 |
| Accounts | Each added Claude or Codex account gets an isolated home and its own sign-in. "System default" uses the normal `~/.claude` or `~/.codex` login | S12, S13 |
| Forks | Biggest: `saltyfireball/orca` (343 stars, active), `OpenKodo/openkodo` (13, "Fork of Orca (MIT)"). No serious independent fork. Nothing else I found is built on Orca | S14 |

## Fallback plan (the "swappable" requirement)

| Scenario | What to do | Cost |
|---|---|---|
| Orca keeps MIT but company stops | Fork at the last good tag. MIT allows it. Mobile and relay source are in the repo | Needs one engineer to own a fork |
| Orca changes licence | Already released versions stay MIT. Pin the last MIT tag | Same as above |
| Orca hosted parts vanish (connectors, push) | Local desktop, CLI, worktrees, LAN/Tailscale phone pairing keep working | Lose Slack/Linear bots and store push alerts |
| Move to another harness | **Paradev** first (MIT, phone, CLI/MCP orchestration), **Emdash** second (Apache-2.0, desktop) | About 1 to 3 days: re-add repos, re-login accounts, rewrite `orca.yaml` scripts and automations |

What carries over for free: git worktrees and branches (Orca says it opens Conductor's worktrees "in place", and the same git logic applies in reverse), repo-held skills and MCP config, the official CLI logins on the Mac. What does not: Orca bot memory files, automation schedules, saved accounts, mobile pairing.

Rule for OneMind: keep skills, prompts and task lists in the repo (not only in Orca), and never depend on Orca-only hosted features for core flow.

## Zed vs Orca

Zed is a code editor with an AI panel. Orca is a manager for many agents. They overlap a little.

| Question | Answer | Source |
|---|---|---|
| Licence | The editor is GPL-3.0 (`LICENSE-GPL`); some client crates, such as `cloud_api_client`, are Apache-2.0. GitHub shows "NOASSERTION" because the repo mixes licences. The collaboration server crate (`crates/collab`) is in the repo with a GPL-3.0 text. The zed.dev website and sign-in are "a separate repo" and Zed's hosted AI service is not shown as open (UNVERIFIED) | Z1, Z2 |
| Price | Personal: $0, "unlimited use with your API keys or external agents like Claude Agent, Codex CLI". Pro: $10/month (14-day trial), unlimited edit predictions plus $5 of hosted tokens, then API price plus 10%. Business: $30 per seat | Z3 |
| Must you pay to run Claude Code and Codex in Zed? | **No.** Zed docs: "Zed does not charge for External Agents." Claude "owns its own authentication and billing"; Codex "owns its auth" (ChatGPT login or keys). Payment is only for Zed's own hosted models and predictions | Z4 |
| The payment prompt you saw | Most likely the Pro trial or upgrade offer for Zed's hosted AI (UNVERIFIED: the docs do not describe the prompt). Since the free plan covers external agents, it can be skipped | Z3, Z4 |
| Agents inside Zed | Claude, Codex, OpenCode, Copilot, Cursor, Pi, Gemini CLI, Poolside, plus custom agents over ACP (`agent_servers`). Hermes (`hermes acp`): not in Zed's page, UNVERIFIED | Z4 |
| Limits vs the raw CLI | Zed's agent profiles and Skills do not apply to external agents. MCP servers "may be forwarded over ACP". For a raw CLI, Zed suggests a Terminal Thread | Z4 |
| Parallel and worktrees | Yes, you can run many threads at once and start one in "a new Git worktree". The docs do not say a lead agent can start or steer other threads. That is a user action | Z5 |
| Extensions | Guides for languages, themes, icon themes, snippets, debuggers and MCP servers. Agent servers, slash commands and skills are not listed on that page (UNVERIFIED) | Z6 |
| Platforms | macOS 12+ (Apple Silicon .dmg), Windows (.exe), Linux by install script (glibc 2.31+ on x86_64; tested mostly on Ubuntu). Arch, Fedora, Nix, Flathub via community packages. **Not in Debian 13**: the Debian package named `zed` is an OCaml library, not this editor. Wayland and X11 both appear in the docs but with no formal support statement | Z7, Z8, Z9 |
| SSH remote | Yes. The UI runs locally, the project runs on the remote host over SSH | Z10 |
| Mobile | **None.** The download page lists no phone platform, and the remote docs mention no mobile or web client | Z7, Z10 |
| Telemetry and sign-in | Crash reports and usage metrics (file extensions, features used), switchable off with `"telemetry": {"diagnostics": false, "metrics": false}`. Server-side billing data cannot be turned off when you use hosted services. The docs do not say sign-in is required for the editor | Z11 |

**Orca on the same questions:** Orca's README badge lists macOS, Windows and Linux (S1). Its mobile app is React Native, source in the repo's `mobile/` folder under the root MIT licence, with iOS (App Store) and Android (Google Play and APK) builds, marked beta (S7, S8).

| Need | Orca | Zed |
|---|---|---|
| Lead agent steers workers | Yes (CLI) | No (not documented) |
| Several accounts per CLI | Yes | No (one login per agent) |
| Phone | Yes | No |
| GitHub PR flow | Yes | Partial (git panel, UNVERIFIED) |
| Bots and automations | Yes | No |
| MCP and skills | Yes | MCP yes; skills no for external agents |
| Open licence | MIT | GPL-3.0 (copyleft) |
| Linux | Yes | Yes (no Debian package) |
| Cost | Free as far as found | Free with external agents |

**Verdict:** Zed is a companion at best, not a replacement for Orca. It is a good editor to read and edit code beside the agents, and it needs no payment for that use. It misses the lead-steers-workers, multi-account and phone needs. Shipping it on OneMind OS (Debian 13) is possible through the install script or a build from source, since GPL allows redistribution, but it has no Debian package, so we would have to maintain our own build (UNVERIFIED effort).

## Open questions

1. Who is Lovecast Inc. relative to Stably AI? Ask Orca, or check the company filing. This matters for who could change terms.
2. Is the Orca Relay self-hostable, and is anything paid? Unconfirmed.
3. Do Paradev or Emdash support several accounts per CLI? Not shown in their READMEs.
4. Anthropic and OpenAI terms for running several subscription accounts side by side: not checked here. Read them before relying on requirement 4.
5. Orca's 166k-star count looks too high for its age. Not a risk by itself, but do not use it as proof of quality.
6. Does Happy coexist with Orca on the same machine? Untested.

## Sources

- Z1 https://github.com/zed-industries/zed (LICENSE-GPL, LICENSE-APACHE, crates/collab, crates/cloud_api_client)
- Z2 https://github.com/zed-industries/zed/blob/main/crates/collab/README.md
- Z3 https://zed.dev/pricing
- Z4 https://zed.dev/docs/ai/external-agents
- Z5 https://zed.dev/docs/ai/parallel-agents
- Z6 https://zed.dev/docs/extensions
- Z7 https://zed.dev/download
- Z8 https://zed.dev/docs/linux
- Z9 https://tracker.debian.org/pkg/zed and https://sources.debian.org/api/src/zed/
- Z10 https://zed.dev/docs/remote-development
- Z11 https://zed.dev/docs/telemetry

- S1 https://github.com/stablyai/orca (API: license, stars, forks, contributors)
- S2 https://github.com/stablyai/orca/blob/main/LICENSE and https://github.com/stablyai/orca/blob/main/cloud/README.md
- S3 https://github.com/stablyai/orca/releases
- S4 https://github.com/stablyai (org, Stably, stably.ai)
- S5 https://github.com/stablyai/orca/blob/main/.github/CONTRIBUTING.md
- S6 https://github.com/superset-sh/superset/blob/main/CLA.md (Paradev CLA) and its README
- S7 https://github.com/stablyai/orca/tree/main/cloud
- S8 https://github.com/stablyai/orca/blob/main/docs/site/content/docs/mobile.mdx
- S9 https://github.com/stablyai/orca/blob/main/docs/site/content/docs/bots/index.mdx
- S10 https://orca.dev/pricing (404 on 2026-12-08)
- S11 https://github.com/stablyai/orca/blob/main/docs/site/content/docs/telemetry.mdx
- S12 https://github.com/stablyai/orca/blob/main/docs/site/content/docs/agents/usage-tracking.mdx
- S13 https://github.com/stablyai/orca/blob/main/docs/site/content/docs/agents/codex-hot-swap.mdx and claude-code.mdx
- S14 https://github.com/stablyai/orca/forks; https://github.com/saltyfireball/orca; https://github.com/OpenKodo/openkodo
- Orca migration doc (Conductor timeline): https://github.com/stablyai/orca/blob/main/docs/site/content/docs/migrate-from-conductor.mdx
- Vibe Kanban: https://github.com/BloopAI/vibe-kanban ; https://www.vibekanban.com/blog/shutdown
- Multica: https://github.com/multica-ai/multica/blob/main/LICENSE
- Claude Squad: https://github.com/smtg-ai/claude-squad
- Nimbalyst / Crystal: https://github.com/nimbalyst/nimbalyst ; https://github.com/stravu/crystal
- Happy: https://github.com/slopus/happy ; https://github.com/slopus/happy-desktop
- Paperclip: https://github.com/paperclipai/paperclip
- Gas Town / Beads: https://github.com/gastownhall/gastown ; https://github.com/gastownhall/beads
- OpenHands: https://github.com/OpenHands/OpenHands
- Sculptor: https://github.com/imbue-ai/sculptor
- Terragon: https://github.com/terragon-labs/terragon-oss
- Omnara: https://github.com/omnara-ai/omnara
- opencode: https://github.com/anomalyco/opencode
- Emdash: https://github.com/generalaction/emdash
- ccmanager: https://github.com/kbwo/ccmanager
- claude-code-router: https://github.com/musistudio/claude-code-router
- Zed ACP: https://zed.dev/docs/ai/external-agents
- Conductor: https://www.conductor.build
- GitHub Agent HQ: https://github.blog/changelog/2026-02-04-claude-and-codex-are-now-available-in-public-preview-on-github/
- Cursor pricing: https://cursor.com/docs/account/pricing.md
