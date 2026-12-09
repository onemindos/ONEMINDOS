# Area report: Developer and AI-agent workstation on Debian 13 (trixie)

Written 2026-12-07 from the shared Debian index (trixie, trixie-backports, forky) plus a read of this repo. Sizes are "Installed-Size"
in MB from the index, direct packages only (dependencies not counted unless a row says so). Licences were read from each package's Debian
copyright file on sources.debian.org unless marked UNVERIFIED. This is research, not legal advice (said once, applies to the whole file).

Two terms. **System software** is the layer under apps: the kernel, the C library, the compilers, the shell, the package manager. Yes, shipping
a OneMind OS means you own that layer: you choose what is in it, sign it, and update it. **APT** is Debian's package manager: it installs
a `.deb` file (a package) and everything it needs, and checks the signature. A **kit** is a named set of packages a person can add. A
**sysext** is a signed overlay that adds files to our read-only image without touching it (the image already has `systemd-sysext` on, signed-only).

## (a) Answer first: what Debian 13 gives us here

1. **Debian 13 has almost every developer tool a person expects, free (`main`) and offline-installable:** gcc 14, clang 19, Go 1.24, Rust 1.85, Python 3.13, Node 20, Java 21, git, cmake, gdb, podman, distrobox, vim, neovim, emacs, tmux, ripgrep, fzf.
2. **It is also the best place on earth to build packages and images:** `sbuild`, `pbuilder`, `debhelper`, `mmdebstrap`, `mkosi`, `live-build`, `lintian`, `autopkgtest` are all in trixie (the exact tools Debian uses to build Debian).
3. **The language libraries are in Debian too:** 5,334 `python3-*`, 1,699 `node-*`, 3,250 `librust-*-dev`, 2,363 `golang-*-dev` and 1,260 `ruby-*` packages. That is what lets a box build software with no internet (pip, npm, cargo and Go modules otherwise fetch from outside).
4. **The newest tools are the gap:** `uv`, `helix`, `watchexec`, `difftastic`, VS Code, VSCodium, Zed, `aider`, Claude Code, Ollama, `ruff` (forky only), `llama.cpp` (forky only) are not in trixie. Our path: forky/backports where they exist, otherwise a container or a pinned vendor build.
5. **No AI coding agent is in Debian.** What Debian does give an agent: a clean toolbox (git, ripgrep, ctags, language servers, linters, test runners), a sandbox (`bubblewrap` is already in our image as a Flatpak dependency; `systemd-run` is what `core/onemind_core/sandbox.py` uses), and the client libraries for a local model (`python3-openai`, `python3-ollama`, `debgpt`).

## (b) Add to the base image (small, universally useful)

None of these is in our image today (checked against `ours.txt`; `bubblewrap` is only there as a dependency). They help an owner on an SSH or
rescue shell and let the diagnostics, config-as-code and agent features work. Total 63.24 MB, of which `git` is 48.00.

