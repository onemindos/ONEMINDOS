<!-- SPDX-License-Identifier: Apache-2.0 -->
# Trusting your computer and system

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=BKm-7-AZFko |
| Event and speaker | Speaker introduces himself as Jonas, a Debian Developer, who says he works for Purism. The archive file name in the transcript header points to Mini-DebConf Toulouse 2017 and Jonas Smedegaard. |
| Length | 43 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a buying-advice talk for ordinary users; useful as a mindset check, but no technical method we can build on |

## The answer first
This is a plain-language talk about choosing hardware and software you can trust, not a technical security talk. Its points: "secure" means nothing without saying "against what"; run only Debian packages; prefer hardware that runs the mainline Linux kernel; avoid Nvidia and Broadcom chips; be wary of the hidden remote-management engine in Intel and AMD chips.
For OneMind it mostly confirms our "Debian native first" rule and our habit of writing a threat model. The single most useful thing: publish a short, honest hardware support list that says, per board, whether it runs a mainline kernel with free drivers or needs vendor kernels and blobs.

## What the talk says
- [00:37] He wants to "kill" the word "secure". To a user it is empty. Something secure only does what it was built for, in one context. A bridge can be secure and still fail under a load it was not built for.
- [03:08] So you must always ask: secure against what? He dislikes "know your enemy" talk and frames it as staying safe from harm and keeping privacy.
- [04:32] He rejects "nothing to hide": if you own a computer at all, you have data worth protecting.
- [05:05] What users actually need is trust, and a second opinion is how people build it.
- [06:09] His software advice: run Debian, and only Debian. Do not mix in Ubuntu packages or random browser plugins; nobody in Debian has checked them for Debian.
- [07:21] For phones that cannot run Debian: LineageOS, because it gets regular fixes. Replicant is freer but has few people and slow updates.
- [09:50] Audience question about Purism's planned Debian-based phone. He says he was hired by Purism about six months earlier, working on making a Debian-derived system that also meets FSF freedom rules. The phone was then more than a year away.
- [12:10] Desktop hardware: buy anything, but avoid Nvidia graphics and Broadcom Wi-Fi/network chips, because they work badly with free software. Small open hardware boards (Olimex A20-OLinuXino-Lime2, heard as "only mix line 2", UNCERTAIN) are another option.
- [14:30] Intel and AMD chips since around 2012 carry a built-in remote-control engine (the Intel Management Engine). Probably off by default and probably not exploitable, but a risk. Older laptops with it disabled (Libreboot T400) or Purism Librem laptops avoid it, he says.
- [18:29] Phones: he only counts systems on the mainline Linux kernel (the one Linus Torvalds maintains). Android phones run old vendor kernels with hand-picked backported fixes; someone else decides which fixes you get. He also believes the phone he calls "dollar phone/Yola" (probably Jolla, UNCERTAIN) is in the same boat, but says he is not sure.
- [21:06] Nothing is perfect: even the Lime2 board has a chip with licensing issues. He draws his line at mainline kernel plus plain Debian.
- [26:32] Buyers shape the market. Stop buying shiny features like built-in fingerprint readers [27:26]: experts leave them out of their security advice, and he says they can be fooled with tape.
- [28:37] Do not trust him either: get second and third opinions. If a vendor does not say "mainline Linux", or when the kernel was last updated, assume that was on purpose.
- [31:04] Why he trusts Debian: the web of trust ties developers together, everyone signs what they do and has their name on it, and the whole process is public and checkable by anyone.
- [35:28] Q&A: why stick with Intel/AMD? Purism wants powerful laptops; ARM boards are weaker. VIA x86 chips exist but are slow.
- [38:35] An Olimex do-it-yourself laptop (UNCERTAIN, heard as "terrace one") had launched a month earlier; he spent a week trying to show it running pure Debian and failed, so he calls it not ready for ordinary people.
- [39:25] RISC-V boards exist but cost a lot, and at the time Debian had no supported RISC-V port, only an old experimental one, so it was not yet "trustworthy" by his test.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Only ship packages from Debian or our own signed .debs; never pull Ubuntu or random third-party debs into the image | Take (our "Debian native first" rule already says this) | Image build, Market kits | His main software advice; also keeps our SBOM and CVE scan meaningful. |
| Publish a hardware support table: mainline kernel or vendor kernel, free drivers or blobs, per board (x86, Pi 5, Jetson) | Adapt | Hardware docs, installer | Gives owners the honest "against what" picture he asks for. Jetson needs Nvidia's vendor stack, which is exactly what he warns about (our note). |
| Prefer Wi-Fi and GPU parts with in-kernel free drivers on reference boxes; avoid Broadcom Wi-Fi where we can choose | Adapt | Hardware recommendations, non-free firmware policy | Fewer blobs, fewer surprises on updates. |
| Note Intel ME / AMD PSP in our threat model and say what we do and do not protect against | Adapt | Security docs, Secure Boot and TPM design | Our TPM and Secure Boot trust the CPU vendor's firmware; say so plainly (our note). |
| State every security claim as "protects X against Y" in user-facing text | Take | Docs, UI copy | His central point: "secure" without context misleads. |
| Fingerprint readers for login | Not for us | greetd login, passkeys | He calls them weak; we already plan passkeys and YubiKeys (our note). |
| Track Debian's RISC-V port | Watch | Hardware roadmap | Not supported when the talk was given; status has changed since (our note, verify). |

## Debian packages, tools and commands named
- Debian — the distribution he recommends running exclusively.
- LineageOS — Android-based phone system with regular fixes — not a Debian package.
- Replicant — fully free Android-based phone system — not a Debian package.
- Libreboot (Libreboot T400) — free firmware on refurbished ThinkPads — talk does not say.
- Purism Librem laptops and Librem 5 phone — hardware from his employer.
- PureOS (implied, not named; UNCERTAIN) — the Debian-derived system he says he works on.
- Olimex Lime2 and an Olimex DIY laptop (probably TERES-I, heard as "terrace one", UNCERTAIN) — open hardware ARM devices running plain Debian.
- Intel Management Engine — built-in remote management engine in Intel chips.
- Web of trust — Debian's network of signed developer keys.
- RISC-V — open CPU design; no supported Debian port at the time, he says.
- Hurd — mentioned in passing in Q&A.

## Open questions and things to verify
- The talk is from 2017 (the archive path and the "2019" phone date suggest this). Debian now has an official riscv64 port (our note, verify the release it landed in).
- Purism and Libreboot claims about disabling the Intel ME are the speaker's, and he discloses he is paid by Purism.
- "Dollar phone / Yola" is most likely Jolla. UNCERTAIN.
- He does not cover Secure Boot, disk encryption, update signing or reproducible builds, the parts of trust that matter most to OneMind.
- For OneMind: how do we explain to owners that Jetson boards rely on Nvidia's own kernel and drivers? Needs a decision in the hardware docs.

## One line from the talk
"secure depends on what security against what"
