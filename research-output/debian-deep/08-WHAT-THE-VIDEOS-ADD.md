<!-- SPDX-License-Identifier: Apache-2.0 -->
# 08 · What the founder's videos add to the OneMind plan

**Date:** 2026-12-07 · **Status:** research notes, not a decision. Nothing here is built.
**Inputs:** nine auto-caption transcripts of DebConf talks (two more videos have no captions, see section 4). Captions contain errors; where a name or term is a guess it is marked "(uncertain)". The talks were given at DebConf25, mid-2025 (the speakers talk about Trixie as not yet released); the dates below are the dates the videos are listed.
**Our side, read for this file:** `os/rootfs`, `os/update/README.md`, `docs/DECISIONS.md`, report 06, and the package-system pattern report in `native/patterns/`.
**Evidence rule:** Debian package names and versions were checked against the Debian 13 index. A package that is not in Debian 13 is said so. Anything from my own knowledge, not from the talk or the index, is marked UNVERIFIED.
**Ties to:** D-007 (Debian 13 base), the Debian-native-first rule, D-010 / D-031 (key ceremony), D-043 (signed boot), D-044 (mesh), report 06 section 10 (kit engine).

## 1. The answer first

The talks do not change our direction. They confirm it (a small delta on top of Debian, everything automated, tests gate release) and they point at five concrete gaps. Ranked by usefulness:

1. **Test on real boards, automatically (labgrid).** Some bugs only show on real hardware: a kernel change broke Ethernet and the SD card together; a headless board got the wrong kernel config. A small "exporter" computer controls power and serial console of one board, and the same test runs from a laptop or from CI. We have a QEMU battery and a hardware lab (R530) but no automated test on a real board. Source: *Testing Debian on embedded systems using labgrid and gitlab-ci*. In Debian 13 only through backports (`python3-labgrid`, `labgrid-exporter`).
2. **Our CVE scan does not look inside Go programs.** The Kubernetes talk shows the problem: big Go projects carry their own copy of every library ("vendoring"), so Debian's security tracker cannot see them. Our k3s (pinned `v1.37.2+k3s1`) and our own Go binaries are exactly that. `os/update/scan-rootfs.sh` runs Trivy with `--pkg-types os`, which means Debian packages only. Source: *Kubernetes in Debian*, plus the vendoring remark in the ESSTRA Q&A. This is the one finding that is a possible hole, not a nice-to-have.
3. **Another Debian derivative (Elixir, Wind River) works the way we do, with weaker release safety.** About 100 changed packages, the rest straight from Debian, all CI, QEMU tests gate publishing, a human presses "publish". We are ahead on pinned snapshots, signed A/B updates with rollback, TUF, staged rollout and key ceremony. We can borrow: a human-readable test report attached to every build, and "keep the tooling stage separate from the image stage". Source: *Infrastructure as Code Meets Linux Distribution*.
4. **Our real-time board is already on the right path; tune the acceptance, not the design.** We ship Debian's PREEMPT_RT kernel, `tuned` and `rt-tests`, with checks RT1 to RT3. The talk adds what a VM cannot show (hardware interrupts that freeze the CPU, hyper-threading, isolated CPUs) and a warning about switching off RT throttling, which our RT1 check requires. Source: *Real-Time capabilities on Debian*.
5. **Make our crypto swappable and list it; do not migrate yet.** Quantum computers able to break RSA and elliptic curves are estimated at 13 to 30 years away by the talk's own sources, but "record now, decrypt later" already matters for secrets sent over the mesh and TLS. Signatures on updates are the less urgent half. Debian 13 already gives OpenSSH 10.0 and OpenSSL 3.5. Source: *Rethinking Cryptography in the Linux Kernel*.
6. **Debian has almost no Kubernetes beyond `kubectl`.** In Debian 13: `kubectl` 1.32.3 and the `kind` test tool. Not in Debian 13: k3s, `kubelet`, `kubeadm`, `helm`, `k9s`. Our k3s must stay a pinned download, and the PR that says so must give the reason (rule 2026-12-06). Source: *Kubernetes in Debian*.
7. **A file-level ingredient list exists (ESSTRA).** Our SBOM (syft) lists packages; ESSTRA lists which source files really went into each binary (8.8% of files in the speaker's sample). It works with GCC only, so it fits C packages we rebuild (for example the `llama.cpp` rebuild planned in report 06), not our Go, Python or TypeScript. In Debian 13 only via backports (`esstra`); `dwarf2sources` is in Debian 13 main and needs no compiler plug-in. Source: *Project ESSTRA*.
8. **Third-party repositories have a Debian-native switch: `extrepo`.** The OpenStack maintainer keeps his packages in his own repository because Debian has no PPAs, and users enable it with one command. That is the pattern for the "own small apt repository for what Debian lacks" in report 06. `extrepo` is in Debian 13. Source: *What's new in OpenStack Epoxy and in Debian*.
9. **Always restore a "known good" image after each hardware test, and test against upstream release candidates early.** Small habits from the labgrid lab that stop a broken board poisoning the next run, and find bugs while a fix is still cheap. Source: labgrid talk.
10. **Microcontroller compilers are huge optional kits, never base.** `gcc-arm-none-eabi` is 508.87 MB, `picolibc-arm-none-eabi` 405.24 MB, `gcc-avr` 262.44 MB (installed sizes, Debian 13). They belong in a "Firmware maker" kit with a size warning. One rule worth passing to any agent that builds firmware: do not use the "freestanding" compiler flag when a C library exists. Source: *How Embedded C/C++ Toolchains Work*.

**Contradictions with our current plan:** none against a founder decision. Two things to review: (a) RT1 demands RT throttling off (`kernel.sched_rt_runtime_us` = -1), which the talk and its audience call risky on real hardware; (b) the scan gate says "no CRITICAL left" but cannot see Go libraries, so the gate is weaker than its description suggests. Also: report 06 and the pattern report treat the labgrid and ESSTRA ideas as absent; both are packaged only in `trixie-backports`, which our frozen-snapshot build must handle on purpose.

## 2. One section per talk

### 2.1 Project ESSTRA (7ucevxFV_AE)

- **Title:** Project ESSTRA: a software suite to enhance software transparency and traceability in the software supply chain (title shortened in the file header).
- **Speakers:** a Sony Group engineer (name uncertain in captions, "Taka ...") who leads licence compliance for Linux-based products, and Hideki Yamane (Debian developer, packager of `esstra`).
- **Listed:** 2026-11-15 · **Length:** 32:16 · https://www.youtube.com/watch?v=7ucevxFV_AE
- **About:** When you ship a program, which source files were really compiled into it? Most ingredient lists (SBOMs, "software bills of materials", the full list of what is inside a product) name a whole source package, so licence review covers documentation, tests and options that never reached the binary. ESSTRA is a GCC compiler plug-in that writes the list of compiled source files into a section of the binary itself. A helper script can add licence data per file and print it back. It is open source and packaged in Debian. The second half is a Debian idea: ship this data in "debug" packages.

**Key points**
- [03:15] The tool records source files actually used and embeds them, with their licences, in the binary.
- [07:53] The hard part of licence work is knowing where each binary came from; two case studies show extra licences found in folders nobody knew were compiled.
- [12:31] On 187 Debian binary packages, about 350,000 source files existed but only about 30,000 (8.8%) were compiled in.
- [13:17] Four steps: install the plug-in into GCC's spec file, build as usual, scan licences (Fossology "posology"), merge licences into the binary. No source change needed.
- [17:09] Goals: help upstream authors spot unintended files, and make correct SBOMs. Next: other compilers (LLVM).
- [20:15] Debian idea: generate the data for every package and put it in a debug-style package. Limits: GCC only (no Go, Rust, Clang); problems with link-time optimisation; needs per-package build-rule changes.
- [24:52] Audience: embedded absolute paths harm reproducible builds; Go and Rust vendoring is the security team's big worry; a similar result comes from DWARF debug data with Debian's `dwarf2sources`, no plug-in needed; SPDX 2.3 now, 3.0 later; suggestion to rebuild the whole archive with it using Debian's build-test tooling.
- Quote (ESSTRA talk): "which source files were compiled into the binary".

**What OneMind should do with this**
- **Watch** the plug-in itself. Reason: it works only for GCC, and almost all code we write is Go, Python or TypeScript. It is in `trixie-backports` (0.3.0), not in Debian 13 proper.
- **Adapt** the idea for C code we rebuild from Debian source (llama.cpp, whisper.cpp per report 06): use `dwarf2sources` (Debian 13 main, no compiler change) to list compiled files, and feed that to `os/update/licence-gate.py`. Reason: cheaper and also works with Rust if we ever ship it.
- **Take** the audience warning about vendored Go code (see 2.5, and the gap in section 1 item 2). Reason: our own binaries and the tailscale build are Go.
- **Take** the reproducibility warning: any tool that writes paths into binaries must pass `os/rootfs/repro-check.sh` before it joins the image.
- **Not for us:** putting this in every package; that is Debian's decision, not ours.

### 2.2 Real-Time capabilities on Debian (c9J1GAputlU)

- **Title:** Real-Time capabilities on Debian: Concept and practical use.
- **Speaker:** an open-source consultant at Savoir-faire Linux (name uncertain in captions), who works on a real-time server for electrical substations.
- **Listed:** 2026-10-15 · **Length:** 39:19 · https://www.youtube.com/watch?v=c9J1GAputlU
- **About:** "Real time" means answering within a promised time, not being fast. Linux is built for throughput, so a real-time setup trades speed for predictability. The talk goes bottom-up: hardware settings, the kernel, then system settings, and ends with "measure again and again". In Debian the real-time kernel is a normal package, and `tuned` can apply most settings.

**Key points**
- [01:36] Real time = bounded response, not speed. Hard real time (a miss is fatal) versus soft.
- [05:23] First question: do you need it at all? It lowers raw performance and raises predictability.
- [06:54] Hardware: CPUs have many sources of jitter (caches, branch prediction, frequency changes, hyper-threading). Fix the CPU at maximum frequency and turn off hyper-threading. System management interrupts (the motherboard pauses the CPU and Linux cannot see it) cannot be disabled in Linux; measure them with the hardware-noise tool.
- [12:16] The real-time patch set is now in the mainline kernel (the speaker says from 6.11; I believe the final merge was 6.12, UNVERIFIED). Debian 13 has the kernel as a package: `linux-image-rt-amd64` (6.12.117 in Debian 13).
- [16:05] Measure with `cyclictest` (how late a high-priority task wakes). The shape matters more than the number: a few 300 to 400 microsecond outliers mean missed deadlines. The OSADL site publishes reference graphs.
- [19:06] Schedulers: default "fair" scheduler is wrong for real time; use FIFO or round-robin, set per thread, and handle every task, not only yours.
- [23:41] Isolate CPUs for your task (kernel flags `isolcpus`, `nohz_full`, `rcu_nocbs`, interrupt affinity). Real-time throttling keeps a small slice for the shell; a share setting can pool it across cores.
- [29:50] Do not hand-edit kernel flags; use `tuned` (one profile file; it also fixes frequency and interrupts) and still choose priorities for your own tasks.
- [32:07] "Testing, testing and more testing" is the main advice (this phrase is the talk's own).
- [34:25] Audience: device drivers are where real-time still breaks (locks held while sleeping); use tracing tools (`trace-cmd`, `kernelshark`) to find why a task was late; do not run a task at 100% of a core, the system can lock up even with protections.

**What OneMind should do with this**
- **Take (already done):** Debian's own RT kernel, `tuned` and `rt-tests` are exactly our `x86_64-efi-rt` board and checks RT1 to RT3. Reason: Debian native first, and the talk confirms it is the standard route.
- **Adapt:** add to the hardware acceptance (IMG-03 / #150) a hardware-noise run (`rtla`, Debian 13 main, 1.61 MB) and a `cyclictest` run under load, because our QEMU check measures only wake-up delay in a VM and cannot see motherboard interrupts. Add `trace-cmd` (1.54 MB) to a developer kit, not to the base.
- **Adapt (review needed):** RT1 requires `kernel.sched_rt_runtime_us` to be `-1` (throttling off). The talk says that is safe only with CPUs set aside for the system, and an audience member warned of lock-ups. Suggest a hardware test with and without it, then decide. This is a review, not a reversal.
- **Watch:** no `linux-image-rt-arm64` exists in Debian 13 (checked), so real-time on Pi 5 or Jetson is not a Debian-native option; the board list in `os/boards` should say RT is amd64-only for now.
- **Not for us:** hard real time guarantees. Linux cannot be proven, and D-027 already puts physical safety in a certified safety control, not in our kernel.

### 2.3 How Embedded C/C++ Toolchains Work (giVK26fHeLw)

- **Title:** How Embedded C/C++ Toolchains Work.
- **Speaker:** Keith Packard (maintainer of the ARM bare-metal toolchain and `picolibc` in Debian).
- **Listed:** 2026-11-20 · **Length:** 39:00 · https://www.youtube.com/watch?v=giVK26fHeLw
- **About:** A toolchain is the set of programs (compiler, linker, standard C library) that turns code into a program for a small chip with no Linux. Debian ships about eight such toolchains, all packaged differently, many old, with private patches. The speaker asks the room how to make them uniform: one common source, one build recipe, a better C library by default. It is a call for volunteers more than a lesson.

**Key points**
- [01:45] "Freestanding" in the C standard means no C library at all. Many bare-metal projects use the freestanding compiler flag although they have a library, which switches off compiler checks and size optimisations. Quote (toolchains talk): "don't lie to the C compiler".
- [04:46] Eight toolchains found: ARM, AVR, H8300, MSP430, OpenRISC, RISC-V, SuperH, Xtensa (ESP8266). Versions range from GCC 3.4 to 14.2; some are one release behind or about to leave "unstable".
- [07:07] The ARM one ships two C libraries; the old one (`newlib`) has about 2,000 users and the modern small one (`picolibc`) about 200, mostly because of the default.
- [19:32] The "triplet" names (cpu-vendor-os) are inconsistent; the speaker keeps names compatible with each chip vendor's own toolchain.
- [24:51] Building a toolchain is a two-stage dance (compiler, then C library, then compiler again) because the C++ library depends on the C library. Clang is harder to extend with new chips than GCC.
- [31:00] Idea: package `crosstool-ng` (not in Debian 13, checked) to build cross toolchains from one source tree.
- [31:44] Idea: build the C library in both "small" and "fast" variants through the multi-library mechanism.

**What OneMind should do with this**
- **Adapt:** in the kit catalogue (report 06 section 4) make one "Firmware maker" kit (ARM, AVR, RISC-V) as an optional signed tool pack. Debian 13 sizes: `gcc-arm-none-eabi` 508.87 MB, `picolibc-arm-none-eabi` 405.24 MB, `gcc-avr` 262.44 MB, `avr-libc` 117.66 MB, `picolibc-riscv64-unknown-elf` 1,100.62 MB. Reason: serves the robotics and IoT boxes (ESP, Arduino, Pico) without touching the base.
- **Take:** the "hosted, not freestanding" rule goes in any builder brief that compiles firmware.
- **Watch:** if the toolchain people unify their packages, a kit would shrink; nothing to do now.
- **Not for us:** packaging toolchains, triplet naming, GRUB or U-Boot internals. We do not build or boot on bare metal.

### 2.4 Testing Debian on embedded systems using labgrid and gitlab-ci (GnIIEYRJpGg)

- **Title:** Testing Debian on embedded systems using labgrid and gitlab-ci.
- **Speakers:** two test engineers from Mettler Toledo (first names Manuel and Philipp; captions give no surnames).
- **Listed:** 2026-10-19 · **Length:** 43:57 · https://www.youtube.com/watch?v=GnIIEYRJpGg
- **About:** They test Debian-based products on real boards every night. The tool is labgrid (GPL, from Pengutronix): a small "exporter" computer next to each board controls power, serial console, flashing and network; a "coordinator" lists what is free; a client (laptop or CI job) reserves a board, runs a pytest test and releases it. A second part shows a proof of concept that tests Mobian phones the same way.

**Key points**
- [01:49] Why real hardware: new-kernel boot problems, timing measurements, external hardware that drops serial characters.
- [03:19] Example: a power-chip driver change made Ethernet and the SD card collide; the nightly run found it and the fix went upstream. Another: a headless board got a touchscreen config.
- [04:53] Structure: devices under test, one exporter per device (cleaner than one exporter for five), a coordinator (they run it in their own small Kubernetes), clients.
- [07:59] Config is a YAML file that names resources (a GPIO pin that switches power, a serial port matched by USB path so a swapped adapter still works), plus a "strategy" for states like "Linux is up".
- [14:07] Tests are plain pytest and should read like instructions to a colleague; results as JUnit files.
- [17:54] Benefits: a managed pool, nothing "disappears" (cables, adapters), a test place is described once and reused by developers, testers and CI.
- [20:13] Standardised setup: one container image for the coordinator, one SD image for exporters, one image for runners, one physical blueprint (exporter and board on one metal sheet; serial, Ethernet, USB, two GPIOs for power and boot jumper).
- [23:21] Two grids: a strict CI grid (always in a good state) and a relaxed developer playground.
- [24:54] Each CI test flashes the whole image to the board's storage, runs tests, then restores a "known good" image so the board goes back to the pool ready.
- [29:29] Phone test bench: Raspberry Pi plus relay board; they had to cut the serial lines because the board powered itself back through them; Postmarket OS wiki documented the phone serial ports.
- [36:29] Lessons: expect "farming" work (broken SD cards); automation is the only way across ten devices; test upstream release candidates as well as stable. Quote (labgrid talk): "the only chance is to automate it".
- [41:50] Q&A: the lab can feed Debian package testing too; one shared coordinator for community-hosted exporters is an idea.

**What OneMind should do with this**
- **Take:** build a first "test place": one Raspberry Pi as exporter, a relay for power, a USB serial adapter matched by port path, one real board (Pi 5 first, then the Dell). Run the first-boot test (F0 to F4) on it nightly. Reason: this is our biggest testing gap; QEMU cannot see boot-chain, SD, TPM and Secure Boot hardware faults, and the Lane S ceremony is about to depend on them.
- **Adapt:** run the coordinator on a Proxmox VM on the R530, and call the CI runner through a container. Debian 13 has these only in backports: `python3-labgrid` 26.0 and `labgrid-exporter` (checked). Our builds use a frozen snapshot of Debian, so using backports needs one explicit line in the plan, with the reason (Debian native first, no native alternative in main). Another native option is LAVA (`lava-server`, also backports only) or `openqa` (Debian 13 main); labgrid is the lighter fit for one lab.
- **Take:** restore a known-good image after each run, keep a "CI grid" and a "playground" apart, describe each test place in one YAML file in git.
- **Adapt:** reuse our existing criteria files as the test bodies, so the same pass and fail rules run in QEMU and on the board.
- **Watch:** an SD-card switch board for boards that boot from SD (the Elixir talk mentions one German vendor product, name not clear in captions).
- **Not for us:** phone bench, Mobian specifics.

### 2.5 Kubernetes in Debian: A Resurgence from the Ashes (jATLlRjSj-k)

- **Title:** Kubernetes in Debian: A Resurgence from the Ashes.
- **Speaker:** Arthur (surname and employer uncertain in captions), Debian maintainer.
- **Listed:** 2026-10-28 · **Length:** 20:58 · https://www.youtube.com/watch?v=jATLlRjSj-k
- **About:** Debian's Kubernetes package had been removed (old 1.20.5, open security bugs). A small team repackaged `kubectl` properly over two years, one dependency at a time, and `kubectl` is now in Debian stable. Next they plan `kubelet`, `kubeadm`, `kompose`, `k9s` and `helm`.

**Key points**
- [01:42] Goal of the team: stop vendoring dependencies and package each library once.
- [03:17] Kubernetes is Go, and ships a `vendor` folder of private library copies; Debian forbids that. Quote (Kubernetes talk): "stop vendorizing dependencies".
- [04:03] Upstream now mirrors its libraries in separate repositories, which made small source packages possible.
- [05:34] They cut the source from 14 MB to 3.2 MB (about 30,000 files removed) so only `kubectl` remains; the copyright file is minimal.
- [07:07] Update order must follow the dependency chain; the main merge request had 57 commits and 51 reviewers; building on many architectures found 32-bit bugs.
- [08:41] Tests use `kind` (Kubernetes inside Docker): two clusters, namespaces, an nginx deployment, scale up and down.
- [14:05] State: `kubectl` 1.32.3 in stable, shell completions and man pages included. Planned: 1.33.2 after the freeze.
- [15:36] Q&A: upstream releases every six months with little backwards compatibility; Debian may use backports or a "fast track". Debian's own infrastructure team would like Kubernetes for services but needs it to stay in every stable release.

**What OneMind should do with this**
- **Take (the facts):** in Debian 13 we have `kubectl` 1.32.3 (77.41 MB), `kind` 0.27.0 (no `kompose`); NOT in Debian 13: `k3s`, `kubelet`, `kubeadm`, `helm`, `k9s` (all checked, not found). So k3s stays a pinned, hash-checked download (`os/rootfs/fetch-k3s.sh`, `os/versions.lock.yaml`), and the PR text must say why Debian cannot supply it. k3s also bundles its own `kubectl` (UNVERIFIED here), so we do not need Debian's 77 MB one on the box.
- **Take (the risk):** vendored Go libraries are invisible to Debian's tracker. Our CVE scan runs Trivy with `--pkg-types os`, which covers Debian packages only, so the Go libraries inside k3s and `onemindd` get no CVE check today (confirm by one test run; see the table). Fix: add Trivy's library scan for Go binaries, with the same VEX gate, or at minimum report the findings without failing the gate.
- **Adapt:** because upstream k3s moves every six months (as the Q&A says), write one rule: which k3s versions we follow, how long, and who bumps the pin. Reason: Debian will not do it for us.
- **Watch:** if Debian packages `kubelet` and `kubeadm`, still not a reason to leave k3s (smaller, one binary, air-gap image), but check at each Debian release.
- **Not for us:** Debian's `kind` as our test tool; our tests run on k3s itself.

### 2.6 Rethinking Cryptography in the Linux Kernel: Preparing for the Post-Quantum (PQC) Era (PAJiknyEYHw)

- **Title:** Rethinking Cryptography in the Linux Kernel: Preparing for the Post-Quantum (PQC) Era.
- **Speaker:** Yunan Kim (kernel security researcher; says he is not a quantum expert).
- **Listed:** 2026-11-22 · **Length:** 40:56 · https://www.youtube.com/watch?v=PAJiknyEYHw
- **About:** An overview, not a kernel patch talk. Quantum computers break the maths behind RSA and elliptic-curve keys (Shor's method) and only weaken symmetric keys and hashes (Grover's method, a modest speed-up). So: replace key exchange and signatures, keep AES-128 or better and SHA-256 or better. It lists the standards and what Linux uses crypto for. No questions were taken (no time).

**Key points**
- [01:40] Quantum computers do not just run faster; they solve some problems normal ones cannot. Quote (PQC talk): "Quantum is no longer a distant future."
- [03:13] Shor's method breaks RSA and elliptic curves; about 4,000 logical qubits for RSA-2048, but millions of physical ones because of error correction.
- [04:47] Grover's method halves effective symmetric key strength: AES-128 and SHA-256 stay acceptable; AES-256 is comfortable.
- [08:43] Timeline: NIST programme 2017; final standards 2024 (ML-KEM for key exchange, ML-DSA and SLH-DSA for signatures); NIST says non-quantum-safe public-key crypto is deprecated about 2030 and disallowed about 2035; HQC chosen in 2025 as a second key-exchange standard.
- [11:50] Reality check: a machine able to break RSA-2048 needs millions of good qubits; today's largest has about 1,000 unstable ones; estimates run 13 to 30 years, though one 2025 analysis cut the estimate to under 1 million qubits.
- [18:52] "Harvest now, decrypt later": someone records encrypted traffic today and opens it in the future.
- [21:09] OpenSSH 10.0 (April 2025) uses a hybrid post-quantum key exchange by default. Debian 13 ships `openssh-client` 1:10.0p1.
- [30:21] Hash-based signatures (LMS and XMSS) are standardised but "stateful": you must never reuse a key state, and NIST currently forbids exporting the private key from the device, which is awkward for hardware tokens.
- [34:20] Europe's agencies require "hybrid" use (classical plus post-quantum together); the US is less strict.
- [36:38] What is exposed: key exchange (TLS, SSH, VPN), long-lived signatures, firmware and software update signatures (root of trust), and short-term login signatures (security keys).
- [39:43] Final slide, a table of what the Linux kernel uses crypto for, was not explained in the captions.

**What OneMind should do with this**
- **Take:** add a "crypto inventory" table to `os/update/KEYS.md`: each key or channel, its algorithm, its lifetime, and whether it is a secret-in-transit (urgent: record-now-decrypt-later) or a signature (less urgent). Known from our files: TUF online keys are ed25519; TUF root on YubiKey PIV is ECDSA P-256; RAUC bundles are X.509-signed. Reason: when a post-quantum scheme is needed we will know every place to change.
- **Take:** treat the mesh and any TLS between boxes as the first PQC concern. D-044 uses WireGuard-based tunnels (key exchange on Curve25519, not quantum-safe, UNVERIFIED by index), so recorded traffic is the real exposure. Backups are not: restic uses symmetric AES-256 with a password-derived key.
- **Take (free):** Debian 13 has `openssh-client` 1:10.0p1 and `openssl` 3.5.9. I believe OpenSSL 3.5 includes ML-KEM, ML-DSA and SLH-DSA (UNVERIFIED here). So the rescue console and tools get hybrid exchange without work.
- **Watch:** post-quantum update signatures. The ceremony (D-010, D-031) just locked three YubiKeys with P-256. Do not redesign it. But design the TUF and RAUC verification so a second, post-quantum signature can be required beside the first ("hybrid", as Europe asks). Stateful hash signatures conflict with "private key never leaves the token" and with a 2-of-3 ceremony, so ML-DSA or SLH-DSA are the likelier fit later.
- **Not for us:** kernel PQC internals. Report 01 already marks "Post-quantum: track only"; this talk confirms it and found no Debian 13 kernel feature to use (UNVERIFIED).

### 2.7 Infrastructure as Code Meets Linux Distribution: Our Debian Derivative CI/CD Experience (pamQt72w9Bg)

- **Title:** Infrastructure as Code Meets Linux Distribution: Our Debian Derivative CI/CD Experience.
- **Speaker:** the principal architect of Wind River Linux and of **Elixir** (the captions give his first name as both "Mark" and "Mike"; uncertain). Wind River is known for the VxWorks real-time OS and co-founded the Yocto and Zephyr projects.
- **Listed:** 2026-10-23 · **Length:** 44:59 · https://www.youtube.com/watch?v=pamQt72w9Bg
- **About:** Elixir is a true Debian derivative, announced at DebConf24, aimed at "edge to core" (the same Linux on small devices and servers from one supplier), with a paid 10-year supported version planned. The talk is how they build and ship it: all infrastructure as code, all packages built in CI, images tested in QEMU, a human promotes a nightly build to a release. It is the closest match to what we do, so section 2.7.1 compares point by point.

**Key points**
- [04:46] Why a derivative: the kernel, and conflicting vendor packages (two chip makers ship similar software). A derivative also lets you build your own build system.
- [05:32] A house rule: everything is automated unless someone proves it impossible. Quote (Elixir talk): "everything must be automated".
- [05:32] Reasons for CI/CD: famous failed updates (a cloud outage, a trading firm losing $440 million in 45 minutes, a thermostat firmware, a data migration); staff leaving; the xz backdoor as a reminder that one person must not be able to slip code in; history is kept in git; infrastructure can be copied.
- [10:52] Pain points: resistance (mailing-list culture), upfront cost, skills, tools that rebuild the image when only tools change, hardware tests on SD-card boards, legacy tools.
- [13:11] All infrastructure runs in AWS and is created from one git repository with OpenTofu; compute is throw-away; data is backed up.
- [15:31] About 100 packages differ from Debian (mostly branding such as `base-files`); the stated aim is to keep that number as small as possible and push changes to Debian.
- [17:48] The big pipeline is Debian's own Salsa CI pipeline, lightly changed: only amd64 and arm64, only "stable" for now, testing branch soon. A "shared" publish job pushes a built and tested package straight into the full package repository (aptly on S3).
- [19:20] Installer images use Debian's `debian-cd`; since it expects a full local mirror, they mirror only the needed packages (`reprepro` plus `filterdiff`) inside CI. GitLab's 1 GB artifact limit forced a separate store for DVD images.
- [21:41] Testing: images are booted in QEMU on AWS, reports in JUnit and Allure, attached to each build; hardware tests are planned through LAVA with an SD-card switch device. Results gate publishing.
- [26:18] Release: a nightly image becomes a release only when a person presses a manual "deploy" button in the pipeline; one failing network test was shown as a case a person judges.
- [27:04] A nightly job mirrors the other (unchanged) Debian packages into their repository: about 800 lines of Python with tests, still "scary" because a mistake can wipe the repository and S3 restores are slow.
- [28:35] Their to-do list: automatic rebasing, hardware lab sharing between people and CI, private-key management (AWS has only GPG-style keys), infrastructure monitoring, mixed cloud and local build machines, AI to cope with the CVE workload (claims Canonical has about 60 people on CVEs; unverified hearsay).
- [32:27] Q&A: first customers are retail (shop music, then point-of-sale), then aerospace and defence; the support plan is Debian-like with a paid 10-year tier; tests are public except the infrastructure repository; image can also be built as a root file system or OSTree.

#### 2.7.1 Elixir against OneMind, point by point

| Topic | Elixir (Wind River) | OneMind today | Who is stronger, and what to take |
|---|---|---|---|
| Why derive | Kernel and vendor packages; own build system | Debian kernel (Pi 5 uses Raspberry Pi's kernel); own layer: gateway, daemon, dashboard (D-007) | Same logic. No change. |
| Size of the delta | About 100 changed packages, kept small on purpose | Debian packages unchanged; our files are laid on top as "layers" (`os/rootfs/layers`); exact patched-package count UNVERIFIED | Same spirit. We avoid patched packages, which is cheaper to maintain. |
| Where our code lives | Built as `.deb` packages in their own repository | Copied as layers and downloaded binaries; own apt repository only planned (report 06 section 10) | They have a package trail we lack; we do not need `.deb`s for a read-only image, but kits will (sysext packs). |
| Freeze and reproducibility | Nightly mirror job, no stated pinning; risk of repository damage | Dated Debian snapshot pinned in `os/versions.lock.yaml`, `repro-check.sh` builds twice and compares bytes, the release is a git tag | **We are stronger.** Their 800-line mirror fear is the problem our snapshot design removes. |
| Infrastructure as code | OpenTofu builds the whole AWS setup from git | GitHub Actions workflows; runner and lab setup by scripts (detail UNVERIFIED); OpenTofu is not in Debian 13 (checked) | **Watch.** Keep lab and CI setup as scripts in git (their rule); do not adopt AWS-only designs, our sovereign rule forbids it. |
| CI pipeline | Debian's Salsa pipeline, lightly changed | Own workflows (`image.yml`, `security-nightly.yml`, `battery.yml`) | Equal. No change. |
| Image build | `debian-cd` ISOs, rootfs or OSTree | One container-based rootfs, assembled to a signed RAUC bundle and an installer stick | Ours fits an appliance; their ISO route is for general servers. Not for us. |
| Testing | QEMU gate; JUnit and Allure report attached to each build; LAVA hardware planned | QEMU battery T0 to T11 and many criteria files with pre-registered pass rules (`test/qemu`); no automated real-board test | **We are stronger on rigour, they on readable reports, both weak on hardware.** Take: a plain per-build HTML or JUnit summary a founder can read (see table). |
| Release step | Manual "deploy" button after nightly | Publish switch (`ONEMIND_SECURITY_PUBLISH`), dry runs by default, staged rollout 10, 50, 100 percent, TUF-signed | **We are stronger.** Their "a person decides" step is our publish switch. |
| Updates on devices | Not explained in the talk; paid support ties to Debian's CVE flow | Signed A/B image swap, health-gated rollback, nightly CVE check with automatic snapshot choice (`check-security.py`, `pick-snapshot.py`, VEX) | **We are stronger.** Their AI-for-CVEs idea: our check is already automatic; AI could draft the "why not affected" notes (human approves). |
| Key handling | Open problem: AWS cannot hold their private keys | Offline TUF root on 3 YubiKeys, 2-of-3, online keys in a locked environment (D-010, D-031) | **We are stronger.** |
| Hardware lab | Open problem: sharing between CI and people; SD-card switch board | R530 lab, no board automation | **Both open.** Take labgrid (section 2.4). |
| Monitoring of the build system | Open problem | Expiry checks (`root-expiry`, `cert-expiry.sh`), nightly health | Equal or ahead. |
| Open or closed tests | Argues tests must be public | Repo public; criteria files public | Same. |
| Support horizon | Planned paid 10-year tier | Debian's security window; D-007 sets Debian 13 as base | **Watch.** Plan the Debian 13 to 14 move date early, because the signed-update promise needs it. |
| Customers | Retail first, aerospace second | Home and field box | Different; no lesson. |

**What OneMind should do with this talk**
- **Take:** one readable test report per build (JUnit or a simple HTML page), stored with the release assets, so a non-engineer can see what passed. Reason: they say it removes coordination between teams.
- **Take:** keep image-making and tool-making in separate CI stages so a tool change does not force a full image rebuild. We already have `buildx-cache.sh`; check the stage split.
- **Adapt:** use their rule "everything is automated unless proven impossible" as a line in `docs/leap/BUILDER-BRIEFING.md` (a docs change for Zeus to approve, not an edit here).
- **Watch:** the mirror-script scare. If we start our own apt repository for kits, keep it append-only with signed snapshots, so one bad run cannot erase it.
- **Not for us:** AWS hosting, `debian-cd` ISOs, a paid-support tier (not our business model).

### 2.8 New Directions in Rust packaging - workshop (tZAdh8zcZ68)

- **Title:** New Directions in Rust packaging (a BoF workshop).
- **Speakers:** a moderated discussion between Debian Rust packagers; names in captions are unreliable ("Yonas", "Fabian", moderator "Ollie"; uncertain).
- **Listed:** 2026-12-04 · **Length:** 45:51 · https://www.youtube.com/watch?v=tZAdh8zcZ68
- **About:** How Debian turns Rust libraries ("crates") into packages. One group wants to stop running the compiler during package builds and instead rewrite version rules after install by a package trigger; the other group fears confusion and hidden changes. No agreement, an experiment was allowed. Side topics: too many generated "provides" lines make the archive index huge; and a licence disagreement (tools are MIT versus GPL).

**Key points**
- [00:10] Two workflows exist: the Rust team's patch-based one and the author's `dh-cargo` fork approach.
- [02:28] Proposal: no compiler run when building library packages; test in autopkgtest only; relax version limits on install through a trigger, controlled by the library that was depended on.
- [06:22] Objection: failing autopkgtests on a rare architecture can block a new package from entering testing.
- [14:07] Objection: files on disk would differ from files in the package; downstream distributions want strict versions in package metadata.
- [20:08] Disagreement: assume things work and fix if broken, or assume breakage and check first.
- [33:53] The team already reduced index size by building one package per crate; more cuts planned (drop fully-versioned "provides", collapse feature lines).
- [41:33] Packagers of non-Rust programs that use Rust libraries must hand-patch dependency lists; a new `dh-cargo` command to read a lock file helps.
- [44:37] Quote (Rust talk): "we promise not to break anything too badly".

**What OneMind should do with this**
- **Watch:** nothing in the image is a Rust program that we build; Debian's Rust tools (`cargo` 1.85.1, `rustc` 1.85.1, `debcargo`, `dh-cargo` 32 in Debian 13) matter only if a kit or a rebuilt tool needs them. Our Tauri desktop app is built on Macs and Windows, outside the OS image.
- **Take (one thing):** if we ever rebuild a Rust-based tool for a kit, use Debian's crate packages and note it in the PR; do not download crates from the internet in the image build. Reason: Debian native first, and the sovereign rule (offline, owner's own copies).
- **Not for us:** the trigger proposal, index-size debate, licence argument.

### 2.9 What's new in OpenStack Epoxy and in Debian (Z7LmOlVEnBI)

- **Title:** What's new in OpenStack Epoxy and in Debian.
- **Speaker:** "Zigo" (the Debian maintainer of OpenStack since about 2010; real name Thomas Goirand from my knowledge, UNVERIFIED in captions).
- **Listed:** 2026-10-25 · **Length:** 44:05 · https://www.youtube.com/watch?v=Z7LmOlVEnBI
- **About:** Update on running a public cloud (OpenStack) on Debian: new versions, dropped projects, new features (confidential VMs, shared file systems), his own installer that does bare-metal setup from Debian packages alone, and a live demo of draining one server with HAProxy.

**Key points**
- [04:44] OpenStack now allows skipping every second release; he backports every release to Debian stable from his own unofficial repository because Debian has no PPAs.
- [07:44] Upgrade path example: Bookworm to Trixie goes through several OpenStack steps, and he advises never mixing a Debian upgrade with an OpenStack upgrade.
- [08:30] Several OpenStack projects died for lack of contributors; one, Murano, has a serious security issue.
- [10:46] RabbitMQ 4 in Trixie removed mirrored queues; moving to "quorum queues" needs a full stop and queue deletion.
- [14:38] A new shared-file feature (VirtioFS) replaces a single-point-of-failure NFS workaround.
- [18:26] AMD memory encryption plus virtual TPM plus disk encryption gives "confidential computing" so users need not trust the host.
- [22:16] Trixie gotchas: a MariaDB setting must be changed or everything silently breaks.
- [32:16] His installer upgrades through a script that drains servers one at a time with HAProxy.
- [41:43] Packages versus containers: packages give you traceability and an SBOM. Quote (OpenStack talk): "You know where it comes from."

**What OneMind should do with this**
- **Not for us:** OpenStack is a data-centre cloud; OneMind is one box, with k3s, in a home or field site. Reasons: scale (three controllers minimum), different job, and the sovereign design already covers "own cloud" at box size.
- **Adapt (one pattern):** his own repository for what Debian lacks, enabled by the Debian-native `extrepo` tool (`extrepo` 0.14, Debian 13 main), is the model for our planned kit repository; signed, versioned per Debian release.
- **Take (one habit):** never combine an OS change with an application change in the same update; our trains already follow this by keeping the k3s pin and the Debian snapshot as separate lines in `versions.lock.yaml`.
- **Watch:** `haproxy` drain commands are a good pattern if we ever run two boxes behind one address (D-037 sharing between hubs).

## 3. Changes to our plan because of the videos

| Item | From talk | Touches | Suggested next step |
|---|---|---|---|
| Scan Go libraries in the CVE gate (Trivy runs with `--pkg-types os` only) | Kubernetes; ESSTRA Q&A | `os/update/scan-rootfs.sh`, `scan-gate.py`, SBOM; D-B1.5 | One test run of Trivy with library scanning on the built rootfs; record how many Go findings k3s and `onemindd` produce; then decide gate versus report-only. |
| k3s is not in Debian 13; write the reason and a version-follow rule | Kubernetes | `os/rootfs/fetch-k3s.sh`, report 06, Debian-native-first rule | One paragraph in the next k3s bump PR plus a line in `os/versions.lock.yaml` comments naming who bumps it. |
| Automated real-board test place (labgrid) | labgrid | D-004 hardware, R530 lab, Lane S, report 06 | Pilot: one Pi exporter, one relay, one board, run F0 to F4 nightly; decide backports handling for `python3-labgrid` first. |
| Known-good image restore and CI versus playground grids | labgrid | the lab runbook | Put both rules in the pilot's README. |
| RT hardware acceptance: add hardware-noise (`rtla`), loaded `cyclictest`, hyper-threading and CPU-isolation notes | Real-Time | `os/boards/x86_64-efi-rt`, `test/qemu/CRITERIA-REALTIME.md`, issue #150 | Add to the physical-hardware acceptance list when the Dell or a test PC is free. |
| Review RT1's "throttling off" requirement | Real-Time (and its Q&A) | RT1 in `CRITERIA-REALTIME.md` | Ask the RT owner to test on hardware with and without it; never edit the pre-registered criterion to make it pass, add a new one. |
| RT is amd64-only in Debian 13 (`linux-image-rt-arm64` absent) | Real-Time | `os/boards/*` docs | Say so in the board README. |
| Crypto inventory table and "second signature" design note | PQC | `os/update/KEYS.md`, D-010, D-031, D-044 | Write the table; no code. Ask Zeus before touching the ceremony. |
| Mesh and TLS as first PQC exposure | PQC | D-044, #1648 | Note in the mesh engine tracking issue; check what the chosen engine plans for post-quantum key exchange. |
| Per-build readable test report | Elixir | `battery.yml`, release assets | Check whether battery results can be emitted as JUnit and a one-page summary. |
| Own kit repository modelled on `extrepo` and signed snapshots | OpenStack; Elixir | report 06 section 10, kit engine | Add "use `extrepo` format, append-only, signed" to the kit-engine task. |
| File-level licence data for C packages we rebuild (`dwarf2sources`) | ESSTRA | `os/update/licence-gate.py`, llama.cpp rebuild | Try on one rebuilt package; keep `esstra` as watch (backports only). |
| "Firmware maker" optional kit with sizes | Toolchains | kit catalogue (report 06 section 4, `kits.json`) | Add one kit entry with the five package names and their sizes. |
| "Hosted, not freestanding" rule for firmware builders | Toolchains | builder briefs | One line in the brief; only matters when firmware work starts. |
| Plan the Debian 13 to 14 move early | Elixir (support horizon) | D-007 | Add a date question for Zeus; no action now. |

Backports note for all rows that use `python3-labgrid`, `labgrid-exporter`, `lava-server` or `esstra`: these are in `trixie-backports` only (checked). Our image build uses a dated Debian snapshot, so a backports source must be added on purpose, pinned to the same date, and named in the PR.

## 4. Not yet covered

Two of the eleven videos had no captions, so nothing about them is in this file and nothing is guessed:

- **YQjPsRIo4KM**: no captions.
- **aATB_RK9Klo**: no captions.

**How to get them (offline, no account needed):**
1. Download only the audio of each video with a downloader such as `yt-dlp` (`yt-dlp -x --audio-format wav <link>`), into a new empty folder.
2. Transcribe locally with an open speech model. In Debian terms, `whisper.cpp` is in Debian 14 "forky" only, not Debian 13 (per report 06), so use the PyPI or source build of `faster-whisper` or `whisper.cpp` on a lab machine, outside the image.
3. Keep timestamps in the output so the notes can use `[mm:ss]` markers like the others.
4. Read the transcript, correct names by context, then add two sections to this file in the same layout.

Until then, treat any claim about those two talks as UNVERIFIED.
