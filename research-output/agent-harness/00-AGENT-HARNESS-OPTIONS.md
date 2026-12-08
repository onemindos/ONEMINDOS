<!-- SPDX-License-Identifier: Apache-2.0 -->
# Agent harness options for one Mac (2026-12-08)

**Correction 2026-12-08:** the first version of this note wrongly said Hermes has no confirmed subscription login and drives Claude Code through a skill. Re-read from Hermes's own docs (hermesagent.com/docs): Hermes does log in to Anthropic and ChatGPT itself. Hermes statements in sections 1, 2, 3, 4 and 5 are fixed below.

Research for the founder. Ties to: Landing standard ("Opus/Claude reviews every merge"), Sovereign ownership rule, Managed Agents on credits. Facts checked 2026-12-08 from the sources in section 7. "UNVERIFIED" means I could not confirm it from a primary source.

## 1. The answer in 5 lines
1. Keep **Orca (MIT)** as the runner. It runs the real `claude` and `codex` programs with the logins already on the Mac, and its CLI lets a lead agent start and steer workers.
2. Make the **Claude Fable session the lead**, working through the Orca CLI (plus Claude Code subagents for small jobs). Do not use agent teams as the base: they are experimental, one team per session, Claude-only.
3. **Hermes** is a good life-plane assistant (phone chat, many providers, key pools) but not a lead for Claude Code and Codex. Use it with API keys or its own logins, never with Claude Code's borrowed login.
3b. Keep the **record on GitHub** (issues, PRs, Projects board). Pilot **Multica** (self-hosted) as the readable board; it is source-available, not fully open.
4. Split two planes: a **build plane** (OS repo, subscriptions, Claude review gate) and a **life and business plane** (Zoho, social; API keys; every outward action needs a human yes).
5. The account rule that matters: run the **official unmodified CLIs** signed in on the Mac. Never let a tool copy a Claude login and call the API with it.

## 2. Comparison table

