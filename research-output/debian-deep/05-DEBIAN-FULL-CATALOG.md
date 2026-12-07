<!-- SPDX-License-Identifier: Apache-2.0 -->
# 05 · Debian 13 full catalog: every native package that could serve OneMind OS, by area

**Date:** 2026-12-07 · **Debian checked:** 13.8 "trixie" (Release file dated 2026-11-21), plus `trixie-backports` and testing "forky" (Debian 14, not released) · **Scope:** read-only research; no code changed; robotics is listed as a catalog only (robotics build work is parked by founder rule) · **Ties to:** D-007 (Debian 13 is the shipping base) and the founder rule of 2026-12-06 (use the Debian package when one exists) · **Replaces the guesses in:** `01-DEBIAN-NATIVE-GAPS.md`

## The answer first

**Yes, we were missing a lot, and robotics is the biggest surprise.** Walking Debian's own package index (not memory) finds **69,912 packages in trixie**; our image names 218 and pulls in about 1,050 through dependencies. In the 16 areas below, **up to about 2,970 trixie packages (counting libraries and headers; areas overlap) exist that we do not ship**. Counts by area are in the table that follows.

1. **Debian 13 has a whole robot stack, and it is ROS 1, not ROS 2.** The `ros-desktop-full` metapackage (329 packages, about 1.0 GB installed) gives ROS Noetic: `rospy` 1.17, RViz, TF, bag recording, camera and point-cloud tools. ROS 2 itself is not there, only its build plumbing (`colcon`, `ament`, `rosidl`, Cyclone DDS, Fast DDS, `python3-rosbags`). There is no Gazebo, no MoveIt, no Nav2, no MAVLink tools, no RealSense. **And ROS 1 is shrinking in Debian 14:** testing keeps 37 of the 69 `ros-*` names and drops the metapackages and RViz.
2. **The local-AI client side has more than report 01 listed.** `llm` 0.23-1 (contrib), `python3-torch` 2.6, `python3-onnxruntime` 1.21, `python3-faiss`, `python3-openai`, `python3-ollama`, Tesseract, Jupyter, and NVIDIA CUDA 12.4 / ROCm pieces are all in trixie. The model **servers** are not: `llama.cpp`, `whisper.cpp`, `python3-transformers`, `python3-tokenizers`, `python3-huggingface-hub` are testing-only; `ollama`, `vosk`, `python3-dlib`, TensorFlow and JAX are nowhere in Debian.
3. **Radio is the best-covered area.** The Debian Hamradio team ships 209 packages: WSJT-X, JS8Call, fldigi, `pat` (Winlink), GNU Radio, GQRX, HackRF, `freedv`, `chirp`, satellites, plus `python3-meshtastic` (client only). Not in Debian 13: Reticulum, `cjdns`, `olsrd`, `dump1090`; SDR++ is backports-only and SDRangel is testing-only.
4. **Maps are complete offline:** QGIS, GDAL, PostGIS, `osm2pgsql`, `osmium-tool`, `tilemaker`, `tippecanoe`, `renderd`, `rtklib`, `opencpn`. Missing: `valhalla`, `graphhopper`, `nominatim`, `photon`, `martin`, `pmtiles`; `osrm-backend` is testing-only.
5. **IoT and field-bus basics are all there** (`mosquitto`, `can-utils`, `python3-pymodbus`, `i2c-tools`, `gpiod`, `esptool`, OPC UA, Zigbee and Bluetooth libraries) but the platforms people name are not: `home-assistant`, `zigbee2mqtt`, `node-red`, `esphome`, `platformio`.
6. **Desktop:** every terminal and compositor except Ghostty, WezTerm, Zellij, Helix, niri, river. Hyprland (0.55.2) is in `trixie-backports`, not trixie.
7. **Where the licence needs your decision:** NVIDIA CUDA/driver (non-free, plus contrib `python3-torch-cuda`), `rhvoice` voices (non-free), `llm` and `mbrola` and `zfs-dkms` (contrib). Everything else in the kits below is `main`.

| Area | Exist in trixie, not shipped (all) | of which tools and apps |
|---|---|---|
| AI and LLM | 132 | 120 |
| Robotics | 638 | 253 |
| Devices, IoT and home | 342 | 219 |
| Radio, mesh and off-grid | 254 | 198 |
| GPS, time and maps | 477 | 311 |
| Survival knowledge and offline content | 42 | 40 |
| Security and privacy | 71 | 70 |
| Storage, backup and filesystems | 72 | 72 |
| Networking and the server base | 89 | 88 |
| Desktop, terminals and customization | 97 | 97 |
| Developer workstation | 70 | 70 |
| Media, cameras and NVR | 181 | 178 |
| Energy and solar | 27 | 23 |
| Medical and emergency | 124 | 121 |
| Education and kids | 230 | 217 |
| Accessibility | 124 | 72 |

Counts mean: distinct binary packages that match the area by name family, by Debian team (Maintainer field), by my curated list or by a Debian Pure Blend task list, and that are neither named in `os/rootfs` nor a dependency of what we name. Areas overlap (a GPS package can count under both GPS and Radio), so the column does not add up to a unique total. The broad families (Python modules, Rust crates, Go libraries, fonts, dictionaries) are counted separately in each section, not here.

## What report 01 missed (and why)

**Cause for every row: report 01 was written from memory and web reading, then spot-checked, instead of walking Debian's package index.** Things it did get right and I did not repeat: `python3-onnxruntime`, `python3-faiss`, `python3-openai`, the hamradio GUI programs, QGIS and GDAL, `kiwix-tools`, `zim-tools`, `tilemaker`, `tippecanoe`, the "not in trixie" calls for `ollama`, `ghostty`, `zellij`, `tailscale`, and the `python3-whisper` / `piper` warnings (confirmed below). I grepped report 01 for each name; zero or incidental hits mean it missed it.

| Missed | What is really in trixie | Why it matters |
|---|---|---|
| `llm` | `llm` 0.23-1 (contrib); testing has 0.37.1-1 | The command-line LLM client the assistant could call; native and offline-friendly |
| All of ROS | 69 `ros-*` names, 28 `python3-ros*`, `rospy` 1.17.0+ds-2+b5, `rviz`, `catkin`, `colcon`, 99 ROS 2 plumbing packages | Robotics is a stated product goal; ROS 1 is native, ROS 2 is not |
| `science-robotics` | `science-robotics` 1.15 and `science-robotics-dev`, which list 45 and 48 packages (15 and 5 of them no longer exist in trixie) | Debian's own robotics task list; report 01 only named it in a list of blend names |
| `python3-open3d` | `python3-open3d` 0.19.0-3, `open3d-viewer`, `libopen3d-dev` | 3D point clouds for maps, scans, robots |
| `rtklib` | `rtklib` 2.4.3.b34+dfsg-1+b2, `rtklib-qt` | Centimetre-accurate GPS for the map and drone work |
| `mosquitto` | `mosquitto` 2.0.21-1 and `mosquitto-clients` | The standard MQTT broker for devices and sensors |
| CAN bus and Modbus | `can-utils` 2023.03-1, `python3-can`, `python3-pymodbus` 3.8.6-2, `mbpoll`, `libopen62541` (OPC UA), `libsnap7` (Siemens) | Vehicles, solar inverters, PLCs |
| Cameras | `libcamera-tools` 0.4.0-7, `python3-libcamera`, `v4l-utils` | Camera pipelines for the NVR and robots |
| Radio extras | `freedv` 1.8.11-1+b5, `codec2`, `python3-meshtastic` 2.6.0-1, `gtk-meshtastic-client`, `rtl-433`, `satdump` | Digital voice and LoRa-mesh control |
| Embedded toolchain | `kicad` 9.0.2+dfsg-1, `esptool`, `gpiod`, `i2c-tools`, `openocd`, `gcc-arm-none-eabi`, `sigrok-cli` | Hardware bring-up bench |
| ROS is shrinking in testing | 37 of 69 `ros-*` names survive in Debian 14 today; no `ros-base`, `rviz`, `colcon` there | Do not build on ROS 1 as a growing platform |

## Name traps (verified by reading each package's Description in the index)

| Name | What Debian's `trixie` package of that name really is | What people expect |
|---|---|---|
| `piper` 0.8-1 | GTK application to configure gaming devices | the Piper speech engine |
| `python3-whisper` 1.1.10-1 | database engine for fast, reliable fixed-sized databases | OpenAI Whisper speech-to-text |
| `ignition` 2.14.0+ds1-1+b19 | First boot installer and configuration tool | the Gazebo (Ignition) robot simulator |
| `sdf` 2.001+1-9 | Simple Document Parser | Simulation Description Format |
| `julius` 1.7.0+dfsg-3 | Re-implementation of the Caesar III engine | the Julius speech recognizer |
| `mimic` 0.7.0+ds-2 | eBPF UDP -> TCP obfuscator | Mycroft Mimic speech |
| `morse` 2.6-2 | training program about morse-code for aspiring radio hams | the MORSE robot simulator |
| `orca` 48.1-1+deb13u2 | Scriptable screen reader | a robotics tool (the science-robotics blend recommends it) |
| `rig` 1.11-1.2 | Random identity generator | radio rig control |
| `snap` 2013-11-29-11 | location of genes from DNA sequence with hidden markov model | Snap packages |
| `synapse` 0.2.99.4-4+b1 | semantic file launcher | the Matrix Synapse chat server |
| `tracker` 3.8.2-7 | metadata database and indexer (transitional package) | GNOME Tracker search |
| `playerctl` 2.4.1-3 | utility to control media players via MPRIS | the Player robot server |
| `python3-ollama` 0.5.1-1 | Library for interacting with the Ollama server and its AI models | the Ollama server |
| `python3-meshtastic` 2.6.0-1 | client shell for talking to Meshtastic devices | Meshtastic firmware or daemon |
| `libdlib-dev` 19.24.6+dfsg-1 | C++ toolkit for machine learning and computer vision - development | a `python3-dlib` module |
| `kiwix` 2.4.1-1.1+b1 | offline Wikipedia reader | the kiwix-serve web server |
| `rerun` 0.14.0-1 | tool to launch commands and restart them on filesystem changes | the Rerun.io robot and sensor data visualiser |

## Not in Debian 13 at all (checked against every trixie index)

| Expected name | In trixie? | Elsewhere in Debian | What to do |
|---|---|---|---|
| `ollama` | no | nowhere | Run `llama.cpp` from testing, or a container |
| `llama.cpp` | no | testing 1:1.1.0+dfsg-2 | Wait for Debian 14 or build the Debian source package |
| `whisper.cpp` | no | testing 1.9.6+dfsg-2 | Same |
| `python3-transformers` | no | testing 5.12.1-2 | Testing only |
| `python3-tokenizers` | no | testing 0.23.1+dfsg-2.1 | Testing only |
| `python3-huggingface-hub` | no | testing 1.23.0-1 | Testing only |
| `python3-anthropic` | no | nowhere | Use `python3-httpx` against the API, or a vendored wheel |
| `python3-dlib` | no | nowhere | Only `libdlib-dev` in trixie |
| `python3-tensorflow` | no | nowhere | Not packaged |
| `python3-jax` | no | nowhere | Not packaged |
| `vosk` | no | nowhere | Use `pocketsphinx` or whisper.cpp later |
| `piper-tts` | no | nowhere | Not packaged |
| `ros-humble-desktop` | no | nowhere | No ROS 2 distribution |
| `ros-jazzy-desktop` | no | nowhere | No ROS 2 distribution |
| `gazebo` | no | nowhere | No simulator in trixie |
| `moveit` | no | nowhere | Not packaged |
| `nav2` | no | nowhere | Not packaged |
| `python3-pymavlink` | no | testing 2.4.49-2+b1 | Drone link library, testing only |
| `mavproxy` | no | nowhere | Not packaged |
| `qgroundcontrol` | no | nowhere | Separate download |
| `librealsense2` | no | nowhere | Not packaged |
| `home-assistant` | no | nowhere | Run as a container/app |
| `zigbee2mqtt` | no | nowhere | Not packaged |
| `node-red` | no | nowhere | Not packaged |
| `esphome` | no | nowhere | Not packaged |
| `platformio-core` | no | nowhere | Not packaged |
| `meshtasticd` | no | nowhere | Client `python3-meshtastic` only |
| `reticulum` | no | nowhere | Not packaged |
| `cjdns` | no | nowhere | Not packaged |
| `tailscale` | no | nowhere | Vendor repository (our own mesh work) |
| `headscale` | no | nowhere | Own build |
| `k3s` | no | nowhere | Own fetch |
| `ghostty` | no | nowhere | Not packaged |
| `wezterm` | no | nowhere | Not packaged |
| `zellij` | no | nowhere | Not packaged |
| `helix` | no | nowhere | Not packaged |
| `niri` | no | nowhere | Not packaged |
| `hyprland` | no | backports 0.55.2+ds-1~bpo13+1, testing 0.57.2+ds-1 | Backports 0.55.2 |
| `jellyfin` | no | nowhere | Not packaged |
| `frigate` | no | nowhere | Not packaged |
| `grafana` | no | nowhere | Not packaged  |
| `vault` | no | nowhere | Not packaged |
| `terraform` | no | nowhere | Not packaged |
| `uv` | no | nowhere | Not packaged |
| `deno` | no | nowhere | Not packaged |
| `valhalla` | no | nowhere | Not packaged |
| `graphhopper` | no | nowhere | Not packaged |
| `nominatim` | no | nowhere | Not packaged |
| `martin` | no | nowhere | Not packaged |
| `pmtiles` | no | nowhere | Not packaged |
| `osrm-backend` | no | testing 26.5.0+dfsg1-4+b1 | Testing only |
| `kolibri` | no | nowhere | Not packaged |
| `duckdb` | no | testing 2.0.0+dfsg2-2 | Testing only |
| `nextcloud` | no | nowhere | Not packaged (only the desktop sync client) |
| `element-desktop` | no | nowhere | Not packaged |
| `matrix-synapse` | no | nowhere | Not packaged |

## How this was checked, and the limits

- **Fetched 2026-12-07 10:21 ET (15:21 UTC)** from `https://deb.debian.org/debian/dists/`: `trixie/{main,contrib,non-free,non-free-firmware}/binary-amd64/Packages.xz` (69,912 package names; arch-all packages included), `trixie-backports/{main,contrib,non-free}/binary-amd64/Packages.xz` (2,696 names), `forky/{main,contrib}/binary-amd64/Packages.xz` (71,245 names), and `trixie/Release`. I did not fetch forky `non-free` or backports `non-free-firmware`, so a package that moved to those shows as "absent from testing".
- **Parsed with a Python script** (fields Package, Version, Installed-Size, Section component, Maintainer, Depends, Recommends, Suggests, Description, Tag). Blend task lists are the Depends/Recommends/Suggests of the `science-*`, `med-*`, `hamradio-*`, `gis-*`, `education-*`, `junior-*`, `multimedia-*`, `astro-*`, `debichem-*` metapackages (all present; `ezgo` is not in trixie; `task-freedombox-blend` is, but I did not mine it). Team counts come from the Maintainer field.
- **What we ship** = every name in `os/rootfs/packages/debian-*.txt`, `networkmanager.txt`, `os/rootfs/firmware/debian-amd64.txt` and the board `packages-debian.txt` files (218 names; 217 are real package names and `fwupd-signed` is a virtual name provided by `fwupd-amd64-signed`), plus the dependency closure (first alternative of each Depends, 1,054 packages). That closure is an estimate: the image's real install list may differ by a few packages.
- **Kit sizes** (Suggested kits) add the packages we do not already have plus their Depends, first alternative, no Recommends, from `Installed-Size` (disk after install, not download).
- A package in testing may be removed or renamed later; backports versions are the newest at fetch time. Debian Go and Rust packages get limited security support (trixie release notes).

## The catalog by OneMind area

Each table lists packages that **exist in Debian 13 (trixie) and that OneMind OS does not install today** (neither named in `os/rootfs` nor pulled in as a dependency of something we name). Section: main = free, contrib = free but needs non-free pieces, non-free = restricted licence. Sizes are the index's `Installed-Size` (disk after install). "Coming next" compares with testing (forky = future Debian 14) and `trixie-backports`; `same` = same upstream version there.

### 2.1 AI and LLM

Debian 13 has the Python AI toolbox (PyTorch, ONNX Runtime, scikit-learn, FAISS, OpenAI and Ollama client libraries, OCR, speech synthesis) but not the model servers. `llama.cpp`, `whisper.cpp`, `transformers`, `tokenizers`, `huggingface-hub` and `accelerate` are in Debian testing (forky) only. There is no `ollama` server, no `vosk`, no `dlib` Python module and no TensorFlow or JAX in Debian 13.

**Count:** 132 packages in this area exist in trixie and are not shipped (120 are tools or applications; the rest are libraries, headers and docs). The tables show the most useful ones.

**Model clients and runtimes**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `llm` | 0.23-1 | contrib | 209 KB | command-line chat with any LLM, local or hosted, plus a Python library (contrib) | testing 0.37.1-1 |
| `python3-openai` | 1.69.0-1 | main | 2.5 MB | the OpenAI-style API client; the gateway can talk to any OpenAI-compatible local server with it | testing 3.6.0-1 |
| `python3-ollama` | 0.5.1-1 | main | 113 KB | client library for an Ollama server (the server itself is not in Debian) | testing 0.6.3-1 |
| `python3-torch` | 2.6.0+dfsg-7 | main | 65 MB | PyTorch for CPU, the main deep-learning engine | testing 2.14.1+dfsg-1+b1 |
| `python3-torch-cuda` | 2.6.0+dfsg-7+b1 | contrib | 65 MB | the same PyTorch built for NVIDIA GPUs (contrib, needs the non-free NVIDIA driver) | absent from testing today (removed or renamed) |

*Also in this group (20 more):* `python3-torchvision` 0.21.0-3 (main, 4.3 MB; image models and transforms for PyTorch); `python3-torchaudio` 2.6.0-1 (main, 2.5 MB; audio models and transforms for PyTorch); `python3-onnxruntime` 1.21.0+dfsg-1 (main, 20 MB; small, fast CPU inference for ONNX models; good for vision and speech without a GPU stack); `python3-onnx` 1.17.0-3+b1 (main, 6.8 MB; reads and writes ONNX model files); `onnxruntime-tools` 1.21.0+dfsg-1 (main, 27 KB; command-line tools for ONNX Runtime); `python3-safetensors` 0.5.2-1+b1 (main, 774 KB; safe model-weight file format used by Hugging Face); `python3-sentencepiece` 0.2.0-1+b3 (main, 374 KB; tokenizer used by many models); `python3-tiktoken` 0.9.0-1+b1 (main, 2.5 MB; fast tokenizer that counts tokens the way OpenAI models do); `python3-einops` 0.8.1-1 (main, 255 KB; tensor reshaping helper used by model code); `libtorch-dev` 2.6.0+dfsg-7 (main, 30 MB; C++ PyTorch for writing native AI services); `python3-sklearn` 1.4.2+dfsg-8 (main, 12 MB; classic machine learning (clustering, regression, anomaly detection)); `python3-xgboost` 3.0.0-1 (main, 707 KB; gradient-boosted trees, strong for tabular sensor data); `python3-nltk` 3.9.1-2 (main, 5.6 MB; classic language-processing toolkit); `python3-fasttext` 0.9.2+ds-8+b1 (main, 795 KB; fast text classification and language detection); `python3-langdetect` 1.0.9-4 (main, 2.2 MB; tells which language a text is in); `python3-rapidfuzz` 3.12.2+ds-1 (main, 12 MB; very fast fuzzy text matching); `python3-torch-ignite` 0.5.1-1 (main, 1.2 MB; training helpers for PyTorch); `python3-torch-scatter` 2.1.2-4 (main, 1.7 MB; graph and sparse operations for PyTorch); `python3-pyopencl` 2025.1-1 (main, 1.5 MB; run Python number-crunching on any OpenCL GPU or CPU); `python3-numba` 0.61.2+dfsg-1+deb13u1 (main, 12 MB; compiles Python maths to fast machine code).

**Vector and full-text search**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `python3-faiss` | 1.11.0-3 | main | 11 MB | similarity search over embeddings (memory for the assistant), CPU | testing 1.13.2-1+b3 |
| `postgresql-17-pgvector` | 0.8.0-1 | main | 700 KB | vector search inside PostgreSQL | testing renamed `postgresql-18-pgvector` 0.8.7-1 |
| `python3-xapian` | 1.4.29-1 | main | 3.2 MB | Xapian full-text search engine for Python | testing 1.4.32-1+b2 |
| `xapian-omega` | 1.4.29-1 | main | 1.2 MB | web search page and indexers for local documents | testing 1.4.32-1; backports 1.4.32-1~bpo13+1 |
| `recoll` | 1.43.0-1 | main | 18 KB | desktop full-text search of every document on the box | testing 1.43.16-1; backports 1.43.16-1~bpo13+1 |

