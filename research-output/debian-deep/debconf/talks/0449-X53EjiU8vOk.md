<!-- SPDX-License-Identifier: Apache-2.0 -->
# What's new in APT this decade?

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=X53EjiU8vOk |
| Event and speaker | Speaker: Julian, introduced as the APT maintainer in Debian who works for Canonical. The event is not spoken; the archive link in the transcript header names DebConf22 (2022). |
| Length | 44 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good background on how APT trusts a repository and why; most actions are things we already do, plus two useful lessons on keys and slow rollouts |

## The answer first

APT is the tool that downloads and installs Debian packages. This talk walks backwards through the changes of the APT 2.x years: safer upgrades, slow ("phased") rollouts, fewer old kernels, retry on network errors, and above all how a repository's signing key should be handled.

The single most useful thing for OneMind: each package source should name its own key (`Signed-By`), and the key can even live inside the source file, so removing the source removes the trust. We already do the first part for Debian's own archive. Use the same pattern for our own package and kit repository. Second lesson: the bootloader is the one update that cannot be undone by A/B switching, so roll it out slowly.

## What the talk says

- [00:35] A recent Ubuntu incident: installing one small development package (heard unclearly; he later says libudev-dev) made APT propose removing much of the system, including systemd. Cause: APT's solver (the part that works out what to add and remove) is simple and removes a package whose exact-version dependency breaks. His fix: upgrade such packages instead. The same matters for boot parts such as shim and GRUB.
- [02:46] "Lockstep upgrades": when you upgrade one package, APT also upgrades the other installed packages built from the same source. People used to upgrade only `apt` and miss the security fix in its library. Still in development at the time; a setting to opt out is promised in the questions.
- [04:32] Phased updates (an Ubuntu feature): an update carries a percentage from 0 to 100, and each machine decides from its machine ID whether it is in the group yet. Ubuntu links this to its automatic crash tracker, which can set the percentage back to zero when a new version crashes.
- [05:33] Phasing had bugs. It was built on pinning (priority rules), which overrode a user's own block on a package. It also clashed when an image already contained the phased version. He rewrote it so that not-yet-due updates show as "kept back". Image builds always take phased updates.
- [09:47] He hopes Debian adopts phasing, mainly for bootloaders: a bootloader has no A/B switch, so a broken one leaves machines unable to start. In the questions he admits there is no automatic failure report for a machine that no longer boots; that feedback is manual.
- [10:43] Old kernels: APT now decides at run time which kernels to protect: the running one and the newest one (or the second newest when those are the same). So there are always two, one as a fallback. A full upgrade now also removes older kernels by itself, because full boot partitions were making upgrades fail.
- [14:17] Patterns: since APT 2 you can select packages with expressions such as "installed", "upgradable" or "from this source package", combine them with and/or, and act on the result. The manual page is `apt-patterns(7)`. He recommends this over searching through text output in shell scripts.
- [17:15] Network resilience: since 2.3.2 a failed download is retried three times by default; since 2.3.7 there is a growing wait between tries.
- [18:32] The `NO_COLOR` environment variable switches off colour, useful on a serial console.
- [19:14] After a well-known case where a user wiped his desktop while installing something, the solver no longer proposes removing essential or protected packages. To remove one you must give a special flag and also name the package explicitly as a removal.
- [20:56] Keys: `apt-key` and the single global trusted keyring are deprecated. APT only uses the small verifier `gpgv`. Treat key files as fixed objects you drop into a directory, not as keys you edit.
- [22:21] The newer source file format (deb822, files ending in `.sources`) is to become the default. Its `Signed-By` field says which key may sign that one repository. The plan is to recommend it, then make it mandatory some years later. Debian's unstable container images already ship this way.
- [26:15] Since 2.3.10 the key itself can be embedded in the `.sources` file, so a third-party repository is one file. Remove the file and the key is no longer trusted. His warning: any enabled repository can still run install scripts as root, so this narrows the risk but does not end it.
- [28:34] His criticism of OpenPGP signing for repositories: APT must cut the signed text out of the release file itself and read status text from the verifier, which has caused security bugs. A Rust OpenPGP library exists but Rust is not on every Debian port; he does not want two implementations.
- [31:42] His proposal, "apt-sign": a simple signature format in the style of OpenBSD's signify and minisign. It adds subkeys that travel with the signature and a generation counter, so that an offline main key can replace a stolen online key at once. A separate key channel would still be needed. Prototype in Python and C++; rough plan to spread the change over most of the decade.
- [39:20] Questions: hardware-token support (he names YubiKeys) is not written yet and blocks any rollout. A Sequoia developer warns strongly against inventing a new cryptographic protocol and asks whether a cryptographer has reviewed it; the speaker has no answer yet. Several addresses for one source are separated by spaces; he is unsure whether APT falls back from one to the next.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use deb822 `.sources` files with `Signed-By` for every source | Take (we already do this) | Image build (`os/rootfs/sources`) | Our build writes a `.sources` file pointing at the Debian archive keyring. The talk says this becomes the required form. |
| Give our own package and kit repository its own key, named in `Signed-By`; never add our key to a global keyring | Take | Our .deb repository, signed kits | A key trusted only for our repository cannot be used to forge Debian's packages, and the reverse. |
| For add-on repositories installed later, deliver one `.sources` file with the key embedded | Adapt | Kits, Market add-ons that bring packages | Removing the kit then removes the trust in one step. On the read-only root a keyring file in the image is equally fine. (our note) |
| Do not build on "apt-sign"; stay with OpenPGP for package repositories and TUF for updates | Not for us | Update signing, key ceremony | It was a prototype with an unanswered crypto review. The offline-root-plus-replaceable-online-key idea is what TUF already gives our update metadata. (our note) |
| Roll bootloader and Secure Boot chain updates through the lab ring first and slowly | Take | Update rings, GRUB, shim | The speaker's point: A/B switching cannot save a broken bootloader, and a dead box cannot report itself. |
| Keep download retries on in build and CI | Take (we already do this) | Image build | Our APT settings already raise the retry count; snapshot servers do fail briefly. |
| Use package patterns in build checks instead of searching text output | Adapt | Build scripts, image audit | Stable selection by rule, fewer brittle shell lines. |
| Percentage-based phased rollout | Watch | Update server, fleet | Our plan already notes rings now and percentages later, when many boxes exist. |