| Package | Version | Component | Size MB | Licence | What it gives a OneMind box |
|---|---|---|---|---|---|
| git | 1:2.47.3-0+deb13u1 | main | 48.00 | GPL-2 (most files GPL-2+; LGPL-2.1+, Expat parts) | Config-as-code (#1324), versioned settings, and every agent and developer assumes it |
| tmux | 3.5a-3 | main | 1.18 | ISC / BSD-2/3 / Expat | A shell that survives a dropped SSH link; the web terminal and agents can share a session |
| ripgrep | 14.1.1-1+b4 | main | 5.15 | Unlicense or MIT | Fast search of logs and files; the first thing any agent reaches for |
| fd-find | 10.2.0-1+b5 | main | 3.41 | MIT or Apache-2.0 | Fast file find (the command is `fdfind` on Debian, confirmed in the package file list) |
| strace | 6.13+ds-1 | main | 3.00 | LGPL-2.1+ (GPL-2 for some files) | "What is this stuck program doing": a repair and bug-report tool |
| lsof | 4.99.4+dfsg-2 | main | 0.48 | Purdue licence (BSD-like, free; some files BSD-4-clause, GPL-2+, public domain) | "Who holds this port or file": needed to unmount /data cleanly |
| picocom | 3.1-4 | main | 0.11 | GPL-2+ (some BSD-2-clause files) | Talk to a serial port: radios, GPS, UPS, robot boards, a dead box's console |
| tree | 2.2.1-1 | main | 0.13 | GPL-2+ (some LGPL-2.1+ files) | Show a folder layout in one command; handy in bug reports |
| xxd | 2:9.1.1230-2+deb13u2 | main | 0.15 | Vim source package: Vim licence plus Expat/Unlicense/X11 parts (free, `main`) | Hex dump; small, used by many scripts |
| manpages | 6.9.1-1 | main | 1.63 | free: GPL-2+ and the Linux-man-pages-copyleft family (checked in Debian's copyright file) | Section 2/3/4/5/7 manuals; our image only ships `man-db` and its own man1 pages |

## (c) Kits for this area

Sizes come from `q.py size` (direct packages). Big hidden pulls are named in the last column. `gcc`, `g++`, `clang` and `golang-go` are
**metapackages** (0.01 to 0.07 MB each); the real files are in `gcc-14-x86-64-linux-gnu` and friends, which is what the kits list.

| Kit | Packages | Installed MB | Licences | Delivery |
|---|---|---|---|---|
| **1. Shell and Source Tools** (a pleasant terminal) | tmux, zsh 5.9-8, fzf 0.60.3, ripgrep, bat 0.25.0, fd-find, zoxide 0.9.7, git-delta 0.18.2, tig 2.5.8, direnv 2.32.1, shellcheck 0.10.0 (33.97), shfmt 3.8.0, moreutils, parallel, hyperfine 1.19.0, tokei 12.1.2, just 1.40.0, entr 5.7, universal-ctags 5.9, mosh 1.4.0, asciinema 2.4.0, mc, plus the (b) set | 147.65 (99.65 without `git`) | MIT, Expat, ISC, BSD, Unlicense, Apache-2.0, GPL-2+/GPL-3+ (zsh: Zsh licence, free; shellcheck GPL-3+; git-delta Expat with GPL-3+ parts) | The tiny ones (tmux, ripgrep, fd-find) go in the base (table b); the rest is a **signed tool pack (sysext)**. User settings (`.zshrc`, tmux config) live on /data, not in the pack |
| **2. Toolchains and Debuggers** (compile and debug C, C++, Rust, Go, Python, Node) | build-essential, gcc-14/g++-14/cpp-14 (x86-64 packages), libstdc++-14-dev, libc6-dev, binutils, make, cmake 3.31.6, meson 1.7.0, ninja-build, pkgconf, autoconf, automake, libtool, ccache 4.11.2, clang-19, llvm-19, lldb-19, clang-format-19, clang-tidy-19, gdb 16.3, gdbserver, valgrind 3.24.0, rr 5.9.0, golang-1.24-go + -src, rustc + cargo + libstd-rust-dev 1.85.1, python3-dev, python3-pip, python3-venv, pipx, nodejs + npm 9.2.0 + libnode115 | 937.28 for the packages named here, including the x86-64 `cpp-14` and `g++-14` packages (Java is optional: `openjdk-21-jdk-headless` + `-jre-headless` add 286.43) | GPL-3+ with the GCC runtime exception (gcc, gdb), Apache-2.0 with LLVM exceptions (clang, checked), BSD-3 (Go, Go licence), MIT/Apache-2.0 (Rust), GPL-2+ (valgrind), MIT/Expat/ISC (Node), GPL-2 with Classpath exception (OpenJDK) | **Signed tool pack (sysext)**, about 1 GB, so it is opt-in and never in the base. It is the same pack the CI VMs and the R530 build worker can use |
| **2b. Embedded and Hardware add-on** (optional; catalog only, robotics build work is parked) | gcc-arm-none-eabi 14.2.rel1 (508.87), binutils-arm-none-eabi, libnewlib-arm-none-eabi (406.21), openocd 0.12.0, avrdude 7.1, esptool 4.7.0, adb + fastboot 34.0.5, gdb-multiarch, u-boot-tools, device-tree-compiler, flashrom 1.4.0, picocom, minicom, sigrok-cli, sdcc 4.5.0 | 1,000.99 | GPL-2+/GPL-3 (openocd, avrdude, esptool, flashrom), BSD/MIT parts; arm-none-eabi toolchain GPL with runtime exception (UNVERIFIED file read) | **Offline pack** on /data, installed on demand (most of the size is the ARM compiler and C library). `adb`/`fastboot` alone are 1.34 MB and fit in Kit 1 |
| **3. Package and Image Builder** (build `.deb`s, rootfs and images the way Debian does) | mmdebstrap 1.5.7, mkosi 25.3, sbuild 0.89.3, debhelper 13.24.2, dh-make, devscripts 2.25.15, lintian 2.122.0, git-buildpackage 0.9.38, autopkgtest 5.49, debootstrap 1.0.141, live-build 20250505, reprepro 5.4.6, apt-cacher-ng 3.7.5, apt-file, equivs, qemu-user-static 10.0.13 (a transitional package that pulls `qemu-user`, 454.27 MB), binfmt-support, qemu-utils, debmirror, dpkg-dev | 34.78 for the direct packages, but about 489 once `qemu-user-static` pulls `qemu-user` (plus Kit 2 for compilers; `qemu-utils` is already used by our image build stage) | GPL-2+/GPL-3+ (sbuild, debhelper, devscripts, lintian), Expat (mmdebstrap, debootstrap), LGPL-2.1+ (mkosi), GPL-2 (reprepro, qemu mix) | **Signed tool pack (sysext)** for owners who want to rebuild a package; the build itself runs inside a throwaway container/chroot. CI already needs most of these |
| **4. AI Agent Workbench** (what a coding agent, local or remote, needs to work on a box with no internet) | git, ripgrep, fd-find, jq, universal-ctags, tree-sitter-cli 0.22.6, clangd-19, gopls 0.16.1, rust-analyzer 1.85.1, python3-pylsp 1.12.0, pylint, flake8, mypy, black, yamllint, cppcheck 2.17.1, podman 5.4.2 + crun, conmon, netavark, aardvark-dns, passt, fuse-overlayfs, uidmap, distrobox 1.8.1.2, python3-openai 1.69.0, python3-ollama 0.5.1, python3-httpx, python3-tiktoken, python3-pytest 8.3.5, debgpt 0.7.7, files-to-prompt 0.6, sqlite3, httpie 3.2.4, pgcli, litecli, manpages(-dev), git-doc, glibc-doc, cppreference-doc-en-html, nodejs-doc | 485.54 (podman stack 106.89; offline docs 206.33) | Apache-2.0 (podman, python3-openai, files-to-prompt), BSD-3 (gopls, pgcli, httpie), MIT/Expat (ollama client, pytest, black), GPL-2+/GPL-3 (ctags, pylint, cppcheck, distrobox), LGPL-3 (debgpt), CC-BY-SA-3.0 and GFDL mixes (cppreference) | **Signed tool pack (sysext)** for tools; the docs are an **offline pack** on /data. Needs Kit 1 and 2. Agents themselves are not in Debian: Hermes already runs as an app container (`apps/hermes-agent`), and Anthropic/OpenAI/other CLIs are vendor downloads (see e) |

Honest limits: sizes do not add dependencies (a real `apt-get -s install` in a build container gives true totals). `podman` pulls `containers-storage`
and `criu` as Recommends (not counted). Podman and distrobox rootless need a writable `/var/lib/containers` or per-user storage on /data; a sysext
only overlays `/usr`, so storage placement is UNVERIFIED until tried on the R530 lab.

## (d) Coming in Debian 14 (forky) or trixie-backports

| Item | trixie | trixie-backports | forky | Why it matters |
|---|---|---|---|---|
| git | 2.47.3 | 2.53.0 | 2.53.0 | Newer git is a backport away; stay on trixie in the signed base |
| golang-go | 1.24 | `golang-1.25-go` 1.25.12; golang-go 1.27 | 1.27 | Go in the daemon and CLI (go 1.26 in our CLAUDE.md) is newer than trixie's 1.24: **builds of our own Go code need backports or a pinned Go** |
| rustc / cargo | 1.85.1 | 1.98.1 | 1.99.1 | Rust-based tools and Tauri desktop want newer Rust |
| gdb / shellcheck / cmake / tmux / debhelper / sbuild | 16.3 / 0.10.0 / 3.31.6 / 3.5a / 13.24.2 / 0.89.3 | 18.1 / 0.11.0 / 4.3.4 / 3.7c / 14.5 / 0.91.11 | same or newer | Backports carry them; use only inside a tool pack so rollback is one file |
| **ruff** (Python lint) | not in Debian 13 | no | 0.16.10 | Fast linter; the only way today is the pinned vendor binary |
| **llama.cpp** (local model server) | not in Debian 13 | no (only `libggml`) | 1:1.1.0 | The native base for an offline coding model; see `ai-llm.md` |
| python3 / nodejs / clang / gcc | 3.13.5 / 20.19.2 / 19 / 14 | no | 3.14.8 / 24.22.2 / 21.1.8 / 16.2.0 | Debian 14 is a big jump; our Python 3.12 note and Node 22 rule vs Debian's 20 is a real gap |
| podman / distrobox / buildah / skopeo | 5.4.2 / 1.8.1.2 / 1.39.3 / 1.18.0 | no | 5.8.10 / 1.8.2.5 / 1.43.6 / 1.22.0 | Newer container tools |
| neovim / fish / zsh / ripgrep / fzf / jq / just / lazygit | 0.10.4 / 4.0.2 / 5.9 / 14.1.1 / 0.60.3 / 1.7.1 / 1.40.0 / 0.50.0 | no | 0.12.6 / 4.9.3 / 5.9.2 / 15.2.0 / 0.74.5 / 1.8.2 / 1.59.0 / 0.57.0 | Nice-to-have refresh |
| mkosi / mmdebstrap | 25.3 / 1.5.7 | no | 27.1 / 1.7.0 | Image-building tools move fast; our image build should pin one |
| hurl, duckdb, syft, grype, crane, python3-transformers | absent | no | 8.1.0, 2.0.0, 1.57.2, 0.122.1, 0.20.7, 5.12.1 | Native API-test, SBOM (software bill of materials) and scan tools, first seen in forky |

## (e) Not in Debian 13 (things people expect)

| Expected | Status in the index | Native alternative or our path |
|---|---|---|
| VS Code, VSCodium, Zed, Lapce, Theia | absent in trixie, backports and forky | `code-server` app (MIT) in `apps/code-server` is **blocked by the CI app gate** (Go CVEs); Flatpak (VSCodium) if online; Debian has `kate`, `kdevelop`, `geany`, `gnome-builder`, `emacs`, `neovim`, `micro`, `codelite`, `eric` natively |
| Claude Code, Codex CLI, Gemini CLI, aider, opencode, goose | absent | Vendor downloads need an account or cloud; sovereign path is **Hermes** (app) or a local model through `python3-openai` and `debgpt`. Nothing needs to be in Debian for OneMind's own agents: they come through `onemind mcp` |
| Ollama | absent | Container app (`apps/ollama`); `llama.cpp` arrives with Debian 14 |
| uv, helix, watchexec, difftastic, hadolint, k9s, helm, terraform, opentofu, packer, trivy, dive, nerdctl, buildkit, minikube | absent in all three suites | `uv` is replaced by `python3-pip` + `pipx` + `python3-venv` (works, slower); `watchexec` by `entr`; `difftastic` by `git-delta`; `kubectl` 1.32.3 and `kind` 0.27.0 are native (k3s has its own kubectl); `trivy` by `grype`/`syft` from forky or the CI container |
| pnpm, bun, deno, zig, prettier, pyright, shellcheck-doc | absent | `yarnpkg` 4.1.0 and `npm` are native; `node-typescript` is 4.9.5 and `eslint` 6.4.0, **old**; use a pinned vendor copy via npm in a container when needed |
| platformio, ghidra, radare2, Postman, Insomnia, Bruno, DBeaver, pgAdmin | absent | `arduino` IDE 1.8.19, `openocd`, `esptool` native (`arduino-cli` 1.6.0 arrives in Debian 14 forky); `httpie`, `curl` for API; `sqlitebrowser`, `pgcli`, `litecli`, `mycli` for databases; web apps (Hoppscotch-style, pgAdmin) as Market containers |
| toolbox (Fedora's) | absent | `distrobox` 1.8.1.2 is the Debian-native equivalent; works with `podman` |
| Docker CE | absent; Debian has `docker.io` 26.1.5 (Apache-2.0) | We use containerd under k3s; `podman` plus `podman-docker` gives the `docker` command without a root daemon |
| GitHub CLI login | `gh` 2.46.0 is in Debian | Works only with a GitHub account: use for dev, never a box dependency (sovereign rule) |

## (f) Name traps

| Name | What it really is | Do instead |
|---|---|---|
| yq 3.4.3 | The **Python** YAML wrapper around jq, not the popular Go `yq` | Use `yq` as is for jq syntax; for Go-yq syntax use `python3-yaml`, or a pinned binary |
| delta 2006.08.03 | A "heuristic minimizer of interesting files" | The git pager is **git-delta** |
| tldr-py | The `tldr` client: needs to download its pages (no offline) | Use `man`, `manpages`, `info`; or ship the pages as an offline pack |
| ctags | Not a package name | `universal-ctags` 5.9 |
| dnsutils | Not a trixie package | `bind9-dnsutils` |
| gcc, g++, clang, golang-go, default-jdk, ruby, python3 | Metapackages (0.01 to 0.07 MB) | The real size is in `gcc-14-*`, `golang-1.24-*`, `openjdk-21-*` |
| docker.io | Debian's Docker engine, not Docker CE; version 26.1.5 | Use podman |
| lxd 5.0.2 vs incus 6.0.4 | Two separate system-container/VM managers | Incus (Apache-2.0 fork) is the one to follow; LXD is old |
| kind | Kubernetes-in-Docker, not a general tool | Only for testing k8s |
| eslint 6.4.0, node-typescript 4.9.5 | Old: Debian froze them | Do not rely on them for new code |
| bat and fd-find | The commands are `batcat` and `fdfind` on Debian (confirmed in the package file lists) | Add shell aliases in the Kit 1 default config |
| piper (see `ai-llm.md`) | A mouse tool, not speech | Not a developer tool, noted so nobody adds it by mistake |

## (g) Licence flags for this area

| Flag | Packages / things | Rule |
|---|---|---|
| **AGPL / source-available choice** | `redis-tools` 5:8.0.2 and `redis-server` (Debian copyright: your choice of RSALv2, SSPLv1 or **AGPLv3**) | The only item in this area we flag hard. Redis is not in our image; do not add it. Use `valkey-server` (8.1.1 in trixie `main`, BSD-3 Redis fork) , `sqlite3` (public domain) or PostgreSQL 17 (PostgreSQL licence) instead |
| non-free / contrib | `glibc-doc-reference` (non-free), `gcc-doc` and `gcc-doc-base` (contrib) | `licence-gate.py` denies contrib/non-free: skip the three docs; use `glibc-doc` (main) and `man` pages |
| GPL-3 | gcc, gdb, shellcheck, cppcheck, bear, ansible, git-delta (parts), distrobox. `sccache` is mixed Apache-2.0 / GPL-3+ in Debian's copyright file | Ship as separate programs in a pack, never link into our Apache-2.0 code. Output of a GPL compiler is not covered; the GCC runtime exception covers libgcc/libstdc++ |
| GPL-2 only | git, qemu parts, reprepro | Same: separate programs. The source offer (`SOURCE-OFFER.txt`) already ships with the image; extend it for each pack |
| Copyleft docs | `cppreference-doc-en-html` (CC-BY-SA-3.0 and GFDL/GPL mixes), `git-doc` | Keep inside the offline pack with its notice; do not copy text into our docs |
| Patent-encumbered codecs | None in the toolchain kits | Nothing to do here |
| Phone-home / account-bound | `gh` (GitHub), `pre-commit` (fetches hook repos), `pip`/`npm`/`cargo`/`go` (fetch from outside), `tldr-py` | Not licence issues but **sovereignty** issues: offline mirrors of the Debian `python3-*`, `node-*`, `librust-*-dev`, `golang-*-dev` libraries solve most of it |
| Model licences | Any local coding model (Llama, Gemma names are denied by `licence-gate.py`; Qwen-Coder, Mistral variants differ) | Allow only Apache-2.0, MIT, BSD, CC0, CC-BY; pin sha256 (see `ai-llm.md`) |
| Vendor binaries | Claude Code, Codex, Gemini CLI, Cursor-style editors, VS Code (Microsoft) | Proprietary or account-bound: never in the base or a signed pack; a person may install on their own machine |

## (h) How it plugs into OneMind

| OneMind part | What exists now | Native Debian piece | Front end needed |
|---|---|---|---|
| Web terminal (D-014, #273): `dashboard/src/screens/terminal`, owner only behind a passkey, off by default | A shell on the box, reached from the Apps launcher | Table (b) + Kit 1: tmux, ripgrep, git, strace, picocom | Terminal screen "Tools" side panel: what is installed, which pack, one switch to add Kit 1 |
| SSH (key-only owner shell): `routers/ssh.py`, `sshaccess.py` | Enabled once the owner adds a key | Same packages | Settings > Remote access shows "Developer tools: on/off" next to the SSH key list |
| Agents screen and `onemind mcp`: `core/onemind_core/mcp/`, `cmd/onemind` | Agents connect with a token; an agent on its own machine keeps its own powers (docs/DECISIONS.md); Market agents run sandboxed | Kit 4 (workbench); `bubblewrap` (already in) and `systemd-run` as the sandbox | Agents screen: a "Workspace" row per agent (folder, tools, network off/on, time limit) so the owner sees what the sandbox allows |
| Sandbox: `core/onemind_core/sandbox.py` (PrivateNetwork, ProtectSystem=strict, MemoryMax) | Used for file parsers | Same wrapper reused for "run an agent task offline" | Approval card: "Agent wants to run: pytest in /data/work/proj (no network, 8 hours max)" |
| Work screen (not built): `dashboard/src/screens/work` and `studio`, custom apps first-class | The screen exists as a shell; `code-server` app is gate-blocked | Kit 2 + Kit 4 give a native editor path (neovim, emacs, micro) and `podman`/`distrobox` dev containers | Work > Projects: open terminal, run build, start a dev container; every container must pass the same gate as a Market app before it listens on the network |
| Custom apps and build: `apps/`, `sdk/tools/app-scaffold`, k3s | Apps are containers on k3s, built in CI | Kit 3 and `podman build`/`buildah` (125.87 MB) to build an image on the box; `skopeo` to inspect | Studio screen: "Build this folder into an app", with a gate result |
| Update path (RAUC) and `os/update/licence-gate.py` | Signed bundles; sysext signed-only guard | Packs 1 to 4 as signed sysext images in one catalog | Settings > Add-ons: install, remove, roll back, with size, licence and "needs internet: yes/no" shown before install |
| CI build worker (R530 VM 400, `om-remote`) and image builds | Heavy tests run off the Mac | Kits 2 and 3 on the worker give one tested toolchain | None; shows as a "Build tools" row in the Fleet health card |

Safety: all of this is digital. Reading code, running tests and building in a sandbox are approve-in-advance tier work (docs/DECISIONS.md, permission modes); a build tool never touches a motor, a lock or a device.
Nothing here widens who can reach the box, so installing a pack still goes through the passkey approval for "turning SSH on" and "adding things that run on the box".

## (i) Five ordered next steps

1. **Add the ten base packages from (b)** (63.24 MB with git, about 15 MB without) to `os/boards/x86_64-efi/packages-debian.txt`, each with a licence row; run first-boot check F13 so `strace`, `tmux`, `git` are present on the lab ring.
2. **Prove the sysext delivery with Kit 1** (about 148 MB with git, no compilers) on the R530 lab: signed image, merge, remove, roll back, and a test that `/var` stays writable. The same path then carries Kits 2 to 4.
3. **Fix the Go gap first:** our code needs Go newer than trixie's 1.24. Decide, with Zeus, between trixie-backports `golang-1.25-go`/`golang-go` 1.27 in the Kit 2 pack and a pinned vendor Go in the CI image. Record it in `os/versions.lock.yaml`.
4. **Build Kit 4 as a pack and run one real agent job** offline on the lab: Hermes (or any MCP client) opens a project, runs `rg`, `pytest` and `git diff` inside the `sandbox.py` wrapper, and the approval card shows the limits. This is the proof for the Agents "Workspace" row.
5. **Design Settings > Add-ons and Work > Projects** with the licence and "needs internet" badges, then give the screens to the Codex agents. Ask Zeus to decide: ship Kit 2 (1 GB) as an opt-in on every box, or only on a "Developer" role? Keep `redis-tools` out, and keep VS Code and the vendor agent CLIs off the signed image.

Checked against the Debian 13 index: 210 packages checked, 12 corrected.