*Also in this group (4 more):* `python3-whoosh` 2.7.4+git6-g9134ad92-10 (main, 1.7 MB; small pure-Python search index); `ripgrep` 14.1.1-1+b4 (main, 5.2 MB; very fast text search across files); `fzf` 0.60.3-1+b2 (main, 4.4 MB; fuzzy finder for the command line); `fd-find` 10.2.0-1+b5 (main, 3.4 MB; simple fast file finder).

**Speech in and out**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `flite` | 2.2-7 | main | 602 KB | tiny offline text-to-speech engine, runs on very small boards | same |
| `festival` | 1:2.5.0-11 | main | 2.6 MB | full offline speech synthesis with many voices | same |
| `mbrola` | 3.3+dfsg-9 | contrib | 330 KB | extra voice back-end for espeak-ng and festival (contrib) | same |
| `speech-dispatcher` | 0.12.0-5 | main | 28 MB | the standard Linux speech service that screen readers and apps call | testing 0.12.1-6; backports 0.12.1-6~bpo13+1 |
| `python3-speechd` | 0.12.0-5 | main | 141 KB | Python access to speech-dispatcher | testing 0.12.1-6; backports 0.12.1-6~bpo13+1 |

*Also in this group (6 more):* `pocketsphinx` 0.8+5prealpha+1-15+b4 (main, 125 KB; small offline speech recognition (older, command-style)); `python3-pyaudio` 0.2.13-1+b5 (main, 127 KB; record and play sound from Python); `sox` 14.4.2+git20190427-5+b3 (main, 216 KB; records, converts and filters audio from the command line); `libsox-fmt-all` 14.4.2+git20190427-5+b3 (main, 56 KB; all audio file formats for sox); `opus-tools` 0.2-1+b3 (main, 171 KB; encode and decode Opus voice audio); `rhvoice` 1.14.0-2 (non-free, 664 KB; extra natural-sounding voices (non-free licence)).

**Reading text from images and PDFs**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `tesseract-ocr` | 5.5.0-1+b1 | main | 2.2 MB | offline OCR engine (reads text from photos and scans) | testing 5.5.4-1 |
| `tesseract-ocr-eng` | 1:4.1.0-2 | main | 3.9 MB | English data for tesseract | same |
| `tesseract-ocr-all` | 5.5.0-1 | main | 40 KB | every OCR language for tesseract | testing 5.5.4-1 |
| `ocrmypdf` | 16.7.0+dfsg1-3 | main | 693 KB | adds searchable text to scanned PDFs | testing 17.10.0+dfsg1-1 |
| `gimagereader` | 3.4.2-7 | main | 1.8 MB | desktop OCR front end | testing 3.4.5-1 |

*Also in this group (1 more):* `python3-pyocr` 0.8.5-2 (main, 115 KB; Python wrapper for OCR engines).

**Vision**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `python3-opencv` | 4.10.0+dfsg-5 | main | 9.0 MB | computer vision (face, motion, markers, camera calibration) from Python | same |
| `libdlib-dev` | 19.24.6+dfsg-1 | main | 18 MB | dlib C++ library (no Python module for it in Debian 13) | testing 20.0+dfsg-2+b1 |
| `python3-skimage` | 0.25.2-2 | main | 27 MB | scikit-image, classic image analysis | testing 0.26.0-3 |
| `python3-pil` | 11.1.0-5+deb13u4 | main | 1.8 MB | Pillow, the basic Python image library | testing 13.0.0-1+b1 |
| `python3-moviepy` | 2.1.2-2 | main | 431 KB | edit video from Python | same |

**GPU compute (vendor stacks)**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `nvidia-cuda-toolkit` | 12.4.131~12.4.1-2 | non-free | 196 MB | NVIDIA CUDA compiler and tools (non-free, about 195 MB) | absent from testing today (removed or renamed) |
| `nvidia-driver` | 550.163.01-2 | non-free | 1.4 MB | NVIDIA proprietary driver metapackage (non-free) | absent from testing today (removed or renamed) |
| `nvidia-open-kernel-dkms` | 550.163.01-2 | contrib | 239 MB | NVIDIA open kernel module source (contrib) | absent from testing today (removed or renamed) |
| `nvidia-opencl-icd` | 550.163.01-2 | non-free | 23 MB | OpenCL on NVIDIA GPUs (non-free) | absent from testing today (removed or renamed) |
| `nvidia-cudnn` | 9.0.0.312~cuda12 | contrib | 70 KB | installer for NVIDIA cuDNN (contrib; downloads from NVIDIA, so not offline-clean) | absent from testing today (removed or renamed) |

*Also in this group (16 more):* `nvidia-persistenced` 550.163.01-1 (contrib, 91 KB; keeps the NVIDIA GPU ready between jobs (contrib)); `nvtop` 3.2.0-1 (main, 223 KB; live GPU usage like top); `rocm-opencl-icd` 5.7.1-6+deb13u1 (main, 1.9 MB; AMD ROCm OpenCL (partial ROCm only; no rocm-hip-sdk in Debian 13)); `rocminfo` 6.1.2-2 (main, 94 KB; lists AMD ROCm devices); `rocm-smi` 6.1.2-1 (main, 250 KB; AMD GPU monitoring); `hipcc` 5.7.1-6+deb13u1 (main, 104 KB; AMD HIP compiler wrapper); `librocblas0` 5.5.1+dfsg-7 (main, 2.2 GB; AMD GPU linear algebra library); `pocl-opencl-icd` 6.0-6 (main, 47 KB; OpenCL that runs on the CPU, handy for tests); `clinfo` 3.0.25.02.14-1 (main, 193 KB; lists OpenCL devices); `mesa-opencl-icd` 25.0.7-2+deb13u1 (main, 137 MB; OpenCL on open-source drivers); `mesa-vulkan-drivers` 25.0.7-2+deb13u1 (main, 79 MB; Vulkan on Intel, AMD and others (needed for Vulkan AI back-ends)); `vulkan-tools` 1.4.304.0+dfsg1-1 (main, 1.6 MB; Vulkan test tools); `intel-gpu-tools` 2.0-1 (main, 17 MB; Intel GPU debugging and monitoring); `intel-media-va-driver-non-free` 25.2.3+ds1-1 (non-free, 40 MB; Intel video encode and decode (non-free)); `libze1` 1.20.6-1 (main, 3.2 MB; Intel oneAPI Level Zero loader); `radeontop` 1.4-2 (main, 128 KB; AMD GPU usage monitor).

**Notebooks and data science**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `jupyter-notebook` | 6.4.13-5 | main | 78 KB | notebooks in the browser | testing 7.4.7-3 |
| `jupyterlab` | 4.0.11+ds1+~cs11.25.27-7 | main | 101 MB | the newer notebook workspace | testing 4.4.10+ds1+~3.1.0+~0.16.6+~cs1.4.4-7 |
| `jupyter-console` | 6.6.3-2 | main | 18 KB | terminal notebook | same |
| `jupyterhub` | 5.2.1+ds1-4 | main | 21 MB | multi-user notebook server for a classroom or team | same |
| `python3-ipykernel` | 6.29.5-2 | main | 419 KB | Python engine for notebooks | testing 7.4.0-1 |

*Also in this group (14 more):* `python3-scipy` 1.15.3-1 (main, 73 MB; scientific maths); `python3-pandas` 2.2.3+dfsg-9 (main, 22 MB; data tables); `python3-matplotlib` 3.10.1+dfsg1-4 (main, 50 MB; charts); `python3-seaborn` 0.13.2-5 (main, 1.0 MB; statistical charts); `python3-statsmodels` 0.14.4+dfsg-1 (main, 24 MB; statistics models); `python3-networkx` 3.2.1-5 (main, 75 MB; graph and network analysis); `python3-sympy` 1.13.3-5 (main, 26 MB; symbolic maths); `python3-dask` 2024.12.1+dfsg-2 (main, 5.2 MB; bigger-than-memory data processing); `python3-optuna` 4.1.0-1 (main, 1.3 MB; automatic tuning of model settings); `python3-joblib` 1.4.2-4 (main, 998 KB; caching and parallel runs); `r-base` 4.5.0-3 (main, 35 KB; the R statistics language); `octave` 9.4.0-1 (main, 39 MB; free MATLAB-like numeric environment); `scilab` 2024.1.0+dfsg-6+deb13u1 (main, 263 KB; another MATLAB-like environment); `maxima` 5.47.0-7 (main, 114 MB; computer algebra).

- **Family:** Python machine-learning and data libraries (`python3-*` with torch, onnx, sklearn, xgboost, nltk, opencv, sentencepiece, fasttext…): **27** packages (27 excluding libraries, headers and docs).
- **Debian Pure Blend task lists used (second source):** `science-machine-learning` 60 listed, 33 in trixie and not shipped, 27 not in trixie; `science-imageanalysis` 8 listed, 5 in trixie and not shipped, 3 not in trixie.
- **Named by those blends but missing from trixie (30):** `flann`, `gpiv`, `gpivtools`, `libcv-dev`, `libevocosm-dev`, `libmkldnn-dev`, `libroot-math-mlp-dev`, `libroot-montecarlo-vmc-dev`, `libroot-tmva-dev`, `libshark-dev`, `libshogun-dev`, `libtorch3-dev`, `limereg`, `lua-torch-graph`….
- **Looked for and not in Debian 13:** `ollama`, `llama.cpp` (testing only), `whisper.cpp` (testing only), `vosk`, `kaldi`, `piper-tts`, `python3-transformers` (testing only), `python3-tokenizers` (testing only), `python3-huggingface-hub` (testing only), `python3-accelerate` (testing only), `python3-dlib`, `python3-tensorflow`, `python3-keras`, `python3-jax`, `python3-spacy`, `python3-gensim` (testing only), `python3-anthropic`, `python3-langchain`, `python3-chromadb`, `qdrant`, `duckdb` (testing only), `sqlite-vec`, `python3-lightgbm`, `python3-diffusers`, `vllm`, `open-webui`, `litellm`, `python3-mcp`, `openvino`, `rocm-hip-sdk`.

### 2.2 Robotics (catalog only: robotics build work is parked by founder rule)

**Big finding: Debian 13 ships ROS 1 (Noetic: `rospy` 1.17), not ROS 2.** The `ros-base`, `ros-desktop`, `ros-desktop-full` metapackages and about 150 more names are all ROS 1. For ROS 2, Debian 13 has only the build and message plumbing (`colcon`, `ament-cmake`, `rosidl`, `rcutils`, Cyclone DDS, Fast DDS, `python3-rosbags` that reads ROS 2 bag files). There is no Gazebo or `gz` at all (the package named `ignition` is a CoreOS first-boot tool), no MAVLink or drone tools in trixie (`python3-pymavlink` is in testing only), no MoveIt, no Nav2, no RealSense library. **ROS 1 is shrinking in Debian 14:** in testing today only 37 of trixie's 69 `ros-*` names remain, and `ros-core`, `ros-base`, `ros-desktop`, `ros-desktop-full`, `rviz`, `colcon` and `rosidl-*` are not there. Plan on trixie's ROS 1 as a frozen, security-patched snapshot, not a growing platform. The real-time kernel `linux-image-rt-amd64` is already shipped by the `x86_64-efi-rt` board.

**Count:** 638 packages in this area exist in trixie and are not shipped (253 are tools or applications; the rest are libraries, headers and docs). The tables show the most useful ones.

**ROS 1 metapackages (install the whole stack with one name)**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `ros-core` | 1.18 | main | 8 KB | the ROS 1 core: master, launch, topics, bags | absent from testing today (removed or renamed) |
| `ros-base` | 1.18 | main | 8 KB | ros-core plus nodelets | absent from testing today (removed or renamed) |
| `ros-robot` | 1.18 | main | 8 KB | base plus robot state, transforms (`tf`), diagnostics, joint state | absent from testing today (removed or renamed) |
| `ros-desktop` | 1.18 | main | 8 KB | robot plus the RViz 3D viewer | absent from testing today (removed or renamed) |
| `ros-desktop-full` | 1.18 | main | 8 KB | the full desktop stack Debian maps from ROS Noetic desktop-full | absent from testing today (removed or renamed) |
| `ros-perception` | 1.18 | main | 8 KB | cameras, image pipeline, point clouds (PCL) | absent from testing today (removed or renamed) |

