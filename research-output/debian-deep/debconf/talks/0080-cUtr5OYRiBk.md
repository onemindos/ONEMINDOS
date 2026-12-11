<!-- SPDX-License-Identifier: Apache-2.0 -->
# A retrieval-augmented-generation pipeline to help users query system-provided documentation

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=cUtr5OYRiBk |
| Event and speaker | DebConf25 (per the archive link in the transcript header); two speakers, announced as "Zolkin and Gunnar" (names UNCERTAIN, caption errors) |
| Length | 23 min |
| Area | ai |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — lowered from 3: a CPU-friendly, offline way to find the right manual page, but a weak proof of concept (best score 0.67), not packaged, and the licence question is open |

## The answer first
The speakers built a proof of concept that lets a user ask a plain-language question and get pointed to the right manual page, using small models that run on an ordinary CPU with no network. It fits OneMind's offline, local-AI direction as a "help me find the command" feature. It is not packaged and Debian has not decided if such models are allowed in the archive.

## What the talk says
- [01:41] Problem: manual pages are terse and hard for newcomers to discover, and Debian has over 50,000 packages, so people do not know a page exists if the package is not installed.
- [04:29] Goals: everything works locally, without the network and without sending user data, with a small install and no strong GPU. They note Red Hat has a similar helper in its version 10 release (untested by them) and Microsoft has something in PowerShell [03:57].
- [06:10] They use retrieval-augmented generation (RAG: find the relevant text first, then optionally let a language model phrase the answer). They chose to do only the retrieval part, and skip the answer-writing, because they are still undecided whether it adds value [06:29].
- [08:23] Scope: only section 1 manual pages (user commands), about 34,000 pages, roughly a quarter of all pages. Pages are cut into chunks.
- [11:22] No training data existed, so they used GPT to write sample questions for a 1 percent sample of chunks, giving question and chunk pairs.
- [12:42] They fine-tuned small open models (T5 small, MiniLM, BGE small English, multilingual E5 small) that fit on a CPU. Training was light and ran on an old NVIDIA card [15:40].
- [17:42] Embedded chunks go into a vector store (a search index by meaning); a question is embedded and nearest chunks are returned. The best model (T5 small) reached an area-under-curve score of 0.67; they stress the training was tiny and can be improved [19:08]. The distance score is a poor confidence measure [20:07].
- [03:10] The aim is to suggest which packages and documents help with a goal, even for packages the user has not installed, across all of Debian [02:23].
- [21:14] They have no plan to put it in the Debian archive: Debian has not decided whether pre-trained models from model hubs meet its free software rules, and answers are still often wrong [21:30]. They hope to host it as an online service and to publish the models.

## What OneMind should do with it
| Action | Verdict | Which part of our OS | Why |
|---|---|---|---|
| Consider a local "find the right command or doc" search over Debian man pages and our own docs, retrieval only, no generated answers | Adapt | Local AI (llama.cpp route), capability gateway | Retrieval without generation shows sources and nothing acts without approval (our note) |
| Track Debian's open question on whether pre-trained models are free enough for the archive | Watch | Licence tracking (DFSG), model packaging | Affects whether models can ship as .deb or must be a signed kit |
| Use small CPU-friendly embedding models if we build this | Watch | Local AI on old PCs and Pi | Their models run without a GPU, matching our old-hardware targets |

## Debian packages, tools and commands named
- man pages (section 1, /usr/share/man/man1)
- T5-small, MiniLM, BGE-small, multilingual-E5-small (embedding models; not Debian packages)
- Hugging Face (model hosting), vector store, k-nearest-neighbour search, AdamW optimiser

## One line from the talk
"it still leads to too many false answers"
