# Group: AI-native operating systems, AI boxes and local-AI stacks

**Read on 2026-12-07.** Scope: who sells "AI that lives on your own machine", what they really ship, and where OneMind OS (Debian 13, signed A/B image, k3s, gateway with human approval) stands against them. Older material: `research-output/02-competitors/olares.md`, `ai-boxes-clawbox.md`, `puter.md` (not repeated, updated here). Locked decisions (D-001 Apache-2.0 open core, D-007 Debian 13) are not reopened.

## The answer first

1. **Nobody in this group is a full "sovereign box OS".** They split into three kinds: (a) *chip makers selling a dev machine with their own Ubuntu* (NVIDIA, AMD), (b) *AI appliances with a thin OS* (Olares One, Tiiny, ClawBox), (c) *apps you install on any OS* (Ollama, LM Studio, Open WebUI, Jan, LocalAI, AnythingLLM, Home Assistant).
2. **The closest rival is Olares** (k3s + Market + local AI, AGPL). It is on Ubuntu/Debian host installs, has no A/B rollback and uses weak update checks (our earlier teardown, 2026-11-10). Its box costs USD 4,999 (shop page, read 2026-12-07).
3. **The biggest real threat to our "AI" story is not an OS at all: it is Ollama + Open WebUI/LM Studio on any PC**, free, huge, and good enough. OneMind must treat local AI as a *Market app family*, not as the thing we out-build.
4. **Hardware prices rose sharply in 2026** (memory shortage): DGX Spark USD 3,999 to 4,699, Framework Desktop 128 GB from 1,999 to about 3,449. A box that runs on *old* machines is a stronger story than a year ago.
5. **Security of the agent layer is a live weak spot for everyone** (OpenClaw malicious skills, DGX update regressions). Human approval + signed rollback is a real advantage.

Terms: **local AI** = the model runs on your machine, not a cloud. **Unified memory** = CPU and GPU share one RAM pool, so big models fit. **NPU** = a small AI chip in a laptop CPU. **TOPS** = trillions of operations per second (marketing speed number). **A/B update** = two system copies, switch to the new one, flip back if it fails.

---

## Profiles

(Every profile uses the same 14 headings. "UNVERIFIED" = I could not confirm it from a primary source today.)

