<!-- SPDX-License-Identifier: Apache-2.0 -->
# The past year in APT

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=th-S6flCsAg |
| Event and speaker | DebConf16 (from the archive link in the transcript header); speaker introduced as Julian, one of the APT maintainers (surname not stated in the talk) |
| Length | 37 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — APT is how we build the image from pinned snapshots; the sandboxed downloads, weak-hash rules, by-hash mirrors and pinning rules are useful background, though the versions named (1.1 to 1.3) are from 2016 |

## The answer first
This is a status report on APT, Debian's package installer, covering the 1.1 to 1.3 releases. For OneMind it explains why APT refuses old SHA1-signed repositories (a real trap when we pin old snapshots), how downloads are sandboxed, and how pinning now works. Treat the version numbers as history, since Debian 13 ships a much newer APT (our note).

## What the talk says
- [00:29] Downloads are done by small helper programs called "methods". Since APT 1.1 they run as an unprivileged user (_apt) that can write only to a "partial" folder. The main process then moves finished files into place.
- [01:52] Known gaps: the helper itself checks the file hashes, so a hijacked helper could lie. Ideas: verify in a separate no-rights process, hide other methods' files from each other, and restrict system calls with seccomp. The seccomp work was unreleased and unfinished.
- [05:33] SHA1 is treated as unsafe from APT 1.2.7. A missing SHA2 entry is an error; a weak signature is only a warning, because too many repositories would break. Some Google repositories broke and were fixed. Launchpad PPAs warn. The speaker hoped for a per-repository switch to allow old SHA1 repositories (for example an old Debian snapshot) in 1.3, and planned to make weak signatures on the release file an error from January 2017.
- [08:46] Speed: buffered reads and writes when applying index patches (pdiffs) cut an update from 41 seconds to 4. Patches run in parallel. Files can be recompressed with LZ4, making apt-file searches six to seven times faster. Zero-copy "string views" [12:08] cut data copying and help devices with slow memory, such as a Raspberry Pi [13:42].
- [14:04] The package cache file no longer waits on a slow disk sync; it carries an Adler checksum instead, so a damaged cache can be detected and rebuilt. The hash table was raised from 16,000 to 50,000 slots.
- [16:43] Pinning (the rules that choose which source a package comes from) was reworked in 1.1. Pins now attach to versions, so pinning one source to "never" no longer blocks the package altogether. Values above 1000 allow downgrades.
- [19:29] In 1.3 auto-remove keeps only the newest provider of a virtual package (this fixes old kernels never being removed). The timer that updates package lists can now be told to run on battery through a systemd condition.
- [22:48] Also: installing a local .deb with a path starting with "./", build-dependency installation from a source directory or .dsc file, and "by-hash" archive layout, which stores index files under their hash so a mirror can be updated atomically and hash-mismatch errors are prevented [24:05]. Future ideas: aptitude-style patterns [25:14] (which would also give pinning by source package [35:45]), an external install-order planner [25:36], deb-delta for poor connections [26:31], and a removable-media source (replacing the CD-ROM code) raised in Q&A [33:20].
- [28:36] Q&A: APT cannot check the authenticity of a .deb you downloaded by hand; there is no command for it yet [30:10]. A corrupted package index (for example after a power cut during update) has to be deleted by hand; the speaker floated an fsck-style check but nothing is planned [31:27].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Make sure every pinned snapshot we use is signed with SHA2 or better, and keep its by-hash index files; test the build with a current APT | Take | Image build (pinned snapshots, mmdebstrap) | Weak-hash repositories are refused or warned about, which would break a reproducible build; keeping by-hash files is our note |
| Keep our own signed repository for our .debs with modern keys; do not rely on the old per-repository weak-hash override | Adapt | Our own .deb packages, kits | Matches how APT checks repositories |
| Use pinning (and origin-based source rules) to keep non-free firmware and our own packages from replacing Debian ones by accident | Adapt | Hardware support, firmware | Pins now work per version, so "never install from this source" is safe |
| Removable-media source idea for offline installs | Watch | Offline packs, kits | The talk only proposes it; our signed offline packs already cover the use case (our note) |

## Debian packages, tools and commands named
- apt, apt-get (update, install ./file.deb, build-dep, auto-remove), apt-file, apt-cache (show)
- apt-listbugs (shows release-critical bugs before an install)
- dpkg, aptitude (pattern syntax), debdelta (named as "deb delta")
- the daily package-list update systemd service and timer (exact unit name not stated in the talk) and the systemd ConditionACPower setting
- by-hash index layout, pdiffs, LZ4 and gzip index compression, seccomp
- Release file signing with SHA1 versus SHA2, GPG keys (RSA versus DSA)
- dselect and the FTP archive method (named as unmaintained parts)

## One line from the talk
"Pinning did not really work that well in the past."