| Candidate | Licence | Self-hosted | Claude Code + subscription | Codex + subscription | Claude lead can steer others | Board + phone | GitHub PR link | Maturity | Risks |
|---|---|---|---|---|---|---|---|---|---|
| **Orca** (stablyai) | MIT | Desktop app on the Mac | Yes, runs the CLI; "bots run on your own subscription"; account switch | Yes | **Yes**: Orca CLI makes worktrees, starts workers, reads and sends to terminals | No kanban; **phone companion app** (iOS, Android) pairs to desktop, notifies and replies | Drafts PRs, sends failing checks and review comments to agents | Very active (166k stars claimed, ships daily) | Not a board; how it stores logins UNVERIFIED |
| **Multica** | Apache 2.0 plus extra terms (source-available; no hosting for third parties; keep branding) | Yes (Docker or Helm) | Yes, via a daemon that spawns the CLIs you installed and signed in | Yes | Yes: agents use the Multica CLI and a skill; squad leader routes work | **Board**; iOS app builds from source only; desktop apps | Yes (GitHub, GitLab, Gitea) | Fast (59k stars, releases most weekdays) | Custom licence; one anonymous daily usage ping (off with DO_NOT_TRACK=1) |
| **Hermes Agent** (Nous) | MIT | Yes | Anthropic by OAuth (`hermes model`), API key or setup token. Prefers Claude Code's own stored login; docs: "It only works if you're on a Claude Max plan and have purchased extra usage credits" (Pro cannot). A "Claude Subscription DirectSDK" plugin that runs Claude Code: reported to me, not found by me (UNVERIFIED) | ChatGPT OAuth by device code; can import `~/.codex/auth.json`; "No Codex CLI installation is required"; plan eligibility "not currently documented" | Not as a lead. ACP makes Hermes an agent inside VS Code, Zed, JetBrains, Buzz; it does not drive Claude Code. `delegate_task` sub-agents are Hermes agents that inherit its key pool | No board; **phone via Telegram/Signal/WhatsApp gateway** | No native PR board (UNVERIFIED) | Huge, young (269k stars) | Borrowed CLI logins use single-use refresh tokens that can break each other; borrowing Claude Code's login is the account-risk path |
| **Vibe Kanban** | Apache 2.0 | Yes | Yes | Yes | Has an MCP server | Kanban; no phone | Opens PRs | Company shut down 10 Apr 2026; community-run | **Sunsetting. Do not build on it** |
| **Claude Squad** | AGPL-3.0 | Terminal app | Yes | Yes | No API | No board, no phone | Pushes branches | Small (8.9k stars) | AGPL; no remote view |
| **Conductor** | Not stated (closed, UNVERIFIED) | Mac app | Yes | Yes | No API found | No board or phone found | Not stated | v0.104 | Closed; swappability weak |
| **OpenHands** | MIT (core; enterprise parts UNVERIFIED) | Yes (Docker) | Claude Code via ACP; login handling UNVERIFIED | Same | Own agent loop | Web UI; phone UNVERIFIED | Yes (automations) | Large (95k stars) | Aimed at API keys; own harness |
| **Paperclip** | MIT | Yes, no account | Yes; "local Claude and Codex subscription sign-in" needs the CLI on the host | Yes | Yes: org chart, tasks, budgets | **Board with approvals; phone web UI only**, no native app | GitHub app | 120k stars, but several parts "in progress" | Built for "autonomous companies"; heavy; budget stop can lag |
| **Claude Code agent teams / subagents** | Closed, part of Claude Code | On the Mac | Yes (native) | No (Claude only) | Yes, but only Claude teammates | Terminal only; Remote Control to phone | Via `gh` | Teams are **experimental**, off by default, one team per session | Cannot lead Codex; no board |
| **tmux + git worktrees + scripts** | Open | Yes | Yes | Yes | Yes (a lead can run `tmux send-keys`) | None unless you build it | Via `gh` | Boring, stable | You write the glue |
| **Linear agents** | Closed SaaS | No | Agents are apps that Linear delegates issues to; not your CLI logins | Same | Delegation field, agent sessions API | Good board and phone app | Yes | Mature | Outside account and data; fails the sovereignty rule |

## 3. The account and usage question, plainly

**Two ways to pay.** A *subscription* (Claude Pro/Max, ChatGPT) is a flat fee for one person using the official apps. An *API key* is pay per use and is allowed anywhere.

**Claude (strict).** Anthropic's own page says:
- "OAuth authentication is intended exclusively for purchasers of Claude Free, Pro, Max, Ultra, Team, and Enterprise subscription plans and is designed to support ordinary use of Claude Code and other native Anthropic applications."
- "Developers building products or services that interact with Claude's capabilities, including those using the Agent SDK, should use API key authentication… Anthropic does not permit third-party developers to… route requests through Free, Pro, Max, or Ultra plan credentials on behalf of their users."
- "Advertised usage limits for Pro, Max, and Ultra plans assume ordinary, individual usage of Claude Code and the Agent SDK."
- "Anthropic reserves the right to take measures to enforce these restrictions and may do so without prior notice."
- The same page still allows "an end user [to] sign in to the unmodified Claude Code binary with their own Claude subscription, including where a platform hosts Claude Code."

Press reports (The Register, Feb 2026) say Anthropic has banned accounts that spoofed the Claude Code harness, and that from 4 April 2026 third-party tools stopped drawing from subscription limits. I could not read Anthropic's own announcement of that (UNVERIFIED).

