<!-- SPDX-License-Identifier: Apache-2.0 -->
# Legacy AI, Ask and Agents: daily-use audit

Status: research, 2026-12-07. Read-only audit of the repo checkout. Not legal advice (licences are read from Debian's copyright files; get a lawyer before shipping a combined product).

## The answer first

**Is it daily-use ready? No. Score 3 out of 10.** It is a careful, safe skeleton, not yet a tool you open every day.

- **What is good (the 3):** the safety design is real and tested. Agents only ever file requests, a person approves, a kill switch and a per-agent pause exist, every step is signed and audited. A plain text chat with Legacy works end to end when the box has an AI key.
- **What blocks daily use:**
  1. **Out of the box it needs the internet and a cloud account.** The only model provider in Settings is Anthropic (`core/onemind_core/legacy/provider.py:36`). The on-box model path exists in the back end but nothing in the image or the Settings screen turns it on. That breaks the "offline-first, no outside account" promise the product makes. (Founder decision 2026-12-06, "we will use an API key", is respected here: this is flagged, not reopened.)
  2. **The chat is thin.** No Stop button, no Markdown, no history you can reopen, answers cut at 512 tokens, 5 turns per conversation (see gap table).
  3. **Legacy only sees a small slice of the box:** alerts, approvals, calendar, notes, projects, devices, places. Not your files, photos or documents (`core/onemind_core/legacy/context.py:20-30`).
  4. **Voice is half-wired:** the box can read answers aloud (robotic voice), but the dashboard chat has no microphone, and the speech-to-text worker is a separate container that nothing starts by default.
  5. **The agent browser ships switched off with no browser image** (`agentbrowser/settings.py:18`, no setting anywhere in `os/` or `deploy/`).

## Plain words: what these parts are

- **Legacy** = OneMind's built-in assistant (chat). **Ask** = the search/command bar (finds things, opens apps, voice panel control); it is not the chat. **Agents** = other AI programs (Hermes, Claude Code, Codex) that join the box with their own identity and limited permissions.
- **Model** = the AI "brain" file. **Local model** = runs on your box, no internet. **Engine** = the program that runs a model (llama.cpp, Ollama).
- **Name trap:** `onemind legacy` on the command line is the "who gets my files after I die" feature (`cmd/onemind/cli/legacy.go:19`), not the assistant. There is no `onemind ask` or chat command.

## 1. Works today (traced screen to effect)

| Feature | Trace (file:line) | State |
|---|---|---|
| Chat with streaming, sources, approval links | `pages/legacy/LegacyChat.tsx:138` `gateway.legacy.turn` to `POST /v1/legacy/turns` (`routers/legacy.py:244`) to `runtime.stream` (`legacy/runtime.py:74`) to model | **Works** with a key; 503 "not set up" without (`routers/legacy.py:250`) |
| Conversations kept as records, carry-over after 5 turns | `LegacyChat.tsx:28,189`; `routers/legacy.py:50,313,299` | **Works**, but the 5-turn cap is a hard limit (recap is rule-made, no model) |
| "What needs me" / overnight / devices / place summaries | `LegacyChat.tsx:44-49`; `routers/legacy.py:301-308`; `legacy/context.py` | **Works** (real gateway data, no demo data) |
| Morning briefing | `GET /v1/legacy/briefing` (`routers/legacy.py:190`); phone shows it (`AskScreen.tsx:60-64`) | **Works** without a model (rules); wording by model optional |
| Read answer aloud | `LegacyChat.tsx:69-104` to `POST /v1/legacy/speak` (`routers/legacy.py:218-242`) runs `espeak-ng` | **Works**, robotic voice; first boot turns it on (`onemind_firstboot.py:1745-1755`) |
| Model provider and key (seal, test, approve) | `pages/AISettings.tsx:70-146` to `/v1/ai/*` (`routers/ai.py`) | **Works** for Anthropic only |
| "May the AI start apps without asking" rule | `AISettings.tsx:149-175`; `routers/ai.py:set_rules` | **Works**, step-up protected |
| Ask bar: search, open app, voice panel control | `shell/ask/AskBar.tsx`; `voicePanels.ts` | **Works** (command bar, not chat) |
| Hold-to-talk into Ask bar | `shell/voice/usePushToTalk.ts` to `POST /v1/voice/command` (`routers/voice.py:27`) | **Partly**: needs the Whisper worker (`ONEMIND_RECORDER_WHISPER_ORIGIN`, `deploy/recorder/README.md:19`); not set by the image (UNVERIFIED: no match in `os/`) |
| Phone Ask: chat, brief, hold-to-talk, talk view | `mobile/src/screens/AskScreen.tsx`; `ask/useVoice.ts` | **Partly**: same engine dependency for voice |
| Desktop dictation anywhere | `desktop/src-tauri/src/dictation.rs` (`POST /v1/dictation`, `routers/dictation.py`) | **Partly**: macOS-only typing (Accessibility API, `dictation.rs:143`); box needs Whisper |
| Agents tab: discover, join approval, scope review, pause, revoke, lobby | `pages/legacy/LegacyAgents.tsx:36-300`; `agent_discovery`, `agent_lobby`, `agent_stop` | **Works**; owner only; scopes typed by hand |
| Teams: controller, ceiling, daily budget per member | `LegacyTeams.tsx`; `agent_teams.py` | **Works**; form needs typed ids like `agent:lead` (`:112`) |
| Runs: per-agent history, signed | `LegacyRuns.tsx:43-71`; `agent_runs.py` | **Partly**: counts only, never the text (`agent_runs.py` docstring) |
| Legacy can prompt other agents (6 tools) | `legacy/agenttools.py:60-80` | **Works** behind owner opt-in; "wire protocol untested against a live harness" (docstring, UNVERIFIED) |
| Kill switch, agent audit log | `AgentStop.tsx`; `pages/Agents.tsx:24-74`; CLI `agents.go`, `ai.go` | **Works** |
| Agent browser allowlist and sessions | `AgentBrowser.tsx`; `agentbrowser/service.py`; CLI `agent_browser.go` | **Stub by default**: `enabled: bool = False`, needs a pinned image (`settings.py:18-19,29`) |
| On-box model via Ollama | `legacy/model.py:56-90` speaks Ollama `/api/chat`; `apps/ollama` (Market app, MIT); model kit `legacy/modelkit.py` | **Hidden**: only if env `ONEMIND_LEGACY_MODEL` is set (`model.py:21`); no UI, nothing in the image sets it |
| Where you find it | `screens/legacy/screen.ts:6` and `screens/ask/screen.ts:6` are `hidden: true, spacesOnly: true`; `screens/agents/screen.ts:12` is `pro: true` | **Hard to reach**: how a new owner opens Legacy is UNVERIFIED |

## 2. What people expect every day

Reference products: **ChatGPT / Claude apps** (history list, stop, regenerate, Markdown and code blocks, attachments, projects, voice), **Open WebUI / LM Studio / Jan** (pick a local model, chat with your documents, no account), **Home Assistant "Assist"** (offline voice, controls the house, wake word). For agents: **Claude Code / Cursor** (see what the agent is doing, approve each step).

Missed here: history you can reopen, Stop, Markdown, copy, attachments, search across your own documents, model picker with local models, microphone in the chat box, readable agent transcripts, wake word, a usage/cost meter.

## 3. Gaps

Sizes: S under a day, M a few days, L a week or more. Debian names and sizes are from the shared index (trixie unless noted). Licence in brackets was read from Debian's copyright file.

| # | Gap | Why it matters daily | Size | Debian package or engine | Front-end work | Back-end work |
|---|---|---|---|---|---|---|
| G1 | **No on-box model choice**; only Anthropic | Offline and no-account is the product promise; a box with no internet has no assistant | M | `llama.cpp-tools` 6.2 MB, `libllama1` 14 MB, `llama.cpp-services` (systemd units) from **forky only** 1:1.1.0 [MIT/Expat, plus Apache-2.0/BSD parts]; `libggml1` 15.9 MB from **trixie-backports** (licence UNVERIFIED, not fetched). Ollama is **not in Debian** (stays a Market app). | "On this box" provider card, model list, download/kit status in `AISettings.tsx` | Provider entry in `provider.py`; on-box source in `aikey.py:239-270`; set `ONEMIND_LEGACY_MODEL` from first boot; optional adapter for llama-server (OpenAI-style API, UNVERIFIED) |
| G2 | No Stop button; no way to cancel a long answer | Every chat product has it; an answer can run 100 s (`runtime.py:74`) | S | none | Stop button calling the existing abort (`LegacyChat.tsx:116`) | Server already cancels on disconnect (UNVERIFIED) |
| G3 | **Saved conversations cannot be reopened in the chat**; Saved tab lists raw records | "Where did that answer go" is the first daily question | M | none (SQLite already on box) | History list, open and continue (`conversation_id`), rename, delete | Read route for one conversation's turns; the record body is JSON (`routers/legacy.py:283`) so `previewLine` (`apps/preview.ts`) likely shows JSON noise (UNVERIFIED in a browser) |
| G4 | Plain-text bubbles: no Markdown, code, lists, copy | Answers with lists or code are unreadable | S | none (front-end library, licence to be checked) | Safe Markdown renderer, copy button | none |
| G5 | Answers cut at 512 tokens, 5 turns, 3 model steps | Long answers stop mid-sentence; the recap loses detail | M | `llama.cpp` (context size set per model) | Show "continued" more kindly, setting for length | `model.py:61` `num_predict`; raise `MAX_TURNS` with model-written summary |
| G6 | **Legacy cannot see your files, photos or documents**; no attachments | "Summarise this PDF" is the most common ask | L | `poppler-utils` 0.7 MB (`pdftotext`), `tesseract-ocr` 2.2 MB [Apache-2.0], `pandoc` 189 MB (large; maybe skip), `python3-pypdf` 1.2 MB; index: `python3-xapian` 3.2 MB or `postgresql-17-pgvector` 0.7 MB [PostgreSQL licence]; embedding model `embed-nomic` already in `apps/ollama/models/models.yaml` | Attach button; "sources" show file names | New read tools in `legacy/context.py` (Files, Notes search); extract text; index; keep the per-person permission check |
| G7 | **Voice in the chat box** missing on the dashboard; STT worker not started by default | Voice is the "personal AI" feel; phone has it, desktop chat does not | M | `whisper.cpp-tools` 5.3 MB + `libwhisper1` from **forky only** 1.9.6 [MIT/Expat, MIT-0, BSD-3]; today a pinned container (`os/versions.lock.yaml:316`). Fallback `pocketsphinx` 0.12 MB + `pocketsphinx-en-us` 36 MB (licence mix UNVERIFIED). **Not in Debian 13:** `vosk`, `openwakeword` | Mic button in `LegacyChat.tsx` using `usePushToTalk` | First boot starts the worker and sets `ONEMIND_RECORDER_WHISPER_ORIGIN`; show status in Settings > AI (already has a Voice card) |
| G8 | Voice sounds robotic | A daily-use assistant needs a tolerable voice | M | `espeak-ng` 3.7 MB + data 23.5 MB [GPL-3+, upstream parts]; `flite` 0.6 MB; `festival` 2.6 MB. **Debian's `piper` is a gaming-mouse tool, not speech.** `rhvoice` is **non-free**. A real neural voice is outside Debian: needs its own kit and licence check. | Voice picker in Settings > AI | `speech_engine` already accepts an absolute path (`model.py:35`); add voice and speed settings (speed fixed at 165, `routers/legacy.py:231`) |
| G9 | **Agent browser: no image, off by default**; no live view of what the agent sees | The promised "AI browses for you" does not run | L | `chromium` 316 MB (main) as the pod's engine [licence UNVERIFIED]; `bubblewrap` 0.14 MB [LGPL-2+] for extra sandboxing; `python3-playwright` **not in Debian 13** | Session viewer (screenshots) in `AgentBrowser.tsx` | Build and pin the image; set `ONEMIND_AGENTBROWSER_*`; drive the control port (`settings.py:24`) |
| G10 | **Legacy can only file app install/start/stop requests** (`runtime.py:25-29`) | It cannot add a note, a calendar entry or a reminder, so it cannot "do" things | M | none (gateway work) | Approval cards show the new request types | Extend `LEGACY` scopes and `request_action` types; all still need a person's approval |
| G11 | **Agents screens read like admin forms**: typed ids and scopes, runs show counts only, no agent catalog | A founder cannot add or watch an agent without knowing the plumbing | M | none | Pick-from-list scopes, "what did it do" transcript view, one-click Hermes install | Store a short readable run summary beside the signed record; Hermes app tier is `blocked` (`apps/hermes-agent/README.md`) |
| G12 | No chat on the command line; `onemind legacy` means something else | Power users and scripts cannot talk to Legacy | S | none | none | `onemind ask "..."` over `/v1/legacy/turns`; rename or alias the death-contacts command |
| G13 | Hard to find: Legacy and Ask are hidden screens; Agents is "pro" | A feature nobody finds is not daily use | S | none | Put Legacy in the main nav or the Ask bar; "Ask Legacy" fallback in search | none |
| G14 | No usage or cost meter; no per-provider fallback | A paid key can drain unseen; offline box fails with one sentence | S-M | none | Usage card in Settings > AI | Count tokens per day in `aikey.py`; fall back to on-box model when offline |
| G15 | Non-English: Whisper models listed are mostly English-only (`routers/dictation.py:41-43`) | Global product | M | `apertium` 3.1 MB for rule-based translation (quality limited); multilingual Whisper `large-v3-turbo` is in the catalog | Language setting | Pass language to the worker |

**Not in Debian 13 (so outside "Debian native"; the PR must say why):** Ollama (only the client `python3-ollama` 0.5.1 is), llama.cpp and whisper.cpp (forky only), vosk, openwakeword, python3-playwright, a Python MCP library, any sqlite vector extension (none found in the index), any neural TTS. Wrong-name traps: `piper` (mouse tool), `python3-whisper` (a database engine).

## 4. The five most valuable fixes, in order

Each is one PR, under about 600 changed lines, with a `changes/` fragment and a signed-off commit (repo rules).

### Fix 1: Chat basics (G2, G3, G4, G13)
- **Goal:** the chat feels like a chat: Stop, readable Markdown, copy, and a history list that reopens and continues a conversation.
- **Files:** `dashboard/src/pages/legacy/LegacyChat.tsx`, `dashboard/src/pages/legacy/LegacySaved.tsx`, `dashboard/src/pages/Legacy.tsx`, `dashboard/src/screens/legacy/screen.ts` (remove `hidden`, or add a nav entry), a read route in `core/onemind_core/routers/legacy.py` if the existing records route cannot return parsed turns.
- **Done when:** a person clicks Stop and the reply ends with no error banner; a past conversation opens in the chat and the next message continues it with `conversation_id`; lists and code render; Legacy appears in navigation.
- **Test:** extend `LegacyChat.test.tsx` (Stop aborts, history opens, Markdown does not run scripts); one gateway test that a person cannot read another person's conversation.

### Fix 2: On-box model in Settings > AI (G1, G14 fallback)
- **Goal:** a box with no internet answers using a model on the box, chosen in Settings, with no account.
- **Files:** `core/onemind_core/legacy/provider.py`, `legacy/aikey.py`, `routers/ai.py`, `dashboard/src/pages/AISettings.tsx`, `cmd/onemind/cli/ai.go`, first boot wiring in `os/rootfs/layers/onemind/usr/lib/onemind/onemind_firstboot.py` (as done for the voice, line 1745).
- **Done when:** with the Ollama app and the model kit loaded (`legacy/modelkit.py`), Settings shows "On this box: legacy-qwen3-4b" and chat works with the network cable out; the Anthropic path is unchanged; the data notice says nothing leaves the box.
- **Test:** `core/tests/test_ai_settings.py` with `httpx.MockTransport` for the on-box listing; CLI test `ai_test.go`; a lab-ring run on the R530 VM (not the Mac).
- **Debian note:** first step is the existing spike "rebuild Debian's llama.cpp on trixie" (`01-DEBIAN-NATIVE-GAPS.md` row 6). Until it passes, Ollama (not Debian) stays, and the PR says so.

### Fix 3: Legacy reads your notes and files (G6, part)
- **Goal:** ask "what did I write about X" and "summarise this PDF" and get an answer with file links.
- **Files:** `core/onemind_core/legacy/context.py` (new read of Files and Notes search), `legacy/runtime.py` (a bounded "find" tool), `dashboard/.../LegacyChat.tsx` (attach), text extraction with `pdftotext` (`poppler-utils`) and `tesseract-ocr` for images, both called with a time limit.
- **Done when:** a PDF in Files is summarised; the sources list names it; a person who cannot open the file gets "not available", not the text; scanned files go through OCR.
- **Test:** unit tests with fixture PDF and image; permission test; a test that file text is treated as untrusted data (`INSTRUCTIONS`, `runtime.py:25`).
- **Defer:** vector search (`pgvector` or `python3-xapian`) to a second PR; start with plain full-text search.

### Fix 4: Voice in the chat, running by default (G7, G8 settings)
- **Goal:** a mic button in the dashboard chat; speech-to-text works after first boot with no manual setting; a voice and speed choice for read-aloud.
- **Files:** `LegacyChat.tsx` (reuse `shell/voice/usePushToTalk.ts`), first boot service for the Whisper worker (`deploy/recorder/compose.yaml`), `ONEMIND_RECORDER_WHISPER_ORIGIN` default, `routers/legacy.py` speak (speed, voice), `AISettings.tsx` Voice card.
- **Done when:** hold the button, speak, the words land in the box to check, nothing is sent until the person presses Send ("voice never approves"); Settings > AI shows "Listening engine: ready".
- **Test:** `LegacyChat.test.tsx` with a fake recorder; `test_whisper_kit.py` still passes; lab-ring boot check that the worker is up.
- **Debian note:** whisper.cpp stays a container kit until it reaches trixie-backports (`os/versions.lock.yaml:320`).

### Fix 5: Make the agent browser real (G9)
- **Goal:** an owner turns it on, an approved agent opens an approved site in a sealed browser, and the owner sees what it is looking at.
- **Files:** a browser image recipe (Debian `chromium` 156 inside the pod), `os/` or `deploy/` wiring for `ONEMIND_AGENTBROWSER_ENABLED` and `_IMAGE`, `dashboard/src/pages/AgentBrowser.tsx` (session viewer), `agentbrowser/pods.py` unchanged where possible.
- **Done when:** on the lab ring, a test agent visits an allowed page, is refused on a non-allowed host, and a sign-in or payment page files an approval (all three behaviours already exist in `service.py`).
- **Test:** existing agent browser tests plus one lab-ring end-to-end run; Pod Security check from `pods.py`.
- **Note:** the agent kill switch must end the session in the test.

## 5. Open questions for the founder

1. **Model default.** With an on-box model now ready to wire (Fix 2), should a new box default to the on-box model (private, slower, works offline) and treat the Anthropic key as an optional upgrade, or keep the key as the main path? This touches the 2026-12-06 decision, so it is yours to call.
2. **Which model size** on the Dell all-in-one (16 GB): the kit's 4B default (6 tokens per second on 4 CPU threads, per `apps/ollama/models/models.yaml`) or the 1.7B fallback?
3. **Name.** "Legacy" means both the assistant and the after-death contacts feature. Rename one before more screens ship?
4. **Where does Legacy live?** Main navigation, the Ask bar, or both (today it is hidden)?
5. **Voice quality.** A good voice means a non-Debian kit with its own licence. Accept that exception, or stay with espeak-ng?
6. **Agent browser go-ahead** and Hermes (tier `blocked` today): which agents do you actually want first?
7. **Robotics.** Legacy already answers "where are my robots" from the device list (`routers/legacy.py:307`) and cannot command them; nothing here starts robotics build work (parked).

## 6. Licence notes (this file's recommendations)

| Package | Section | Licence read from Debian |
|---|---|---|
| llama.cpp (forky) | main | Expat (MIT), plus Apache-2.0, BSD-2-clause, public domain parts |
| whisper.cpp (forky) | main | Expat, MIT-0, Unlicense, BSD-3-clause; CC-BY test data |
| tesseract-ocr | main | Apache-2.0, MIT |
| bubblewrap | main | LGPL-2+ / LGPL-2.1+ |
| postgresql-17-pgvector | main | PostgreSQL |
| espeak-ng | main | GPL-3+ (upstream text; copyleft, fine if only run as a separate program, as today) |
| recoll | main | GPL-2.0+ |
| libggml, chromium, poppler, pocketsphinx | main | UNVERIFIED (not fetched or mixed) |
| rhvoice | **non-free** | do not ship |

Model files carry their own licences: the kit lists Qwen3 and nomic-embed as Apache-2.0 (`apps/ollama/models/models.yaml`). Re-check before any "research only" model is added. No AGPL package is recommended here.
