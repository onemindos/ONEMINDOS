# Cross-cut: AI strategy across all competitor groups

**Read and written 2026-12-07.** Built from the 14 fact-checked group files in `research-output/competitors-2026-12/groups/` (cited below as the file name, which holds the primary URL and its read date), plus two pages re-read today. Our own state is from `docs/leap/STATUS.md` (generated 2026-11-21, so older than today's code; I also looked at `core/onemind_core/` directly) and `docs/DECISIONS.md` (D-027, D-028). Locked decisions are not reopened. UNVERIFIED = I could not confirm it from a primary source.

Terms (once): **Local AI** = the model runs on your machine, no cloud. **MCP** = a standard door that lets an AI agent call a product's tools. **Agent that acts** = AI that changes things (installs, edits, controls devices), not only chat. **Prompt injection** = text the AI reads that tricks it into doing something. **NPU** = small AI chip in a laptop CPU.

---

## The answer first

1. **"AI-native" in 2026 means three different things, and only one of them is our thing.** (a) *Chat plus cloud* (Microsoft, Google, Amazon, Samsung, Apple's big model). (b) *Local model runners* (Ollama, Ubuntu inference snaps, Bluefin, Omarchy). (c) *Agents that drive the machine through MCP* (Home Assistant, umbrelOS, deepin, Olares, Red Hat, SUSE, Omarchy). Nobody ships all three with a safety model.
2. **The approval model is the open space.** Where agents can act, the common rule is "the owner decides which agent gets the tools", then the agent acts without asking per action. Home Assistant says it in its own release notes: the tools "change things, without asking first" (https://www.home-assistant.io/blog/2026/12/02/release-202612/, read 2026-12-07). umbrelOS says agents get "only the access you allow" and describes no approval step (https://github.com/getumbrel/umbrel, read 2026-12-07). Omarchy and deepin: no gate found (arch-and-omarchy.md, ubuntu-based-desktops.md). Our gateway queues every agent write as an approval, ties it to a signed person, and taints agents that read outside text. I found no rival with that combination; "none has it" is still UNVERIFIED because I did not audit all their code.
3. **Local models are now table stakes, not a differentiator.** Ollama (MIT, about 189k stars), LocalAI, LM Studio, Jan and Open WebUI are free on any PC (ai-native-boxes.md). Canonical ships inference snaps (one command installs a model tuned to your chip), Bluefin ships a model runner in the image, Omarchy 4.6 picks local models that fit your hardware (ubuntu-and-canonical.md, fedora-and-atomic.md, arch-and-omarchy.md).
4. **The biggest named competitors on AI are the ones whose AI is cloud.** Windows, Alexa+, Gemini, Bixby are cloud-first; Apple is on-device plus its own cloud (big-platforms.md). That is our privacy argument, but their models are far stronger than a home box can run.
5. **Model stores are split between "gallery" and "vendor catalog".** Nobody gives a non-technical owner one place to see every model on the box, its licence, where it runs (CPU/GPU/NPU) and which apps may use it. That is the Model Manager vision (#371/#240) and is open.
6. **Privacy claims are mostly marketing and unaudited.** Apple publishes server images for researchers (https://security.apple.com/blog/expanding-pcc, via big-platforms.md); everyone else says "stays on your device". Our edge is *owner-held keys, default-deny egress, audit chain*, which can be proven.
7. **Licences are a trap on the AI layer.** Open WebUI has a branding licence that is not open source; Olares is AGPL plus a non-commercial custom licence; umbrelOS is PolyForm Noncommercial; LM Studio's app is proprietary; model weights have their own licences (NVIDIA Open Model License for GR00T) (ai-native-boxes.md, home-server-os.md, robotics-and-drones.md). Our Apache-2.0 core (D-001) plus models as separate, labelled downloads is a clean story.
8. **Hardware got expensive in 2026** (memory shortage: DGX Spark 3,999 to 4,699 USD; Framework Desktop 128 GB about 3,449 USD) (ai-native-boxes.md). "AI on the machine you already own" is a stronger pitch than a year ago, but it means small models; honesty about what an old box can run is a feature.

---

## Comparison across camps

| Camp (who) | Local models | Assistant can act? | Permission model | Model store | GPU/NPU | Privacy claim | Licence of the AI layer |
|---|---|---|---|---|---|---|---|
| **Big platforms** (Windows Copilot+, Google, Amazon, Samsung) | Small on-device (NPU), big model in cloud | Chat mostly; "agentic OS" announced, not delivered at Microsoft (single source, UNVERIFIED) | Opt-in features, account-bound | None, vendor chooses (Samsung lets you pick Gemini/Bixby/Perplexity) | NPU floor 40+ TOPS for Copilot+ | Recall redone as opt-in, encrypted, biometric | Proprietary, closed models |
| **Apple** | On-device model offered free to apps; Private Cloud Compute for big model | Siri rebuild delayed, Gemini-derived model on PCC announced 2026-06 | OS-level app permissions | None | Apple Silicon only | Strongest consumer reputation, published PCC images | Proprietary (MLX open, licence UNVERIFIED) |
| **Ubuntu / Canonical** | Yes: inference snaps, Lemonade, CUDA/ROCm in archive | Announced only: opt-in agentic tools, preview maybe 26.10 (UNVERIFIED) | Features are removable snaps; "no global kill switch" per press | Snap Store as the model channel | Intel CPU/GPU/NPU, Ampere, NVIDIA | Local-first stance, no detail | Open snaps; model licences vary |
| **Ubuntu-based and Debian desktops** | None, except deepin | deepin: UOS AI, "Claw Mode" computer control, MCP entry point; no approval step found | None found | deepin Skills Center | none stated | Not stated (UNVERIFIED) | deepin parts GPL-3.0; assistant licence UNVERIFIED |
| **Fedora / atomic** | Bluefin: Docker Model Runner in image, many AI CLIs optional | Dev tools only | User's own rights | Bring your own | NVIDIA/AMD acceleration | "Bring your own LLM" | Open |
| **Arch / Omarchy** | Yes: local models filtered to hardware, shared over Tailscale | Yes: agents install/fix/modify the OS, act as the user | None described | Agents panel with recommended models | DGX Spark ARM, cabled Sparks | Cloud agents need vendor accounts | MIT repo; model licences not stated |
| **Enterprise (Red Hat, SUSE)** | RHEL AI: vLLM, Granite open models | RHEL MCP server (read-oriented, local); SUSE MCP in tech preview, "Liz" assistant announced | Normal user rights; OAuth2 for MCP announced at SUSE | Red Hat AI catalog | ROCm, NVIDIA | Customer-held keys in sealed images | Granite open licence; platform subscription |
| **Home-server OS** (umbrelOS, Olares, ZimaOS, StartOS) | Olares: model console, GPU pooling, local image/video/speech; Umbrel: on-box Smart Search; Zima: photo search | Umbrel and Olares: MCP/agent skills let agents install apps and manage files | Owner grants access per agent; no per-action approval described | Olares model catalog | Olares GPU pooling | "Local" | umbrelOS PolyForm NC; Olares AGPL + custom NC licence |
| **Home Assistant** | Assist handles commands first without AI; local LLM optional | Yes: MCP tools that "change things, without asking first"; read-only mode available | Admin picks which assistant gets which tool set; recommends separate assistants | LiteLLM / Ollama integrations | Not an OS-level story | "Without any data leaving your home" (blog) | Apache-2.0 |
| **AI boxes and runners** (Ollama, DGX Spark, ClawBox, Tiiny, Framework) | Core product | OpenClaw/Hermes agents: yes, with malicious-skill incidents | None by default | Ollama library, LocalAI gallery | Unified memory, CUDA, ROCm | "No data leaves" | Ollama MIT; LocalAI MIT; Open WebUI custom |
| **NAS** (Synology, QNAP, UGREEN) | Synology AI Console supports local on-device LLMs; QNAP AI Service Center (beta) | QNAP "QuAgent" can check status, handle files, set schedules (public beta) | Not described | Vendor services | iGPU/NPU/discrete GPU; 36 to 96 TOPS marketing | Synology: data masking for cloud AI | Proprietary |
| **Off-grid, tactical, privacy, robotics, smart-home vendors** | Mostly none (Project NOMAD bundles a local AI; Kali blog guides) | Robotics: cloud MCP tools with no undo at one vendor; Foxglove local MCP | Vendor-specific | n/a | Jetson / Thor for models | n/a | Mixed |

Sources for the table: ai-native-boxes.md, big-platforms.md, ubuntu-and-canonical.md, ubuntu-based-desktops.md, fedora-and-atomic.md, arch-and-omarchy.md, enterprise-linux.md, home-server-os.md, smart-home-and-iot.md, nas-and-virtualization.md, offgrid-and-tactical.md, privacy-and-mobile.md, robotics-and-drones.md, edge-and-immutable.md; two rows re-checked today (umbrel README, Home Assistant 2026.12 notes, URLs above).

---

## Recurring patterns

| # | Pattern | Who shows it | Source |
|---|---|---|---|
| P1 | **MCP is the new front door.** Everyone adds a way for outside agents (Claude, Codex, Cursor, OpenClaw) to drive the product. | Home Assistant (2026.12), umbrelOS 2.0 (22 Sep), Red Hat (RHEL 10.3), SUSE (tech preview), deepin 25.3, Olares Agent Skills, Foxglove, Omarchy | home-server-os.md; enterprise-linux.md; ubuntu-based-desktops.md; HA notes read 2026-12-07 |
| P2 | **Access is granted per agent, then actions run free.** "Which agent gets which tools" is the whole model. | Home Assistant (two tool sets, read-only option), umbrelOS ("only the access you allow"), Start9 MCP (full admin, UNVERIFIED) | HA notes; umbrel README; home-server-os.md |
| P3 | **Local first, cloud optional**, usually through one OpenAI-style local endpoint. | Ollama, LocalAI, Jan, Olares model gateway, Home Assistant (LiteLLM), Canonical inference snaps (local API) | ai-native-boxes.md; ubuntu-and-canonical.md |
| P4 | **Model installed by one command, runtime picked for your chip.** | Canonical inference snaps, Ollama, LocalAI backends pulled on demand, Omarchy hardware-fit list | ubuntu-and-canonical.md; ai-native-boxes.md; arch-and-omarchy.md |
| P5 | **Cheap rules first, model only when needed.** Saves power and money on weak hardware. | Home Assistant Assist ("handles commands first") | ai-native-boxes.md (confirmed 2026-12-07) |
| P6 | **Memory and recall are the privacy fault line.** Always-on capture draws backlash; fix is opt-in, encrypted, biometric, deletable. | Windows Recall; Ring Familiar Faces; Alexa+ cloud-only complaints | big-platforms.md |
| P7 | **AI features ship as removable parts, not as the base.** | Canonical (snaps), Bluefin (optional installs), Fedora policy only (contributor rules) | ubuntu-and-canonical.md; fedora-and-atomic.md |
| P8 | **The agent layer is the new attack surface.** Malicious skills, update regressions, agents acting as the user. | OpenClaw skills incident, DGX update regressions, Omarchy security critics, Start9 admin MCP | ai-native-boxes.md; arch-and-omarchy.md |
| P9 | **Hardware vendors sell "AI" as TOPS and RAM.** | Copilot+ (40+ TOPS), QNAP 36 TOPS, UGREEN about 96 TOPS (UNVERIFIED, snippet), DGX Spark 128 GB | big-platforms.md; nas-and-virtualization.md; ai-native-boxes.md |
| P10 | **Non-AI distros are defecting over AI.** TUXEDO OS left Ubuntu for Debian Testing, citing Canonical's AI roadmap among reasons. A market exists for "no forced AI". | TUXEDO, critics of Canonical | ubuntu-based-desktops.md (Linuxiac 2026-07-07) |
| P11 | **Licence friction at the AI layer.** Custom licences, non-commercial terms, model weights separate. | Open WebUI, Olares, umbrelOS, LM Studio, NVIDIA GR00T weights | ai-native-boxes.md; home-server-os.md; robotics-and-drones.md |
| P12 | **Money follows the cloud tier.** Subscriptions for the best AI features. | Alexa+ 19.99 USD without Prime, Home Assistant Link, Microsoft 365 bundle, Apple PCC paid tier "later" | big-platforms.md; smart-home-and-iot.md |

---

## What it means for OneMind

What we have today (checked in `STATUS.md` and the code, 2026-12-07): owner-only approvals, ledger and audit chain (PR #9); agent principals, scan gate, `/mcp` (PR #24); Hermes packaged as an agent app whose approve call returns 403 (PR #25, acceptance not met: 4 of 9 seed apps failed their scan); a taint rule in `core/onemind_core/taint.py` (an agent that read outside text cannot act without a person); an `ai_policy.py` that decides which catalog data may reach an AI (deny by default; its own header says consent, local routing and official-provider MCP are **not implemented**); a `legacy/` package with provider and model-kit files; D-027 (approve in advance, bypass only low-risk digital actions, physical always human) and D-028. Not built per STATUS.md: AI-door rules A1 to A10 (FAB-5, todo), GPU enablement (CORE-DOGFOOD-5, todo), GPU passthrough (UMB-MACH-9, todo), passkey approval card (CORE-DASH-3, todo, with passkeys only partly merged). The local model router (#166) is referenced in code and DECISIONS but I did not find it merged. Treat each as "design plus partial code", not shipped.

### TAKE (copy the pattern as it is)

| Take | From | Our repo today | Next step |
|---|---|---|---|
| **One local OpenAI-style endpoint behind the gateway** so every Market app shares models. | Olares, LocalAI, Ollama (P3) | Router #166 referenced, not found merged | Ship the router as an Ollama (MIT) Market app plus a gateway `/v1` proxy; every call logged in the audit chain. Debian-native first: check Debian 13 packages for llama.cpp or Ollama before building (founder rule 2026-12-06). |
| **Cheap rules first, model second** | Home Assistant Assist (P5) | Automation engine exists (`automation/`) | Make the assistant try CLI/automation intents before any model call; measure on the Beelink (lowest-spec box). |
| **Read-only agent mode as a switch** | Home Assistant MCP read-only option (P2) | Agent tokens exist; approvals gate writes | Add a "look only" agent token class in `/mcp`; show it on the Approvals screen. |
| **Memory rules from Recall's fix: opt-in, encrypted, biometric unlock, deletable** | Windows (P6) | `ai_policy.py` deny-by-default; passkeys partial | Write these four rules into FAB-5 before any "assistant memory" ships. |
| **One-command model install** | Ollama, Canonical (P4) | `onemind` CLI exists | Add `onemind model add <name>` that checks `cpufit.py`-style fit (RAM, CPU level) and refuses with a plain sentence. |
| **Per-agent tool lists in one screen** | deepin 25.3 "one entry point", HA two tool sets (P1, P2) | `/mcp` has tools; dashboard has Approvals | One "What AI can use" screen: agent, tools, last used, revoke. |

### ADAPT (copy the idea, change it for our rules)

| Adapt | From | Change we make | Next step |
|---|---|---|---|
| **MCP door with per-agent access** | umbrelOS, HA, Red Hat | Add what they lack: every write becomes an approval card with a signed person; standing approvals scoped, expiring, revocable (D-027) | Make AI-door rules A1 to A10 (FAB-5) the public "AI Door Standard"; publish it as the safety checklist for any MCP product. |
| **Model Manager (any model: ML, vision, speech, own-trained)** | Olares model console, LocalAI gallery, Omarchy hardware-fit list, Samsung "pick your agent" | Show licence, size, where it runs (CPU/GPU/NPU), which apps may use it; models are separate labelled downloads | Unpark #371/#240 as a screen on top of the router; list model licence beside each entry. |
| **Pinned, scanned agent apps** | ClawBox pinning, OpenClaw incident (P8) | Hermes/OpenClaw as Market apps passing the scan gate, pinned per release | Fix the 4 of 9 seed-app scan failures first (STATUS.md), then add OpenClaw as the second agent app. |
| **Private cloud as an owner-chosen option** | Apple PCC, Synology data masking | Cloud models only through gateway egress rules, default-deny (D-series Tor/egress rules), owner's own key, redaction on | Finish `aikey.py` flow: owner stores own provider key; every cloud call shows "this leaves your box". |
| **Hardware-fit honesty** | Omarchy, Canonical, Windows NPU floor | Say plainly "this old box runs a 3B model slowly"; do not sell TOPS | Add a fit line to the model card from the CPU/RAM the node reports. |
| **Voice and "Assist" level local tools** | Home Assistant Voice | Our phone app and Dell AIO as voice endpoints later | Park until Work screens and Model Manager land; note only. |

### AVOID

| Avoid | Why | Evidence |
|---|---|---|
| **Agents that act as the user with no gate** (Omarchy, deepin Claw Mode, Start9 admin MCP) | One prompt-injected page becomes an admin. Our taint rule exists for this. | arch-and-omarchy.md; ubuntu-based-desktops.md; home-server-os.md |
| **Always-on screen or life memory** | Recall backlash; Ring face recognition backlash | big-platforms.md |
| **Cloud-only assistant** | Alexa+ and Copilot fail offline; breaks our sovereignty pitch | big-platforms.md |
| **Re-badging Open WebUI, bundling AGPL/NC code** | Licence: branding clause; D-001 guardrail against AGPL and PolyForm-NC code | ai-native-boxes.md; DECISIONS.md line 12 |
| **Selling TOPS and RAM as the story** | Hardware prices rose; we win on "runs on what you own" | ai-native-boxes.md |
| **Telemetry on by default** | AnythingLLM-style telemetry contradicts "no outside account" | ai-native-boxes.md |

---

## Where is the open space? (the personal-AI-native, sovereign OS)

**Open now (nobody holds it):**
1. **Safe agent actions for non-experts.** Per-action human approval, signed on a phone, with tainted-input handling. Rivals have per-agent access only.
2. **An owner-held AI audit trail.** Which agent asked what, who said yes, what changed, verifiable offline. Nobody ships it (not exhaustively checked).
3. **One model manager for the whole box**, with licence, hardware fit and per-app permission. Gallery sites exist; a governed, offline one does not.
4. **AI on the box a family already owns**, tied to rollback: a bad model or agent update returns to the last good image. Olares, DGX, Omarchy lack this (home-server-os.md, ai-native-boxes.md, arch-and-omarchy.md).
5. **AI that works with the lights out**: local model, offline map, mesh/TAK, no account. Project NOMAD is nearest but has no authentication and no image rollback (offgrid-and-tactical.md).

**Closing fast (do not count on it):**
- Home Assistant already has local voice, MCP, read-only mode and a free brand; it may add approvals next. umbrelOS has agents on VMs and Smart Search. Omarchy has $24M pledged and could add a gate if criticism grows (arch-and-omarchy.md). Canonical may ship opt-in agentic tools in 26.10 or 27.04 with an approval model (UNVERIFIED).

### Table stakes by end of 2027 (my judgement from the patterns, not a sourced fact)

| Table stake | Status for us |
|---|---|
| One-command local model install, hardware-aware | Partly: CLI and fit check exist, model install not found |
| Local OpenAI-compatible endpoint shared by apps | Router not merged (UNVERIFIED) |
| MCP server with per-agent tokens and a read-only mode | MCP exists; read-only class not found |
| Visible list of what each agent may do, with revoke | Partly (agent principals) |
| Local voice and text assistant that works offline | Hermes/Lares-class agent app; offline test not shown |
| Photo, file and document semantic search on the box | Not found in STATUS.md |
| Opt-in memory with delete | Not built |
| Clear statement of what leaves the box | Policy file exists; cloud-egress UI not seen |
| Model licences shown to the owner | Not built |
| Agent apps pass a security scan and are pinned | Done in design; 4 of 9 seed apps fail scan |

---

## The 5 biggest risks to us on this axis

| # | Risk | Why | Mitigation / next step |
|---|---|---|---|
| R1 | **Home Assistant adds approvals and a better assistant** | 92.8k stars, Apache-2.0, free, already at "MCP plus local LLM plus read-only"; users ask "why not HA?" | Win on box scope (Market, map, mesh, scan gate, image rollback), not on home devices; ship AI Door Standard first so we own the term. |
| R2 | **Our safety layer is unfinished while rivals ship** | FAB-5 (A1 to A10), passkey approval card and local router are todo; 4 of 9 seed apps fail scan | Land AI-door rules and approval card in the next train; do not market "AI never acts" until the live ring proves it (founder pipeline rule). |
| R3 | **Local AI becomes a free commodity on any PC** (Ollama, Ubuntu snaps, Bluefin, Omarchy) | Users get a good chat with no OS switch | Position the box as the governed place AI lives, not the model runner; make Ollama a Market app. |
| R4 | **Cloud giants' models are far stronger than a home box** | Gemini, Copilot, Apple PCC; hardware prices up | Owner-chosen cloud with own key through the gateway; honest fit labels; small-model quality goals on Beelink/Dell. |
| R5 | **The agent layer is the attack surface and one incident breaks trust** | Malicious OpenClaw skills, prompt injection, update regressions | Taint rule, scan gate, signed apps, red-team the MCP door before any public claim; keep physical actions human (D-027). |

Also watch (not top five): licence traps if we bundle third-party UIs (Open WebUI, Olares code); "no forced AI" backlash if our assistant looks mandatory (TUXEDO example), so keep AI off by default and removable.

---

## Conflicts with locked decisions

None found. Note for Zeus: D-027 lets owners pre-approve actions and bypass approval for low-risk digital actions. That is close to what Home Assistant calls normal ("tools change things without asking"). Our claim "AI never actuates without human approval" is true only because approvals can be given in advance, scoped, expiring and revocable. Marketing must say that exactly or a reviewer will call it equal to HA's admin grant.

## Gaps I could not close today

- Canonical's AI preview in 26.10 and inference-snap GA: UNVERIFIED (ubuntu-and-canonical.md).
- Whether Olares and Omarchy require any step approval: UNVERIFIED.
- deepin's local vs cloud model and any approval step: UNVERIFIED.
- Umbrel per-agent revoke detail: README says "only the access you allow"; revoke and approval flow not described there.
- The 38k-character tail of the Home Assistant 2026.12 notes was not read; AI items could exist there.
- Any claim that "no rival has X" rests on pages read, not full audits.