## Debian packages, tools and commands named

- apt — the package tool; versions 1.9, 2.0, 2.1.16, 2.1.18, 2.2, 2.3.2, 2.3.7 and 2.3.10 are named for specific features.
- apt-utils, the APT libraries — examples for lockstep upgrades.
- `apt list`, `apt-cache show`, `apt install`, dist-upgrade (heard as "disk upgrade"), autoremove — APT commands.
- `apt-patterns(7)` — manual page for package patterns.
- apt-key, `trusted.gpg`, `trusted.gpg.d` — old key handling; deprecated.
- gpg, gpgv — GnuPG and its small verify-only tool; APT depends only on gpgv.
- debian-archive-keyring — the key file Debian's own source entry points to.
- `debian.sources`, `sources.list.d`, the `Signed-By` field — the deb822 source format.
- `NO_COLOR` — environment variable to disable colour.
- The allow-remove-essential flag — exact spelling not clear in the transcript. UNCERTAIN.
- systemd, libsystemd0, libudev1, libudev-dev, shim, GRUB (heard as "crop"), snapd — packages used as examples.
- signify, minisign — simple signing tools from OpenBSD and a related project; the model for apt-sign.
- apt-sign — the speaker's proposed signing scheme; a prototype, not in Debian per the talk.
- Sequoia — Rust OpenPGP implementation (a questioner works on it); a C++ OpenPGP implementation used by Thunderbird is mentioned without a name.
- OpenSSL — crypto library used by the prototype.
- Ed25519 — the signature algorithm the proposal uses.
- YubiKey — hardware token named in the questions.

## Open questions and things to verify

- Did lockstep upgrades and phased updates reach Debian 13's APT, and are they on by default? The talk only describes plans. Verify on a trixie system. (our note)
- (our note) A later talk by the same speaker in this collection says APT 3 in trixie verifies signatures with Sequoia and that `apt-key` is gone. apt-sign did not replace OpenPGP there. Treat apt-sign as history unless proven otherwise.
- Phasing uses the machine ID. Our boxes are built from one image; check that each box gets its own machine ID at first boot, or any future percentage rollout would treat them all alike. (our note)
- Kernel auto-removal does not apply to our read-only A/B image, where each slot carries one kernel. It would matter only on a lab machine installed the classic way. (our note)
- Whether APT tries a second address when the first fails was left unanswered by the speaker.
- The first package name in the incident story is garbled in the transcript. UNCERTAIN.

## One line from the talk

"You should be thinking about those key files as immutable objects."
