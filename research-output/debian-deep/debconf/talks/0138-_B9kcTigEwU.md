<!-- SPDX-License-Identifier: Apache-2.0 -->
# 2038 update

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=_B9kcTigEwU |
| Event and speaker | Speaker introduced as "Wookie" (name may be misheard by the speech-to-text). The archive link in the transcript header points to MiniDebConf Cambridge 2023. |
| Length | 50 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — useful background on why 32-bit Debian packages got renamed; little to build |

## The answer first
The talk explains the "year 2038 problem" and how Debian planned to fix it for 32-bit machines. For OneMind it is mostly background. Our boxes are 64-bit (x86, Pi 5, Jetson), so the big change mostly does not hit us. It does teach us what to watch in third-party and old software.

## What the talk says
- [00:30] Unix time is a count of seconds held in a signed 32-bit number. It runs out in January 2038. Most real computing is 64-bit now, but cheap, "install and forget" 32-bit devices remain.
- [06:49] Trouble can hit programs that do not care about the date. Even asking about a file can fail with an overflow error if the file's timestamp does not fit.
- [08:40] The C library (glibc) now offers both the old and the new 64-bit time interfaces. Software chooses when to switch. The 64-bit time change is tied to the "large file" (64-bit file size) change.
- [13:00] Debian chose to change inside the existing 32-bit architecture. It rejected making a brand-new architecture name, because users would have to reinstall.
- [14:50] The i386 port stays as it is, so old 32-bit games and Wine keep working. All other 32-bit ports switch.
- [15:20] About 6,500 of 36,000 source packages mention time_t. Roughly 500 libraries really change their interface, and 5,000 to 6,000 packages depend on them. Rust, Go and Haskell packages are mostly unaffected.
- [18:40] Mechanism: rename the affected library packages (add a "t64" suffix) but keep the shared-library file names and the development package names. On 64-bit machines the renamed package also provides the old name, so nothing breaks there; the conflicts only bite on the 32-bit ports (47:55). Whether to go through the experimental suite or straight to unstable was still undecided at [24:30]; a room member asked for experimental first (26:58).
- [23:33] A second Debian change in flight, the "usr-merge" clean-up (files moving between packages), interacts badly with the renames: libraries can vanish during a bookworm-to-trixie upgrade, and there is no order of the two changes that avoids it.
- [29:00] Debate in the room: renaming with conflicts could force removal of core packages such as Perl during upgrade. Others warned that Debian-only library version numbers cause pain for a decade. A hybrid (remove some packages, bump the version number on a few critical ones such as Perl) was suggested at [43:45]. Stricter C compiler errors for implicit function declarations are a separate change that the speaker says is tied to the same work (35:22).
- [32:44] Side effect of changing the size of the time type: old binaries a user compiled earlier (for example in /usr/local) can crash after the upgrade because they now disagree with the libraries.

## What OneMind should do with it
| Action | Verdict | Part of our OS | Why |
|---|---|---|---|
| (our note) Expect "t64" library names in Debian 13 package lists, including on 64-bit; keep our boxes 64-bit only | Watch | Image build, hardware support | Pi 5, Jetson and x86 are 64-bit, so we avoid the real 2038 risk; the renamed packages still show up in our pinned lists |
| Check our own .deb packages and third-party kits for 32-bit time fields in file or database formats | Adapt | Own .deb packages, kits, offline packs | The talk shows format problems hide in saved data (the news server INN was the example), not only in code |
| (our note) Rebuild any kit binaries that were built outside Debian 13 | Adapt | Kits, offline packs | The talk warns that old locally built binaries can crash after the library change |
| (our note) Build old 32-bit hardware (armhf) images only if a customer asks | Not for us | Hardware matrix | Extra transition risk and little demand |

## Debian packages, tools and commands named
- glibc, musl, perl, libperl
- dpkg (told to set the two "magic" build variables; the exact tool, likely dpkg-buildflags, is UNCERTAIN), debhelper
- ABI Compliance Checker
- NMU and binNMU (non-maintainer upload, rebuild-only upload)
- patchelf (suggested for changing library names)
- "fake time" (UNCERTAIN: likely libfaketime; said not to fake time correctly across the change)
- Other packages named: tar and coreutils (already switched), zlib (offers both interfaces), APR (breaks), PHP (old time interface), INN (old file format), dbus (set to 64-bit time), libcurl (example of a soname mistake), NFS version 3

## One line from the talk
"The more you look, the less you find."
