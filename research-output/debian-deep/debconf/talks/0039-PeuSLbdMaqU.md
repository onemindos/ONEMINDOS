<!-- SPDX-License-Identifier: Apache-2.0 -->
# ci.rocm.debian.net: a Debian CI with AMD GPUs, for AI/ML packages

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=PeuSLbdMaqU |
| Event and speaker | DebConf25 (from the archive link in the transcript header). Speaker introduced as Christian Kastner, a Debian Developer working on data science, AI and machine learning packages |
| Length | 47 min |
| Area | ai |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — a working pattern for testing software on real hardware (GPUs) with Debian's own test tools, which is exactly the gap in our test setup |

## The answer first

Debian's normal test farm has no graphics cards, so GPU software could not be tested. This team built a second test farm with real AMD GPUs and small tools that hand a GPU into a container or a virtual machine.
For OneMind the value is the pattern, more than the AMD software itself: tests that skip cleanly when the hardware is missing, tests shipped as an installable package so a user can run them on their own box, and a scheduler that re-tests everything when the kernel changes.
Single most useful thing: copy the "skip when no hardware, run for real in the lab" test design for our GPU, TPM and board-dependent checks, and ship those checks on the box as a self-test.

## What the talk says

- [00:33] Two goals: show what the team built over the past two years, and start a discussion on how Debian itself must change, because today's Debian infrastructure and rules cannot express what they need.
- [01:36] Why GPUs matter for AI. A GPU (graphics card) has very many simple processing cores, up to about 20,000, where a normal processor has a few complex ones. Neural networks are mostly large batches of simple multiplications, which is the ideal job for that.
- [04:02] ROCm and CUDA are both higher-level software libraries for computing on GPUs. CUDA (NVIDIA) dominates but is proprietary and restrictive. ROCm (AMD) is fully open source under the MIT licence, which is why it suits Debian.
- [05:06] How Debian tests. autopkgtest runs a package's tests against the installed package, in a container or a QEMU virtual machine, and can re-run them whenever a dependency changes. debci is the system that schedules those tests on worker machines. ci.debian.net is the official instance, and a failure there can stop a package moving into testing (the next release in the making) or get it removed.
- [06:24] The gap: autopkgtest does not know what a GPU is and cannot pass one into the test environment, and debci has a field for processor architecture but none for GPU architecture.
- [06:53] The fix for containers, in trixie: a package heard as "rocm-podman-support" with three commands plus one autopkgtest backend. A setup command checks the machine and user permissions and says what to fix. A create command builds a ready image. A run command starts a container with every GPU on the machine passed in. In the demo, adding "+rocm" to the Podman backend name made tests that were skipped start running.
- [11:44] The same for QEMU virtual machines. The speaker prefers it because the kernel and firmware inside the VM can be tested too; a container always uses the host's kernel and firmware. But passing a GPU through to a VM is not officially supported and is fragile: one GPU generation (heard as RDNA 2) has worked without trouble, the next (RDNA 3) has given far more problems.
- [13:30] Tools for maintainers (heard as "pkg-rocm-tools"). One command gives the current list of supported GPU types, so it is no longer hard-coded in each package; when a new GPU family appears the team updates one list and rebuilds the affected packages. A test launcher wraps any test: with no GPU it exits with the "skipped" status (code 77), so the official CI ignores it; on the GPU farm it runs for real and also collects kernel messages, firmware information and logs.
- [16:55] ci.rocm.debian.net is a fork of the Debian CI software with GPU support added. Each package shows results per GPU architecture, 18 of them at the time. Most machines are run privately by one AMD employee who is also a Debian Developer and by the speaker, who asks for hosting space. Anyone with a Debian Salsa login can request a re-test (said at [25:09]).
- [19:43] An internal scheduler watches only the ROCm team's packages and what depends on them. A change cascades down the whole tree. A kernel update is one of the most important triggers, even though no package formally depends on the kernel.
- [21:45] A small tool set for operators lets a test worker and a human share one GPU by taking turns, with shared developer machines in mind.
- [22:21] Tests are also shipped as ordinary "-tests" packages in a standard location. A user with a bug installs the test package, runs it, and sends the output, with no test framework needed. Benchmark packages are being added. A common real failure they see is numerical precision differing between GPU types.
- [26:25] The open problem: a package cannot declare "I only work on this GPU type". Their "+type" suffix on the architecture is a temporary hack. The same need will arise for CUDA and for NPUs (AI accelerator chips). Maybe a simple bridge between the two CI systems is enough; changing Debian Policy is slow and painful.
- [29:54] Questions. The first questioner (role not stated in the talk) wants this wired into britney, the tool that decides what enters the next release, before forky, and warns the interfaces will change. The tools are not really AMD-specific and could become general GPU tools. Tests are run from the installed test packages, never from source, because build machines have no GPUs.
- [32:50] Ideas from the audience: test trigger hints so the scheduler needs no special kernel rule; an autopkgtest "classes" field meant for hardware-specific tests, which the speaker found no tool actually reads; and at [44:24] AppStream hardware metadata (data that matches packages to device IDs). The speaker's test for any such idea: the data must sit in the archive's index files, because unpacking every package to find it costs too much.
- [35:13] How the farm shares cards: one test worker per GPU, each with its own settings and its own job queue, so several GPUs in one machine run tests at the same time. This works well with QEMU. With Podman the driver cannot split the cards between containers, so those machines hold only cards of one type.
- [38:16] Newer packages record in a package field which GPU types they were built for. It shows in the archive index, so the scheduler, the CI and users can read one source instead of several lists.
- [40:10] The AMD engineer adds: GPU type names do not map one to one (a build for one type also runs on a near neighbour), mixing GPU types on one machine is not supported by the driver, and real bare-metal test machines are still wanted; one large university machine takes 10 to 15 minutes to boot.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Write hardware-dependent tests so they exit "skipped" (code 77) when the device is absent and run fully in the lab | Take | QEMU batteries, hardware lab, CI | Lets one test set live in normal CI and in the lab without false failures. (our note) Fits our gap: no automated real-board tests yet. |
| Ship box self-tests as an installed package a user can run and send back (GPU, TPM, disk, network) | Adapt | Go daemon and CLI, diagnostics for the live bug loop | Their "-tests" packages turn a vague bug report into real output. (our note) Our diagnostics step in the live bug loop is the natural home. |
| Use autopkgtest as the test runner for our own .debs, with its Podman and QEMU backends | Take | Our own .deb packages, CI | The talk's whole setup rests on it. (our note) Debian native first: Debian already has the runner, the skip rules and the backends. |
| Re-run the hardware and AI test set whenever the kernel or firmware in the image changes | Take | Image build, real-time kernel variant, update gate | The talk treats a kernel change as one of the most important triggers because nothing formally depends on the kernel. (our note) Same holds for our GPU, Jetson and real-time builds. |
| Prefer a QEMU VM with the device passed through when the test must cover kernel and firmware; use containers when it need not | Adapt | Hardware lab (VM host), boot batteries | Containers reuse the host kernel, so they cannot prove our image's kernel. But GPU pass-through is fragile, so expect per-card differences and keep one bare-metal path. |
| Evaluate the ROCm packages and "rocm-podman-support" for an AMD GPU kit | Watch | Local AI, GPU Compute kit | The talk says ROCm is open source (MIT) and its tools are in trixie, with interfaces still changing. (our note) Our plan uses the Vulkan and OpenCL route for AMD and Intel GPUs; ROCm could be an optional path later, and whether it is faster for us is not shown in the talk. |
| Keep one central list of supported hardware types that packages read, never a list copied into each package | Take | Kits, hardware card, board support | Their lesson from hard-coded GPU lists: one new device meant touching every package. |
| Follow how Debian decides to express "this package needs this GPU" (AppStream hardware metadata, test classes) | Watch | Market, kits | The talk leaves this open. (our note) We face the same question for kits that need a GPU or NPU. Better to adopt Debian's answer than invent one. |

