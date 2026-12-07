# Area report: AI and LLM on Debian 13 (trixie)

Written 2026-12-07 from the shared Debian index (trixie, trixie-backports, forky) plus a read of this repo. Sizes are
"Installed-Size" in MB from the index, direct packages only (dependencies not counted unless a row says so). Licences
were read from each package's Debian copyright file (sources.debian.org) unless marked UNVERIFIED. This is research, not
legal advice. A "kit" is a named set of packages a person can add. A "sysext" is a systemd-sysext, a signed overlay that
adds files to the read-only image without touching it.

## (a) Answer first: what Debian 13 gives us here

1. **The building blocks are in Debian 13, the finished LLM engines are not.** PyTorch, ONNX Runtime, scikit-learn, FAISS,
   OpenCV, Tesseract, eSpeak NG, Jupyter and the open GPU stacks (Mesa Vulkan, OpenCL, AMD ROCm) are all `main`.
2. **llama.cpp, whisper.cpp and Hugging Face transformers are NOT in trixie.** They are in forky (Debian 14) only;
   trixie-backports has only their shared tensor library `libggml` (CPU, BLAS, RPC and Vulkan backends; the HIP backend is forky only), not the programs.
3. **Ollama, vLLM, Piper and Vosk are not in Debian at all.** Today we run Ollama and whisper.cpp as pinned containers;
   that stays right until Debian 14 or a backport lands (the repo's own `os/versions.lock.yaml` plans this swap).
4. **NVIDIA is never free software.** Driver 550 and CUDA 12.4 are `non-free`; the GPU board already handles this as an
   opt-in image. AMD (ROCm 5.7/6.1 libs) and Intel/AMD Vulkan are `main` and need no closed code.
5. **Debian ships no model weights** (no LLM, no speech model beyond tiny old ones). Models stay a signed, hashed download
   or an offline pack with a licence check (`core/onemind_core/legacy/modelkit.py`, `os/update/licence-gate.py`).

## (b) Add to the base image (small, universally useful)

Our image today has none of these (checked with `q.py show`, "in our image: no"), except `espeak-ng` and `vainfo`/`mesa-va-drivers`.
They help every box, GPU or not: they let the OS see what AI hardware the box has and read text off a photo or QR code.

| Package | Version | Component | Size MB | Licence | What it gives a OneMind box |
|---|---|---|---|---|---|
| libvulkan1 | 1.4.309.0-1 | main | 0.54 | Apache-2.0 / MIT (Vulkan loader; read from Debian copyright) | Lets any app talk to the GPU through Vulkan |
| vulkan-tools | 1.4.304.0+dfsg1-1 | main | 1.57 | MIT / Apache-2.0 | `vulkaninfo`: proves the GPU works, feeds a "hardware" card |
| ocl-icd-libopencl1 | 2.3.3-1 | main | 0.16 | BSD-2-Clause / Apache-2.0 | The OpenCL "door" GPU compute programs open |
| clinfo | 3.0.25.02.14-1 | main | 0.19 | GPL-3.0+ (CC0 for parts) | Lists OpenCL devices; a one-line GPU check for diagnostics |
| nvtop | 3.2.0-1 | main | 0.22 | GPL-3.0-or-later | Live GPU load and memory for NVIDIA, AMD and Intel (`onemindd` can read the same numbers) |
| zbar-tools | 0.23.93-8 | main | 0.10 | LGPL-2.1+ (read from Debian copyright) | Reads QR codes offline: pairing, kit codes, box codes from a camera |
| tesseract-ocr | 5.5.0-1+b1 | main | 2.23 | Apache-2.0 (+ MIT parts) | Offline OCR: search a scanned page, Files and Photos text search |
| tesseract-ocr-eng | 1:4.1.0-2 | main | 3.94 | Apache-2.0 (tesseract-lang copyright) | English text data for the above (other languages: `tesseract-ocr-<lang>`, 1 to 6 MB each) |

Total about 8.94 MB. `mesa-vulkan-drivers` (79.2 MB) is the Vulkan driver for AMD and Intel GPUs; put it in the **GPU Compute kit**, not
the base, because a headless server never needs it. Already there and correct: `espeak-ng` (GPL-3+, offline spoken alerts, `onemind say`).

## (c) Kits for this area

Sizes come from `q.py size` (direct packages). "Plus deps" notes the big hidden pull.

| Kit | Packages | Installed MB | Licences | Delivery |
|---|---|---|---|---|
| **1. Local AI Core** (talk to a local model, search by meaning, small ML) | python3-numpy, python3-onnxruntime + libonnxruntime1.21, python3-safetensors, python3-sentencepiece + libsentencepiece0, python3-tiktoken, python3-ollama, python3-openai, python3-httpx, python3-pydantic, python3-hnswlib, python3-faiss, python3-sklearn + python3-sklearn-lib, sqlite3 (already in our base image), postgresql-17-pgvector | 122.71 | BSD-3, Apache-2.0, MIT, PostgreSQL (all `main`) | Signed tool pack (sysext) for the host; the same list also builds the Python layer of the gateway container |
| **2. Ears, Eyes and Voice** (offline speech, OCR, camera vision) | tesseract-ocr, libtesseract5, tesseract-ocr-eng, ocrmypdf, unpaper, python3-opencv, python3-pil, zbar-tools, facedetect, espeak-ng, flite, pocketsphinx + pocketsphinx-en-us, sox | 62.99 | Apache-2.0, BSD-3/Apache-2.0 (OpenCV), GPL-3+ (espeak-ng), GPL-2+/BSD (pocketsphinx), MPL-2.0 and GPL-3+ parts (ocrmypdf) | Offline pack (OCR, vision, pocketsphinx); `espeak-ng` stays in the base image |
| **3. GPU Compute** (any GPU, no closed code) | libvulkan1, vulkan-tools, mesa-vulkan-drivers, ocl-icd-libopencl1, clinfo, pocl-opencl-icd, rocm-opencl-icd, rocminfo, amd-smi, intel-gpu-tools, radeontop, nvtop | 101.43 | MIT, Apache-2.0, GPL-2/3 (tools), pocl Expat | Signed tool pack (sysext); `rocm-opencl-icd` and `amd-smi` only on AMD boxes. NVIDIA is NOT here (see the GPU board below) |
| **4. AI Workbench** (train, tinker, notebooks) | libtorch2.6, python3-torch, python3-torchvision, python3-torchaudio, jupyter-notebook, python3-ipykernel, python3-pandas, python3-scipy, python3-matplotlib, python3-nltk, debgpt, files-to-prompt | 493.10 (libtorch2.6 is 270.07 of it) | BSD-3, Apache-2.0, MIT, BSL-1.0, matplotlib licence + ANTIGRAIN (all `main`) | Offline pack or app container (Jupyter belongs in a container, not the host); CPU torch only |

**GPU board add-on (already exists as `x86_64-efi-nvidia`):** nvidia-driver 550.163.01-2, nvidia-smi, nvidia-kernel-dkms, nvidia-persistenced
(contrib), nvidia-cuda-toolkit 12.4.131 (195.56 MB). 267.83 MB, all `non-free` except persistenced. NVIDIA proprietary licence
(text not machine-read here, UNVERIFIED). Keep it a separate image, as the repo does.

Honest limits of the kit sizes: `q.py size` does not add dependencies. `python3-torch` needs `libtorch2.6` (counted in kit 4).
`pocl-opencl-icd` pulls an LLVM-based library (size not checked, UNVERIFIED). Real totals come from `apt-get -s install` in a build container.

## (d) Coming in Debian 14 (forky) or trixie-backports

| Item | Where | Version | Size MB | Why it matters |
|---|---|---|---|---|
| llama.cpp (+ tools, services, GGUF conversion) | forky | 1:1.1.0+dfsg-2 | tools 6.20, libllama1 14.04 | Native local LLM server, with `llama.cpp-services` systemd units: replaces our Ollama container for plain chat |
| whisper.cpp (+ tools) | forky | 1.9.6+dfsg-2 | tools 5.29, libwhisper1 0.77 | Native speech-to-text; the repo pins the same upstream version (v1.9.6) in a container |
| libggml (CPU, BLAS, RPC, **Vulkan** backends) | trixie-backports | libggml1 1.1.1-3~bpo13+1 | libggml1 15.91, Vulkan 41.38 | The engine under both programs; only the library is backported so far, no program. The HIP (AMD) backend is forky only (1493 MB) |
| python3-transformers, python3-huggingface-hub, python3-tokenizers, python3-accelerate, python3-gguf | forky | 5.12.1-2, 1.23.0-1, 0.23.1, 1.14.0-3, 1:1.1.0 | 44.92, 2.97, 6.05, 1.51, 0.90 | Run and convert Hugging Face models natively |
| ONNX Runtime 1.23 | forky | 1.23.2+dfsg-6.1 | 20.31 (lib) | Newer than trixie's 1.21 |
| llm (Simon Willison's CLI) | forky (main) | 0.37.1-1 | 0.63 | Trixie has 0.23-1 in `contrib`; forky moves it to `main` (the licence gate denies contrib) |
| intel-opencl-icd, libze-intel-gpu1 | forky | 26.27.39122.14-1 | 56.31, 60.02 | Intel GPU compute (OpenCL, Level Zero); trixie has none |
| postgresql-18-pgvector | forky | 0.8.7-1 | 0.73 | Vector search for PostgreSQL 18 (trixie has the PG 17 build, 0.8.0-1) |
| python3-pytesseract, python3-pyzbar, python3-sounddevice, python3-librosa | forky | 0.3.13, 0.1.9-3, 0.5.6-1, 1.0.1-1 | 0.05 to 1.16 | Python glue for OCR, QR, microphone and audio features |
| Mesa 26.1, Khronos OpenCL loader, `mesa-opencl-icd` | trixie-backports | 26.1.6-1~bpo13+1 | 128.53 (Vulkan), 44.08 (OpenCL) | Newer GPU drivers for new AMD/Intel chips; larger than trixie's 25.0.7 |
| ROCm podman/QEMU support | trixie-backports | 0.9.3~bpo13+1 | 0.03 to 0.05 | Pass an AMD GPU into containers and VMs |
| Agent tools: clnkr (coding agent, 14.74 MB), crumb (agent harness, 17.72 MB), corindo-cli, elpa-gptel | forky | 0.3.22-1, 1.5.2-1, 0.0.6-1, 0.9.9.6-1 | see names | Terminal agents; licences UNVERIFIED, review before any use |

Whether llama.cpp 1:1.1.0 builds on trixie (the repo says whisper.cpp needs glibc 2.43 and trixie has 2.41) is UNVERIFIED by me;
the repo's own claim is in `os/versions.lock.yaml`. Rebuilding forky's source against trixie-backports `libggml` is the path to test.

## (e) Not in Debian 13 (what people expect) and our path

| Expected | In Debian? | Our path |
|---|---|---|
| Ollama | Not in trixie, backports or forky (only the client `python3-ollama` 0.5.1-1) | Market container, offline GGUF model kit (exists). Later: llama.cpp-services natively |
| llama.cpp, whisper.cpp | forky only | Container now (whisper pinned); native on Debian 14 or after a backport; a source rebuild is the in-between |
| vLLM, TGI, LM Studio, Jan | Not in index | Container only, and only on GPU boxes; not for the base |
| Hugging Face `transformers`, `datasets`, `peft`, `trl`, `diffusers`, `timm`, `sentence-transformers`, `bitsandbytes` | transformers/hub/tokenizers/accelerate in forky; the rest none | Workbench container with a vendor wheel mirror (PyPI, open licences, hashes pinned); native when forky lands |
| Whisper (Python), faster-whisper, CTranslate2 | None | whisper.cpp is the sovereign choice; skip the Python ones |
| Piper, Coqui, Mimic3 TTS | None (the Debian names are traps, see (f)) | Keep `espeak-ng` for alerts; Piper voices via container or vendor binary with the voice licence checked |
| Vosk, Kaldi | None | `pocketsphinx` (old, English-first) native; whisper.cpp for quality |
| TensorFlow, Keras, JAX, TFLite runtime | None in trixie (libtensorflow-lite in forky only) | Container; ONNX Runtime and PyTorch cover most needs natively |
| LangChain, LiteLLM, MCP SDK, Anthropic SDK, ChromaDB, Qdrant, LanceDB, DuckDB (python), sqlite-vec | No python3-duckdb or sqlite-vec anywhere; the `duckdb` CLI (285 MB) is in forky only | `pgvector` (PG 17 native) and `python3-faiss`/`python3-hnswlib` cover vectors; MCP and the provider layer are our own code in `core/` already |
| JupyterLab (the Python server) | `jupyterlab` is Node modules only; `jupyter-notebook` is 6.4.13 (old, forky 7.4.7) | Jupyter app container |
| NVIDIA Container Toolkit, cuDNN | Not in Debian (`nvidia-cudnn` is a contrib installer script) | Already handled: NVIDIA repo, sha256-pinned (`gpu/toolkit.txt`) |
| OpenVINO, EasyOCR, PaddleOCR | None | Tesseract native; others by container if ever asked |
| OpenAI/Anthropic cloud | Client libs exist (`python3-openai` 1.69.0-1) | Sovereign rule: the lib is fine, the cloud call is the owner's key and choice |

## (f) Name traps

| Name | What Debian's package really is | Right choice |
|---|---|---|
| piper (0.8-1) | Gaming-mouse configuration tool (GTK). Already flagged in `packages-debian.txt` | Not speech. Use espeak-ng |
| python3-whisper (1.1.10-1) | Graphite's "whisper" time-series database engine | Not OpenAI Whisper. Use whisper.cpp |
| mimic (0.7.0+ds-2) | eBPF UDP-to-TCP obfuscator | Not the Mycroft voice |
| jupyterlab (4.0.11) | Only the Node.js modules (101 MB); no `jupyter-lab` command | Use a container |
| llm (0.23-1) | Simon Willison's LLM CLI, but in `contrib` on trixie | Wait for forky `main`, or container |
| elpa-llama (0.6.2-1) | An Emacs lambda helper, not an LLM | Ignore |
| python3-gtts, python3-pycsspeechtts | Wrappers that call Google/Microsoft speech clouds | Breaks the sovereign rule; never add |
| libtorch-cuda-*, python3-torch-cuda | CUDA build of torch, section `contrib`, 1.39 GB | GPU board only; denied by the licence gate as `contrib` |
| rhvoice-*, cuneiform | Voices and OCR in `non-free` | Skip |

## (g) Licence flags for this area

| Flag | Packages / things | Rule |
|---|---|---|
| non-free | nvidia-driver, nvidia-smi, nvidia-kernel-dkms, nvidia-cuda-toolkit, libmkl-* (Intel MKL), rhvoice-*, cuneiform, nvda2speechd | Only the opt-in GPU board; never the default image |
| contrib | llm (trixie), python3-torch-cuda, libtorch-cuda-*, python3-pycuda, nvidia-cudnn, nvidia-persistenced, mbrola | `licence-gate.py` denies `contrib`; use `main` equivalents |
| AGPL | None among the packages above | Upstream apps we run as containers (e.g. Open WebUI-style front ends) need their own check; never copy AGPL code into Apache code |
| GPL-3 | espeak-ng, clinfo, nvtop, sox (GPL-2+ with LGPL parts), ocrmypdf (GPL-3+ parts) | Fine to ship as separate programs; do not link them into our Apache code |
| Patent-encumbered codecs | `ffmpeg` (7.1.5) used to decode audio for speech | Outside this area, but decoding to WAV for whisper/Tesseract depends on it; ship Debian's build, no extra codecs |
| Model licences ("research only", community licences) | Llama, Gemma, many Hugging Face models | `licence-gate.py` already denies `llama` and `gemma` names; allow only Apache-2.0, MIT, BSD, CC0, CC-BY (exists in `modelkit.py`) |
| Weights not covered by Debian review | any GGUF/ONNX model | Pin sha256 and licence per file in the kit; Whisper (MIT), nomic-embed (Apache-2.0; UNVERIFIED) |
| Data files | pocketsphinx-en-us (BSD-style), tesseract data (Apache-2.0), dlib models (`libdlib-data`, 95 MB; licence UNVERIFIED) | Check per file |

## (h) How it plugs into OneMind

| OneMind part | What exists now | Native Debian piece | Front end needed |
|---|---|---|---|
| Legacy (AI assistant): `core/onemind_core/legacy/`, screen `legacy`, Settings > AI | Default provider is Anthropic through the owner's API key; Ollama adapter for on-box models | Kit 1 for the client libraries; llama.cpp-services from Debian 14 for a fully offline default | Settings > AI "Where does the model run": cloud key or this box, with a plain "works offline" label |
| Model Manager (#371/#240, founder vision) | `legacy/modelkit.py` loads hashed GGUF files into Ollama | Kit 1 (`python3-safetensors`, `-sentencepiece`, `-gguf` in forky); licence-gate as the door | A Models screen: list, size, licence badge, hash check, load/unload |
| Voice commands and Recorder: `routers/voice.py`, `dictation.py`, `recorder.py` | whisper.cpp v1.9.6 container, models pinned in `os/versions.lock.yaml` | whisper.cpp-tools (forky) when available | Mic button state, language and model picker; no new engine |
| Spoken alerts: `onemind say` | `espeak-ng` in base, played through PipeWire | Already native | Voice and speed setting; "test voice" button |
| Search by meaning: `search/embed.py` | Embeddings via local Ollama (`nomic`), re-rank only | Kit 1: `python3-faiss`, `python3-hnswlib`, `postgresql-17-pgvector` for an index that survives restarts | Search screen shows "meaning search: on/off" and index size |
| Files, Photos, Library OCR | None | Base `tesseract-ocr`, kit 2 `ocrmypdf` (searchable PDFs, same offline rule) | A "make searchable" action on a file, with progress |
| Cameras / Frigate | Frigate app container | Kit 2 `python3-opencv`, `facedetect` for simple checks; Frigate does the heavy detection | Cameras screen: detection on/off per camera (AI observes only, never actuates) |
| GPU: `core/onemind_core/gpufit.py`, `x86_64-efi-nvidia` board, Ollama `manifests-gpu` | Refuses GPU apps on a box with no GPU; `onemindd` heartbeat carries `gpu` | Kit 3 tools (`clinfo`, `vulkaninfo`, `nvtop`) give vendor-neutral facts; AMD and Intel need no closed code | A Hardware card: GPU model, memory, driver, "AI ready" yes/no; fixes the open follow-up "report GPU memory" |
| Apps and Market: Ollama, AnythingLLM, LibreChat, library-chat, LibreTranslate, Hermes | Containers | Kit 4 Jupyter as a Market app | Market "AI" category with the licence and GPU needs shown |
| Package manager: how we add and track all this | Debian packages pinned by snapshot date; sysext not built yet | Kits as signed sysext packs listed in a catalog, each with source, version, licence, size | Settings > Add-ons: install, remove, roll back, with the licence shown before install |

AI safety stays as is: these pieces only read, transcribe, search and answer. Nothing here moves a motor, opens a lock or sends a physical command; that still needs a person's approval.

## (i) Five ordered next steps

1. **Add the 8 base packages from (b)** (about 8.94 MB) to `os/boards/x86_64-efi/packages-debian.txt` with a licence row each, and run the first-boot check so `clinfo`/`vulkaninfo` appear in diagnostics. Smallest shippable step.
2. **Build the "Hardware" card and report GPU memory** from `onemindd` using `nvtop`/`clinfo` facts, closing the S-5 follow-up. This makes `gpufit` enforce `minMemoryMb`.
3. **Prove the sysext delivery with Kit 3 (GPU Compute)** on the R530 lab first (no closed code, easy to roll back), then the live ring. Same signed-pack path then carries Kits 1, 2 and 4.
4. **Test the native-engine swap in the lab:** rebuild forky's `llama.cpp` and `whisper.cpp` against trixie-backports `libggml` 1.1.1 on a CI VM. If it builds and passes the Recorder tests, replace the whisper container; if not, wait for Debian 14. Record the result in `deploy/engines.yaml`.
5. **Write the Model Manager licence and hash screen** (Models in the dashboard) on top of `modelkit.py` and `licence-gate.py`, so any model, speech, vision or LLM, enters through one door. Ask Zeus to decide: should Legacy default to the cloud key (current) or to a local model once llama.cpp is native?

Checked against the Debian 13 index: 72 packages checked, 7 corrected.