### 1. NVIDIA Jetson, JetPack and Jetson Linux (L4T)
- **What it is:** Arm AI computers (Orin, Thor) for robots and edge devices, sold as dev kits and modules, with NVIDIA's Ubuntu-based Linux. Robotics is parked for us (founder 2026-11-14) but Jetson is OneMind Lite's hardware path.
- **Who/money:** NVIDIA; hardware and module sales, software free. Source: https://developer.nvidia.com/embedded/jetpack (read 2026-12-07).
- **Base/build:** JetPack 7.x = Jetson Linux 39.2 + Linux 6.8 + Ubuntu 24.04 root filesystem for Thor (same page via search, 2026-12-07). Package-based flash images, not an A/B read-only image by default (UNVERIFIED for OTA details). Signing/Secure Boot exists in the flashing tools (UNVERIFIED detail).
- **Hardware:** Thor and Orin modules/dev kits; NVIDIA GPU only; no old-PC support. Our own earlier note: dev kits are "not for production".
- **Apps/extend:** Containers, TensorRT, ROS tooling; no app store for consumers.
- **AI:** Real, shipped, local GPU inference; JetPack 7.2.1 added "agent video skills" (forum post, https://forums.developer.nvidia.com/t/jetpack-7-2-1-agent-video-skills-and-t3000-emulation-available-with-jetson-linux-39-2-1/379954).
- **Offline/sovereignty:** Works offline once flashed; NVIDIA developer account needed for downloads; keys are the vendor's unless you set your own fuses.
- **Security/privacy:** Standard Ubuntu patching via NVIDIA; no human-approval layer.
- **Community:** Large forum (forums.developer.nvidia.com); star counts n/a.
- **Licence:** Mixed: NVIDIA proprietary drivers/SDK plus open Linux parts. **Price:** dev kits from hundreds of USD (exact UNVERIFIED today).
- **Love:** best edge GPU stack. **Complain:** dev-kit class, long-lag Ubuntu versions (see our ClawBox note: Ubuntu 22.04 on JetPack 6).
- **Latest:** JetPack 7.2.2 / Jetson Linux 39.2.2 listed as newest (https://developer.nvidia.com/embedded/jetpack/downloads, 2026-12-07; no release notes found, date UNVERIFIED).

### 2. NVIDIA DGX Spark and DGX OS (and GB10 partner boxes)
- **What it is:** A desk-size "AI supercomputer" for developers, Arm CPU + Blackwell GPU, 128 GB shared memory, running DGX OS (Ubuntu-based).
- **Who/money:** NVIDIA hardware margin; partners (ASUS etc.) sell GB10 variants. https://www.nvidia.com/en-us/products/workstations/dgx-spark/ (2026-12-07).
- **Base/build:** DGX OS 7 = Ubuntu 24.04 (https://docs.nvidia.com/dgx/dgx-os-7-user-guide/release_guidance.html); Release notes (https://docs.nvidia.com/dgx/dgx-os-7-user-guide/release_notes.html, read 2026-12-07) list DGX OS 7.6.0 (2026-09-14, Ubuntu 24.04.5) as the newest 7.x and DGX Spark as supported (minimum 7.2.3). DGX OS 8 on Ubuntu 26.04 is a search-summary claim: UNVERIFIED. Package-based, updated through "DGX Dashboard" or apt; no A/B rollback documented.
- **Hardware:** 20-core Arm, 128 GB LPDDR5X (273 GB/s), up to 4 TB NVMe, 200 Gbps ConnectX-7, 240 W; cluster up to four. No old-hardware path.
- **Apps/extend:** Playbooks and containers (NIM, "build.nvidia.com/playbooks"); no consumer app store.
- **AI:** Real local inference and fine-tuning; NIM = NVIDIA's packaged model containers (licence terms for NIM UNVERIFIED here).
- **Offline/sovereignty:** Runs locally ("no data leaving your machine"), but NVIDIA account for ecosystem; keys are NVIDIA's.
- **Security/privacy:** Ubuntu patches; self-encrypting drive; no agent permission layer.
- **Community:** NVIDIA developer forum is the support channel.
- **Licence:** Proprietary hardware/drivers over open Ubuntu. **Price:** Founders Edition raised from USD 3,999 to 4,699 MSRP (the product page itself lists no price; https://forums.developer.nvidia.com/t/2-23-2026-price-change-announcement/361713, posted 2026-02-25).
- **Love:** raw size of model that fits. **Complain:** thermal throttling and shutdowns, clocks stuck low, updates that broke boot or bandwidth (e.g. https://forums.developer.nvidia.com/t/dgx-spark-thermal-throttling/349647, https://forums.developer.nvidia.com/t/dgx-spark-stability-out-of-ram-overheating/368536). Individual posts, not verified defects.
- **Latest:** DGX OS 7.6.0, 2026-09-14, Ubuntu 24.04.5, DGX Spark supported (checked 2026-12-07; earlier text said 7.4.0, which was out of date) (https://docs.nvidia.com/dgx/dgx-os-7-user-guide/release_notes.html).

### 3. Apple: macOS, Apple Intelligence, Mac mini/Studio as a home AI server
- **What it is:** Consumer OS with a built-in small on-device model and an Apple cloud tier (Private Cloud Compute); Macs are the favourite quiet home LLM server.
- **Who/money:** Apple; hardware. https://developer.apple.com/foundation-models-framework/ (2026-12-07).
- **Base/build:** Proprietary macOS; signed sealed system volume, snapshot-based updates (general knowledge, not re-checked today: UNVERIFIED).
- **Hardware:** Apple Silicon only for Apple Intelligence. Memory tiers and prices moved in 2026 (Mac Studio top memory reports conflict: 96 GB vs 128 GB; UNVERIFIED; check Apple store). M4 Pro mini bandwidth 273 GB/s (secondary source).
- **Apps/extend:** App Store, MLX (open Apple ML framework), Ollama/LM Studio run on it. Ollama 0.30.8 (June 2026) made MLX practical (secondary: https://www.popularai.org/p/the-best-mac-mini-for-local-llms).
- **AI:** Shipped: on-device model reachable offline by developers; server model on Private Cloud Compute needs a connection, is free only to developers in the App Store Small Business Program with under 2 million first-time downloads, has daily usage limits, and Apple says paid access comes later (Apple page above, read 2026-12-07).
- **Offline/sovereignty:** Apple ID normal; on-device model works without internet; owner does not hold platform keys; closed source.
- **Security/privacy:** Strong hardware-backed security, strong privacy marketing, but it is Apple's trust, not yours.
- **Community:** Huge developer base; MLX community.
- **Licence:** Proprietary (MLX is open: licence UNVERIFIED here). **Price:** hardware only; exact UNVERIFIED.
- **Love:** quiet, efficient, "just works". **Complain:** RAM caps, no CUDA, price per GB (source above).
- **Latest:** macOS version/date UNVERIFIED (not checked).

### 4. Microsoft: Windows 11 Copilot+ PCs
- **What it is:** Windows PCs with a 40+ TOPS NPU that unlock Recall, Click to Do, live captions. https://support.microsoft.com/help/5039678 (via search, 2026-12-07).
- **Who/money:** Microsoft plus PC makers (Qualcomm, Intel, AMD); Copilot cloud subscriptions.
- **Base/build:** Windows 11; image servicing with Windows Update; signed boot and TPM. Rollback of feature updates exists (details UNVERIFIED).
- **Hardware:** 40+ TOPS NPU floor, many 2026 laptops 45-55 TOPS (https://www.pcwelt.de/article/2819676/); old PCs excluded from the NPU features.
- **Apps/extend:** The entire Windows app world; developer layer "Windows AI Foundry / Foundry on Windows" targets NPU, GPU or CPU (PCWorld: https://www.pcworld.com/article/3028591/copilot-laptops-arrived-in-force-at-ces-2026-just-as-windows-left-npus-behind.html).
- **AI:** Mix of local small models (NPU features) and cloud Copilot. Which Copilot features work with no internet: UNVERIFIED.
- **Offline/sovereignty:** Microsoft account pushed in setup (UNVERIFIED current state); telemetry exists; vendor holds keys.
- **Security/privacy:** Recall caused public privacy criticism (UNVERIFIED, not re-sourced today).
- **Community:** Largest desktop OS audience.
- **Licence:** Proprietary. **Price:** bundled with PC.
- **Love:** compatibility. **Complain:** NPU benefits thin; PCWorld argues Microsoft is de-emphasizing NPUs.
- **Latest:** UNVERIFIED.

### 5. Olares and Olares One (personal AI cloud)
- **What it is:** Open-source home cloud on k3s with a Market, per-user accounts, a model gateway and agent apps; "Olares One" is the matching box. Closest to our product.
- **Who/money:** Olares (beclab); hardware (USD 4,999) plus ecosystem. https://shop.olares.com/products/olares-one (2026-12-07).
- **Base/build:** Installs on Ubuntu 22.04-25.04 or Debian 12/13; ISO installs Ubuntu (our teardown 2026-11-10). Package-based, no A/B image, no rollback, MD5 update check (same teardown). Not re-verified today.
- **Hardware:** One: Core Ultra 9 275HX, RTX 5090 Mobile 24 GB, 96 GB RAM (to 128), 2 TB, 330 W, Wi-Fi 7, TB5 (shop page). Software installs on x86 + NVIDIA; Pi "not for production".
- **Apps/extend:** "200+ app marketplace" (vendor claim); Helm-chart apps; community Market repo Apache-2.0.
- **AI:** Shipped: model gateway, agent apps, knowledge base, local inference on the box.
- **Offline/sovereignty:** Marketing says offline; the LarePass phone app is needed for activation (docs, https://www.olares.com/docs/one/known-issues). Updates free.
- **Security/privacy:** Per-app namespaces, owner-signed dangerous ops (teardown); no human approval gateway like ours (not verified today).
- **Community:** 5.4k stars (GitHub API, 2026-12-07), own forum.
- **Licence:** AGPL-3.0 (GitHub) plus a separate custom "Olares License" in LICENSE.md: source-available, use only for internal business or non-commercial/personal purposes, distribution only free and non-commercial (https://raw.githubusercontent.com/beclab/Olares/main/LICENSE.md, read 2026-12-07). So the AGPL label alone is not the full picture. Study patterns only.
- **Price:** USD 4,999 single, 9,698 duo; earlier launch prices 2,999-3,999 (press, conflicting).
- **Love:** one-click apps on local GPU. **Complain:** install stalls at 9%, driver conflicts, HDD timeouts (vendor docs above); independent complaint data not found (UNVERIFIED); price jump.
- **Latest:** v1.12.8, 2026-11-16 (GitHub releases).

### 6. Tiiny AI Pocket Lab
- **What it is:** Pocket-size 12-core Arm AI box with 80 GB memory, claims 120B-parameter models offline. https://www.slashgear.com/2136348/tiiny-ai-pocket-lab-supercomputer-details (via search).
- **Who/money:** Tiiny AI; Kickstarter then retail hardware sales.
- **Base/build:** UNVERIFIED (not published in sources found).
- **Hardware:** 80 GB LPDDR5X, 1 TB SSD, 65 W, about 300 g (TechnoSports spec table, secondary). 21 tokens/s on a 120B model is a vendor claim, unverified by reviewers.
- **Apps/extend:** "AgentBox" and bundled one-click apps (marketing; UNVERIFIED).
- **AI:** Local inference is the whole point; cloud sync optional (UNVERIFIED).
- **Offline/sovereignty:** Marketed as offline and private (TechCrunch snippet); account need UNVERIFIED.
- **Security/privacy:** UNVERIFIED.
- **Community:** Kickstarter hit USD 1M in 5 hours (https://technode.global/prnasia/...); no repo stars known.
- **Licence:** UNVERIFIED, likely closed. **Price:** USD 1,399 Kickstarter super early bird; USD 1,299 was a USD 9.90 website-deposit price (March 2026 press, secondary); delivery was promised for August 2026 and I found no confirmation it shipped or any retail price: UNVERIFIED.
- **Love:** size and price per GB. **Complain:** shipping date unconfirmed, claims untested.
- **Latest:** UNVERIFIED.

### 7. Framework Desktop and AMD Ryzen AI Halo (Strix Halo class AI PCs)
- **What it is:** Compact x86 PCs with AMD Ryzen AI Max (up to 128-192 GB shared memory), Linux-friendly. AMD's own dev kit is Debian-heritage Linux. https://www.amd.com/en/blogs/2026/amd-ryzen-ai-developer-platform-open-ready-and-built.html (via search).
- **Who/money:** Framework (modular PC maker) and AMD; hardware.
- **Base/build:** Framework: bring your own OS; Fedora "supported by vendor" (https://docs.fedoraproject.org/be/marketing/ready/framework/), no official Ubuntu statement (community thread). AMD Halo: Linux or Windows variants; AMD says it has "Debian heritage" and upstreams to Debian (blog above). Distro name/version UNVERIFIED.
- **Hardware:** Framework Desktop 128 GB: USD 1,999 at 2025 launch, 2,459 after the January 2026 rise, 3,449 on 2026-09-30 (Phoronix; recheck Framework's store); 192 GB PRO 495 model from 6,799 (https://www.phoronix.com/news/framework-desktop-gorgon-halo). AMD Halo: Ryzen AI Max+ 395, 128 GB, USD 3,999, now retail (Micro Center, in-store; Tom's Hardware also shows a conflicting USD 2,699-3,399: UNVERIFIED), Linux or Windows with the Linux distro still "TBD" per ServeTheHome, a next model with Ryzen AI Max+ PRO 495 announced 2026-10-12 (https://www.amd.com/en/blogs/2026/meet-the-next-amd-ryzen-ai-halo.html), ROCm, runs llama.cpp/Ollama/vLLM (Phoronix/Tom's via search).
- **Apps/extend:** Whatever distro apps; repairable/modular hardware.
- **AI:** Local, via Ollama/llama.cpp/ROCm; no shipped OS-level AI.
- **Offline/sovereignty:** Fully yours (no vendor OS lock).
- **Security/privacy:** Depends on distro; Framework has Secure Boot docs (UNVERIFIED here).
- **Community:** Strong Framework forum (community.frame.work).
- **Licence:** Open distros; AMD distro licence UNVERIFIED.
- **Price:** above. **Love:** repairable, big memory per dollar vs DGX Spark. **Complain:** price doubled; high-end chips need new kernels (Ubuntu LTS lags).
- **Latest:** Halo pre-orders June 2026; details date UNVERIFIED.
- **Why it matters to us:** the Debian base (D-007) is shared with AMD's own AI dev OS. Watch it.

### 8. Ollama (local model runner)
- **What it is:** Command-line and API tool to download and run open models; the default "local LLM" for most people.
- **Who/money:** Ollama Inc.; free app plus paid cloud models/plans (cloud-hosted models since late 2025, secondary source).
- **Base/build:** An app, not an OS: macOS, Windows, Linux, Docker. Self-update; no image/rollback.
- **Hardware:** CPU or GPU (NVIDIA, AMD, Apple); specific minimums UNVERIFIED.
- **Apps/extend:** REST API, Python/JS libs; hundreds of integrations.
- **AI:** Fully local models (Gemma, Qwen, DeepSeek, gpt-oss) and optional cloud. https://github.com/ollama/ollama (2026-12-07).
- **Offline:** Runs offline after model download; no account for local.
- **Security/privacy:** Local API with no auth by default (general knowledge, UNVERIFIED today).
- **Community:** 189,476 stars (GitHub API).
- **Licence:** MIT. **Price:** free; paid cloud tiers (UNVERIFIED amounts).
- **Love:** one command. **Complain:** hid its llama.cpp dependency, custom backend regressions, drift to cloud (https://sleepingrobots.com/dreams/stop-using-ollama/; opinion pieces).
- **Latest:** v0.40.21, 2026-12-04.

### 9. LM Studio
- **What it is:** Desktop app (and headless "llmster") to run local models, now also an agent called Bionic. https://lmstudio.ai/ (2026-12-07).
- **Who/money:** Element Labs; free for work since July 2025 (https://www.lmstudio.ai/blog/free-for-work); business model UNVERIFIED.
- **Base/build:** App for Windows/macOS/Linux; headless daemon via `lms daemon up` (https://lmstudio.ai/docs/api/headless).
- **Hardware:** CPU/GPU/Apple MLX; minimums UNVERIFIED.
- **Apps/extend:** Local OpenAI-style server, plugins (UNVERIFIED count).
- **AI:** Fully local; model licences separate.
- **Offline:** Yes after download; account not needed (UNVERIFIED).
- **Security/privacy:** Closed source, so not auditable.
- **Community:** `lms` CLI repo 5.5k stars (MIT); the app is closed.
- **Licence:** App proprietary (https://lmstudio.ai/app-terms); CLI MIT. **Price:** free.
- **Love:** friendliest UI. **Complain:** closed source (secondary reviews).
- **Latest:** UNVERIFIED (no tagged release in repo).

### 10. Open WebUI
- **What it is:** Self-hosted chat web interface for Ollama or any OpenAI-compatible API; the standard "private ChatGPT" front end. https://github.com/open-webui/open-webui (2026-12-07).
- **Who/money:** Open WebUI Inc.; enterprise licences.
- **Base/build:** Docker image (main/slim/cuda/ollama bundled variants); also a desktop app.
- **Hardware:** any; GPU optional.
- **Apps/extend:** Plugins ("functions"), tools, Agent Client Protocol, knowledge bases.
- **AI:** UI only; models elsewhere.
- **Offline:** README says "built to run entirely offline" (`HF_HUB_OFFLINE=1`).
- **Security/privacy:** Multi-user auth and roles built in.
- **Community:** 160,453 stars.
- **Licence:** Custom "Open WebUI License", NOT OSI open source: branding must stay unless 50 or fewer end users in any rolling 30 days, written permission, or an enterprise licence (https://raw.githubusercontent.com/open-webui/open-webui/main/LICENSE). **We must not bundle it as "our" UI; it is fine as a Market app with its branding.**
- **Price:** free below the threshold. **Love:** polish, speed of releases. **Complain:** licence change (UNVERIFIED sources; read the file).
- **Latest:** v0.13.5, 2026-11-25.

### 11. Jan
- **What it is:** Open-source desktop "ChatGPT replacement" running local models, plus cloud connectors. https://github.com/janhq/jan.
- **Who/money:** Menlo/Jan team; funding model UNVERIFIED.
- **Base/build:** App (Windows, macOS, Linux .deb/AppImage/Flathub).
- **Hardware:** NVIDIA, AMD, Intel Arc on Windows; macOS 13.6+.
- **Apps/extend:** MCP, assistants, local API at localhost:1337.
- **AI:** Local plus cloud (OpenAI, Anthropic, Mistral, Groq).
- **Offline:** "100% offline" claim; telemetry not stated (UNVERIFIED).
- **Security/privacy:** Local-first; no multi-user.
- **Community:** 46,499 stars. **Licence:** Apache-2.0 (README; GitHub shows NOASSERTION). **Price:** free.
- **Love:** open and simple. **Complain:** single-user desktop only (inferred from features).
- **Latest:** v0.8.8, 2026-10-28.

### 12. LocalAI
- **What it is:** Self-hosted, OpenAI/Anthropic-compatible AI server for text, vision, speech, images, video; runs on CPU or any GPU, including Jetson. https://github.com/mudler/LocalAI.
- **Who/money:** Individual maintainer with company backing (UNVERIFIED).
- **Base/build:** Container or binary; backends pulled per model.
- **Hardware:** NVIDIA CUDA 12/13 and Jetson, AMD ROCm, Intel, Apple Metal, Vulkan, CPU.
- **Apps/extend:** Agents, MCP, add-ons (Office, Sandbox, mail, calendar), distributed mode, Kubernetes.
- **AI:** Fully local, 80+ backends.
- **Offline:** Yes after downloads. **Security:** API keys; sandbox add-on.
- **Community:** 50,734 stars. **Licence:** MIT (name/logo reserved). **Price:** free.
- **Love:** runs anything everywhere. **Complain:** broad scope; not researched today (UNVERIFIED).
- **Latest:** v5.2.0, 2026-12-05. Note: it is the most "OS-like" of the app group (mail, calendar add-ons) and a likely Market app for us.

### 13. AnythingLLM
- **What it is:** All-in-one private document chat and agent app with built-in local engine; desktop or Docker. https://github.com/Mintplex-Labs/anything-llm.
- **Who/money:** Mintplex Labs; hosted/cloud and enterprise (UNVERIFIED).
- **Base/build:** Desktop app or Docker; multi-user and white-label only in Docker.
- **Hardware:** CPU or GPU.
- **Apps/extend:** Agent builder, MCP, scheduled tasks, many providers and vector DBs.
- **AI:** Built-in local LLM; cloud providers optional.
- **Offline:** Possible, but still contacts cdn.anythingllm.com for models and GitHub for some files.
- **Security/privacy:** PostHog anonymous telemetry on by default; opt out with `DISABLE_TELEMETRY=true` (README). Telemetry on by default conflicts with sovereignty.
- **Community:** 68,983 stars. **Licence:** MIT. **Price:** free self-hosted.
- **Love:** documents plus agents in one place. **Complain:** not researched (UNVERIFIED).
- **Latest:** v1.20.0, 2026-11-17.

### 14. Home Assistant (+ Voice, local LLM, Home Assistant OS)
- **What it is:** The leading open smart-home hub; Assist voice agent can hand questions to a local LLM (Ollama) or a cloud one. https://www.home-assistant.io/blog/2025/09/11/ai-in-home-assistant (2026-12-07).
- **Who/money:** Nabu Casa (its site says most profit goes to the foundation behind Home Assistant; exact ownership not stated there, UNVERIFIED); cloud subscription "Home Assistant Link" (formerly Home Assistant Cloud; price not on its page) and hardware (Voice Preview Edition).
- **Base/build:** Home Assistant OS is a Linux image (our earlier profile `home-assistant-os.md` covers update/rollback; not re-read here).
- **Hardware:** Pi, mini PCs, Green/Yellow boxes; Voice PE device (launched Dec 2024, https://home-assistant.io/voice-pe/).
- **Apps/extend:** Thousands of integrations, add-ons, HACS community.
- **AI:** Assist handles commands without AI first; LLM only for the rest; can be fully local ("without any data leaving your home", blog). The "Ollama integration is experimental" claim is NOT in that blog post: UNVERIFIED.
- **Offline:** Yes by design; cloud optional. **Security:** local-first.
- **Community:** home-assistant/core 92,767 stars (API). **Licence:** Apache-2.0. **Price:** free; cloud optional.
- **Love:** local control. **Complain:** local voice with small models is slow and flaky (https://community.home-assistant.io/t/please-help-voice-assistant-getting-progressively-slower-each-request/986100).
- **Latest:** 2026.12.0, 2026-12-02.

### 15. Puter (agent/browser "internet computer")
- **What it is:** A full desktop in a browser tab with an app store and AI; self-hostable. Earlier profile: `puter.md`.
- **Who/money:** Puter Technologies; paid hosted plans (earlier note: USD 10-100/month).
- **Base/build:** Runs on Docker; no OS image. **Hardware:** any Docker host with wildcard DNS.
- **Apps/extend:** Puter.js SDK, "user pays" model.
- **AI:** Cloud models through Puter.js; Ollama optional (earlier note).
- **Offline:** Self-host possible; not a design goal. **Security:** web app model.
- **Community:** 44,328 stars. **Licence:** AGPL-3.0. **Price:** free self-host.
- **Love:** polished desktop feel. **Complain:** not an OS; self-host needs wildcard DNS (earlier note).
- **Latest:** 26.11, 2026-11-02.

### 16. OpenClaw and Hermes Agent, and boxes built on them (ClawBox etc.)
- **What it is:** Open agent programs that act for you on chat apps; sold pre-installed on mini PCs and Jetson boxes. Details: `ai-boxes-clawbox.md` (ClawBox about EUR 549 per vendor-affiliated pages, Ubuntu 22.04 base per earlier note; the EUR 749 in the earlier note is not found on any page: UNVERIFIED, EUR 399 was a launch price, direct vendor page returned 403 on 2026-12-07).
- **Who/money:** OpenClaw Foundation (MIT); Nous Research (Hermes, MIT); box sellers earn on hardware and plans.
- **Base/build:** An app on a vendor Ubuntu; no signed A/B stack published (earlier note).
- **Hardware:** From Jetson Orin Nano 8 GB to any mini PC.
- **Apps/extend:** Skills marketplace (ClawHub).
- **AI:** Agent + local small or cloud models.
- **Offline:** Partly; cloud models common.
- **Security/privacy:** Serious record: 341 malicious ClawHub skills found by Koi Security of 2,857 audited; Palo Alto later reported 824 of 10,700+ (https://unit42.paloaltonetworks.com/openclaw-ai-supply-chain/, secondary: https://esecurityplanet.com/threats/hundreds-of-malicious-skills-found-in-openclaws-clawhub), CVE-2026-25253 one-click RCE (CVSS 8.8) fixed in 2026.1.29 per most sources (Broadcom says 2026.1.30; a related report was patched 2026.2.25), 135,000 exposed instances by SecurityScorecard (counts vary by source; secondary sources).
- **Community:** OpenClaw 395,783 stars; Hermes Agent 268,942 (GitHub API, 2026-12-07). Huge.
- **Licence:** MIT. **Price:** free software; boxes about EUR 549+ (vendor pages via search; UNVERIFIED, see above).
- **Love:** "an assistant that lives at home". **Complain:** security (above).
- **Latest:** OpenClaw v2026.12.4 (2026-12-07), Hermes v0.23.6 (2026-12-02). Hermes is already our legacy agent, so we sit on the same wave.

---

## Comparison table

| Competitor | Kind | Base | Rollback / signed image | Local AI shipped | Offline, no account | Licence | Price (read 2026-12-07) | Stars | Threat |
|---|---|---|---|---|---|---|---|---|---|
| NVIDIA Jetson | Dev board | Ubuntu 24.04 (L4T) | not documented | Yes | Mostly | Mixed/proprietary | UNVERIFIED | n/a | 2 |
| DGX Spark | AI desktop | Ubuntu (DGX OS 7 (Ubuntu 24.04)) | no A/B | Yes | Mostly | Proprietary on Ubuntu | USD 4,699 | n/a | 3 |
| Apple | Consumer OS | macOS | sealed volume | Yes (small) | Apple ID | Proprietary | hardware | n/a | 3 |
| Windows Copilot+ | Consumer OS | Windows 11 | Windows servicing | Mixed | MS account | Proprietary | bundled | n/a | 2 |
| Olares / One | Home cloud OS + box | Ubuntu/Debian host | none (our teardown) | Yes | Claimed | AGPL-3.0 | USD 4,999 | 5.4k | 4 |
| Tiiny Pocket Lab | AI appliance | UNVERIFIED | UNVERIFIED | Yes (claim) | Claimed | UNVERIFIED | USD 1,299-1,399 | n/a | 2 |
| Framework / AMD Halo | PC hardware | Fedora / Debian-heritage | n/a | Via apps | Yes | Open distros | USD 3,449-3,999 | n/a | 2 |
| Ollama | Runner | any OS | none | Yes | Yes | MIT | free | 189k | 4 |
| LM Studio | Runner | any OS | none | Yes | Yes | Proprietary app | free | 5.5k (CLI) | 2 |
| Open WebUI | Chat UI | Docker | none | no (UI) | Yes | Custom, branding | free | 160k | 3 |
| Jan | Desktop app | any OS | none | Yes | Yes | Apache-2.0 | free | 46k | 1 |
| LocalAI | AI server | container | none | Yes | Yes | MIT | free | 51k | 3 |
| AnythingLLM | App | Desktop/Docker | none | Yes | Mostly (telemetry) | MIT | free | 69k | 2 |
| Home Assistant + LLM | Smart home | HA OS | HA OS (see earlier file) | Optional | Yes | Apache-2.0 | free | 93k | 3 |
| Puter | Browser desktop | Docker | none | Cloud-first | Weak | AGPL-3.0 | free/paid | 44k | 1 |
| OpenClaw / ClawBox | Agent boxes | Ubuntu | not published | Small | Partly | MIT | EUR 549+ (UNVERIFIED) | 396k / 269k | 3 |

## Threat ratings (0-5) and why

| Competitor | Rating | One-line reason |
|---|---|---|
| Olares / One | 4 | Same architecture (k3s + Market + gateway) and a shipping box, but weaker update safety and a 4,999 price. |
| Ollama | 4 | Every user already has it; it makes "local AI" a commodity and sets the default expectation. |
| DGX Spark | 3 | Sets the bar for local-model size, but expensive, flaky and developer-only. |
| Apple | 3 | Best quiet home AI box today, but closed and Apple-account bound. |
| Home Assistant + LLM | 3 | Owns the home and voice; users will ask "why not HA?" for the family box. |
| Open WebUI | 3 | The default front end; its licence prevents us from re-badging it. |
| LocalAI | 3 | Broadest hardware and already ships mail/calendar-like add-ons. |
| OpenClaw/ClawBox boxes | 3 | Huge community and an entire box category, but unsafe by default. |
| Jetson, Windows, Tiiny, Framework/AMD, LM Studio, AnythingLLM | 2 | Real in their niche; none covers OS + Market + approval. |
| Jan, Puter | 1 | Single-app or browser-only. |

## Patterns worth taking

| Pattern | Source | How we use it (copy ideas, never code) |
|---|---|---|
| Local model gateway that any app calls | Olares model gateway (teardown); LocalAI OpenAI/Anthropic-compatible API | Expose one local `/v1` endpoint through our gateway so Market apps share models. |
| Assist-first, LLM-fallback | Home Assistant blog (confirmed 2026-12-07: "Assist will handle commands first") | Cheap local rules first, model only for the rest: saves power on old hardware. |
| Per-device model assignment | Home Assistant blog | Different model per room, phone or role. |
| "Model gallery" + OCI/Hugging Face loading | LocalAI README | Model Manager (issue #371/#240) should accept both. |
| Backends pulled only when needed | LocalAI README | Keeps the base image small. |
| Pin and test agent releases | ClawBox (earlier note) | Hermes/OpenClaw as Market apps pinned per OneMind release. |
| One-command start | Ollama | The `onemind` CLI should have one-line model install. |
| Tiered "your own box in a pocket" price anchor | Tiiny (USD 1,299-1,399, unverified shipping) | Positions the cheap tier. |
| Clustering boxes | DGX Spark (up to four) | Matches our "fabric" idea. |
| Telemetry opt-out stated clearly | AnythingLLM README | Do the reverse: off by default and say so. |

## Where OneMind is already stronger (checked in repo)

Evidence: `docs/DECISIONS.md`, the `docs/leap/STATUS.md` merged-PR table (generated 2026-11-21) and the newer `docs/leap/ALPHA-CHECKLIST.md` (2026-12-02), plus code in `os/`, `core/`, `internal/` checked 2026-12-07. Code existing in the repo is not the same as shipped and tested on hardware.

| Claim | Evidence in repo |
|---|---|
| Debian 13 signed-image path with RAUC A/B and health-gated rollback | PR #10 merged 2026-11-12 (OS image build, RAUC, health gate, QEMU battery). The real-key release is NOT done yet (ceremony pending). |
| Verified OS updater (TUF) with policy and pre-update snapshot | PR #15 merged. Olares and NVIDIA do not document this in what I read (not exhaustively checked). The TUF root is still not created (ceremony pending), so "verified" is by design, not yet by a signed release. |
| AI never acts without owner approval; audit chain | PR #9 gateway v0 (owner-only approvals, ledger, audit chain) and D-series rule. I did not find an equivalent in the rivals' public docs, but I have not audited them: treat "none has it" as UNVERIFIED. Code exists in `core/onemind_core/approvals`. |
| App scan gate and agent principals | PRs #24, #25 merged (note: 4 of 9 seed apps failed their scan at that time). |
| Samba file sharing in the image | D-017 plus unit files `onemind-smb.service` and `onemind-wsdd2.service` in `os/rootfs`. Not shown working on hardware. |
| Sovereign by design (no account, owner keys) | D-010/D-031 are plans; keys not yet issued. This is a design claim, not yet a shipped fact. |

I did not claim offline map, phone app or TAK as advantages: STATUS.md predates them and the founder's notes list the map twin and others as "not built". Code for mesh and TAK (`cmd/onemind-meshd`, `internal/cot`) exists in the repo but is not proven shipped.

## Where they are ahead of us

- **Reach and mind-share:** Ollama 189k stars, Open WebUI 160k, OpenClaw 396k versus our small audience.
- **Real shipped boxes** with prices and warranty: Olares One (shipping, 2-year warranty), DGX Spark, ClawBox.
- **Model quality out of the box:** Apple's integrated model; NVIDIA's NIM and playbooks.
- **Polish of the AI chat experience:** Open WebUI, LM Studio.
- **Smart-home depth and voice:** Home Assistant.
- **Hardware partnerships:** NVIDIA, AMD, Framework have chip-maker backing.
- **We have not yet produced a signed public release** (ceremony pending), so rollback and signing are claims until it ships.

## What to watch next year

1. Whether Olares adds A/B images or signed updates (would remove our main edge).
2. AMD's Debian-heritage developer distro: name, version, upstreaming (it validates Debian and may become a competitor or an ally).
3. DGX OS 8 (Ubuntu 26.04) and Jetson Thor rollouts; whether NVIDIA ships an image-based, rollback-capable OS.
4. Memory prices: if they stay high, "runs on old machines" becomes our headline.
5. Open WebUI licence and Ollama cloud direction (drift away from local-first).
6. Agent supply-chain attacks (ClawHub) and any regulation that follows.
7. Tiiny actual shipping and independent benchmarks.
8. Apple's M5/M6 Mac minis (one unconfirmed press item) and Apple opening its server model.

## Not verified today (summary)

Apple macOS version, Windows Recall privacy details, Jetson kit prices and signing, Tiiny base OS/licence/ship date, DGX OS version actually on Spark, AMD distro name, LM Studio last release, Ollama cloud pricing, Olares independent user complaints, Jan telemetry.

Fact-check 2026-12-07: 26 claims re-checked, 14 corrected.
