<!-- SPDX-License-Identifier: Apache-2.0 -->
# What's new in Apertis, a Debian derivative tailored for industrial embedded devices

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=7swB_Frgw-Q |
| Event and speaker | Event not stated in the talk. Speaker: a Debian developer of about ten years who works at Collabora as a software engineer and maintains Apertis; the name is heard as "Dylan" (UNCERTAIN). |
| Length | 25 min |
| Area | build |
| Transcript source | YouTube auto-captions (errors in names and terms are possible). This transcript has many gaps and broken sentences; several details below are marked UNCERTAIN. |
| Worth for OneMind | 4 — a mature Debian derivative for devices shows three things we need: licence reports built into every image, a dashboard of our difference from Debian, and tests on real hardware for every change. |

## The answer first

Apertis is a Debian-based system for industrial devices, made by Collabora. It is close to OneMind in shape: a trimmed package set, images built by pipelines, and yearly releases on Debian stable. The most useful thing for us is their licence pipeline: each package records which source files and licences went into each binary, and the image build adds these up into one report. That is the same job as our SBOM and licence tracking, done with Debian's own copyright files. Also note their warning that OSTree updates fit badly with a locked-down boot, and that they are now looking at A/B partitions, which we already use.

## What the talk says

- [00:58] The speaker maintains Apertis at Collabora and contributes to Debian. The project's policy is to send changes back to Debian whenever they help others. His Debian work includes PipeWire and WirePlumber (the audio and video plumbing of a modern desktop) and machine-learning packages such as ONNX Runtime and TensorFlow Lite.
- [02:33] Why another derivative: car and health industries have safety and legal rules. Some of them refuse software under the GPL version 3 licence family because of its anti-lock-down terms. New laws, including a European one, require a list of licences and copyrights shipped with the device, which also helps track security issues. Debian's habit of releasing only when the release is ready (which he says he likes) does not suit industrial planning.
- [04:02] Apertis is based on Debian stable plus a Linux LTS kernel (a kernel version supported for years). There is one release a year: 2024 was on bookworm with Linux 6.6, 2025 on bookworm with Linux 6.12, and the next is on trixie with the next LTS kernel. Each release gets point updates (he lists .1 up to .7).
- [05:23] It is a subset of Debian: about 5,000 to 6,000 source packages. Unneeded packages and features are switched off.
- [05:51] Since 2022 the GPL-3 components have been replaced with other tools. Examples heard: the basic command tools replaced by the Rust version, and the GnuPG signing tool replaced by another one (UNCERTAIN which). They added missing features to the replacements.
- [06:30] Apertis is also a development platform: hosted services built from open software that a customer can also run as their own copy. Much is automated so developers do not spend time on build steps.
- [07:20] Workflow: sources live in GitLab with separate branches for upstream, Debian packaging and Apertis packaging so they are easy to compare. Binary packages are built in OBS (Open Build Service, a package build farm). Repositories are managed with a tool heard as aptly (UNCERTAIN). Images are built from debos recipes (debos: a tool that builds a disk image from a text recipe). LAVA tests packages and images on real hardware.
- [08:42] Image types: "fixed function" (no screen), "HMI" (with graphics and media), and an SDK image for developers that runs in VirtualBox. Products named as examples: a recent Atari game console and a hand tool that scans walls before drilling.
- [10:31] New packaging work that also went into Debian: a machine-learning framework that is first shipped in trixie (name unclear, UNCERTAIN), and OP-TEE (a small secure operating system that runs beside Linux in a protected area of the chip) as an OS/firmware package (built for QEMU and one Texas Instruments platform so far) and a test package. The matching client package was already in Debian and is not their work.
- [11:48] A dashboard tracks all packages and now shows the size of the difference between the Apertis package and the Debian package (files changed, lines added). This tells them what to upstream.
- [12:29] New boards: a Texas Instruments board that works with the generic Apertis images (much of the work is being sent to Debian, but plain Debian still lacks some firmware for it), an NXP board that needs special images, and a third board whose name was not heard.
- [13:40] Licence reports in steps: a tool scans all sources and fills the Debian copyright file; at build time a helper called dh_setup_copyright writes, for each binary, which sources and licences went into it; at image time another tool adds these up; a further tool makes a human-readable report (name UNCERTAIN).
- [15:14] Testing with LAVA on a device farm at Collabora. For a merge request, a job builds an image or reuses the last daily one, flashes real hardware and installs the changed package there. Every night new images are built and tested to catch regressions.
- [16:40] Plans: finish the move to trixie, perhaps change the compositor and shell, perhaps support NetworkManager beside ConnMan, perhaps move the SDK from Xfce to GNOME, newer reference boards, a nicer test results website, and more automation of release and rebase. His TensorFlow Lite package is ready but cannot enter Debian yet because a dependency has a licence problem he is trying to clear up.
- [19:07] They use OSTree for updates today. It works well when storage is tight but, as heard, not well with a verified or secure boot (UNCERTAIN), so they are considering A/B partitioning.
- [23:17] Q&A: the hardest part of dropping GPL-3 tools was missing features, which they added to the Rust command tools.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build the licence report from Debian copyright data per binary, then add it up per image | Adapt | SBOM per image, licence tracking (DFSG, AGPL flags) | Debian packages already carry machine-readable copyright files. Using them is "Debian native first" and gives the per-device licence list that EU rules ask for. (our note) The repo has no such step today; compare with what our SBOM tool already reports. |
| Add a "delta from Debian" report for every package we change or add | Take | Our own .deb packages, release checklist | Shows at a glance what we carry and what should go upstream. Keeps the trixie-to-next rebase small. |
| Keep A/B updates; do not move to OSTree | Take (we already do this) | RAUC A/B updates, Secure Boot, dm-verity | A team with years of OSTree use is now looking at A/B; the reason heard is a poor fit with a verified or secure boot (UNCERTAIN, broken captions). This supports our RAUC decision. |
| Yearly release on Debian stable with numbered point updates | Adapt | Release plan | A clear, simple rhythm for a small team. (our note) Fits our "one major release" plan. |
| Test each change by installing the new package on a freshly flashed real device | Watch | Hardware lab, future board tests | We test in QEMU only today. This is the target once boards are in the lab. |
| Keep separate branches or folders for upstream, Debian packaging and our packaging | Adapt | Our .deb packaging layout | Makes comparison with Debian mechanical. |
| Replace GPL-3 tools with other tools | Not for us | Base system | That rule comes from car makers who lock devices. Our owner holds the keys, so GPL-3 is fine for us. (our note) |
| OP-TEE secure OS on ARM boards | Watch | arm64 boards, key storage | Could hold secrets on boards without a TPM. Only matters when ARM boards become a product. (our note) |

