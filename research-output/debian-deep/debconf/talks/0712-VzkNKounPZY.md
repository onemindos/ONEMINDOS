<!-- SPDX-License-Identifier: Apache-2.0 -->
# Deep Learning & Accelerated Calculation with Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=VzkNKounPZY |
| Event and speaker | DebConf20 (2020), per the archive link in the transcript header. The speaker identifies as "Lumin" (heard as "Lumi") and the host thanks "Mojo"; full name UNCERTAIN |
| Length | 19 min (talk about 11 min, then a Q&A held mostly in a text pad) |
| Area | ai |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a short 2020 status report; two ideas still matter for us: pick the BLAS maths library through Debian's alternatives system, and treat model licences as a software-freedom question |

## The answer first
This is a short overview, from 2020, of how Debian was bringing deep-learning tools in: maths libraries, PyTorch, TensorFlow and AMD's GPU stack.
Most of the status is out of date now.
What still helps OneMind: the speed of local AI on a CPU box depends heavily on which BLAS (basic matrix maths) library is active, and Debian lets you switch it with one standard mechanism.
Most useful thing to do: when we rebuild llama.cpp for Debian 13, check which BLAS backend it uses and test OpenBLAS on our x86 and arm64 boxes.

## What the talk says
- [00:19] Deep learning means deep neural networks. The typical job is classification, for example deciding that a photo shows a cat by scoring a fixed list of categories.

- [01:41] A network is a chain of layers. Common ones: convolution (for images), linear, activation and pooling. The heavy work is in linear and convolution layers, and both boil down to matrix multiplication.

- [03:02] Three ways to speed this up: run in parallel on many CPU threads (OpenMP, a standard way to split work across cores), arrange memory access to use the CPU cache better, and use hardware acceleration.

- [03:46] Hardware options compared. CPU vector instructions such as AVX2 (SIMD: one instruction works on many numbers at once) help but are far too slow for neural networks. OpenCL works but is hard to program and has little machine-learning support. NVIDIA CUDA is the most mature and widely used, but proprietary. AMD ROCm is CUDA's open-source rival, not yet mature. Intel's coming GPUs will use SYCL (a higher-level model on top of OpenCL), also open and immature.

- [05:12] The speaker's Debian work falls into four parts: maths performance libraries, deep-learning frameworks, AMD ROCm, and Intel SYCL (waiting for Intel to upstream its code into LLVM).

- [06:45] BLAS and LAPACK (the standard libraries for matrix and linear-algebra maths) are special in Debian: the system libraries libblas and liblapack are "virtual" and chosen through update-alternatives (Debian's switch for picking one of several providers).

- [07:09] OpenBLAS is the fastest free BLAS. Intel MKL is faster but not free, so it was registered with the lowest priority. For LAPACK, a faster free option (libflame, heard as "LabFlame") was being packaged. These libraries sit under GNU Octave, NumPy and SciPy, so their speed affects many users.

- [08:08] TensorFlow is blocked by its build system Bazel (written in Java, changing fast); early packaging exists on Salsa, Debian's GitLab. PyTorch and its dependencies were waiting in the NEW queue (Debian's review queue for new packages).

- [08:42] The speaker had no plan for a CUDA build of PyTorch, only a ROCm build once the ROCm compiler is in Debian. Caffe is in Debian but now seen as teaching code; MXNet was planned.

- [09:18] ROCm: the kernel driver is already in mainline Linux and usable, but the rest of the stack was being packaged from scratch and may need non-free firmware.

- [10:01] A proposal called "SIMDebian" to raise the default CPU instruction baseline in Debian's build flags was stalled, because the real speed gain was not proven.

- [10:30] The speaker drafted an unofficial machine-learning policy for Debian on how trained models fit software-freedom rules.

- [11:04] Q&A went mostly through a text pad because of audio delay; one question asked which library was faster than OpenBLAS (the answer was not spoken aloud).

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Ship OpenBLAS and select it through update-alternatives for libblas/liblapack in the image (our note: packages libopenblas0 and the alternatives links) | Take | Local AI models, image build | Debian-native way to get the fastest free matrix maths; no custom build |
| When rebuilding llama.cpp/libggml for Debian 13 (already in our plan), benchmark its CPU, BLAS and Vulkan backends on old x86 PCs and Raspberry Pi 5 (our note) | Adapt | Local AI (llama.cpp route), hardware support | The talk shows BLAS choice drives CPU speed; our boxes are often GPU-less |
| Keep proprietary Intel MKL and NVIDIA CUDA out of the base image; offer them only as optional, licence-flagged kits for boxes with that hardware (our note) | Adapt | Kits/offline packs, licence tracking | Matches the talk's free-first priority and our DFSG gate |
| Use Debian's ROCm packages for AMD GPU boxes instead of building our own (our note: verify which ROCm parts reached Debian 13) | Watch | Local AI on GPU boxes | The talk shows ROCm packaging had just started in 2020 |
| Read Debian's machine-learning policy draft when writing our model-licence rules (our note) | Watch | Model packs, licence gate | We already refuse Llama and Gemma community licences; the draft frames the freedom question for models |
| Raise the CPU baseline (like SIMDebian) for our own packages | Not for us | Image build | We run on old PCs, and the talk says the gain was unproven |

## Debian packages, tools and commands named
- OpenBLAS — fast free BLAS library — in Debian, recommended provider
- libblas / liblapack — virtual BLAS/LAPACK shared libraries — in Debian, chosen via update-alternatives
- update-alternatives — Debian tool to pick one of several providers — in Debian
- Intel MKL — Intel's maths library, not free — registered in Debian at lowest priority
- libflame — faster free LAPACK — being packaged at the time (name UNCERTAIN, heard "LabFlame")
- GNU Octave, NumPy, SciPy — science tools that use BLAS — in Debian
- PyTorch — deep-learning framework — in the NEW queue at the time
- TensorFlow, Bazel — framework and its build system — not in Debian at the time
- Caffe — older deep-learning framework — in Debian
- MXNet — framework — planned
- ROCm — AMD open GPU compute stack — being packaged from scratch
- CUDA — NVIDIA's proprietary GPU stack — named, not planned for PyTorch
- OpenCL, SYCL, OpenMP, AVX2, LLVM — standards and tools named, Debian status not stated
- Salsa — Debian's GitLab server

## Open questions and things to verify
- Everything here is a 2020 snapshot. PyTorch, ROCm and the BLAS options have moved a lot since; check the Debian 13 state before planning (our note: our plan already says python3-torch is in Debian 13 and llama.cpp is only in Debian 14).
- Which library is "faster than OpenBLAS and still in progress": heard as libflame; the spoken answer was not captured. UNCERTAIN.
- Whether the machine-learning policy ever became official is not covered.
- Whether ROCm needs non-free firmware for our target cards is left open.
- "AlphaGo ... play chess" is as the speaker said; AlphaGo actually plays Go (our note).

## One line from the talk
"supporting AMD ROCm from Debian is beneficial to the free software community"
