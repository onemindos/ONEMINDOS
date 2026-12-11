<!-- SPDX-License-Identifier: Apache-2.0 -->
# Civil Infrastructure Platform

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=OXQjot2lwtg |
| Event and speaker | MiniDebConf Regensburg 2021 (from the recording's archive path); speaker introduced only as "Wolfgang", presenting slides made by the CIP board chair and the CIP TSC chair |
| Length | 24 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a sales-style overview of a Linux Foundation project; confirms ideas we already follow, few new details |

## The answer first
The Civil Infrastructure Platform (CIP) is an industry group that keeps one Linux kernel and a small set of Debian packages alive for 10+ years, for trains, power plants and medical machines.
The talk is mostly "why companies should join". The useful bits for us: pick one kernel per product and keep it for its whole life, keep the core package set small, update the base system atomically with rollback, and send every fix upstream.
Nothing here changes what we build; it mostly confirms choices we already made.
The single most useful thing: treat our box like CIP treats an appliance. Fix the kernel line per release and only backport security fixes that touch what the box exposes.

## What the talk says
- [00:13] The speaker presents on behalf of CIP, a not-for-profit project of the Linux Foundation. The slides were made by the project's board chair and technical steering committee (TSC) chair.
- [01:03] Goal: an open source "base layer" of industrial-grade software for civil infrastructure, meaning systems like rail, energy, building automation and healthcare.
- [02:48] Many such systems are hidden IoT (internet-connected devices). Unlike phones, they must run for decades. A train may stay in service 50 years or more.
- [05:50] Key needs: reliability, functional safety (proof the system will not cause harm), real-time behaviour (answers within a guaranteed time), decades-long support, and security. Threats are real; the speaker cites the cyber attack that shut down a major US fuel pipeline.
- [07:12] Companies team up to share cost. No one buys a train for its operating system, so the base layer is a non-competitive area where cooperation only helps.
- [08:42] CIP is not a distribution and does not try to replace Debian. It focuses on two things: the CIP kernel and a small set of core user-space packages.
- [09:25] The CIP kernel builds on the Linux long-term stable kernels but aims for 10+ years of maintenance.
- [09:48] Packages: "tens" of core packages (zlib and SQLite are named as examples), plus some hundreds of supporting ones, far fewer than a full distribution.
- [11:41] Member companies supply money and people. CIP also funds outside projects; Debian and Reproducible Builds are named as close partners.
- [13:21] Strict upstream-first policy: changes go to the original project first, no private patch stacks or forks.
- [14:12] Security working group: reference boards, the CIP kernel, middleware and the paperwork needed for IEC 62443-4-x security certification (an industrial security standard).
- [15:40] Other work: kernel maintenance (CIP once funded Ben Hutchings for it), CVE monitoring for kernel and user space [17:09], regular automated tests on chips (transcribed "SOX", probably SoCs; UNCERTAIN) run at cloud providers [17:18], software updates, real-time Linux.
- [19:12] Q&A: no formal verification; they follow usual approaches up to security level 3. Formally verifying Linux is far out of scope.
- [20:15] Q&A on kernel changes in the field: an appliance keeps one kernel for its life. Security fixes are applied only where the device's attack surface needs them. A second person (introduced as Jan) explained that the base system is updated atomically with rollback, in a maintenance window, not by single package updates and not by live patching.
- [22:32] Q&A on why few companies join: mainly company policy and culture, not technical reasons.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Atomic base-system updates with rollback, not per-package updates | Take — we already do this (RAUC A/B with health-checked rollback) | Update system | CIP's update group recommends exactly this pattern; good outside confirmation of our design |
| Fix one kernel line per OneMind release and backport only security fixes | Adapt | Kernel, image build | Mirrors CIP's appliance model; keeps field boxes predictable. (our note) Debian 13's own kernel already follows a stable line, so start there |
| Look at the CIP SLTS kernel for long-life field boxes (arm64, real-time) | Watch | Kernel variants (rt, arm64 boards) | 10+ year support could suit village or field boxes that cannot upgrade often. (our note) Check board coverage before deciding |
| Keep a short, named "core package" list and give it extra care (CVE watch, tests) | Adapt | Image package set, Trivy gate | CIP shows a small core is easier to keep secure for years |
| Upstream-first rule for every patch we carry | Take | Our .deb packages and Debian patches | Avoids a private patch stack that grows with each release |
| Run our boot and update tests on real reference boards | Adapt | Testing (hardware lab, CI) | CIP says it runs regular automated tests on SoCs (the exact setup is unclear in the talk); we have none yet, which is a known gap (our note) |
| Monitor CVEs for both kernel and user space, not just apps | Take — partly done (Trivy gate) | Security, SBOM | CIP watches both layers; make sure our scan covers the kernel package too |
| Read the IEC 62443-4-x work if we ever sell to industry or government | Watch | Security documentation | Only matters for certified markets; not a near-term need |

## Debian packages, tools and commands named
- CIP kernel — Linux kernel with super long-term support from CIP — not a Debian package per the talk
- zlib — compression library — named as a core package; the talk does not say which Debian version
- sqlite (SQLite) — small embedded database — named as a core package
- Reproducible Builds — project making builds bit-for-bit repeatable — named as a CIP-funded partner
- Linux long-term stable (LTS) kernel — the kernel line CIP builds on — upstream kernel, not a Debian package
- Real-time Linux — kernel patches for guaranteed response times — named as a partner project; the talk does not say how Debian ships it
- Debian — CIP says it extends Debian rather than replacing it

## Open questions and things to verify
- The talk does not say which kernel versions CIP supports, nor which boards. (our note) Check the CIP website for the current SLTS list and whether arm64 boards like ours appear.
- The talk mentions "CIP core packages" built from Debian but gives no tool names for how images are built. UNCERTAIN whether it refers to their Debian-based build tools.
- Names may be misheard: the board chair is transcribed as "Urs Klein" (UNCERTAIN), the TSC chair as "Yoshi Kobayashi", the helper in Q&A as "Jan" (surname not stated).
- The standard numbers come out garbled in the transcript ("6244-4.2", "17065"); only IEC 62443-4-x is clear. UNCERTAIN for the rest.
- The talk says CIP funds Debian work, but not what exactly (for example Debian LTS). (our note) Worth checking, since Debian LTS lengthens the life of a Debian release we build on.
- "Security level 3" is mentioned without explanation. (our note) This is likely the IEC 62443 security level scale; UNCERTAIN.
- The talk gives no detail on how the rollback-capable update patterns work (which tools). (our note) Compare with our RAUC setup if CIP publishes them.
- The "70% effort saved" figure on a slide is, by the speaker's own joke, not backed by data. Do not quote it.
- Given in 2021: membership, funding and the state of the security certification have surely changed since.

- (our note) For us the real question is not "join CIP" but "can our arm64 and real-time variants reuse a CIP kernel". That needs a separate look.

## One line from the talk
"No one has ever sold a train because it has an operating system."