## Debian packages, tools and commands named

- debos — builds disk images from a recipe file — the talk does not say whether it is in Debian.
- OBS (Open Build Service) — package build farm — status not stated.
- aptly — package repository manager (heard unclearly, UNCERTAIN) — status not stated.
- LAVA — runs tests on real boards — status not stated.
- GitLab CI — pipelines for sources and images — status not stated.
- OSTree — whole-system tree updates — status not stated.
- dh_setup_copyright — Apertis build helper that records sources and licences per binary — presented as an Apertis tool, not stated as in Debian.
- OP-TEE packages (OS, test suite, client) — secure-world OS for ARM — the talk says these are available in Debian.
- ONNX Runtime, TensorFlow Lite — machine-learning runtimes — the speaker works on them in Debian; TensorFlow Lite was not yet accepted because a dependency has a licence problem.
- PipeWire, WirePlumber — audio and video routing — the speaker maintains them in Debian.
- Rust coreutils — Rust rewrite of the basic commands — used in Apertis; Debian status not stated.
- ConnMan, NetworkManager — network managers — status not stated.
- Xfce, GNOME — desktops considered for the SDK image — status not stated.
- VirtualBox — runs the SDK image — status not stated.

## Open questions and things to verify

- The transcript is broken in many places. Speaker name, the third board, the source-scanning tool, the report tool and the ML framework first shipped in trixie were not heard clearly (all UNCERTAIN).
- Which tool replaced GnuPG is UNCERTAIN; the captions suggest a Rust OpenPGP tool.
- The compositor and shell names were garbled (UNCERTAIN).
- The support length per release: a questioner says two years; the answer was lost in the captions.
- The reason OSTree clashes with a locked boot was not explained in what could be heard. (our note) The usual reason is that OSTree keeps a writable store of files, which is hard to cover with one signed, read-only disk image.
- (our note) Check whether dh_setup_copyright or an equal tool exists in Debian 13 before planning around it; if not, Debian's own copyright files can still be read directly.
- The year of the talk is not stated; it was given while the move to trixie was in bug-fixing.

## One line from the talk

"released when it's ready"