**Hermes paths against that policy (Hermes docs, not Anthropic's).**

| Hermes path | Verdict |
|---|---|
| `ANTHROPIC_API_KEY` | Safe. This is the path Anthropic names for tools. |
| Official `claude` CLI run by a plugin ("Claude Subscription DirectSDK", UNVERIFIED by me) | Looks safe if it runs the unmodified Claude Code binary. Confirm what it does before use. |
| Anthropic OAuth that reuses Claude Code's stored login | **Account risk.** Anthropic bars routing requests "through Free, Pro, Max, or Ultra plan credentials" by third-party tools. Hermes itself limits it to Max with extra usage credits and says Pro cannot use it. Whether Anthropic treats that as allowed is UNVERIFIED. |
| Borrowed Codex CLI or Claude Code login | Hermes warns "Both use single-use, rotating refresh tokens", so Hermes and the CLI can log each other out. Fix: give Hermes its own login and set `auth.adopt_external_logins: false`. |
| ChatGPT OAuth (own device-code login) | Technically supported; plan eligibility "not currently documented". OpenAI policy: UNVERIFIED (see below). |
| Credential pools | Rotate several keys or logins of one provider. Two logins of the same OpenAI account "add no quota"; different accounts rotate independently. Rotation resets the prompt cache, so long chats cost more. Rotating across several subscription accounts to dodge limits is a ban risk with Claude: do not. |

**ChatGPT / Codex (looser).** OpenAI's docs: "Sign in with ChatGPT for subscription access", but "API keys are still the recommended default for automation" and "Treat ~/.codex/auth.json like a password." Press reports say OpenAI welcomes subscriptions in third-party tools; I found no primary OpenAI policy page for that (UNVERIFIED).

| Setup | Verdict |
|---|---|
| You start `claude` yourself (or Orca, tmux, Multica starts it) on your Mac, signed in as you | Same as typing it yourself. Lowest risk. This is the plan. |
| A tool reads your Claude login and calls the API itself | Not allowed. Account action possible. |
| Many agents all day on one plan | Not forbidden, but limits assume "ordinary, individual usage". Expect throttling; use the second plan or API keys for bulk. |
| Sharing one login across people or machines you do not own | Avoid. Each person signs in alone. |
| Unattended, scheduled, business jobs | Use API keys (Console credits). It is the documented path for both vendors. |

Risk I cannot remove: Anthropic decides what "ordinary" means. Keep the heavy bulk on API credits.

## 4. Recommended structure

```
FOUNDER VIEW      Phone: Orca companion app (steer, approve), GitHub Projects board
                  (read), Telegram only for the life plane. Desktop: Orca window.
                      |
LEAD ORCHESTRATOR Claude Fable session (build plane). Starts, steers, collects via
                  the Orca CLI. One lead per plane. Never merges its own work.
                      |
AGENT RUNNERS     Orca terminals/worktrees running: Claude Code (plan A, plan B),
                  Codex (several ChatGPT accounts), all signed in on the Mac.
                  Bulk or unattended: API keys.
                      |
RECORD            GitHub: issues, PRs, change fragments, review comments.
                  Optional: Multica self-hosted board mirroring issues.
                      |
BUSINESS TOOLS    Zoho MCP (CRM, Mail, Projects) behind human approval;
                  Zoho Social via REST API (MCP not found).
```

**Split the planes? Yes.**

| | Build plane | Life and business plane |
|---|---|---|
| Work | OS repo, PRs, tests | Zoho, social, skills |
| Accounts | Subscriptions on the Mac | API keys with a budget |
| Rule | Claude model reviews every merge; no merge by builders | Nothing is sent, posted or deleted without a founder yes |
| Why split | Different secrets, different blast radius, different review gate | A mistake here reaches customers, not a branch |

Review gate: a Claude reviewer (Opus or Fable) runs on every PR, enforced by a required GitHub check, not by the harness.

Zoho facts: Zoho publishes official MCP servers for CRM, Mail and Projects, grouped in the Zoho MCP console. I found **no official Zoho Social MCP**; Zoho Social has a REST post endpoint (`social/v2/post`) but I could not confirm scheduling or draft support (UNVERIFIED). GitHub: use `gh` and the GitHub MCP. Phones: Orca companion app; Hermes gateway for chat apps.

## 5. Migration path in 3 steps
1. **Pilot Orca as lead plus runners (1 week).** Fable lead starts 3 workers (two Claude, one Codex) on real issues via the Orca CLI. Prove: lead collects results, Claude reviews each PR, phone app steers. Measure plan limits hit per day.
2. **Add the board (week 2).** Try Multica self-hosted against the same repo, with GitHub Projects as the fallback. Keep it only if the founder reads it faster than GitHub. Check the licence note and turn off the usage ping.
3. **Open the life plane (week 3+).** Separate Orca workspace, API keys with a spending cap, Zoho MCP in read-only mode first, then drafts that need approval. Test Hermes only here, with API keys or its own ChatGPT login, not Claude Code's borrowed login. Set `auth.adopt_external_logins: false` so it never touches the Mac's CLI logins.

## 6. Open questions for the founder
1. Is heavy parallel use on two Claude plans acceptable if limits throttle it, or do you want API credits for the bulk?
2. Should the board be a hard requirement beyond GitHub Projects? Multica is source-available, not open source; does that pass the sovereignty rule?
3. Which Zoho actions may an agent do without a yes (read only, draft, send)?
4. Do you accept a closed tool (Conductor) if it is better, or open licence only?
5. Is a Fable lead allowed to start Codex workers, or should Codex stay a separate reviewer?
6. Who answers Anthropic if a plan is flagged? Consider asking Anthropic sales about multi-agent use on subscriptions.

## 7. Sources
- Orca: https://github.com/stablyai/orca
- Multica: https://github.com/multica-ai/multica and licence https://github.com/multica-ai/multica/blob/main/LICENSE
- Hermes docs (primary): https://hermesagent.com/docs/integrations/providers , /docs/user-guide/security , /docs/user-guide/features/credential-pools , /docs/user-guide/features/acp , /docs/user-guide/features/provider-routing (OpenRouter only) , /docs/user-guide/features/delegation
- Hermes Agent: https://github.com/NousResearch/hermes-agent ; skill note via https://hermes-agent.nousresearch.com/docs/user-guide/skills/bundled/autonomous-ai-agents/autonomous-ai-agents-hermes-agent and https://tessl.io/registry/skills/github/NousResearch/hermes-agent/claude-code
- Vibe Kanban: https://github.com/BloopAI/vibe-kanban , https://vibekanban.com/shutdown
- Claude Squad: https://github.com/smtg-ai/claude-squad
- OpenHands: https://github.com/OpenHands/OpenHands
- Paperclip: https://github.com/paperclipai/paperclip
- Conductor: https://www.conductor.build
- Claude Code agent teams: https://code.claude.com/docs/en/agent-teams
- Claude Code legal and compliance (auth policy): https://code.claude.com/docs/en/legal-and-compliance ; Consumer terms https://www.anthropic.com/legal/consumer-terms
- Press on enforcement: https://www.theregister.com/2026/02/20/anthropic_clarifies_ban_third_party_claude_access , https://venturebeat.com/technology/anthropic-cuts-off-the-ability-to-use-claude-subscriptions-with-openclaw-and
- Codex auth: https://learn.chatgpt.com/docs/auth (was developers.openai.com/codex/auth); press: https://thenewstack.io/sign-in-with-chatgpt/ (body not readable)
- Linear agents: https://linear.app/docs/agents-in-linear , https://linear.app/developers/agents
- Zoho MCP: https://www.zoho.com/mcp/services/zoho-services.html , https://www.zoho.com/crm/developer/docs/mcp/overview.html , https://www.zoho.com/mail/help/mcp/multiple-services-single-server.html , https://help.zoho.com/portal/en/kb/projects/settings-in-zoho-projects/portal-configuration/articles/zoho-projects-mcp
- tmux and worktrees: https://code.claude.com/docs/en/worktrees
