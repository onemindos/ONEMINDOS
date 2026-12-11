<!-- SPDX-License-Identifier: Apache-2.0 -->
# Getting (more) Debian into our civil infrastructure

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=MF-lslQPOXI |
| Event and speaker | Mini-conference in Hamburg, 2018 (from the archive link in the header); speaker Jan Kiszka of Siemens, spelled "Kiska" in the transcript (UNCERTAIN), speaking for the Civil Infrastructure Platform (CIP) |
| Length | 35 min |
| Area | sys |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — shows how industry builds long-lived Debian device images; confirms our design choices, few new actions |

## The answer first
Industry makers of trains, power gear and factory boxes face our problem: devices live 10 to 50 years, need regular security updates, and need proof of what is inside. They chose Debian as the base and build device images from ready-made Debian binary packages, which is what we do. It backs our approach and gives us a few ideas on licences and long support.

## What the talk says
- [02:00] Linux runs much of our civil infrastructure (trains, power plants, factories, medical scanners, buildings). The speaker's firm already ships Debian on some switches and train gear.
- [02:55] Devices live 25 to 50 years, product development takes 3 to 5 years, and safety approval must be redone if the system changes. After five years of development a Debian release would already be out of maintenance.
- [05:46] Customers and regulators now demand regular updates, so the old "build it, lock it up, never touch it" way is over. Every product team keeping its own kernel and base system does not scale.
- [07:14] The Civil Infrastructure Platform is a small Linux Foundation group of industrial firms. It works on four things: a kernel with about 10 years of support, real-time support, kernel test labs, and a long-lived base user space ("CIP core").
- [11:00] They picked Debian for maturity, stability, security handling and clean licence records. They help Debian long-term support (LTS) and aim at a 10-year life for a small set of roughly 30 to 300 packages.
- [15:15] Two ways to build device images: rebuild everything from Debian sources (the Meta-Debian project, Yocto-like, driven by Toshiba), or take about 95 to 99 percent ready-made Debian binaries and patch only a few packages (the ISAR project, UNCERTAIN: the transcript says "ESA"; this is the path the speaker's firm follows). Images are pre-built and flashed, not installed by hand.
- [17:33] Debian gives roughly three years of support plus two of LTS, and native builds avoid long-term cross-build trouble. Needs: native builds, reproducible builds (to prove only the intended change differs), licence scanning results that Debian can share in SPDX form, and better tests.
- [22:53] Security standards push industry toward consistent update strategies and proof that the shipped image is the original one, plus questions on secure boot and a protected running system.
- [24:04] The year-2038 time limit worries them for devices that may run 20 years; one of their units sponsors work on it (project name garbled in the transcript, UNCERTAIN).
- [26:47] Q&A: old deployed devices are not replaced, only new ones move to Debian; GPLv3 locking worries exist; a questioner notes EU rules do not allow voiding a warranty just because the user changed software, and suggests debos for making images.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep "nearly all stock Debian binaries, patch a few" as our image rule | Take | Image build, pinned snapshot packages | Same path industry chose; keeps security fixes flowing |
| Plan a support horizon and year-2038 check for old x86 and arm boards | Watch | Hardware, kernel | The speaker raises 2038 for long-lived devices; applying it to our boards is our note |
| Share our SBOM and licence data in SPDX form and compare with Debian's own copyright data | Adapt | SBOM, licence tracking (DFSG, AGPL) | Speaker wants shared licence facts so scans are not repeated |
| Look at ISAR and debos as image tools | Watch | Image build | Our mmdebstrap-style build already covers this; compare only if it gets hard (our note) |

## Debian packages, tools and commands named
- Debian LTS, security staging repository
- ISAR (image builder from Debian binaries; UNCERTAIN, heard as "ESA"), Meta-Debian (Yocto-like from sources)
- debos (image tool, named by a questioner), OBS (Open Build Service)
- FOSSology (licence scanner; transcript says "for soli", UNCERTAIN), SPDX
- LAVA (test lab), CIP kernel, PREEMPT_RT, OpenSSL

## One line from the talk
"It has an outstanding maturity and focus on stability." (speaker, on why Debian was chosen)