## Debian packages, tools and commands named

- autopkgtest — Debian's tool for testing installed packages — in Debian.
- debci — the CI system built on autopkgtest; ci.debian.net is the official instance — in Debian.
- ci.rocm.debian.net — the team's separate CI with AMD GPUs — a Debian-hosted name, run on private hardware.
- rocm-podman-support (name as heard, UNCERTAIN) — setup, create and run commands plus a Podman autopkgtest backend with GPU — the talk says it is in trixie.
- QEMU GPU backend for autopkgtest (package name not clearly stated) — same idea for virtual machines — described as upstreamed.
- pkg-rocm-tools (name as heard, UNCERTAIN) — supported-GPU-list command and the test launcher — described as in the official archive.
- podman — container runner — in Debian.
- qemu — virtual machine and emulator — in Debian.
- ROCm, rocBLAS, rocRAND — AMD's open GPU computing libraries — packaged in Debian by the ROCm team.
- CUDA, cuBLAS — NVIDIA's proprietary equivalents — named for comparison.
- BLAS — standard linear algebra library interface — named as background.
- A GPU sharing tool set for operators (heard as "GPU end of utilities", possibly gpuenv-utils, UNCERTAIN).
- debci scheduler (team-internal, unpublished) — triggers tests on package and kernel changes.
- britney — the tool that decides what moves into the next release — named in questions.
- AppStream metadata with modaliases — matches packages to hardware IDs — named in questions.
- LabGrid — bare-metal test lab software — mentioned as an option, not evaluated.
- Salsa — Debian's GitLab; its login is used to request tests.

## Open questions and things to verify

- Exact package names were hard to hear (the support, tools and GPU-sharing packages, and the test package used as an example). Verify in the Debian archive before citing them. UNCERTAIN.
- The talk says three processor architectures have AMD GPU drivers but the transcript does not name them. (our note) Check whether arm64 is one, for our boards.
- Which GPU generations pass through to QEMU reliably was stated only for two families; anything else is untested as far as the talk says.
- The interfaces were said to be likely to change before forky. Anything we adopt should be pinned and re-checked.
- Has the bridge to the official CI or a GPU architecture field been agreed since? The talk leaves it open.
- (our note) Our local AI route is llama.cpp with Vulkan. Whether ROCm gives a real speed gain on the AMD hardware we target needs a measured test, not an assumption.
- (our note) Our lab host runs VMs; whether its cards and firmware allow device pass-through at all is a first thing to test before planning VM-based hardware tests.
- Multiple GPUs in one container cannot be separated yet, per the talk; an environment variable was only floated as an idea.

## One line from the talk

"I do want to move these machines out of my living room."
