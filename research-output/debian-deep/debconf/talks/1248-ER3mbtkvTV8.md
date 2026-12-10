<!-- SPDX-License-Identifier: Apache-2.0 -->
# This APT has Super Cow Powers

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ER3mbtkvTV8 |
| Event and speaker | DebConf15 (from the archive link in the transcript header). David Kalnischkies of the Debian APT team (surname spelling UNCERTAIN; the speech-to-text garbles it). |
| Length | 42 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — about a quarter is jokes and history, but the security part explains settings our image build already relies on and one rule we should enforce |

## The answer first

APT is Debian's tool that downloads and installs packages. This talk introduces the security changes of the APT 1.1 line: downloads no longer run as root, every file is checked against a signed list, unsigned package sources get loud warnings, and each source can be tied to its own signing key.
OneMind already ties its package sources to named keys. The most useful thing to take is the hard rule behind the talk: no unsigned package source, ever, including our own kit and offline-pack repositories, and a CI check that rejects the "trust this anyway" switch.

## What the talk says

- [00:34] Opening jokes and a tour of the hidden "easter eggs" in APT. No technical content here. [04:26] History: the 1997 design note described a friendlier replacement for the older package selection tool. The project had a different working name before it became APT.
- [05:56] Version 1.0 came 16 years after the first release. With it came the short `apt` command, so people no longer need to type `apt-get`. [07:14] Bug count: about 1,000 open reports before the conference, cut by more than 300 during it, some by real fixes. The speaker asks for help sorting the rest.
- [11:23] A new experimental 1.1 release was uploaded the day of the talk. The centre of it is a rewritten download system ("Acquire").
- [12:56] Downloads now run as a special unprivileged user (`_apt`) instead of root. If a network attack hits the download code, it lands in an account with almost no rights.
- [13:31] Stricter checksums: a file is checked after download and again after unpacking, for every file, before use. Before, this was uneven. The speaker also lists, without detail, no going back in time and replay attacks. (our note) A replay attack serves old but validly signed lists to hide security updates.
- [14:49] Demo of pdiffs (small patch files that update the package lists instead of downloading them whole). The claim: they are now fast, so there is no reason to switch them off. [16:41] APT now shows which real mirror answered when a redirecting address is used. That helps when reporting a broken mirror.
- [17:42] Sources with no release file, or with an unsigned one, now give strong warnings, and the speaker says these will get stricter. Signing has existed for years and is the key link in the chain.
- [18:47] An audience member says signing is tiresome for local bootstrapping. Answer: a source can be marked as trusted by the owner in the sources list, and APT then stops warning about it.
- [20:44] Other programs built on APT (the file-search tool is the example) had to download their own extra index files and did so without checking them. Now they can ask APT to fetch extra files, and APT does it with the same security checks.
- [22:28] Pinning (rules that say which version or source wins) was fixed so two versions of the same package can have different priorities.
- [23:22] A new multi-line format for describing a package source, alongside the old one-line form. It makes per-source options readable: for example turning off the "list is too old" check for one snapshot archive only, instead of globally.
- [24:48] A source can be bound to one key or keyring file: only that key may sign it. The key file does not need to sit in APT's global trusted-keys folder, so it cannot vouch for other sources.
- [26:04] No more guessing which files a repository has: translation files and the rest are listed, with checksums, in the signed release file. If the signed file is unchanged, APT fetches nothing else, which also spares the servers.
- [28:29] `apt install` accepts a local .deb file and pulls in its dependencies in one step. The speaker adds that it is then up to you to make sure that file was obtained securely. `build-dep` can read the build needs from a source folder. [36:40] Questions: APT will not look around the folder for other local .deb files, but several can be given at once. Installing by a raw dependency expression did not exist yet.
- [39:15] How the speaker joined: one small patch as a student, a welcoming maintainer, then a summer project adding multi-architecture support. He invites others to do the same.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Bind every package source to its own key file (Signed-By) | Take — we already do this | Image build, APT configuration step | The repo sets Signed-By for its sources. Keep the rule for every source we add: one source, one key, never the global trusted folder. |
| Add a CI lint that fails on `trusted=yes`, on allow-unauthenticated or allow-insecure options, and on any source without Signed-By | Take | CI hygiene checks, image build | The talk's point: one unsigned source breaks the whole chain. The escape hatch exists and is tempting in a build script. |
| Sign our own kit and offline-pack repositories with a release file, and install from them as signed local sources | Take | Kits, offline packs, Market | Gives kits the same checked path as Debian packages, offline. Better than loose .deb files. |
| Keep the "list too old" check disabled only per source, only for the pinned snapshot archive | Adapt — we already handle Valid-Until in the build | Pinned snapshot build | Pinned old snapshots always look expired. The talk says do this per source, never globally. (our note) Our source files set it per source, but the base bootstrap step in `os/rootfs/sources/mkbase.sh` passes it as a global APT option; check whether that can be scoped too. |
| Write our sources in the multi-line (deb822) format | Take | APT configuration in the image and build container | Readable, one option per line, and the form current Debian prefers (our note). |
| Use `apt install ./file.deb` in lab and recovery procedures instead of dpkg plus a fix-up step | Adapt | Lab ring, developer loop | One step, dependencies resolved, fewer half-installed states. APT does not check where a local file came from, so verify its signature or hash first. Not for the read-only production root. |
| Let APT fetch extra signed index files for a Market or kit catalogue | Watch | Market, kit catalogue | The mechanism could carry our catalogue metadata with APT's checks for free. Needs a design look first. |
| pdiffs and mirror display | Not for us | — | Boxes update by A/B image, not by refreshing package lists. |

## Debian packages, tools and commands named

- apt — the package manager and the newer short command — in Debian; version 1.1 was in experimental at the time
- apt-get — the older command (install, update, download, build-dep, install -f to repair)
- dpkg — the low-level installer APT drives — in Debian
- dselect — the older selection tool APT was meant to replace — the talk says still in the archive
- aptitude — another front end to APT — in Debian
- apt-file — searches which package contains a file; example of a front end that downloaded unchecked files
- python-apt — Python bindings; said to need an update for the new local-file feature
- gdebi — graphical installer for single .deb files; may become unnecessary (heard as "GDB", UNCERTAIN)
- pdiffs (rred method) — patch-style updates of package lists
- sources.list options: trusted, signed-by, per-source valid-until check — named or shown
- InRelease / Release files — the signed list of repository contents
- snapshot.debian.org — archive of old package states, given as the reason for per-source options
- `_apt` — the unprivileged download user

## Open questions and things to verify

- (our note) All of this has long since landed in stable Debian. Debian 13 APT is far newer and stricter than what is shown; check current defaults rather than these.
- Does our build container keep APT's unprivileged download user active, or does something force downloads back to root? Worth one look.
- The talk does not explain how keys should be delivered and rotated; that is ours to define for kit repositories and the key ceremony.
- The documentation file for fetching extra files is named only by its topic ("acquire additional files"); find the current location before relying on it.
- UNCERTAIN: the speaker's surname spelling; the old project working name (heard as "deity"); exact bug numbers; the exact version string of the release.

## One line from the talk

"If you have unsigned repositories everything is broken from a security point."
