<!-- SPDX-License-Identifier: Apache-2.0 -->
# Who's afraid of Spectre and Meltdown?

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=3Jcegc0ICwk |
| Event and speaker | DebConf19 (per the archive link in the transcript header); speaker introduced as "Alex Oliver" of the Free Software Foundation Latin America (name misheard, UNCERTAIN) |
| Length | 46 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a free-software philosophy talk; the CPU bug explanation is brief and the advice (skip microcode updates) goes against our security stance |

## The answer first
This is mostly an argument about software freedom, not an engineering talk. It explains Spectre and Meltdown in simple terms, then says that if you run only software you trust, the bugs matter less. OneMind should not follow the advice to skip CPU microcode updates, but the points about untrusted web code and shared cloud machines are useful background.

## What the talk says
- [01:43] Opens with "grandma's advice": do not let strangers' code run on your machine. [04:16] The speaker says people are now taught to run any JavaScript, Java, Flash or WebAssembly a website sends.
- [12:29] Spectre and Meltdown: a modern processor guesses ahead to stay fast. When the guess is wrong it throws the work away, but it leaves traces in its fast memory (cache). A program can read those traces and learn bytes it should not see, such as keys or card numbers.
- [16:48] The same trick can cross browser sandboxes, kernel boundaries and even virtual machine walls on one host.
- [18:11] The speaker's answer: if every program on your machine is free software that you or people you trust have audited (ideally with a reproducible build system), one program reading another is not a threat. Free software is a prerequisite for safety, not a guarantee [28:21].
- [23:52] Renting your own virtual machine is fine ethically. Shared hosts are the weak spot, because these CPU bugs broke the walls between tenants; the speaker prefers own hardware. Intel ME and AMD PSP (hidden management processors) are called back doors [24:17].
- [22:43] He wants the whole stack free and trusted: operating system, apps, libraries, drivers, firmware and ideally even microcode. A web service in place of software is worse, because you also give up control of your data [23:27].
- [31:39] NetSpectre, the variant that works over the network, is the one exception where more code fixes are needed.
- [33:55] Tools suggested for untrusted web scripts: LibreJS, NoScript, Greasemonkey, uMatrix. The speaker wants easier tools for blocking scripts.
- [37:11] Industry microcode patches slow machines by roughly 30%, the speaker says, so he suggests not installing them if you run only audited code. In Q&A [40:05] an attendee pushes back: the chip's built-in code is already unauditable, so refusing the update is inconsistent. The speaker answers that it is an ethics rule, not a technical one, and has no fully trusted CPU to name (hopeful about RISC-V).

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep installing CPU microcode updates and kernel mitigations; do not skip them for speed (our note, against the talk's advice) | Not for us | Image build, non-free firmware | Our boxes may run apps from a Market and local AI models; untrusted code is possible, so the mitigations stay on |
| Record per-box which Spectre-class mitigations are active (read from the kernel) in the health report | Adapt (our note: the kernel exposes this under /sys/devices/system/cpu/vulnerabilities) | Go daemon, box health | Gives the founder a plain "protected / not protected" line, which matters for old x86 PCs |
| Treat shared hosting as a risk when a hub runs on a rented machine; prefer own hardware for hubs | Watch | Hub role, Headscale | Matches the talk's point on tenant walls |
| Keep the browser in kiosk mode locked down (no arbitrary JavaScript from the web) (our note) | Adapt | Wayland desktop, kiosk mode | Web scripts are the attack path the talk describes [04:16] |

## Debian packages, tools and commands named
- Intel ME and AMD PSP (management processors)
- microcode updates (intel-microcode and amd64-microcode in Debian, our note)
- LibreJS, NoScript, Greasemonkey, uMatrix (browser add-ons)
- RISC-V (mentioned as a hopeful open CPU)

## One line from the talk
"Don't let Big Bad Wolf in."
