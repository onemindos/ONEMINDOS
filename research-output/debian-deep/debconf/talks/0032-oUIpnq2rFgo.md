<!-- SPDX-License-Identifier: Apache-2.0 -->
# apt install lucie --from-source: LUCIE, the fully "Libre LLM" you can build, hack and trust!

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=oUIpnq2rFgo |
| Event and speaker | DebConf25 (the archive link names it). Speaker: Michel-Marie Maudet, general manager of Linagora (a French open source company) and part of the OpenLLM France community |
| Length | 46 minutes |
| Area | ai |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a good argument for "open data, not just open weights" and a candidate model, but the demo is a Docker/Ollama setup, not a Debian-native path |

## The answer first

The talk presents Lucie, a small language model from a French community that publishes not only the model but also its full training data and training method.
The speaker's point: "open weights" (you get the finished model file) is not the same as "open source" (you can rebuild it from the data). Only the second gives real independence.
The demo is a quick local AI stack on a Debian 12 cloud VM with an NVIDIA GPU, using Docker containers and Ollama. It does not use Debian packages for the AI parts.
For OneMind the useful thing is a licence and trust rule for our Market: label each model as "fully open (data published)" or "open weights only", and consider Lucie as a fully-open option for French and other European languages.

## What the talk says

- [00:37] The speaker runs Linagora (founded 2000) and helped start OpenLLM France in 2023, now OpenLLM Europe, with over 1,300 people on its chat server and about 100 doing daily work. He frames generative AI as an ethical and political question, not just a technical one.
- [02:28] Quick poll: about ten people in the room had used ChatGPT or Claude in the last day; a smaller but growing group runs local models with tools like Ollama, LM Studio or vLLM (programs that run AI models on your own machine).
- [04:30] Problem: under 10% of large language models are built in Europe, and most are trained mostly on English. He says Llama 2's training data was under 1% French and German.
- [05:44] Side-by-side answers from Lucie and a Meta Llama model: Lucie gave a fuller description of Africa and a less gender-biased completion of a "nurse and doctor" sentence. He argues bias matters once AI enters business processes.
- [09:21] Goal: a fully (100%) open source model. Open-weight models (Meta, Mistral, DeepSeek) do not publish their training data, so nobody can rebuild them. Lucie's data covers French, English, Spanish, Italian and German.
- [10:29] They build small models (he defines small as under 24 billion parameters, the numbers inside the model) that run on one server you can rent in Europe. They focus on language skill and add knowledge on top with retrieval (RAG: the model looks up your documents before answering; the transcript heard it as "high technology", UNCERTAIN).
- [11:08] Only text and voice models can be fully open today; there are not enough open training sets for images or video. He claims Llama 4 cannot be used in the EU because of GDPR and the AI Act.
- [15:08] His definition of truly open AI: a licence with no restrictions, transparent tooling and training process, and published training data. On their model hub, the dataset is downloaded about 25 times more than the model.
- [17:17] Open data makes the model auditable: if it outputs personal data, you can trace the source in the dataset and fix it. They are funded by the French government and want to hand everything to a European foundation.
- [21:29] He notes that many GPU cloud providers offer Ubuntu images, while OVH offers Debian VMs with GPUs.
- [22:13] Demo on a Debian 12 VM at OVH (public cloud on OpenStack) with an NVIDIA L4 GPU (24 GB memory). The hard part is the GPU driver and CUDA (NVIDIA's computing toolkit); after that a ready-made collection of Docker containers gives Ollama, Open WebUI (a chat web page), a vector database for RAG, SearXNG (a meta search engine) and Caddy (a web server that handles HTTPS).
- [20:09] Quantization (compressing a model) loses only a little quality; with Q4 compression a 32-billion-parameter DeepSeek model fits on one consumer GPU. Very small models (Mistral 7B) can run on CPU only, slowly [25:06]. In the demo Lucie downloads as about 4.8 GB in Ollama [27:22].
- [29:32] Shell-GPT demo: ask a model questions in the terminal, explain a regular expression, or turn plain words into a shell command. The model behind it was Qwen 2.5, which can also describe images.
- [32:35] Training data: about 10 months collecting; 3.1 trillion tokens (word pieces), of which about 600 billion they collected themselves, plus filtered and de-duplicated public sets such as Common Crawl and RedPajama. About 40% French [36:07].
- [34:27] Trained on the Jean Zay public supercomputer (about 1,400 H100 GPUs). Training a 7-billion-parameter model took about 600,000 GPU hours, around four months on 512 GPUs [38:08]; he cites roughly 30 tonnes of CO2 for the training [39:19]. Training is locked to NVIDIA hardware [38:49].
- [36:50] They trained their own tokenizer (the step that splits text into pieces); he says non-English requests to a big English-first API cost 10 to 30 percent more.
- [40:26] He admits Lucie scores low on maths and reasoning benchmarks and was criticised in France; he distrusts benchmarks because models can be tuned to them. Version 2 training was to start in September, possibly 3B, 8B and 12-24B sizes, on about 5 trillion tokens [42:05].
- [43:14] They also released an open RAG tool, usable with any model, with an interface compatible with the OpenAI API.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Label every Market model as "open data + open weights" or "open weights only", with its licence | Take | Market, licence tracking (next to DFSG/AGPL flags) | The talk's core point; it matches how we already flag software licences (our note) |
| Offer Lucie as a fully-open model choice, in GGUF form for llama.cpp | Watch | Local AI (llama.cpp route), Market model packs | Fully open and European-language strong, but weak at reasoning by the speaker's own account; the GGUF/llama.cpp part is our note, the talk used Ollama |
| Keep GPU driver and CUDA setup out of the base image; ship it as a hardware kit | Adapt | Kits / non-free firmware handling | He calls the driver the hardest step; NVIDIA CUDA is non-free (our note) |
| Do not copy the Docker-collection approach for the core AI stack | Not for us | Local AI | House rule: Debian-native first; our plan rebuilds Debian's own llama.cpp source on trixie, with containers only until then |
| Size the hardware advice by quantization level (Q4 etc.) | Take | Market model page, hardware guide | Lets owners of old PCs and Pi 5 pick a model that fits their memory |
| Turn plain words into a shell command | Watch | Capability gateway | Nice for the CLI, but must go through human approval before it runs anything (our note) |

## Debian packages, tools and commands named

- Debian 12 "bookworm" — the OS on the demo VM — stated
- NVIDIA driver and CUDA — GPU driver and computing toolkit — installed on Debian in the demo; packaging route not stated
- Ollama — runs local models; "ollama run <model>" — used in a Docker container; the talk does not say it is in Debian
- Open WebUI — chat web interface for local models — container
- SearXNG — meta search engine — container
- Caddy — web server with automatic HTTPS — container
- shell-gpt — ask a model from the terminal — the talk does not say it is in Debian
- LM Studio, vLLM — other local model runners — named only
- Docker — containers for the whole demo stack
- Models named: Lucie (7B), Llama 2 / 3 / 3.1 / 4, Mistral 7B, DeepSeek (32B), Qwen 2.5
- Datasets named: Common Crawl, RedPajama

## Open questions and things to verify

- The transcript once says Lucie is "70 billion" parameters but elsewhere 7 billion; 7B is the consistent figure (the 70 is likely a speech-to-text slip, UNCERTAIN).
- The author of the Docker collection was heard as "Melin" (UNCERTAIN); the name of their RAG tool is not stated clearly.
- Lucie's exact licence is not stated in the talk; verify before listing it in the Market (our note).
- The Llama 4 "cannot be used in the EU" claim is the speaker's; check the actual licence terms before repeating it.
- Version 2 sizes and dates were plans at the time; check what was actually released.
- (our note) Our plan says llama.cpp is only in Debian 14 and we rebuild it for trixie; confirm Lucie runs on that build in GGUF form.

## One line from the talk

"It's better to precise that it's open weight model."
