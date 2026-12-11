<!-- SPDX-License-Identifier: Apache-2.0 -->
# Packaging Tensorflow for fun and profit

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=SfzDFeWDWzg |
| Event and speaker | Debian Reunion Hamburg 2022 (from the archive link); speaker introduced as Felix, a computer scientist at Siemens |
| Length | 20 |
| Area | ai |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a real field report on packaging an AI stack and an accelerator driver the Debian way, with offline, reproducible, cross-built builds |

## The answer first
Siemens needed TensorFlow Lite and a Google Coral accelerator driver on Debian-based industrial boxes, so they repackaged it themselves. The lesson for OneMind: AI engines with their own build systems are expensive to package and to keep current. Prefer engines Debian already packages (our llama.cpp rebuild route), and copy two good habits from this talk: build with the network blocked, and ship accelerator kernel drivers as both a DKMS package and a pre-built module package.

## What the talk says
- [00:37] Debian already had a TensorFlow package, but it was far too old for their needs, so they had to redo it.

- [01:12] The speaker works at Siemens, which ships many products built on Debian, on both ARM boxes and larger x86-64 industrial PCs (IPCs).

- [01:52] Customers wanted machine-learning accelerators inside those boxes. The example is the Google Coral Edge TPU: a cheap chip on PCIe or USB that takes model work off the main CPU.

- [02:45] Google already offers .deb files for Coral, but they come from Google's own build system as pre-built blobs, not built the Debian way. Siemens wanted to know exactly what is inside.

- [03:12] Goals: cross-building (building ARM packages on a fast x86 machine, because emulated builds of TensorFlow take far too long), an SBOM (software bill of materials, a list of every component), reproducible builds (same input gives byte-identical output), and staying close to upstream so they never carry a private fork.

- [04:55] The USB Coral needs no kernel module. The PCIe one does, so they ship a DKMS package (source that rebuilds itself for each installed kernel) and also a pre-built module, because embedded targets normally have no compiler.

- [05:41] Downloading dependencies during the build is bad practice. They pre-download everything into the source archive and build only from that.

- [06:21] The Coral library (libedgetpu) comes in "max" and "standard" flavours; max runs the chip faster and hotter. The Edge TPU model compiler is binary-only, but users run it on their own machines, not on the product.

- [08:02] libedgetpu depends on TensorFlow Lite, which Debian's TensorFlow package did not build at all.

- [08:31] TensorFlow builds with Bazel, Google's build tool, which fetches all its own dependencies (even compilers) and needs closely matched versions. TensorFlow has a switch (TF_SYSTEM_LIBS) to use system libraries instead, but only for some libraries, listed by hand.

- [10:06] Bazel keeps its cache in the home folder, which breaks clean, isolated package builds.

- [10:45] Their debian/rules has a manual step that lets Bazel fetch everything once, fixes absolute symlinks in the cache to relative ones, and puts the cache in the source package. At build time they set HTTP proxy variables to a dead address, so any missed dependency makes the build fail loudly, and point Bazel's repository override flag at the bundled copies.

- [12:31] Many Python build dependencies were not packaged in a cross-build friendly way; they fixed and sent many of these upstream.

- [13:58] A CMake cross toolchain file is about 10 lines (debhelper writes it for you). Bazel's equivalent was about 1,000 lines, though reusable. debian/rules picks the toolchain from the host architecture; one file covers armhf and arm64.

- [15:16] Lessons: they started from the Debian salsa version (2.3.x), had to reach 2.5 for Coral, then had to bump again for CVEs. Even minor TensorFlow releases change a lot, so every bump is real work. Projects that pin TensorFlow through git submodules need patching too.

- [17:26] Still not in official Debian: some Debian policy rules are broken, TensorFlow Lite builds in sbuild but full TensorFlow does not, Bazel in Debian is outdated, maintenance after the product is unclear, and a debhelper add-on for Bazel would shrink the huge rules files. Code is public, MIT or the upstream licence.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep local AI on engines Debian itself packages (llama.cpp from Debian source, rebuilt for trixie) and avoid Bazel-built stacks like full TensorFlow | Take | Local AI, own apt repo | The talk shows each TensorFlow bump is heavy work; our plan already takes the Debian-source rebuild route (our note) |
| Build our own .debs with networking blocked (sbuild's default, or dead proxy variables as a cheap tripwire) | Take | Package CI, own apt repo | A hidden download breaks reproducibility and the SBOM; a failing build is the alarm (our note) |
| Ship any accelerator kernel driver as two packages: DKMS and a pre-built module for our kernel | Adapt | Hardware support, read-only root | Our read-only root has no compiler at runtime; a pre-built, Secure-Boot-signed module fits our own-keys model (our note) |
| Treat vendor-built .debs (Google Coral, NVIDIA) as untrusted inputs: rebuild or mark them in the SBOM and licence register | Adapt | SBOM, licence tracking | The talk's point: pre-built vendor packages hide what is inside |
| Cross-build arm64 packages on x86 CI instead of emulating | Watch | CI, arm64 images (Pi 5, Jetson) | Matters once our own arm64 package builds grow; check with the dpkg cross tooling first (our note) |
| Coral Edge TPU support as an optional kit | Watch | Kits, local AI | Cheap offload chip; but the talk relies on TensorFlow Lite and an old driver, so check current upstream state first |

## Debian packages, tools and commands named
- tensorflow — machine-learning framework — talk says an old version is in Debian (salsa 2.3.x), without TensorFlow Lite
- tensorflow lite — small runtime for devices — talk says not built by the Debian package
- libedgetpu — Google Coral runtime library — talk says Google ships its own .debs, not built the Debian way
- edgetpu compiler — converts models for the Coral chip — binary-only, not in Debian
- bazel — Google's build tool — talk says Debian's version is quite outdated
- dkms — rebuilds kernel modules per kernel — used, part of Debian
- dpkg-buildpackage, pbuilder, sbuild — standard Debian build tools — named as the tools they want to use ("dbuilder" in the transcript is UNCERTAIN)
- debhelper — Debian packaging helper — talk says it writes CMake cross toolchain files; suggests a Bazel add-on
- cmake — build system — mentioned for comparison
- python3 packages with native parts — talk says many lacked cross-build friendly dependency markings (the exact dependency form they fixed was misheard, UNCERTAIN)

## Open questions and things to verify
- The talk is from 2022. Check whether Debian's tensorflow, bazel and any Coral (libedgetpu, gasket driver) packages have since moved; none of this is assumed in Debian 13.

- Which Debian policy rules their packaging still breaks is not said.

- The variable name for system libraries sounded like "tf system libs" (TF_SYSTEM_LIBS) and the flag like "override repository"; both are from my knowledge of TensorFlow, UNCERTAIN in the transcript.

- The Python dependency issue at [12:58] is garbled ("Python 3.0"); probably about how packages with native parts declare their Python dependency, UNCERTAIN.

- Links to the Siemens repositories were shown on a slide but are not in the transcript.

- (our note) Whether a pre-built Coral PCIe module would need to be signed with our Secure Boot keys, and how that fits RAUC A/B kernel updates.

## One line from the talk
"Even minor version changes in TensorFlow change things all over the place."