*Also in this group (4 more):* `ros-viz` 1.18 (main, 8 KB; RViz and visualization); `ros-simulators` 1.18 (main, 8 KB; simulator hook-ups (its Gazebo 9 recommendation is not in Debian 13)); `science-robotics` 1.15 (main, 30 KB; Debian's robotics task: recommends the ROS stack, URDF tools, octomap, PCL, catkin tools); `science-robotics-dev` 1.15 (main, 30 KB; the C++ headers for the same stack (OMPL, FCL, KDL, URDF, octomap, PCL, ODE, DART)).

**ROS 1 tools and client libraries**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `python3-rospy` | 1.17.0+ds-2+b5 | main | 431 KB | write ROS 1 nodes in Python | testing 1.17.4+ds-4+b4 |
| `python3-rosbag` | 1.17.0+ds-2+b5 | main | 898 KB | record and play back sensor logs | testing 1.17.4+ds-4+b4 |
| `python3-roslaunch` | 1.17.0+ds-2 | main | 436 KB | start many nodes with one file | testing 1.17.4+ds-4 |
| `python3-rostopic` | 1.17.0+ds-2 | main | 134 KB | inspect live topics | testing 1.17.4+ds-4 |
| `rviz` | 1.14.25+dfsg-1+b8 | main | 831 KB | the 3D viewer for robots and sensors | absent from testing today (removed or renamed) |
| `ros-robot-state-publisher` | 1.15.2-5+b5 | main | 51 KB | publishes where every robot link is | testing 1.15.3-1+b1 |

*Also in this group (13 more):* `joint-state-publisher` 1.15.1-4 (main, 52 KB; fake or real joint positions); `tf-tools` 1.13.2-11 (main, 492 KB; coordinate-frame tools); `ros-image-view` 1.17.0-2+b2 (main, 1.0 MB; view camera streams); `ros-camera-calibration` 1.17.0-2 (main, 51 KB; calibrate a camera); `ros-opencv-apps` 2.0.2-10+b2 (main, 890 KB; ready-made OpenCV nodes (faces, edges, motion)); `pcl-ros-tools` 1.7.5-2+b2 (main, 594 KB; point-cloud tools for ROS); `python3-rosdep2` 0.25.1-2 (main, 371 KB; installs the system packages a ROS package needs); `python3-rosinstall-generator` 0.1.23-1 (main, 77 KB; lists the sources for a ROS release); `vcstool` 0.3.0-4 (main, 183 KB; checks out many git repos at once for a workspace); `python3-rospkg` 1.5.1-1 (main, 140 KB; finds ROS packages from Python); `catkin` 0.8.10-17 (main, 463 KB; ROS 1 build system); `catkin-tools` 0.9.5+ds-1 (main, 609 KB; the `catkin build` command); `catkin-lint` 1.6.25-1 (main, 269 KB; checks ROS package files).

**ROS 2 plumbing (no ROS 2 distribution)**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `colcon` | 0.19.0-1 | main | 12 KB | the ROS 2 build tool | absent from testing today (removed or renamed) |
| `python3-colcon-core` | 0.19.0-1 | main | 477 KB | colcon engine | absent from testing today (removed or renamed) |
| `python3-colcon-ros` | 0.5.0-1 | main | 87 KB | colcon plug-in for ROS packages | absent from testing today (removed or renamed) |
| `ament-cmake` | 2.7.2-2 | main | 279 KB | ROS 2 build system for C++ | testing 2.9.1-1 |
| `python3-ament-package` | 0.17.1-2 | main | 99 KB | ROS 2 package metadata | testing 0.19.0-1 |
| `rosidl-generator-c-cpp` | 3.3.1-1 | main | 173 KB | turns ROS 2 message files into C and C++ | absent from testing today (removed or renamed) |

*Also in this group (10 more):* `rosidl-tools` 3.3.1-1 (main, 17 KB; ROS 2 interface command-line tools); `python3-rosidl` 3.3.1-1 (main, 308 KB; ROS 2 interface Python modules); `librcutils-dev` 6.9.4-1 (main, 367 KB; ROS 2 C utility library headers); `libfastdds-dev` 3.1.2+ds-1+b1 (main, 2.7 MB; eProsima Fast DDS (ROS 2 default network layer) headers); `libddsc0t64` 0.10.5-1+b2 (main, 1.5 MB; Eclipse Cyclone DDS library); `cyclonedds-tools` 0.10.5-1+b2 (main, 359 KB; Cyclone DDS command-line tools); `fastdds-tools` 3.1.2+ds-1+b1 (main, 292 KB; Fast DDS discovery server and tools); `iceoryx` 2.0.6+dfsg-1 (main, 55 KB; zero-copy shared-memory messaging); `python3-rosbags` 0.10.9-1 (main, 724 KB; read and write ROS 1 and ROS 2 bag files without ROS installed); `dh-ros` 0.14.2 (main, 64 KB; packaging helper).

**3D, motion planning and physics**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `python3-open3d` | 0.19.0-3 | main | 24 MB | 3D point-cloud and mesh processing from Python | same |
| `open3d-viewer` | 0.19.0-3 | main | 55 KB | point-cloud viewer | same |
| `open3d-tools` | 0.19.0-3 | main | 187 KB | Open3D command-line tools | same |
| `pcl-tools` | 1.15.0+dfsg-2 | main | 23 MB | Point Cloud Library command-line tools | testing 1.15.1+dfsg-4+b1 |
| `libpcl-dev` | 1.15.0+dfsg-2 | main | 11 MB | PCL C++ headers | testing 1.15.1+dfsg-4+b1 |
| `libompl-dev` | 1.6.0+ds1-5 | main | 2.5 MB | OMPL motion-planning library headers | absent from testing today (removed or renamed) |

*Also in this group (22 more):* `ompl-demos` 1.6.0+ds1-5 (main, 386 KB; motion-planning demos); `libfcl-dev` 0.7.0-3+b4 (main, 2.6 MB; fast collision checks (headers)); `liborocos-kdl-dev` 1.5.1-4+b4 (main, 609 KB; kinematics and dynamics (headers)); `liburdfdom-tools` 4.0.0-3+b1 (main, 113 KB; check and convert robot description (URDF) files); `liburdf-dev` 1.13.2-10+b3 (main, 45 KB; robot description parsing (headers)); `liboctomap-dev` 1.9.7+dfsg-4 (main, 2.3 MB; 3D occupancy map (headers)); `octovis` 1.9.7+dfsg-4 (main, 408 KB; 3D occupancy map viewer); `libbullet-dev` 3.24+dfsg-2.1+b2 (main, 3.2 MB; Bullet physics engine); `libode-dev` 2:0.16.6-2 (main, 2.5 MB; Open Dynamics Engine physics); `libdart-dev` 6.13.2+ds-3+b1 (main, 2.1 MB; DART robot dynamics and simulation library); `libsimbody-dev` 3.7+dfsg-4 (main, 10 MB; multibody dynamics); `libvisp-dev` 3.6.0-5 (main, 786 KB; visual servoing (camera-guided motion)); `libapriltag-dev` 3.4.2-1+b2 (main, 282 KB; AprilTag marker detection (headers)); `libccd-dev` 2.1-2+b2 (main, 54 KB; collision detection helper); `liborocos-bfl-dev` 0.8.0-6+b3 (main, 414 KB; Bayesian filtering (state estimation) headers); `libgtsam4` 4.2.0+dfsg-1+b4 (main, 6.5 MB; GTSAM factor-graph SLAM library); `mrpt-apps` 1:2.14.7+ds-1+b3 (main, 17 MB; Mobile Robot Programming Toolkit applications); `python3-manifpy` 0.0.5-6+b3 (main, 2.4 MB; Lie-group maths for state estimation); `mrgingham` 1.26-1+b1 (main, 110 KB; find calibration chessboards in images); `euslisp` 9.31+dfsg-3 (main, 11 MB; Lisp robot programming system); `jskeus` 1.2.6+dfsg-1 (main, 2.2 MB; robot kinematics in Lisp); `collada-urdf-tools` 1.12.13-11+b2 (main, 172 KB; convert COLLADA and URDF robot models).

**Industrial and vehicle buses**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `can-utils` | 2023.03-1 | main | 726 KB | SocketCAN tools to read, send and log CAN bus frames | same |
| `python3-can` | 4.5.0-1 | main | 1.0 MB | Python CAN interface | testing 4.6.1-4 |
| `python3-canmatrix` | 1.2~github-1 | main | 1.1 MB | read CAN signal database files | testing 1.3.3.1-1 |
| `libsocketcan-dev` | 0.0.12-1+b2 | main | 38 KB | control CAN interfaces from C | same |
| `python3-pymodbus` | 3.8.6-2 | main | 557 KB | Modbus client and server in Python | testing 3.15.0-2 |
| `python3-umodbus` | 1.0.4-2 | main | 625 KB | simple Modbus in Python | same |

*Also in this group (13 more):* `mbpoll` 1.5.2-1 (main, 77 KB; command-line Modbus master for testing devices); `libmodbus-dev` 3.1.11-2 (main, 122 KB; Modbus C library headers); `libopen62541-1.4-tools` 1.4.11.1-1 (main, 9.2 MB; OPC UA tools for factory and energy gear); `libsnap7-1` 1.4.2+dfsg-1+b1 (main, 242 KB; talk to Siemens S7 PLCs); `liblib60870-2` 2.3.4-1 (main, 313 KB; IEC 60870-5 power-grid protocols); `plc-utils` 0.0.6+git20250517.7fb8ac5-1 (main, 271 KB; HomePlug power-line adapter tools); `nut-modbus` 2.8.1-5+deb13u1 (main, 1.2 MB; UPS monitoring over Modbus); `python3-serial` 3.5-2 (main, 458 KB; serial ports from Python); `ser2net` 4.6.4-1 (main, 235 KB; expose a serial port on the network); `minicom` 2.10-1 (main, 1.1 MB; serial terminal); `picocom` 3.1-4 (main, 110 KB; tiny serial terminal); `tio` 3.9-1 (main, 230 KB; simple serial terminal); `cu` 1.07-30 (main, 263 KB; classic serial dial-up terminal).

**Real-time, cameras, depth sensors**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `v4l-utils` | 1.30.1-1 | main | 2.7 MB | control and test USB and MIPI cameras | testing 1.32.0-5 |
| `libcamera-tools` | 0.4.0-7 | main | 1.2 MB | modern camera stack (Raspberry Pi style pipelines) | testing 0.7.2-1; backports 0.7.1-1~bpo13+1 |
| `python3-libcamera` | 0.4.0-7 | main | 1.2 MB | Python camera access | testing 0.7.2-1; backports 0.7.1-1~bpo13+1 |
| `gstreamer1.0-libcamera` | 0.4.0-7 | main | 217 KB | libcamera inside GStreamer | testing 0.7.2-1; backports 0.7.1-1~bpo13+1 |
| `libfreenect-bin` | 1:0.5.3-3.2+b1 | main | 327 KB | Kinect depth camera tools | same |
| `libopenni2-0` | 2.2.0.33+dfsg-18+b2 | main | 1.5 MB | OpenNI2 depth-camera framework | same |

*Also in this group (6 more):* `openni2-utils` 2.2.0.33+dfsg-18+b2 (main, 189 KB; OpenNI2 tools); `libuvc0` 0.0.7-3 (main, 110 KB; USB video class library); `v4l2loopback-dkms` 0.15.0-2 (main, 157 KB; virtual webcam devices); `ustreamer` 5.4-1+b1 (main, 471 KB; lightweight MJPEG camera streamer); `zbar-tools` 0.23.93-8 (main, 99 KB; read QR and bar codes from the camera); `rerun` 0.14.0-1 (main, 73 KB; Rerun visualiser for robot and sensor data).

**CNC, 3D printing and fabrication**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `cura` | 5.0.0-6 | main | 90 MB | 3D-printer slicer | same |
| `cura-engine` | 1:5.0.0-5 | main | 3.4 MB | command-line slicer | same |
| `bcnc` | 0.9.14.318+ds-5 | main | 4.3 MB | GRBL CNC sender and g-code editor | same |
| `openscad` | 2021.01-8 | main | 10 MB | design parts from code | absent from testing today (removed or renamed) |
| `freecad` | 1.0.0+dfsg-8+deb13u3 | main | 110 KB | full 3D CAD | testing 1.1.3+dfsg-3 |
| `solvespace` | 3.1+ds1-3.1+b2 | main | 7.6 MB | parametric CAD | testing 3.2+dfsg-5 |

*Also in this group (1 more):* `librecad` 2.2.0.2-1+b1 (main, 8.8 MB; 2D CAD).

- **Family:** ROS 1 and Debian Robotics team packages (`ros-*`, `python3-ros*`, `libros*`, `catkin*`, `rviz`, `tf*`, team-maintained): **238** packages (106 excluding libraries, headers and docs).
- **Family:** ROS 2 plumbing (`ament*`, `colcon*`, `rosidl*`, `rcutils`, DDS, iceoryx): **99** packages (68 excluding libraries, headers and docs).
- **Family:** Point clouds, planning, physics (`libpcl*`, `open3d`, `ompl`, `fcl`, `kdl`, `bullet`, `ode`, `dart`, `visp`, `mrpt`): **210** packages (10 excluding libraries, headers and docs).
- **Maintained by the Debian team named in the Maintainer field** (Debian Robotics): 116 packages not shipped.
- **Debian Pure Blend task lists used (second source):** `science-robotics` 45 listed, 30 in trixie and not shipped, 15 not in trixie; `science-robotics-dev` 48 listed, 43 in trixie and not shipped, 5 not in trixie; `science-dataacquisition` 39 listed, 24 in trixie and not shipped, 13 not in trixie.
- **Named by those blends but missing from trixie (32):** `aseba`, `choreonoid`, `clickhouse-tools`, `d-collide`, `epics`, `filo`, `g3data`, `gazebo9`, `hart`, `libcnoid-dev`, `libcv-dev`, `libroboptim-core-dev`, `librobottestingframework-dev`, `linux-image-2.6-rt`….
- **Looked for and not in Debian 13:** `ros-humble-desktop`, `ros-jazzy-desktop`, `gazebo`, `gz-sim`, `moveit`, `nav2`, `mavproxy`, `qgroundcontrol`, `ardupilot`, `px4`, `python3-pymavlink` (testing only), `python3-dronekit`, `librealsense2`, `python3-depthai`, `python3-pyrealsense2`, `linuxcnc`.

### 2.3 Devices, IoT and home

Debian 13 has the building blocks for IoT (MQTT broker and clients, Bluetooth, 1-Wire, I2C, GPIO, serial, Zigbee libraries, microcontroller tools) but **not** the home-automation platforms: no `home-assistant`, `zigbee2mqtt`, `zwave-js`, `node-red`, `openhab`, `esphome`, `platformio`. Home Assistant would run as a container or app on the box.

**Count:** 342 packages in this area exist in trixie and are not shipped (219 are tools or applications; the rest are libraries, headers and docs). The tables show the most useful ones.

**MQTT and message brokers**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `mosquitto` | 2.0.21-1 | main | 707 KB | the standard small MQTT broker for sensors and devices | testing 2.1.4-1 |
| `mosquitto-clients` | 2.0.21-1 | main | 286 KB | `mosquitto_pub` and `mosquitto_sub` for testing | testing 2.1.4-1 |
| `libmosquitto-dev` | 2.0.21-1 | main | 216 KB | MQTT client library headers | testing 2.1.4-1 |
| `python3-paho-mqtt` | 2.1.0-1 | main | 323 KB | MQTT in Python | same |
| `python3-asyncio-mqtt` | 2.3.1-1 | main | 75 KB | async MQTT in Python | same |

*Also in this group (7 more):* `rabbitmq-server` 4.0.5-6+deb13u2 (main, 24 MB; heavier message broker); `redis` 5:8.0.2-3+deb13u3 (main, 29 KB; fast in-memory store and queue); `influxdb` 1.6.7~rc0-2+b12 (main, 17 MB; time-series database for sensor history (old 1.x line)); `influxdb-client` 1.6.7~rc0-2+b12 (main, 7.1 MB; its command-line client); `rrdtool` 1.7.2-4.2+b5 (main, 1.0 MB; classic round-robin sensor graphs); `collectd` 5.12.0-26 (main, 158 KB; gathers system and sensor numbers on a timer); `victoria-metrics` 1.112.0+ds1-2 (main, 148 MB; compact metrics database).

**Radios and wireless inside devices**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `bluez-tools` | 2.0~20170911.0.7cb788c-4+b1 | main | 982 KB | Bluetooth command-line helpers | same |
| `bluez-hcidump` | 5.82-1.1 | main | 428 KB | see raw Bluetooth traffic | absent from testing today (removed or renamed) |
| `bluez-meshd` | 5.82-1.1 | main | 830 KB | Bluetooth Mesh daemon | testing 5.88-1+b1 |
| `bluez-obexd` | 5.82-1.1 | main | 753 KB | Bluetooth file transfer | testing 5.88-1+b1 |
| `python3-bleak` | 0.22.3-1 | main | 488 KB | Bluetooth LE from Python (read BLE sensors) | testing 3.1.0-1 |

*Also in this group (11 more):* `python3-zigpy` 0.80.1-2 (main, 997 KB; Zigbee library (the engine under Zigbee hubs)); `python3-zigpy-znp` 0.13.1+dfsg-2 (main, 436 KB; Zigbee adapter driver for TI sticks); `openzwave` 1.6.1914+ds2-3 (main, 39 KB; sample Z-Wave program (the library is libopenzwave)); `python3-meshtastic` 2.6.0-1 (main, 1.2 MB; command-line and Python control of Meshtastic LoRa radios); `gtk-meshtastic-client` 1.2-1 (main, 552 KB; desktop client for Meshtastic radios); `python3-aiohue` 4.7.2-3 (main, 246 KB; talk to Philips Hue); `python3-pychromecast` 9.4.0-2 (main, 281 KB; control Chromecast devices); `kdeconnect` 25.04.2-1+deb13u1 (main, 8.0 MB; link phones and the box (notifications, files)); `python3-zeroconf` 0.147.0-1 (main, 403 KB; find devices on the network in Python); `mdns-scan` 0.5-5+b1 (main, 33 KB; list network services); `avahi-discover` 0.8-16 (main, 67 KB; browse local services).

**Buses, GPIO, sensors**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `i2c-tools` | 4.4-2 | main | 320 KB | scan and read I2C sensors | same |
| `gpiod` | 2.2.1-2+deb13u1 | main | 215 KB | read and drive GPIO pins (modern libgpiod tools) | testing 2.2.5-1+b2 |
| `python3-gpiozero` | 1.6.2-1+b1 | main | 645 KB | simple Python for pins and sensors | testing 2.0.1-0.1 |
| `python3-smbus2` | 0.4.3-1 | main | 56 KB | I2C from Python | testing 0.5.0-1 |
| `python3-spidev` | 3.6-1+b5 | main | 57 KB | SPI from Python | testing 3.8-1+b2 |

*Also in this group (9 more):* `python3-pigpio` 1.78-1.1 (main, 177 KB; pigpio Python client); `owfs` 3.2p4+dfsg1-6 (main, 22 KB; 1-Wire file system (temperature probes)); `owserver` 3.2p4+dfsg1-6 (main, 136 KB; 1-Wire network server); `owhttpd` 3.2p4+dfsg1-6 (main, 100 KB; 1-Wire web view); `digitemp` 3.7.2-2 (main, 241 KB; read 1-Wire thermometers); `fancontrol` 1:3.6.2-2 (main, 94 KB; fan speed from sensors); `python3-bme280` 0.2.4-2 (main, 41 KB; BME280 weather sensor driver); `python3-luma.oled` 3.10.0-1 (main, 164 KB; small OLED screens); `python3-ftdi` 0.56.0-1 (main, 543 KB; FTDI USB chips from Python).

**Flashing and building for microcontrollers**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `esptool` | 4.7.0+dfsg-0.1 | main | 1.3 MB | flash ESP32 and ESP8266 chips | same |
| `arduino` | 2:1.8.19+dfsg1-3 | main | 8.7 MB | the Arduino IDE (2:1.8.19) | same |
| `arduino-mk` | 1.5.2-2.1 | main | 183 KB | Arduino command-line build | same |
| `avrdude` | 7.1+dfsg-3+b2 | main | 1.6 MB | flash AVR chips | same |
| `gcc-avr` | 1:14.2.0-2 | main | 262 MB | compiler for AVR chips | testing 1:16.2.0-0.1 |

*Also in this group (16 more):* `avr-libc` 1:2.2.1-1 (main, 118 MB; C library for AVR); `gcc-arm-none-eabi` 15:14.2.rel1-1 (main, 509 MB; compiler for ARM Cortex-M boards); `binutils-arm-none-eabi` 2.44-3+23+b1 (main, 19 MB; ARM bare-metal tools); `libnewlib-arm-none-eabi` 4.5.0.20241231-1 (main, 406 MB; C library for ARM bare-metal); `gdb-multiarch` 16.3-1 (main, 37 MB; debugger for many chip types); `openocd` 0.12.0-3+b2 (main, 8.8 MB; on-chip debugging and flashing); `stlink-tools` 1.8.0-1.1 (main, 240 KB; flash STM32 chips); `dfu-util` 0.11-3 (main, 149 KB; flash over USB DFU); `dfu-programmer` 0.6.1-1+b2 (main, 87 KB; Atmel DFU flashing); `teensy-loader-cli` 2.2-1.1 (main, 45 KB; flash Teensy boards); `python3-pyocd` 0.36.0-2.1 (main, 18 MB; Python debugging for ARM chips); `sigrok-cli` 0.7.2-1+b2 (main, 196 KB; logic analyser command line); `pulseview` 0.4.2-3+b4 (main, 2.5 MB; logic analyser GUI); `sigrok-firmware-fx2lafw` 0.1.7-3 (main, 204 KB; firmware for cheap logic analysers); `sdcc` 4.5.0+dfsg-1 (main, 12 MB; compiler for small 8-bit chips); `simavr` 1.6+dfsg-3+b3 (main, 37 KB; AVR simulator).

**Home, calendar and mail on the box**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `zoneminder` | 1.36.35+dfsg1-1 | main | 39 MB | home camera recording system | testing 1.36.37+dfsg1-1.1 |
| `zabbix-server-pgsql` | 1:7.0.22+dfsg-1~deb13u1 | main | 12 MB | server monitoring | testing 1:7.0.29+dfsg-2; backports 1:7.0.29+dfsg-2~bpo13+1 |
| `sqlitebrowser` | 3.13.0-1+b1 | main | 6.5 MB | look inside SQLite files | testing 3.13.1-1 |

- **Maintained by the Debian team named in the Maintainer field** (Debian IoT or Debian Electronics): 275 packages not shipped.
- **Debian Pure Blend task lists used (second source):** `electronics-all` 13 listed, 13 in trixie and not shipped, 0 not in trixie; `electronics-microcontrollers` 33 listed, 31 in trixie and not shipped, 2 not in trixie; `electronics-measurements` 5 listed, 5 in trixie and not shipped, 0 not in trixie.
- **Named by those blends but missing from trixie (2):** `arduino-core`, `usbprog`.
- **Looked for and not in Debian 13:** `home-assistant`, `zigbee2mqtt`, `zwave-js`, `node-red`, `openhab`, `esphome`, `platformio-core`, `domoticz`, `python3-homeassistant`, `python3-esptool`, `micronucleus`.

### 2.4 Radio, mesh and off-grid

The Debian Hamradio team ships about 209 packages; the Hamradio blend lists them in 14 tasks. Present: the full digital-modes set (WSJT-X, JS8Call, fldigi), packet radio (Direwolf is already shipped, `pat` for Winlink), SDR (GNU Radio, GQRX, SoapySDR), satellites, DMR and D-STAR tools. Present for mesh: `python3-meshtastic`, `batctl`, `babeld`, `bird2`, `yggdrasil`, `nebula`, `tinc`, `tor`, `i2pd`. **Not in Debian 13:** Reticulum/RNS, `cjdns`, `olsrd`, `wireguard` GUI front ends, `tailscale`, `headscale`, a LoRa MAC stack, `dump1090`, `SDR++` (backports only), SDRangel (testing only).

**Count:** 254 packages in this area exist in trixie and are not shipped (198 are tools or applications; the rest are libraries, headers and docs). The tables show the most useful ones.

**Digital modes and terminal programs**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `wsjtx` | 2.7.0+repack-1 | main | 10 MB | weak-signal digital modes (FT8) for HF and VHF | testing 3.3.0~beta8+dfsg-2; backports 3.0.2+dfsg-2~bpo13+1 |
| `js8call` | 2.2.0+ds-5+b1 | main | 25 MB | keyboard-to-keyboard messaging over HF (FT8-like) with relay | testing 3.0.3+ds-2 |
| `fldigi` | 4.2.06-1+deb13u1 | main | 11 MB | the classic multi-mode digital-modes program | testing 4.2.13-1 |
| `flmsg` | 4.0.23-1+b1 | main | 2.9 MB | forms and messages over fldigi (emergency traffic) | same |
| `flamp` | 2.2.14-1 | main | 1.2 MB | file transfer over fldigi | same |
| `flwrap` | 1.3.6-1+b1 | main | 126 KB | wraps files for fldigi transfer | same |
| `flrig` | 2.0.05-1 | main | 6.5 MB | rig control for fldigi | testing 2.0.12-1 |
| `jtdx` | 2.2.159+improved-3 | main | 14 MB | FT8/FT4 variant | same |
| `pat` | 0.16.0-1+b9 | main | 13 MB | Winlink email over radio (the emergency-email system); trixie 0.16.0 | testing 1.0.0-3 |

*Also in this group (19 more):* `qsstv` 9.5.8-6 (main, 2.4 MB; slow-scan TV pictures over radio); `multimon-ng` 1.3.1+dfsg-1 (main, 138 KB; decodes pagers and many data modes); `psk31lx` 2.2-1 (main, 91 KB; PSK31 terminal); `twpsk` 4.3-1+b2 (main, 234 KB; PSK31 GUI); `wsjtx-improved` 2.8.0+250501+repack-1 (main, 11 MB; community build of WSJT-X); `minimodem` 0.24-1+b2 (main, 71 KB; software modem); `linpac` 0.28-3 (main, 1.2 MB; packet radio terminal); `xastir` 2.2.0-1+b2 (main, 1.9 MB; APRS map client); `aprx` 2.9.1-3 (main, 1.1 MB; APRS digipeater and iGate); `aprsdigi` 3.11.0-1 (main, 169 KB; APRS digipeater); `ax25-xtools` 0.0.10-rc5+git20230513+d3e6d4f-3 (main, 156 KB; AX.25 extra tools); `ax25mail-utils` 0.15-1+b1 (main, 214 KB; packet mail); `axmail` 2.13-1 (main, 114 KB; packet mailbox); `uronode` 2.15-5 (main, 326 KB; packet radio node); `soundmodem` 0.20-7 (main, 458 KB; sound-card packet modem); `ampr-ripd` 2.4.1-1+b3 (main, 67 KB; AMPRNet routing daemon); `baycomepp` 0.10-18 (main, 342 KB; BayCom modem driver); `baycomusb` 0.10-15 (main, 176 KB; BayCom USB modem); `z8530-utils2` 3.0-1-12 (main, 137 KB; Z8530 card tools).

**Rig control, logging, training**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `chirp` | 1:20250502-1 | main | 8.3 MB | program handheld radios from a computer | testing 1:20261030-1 |
| `grig` | 0.9.0-3 | main | 360 KB | rig control GUI | absent from testing today (removed or renamed) |
| `wfview` | 2.03-2 | main | 14 MB | control Icom radios with a modern screen | absent from testing today (removed or renamed) |
| `dmrconfig` | 1.1+git20230126.03bb768-1+b1 | main | 1.3 MB | DMR radio programming | same |
| `qdmr` | 0.12.1-1 | main | 2.1 MB | DMR radio programming GUI | testing 0.15.1-1+b1 |
| `kappanhang` | 1.3-2+b16 | main | 4.4 MB | Icom network radio bridge | same |
| `icom` | 20120228-6 | main | 390 KB | Icom CI-V control | same |
| `tk5` | 0.6-7 | main | 297 KB | control software for the ICOM IC-R5 receiver | absent from testing today (removed or renamed) |
| `cqrlog` | 2.5.2-5 | main | 17 MB | station logbook | testing 3.2.1-1 |

*Also in this group (21 more):* `klog` 2.4.1-1.1 (main, 6.4 MB; simple logbook); `xlog` 2.0.24-4 (main, 442 KB; logging program); `tlf` 1.4.1-351-ge9217b2-1 (main, 719 KB; contest logger); `pyqso` 1.1.0-10 (main, 1.5 MB; Python logbook); `trustedqsl` 2.8.1-1 (main, 30 MB; Logbook of The World signing); `python3-pyhamtools` 0.11.0-2 (main, 362 KB; ham-radio data in Python); `python3-hamlib` 4.6.2-1+b1 (main, 1.5 MB; Rig control library for Python); `tcl-hamlib` 4.6.2-1+b1 (main, 1.6 MB; Hamlib for Tcl); `hamexam` 1.11.2-1 (main, 2.1 MB; ham licence exam practice); `fccexam` 1.0.7-1.1 (main, 4.6 MB; US licence exam practice); `canadian-ham-exam` 1.0.1-3 (main, 72 KB; Canadian licence exam practice); `morse` 2.6-2 (main, 284 KB; Morse trainer); `cw` 3.6.1-2+b1 (main, 136 KB; Morse tutor); `cwdaemon` 0.10.2-3+b4 (main, 249 KB; CW keyer service); `xcwcp` 3.6.1-2+b1 (main, 293 KB; CW tutor GUI); `qrq` 0.3.5-2 (main, 407 KB; high-speed CW trainer); `aldo` 0.7.8-2 (main, 167 KB; Morse ear trainer); `nec2c` 1.3.1-3 (main, 312 KB; antenna modelling); `xnec2c` 1:4.4.16-1 (main, 3.3 MB; antenna modelling GUI); `yagiuda` 1.19-12 (main, 320 KB; Yagi antenna design); `splat` 1.4.2-3 (main, 553 KB; radio coverage maps).

**Software-defined radio**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `gnuradio` | 3.10.12.0-1 | main | 23 MB | the SDR framework for building any radio in software | same |
| `gqrx-sdr` | 2.17.6-2+b2 | main | 2.2 MB | receiver with waterfall display | absent from testing today (removed or renamed) |
| `cubicsdr` | 0.2.7+dfsg-4 | main | 3.3 MB | SDR receiver | same |
| `hackrf` | 2024.02.1-3 | main | 221 KB | HackRF tools | testing 2026.01.3-1 |
| `airspy` | 1.0.10-3+b3 | main | 164 KB | Airspy tools | same |
| `airspyhf` | 1.6.8-4+b2 | main | 105 KB | Airspy HF+ tools | same |
| `bladerf` | 0.2024.05-1 | main | 367 KB | bladeRF tools | testing 0.2025.10-2 |
| `limesuite` | 23.11.0+dfsg-3+b2 | main | 5.1 MB | LimeSDR tools | same |
| `gr-osmosdr` | 0.2.6-4 | main | 728 KB | GNU Radio source blocks for cheap SDRs | absent from testing today (removed or renamed) |

*Also in this group (23 more):* `gr-limesdr` 3.0.1.10.69-3+b15 (main, 1.8 MB; GNU Radio LimeSDR blocks); `gr-gsm` 1.0.0~20220727-1+b18 (main, 12 MB; GSM analysis in GNU Radio); `gr-satellites` 5.5.0-2+b13 (main, 6.9 MB; satellite decoder blocks); `gr-air-modes` 0.0.20210211-3.1+b7 (main, 385 KB; ADS-B aircraft decoder blocks); `inspectrum` 0.3.1-1+b1 (main, 320 KB; inspect recorded signals); `soapysdr-module-hackrf` 0.3.4-2 (main, 10 KB; SoapySDR plug-in for HackRF); `soapysdr-module-airspy` 0.2.0-4+b2 (main, 6 KB; SoapySDR plug-in for Airspy); `soapysdr-module-all` 0.8.1-5+b2 (main, 6 KB; all SoapySDR plug-ins); `soapyremote-server` 0.5.2-4+b2 (main, 321 KB; share an SDR over the network); `uhd-host` 4.8.0.0+ds1-2 (main, 28 MB; USRP radio drivers and tools); `rtl-433` 25.02-1+deb13u1 (main, 1.2 MB; decode 433 MHz weather and sensor radios (very useful for IoT)); `rtl-ais` 0.3+git20240507+ds-1 (main, 53 KB; decode ship AIS with an RTL-SDR); `readsb` 3.14.1630+git20240609.adc080d-1 (main, 1.1 MB; ADS-B aircraft decoder); `welle.io` 2.4+ds-4 (main, 2.2 MB; DAB broadcast radio receiver); `dablin` 1.16.0-2 (main, 756 KB; DAB audio player); `gnss-sdr` 0.0.20-1 (main, 25 MB; software GPS receiver); `satdump` 1.2.2-1 (main, 23 MB; weather-satellite image decoder); `gpredict` 2.3-115-g0f3beb6-4 (main, 570 KB; satellite tracking and pass prediction); `freedv` 1.8.11-1+b5 (main, 2.7 MB; free digital voice over HF); `codec2` 1.2.0-3 (main, 281 KB; the very-low-bitrate voice codec behind FreeDV); `svxlink-server` 24.02-5 (main, 2.7 MB; repeater and EchoLink controller); `qtel` 24.02-5 (main, 547 KB; EchoLink client); `dsdcc` 1.9.3-2.1+b1 (main, 39 KB; digital voice decoder library).

**Mesh and overlay networks**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `batctl` | 2025.0-2 | main | 208 KB | control tool for batman-adv (layer-2 mesh in the kernel) | testing 2026.4-1 |
| `babeld` | 1.13.1+ds-1 | main | 204 KB | lightweight mesh routing daemon | same |
| `bird2` | 2.17.6-0+deb13u1 | main | 1.5 MB | Internet-grade routing daemon (BGP, OSPF, Babel) | testing 2.20.1-1 |
| `frr` | 10.3-3+deb13u1 | main | 38 MB | full routing suite | testing 10.7.1-9 |
| `yggdrasil` | 0.5.12-2+b4 | main | 19 MB | encrypted IPv6 mesh network | testing 0.5.15-1 |
| `nebula` | 1.9.3+dfsg-6+b2 | main | 47 MB | Slack's encrypted overlay network, simple to run | testing 1.11.0+dfsg-1 |
| `tinc` | 1.0.36-2.1 | main | 622 KB | peer-to-peer VPN | same |
| `openvpn` | 2.6.14-1+deb13u3 | main | 1.7 MB | classic VPN | testing 2.7.10-1; backports 2.7.10-1~bpo13+1 |
| `strongswan-swanctl` | 6.0.1-6+deb13u7 | main | 585 KB | IPsec VPN | testing 6.1.0-2 |

*Also in this group (14 more):* `sshuttle` 1.3.1-1 (main, 861 KB; VPN over SSH); `autossh` 1.4g-1+b1 (main, 92 KB; keep SSH tunnels alive); `tor` 0.4.9.15-0+deb13u1 (main, 5.8 MB; onion-routing client and relay); `torsocks` 2.5.0-1+deb13u1 (main, 60 KB; send any program through Tor); `nyx` 2.1.0-3 (main, 293 KB; Tor monitor); `obfs4proxy` 0.0.14-2+b5 (main, 6.5 MB; hides Tor use); `snowflake-proxy` 2.5.1-1+b16 (main, 9.0 MB; lets the box help censored users reach Tor); `i2pd` 2.56.0-1 (main, 29 MB; I2P anonymous network router); `privoxy` 4.0.0-2 (main, 2.3 MB; filtering proxy for Tor); `dnscrypt-proxy` 2.1.8+ds1-1+b4 (main, 12 MB; encrypted DNS); `onionshare` 2.6.3-1+deb13u2 (main, 3.2 MB; share files over Tor); `python3-meshtastic` 2.6.0-1 (main, 1.2 MB; Meshtastic radio control (LoRa mesh)); `gtk-meshtastic-client` 1.2-1 (main, 552 KB; Meshtastic desktop client); `mumble-server` 1.5.735-5+deb13u1 (main, 2.5 MB; low-latency voice chat server for a group).

- **Maintained by the Debian team named in the Maintainer field** (Hamradio): 197 packages not shipped.
- **Debian Pure Blend task lists used (second source):** `hamradio-all` 12 listed, 12 in trixie and not shipped, 0 not in trixie; `hamradio-datamodes` 16 listed, 16 in trixie and not shipped, 0 not in trixie; `hamradio-packetmodes` 21 listed, 17 in trixie and not shipped, 1 not in trixie; `hamradio-sdr` 37 listed, 34 in trixie and not shipped, 0 not in trixie; `hamradio-rigcontrol` 16 listed, 15 in trixie and not shipped, 0 not in trixie; `hamradio-digitalvoice` 8 listed, 8 in trixie and not shipped, 0 not in trixie; `hamradio-satellite` 4 listed, 4 in trixie and not shipped, 0 not in trixie; `hamradio-nonamateur` 20 listed, 19 in trixie and not shipped, 1 not in trixie; `hamradio-morse` 12 listed, 12 in trixie and not shipped, 0 not in trixie; `hamradio-logging` 9 listed, 9 in trixie and not shipped, 0 not in trixie; `hamradio-antenna` 6 listed, 6 in trixie and not shipped, 0 not in trixie; `hamradio-tools` 7 listed, 7 in trixie and not shipped, 0 not in trixie; `hamradio-training` 8 listed, 8 in trixie and not shipped, 0 not in trixie.
- **Named by those blends but missing from trixie (2):** `dump1090-mutability`, `fbb`.
- **Looked for and not in Debian 13:** `reticulum`, `rnsd`, `cjdns`, `olsrd`, `tailscale`, `headscale`, `dump1090-fa`, `sdrangel` (testing only), `sdrpp` (testing and backports only), `dsd`, `op25`, `trunk-recorder`, `winlink`, `lora-tools`, `chirpstack`.

### 2.5 GPS, time and maps

Debian 13 has a complete offline mapping stack: QGIS, GDAL, PostGIS, the OpenStreetMap importers, tile renderers, and routing libraries. **Not in Debian 13:** `valhalla`, `graphhopper`, `nominatim`, `photon`, `martin`, `pmtiles`, `tegola`, `mbtileserver`, `maplibre-native`, `gpxsee`. `osrm-backend` is in testing only (forky). `gpsd`, `chrony` and `linuxptp` basics are already shipped except as listed.

**Count:** 477 packages in this area exist in trixie and are not shipped (311 are tools or applications; the rest are libraries, headers and docs). The tables show the most useful ones.

**GPS receivers, GNSS and time**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `rtklib` | 2.4.3.b34+dfsg-1+b2 | main | 7.8 MB | centimetre-accurate GNSS (RTK) position software | same |
| `rtklib-qt` | 2.4.3.b34+dfsg-1+b2 | main | 5.8 MB | its graphical tools | same |
| `gnss-share` | 0.8.2-1+b8 | main | 3.4 MB | share one GNSS receiver with several programs | same |
| `gnss-sdr` | 0.0.20-1 | main | 25 MB | software GNSS receiver | absent from testing today (removed or renamed) |
| `python3-gps` | 3.25-5+deb13u2 | main | 646 KB | Python client for gpsd | testing 3.27.5-3 |
| `gpsd-tools` | 3.25-5+deb13u2 | main | 1.1 MB | gpsd test and decode tools | testing 3.27.5-3 |
| `gpsd-clients` | 3.25-5+deb13u2 | main | 1.9 MB | gpsd monitor programs (cgps, xgps) | testing 3.27.5-3 |
| `python3-nmea2` | 1.19.0-3 | main | 178 KB | parse NMEA GPS sentences | same |
| `pps-tools` | 1.0.2-2 | main | 88 KB | read the GPS pulse-per-second signal | testing 1.0.3-0.1 |

*Also in this group (11 more):* `linuxptp` 4.2-1 (main, 1013 KB; Precision Time Protocol (nanosecond clocks on a LAN)); `ntpsec` 1.2.3+dfsg1-8 (main, 916 KB; hardened NTP server); `ntpd-rs` 1.4.0-6+b3 (main, 8.7 MB; Rust NTP server); `gpsbabel` 1.10.0+ds-1 (main, 2.4 MB; convert between every GPS file format); `gpsbabel-gui` 1.10.0+ds-1 (main, 1.1 MB; its desktop front end); `gpscorrelate` 2.3-0.1 (main, 538 KB; add GPS positions to photos); `gpsman` 6.4.4.2-9 (main, 3.7 MB; GPS manager and track editor); `gpsprune` 25.2-1 (main, 1.8 MB; view and edit GPS tracks); `gpstrans` 0.41-11 (main, 126 KB; upload and download GPS waypoints); `quickroute-gps` 2.5-1 (main, 2.0 MB; show tracks on maps); `virtualgps` 1.1.1-3 (main, 26 KB; fake GPS for testing).

**Map applications and navigation**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `qgis` | 3.40.6+dfsg-1 | main | 11 MB | the full desktop GIS: the map workbench | testing 3.44.16+dfsg-1; backports 3.44.16+dfsg-1~bpo13+1 |
| `qgis-server` | 3.40.6+dfsg-1 | main | 3.3 MB | serve QGIS maps over the web | testing 3.44.16+dfsg-1; backports 3.44.16+dfsg-1~bpo13+1 |
| `qgis-plugin-grass` | 3.40.6+dfsg-1 | main | 4.4 MB | GRASS GIS inside QGIS | testing 3.44.16+dfsg-1; backports 3.44.16+dfsg-1~bpo13+1 |
| `grass` | 8.4.1-1 | main | 32 KB | powerful analysis GIS | testing 8.5.0-1 |
| `saga` | 9.8.0+dfsg-1 | main | 23 MB | SAGA terrain analysis | testing 9.14.3+dfsg-1 |
| `qmapshack` | 1.17.1-1+b6 | main | 58 MB | offline maps and GPS tracks | testing 1.22.0+ds-1; backports 1.22.0+ds-1~bpo13+1 |
| `josm` | 0.0.svn19369+dfsg-2 | main | 31 MB | the OpenStreetMap editor | testing 0.0.svn19700+dfsg-1; backports 0.0.svn19700+dfsg-1~bpo13+1 |
| `merkaartor` | 0.20.0+ds-1+b1 | main | 7.3 MB | OSM editor | same |
| `viking` | 1.10-4+b1 | main | 6.0 MB | GPS data editor | testing 1.11+git20261003.e3b3814f-1 |

*Also in this group (13 more):* `marble` 4:25.04.0-1 (main, 1018 KB; globe and map); `navit` 0.5.6+dfsg.1-4 (main, 1.4 MB; car navigation with routing); `opencpn` 1:5.10.2+dfsg-1 (main, 26 MB; marine chartplotter and navigation); `xygrib` 1.2.6.1-4 (main, 7.6 MB; weather files (GRIB) on maps); `gpxviewer` 1.2.0-2 (main, 245 KB; view GPX tracks); `sumo` 1.18.0+dfsg-4+b2 (main, 136 MB; traffic simulation); `routino` 3.4.3-1 (main, 1.5 MB; route planner on OSM data); `routino-www` 3.4.3-1 (main, 3.2 MB; web route planner); `mkgmap` 0.0.0+svn4923-2 (main, 2.5 MB; build Garmin maps from OSM); `osm2pgrouting` 2.3.8-3 (main, 576 KB; OSM into pgRouting); `postgresql-17-pgrouting` 3.7.3-1 (main, 3.4 MB; routing inside PostGIS); `gmt` 6.5.0+dfsg-4 (main, 2.3 MB; Generic Mapping Tools (publication maps)); `stellarium` 24.3-1 (main, 28 MB; sky map for navigation by stars).

**Data and tile pipelines**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `gdal-bin` | 3.10.3+dfsg-1 | main | 4.6 MB | convert and process any map data | testing 3.13.3+dfsg-2+b4 |
| `python3-gdal` | 3.10.3+dfsg-1 | main | 5.2 MB | GDAL from Python | testing 3.13.3+dfsg-2+b4 |
| `postgis` | 3.5.2+dfsg-1 | main | 509 KB | spatial database | testing 3.7.0+dfsg-1 |
| `postgresql-17-postgis-3` | 3.5.2+dfsg-1 | main | 9.8 MB | PostGIS extension for PostgreSQL 17 | testing renamed `postgresql-18-postgis-3` 3.7.0+dfsg-1 |
| `osm2pgsql` | 2.1.1+ds-1 | main | 4.1 MB | load OpenStreetMap data into PostGIS | testing 2.3.1+ds-1; backports 2.3.1+ds-1~bpo13+1 |
| `osmium-tool` | 1.18.0-1 | main | 2.3 MB | fast OSM file slicing and filtering | testing 1.19.1-1+b1; backports 1.19.1-1~bpo13+1 |
| `osmctools` | 0.9-5 | main | 436 KB | OSM extract and convert tools | same |
| `osmosis` | 0.49.2-2 | main | 2.3 MB | OSM data pipeline | same |
| `osmcoastline` | 2.4.1-1 | main | 1.2 MB | coastline polygons from OSM | testing 2.5.0-1+b1; backports 2.5.0-1~bpo13+1 |

*Also in this group (32 more):* `python3-pyosmium` 4.0.2-1+b2 (main, 3.6 MB; read OSM files in Python); `python3-overpy` 0.7-1 (main, 91 KB; query Overpass API); `tilemaker` 3.0.0-1 (main, 4.4 MB; make vector tiles directly from an OSM extract (offline)); `tippecanoe` 2.53.0-1 (main, 2.5 MB; make vector tiles from GeoJSON); `mapnik-utils` 4.0.7+ds-1 (main, 1.4 MB; tile rendering tools); `python3-mapnik` 1:0.0~20240222-5ab32f020-4+b1 (main, 9.4 MB; Mapnik from Python); `renderd` 0.8.0-1 (main, 659 KB; tile render daemon); `libapache2-mod-tile` 0.8.0-1 (main, 176 KB; Apache tile server module); `mapproxy` 4.0.2+dfsg-2 (main, 51 KB; tile cache and proxy); `mapserver-bin` 8.4.0-4+deb13u2 (main, 310 KB; classic map server); `openstreetmap-carto` 5.9.0-2 (main, 48 KB; the standard OSM map style (data files)); `nik4` 1.8-2 (main, 615 KB; render maps to images); `spatialite-bin` 5.1.0a-2 (main, 947 KB; spatial SQLite tools); `libspatialite8t64` 5.1.0-3+b2 (main, 7.8 MB; spatial SQLite library); `proj-bin` 9.6.0-1 (main, 590 KB; coordinate conversion); `proj-data` 9.6.0-1 (main, 23 MB; coordinate grids); `geographiclib-tools` 2.5-1 (main, 831 KB; geodesy tools); `geos-bin` 3.13.1-1 (main, 522 KB; geometry tools); `python3-rasterio` 1.4.3-2+b1 (main, 4.9 MB; rasters in Python); `python3-geopandas` 1.0.1-2 (main, 7.5 MB; spatial data tables); `python3-shapely` 2.1.0-1 (main, 1.6 MB; geometry in Python); `python3-fiona` 1.10.1-2+b3 (main, 3.0 MB; vector files in Python); `python3-pyproj` 3.7.1-1+b1 (main, 1.9 MB; coordinates in Python); `python3-osmnx` 2.0.2+ds-1 (main, 381 KB; street networks in Python); `python3-folium` 0.19.5+dfsg-1 (main, 9.2 MB; web maps from Python); `python3-geopy` 2.4.1-1 (main, 412 KB; geocoding in Python); `python3-cartopy` 0.24.1+dfsg-1+b3 (main, 3.0 MB; map plots); `libjs-leaflet` 1.7.1~dfsg-7 (main, 2.2 MB; Leaflet web-map library); `libjs-openlayers` 2.13.1+ds2-11 (main, 12 MB; OpenLayers web-map library); `libosmium2-dev` 2.22.0-1 (main, 1.8 MB; C++ OSM library headers); `osmpbf-bin` 1.5.1-1 (main, 191 KB; OSM PBF tools); `gis-all` 0.0.22 (main, 11 KB; Debian's whole GIS task).

- **Maintained by the Debian team named in the Maintainer field** (GIS Project): 369 packages not shipped.
- **Debian Pure Blend task lists used (second source):** `gis-all` 8 listed, 8 in trixie and not shipped, 0 not in trixie; `gis-workstation` 57 listed, 57 in trixie and not shipped, 0 not in trixie; `gis-osm` 36 listed, 36 in trixie and not shipped, 0 not in trixie; `gis-gps` 16 listed, 14 in trixie and not shipped, 1 not in trixie; `gis-web` 18 listed, 18 in trixie and not shipped, 0 not in trixie; `gis-remotesensing` 60 listed, 58 in trixie and not shipped, 2 not in trixie; `gis-statistics` 10 listed, 10 in trixie and not shipped, 0 not in trixie; `science-geography` 51 listed, 42 in trixie and not shipped, 8 not in trixie; `science-meteorology` 52 listed, 47 in trixie and not shipped, 5 not in trixie.
- **Named by those blends but missing from trixie (15):** `dballe`, `earth3d`, `eodag`, `geonetwork`, `googleearth-package`, `gosmore`, `gpx2shp`, `gpxsee`, `hyantesite`, `hydroffice.bag-tools`, `libaec-tools`, `mbdyn`, `octave-octcdf`, `pgadmin3`….
- **Looked for and not in Debian 13:** `valhalla`, `graphhopper`, `nominatim`, `photon`, `martin`, `pmtiles`, `tegola`, `mbtileserver`, `maplibre-native`, `gpxsee`, `osrm-backend` (testing only), `pgrouting`, `foxtrotgps`.

### 2.6 Survival knowledge and offline content

Debian 13 packages the **readers and servers** for offline knowledge (Kiwix tools, ZIM tools, Calibre, dictionaries, man pages, Bible and encyclopedia readers) but not the content itself: the Wikipedia/WikiHow/medical ZIM files, OSM planet tiles and e-books are downloaded once and kept in the offline pack. `kiwix-serve` is inside `kiwix-tools`. **Not in Debian 13:** `kolibri`, `koreader`, `kiwix-desktop` (the desktop reader is the package named `kiwix`).

**Count:** 42 packages in this area exist in trixie and are not shipped (40 are tools or applications; the rest are libraries, headers and docs). The tables show the most useful ones.

**Offline library and reference**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `kiwix-tools` | 3.7.0-1.1 | main | 134 KB | `kiwix-serve` hosts Wikipedia and other ZIM libraries for the whole LAN, offline | same |
| `kiwix` | 2.4.1-1.1+b1 | main | 1.7 MB | desktop reader for ZIM libraries (offline Wikipedia) | same |
| `zim-tools` | 3.5.0-1.2+b2 | main | 1.2 MB | build, check and slice ZIM files | testing 3.6.0-0.1+b2 |
| `python3-libzim` | 3.6.0-1.1+b1 | main | 2.6 MB | read ZIM files from Python (feeds the assistant's offline search) | testing 3.10.0-0.1+b3 |
| `libzim9` | 9.2.3-1.1+b1 | main | 930 KB | the ZIM library | absent from testing today (removed or renamed) |
| `calibre` | 8.5.0+ds-1+deb13u3 | main | 63 MB | e-book library, converter and reader server | testing 9.19.0+ds+~1.1.3-3; backports 8.16.2+ds+~0.10.5-3~bpo13+1 |
| `calibre-bin` | 8.5.0+ds-1+deb13u3 | main | 5.5 MB | Calibre command-line tools | testing 9.19.0+ds+~1.1.3-3; backports 8.16.2+ds+~0.10.5-3~bpo13+1 |
| `fbreader` | 0.99.4+dfsg-6 | main | 3.7 MB | simple e-book reader | same |
| `okular` | 4:25.04.2-1+deb13u1 | main | 4.2 MB | PDF and e-book viewer | testing 4:26.08.2-1 |
| `zathura` | 0.5.11-1 | main | 994 KB | lightweight PDF viewer | testing 2026.10.23-1 |
| `evince` | 48.1-3+deb13u1 | main | 963 KB | PDF viewer | absent from testing today (removed or renamed) |
| `foliate` | 4.~really3.3.0-1 | main | 12 MB | e-book reader | same |

*Also in this group (30 more):* `mupdf` 1.25.1+ds1-6+deb13u1 (main, 7.8 MB; tiny fast PDF engine); `dictd` 1.13.1+dfsg-1 (main, 296 KB; offline dictionary server); `dict` 1.13.1+dfsg-1 (main, 145 KB; dictionary client); `dict-gcide` 0.48.5+nmu4 (main, 17 MB; English dictionary); `dict-wn` 1:3.0-39 (main, 12 MB; WordNet dictionary); `dict-freedict-eng-spa` 2024.11.01-2 (main, 5.0 MB; English-Spanish dictionary); `goldendict` 1.5.0+git20250409+rm-2 (main, 25 KB; dictionary lookup app); `stardict` 3.0.7+git20220909+dfsg-8~deb13u1 (main, 82 KB; dictionary app); `xiphos` 4.3.2+dfsg1-1+deb13u1 (main, 971 KB; Bible study software); `bibletime` 3.1.1-1 (main, 2.4 MB; Bible study software); `sword-text-kjv` 22.29-1 (main, 2.9 MB; King James Bible text); `sword-text-web` 522.0-1 (main, 4.1 MB; World English Bible); `bible-kjv` 4.39 (main, 232 KB; command-line KJV Bible); `wikipedia2text` 0.14-4 (main, 32 KB; read Wikipedia from the terminal (needs network)); `zeal` 1:0.7.2-1.1 (main, 1.2 MB; offline developer documentation browser); `devhelp` 43.0-5+b1 (main, 224 KB; API documentation browser); `tldr-py` 0.7.0-8 (main, 42 KB; short command-line cheat sheets); `info` 7.1.1-1+b1 (main, 445 KB; GNU Info reader); `manpages-dev` 6.9.1-1 (main, 3.9 MB; programmer man pages); `gnote` 48.0-2 (main, 21 MB; notes); `zim` 0.76.3-1 (main, 5.2 MB; wiki-style personal notebook); `cherrytree` 1.2.0+dfsg-1 (main, 11 MB; hierarchical notes); `pandoc` 3.1.11.1+ds-2 (main, 189 MB; convert any document format); `hugo` 0.131.0-1 (main, 79 MB; build a static website from notes); `mkdocs` 1.6.1+dfsg1-2 (main, 4.3 MB; documentation site builder); `dokuwiki` 2024-02-06b+dfsg-9 (main, 12 MB; file-based wiki (no database)); `mediawiki` 1:1.43.9+dfsg-1~deb13u1 (main, 265 MB; the Wikipedia engine); `lighttpd` 1.4.79-2 (main, 1.0 MB; tiny web server for offline sites); `caddy` 2.6.2-12+deb13u1 (main, 39 MB; web server with automatic HTTPS); `nginx` 1.26.3-3+deb13u10 (main, 1.5 MB; web server).

- **Family:** Dictionary packages (`dict-*`): **262** packages (262 excluding libraries, headers and docs).
- **Family:** Hunspell and Aspell language dictionaries (`hunspell-*`, `aspell-*`): **134** packages (133 excluding libraries, headers and docs).
- **Family:** Man-page translations (`manpages-*`): **42** packages (26 excluding libraries, headers and docs).
- **Looked for and not in Debian 13:** `kolibri`, `koreader`, `kiwix-desktop`, `kiwix-serve`, `wikipedia-offline`, `xowa`.

### 2.7 Security and privacy

Debian 13 carries almost the whole defender and auditor toolbox. Not shipped by us today: network monitors, intrusion detection, malware scanning, file-integrity checking, sandboxing, hardware-key tooling. **Not in Debian 13:** `snort`, `zeek`, `osquery`, `wazuh-agent`, `veracrypt`, `sops`, `gopass`, `vault`, `step-ca`, `grafana`, `kopia`.

**Count:** 71 packages in this area exist in trixie and are not shipped (70 are tools or applications; the rest are libraries, headers and docs). The tables show the most useful ones.

**Watching the network and the box**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `nmap` | 7.95+dfsg-3 | main | 4.4 MB | scan your own network and see what is open | testing 7.993+dfsg-1; backports 7.98+dfsg-1~bpo13+1 |
| `tshark` | 4.4.19-0+deb13u1 | main | 435 KB | Wireshark without the window: capture and read packets | testing 4.6.10-1 |
| `wireshark` | 4.4.19-0+deb13u1 | main | 11 MB | packet analyser GUI | testing 4.6.10-1 |
| `tcpdump` | 4.99.5-2 | main | 1.3 MB | classic packet capture | testing 4.99.7-2 |
| `suricata` | 1:7.0.10-1+deb13u4 | main | 9.5 MB | network intrusion detection | testing 1:8.0.8-1; backports 1:8.0.8-1~bpo13+2 |
| `crowdsec` | 1.4.6-10+b5 | main | 131 MB | shared-intelligence ban of attackers | absent from testing today (removed or renamed) |
| `fail2ban` | 1.1.0-8 | main | 2.1 MB | ban IPs that guess passwords | testing 1.1.1-1 |

*Also in this group (25 more):* `ufw` 0.36.2-9 (main, 859 KB; simple firewall front end); `firewalld` 2.3.1-1+deb13u1 (main, 2.4 MB; zone-based firewall); `opensnitch` 1.6.9-3 (main, 14 MB; per-application outbound firewall); `lynis` 3.1.4-1 (main, 1.7 MB; security audit report for the box); `aide` 0.19.1-2+deb13u6 (main, 331 KB; file-integrity check (detects tampering)); `rkhunter` 1.4.6-13 (main, 1.0 MB; rootkit scanner); `chkrootkit` 0.58b-5+b8 (main, 966 KB; rootkit scanner); `auditd` 1:4.0.2-2+deb13u1 (main, 747 KB; kernel audit log); `clamav` 1.4.6+dfsg-1~deb13u1 (main, 20 MB; antivirus engine); `clamav-daemon` 1.4.6+dfsg-1~deb13u1 (main, 1.1 MB; background virus scanner); `yara` 4.5.2-1 (main, 86 KB; pattern-matching for malware); `usbguard` 1.1.3+ds-3 (main, 587 KB; block unknown USB devices); `firejail` 0.9.74-1 (main, 1.7 MB; sandbox for programs); `apparmor-utils` 4.1.0-1 (main, 568 KB; write and manage AppArmor profiles); `apparmor-profiles` 4.1.0-1 (main, 365 KB; extra AppArmor profiles); `selinux-basics` 0.6.0 (main, 48 KB; SELinux tools); `runsc` 0.0~20240729.0-4+b7 (main, 29 MB; gVisor sandbox for containers); `ssh-audit` 3.3.0-2 (main, 486 KB; check SSH server hardening); `iperf3` 3.18-2+deb13u2 (main, 90 KB; network speed test); `bmon` 1:4.0-10 (main, 144 KB; bandwidth monitor); `iftop` 1.0~pre4-9+b1 (main, 94 KB; live bandwidth per connection); `nethogs` 0.8.8-1 (main, 101 KB; bandwidth per program); `vnstat` 2.13-1 (main, 345 KB; long-term traffic counters); `lldpd` 1.0.18-1+b1 (main, 607 KB; discover neighbouring switches); `snmpd` 5.9.4+dfsg-2+deb13u1 (main, 147 KB; SNMP agent).

**Keys, secrets and encryption**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `keepassxc` | 2.7.10+dfsg1-1 | main | 81 KB | offline password manager | testing 2.8.0+dfsg1-1 |
| `pass` | 1.7.4-7 | main | 128 KB | password store in encrypted files | same |
| `age` | 1.2.1-1+b5 | main | 6.7 MB | simple modern file encryption | testing 1.3.2-1 |
| `gocryptfs` | 2.5.1-2+b1 | main | 9.6 MB | encrypted folders | testing 2.6.1-1+b3; backports 2.6.1-1~bpo13+1 |
| `encfs` | 1.9.5-3 | main | 1.6 MB | older encrypted folders | absent from testing today (removed or renamed) |
| `fscrypt` | 0.3.5-1+b5 | main | 6.1 MB | native folder encryption | testing 0.3.7-1 |
| `tomb` | 2.11+dfsg-2 | main | 268 KB | encrypted vault folders | testing 2.13+dfsg-1 |

*Also in this group (17 more):* `libpam-u2f` 1.4.0-1 (main, 93 KB; sign in with a security key); `yubikey-manager` 5.6.1+repack1-1 (main, 286 KB; manage YubiKeys (the founder's ceremony hardware)); `yubikey-personalization` 1.20.0-5 (main, 152 KB; configure YubiKey slots); `yubico-piv-tool` 2.7.1-1 (main, 129 KB; YubiKey PIV certificates); `opensc` 0.26.1-2 (main, 1.8 MB; smart-card tools); `pcscd` 2.3.3-1 (main, 236 KB; smart-card service); `scdaemon` 2.4.7-21+deb13u1+b5 (main, 1020 KB; GnuPG smart-card daemon); `sbsigntool` 0.9.4-3.2+deb13u1 (main, 402 KB; sign boot files for Secure Boot); `mokutil` 0.7.2-1 (main, 79 KB; manage Secure Boot keys); `shim-signed` 1.51~1+deb13u1+16.1-2~deb13u1 (main, 1.0 MB; signed first-stage bootloader); `clevis` 20-1 (main, 89 KB; automatic disk unlock (TPM, network)); `clevis-luks` 20-1 (main, 99 KB; unlock encrypted disks with clevis); `tang` 15-2 (main, 19 KB; network key server for clevis); `certbot` 4.0.0-2+deb13u1 (main, 169 KB; Let's Encrypt certificates); `lego` 4.9.1-2 (main, 22 MB; ACME client); `mkcert` 1.4.4-1+b18 (main, 4.1 MB; local development certificates); `acme.sh` 3.1.1-1 (main, 1.7 MB; shell ACME client).

**Anonymity and censorship**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `tor` | 0.4.9.15-0+deb13u1 | main | 5.8 MB | onion routing | testing 0.4.9.16-1; backports 0.4.9.11-1~bpo13+1 |
| `i2pd` | 2.56.0-1 | main | 29 MB | I2P router | testing 2.59.0-1+b1 |
| `dnscrypt-proxy` | 2.1.8+ds1-1+b4 | main | 12 MB | encrypted DNS | testing 2.1.21+ds1-1 |
| `knot-resolver` | 5.7.5-1 | main | 1.2 MB | resolver | absent from testing today (removed or renamed) |
| `bind9` | 1:9.20.30-1~deb13u1 | main | 893 KB | DNS server | testing 1:9.20.31-1 |
| `dnsmasq` | 2.91-1+deb13u2 | main | 155 KB | small DNS and DHCP | testing 2.93-3 |
| `squid` | 6.13-2+deb13u4 | main | 8.8 MB | caching proxy | testing 7.8-1 |

*Also in this group (8 more):* `tinyproxy` 1.11.2-1 (main, 78 KB; tiny proxy); `hashcat` 6.2.6+ds2-1 (main, 81 MB; password-strength auditing); `john` 1.9.0-2 (main, 471 KB; password-strength auditing); `aircrack-ng` 1:1.7+git20230807.4bf83f1a-2 (main, 2.4 MB; Wi-Fi security audit); `bettercap` 2.33.0-1+deb13u2 (main, 29 MB; network attack/audit toolkit); `sqlmap` 1.9.6-1 (main, 11 MB; web-app injection testing); `nikto` 1:2.1.5-3.1 (non-free, 1.8 MB; web server scanner); `hydra` 9.5-3 (main, 956 KB; login tester).

- **Looked for and not in Debian 13:** `snort`, `zeek`, `osquery`, `wazuh-agent`, `veracrypt`, `sops`, `gopass`, `vault`, `step-ca`, `grafana`, `kopia`, `metasploit-framework`, `burpsuite`, `kismet`.

### 2.8 Storage, backup and filesystems

We already ship Btrfs, snapper, restic is **not** shipped from Debian (we fetch 0.19.1; trixie has 0.18.0 and Go packages get limited security support). Debian 13 has a complete backup, forensics, and distributed-storage set. **Not in Debian 13:** `kopia`, `bcachefs-tools`, `minio`, `garage`, `seaweedfs`, `duplicati`.

**Count:** 72 packages in this area exist in trixie and are not shipped (72 are tools or applications; the rest are libraries, headers and docs). The tables show the most useful ones.

**Backup and sync**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `restic` | 0.18.0-1+b4 | main | 24 MB | backup with encryption (trixie 0.18.0; our image fetches a newer binary instead) | absent from testing today (removed or renamed) |
| `restic-rest-server` | 0.13.0-2 | main | 12 MB | receive restic backups from other boxes | testing 0.14.0-1 |
| `borgbackup` | 1.4.0-5 | main | 3.4 MB | deduplicating encrypted backup | testing 1.4.6~rc1-1 |
| `borgmatic` | 1.9.14-0.1 | main | 806 KB | config-driven borg | testing 2.2.1-2 |
| `duplicity` | 3.0.4-1+b1 | main | 2.7 MB | backup to any cloud or disk | testing 3.1.0-2+b1 |

*Also in this group (21 more):* `rclone` 1.60.1+dfsg-4 (main, 58 MB; copy to any cloud or drive); `rsnapshot` 1.5.1-1 (main, 412 KB; rsync snapshots); `bup` 0.33.7-1 (main, 703 KB; git-style backup); `rdiff-backup` 2.2.6-3+b1 (main, 1.1 MB; reverse-diff backup); `btrbk` 0.32.6-2 (main, 409 KB; Btrfs snapshot send/receive backup); `timeshift` 24.06.6-2 (main, 4.0 MB; desktop snapshot restore); `snapper-gui` 0git.960a94834f-6.1 (main, 155 KB; GUI for snapper); `btrfs-assistant` 2.1.1-1+deb13u1 (main, 608 KB; GUI for Btrfs and snapper); `syncthing` 1.29.5~ds1-2 (main, 22 MB; peer-to-peer file sync between devices); `syncthing-gtk` 0.9.4.4+ds+git20221205+12a9702d29ab-6 (main, 1.6 MB; its GUI); `nextcloud-desktop` 3.16.7-1~deb13u1 (main, 5.9 MB; sync client for a Nextcloud); `owncloud-client` 5.3.2.15463+dfsg-1 (main, 2.1 MB; sync client); `git-annex` 10.20250416-2 (main, 96 MB; keep large files in git, track copies on many disks); `git-lfs` 3.6.1-1+deb13u1 (main, 12 MB; large files in git); `rhash` 1.4.5-1 (main, 260 KB; checksum many files); `par2` 0.8.1-3 (main, 268 KB; repair data with parity files); `dar` 2.7.17-1+b20 (main, 2.0 MB; archive tool); `pigz` 2.8-1 (main, 153 KB; parallel gzip); `lz4` 1.10.0-4 (main, 143 KB; fast compression); `unar` 1.10.8+ds1-9 (main, 5.8 MB; unpack many archive types); `unrar-free` 1:0.3.1-1 (main, 61 KB; unpack RAR).

**Filesystems, disks and RAID**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `zfsutils-linux` | 2.3.9-0+deb13u1 | contrib | 1.8 MB | ZFS tools (contrib) | testing 2.4.4-1; backports 2.4.4-1~bpo13+1 |
| `zfs-dkms` | 2.3.9-0+deb13u1 | contrib | 18 MB | ZFS kernel module (contrib) | testing 2.4.4-1; backports 2.4.4-1~bpo13+1 |
| `lvm2` | 2.03.31-2 | main | 3.9 MB | logical volumes | same |
| `mdadm` | 4.4-11+deb13u1 | main | 1.2 MB | software RAID | testing 4.6-3 |
| `xfsprogs` | 6.13.0-2+deb13u1 | main | 4.1 MB | XFS tools | testing 7.2.0-1 |

*Also in this group (22 more):* `f2fs-tools` 1.16.0-1.1+b1 (main, 597 KB; flash-friendly file system); `ntfs-3g` 1:2022.10.3-5+deb13u3 (main, 1.5 MB; read and write Windows disks); `exfatprogs` 1.2.9-1+deb13u1 (main, 348 KB; exFAT tools); `erofs-utils` 1.8.6-1 (main, 615 KB; compressed read-only file system); `overlayroot` 0.18.debian14 (main, 63 KB; read-only root with overlay); `fuse-overlayfs` 1.14-1+b1 (main, 118 KB; overlay without root); `nfs-kernel-server` 1:2.8.3-1 (main, 789 KB; NFS server); `davfs2` 1.7.1-1 (main, 353 KB; mount WebDAV); `sshfs` 3.7.3-1.2~deb13u1 (main, 122 KB; mount over SSH); `s3fs` 1.95-1 (main, 800 KB; mount S3 buckets); `hdparm` 9.65+ds-1.1 (main, 246 KB; disk settings); `sg3-utils` 1.48-3~deb13u1 (main, 3.2 MB; SCSI tools); `gparted` 1.6.0-2 (main, 2.1 MB; partition editor); `partclone` 0.3.36+repack-1 (main, 2.5 MB; clone disks quickly); `fsarchiver` 0.8.8-1 (main, 279 KB; archive a file system); `clonezilla` 5.9.9-1 (main, 3.4 MB; disk cloning live image); `duf` 0.8.1-2+b9 (main, 2.5 MB; nicer df); `baobab` 48.0-2+b1 (main, 2.1 MB; disk usage map); `fdupes` 1:2.3.2-1 (main, 128 KB; find duplicate files); `rdfind` 1.6.0-1+b1 (main, 113 KB; find duplicate files); `jdupes` 1.28.0-1+deb13u1 (main, 122 KB; find duplicate files); `duperemove` 0.11.2-3+b1 (main, 278 KB; dedupe Btrfs).

**Recovery and forensics**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `testdisk` | 7.2-0.1 | main | 1.5 MB | recover lost partitions | same |
| `gddrescue` | 1.29-1 | main | 466 KB | rescue data from failing disks | testing 1.30-1 |
| `extundelete` | 0.2.4-3+b2 | main | 152 KB | recover deleted files | same |
| `scalpel` | 1.60+git20240110.6960eb2-1 | main | 89 KB | carve files from raw disks | same |
| `foremost` | 1.5.7-11+b2 | main | 102 KB | carve files from raw disks | same |

*Also in this group (6 more):* `sleuthkit` 4.12.1+dfsg-3 (main, 1.7 MB; disk forensics); `autopsy` 2.24-6 (main, 1.0 MB; forensics GUI); `dc3dd` 7.3.1-3 (main, 478 KB; forensic imaging); `guymager` 0.8.13-2+b1 (main, 1.0 MB; forensic imager); `partimage` 0.6.9-11+b1 (main, 733 KB; partition imaging); `hashdeep` 4.4+git20170824+ds-1 (main, 1.6 MB; audit file hashes).

**Distributed and cluster storage**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `ceph` | 18.2.7+ds-1+deb13u1 | main | 85 KB | distributed storage cluster | testing 20.2.5+ds-1 |
| `glusterfs-server` | 11.1-6 | main | 3.2 MB | distributed file system | testing 11.2-5 |
| `moosefs-master` | 4.57.5-1 | main | 1.3 MB | distributed file system | testing 4.59.2-1; backports 4.58.1-1~bpo13+1 |
| `drbd-utils` | 9.22.0-1.1 | main | 2.1 MB | block replication between two boxes | same |
| `pacemaker` | 3.0.0-2 | main | 1.2 MB | cluster manager | testing 3.0.3-2 |

*Also in this group (3 more):* `corosync` 3.1.9-2+deb13u1 (main, 961 KB; cluster messaging); `keepalived` 1:2.3.3-1 (main, 1.4 MB; floating IP failover); `haproxy` 3.0.11-1+deb13u4 (main, 5.5 MB; load balancer).

- **Looked for and not in Debian 13:** `kopia`, `bcachefs-tools`, `minio`, `garage`, `seaweedfs`, `duplicati`, `dust`, `bees`, `photorec` (testing only).

### 2.9 Networking and the server base

These are the services a home or field server tends to want next. Debian 13 has all of them as ordinary packages; none are in the image today except those already shipped (nftables, unbound, chrony, samba, avahi, wireguard-tools, coturn).

**Count:** 89 packages in this area exist in trixie and are not shipped (88 are tools or applications; the rest are libraries, headers and docs). The tables show the most useful ones.

**Servers and web**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `nginx` | 1.26.3-3+deb13u10 | main | 1.5 MB | general web server | testing 1.30.6-6 |
| `caddy` | 2.6.2-12+deb13u1 | main | 39 MB | web server with automatic HTTPS | testing 2.11.4-2; backports 2.11.2-1~bpo13+1 |
| `lighttpd` | 1.4.79-2 | main | 1.0 MB | tiny web server | testing 1.4.85-1 |
| `apache2` | 2.4.71-1~deb13u1 | main | 585 KB | classic web server | same |
| `haproxy` | 3.0.11-1+deb13u4 | main | 5.5 MB | load balancer | testing 3.4.9-1 |

*Also in this group (21 more):* `varnish` 7.7.0-3+deb13u2 (main, 3.2 MB; web cache); `squid` 6.13-2+deb13u4 (main, 8.8 MB; caching proxy); `postgresql-17` 17.12-0+deb13u1 (main, 57 MB; the database (pgvector, PostGIS ride on it)); `mariadb-server` 1:11.8.9+ds-0+deb13u1 (main, 53 MB; MySQL-compatible database); `redis` 5:8.0.2-3+deb13u3 (main, 29 KB; in-memory store); `nats-server` 2.10.27-1+b2 (main, 14 MB; the messaging server (OneMind fetches its own; Debian has 2.x)); `rabbitmq-server` 4.0.5-6+deb13u2 (main, 24 MB; message broker); `postfix` 3.10.13-0+deb13u1 (main, 3.9 MB; mail server); `exim4` 4.98.2-1+deb13u5 (main, 27 KB; mail server); `dovecot-imapd` 1:2.4.1+dfsg1-6+deb13u7 (main, 688 KB; mail storage); `opensmtpd` 7.6.0p1-1 (main, 1.5 MB; small mail server); `isync` 1.5.1-1 (main, 296 KB; sync mail to local folders); `notmuch` 0.39-1 (main, 351 KB; fast mail search); `neomutt` 20250510+dfsg-2 (main, 8.9 MB; terminal mail client); `aerc` 0.20.0-2+b1 (main, 18 MB; terminal mail client); `davical` 1.1.12-2.1 (main, 2.3 MB; calendar server); `sogo` 5.12.1-3+deb13u3 (main, 7.2 MB; groupware); `roundcube` 1.6.20+dfsg-0+deb13u1 (main, 9 KB; web mail); `prosody` 13.0.1-1+deb131u (main, 2.4 MB; Jabber/XMPP chat server); `ejabberd` 24.12-3+deb13u2 (main, 12 MB; scalable XMPP server); `mumble-server` 1.5.735-5+deb13u1 (main, 2.5 MB; voice chat).

**Containers, virtualisation and cluster tools**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `podman` | 5.4.2+ds1-2+b2 | main | 84 MB | daemonless containers | testing 5.8.10+ds1-1 |
| `podman-compose` | 1.3.0-1 | main | 248 KB | compose files for podman | testing 1.6.0-1 |
| `docker.io` | 26.1.5+dfsg1-9+deb13u1+b1 | main | 93 MB | Docker engine | testing 28.5.2+dfsg4-5 |
| `docker-compose` | 2.26.1-4 | main | 61 MB | compose | testing 2.40.3-3 |
| `buildah` | 1.39.3+ds1-1+b7 | main | 126 MB | build container images | testing 1.43.6+ds1-1 |

*Also in this group (21 more):* `skopeo` 1.18.0+ds1-1+b5 (main, 26 MB; copy images between registries (offline image packs)); `containerd` 1.7.24~ds1-6+deb13u1 (main, 116 MB; container runtime); `runc` 1.1.15+ds1-2+b4 (main, 10 MB; container runner); `crun` 1.21-1 (main, 2.0 MB; fast container runner); `kubernetes-client` 1.32.3+ds-2 (main, 102 KB; `kubectl`); `kind` 0.27.0-1+b2 (main, 11 MB; Kubernetes in Docker for tests); `incus` 6.0.4-2+deb13u12 (main, 22 KB; system containers and VMs (successor of LXD)); `lxd` 5.0.2+git20231211.1364ae4-9+deb13u7 (main, 54 MB; older LXD 5.0 (also packaged)); `lxc` 1:6.0.4-4+deb13u4 (main, 1.6 MB; Linux containers); `distrobox` 1.8.1.2-1 (main, 505 KB; run other Linux distributions' tools in a container); `snapd` 2.68.3-3+deb13u1+b7 (main, 70 MB; Snap support (not recommended)); `qemu-system-x86` 1:10.0.13+ds-0+deb13u1 (main, 63 MB; virtual machines); `libvirt-daemon-system` 11.3.0-3+deb13u3 (main, 16 KB; VM manager service); `virt-manager` 1:5.0.0-5+deb13u1 (main, 2.3 MB; VM GUI); `virtinst` 1:5.0.0-5+deb13u1 (main, 29 KB; VM command line); `gnome-boxes` 48.0-3+b1 (main, 6.5 MB; simple VM GUI); `vagrant` 2.3.7+git20230731.5fc64cde+dfsg-3+b1 (main, 4.2 MB; dev VMs); `nix-bin` 2.26.3+dfsg-1 (main, 12 MB; Nix package manager); `ansible` 12.0.0+dfsg-0+deb13u1 (main, 201 MB; configuration automation); `bpftrace` 0.23.2-1 (main, 9.9 MB; trace anything in the kernel); `bpftool` 7.5.0+6.12.117-1 (main, 2.2 MB; manage eBPF programs).

**Linux basics worth adding**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `tmux` | 3.5a-3 | main | 1.2 MB | terminal multiplexer | testing 3.8-1; backports 3.7c-1~bpo13+1 |
| `screen` | 4.9.1-3 | main | 1009 KB | terminal multiplexer | testing 5.0.2-1 |
| `git` | 1:2.47.3-0+deb13u1 | main | 48 MB | version control | testing 1:2.53.0-1; backports 1:2.53.0-1~bpo13+1 |
| `vim` | 2:9.1.1230-2+deb13u2 | main | 3.8 MB | editor | testing 2:9.2.0858-1+b1 |
| `mc` | 3:4.8.33-1+deb13u1 | main | 1.6 MB | file manager in the terminal | same |

*Also in this group (32 more):* `ranger` 1.9.4-2 (main, 1.1 MB; file manager in the terminal); `btop` 1.3.2-0.1 (main, 1.6 MB; modern system monitor); `fastfetch` 2.40.4+dfsg-1 (main, 1.8 MB; system summary); `bat` 0.25.0-2+b2 (main, 5.4 MB; cat with colours); `eza` 0.21.0-1+b1 (main, 1.6 MB; modern ls); `zoxide` 0.9.7-1+b1 (main, 1.1 MB; smarter cd); `tig` 2.5.8-1+b1 (main, 1.2 MB; git viewer); `lazygit` 0.50.0+ds1-1+b2 (main, 23 MB; git terminal UI); `shellcheck` 0.10.0-1 (main, 34 MB; shell script checker); `plocate` 1.1.23-1 (main, 576 KB; instant file search); `inotify-tools` 4.23.9.0-2+b1 (main, 161 KB; watch files for changes); `smem` 1.5-3 (main, 38 KB; memory per process); `sysstat` 12.7.5-2 (main, 1.9 MB; long-term CPU and disk stats); `iotop` 0.6-42-ga14256a-0.3+b1 (main, 108 KB; disk use per program); `powertop` 2.15-4 (main, 701 KB; shipped via TLP only); `tlp` 1.8.0-1 (main, 844 KB; laptop power); `upower` 1.90.9-1 (main, 321 KB; battery and UPS info); `apcupsd` 3.14.14-5 (main, 903 KB; APC UPS daemon); `acpid` 1:2.0.34-1+b1 (main, 158 KB; power button events); `needrestart` 3.11-1 (main, 330 KB; restart services after updates); `debsums` 3.0.2.3 (main, 107 KB; verify installed files); `debsecan` 0.4.20.1 (main, 109 KB; shipped); `unattended-upgrades` 2.12 (main, 317 KB; automatic security updates); `apt-cacher-ng` 3.7.5-1 (main, 1.9 MB; cache packages for many boxes); `aptly` 1.6.1+ds1-3 (main, 31 MB; private package repository); `reprepro` 5.4.6+really5.3.2-1+deb13u1 (main, 1.2 MB; simple apt repository); `apt-mirror` 0.5.4-2 (main, 69 KB; mirror Debian); `debmirror` 1:2.47+deb13u1 (main, 139 KB; mirror Debian); `live-build` 1:20250505+deb13u1 (main, 787 KB; build live ISO images); `debootstrap` 1.0.141 (main, 325 KB; bootstrap a Debian tree); `mmdebstrap` 1.5.7-1+deb13u1 (main, 574 KB; reproducible bootstrap); `fakeroot` 1.37.1.1-1 (main, 225 KB; build as non-root).

- **Looked for and not in Debian 13:** `k3s`, `traefik`, `envoy`, `cpufrequtils`, `nextcloud`, `step-cli`, `telegraf`, `netdata`.

### 2.10 Desktop, terminals and customization

**Debian 13 has every terminal and Wayland compositor a power-user desktop wants except Ghostty, WezTerm, Zellij, Helix, niri, river and Hyprland.** Hyprland (0.55.2) is in trixie-backports and in testing, with its `hypr*` family and `quickshell`. We ship `labwc`, `cage`, `foot`, `waybar`, `fuzzel`, `mako`, `swaylock`, `kanshi`.

**Count:** 97 packages in this area exist in trixie and are not shipped (97 are tools or applications; the rest are libraries, headers and docs). The tables show the most useful ones.

**Terminal emulators**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `alacritty` | 0.15.1-3 | main | 8.7 MB | GPU-accelerated terminal | testing 0.17.0-2 |
| `kitty` | 0.41.1-2+deb13u2 | main | 22 MB | GPU terminal with images and tabs | testing 0.48.2-2 |
| `konsole` | 4:25.04.2-1 | main | 7.3 MB | KDE terminal | testing 4:26.08.3-1 |
| `gnome-terminal` | 3.56.2-2 | main | 961 KB | GNOME terminal | testing 3.60.0-6 |
| `terminator` | 2.1.4-4 | main | 2.2 MB | split-pane terminal | testing 2.1.6-1 |

*Also in this group (16 more):* `tilix` 1.9.6-3 (main, 3.5 MB; tiling terminal); `xfce4-terminal` 1.1.4-1 (main, 2.2 MB; Xfce terminal); `lxterminal` 0.4.1-1 (main, 594 KB; light terminal); `sakura` 3.8.9-1 (main, 267 KB; simple terminal); `qterminal` 2.1.0-1 (main, 608 KB; Qt terminal); `guake` 3.10-2 (main, 1.7 MB; drop-down terminal); `yakuake` 25.04.0-1 (main, 2.7 MB; drop-down terminal); `blackbox-terminal` 0.14.0-5 (main, 902 KB; GTK4 terminal); `gnome-console` 48.0.1-2+b1 (main, 928 KB; simple GNOME terminal); `ptyxis` 48.5-1~deb13u1 (main, 2.0 MB; GNOME container-aware terminal); `cool-retro-term` 1.2.0+ds2-4 (main, 2.0 MB; retro-look terminal); `rxvt-unicode` 9.31-3+b2 (main, 3.3 MB; classic light terminal); `xterm` 398-1 (main, 2.5 MB; the original); `zutty` 0.16.2.20241020+dfsg1-1 (main, 507 KB; fast X terminal); `terminology` 1.14.0-1 (main, 974 KB; Enlightenment terminal); `stterm` 0.9.2-1 (main, 123 KB; suckless terminal).

**Wayland compositors and window managers**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `sway` | 1.10.1-2 | main | 976 KB | i3-style tiling compositor | testing 1.12-2 |
| `wayfire` | 0.9.0-5 | main | 9.8 MB | animated compositor | absent from testing today (removed or renamed) |
| `weston` | 14.0.2-1 | main | 4.9 MB | reference compositor | testing 16.0.2-1 |
| `mutter` | 48.7-0+deb13u1 | main | 217 KB | GNOME's compositor | testing 51.0-3 |
| `kwin-wayland` | 4:6.3.6-1+deb13u1 | main | 1.8 MB | KDE's compositor | testing 4:6.7.4-2+b1 |

*Also in this group (8 more):* `phoc` 0.46.0-1 (main, 515 KB; phone-style compositor); `wlmaker` 0.5-1 (main, 830 KB; Window-Maker-style compositor); `i3-wm` 4.24-1 (main, 2.5 MB; tiling X window manager); `openbox` 3.6.1-12+b2 (main, 1.2 MB; light X window manager); `herbstluftwm` 0.9.5-3+b1 (main, 2.1 MB; tiling X window manager); `budgie-desktop` 10.9.2-8 (main, 56 KB; Budgie desktop); `plasma-desktop` 4:6.3.6-1 (main, 7.5 MB; KDE Plasma); `gnome-shell` 48.7-0+deb13u2 (main, 6.5 MB; GNOME Shell).

**Bars, launchers, notifications, screens**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `polybar` | 3.7.2-1 | main | 3.1 MB | X bar | same |
| `yambar` | 1.11.0-1 | main | 433 KB | Wayland bar | absent from testing today (removed or renamed) |
| `wofi` | 1.4.1-1+b2 | main | 168 KB | launcher | testing 1.5.3-1 |
| `rofi` | 1.7.5-0.1+b2 | main | 1018 KB | launcher | testing 2.0.0-0.2 |
| `tofi` | 0.9.1-2+b1 | main | 165 KB | fast launcher | same |

*Also in this group (22 more):* `bemenu` 0.6.15+dfsg-1+b4 (main, 81 KB; dmenu-style); `wmenu` 0.1.9-2 (main, 117 KB; dmenu-style for Wayland); `dunst` 1.12.2-1 (main, 387 KB; notifications); `fnott` 1.7.1+ds-1 (main, 268 KB; notifications); `sway-notification-center` 0.11.0-1 (main, 765 KB; notification centre); `wlogout` 1.2.2-1 (main, 177 KB; logout menu); `gtklock` 4.0.0-1 (main, 87 KB; lock screen); `wlsunset` 0.3.0-1 (main, 45 KB; night colour); `gammastep` 2.0.9-1+b1 (main, 787 KB; night colour); `wob` 0.14.2-1 (main, 59 KB; on-screen bars); `slurp` 1.5.0-1 (main, 69 KB; region picker); `swappy` 1.5.1-2 (main, 154 KB; screenshot annotation); `wf-recorder` 0.5.0-2 (main, 152 KB; screen recording); `cliphist` 0.5.0-1+b9 (main, 2.0 MB; clipboard history); `wtype` 0.4-3 (main, 36 KB; type text on Wayland); `swaybg` 1.2.1-1 (main, 57 KB; wallpaper); `wdisplays` 1.1.1-1+b2 (main, 160 KB; monitor layout GUI); `nwg-displays` 0.3.20-2 (main, 132 KB; monitor layout GUI); `nwg-look` 1.0.2-1+b3 (main, 4.4 MB; GTK theme settings); `lxappearance` 0.6.4-1 (main, 568 KB; GTK theme settings); `qt5ct` 1.8-2+b1 (main, 957 KB; Qt theme settings); `qt6ct` 0.10-2+b1 (main, 762 KB; Qt theme settings).

**Themes, icons, fonts**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `arc-theme` | 20221218-1 | main | 8.2 MB | flat GTK theme | same |
| `numix-gtk-theme` | 2.6.7-7 | main | 2.2 MB | GTK theme | testing 2.6.7+git20210608.ad4b345-2 |
| `breeze-gtk-theme` | 6.3.4-1 | main | 1.5 MB | KDE-style GTK theme | testing 6.7.4-1 |
| `gnome-themes-extra` | 3.28-4 | main | 534 KB | extra GNOME themes | same |
| `yaru-theme-gtk` | 24.04.3-1 | main | 28 MB | Ubuntu-style theme | testing 25.10.3-3 |

*Also in this group (18 more):* `papirus-icon-theme` 20250501-1 (main, 183 MB; popular icon set); `bibata-cursor-theme` 2.0.6-1 (main, 174 MB; cursor set); `fonts-jetbrains-mono` 2.304+ds-5 (main, 7.3 MB; programmer font); `fonts-firacode` 6.2-2 (main, 2.9 MB; ligature font); `fonts-hack` 3.003-3 (main, 2.4 MB; programmer font); `fonts-noto` 20201225-2 (main, 31 KB; broad language coverage); `fonts-noto-color-emoji` 2.051-0+deb13u1 (main, 11 MB; colour emoji); `fonts-font-awesome` 5.0.10+really4.7.0~dfsg-4.1 (main, 1.3 MB; icon font for bars); `fonts-inter` 4.1+ds-1 (main, 21 MB; UI font); `fonts-roboto` 2:0~20170802-4 (main, 13 KB; UI font); `fonts-liberation` 1:2.1.5-3 (main, 4.2 MB; Arial/Times metrics); `fonts-ubuntu` 0.83-6 (non-free, 4.2 MB; Ubuntu fonts); `fonts-cascadia-code` 2407.24-1 (main, 14 MB; terminal font); `fonts-ibm-plex` 6.1.1-1 (contrib, 41 MB; IBM Plex); `fonts-powerline` 2.8.4-1 (main, 26 KB; prompt symbols); `fonts-lato` 2.015-1 (main, 11 MB; UI font); `fonts-open-sans` 1.11-2 (main, 2.8 MB; UI font); `fonts-opendyslexic` 20160623-4 (main, 629 KB; dyslexia-friendly font).

**Shells and terminal tools**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `fish` | 4.0.2-1 | main | 9.3 MB | friendly shell | testing 4.9.3-1 |
| `zsh` | 5.9-8+b25 | main | 2.4 MB | powerful shell | testing 5.9.2-1+b2 |
| `zsh-autosuggestions` | 0.7.1-1 | main | 46 KB | grey history suggestions | same |
| `zsh-syntax-highlighting` | 0.8.0-2 | main | 168 KB | coloured command line | same |
| `starship` | 1.22.1-5 | main | 7.2 MB | cross-shell prompt | testing 1.27.0-3 |

*Also in this group (8 more):* `tmux` 3.5a-3 (main, 1.2 MB; terminal multiplexer); `btop` 1.3.2-0.1 (main, 1.6 MB; system monitor); `fastfetch` 2.40.4+dfsg-1 (main, 1.8 MB; system summary); `lf` 34+ds-2+b1 (main, 5.5 MB; terminal file manager); `broot` 1.46.3-2 (main, 11 MB; tree file navigator); `gum` 0.14.4-1+b6 (main, 20 MB; pretty shell scripts); `glow` 2.0.0-1+b5 (main, 17 MB; render Markdown in terminal); `delta` 2006.08.03-13 (main, 92 KB; nicer git diffs).

**In testing or backports only (not in trixie proper):**

| Package | Where | Version | What it gives |
|---|---|---|---|
| `hyprland` | backports and testing | 0.55.2+ds-1~bpo13+1 | dynamic tiling compositor (backports and testing only) |
| `waydroid` | backports and testing | 1.6.3+ds-3~bpo13+1 | Android apps (backports and testing only) |
| `ydotool` | backports and testing | 1.0.4-2~bpo13+1 | scripted input (backports and testing only) |
| `hyprlock` | backports and testing | 0.9.6-1~bpo13+1 | Hyprland lock (backports and testing) |
| `quickshell` | backports and testing | 0.3.0-1~bpo13+1 | build custom shells (backports and testing) |

- **Family:** Fonts (`fonts-*`): **527** packages (526 excluding libraries, headers and docs).
- **Family:** Icon and GTK/Qt themes: **54** packages (54 excluding libraries, headers and docs).
- **Looked for and not in Debian 13:** `ghostty`, `wezterm`, `zellij`, `helix`, `niri`, `river`, `hikari`, `swayfx`, `eww`, `ironbar`, `swaync`, `nwg-panel`, `kvantum`, `nushell`, `neofetch`, `bottom`, `yazi`, `st`, `hyprland` (testing and backports only).

### 2.11 Developer workstation

Debian 13 has compilers and toolchains for nearly every mainstream language, editors, containers and VMs. **Not in Debian 13:** `uv`, `deno`, `bun`, `zig`, `julia`, `dotnet-sdk-8.0`, `terraform`/`opentofu`, `helm`, `k3s`, `codium`/`code`, `openjdk-17`, `lite-xl`, `helix`.

**Count:** 70 packages in this area exist in trixie and are not shipped (70 are tools or applications; the rest are libraries, headers and docs). The tables show the most useful ones.

**Languages and build tools**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `g++` | 4:14.2.0-1 | main | 13 KB | C++ compiler | testing 4:16.2.0-1 |
| `clang` | 1:19.0-63 | main | 20 KB | LLVM C compiler | testing 1:21.1.8-74 |
| `llvm` | 1:19.0-63 | main | 110 KB | LLVM tools | testing 1:21.1.8-74 |
| `rustc` | 1.85.1+dfsg1-1+deb13u1 | main | 12 MB | Rust compiler | testing 1.99.1+dfsg1-1; backports 1.98.1+dfsg1-1~bpo13+1 |
| `cargo` | 1.85.1+dfsg1-1+deb13u1 | main | 23 MB | Rust package tool | testing 1.99.1+dfsg1-1; backports 1.98.1+dfsg1-1~bpo13+1 |

*Also in this group (30 more):* `golang-go` 2:1.24~2 (main, 69 KB; Go compiler (Go 1.24)); `nodejs` 20.19.2+dfsg-1+deb13u3 (main, 2.3 MB; Node.js); `npm` 9.2.0~ds1-3 (main, 2.9 MB; Node package manager); `yarnpkg` 4.1.0+dfsg-1 (main, 9.1 MB; Yarn); `python3-pip` 25.1.1+dfsg-1 (main, 9.9 MB; Python packages); `python3-venv` 3.13.5-1 (main, 6 KB; Python virtual environments); `pipx` 1.7.1-1 (main, 3.6 MB; install Python tools in isolation); `python3-poetry` 2.1.2+dfsg-1+deb13u1 (main, 1.0 MB; Python project tool); `ruby` 1:3.3+b1 (main, 32 KB; Ruby); `default-jdk` 2:1.21-76 (main, 6 KB; Java); `openjdk-21-jdk` 21.0.13+9-1~deb13u2 (main, 3.6 MB; Java 21); `kotlin` 1.3.31+ds1-3 (main, 281 MB; Kotlin); `php8.4-cli` 8.4.27-1~deb13u1 (main, 5.9 MB; PHP); `lua5.4` 5.4.7-1+b2 (main, 476 KB; Lua); `luajit` 2.1.0+openresty20250117-2 (main, 614 KB; fast Lua); `ghc` 9.6.6-4 (main, 691 MB; Haskell); `ocaml` 5.3.0-3 (main, 95 MB; OCaml); `erlang` 1:27.3.4.1+dfsg-1+deb13u4 (main, 30 KB; Erlang); `elixir` 1.18.3.dfsg-1 (main, 8.6 MB; Elixir); `cmake` 3.31.6-2 (main, 40 MB; build system); `meson` 1.7.0-1 (main, 3.8 MB; build system); `ninja-build` 1.12.1-1 (main, 401 KB; build tool); `bazel-bootstrap` 4.2.3+ds-11 (main, 1.9 MB; Bazel bootstrap); `gdb` 16.3-1 (main, 12 MB; debugger); `lldb` 1:19.0-63 (main, 21 KB; LLVM debugger); `valgrind` 1:3.24.0-3 (main, 82 MB; memory checker); `strace` 6.13+ds-1 (main, 3.0 MB; trace system calls); `ltrace` 0.7.91~git20230705.8eabf68-4+b1 (main, 420 KB; trace library calls); `linux-perf` 6.12.117-1 (main, 21 MB; performance profiler); `sysprof` 48.0-2 (main, 4.8 MB; system profiler).

**Editors and version control**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `neovim` | 0.10.4-8+deb13u1 | main | 7.6 MB | modern Vim | testing 0.12.6-2 |
| `vim` | 2:9.1.1230-2+deb13u2 | main | 3.8 MB | classic editor | testing 2:9.2.0858-1+b1 |
| `emacs` | 1:30.1+1-6+deb13u1 | main | 54 KB | the extensible editor | testing 1:30.2+1-11 |
| `micro` | 2.0.14-1+b6 | main | 14 MB | easy terminal editor | testing 2.0.15-3 |
| `geany` | 2.0-2 | main | 4.8 MB | light IDE | testing 2.1-2 |

*Also in this group (12 more):* `kate` 4:25.04.3-2 (main, 9.7 MB; KDE editor); `gedit` 48.1-4 (main, 1.3 MB; GNOME editor); `gnome-builder` 48.0-2+b1 (main, 13 MB; GNOME IDE); `kakoune` 2024.05.18-2 (main, 4.2 MB; modal editor); `git-lfs` 3.6.1-1+deb13u1 (main, 12 MB; large files); `gh` 2.46.0-3 (main, 34 MB; GitHub command line); `glab` 1.53.0-1+b3 (main, 27 MB; GitLab command line); `mercurial` 7.0.1-2 (main, 1.3 MB; Mercurial); `subversion` 1.14.5-3 (main, 4.7 MB; Subversion); `fossil` 1:2.26-2 (main, 5.4 MB; single-file VCS with wiki); `tig` 2.5.8-1+b1 (main, 1.2 MB; git viewer); `lazygit` 0.50.0+ds1-1+b2 (main, 23 MB; git UI).

**Debian packaging and image building**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `devscripts` | 2.25.15+deb13u1 | main | 2.6 MB | Debian package scripts | testing 2.26.18; backports 2.26.11~bpo13+1 |
| `sbuild` | 0.89.3+deb13u4 | main | 285 KB | clean-room package builds | testing 0.91.11; backports 0.91.11~bpo13+1 |
| `pbuilder` | 0.231.1 | main | 941 KB | clean-room package builds | testing 0.231.3 |
| `lintian` | 2.122.0+deb13u1 | main | 6.9 MB | package checker | testing 2.144.0 |
| `dh-make` | 2.202503 | main | 166 KB | start a Debian package | testing 2.202601 |

*Also in this group (13 more):* `equivs` 2.3.2 (main, 51 KB; make dummy packages); `live-build` 1:20250505+deb13u1 (main, 787 KB; build live ISOs); `debootstrap` 1.0.141 (main, 325 KB; bootstrap a Debian tree); `mmdebstrap` 1.5.7-1+deb13u1 (main, 574 KB; reproducible bootstrap); `apt-cacher-ng` 3.7.5-1 (main, 1.9 MB; caching package proxy); `aptly` 1.6.1+ds1-3 (main, 31 MB; private repositories); `reprepro` 5.4.6+really5.3.2-1+deb13u1 (main, 1.2 MB; apt repository tool); `tasksel` 3.81 (main, 348 KB; task selector); `synaptic` 0.91.7 (main, 7.6 MB; package GUI); `aptitude` 0.8.13-7 (main, 4.5 MB; package TUI); `nala` 0.16.0 (main, 747 KB; nicer apt front end); `apt-file` 3.3 (main, 89 KB; find which package owns a file); `apt-listchanges` 4.8 (main, 553 KB; show changelogs).

- **Family:** Rust crates (`librust-*-dev`): **3250** packages (0 excluding libraries, headers and docs).
- **Family:** Go libraries (`golang-*-dev`): **2363** packages (0 excluding libraries, headers and docs).
- **Family:** Perl modules (`lib*-perl`): **4270** packages (0 excluding libraries, headers and docs).
- **Family:** Python 3 modules (`python3-*`): **5291** packages (5208 excluding libraries, headers and docs).
- **Family:** Node modules (`node-*`): **1699** packages (1693 excluding libraries, headers and docs).
- **Family:** Ruby gems (`ruby-*`): **1260** packages (1238 excluding libraries, headers and docs).
- **Looked for and not in Debian 13:** `uv`, `deno`, `bun`, `zig`, `julia`, `dotnet-sdk-8.0`, `terraform`, `opentofu`, `helm`, `packer`, `minikube`, `virtualbox`, `codium`, `code`, `lite-xl`, `helix`, `openjdk-17-jdk`.

### 2.12 Media, cameras and NVR

Debian 13 has a complete home-media and camera-recording stack. **Not in Debian 13:** `jellyfin`, `navidrome`, `frigate`, `go2rtc`, `mediamtx`, RealSense (`librealsense2`), DepthAI, `libcamera-apps` (Raspberry Pi's `rpicam-apps`), `onvif` tools, `ispy`.

**Count:** 181 packages in this area exist in trixie and are not shipped (178 are tools or applications; the rest are libraries, headers and docs). The tables show the most useful ones.

**Cameras and recording**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `motion` | 4.7.0-3 | main | 2.2 MB | motion-detecting camera recorder | testing 4.7.1-2 |
| `zoneminder` | 1.36.35+dfsg1-1 | main | 39 MB | full camera surveillance system with web view | testing 1.36.37+dfsg1-1.1 |
| `v4l-utils` | 1.30.1-1 | main | 2.7 MB | camera controls | testing 1.32.0-5 |
| `v4l2loopback-dkms` | 0.15.0-2 | main | 157 KB | virtual cameras | testing 0.15.4-2 |
| `libcamera-tools` | 0.4.0-7 | main | 1.2 MB | modern camera stack tools | testing 0.7.2-1; backports 0.7.1-1~bpo13+1 |

*Also in this group (14 more):* `python3-libcamera` 0.4.0-7 (main, 1.2 MB; libcamera in Python); `gstreamer1.0-libcamera` 0.4.0-7 (main, 217 KB; libcamera inside GStreamer); `gstreamer1.0-rtsp` 1.26.2-1 (main, 140 KB; stream cameras over RTSP); `guvcview` 2.2.1-1 (main, 455 KB; webcam capture); `cheese` 44.1-5 (main, 474 KB; simple webcam app); `webcamoid` 9.2.3-1 (main, 1.8 MB; webcam effects); `fswebcam` 20140113-2 (main, 131 KB; capture from scripts); `streamer` 3.107-4 (main, 172 KB; capture and timelapse); `ustreamer` 5.4-1+b1 (main, 471 KB; MJPEG streamer); `uvcdynctrl` 0.2.5-5 (main, 64 KB; UVC camera settings); `gphoto2` 2.5.28-3 (main, 947 KB; control DSLR cameras); `gphotofs` 0.5-6+b2 (main, 46 KB; mount a camera); `zbar-tools` 0.23.93-8 (main, 99 KB; QR code reader); `ffmpeg` 7:7.1.5-0+deb13u1 (main, 2.6 MB; convert and stream any audio or video).

**Players, servers, streaming**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `vlc` | 3.0.24-0+deb13u1 | main | 204 KB | universal player and streaming server | same |
| `mpv` | 0.40.0-3+deb13u1 | main | 3.4 MB | minimal player | testing 0.42.0-3 |
| `kodi` | 2:21.2+dfsg-4 | main | 100 KB | media centre | testing 2:21.3+dfsg-2+b1 |
| `minidlna` | 1.3.3+dfsg-1.1+b1 | main | 442 KB | simple DLNA media server | same |
| `gerbera` | 2.4.1+dfsg-1 | main | 5.9 MB | UPnP/DLNA media server | testing 3.3.0+dfsg-1+b1 |

*Also in this group (13 more):* `gmediarender` 0.3-1 (main, 166 KB; DLNA renderer); `rygel` 0.44.2-1 (main, 3.0 MB; UPnP service); `mpd` 0.24.4-1 (main, 2.8 MB; music player daemon); `mopidy` 3.4.2-3 (main, 502 KB; extensible music server); `icecast2` 2.4.4-4+b2 (main, 2.0 MB; internet radio server); `darkice` 1.5-1 (main, 471 KB; live audio streamer); `liquidsoap` 2.3.2-2+b1 (main, 51 MB; radio automation); `ices2` 2.0.3-1+b1 (main, 186 KB; stream source); `butt` 1.45.0-1 (main, 1.3 MB; broadcast tool); `handbrake-cli` 1.9.2+ds1-1 (main, 1.6 MB; transcode video); `mkvtoolnix` 92.0-1+deb13u1 (main, 28 MB; edit MKV files); `obs-studio` 30.2.3+dfsg-3 (main, 23 MB; streaming and screen recording); `mumble` 1.5.735-5+deb13u1 (main, 12 MB; voice chat client).

**Creative tools**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `blender` | 4.3.2+dfsg-2 | main | 91 MB | 3D and video | testing 5.2.3+dfsg-1+b1 |
| `gimp` | 3.0.4-3+deb13u11 | main | 31 MB | image editor | testing 3.2.8-1+b1 |
| `krita` | 1:5.2.9+dfsg-1+deb13u1 | main | 88 MB | painting | testing 1:5.3.4.1+dfsg-1+b2 |
| `inkscape` | 1.4-6 | main | 109 MB | vector graphics | testing 1.4.3-2+b3 |
| `darktable` | 5.0.1-2 | main | 33 MB | RAW photo workflow | testing 5.4.1-1+b5; backports 5.4.1-1~bpo13+1 |

*Also in this group (19 more):* `rawtherapee` 5.11-2+b2 (main, 26 MB; RAW converter); `digikam` 4:8.6.0-1 (main, 309 KB; photo manager); `shotwell` 0.32.10-1 (main, 6.2 MB; photo manager); `audacity` 3.7.3+dfsg-1 (main, 29 MB; audio editor); `ardour` 1:8.12.0+ds-1 (main, 72 MB; recording studio); `lmms` 1.2.2+dfsg1-6+b4 (main, 15 MB; music production); `musescore3` 3.2.3+dfsg2-19 (main, 21 MB; notation); `easyeffects` 7.2.3-1 (main, 8.0 MB; audio effects); `calf-plugins` 0.90.3-4+b1 (main, 23 MB; audio plugins); `jackd2` 1.9.22~dfsg-4 (main, 795 KB; pro audio server); `kdenlive` 24.12.3-2+deb13u1 (main, 12 MB; video editor); `shotcut` 25.03.29+ds-1 (main, 5.8 MB; video editor); `openshot-qt` 3.1.1+dfsg1-3 (main, 137 MB; video editor); `pitivi` 2023.03-2+b1 (main, 9.1 MB; video editor); `flowblade` 2.20-1 (main, 41 MB; video editor); `peek` 1.5.1+git20230114-1+b1 (main, 959 KB; GIF recorder); `vokoscreen-ng` 4.4.0-1 (main, 4.3 MB; screen recorder); `simplescreenrecorder` 0.4.4-6 (main, 3.8 MB; screen recorder); `scribus` 1.6.3+dfsg-0.2+b2 (main, 31 MB; page layout).

- **Maintained by the Debian team named in the Maintainer field** (Multimedia): 1256 packages not shipped.
- **Debian Pure Blend task lists used (second source):** `multimedia-video` 145 listed, 69 in trixie and not shipped, 76 not in trixie; `multimedia-players` 91 listed, 41 in trixie and not shipped, 50 not in trixie; `multimedia-photography` 77 listed, 42 in trixie and not shipped, 35 not in trixie.
- **Named by those blends but missing from trixie (144):** `2mandvd`, `advene`, `animal`, `animata`, `aqualung`, `audiotools`, `avidemux`, `baka-mplayer`, `beatbox`, `blimp`, `bombono-dvd`, `booh`, `browser-plugin-vlc`, `camorama`….
- **Looked for and not in Debian 13:** `jellyfin`, `navidrome`, `frigate`, `go2rtc`, `mediamtx`, `librealsense2`, `rpicam-apps`, `libcamera-apps`, `onvif-cli`, `ispy`, `openalpr`, `mjpeg-streamer`.

### 2.13 Energy and solar

Debian 13 has UPS, power-monitoring and industrial-protocol tools, but **no Victron VE.Direct or Venus OS tools, no OpenEnergyMonitor, no `emoncms`**. The workable route is Modbus (`python3-pymodbus`, `mbpoll`) or MQTT bridges to the inverter, with the UPS stack already shipped (`nut-client`, `nut-server`).

**Count:** 27 packages in this area exist in trixie and are not shipped (23 are tools or applications; the rest are libraries, headers and docs). The tables show the most useful ones.

**UPS, batteries and power**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `apcupsd` | 3.14.14-5 | main | 903 KB | APC UPS daemon | same |
| `nut-snmp` | 2.8.1-5+deb13u1 | main | 919 KB | network UPS over SNMP | absent from testing today (removed or renamed) |
| `nut-modbus` | 2.8.1-5+deb13u1 | main | 1.2 MB | UPS over Modbus | absent from testing today (removed or renamed) |
| `nut-monitor` | 2.8.1-5+deb13u1 | main | 638 KB | UPS monitor GUI | absent from testing today (removed or renamed) |
| `upower` | 1.90.9-1 | main | 321 KB | battery and power info | testing 1.91.5-1+b1 |

*Also in this group (7 more):* `tlp` 1.8.0-1 (main, 844 KB; power tuning); `tlp-rdw` 1.8.0-1 (main, 44 KB; radio-device power handling); `laptop-mode-tools` 1.74-1.4 (main, 392 KB; power saving); `powerstat` 0.04.05-1 (main, 71 KB; measure power use); `acpid` 1:2.0.34-1+b1 (main, 158 KB; power button events); `pm-utils` 1.4.1-21 (main, 273 KB; suspend tools); `solaar` 1.1.14-4 (main, 1.9 MB; Logitech receivers and battery).

**Meters, inverters, protocols**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `python3-pymodbus` | 3.8.6-2 | main | 557 KB | talk to solar inverters and meters over Modbus | testing 3.15.0-2 |
| `python3-umodbus` | 1.0.4-2 | main | 625 KB | simple Modbus | same |
| `mbpoll` | 1.5.2-1 | main | 77 KB | command-line Modbus test | same |
| `libmodbus-dev` | 3.1.11-2 | main | 122 KB | Modbus C library | testing 3.2.0-1 |
| `libopen62541-1.4-tools` | 1.4.11.1-1 | main | 9.2 MB | OPC UA | testing 1.4.18-1 |

*Also in this group (10 more):* `libsnap7-1` 1.4.2+dfsg-1+b1 (main, 242 KB; Siemens PLC); `liblib60870-2` 2.3.4-1 (main, 313 KB; IEC 60870-5 grid protocols); `python3-can` 4.5.0-1 (main, 1.0 MB; CAN bus (batteries, EV)); `can-utils` 2023.03-1 (main, 726 KB; CAN tools); `ser2net` 4.6.4-1 (main, 235 KB; serial to network); `influxdb` 1.6.7~rc0-2+b12 (main, 17 MB; time-series store); `rrdtool` 1.7.2-4.2+b5 (main, 1.0 MB; graphs); `collectd` 5.12.0-26 (main, 158 KB; sampling); `victoria-metrics` 1.112.0+ds1-2 (main, 148 MB; metrics store); `prometheus` 2.53.3+ds1-2 (main, 86 MB; metrics and alerts).

**In testing or backports only (not in trixie proper):**

| Package | Where | Version | What it gives |
|---|---|---|---|
| `wmbusmeters` | backports and testing | 1.20.0-1~bpo13+1 | not in trixie |

- **Looked for and not in Debian 13:** `victron`, `venus-os`, `python3-vedirect`, `openenergymonitor`, `emoncms`, `wmbusmeters` (testing and backports only), `python3-minimalmodbus`.

### 2.14 Medical and emergency

The Debian Med blend is large (`med-bio` alone lists about 980 packages); most of it is bioinformatics, not field medicine. The pieces that matter for a box: patient-record and imaging servers, DICOM tools, and offline reference (Kiwix medical ZIMs come from kiwix.org, not Debian). **Not in Debian 13:** `openmrs`, `openemr`, `gnuhealth`, `freemedforms`, `weasis`, `3dslicer`. There is no first-aid content package.

**Count:** 124 packages in this area exist in trixie and are not shipped (121 are tools or applications; the rest are libraries, headers and docs). The tables show the most useful ones.

**Clinical systems and records**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `gnumed-client` | 1.8.21+dfsg-1 | main | 9.6 MB | free practice/EMR client | testing 1.8.25+dfsg-1 |
| `gnumed-server` | 22.31-1 | main | 40 MB | its database server | testing 22.35-1 |
| `orthanc` | 1.12.7+dfsg-4 | main | 11 MB | lightweight DICOM (medical image) server | testing 1.13.1+dfsg-2 |
| `orthanc-dicomweb` | 1.20+dfsg-1 | main | 16 MB | web API for DICOM | testing 1.24+dfsg-1+b2 |
| `dcmtk` | 3.6.9-5+deb13u3 | main | 3.6 MB | DICOM toolkit | testing 3.7.0+really3.7.0-7 |

*Also in this group (17 more):* `dicom3tools` 1.00~20240118131615-1 (main, 74 MB; DICOM file tools); `python3-pydicom` 2.4.3-2 (main, 7.3 MB; read DICOM in Python); `python3-hl7` 0.4.5-3 (main, 117 KB; HL7 messages in Python); `tryton-server` 7.0.30-1+deb13u2 (main, 5.5 MB; ERP platform (used for health modules)); `tryton-client` 7.0.24-1 (main, 2.3 MB; its client); `med-practice` 3.9.0 (main, 30 KB; Debian Med practice-management task); `med-his` 3.9.0 (main, 30 KB; Debian Med hospital information systems task); `med-tools` 3.9.0 (main, 30 KB; Debian Med general tools task); `med-imaging` 3.9.0 (main, 30 KB; Debian Med imaging task (about 136 packages)); `med-all` 3.9.0 (main, 14 KB; the full Debian Med selection); `oscar` 1.5.3-2 (main, 8.0 MB; sleep-apnea CPAP data (task listing)); `amide` 1.0.6-5+b5 (main, 2.2 MB; medical image viewer); `invesalius` 3.1.99998-7 (main, 50 MB; 3D from CT/MRI); `dcm2niix` 1.0.20241211-1 (main, 1.1 MB; DICOM to NIfTI); `python3-nibabel` 5.3.2-2 (main, 8.4 MB; read brain image formats); `mrtrix3` 3.0.4-1+b1 (main, 55 MB; brain imaging); `edfbrowser` 2.12+dfsg-1 (main, 2.6 MB; view EEG/ECG recordings).

**Reference and field**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `kiwix-tools` | 3.7.0-1.1 | main | 134 KB | host offline medical libraries | same |
| `python3-libzim` | 3.6.0-1.1+b1 | main | 2.6 MB | read ZIM libraries | testing 3.10.0-0.1+b3 |
| `zim-tools` | 3.5.0-1.2+b2 | main | 1.2 MB | ZIM tools | testing 3.6.0-0.1+b2 |
| `stellarium` | 24.3-1 | main | 28 MB | sky (navigation at night) | testing 26.3-1 |
| `gpredict` | 2.3-115-g0f3beb6-4 | main | 570 KB | satellite passes (emergency comms) | testing 2.6-1 |

*Also in this group (4 more):* `pat` 0.16.0-1+b9 (main, 13 MB; Winlink radio email (emergency traffic)); `flmsg` 4.0.23-1+b1 (main, 2.9 MB; emergency message forms over radio); `js8call` 2.2.0+ds-5+b1 (main, 25 MB; HF messaging); `chirp` 1:20250502-1 (main, 8.3 MB; radio programming).

- **Maintained by the Debian team named in the Maintainer field** (Debian Med): 1553 packages not shipped.
- **Debian Pure Blend task lists used (second source):** `med-practice` 33 listed, 12 in trixie and not shipped, 21 not in trixie; `med-his` 16 listed, 4 in trixie and not shipped, 12 not in trixie; `med-tools` 24 listed, 20 in trixie and not shipped, 4 not in trixie; `med-imaging` 136 listed, 62 in trixie and not shipped, 74 not in trixie; `med-epi` 32 listed, 24 in trixie and not shipped, 8 not in trixie.
- **Named by those blends but missing from trixie (118):** `afni`, `bart-cuda`, `bioimagesuite`, `bioimagexd`, `blox`, `brainvisa`, `care2x`, `caret`, `cdmedicpacs`, `cellprofiler`, `chime`, `clearhealth`, `connectomeviewer`, `crea`….
- **Looked for and not in Debian 13:** `openmrs`, `openemr`, `gnuhealth`, `freemedforms-emr`, `weasis`, `3dslicer`, `sleepyhead`, `python3-wfdb`, `first-aid`.

### 2.15 Education and kids

Debian Edu and Debian Jr. blends give ready lists. **Not in Debian 13:** `scratch`, `gcompris` (the Qt version `gcompris-qt` is), `anki`, `mu-editor`, `moodle`, `blockly`.

**Count:** 230 packages in this area exist in trixie and are not shipped (217 are tools or applications; the rest are libraries, headers and docs). The tables show the most useful ones.

**Kids and classroom**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `gcompris-qt` | 25.0.12-1 | main | 804 KB | dozens of educational activities for children | testing 26.2-1 |
| `tuxpaint` | 1:0.9.34-2+b1 | main | 625 KB | drawing for young children | testing 1:0.9.35-1.1 |
| `tuxmath` | 2.0.3-10 | main | 731 KB | arcade maths | same |
| `tuxtype` | 1.8.3-7 | main | 293 KB | typing games | same |
| `ktouch` | 4:25.04.0-2 | main | 1.0 MB | touch-typing tutor | testing 4:26.04.0-2 |
| `kturtle` | 4:25.04.0-1 | main | 6.0 MB | logo-style programming for kids | testing 4:26.04.0-1 |

*Also in this group (24 more):* `kalzium` 4:25.04.0-1 (main, 3.1 MB; periodic table); `kgeography` 4:25.04.0-1 (main, 374 KB; geography quiz); `klettres` 4:25.04.0-1 (main, 237 KB; letters for little ones); `khangman` 4:25.04.0-1 (main, 9.7 MB; hangman word game); `ktuberling` 4:25.04.0-1 (main, 219 KB; Mr Potato Head); `stellarium` 24.3-1 (main, 28 MB; planetarium); `kstars` 5:3.6.2-2+b5 (main, 18 MB; astronomy); `geogebra` 4.0.34.0+dfsg1-9 (main, 6.3 MB; maths and geometry); `thonny` 4.1.7-1 (main, 7.9 MB; beginner Python editor); `luanti` 5.10.0+dfsg-5+deb13u1 (main, 9.7 MB; block sandbox (minetest successor)); `lazarus` 4.0+dfsg-3 (main, 118 KB; Pascal teaching IDE); `pencil2d` 0.7.0-1 (main, 4.0 MB; 2D animation); `openboard` 1.7.3+dfsg-0.1+b1 (main, 7.0 MB; whiteboard software for classrooms); `sugar-session` 0.121-1 (main, 3.2 MB; Sugar learning platform); `fet` 7.0.8-3 (main, 24 MB; timetable maker); `kolourpaint` 4:25.04.0-1 (main, 9.9 MB; simple paint); `tuxguitar` 1.6.6+dfsg1-3 (main, 13 MB; guitar tabs); `gnome-maps` 48.7-0+deb13u1 (main, 5.8 MB; maps); `junior-education` 1.32 (main, 22 KB; Debian Jr education task); `junior-programming` 1.32 (main, 22 KB; Debian Jr programming task); `education-primaryschool` 2.13.3+deb13u1 (main, 31 KB; Debian Edu primary-school task); `education-secondaryschool` 2.13.3+deb13u1 (main, 31 KB; Debian Edu secondary-school task); `education-preschool` 2.13.3+deb13u1 (main, 31 KB; Debian Edu preschool task); `education-main-server` 2.13.3+deb13u1 (main, 31 KB; Debian Edu school server (heavy)).

**Teaching and office**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `libreoffice` | 4:25.2.3-2+deb13u9 | main | 74 KB | office suite | testing 4:26.8.3.1-3+b2; backports 4:26.8.3.1-3~bpo13+1 |
| `libreoffice-writer` | 4:25.2.3-2+deb13u9 | main | 32 MB | word processor | testing 4:26.8.3.1-3+b2; backports 4:26.8.3.1-3~bpo13+1 |
| `libreoffice-calc` | 4:25.2.3-2+deb13u9 | main | 27 MB | spreadsheets | testing 4:26.8.3.1-3+b2; backports 4:26.8.3.1-3~bpo13+1 |
| `libreoffice-base` | 4:25.2.3-2+deb13u9 | main | 4.9 MB | databases | testing 4:26.8.3.1-3+b2; backports 4:26.8.3.1-3~bpo13+1 |
| `lyx` | 2.4.3-1 | main | 17 MB | scientific documents | testing 2.5.3-2; backports 2.5.3-1~bpo13+1 |
| `texlive-full` | 2024.20250309-1 | main | 56 KB | everything for TeX | testing 2026.20261111-1 |

*Also in this group (15 more):* `jabref` 3.8.2+ds-17 (main, 4.0 MB; bibliography); `qalculate-gtk` 5.5.1-1 (main, 7.3 MB; calculator); `mate-calc` 1.26.0-1+b1 (main, 502 KB; calculator); `gnuplot` 6.0.2+dfsg1-1 (main, 17 KB; plots); `labplot` 2.12.0-1 (main, 22 MB; data plots); `scribus` 1.6.3+dfsg-0.2+b2 (main, 31 MB; layout); `evolution` 3.56.2-0+deb13u1 (main, 492 KB; mail and calendar); `thunderbird` 1:140.12.0esr-1~deb13u1 (main, 268 MB; mail); `claws-mail` 4.3.1-1 (main, 4.3 MB; mail); `python3-astropy` 7.0.1-3 (main, 20 MB; astronomy in Python); `python3-skyfield` 1.53+ds-1 (main, 2.9 MB; sky positions); `python3-ephem` 4.2-1 (main, 2.3 MB; sky positions); `xplanet` 1.3.1-3+b3 (main, 1.8 MB; planet images); `weather-util` 2.5.0-1 (main, 130 KB; offline weather lookups (needs data)); `wego` 2.3-2+b6 (main, 6.5 MB; weather in the terminal (needs network)).

- **Family:** Debian Edu and Debian Jr. task packages: **61** packages (58 excluding libraries, headers and docs).
- **Maintained by the Debian team named in the Maintainer field** (Debian Edu): 134 packages not shipped.
- **Debian Pure Blend task lists used (second source):** `junior-education` 18 listed, 14 in trixie and not shipped, 4 not in trixie; `education-primaryschool` 29 listed, 29 in trixie and not shipped, 0 not in trixie; `education-secondaryschool` 27 listed, 27 in trixie and not shipped, 0 not in trixie.
- **Named by those blends but missing from trixie (4):** `childsplay`, `gbrainy`, `mathwar`, `pysycache`.
- **Looked for and not in Debian 13:** `scratch`, `gcompris`, `anki`, `mu-editor`, `moodle`, `blockly`, `childsplay`.

### 2.16 Accessibility

Present in Debian 13: Orca screen reader (trixie package `orca` is the screen reader; the robotics blend's `orca` recommendation is a metadata oddity), BRLTTY Braille, on-screen keyboards, magnifiers, speech synthesis, eye and head trackers. **Not in Debian 13:** `nvda`, `florence`, `simon`, `vosk`.

**Count:** 124 packages in this area exist in trixie and are not shipped (72 are tools or applications; the rest are libraries, headers and docs). The tables show the most useful ones.

**Screen reading and Braille**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `orca` | 48.1-1+deb13u2 | main | 15 MB | scriptable screen reader for the desktop | testing 51.2-1; backports 51.2-1~bpo13+1 |
| `orca-sops` | 1.0.2-4 | main | 79 KB | Orca plug-in system | same |
| `brltty` | 6.7-3.1+deb13u5 | main | 8.6 MB | Braille display support | testing 6.9.1+repack-4; backports 6.9.1+repack-4~bpo13+1 |
| `brltty-x11` | 6.7-3.1+deb13u5 | main | 163 KB | Braille in X sessions | testing 6.9.1+repack-4; backports 6.9.1+repack-4~bpo13+1 |
| `liblouis-bin` | 3.33.0-1 | main | 228 KB | Braille translation tables | testing 3.40.0-1; backports 3.40.0-1~bpo13+1 |

*Also in this group (5 more):* `liblouis20` 3.33.0-1 (main, 224 KB; Braille translation library); `python3-louis` 3.33.0-1 (main, 59 KB; Braille translation in Python); `espeakup` 1:0.90-17 (main, 70 KB; console speech for the text screen); `speech-dispatcher-espeak-ng` 0.12.0-5 (main, 75 KB; espeak-ng voice for speech-dispatcher); `speech-dispatcher` 0.12.0-5 (main, 28 MB; speech service).

**Input and display aids**

| Package | Version | Section | Size | What it gives a OneMind box | Coming next |
|---|---|---|---|---|---|
| `onboard` | 1.4.1-10 | main | 1.8 MB | on-screen keyboard | testing 1.4.4.6+ds-1; backports 1.4.4.6+ds-1~bpo13+1 |
| `caribou` | 0.4.21-10 | main | 594 KB | on-screen keyboard | same |
| `xvkbd` | 4.1-3 | main | 929 KB | virtual keyboard | same |
| `maliit-keyboard` | 2.3.1-6 | main | 102 MB | touch keyboard | absent from testing today (removed or renamed) |
| `dasher` | 5.0.0~beta~repack2-4+b1 | main | 1.1 MB | type by pointing | same |

*Also in this group (8 more):* `kmousetool` 4:25.04.0-1 (main, 914 KB; automatic mouse clicks); `kmag` 4:25.04.0-1 (main, 1.9 MB; screen magnifier); `magnus` 1:1.0.3-4 (main, 44 KB; screen magnifier); `eviacam` 2.1.4+git20221109.a4032ed-0.1 (main, 7.5 MB; control the pointer with head movement); `xdotool` 1:3.20160805.1-5.1 (main, 122 KB; scripted input on X); `fonts-opendyslexic` 20160623-4 (main, 629 KB; dyslexia font); `pocketsphinx` 0.8+5prealpha+1-15+b4 (main, 125 KB; voice commands (small)); `julius` 1.7.0+dfsg-3 (contrib, 2.2 MB; not speech: a Caesar III game engine).

- **Maintained by the Debian team named in the Maintainer field** (Accessibility): 113 packages not shipped.
- **Looked for and not in Debian 13:** `nvda`, `florence`, `simon`, `vosk`, `kaldi`, `speakup`, `gnome-orca`.


## Suggested kits

Rule for the last column: added size under 60 MB can sit in the **base image**; up to about 3 GB fits a **signed tool pack** (a `systemd-sysext` image that is mounted when the kit is switched on and leaves the read-only base untouched); larger, non-free or content-heavy kits belong in the **offline pack** (signed `.deb` bundle on the offline mirror). Size = packages named + the dependencies we do not already have.

| # | Kit | Packages (named) | Added size (named / with dependencies) | Fits | Founder attention |
|---|---|---|---|---|---|
| 1 | AI workstation (CPU, with local speech) | llm python3-openai python3-ollama python3-torch python3-onnxruntime python3-sklearn python3-faiss python3-safetensors python3-sentencepiece python3-tiktoken jupyter-notebook python3-ipykernel python3-opencv tesseract-ocr … (+13 more) | 166 MB / 1907 MB (345 pkgs) | Signed tool pack (sysext) | sections: contrib, main (1 non-main packages). `llm` is contrib (free licence, separate archive section). PyTorch alone is about 65 MB. The model files themselves (llama.cpp or Ollama GGUFs) are not in Debian; they ride in the offline pack. |
| 2 | AI workstation (NVIDIA GPU) | nvidia-cuda-toolkit python3-torch-cuda nvidia-opencl-icd nvtop nvidia-persistenced | 283 MB / 7011 MB (113 pkgs) | Offline pack (non-free) | sections: contrib, main, non-free (48 non-main packages). **Founder attention:** non-free (NVIDIA proprietary) and contrib; Debian 13 has driver 550 and CUDA 12.4 only; `nvidia-cudnn` downloads from NVIDIA so it is left out. |
| 3 | Robotics developer (ROS 1 + build tools) | ros-desktop-full catkin-tools colcon python3-open3d pcl-tools liburdfdom-tools can-utils python3-can v4l-utils | 51 MB / 1290 MB (404 pkgs) | Signed tool pack (sysext) | only `main`. **Parked by founder rule: catalog only.** This is ROS 1 Noetic (not ROS 2). |
| 4 | Ham radio shack | wsjtx js8call fldigi flmsg flamp flrig pat chirp gpredict cqrlog xastir qsstv freedv hamexam | 104 MB / 393 MB (80 pkgs) | Signed tool pack (sysext) | only `main`. `pat` is Winlink (emergency email over radio). No licence issues. |
| 5 | SDR lab | gnuradio gqrx-sdr cubicsdr hackrf gr-osmosdr soapysdr-module-hackrf soapysdr-module-all rtl-433 multimon-ng readsb inspectrum satdump welle.io | 57 MB / 602 MB (205 pkgs) | Signed tool pack (sysext) | only `main`. Wide hardware support needs the matching dongle drivers (RTL-SDR already shipped). |
| 6 | GIS and mapping workbench | qgis gdal-bin python3-gdal postgis postgresql-17-postgis-3 osm2pgsql osmium-tool tilemaker tippecanoe mapnik-utils renderd gpsbabel josm marble … (+2 more) | 144 MB / 2254 MB (380 pkgs) | Signed tool pack (sysext) | only `main`. Tile servers other than `renderd`/`mod-tile` and routing engines (valhalla, graphhopper, osrm) are not in Debian 13. |
| 7 | Field navigation and drone ground support | rtklib rtklib-qt gnss-share opencpn qmapshack gpsbabel python3-gps linuxptp pps-tools can-utils libcamera-tools v4l-utils | 109 MB / 688 MB (123 pkgs) | Signed tool pack (sysext) | only `main`. **Debian 13 has no MAVLink/ArduPilot/PX4 tools** (`python3-pymavlink` is in testing); QGroundControl and Mission Planner must be separate downloads. |
| 8 | IoT bench and energy monitoring | mosquitto mosquitto-clients python3-paho-mqtt python3-pymodbus mbpoll i2c-tools gpiod esptool minicom picocom python3-zigpy python3-bleak owfs rrdtool … (+10 more) | 116 MB / 251 MB (82 pkgs) | Signed tool pack (sysext) | only `main`. `mosquitto` plus `mosquitto-clients` alone is under 1 MB: a strong base-image candidate. |
| 9 | Home-lab server | nginx postgresql-17 redis borgbackup syncthing haproxy prometheus collectd nfs-kernel-server apt-cacher-ng podman skopeo | 288 MB / 443 MB (54 pkgs) | Signed tool pack (sysext) | only `main`. `restic` stays the OneMind backup engine (Debian 0.18.0 is older than the image’s own). |
| 10 | Medical reference and field clinic | kiwix-tools kiwix zim-tools python3-libzim orthanc dcmtk python3-pydicom gnumed-client pat flmsg | 52 MB / 560 MB (107 pkgs) | Signed tool pack (sysext) | only `main`. The medical ZIM libraries (WikiMed and others) are downloaded from kiwix.org once and live in the offline pack. Clinical software is a reference aid, not a certified device. |
| 11 | Kids classroom | gcompris-qt tuxpaint tuxmath tuxtype ktouch kturtle kalzium kgeography klettres khangman ktuberling stellarium thonny luanti … (+2 more) | 107 MB / 2213 MB (508 pkgs) | Signed tool pack (sysext) | only `main`. `scratch` is not in Debian 13; `thonny` and `kturtle` cover first programming. |
| 12 | Media server and camera NVR | vlc mpv kodi minidlna gerbera mpd icecast2 mkvtoolnix handbrake-cli ffmpeg motion zoneminder gstreamer1.0-rtsp v4l-utils … (+4 more) | 93 MB / 632 MB (298 pkgs) | Signed tool pack (sysext) | only `main`. Jellyfin and Navidrome are not in Debian 13. |
| 13 | Security toolbox | nmap tshark tcpdump suricata crowdsec fail2ban lynis aide clamav yara apparmor-utils usbguard firejail keepassxc … (+2 more) | 189 MB / 476 MB (93 pkgs) | Signed tool pack (sysext) | only `main`. Run `clamav`, `suricata` only when asked: they use RAM and CPU. |
| 14 | Mesh, off-grid and privacy network | batctl babeld bird2 yggdrasil nebula tinc python3-meshtastic gtk-meshtastic-client pat aprx mumble-server tor torsocks obfs4proxy … (+5 more) | 154 MB / 360 MB (130 pkgs) | Signed tool pack (sysext) | only `main`. No Reticulum, cjdns or olsrd in Debian 13. |
| 15 | Desktop customization pack | alacritty kitty sway wofi rofi dunst gtklock wlsunset gammastep swappy wf-recorder cliphist papirus-icon-theme fonts-jetbrains-mono … (+10 more) | 286 MB / 322 MB (44 pkgs) | Signed tool pack (sysext) | only `main`. Hyprland is backports/testing only; Ghostty, WezTerm, Zellij and Helix are not in Debian 13. |
| 16 | Developer workstation | git g++ clang golang-go rustc cargo nodejs npm python3-pip python3-venv pipx podman buildah gdb … (+5 more) | 376 MB / 1284 MB (434 pkgs) | Signed tool pack (sysext) | only `main`. Go and Rust toolchains are fine; `uv`, `deno`, `bun` are not in Debian 13. |
| 17 | Electronics and embedded bench | kicad esptool avrdude openocd gcc-arm-none-eabi gdb-multiarch sigrok-cli pulseview ngspice gerbv freecad openscad arduino | 781 MB / 2825 MB (246 pkgs) | Signed tool pack (sysext) | only `main`. KiCad 9.0.2 is current; the Arduino IDE is the old 1.8.19 line. |
| 18 | Offline library | kiwix-tools zim-tools python3-libzim calibre dictd dict-gcide dict-wn sword-text-kjv zeal manpages-dev | 103 MB / 690 MB (156 pkgs) | Signed tool pack (sysext) | only `main`. Content (Wikipedia ZIM, e-books, OSM tiles) is not Debian and is added from the founder offline mirror. |

Kit contents are starting points to review, not decisions. Robotics build work stays parked; kit 4 is listed so the size is known when the founder lifts the rule.
