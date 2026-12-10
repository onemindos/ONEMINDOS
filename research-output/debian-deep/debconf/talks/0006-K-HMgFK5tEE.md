<!-- SPDX-License-Identifier: Apache-2.0 -->
# Bits from APT

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=K-HMgFK5tEE |
| Event and speaker | Event not stated in the talk. Speaker: Julian, introduced as the maintainer of APT. He refers to a talk he gave the year before in Korea and to work done over the 2024 to 2025 Christmas break. |
| Length | 40 minutes |
| Area | pkg |
| Transcript source | YouTube auto-captions (errors in names and terms are possible) |
| Worth for OneMind | 4 — APT 3 is the package tool inside Debian 13; several changes here touch our image build, our own package repository and our scripts |

## The answer first

APT is the tool that downloads and installs Debian packages. Debian 13 ships APT 3, and this talk is a live tour of what changed: a clearer screen, a new dependency solver, new security plumbing, and some removed features.

The single most useful thing for OneMind: three old habits are gone or changed in Debian 13. The `apt-key` command no longer exists, signatures are now checked by Sequoia (a Rust OpenPGP tool) instead of GnuPG, and downloads use OpenSSL. Any repository we publish for our own .deb packages and kits must be tested against that exact chain. Second most useful: a repository can now be limited to a named list of packages, which is a cheap safety rail for any outside repository we add.

## What the talk says

- [00:45] The old upgrade screen was a wall of text. A contributed change lists packages in aligned columns, like the `ls` command.
- [02:05] He then added blank lines, shorter section titles and a fixed order: good news first (upgrades), things to look at next (held back), dangerous things last (removals, in capitals).
- [03:46] Colour, copied from Fedora's DNF tool: green for installs and upgrades, red for removals, yellow for downgrades. He says this is the core of the APT 3 interface that is in trixie (Debian 13).
- [05:19] Long output from commands such as `apt list` and `apt show` now opens in a pager (a scroll-and-search viewer), as git does. It only happens on a real terminal, so the old "unstable interface" warning is avoided there.
- [06:25] A new comment option (shown on screen; the name `--comment` is not spoken, UNCERTAIN) stores a note with an install or removal in APT's history log, so you later know why you did it. There is no command to list the history yet.
- [07:41] New `Include` and `Exclude` settings on a package source: only the named packages from that repository are visible (or all but the named ones). His example is taking only Firefox from Mozilla's repository. Changing the setting does not refresh the cache by itself yet.
- [09:26] A new `-U` flag runs the package-list update first, then the install or upgrade, in one command. It can be made the default in configuration. Aimed at containers.
- [10:43] If the update step produced a warning, the confirmation question changes and its default answer flips to No.
- [11:11] A proof of concept, not finished: a much quieter mode that shows one progress bar and one summary line and hides dpkg's output unless something fails. The full output still goes to APT's terminal log. He expects strong opinions both ways and is still working out how it should behave in scripts, where people want the full log.
- [15:16] The new dependency solver (the part that works out which packages must be added or removed). In Ubuntu 25.04 (heard as "254"; UNCERTAIN) APT ran the old and new solver side by side and filed an automatic report whenever the new one looked worse. He collected 322 such cases; about 200 still differ. Several of the differences he shows are actually improvements, and each one has to be checked by hand against the original request.
- [21:27] What the new solver does better: it spots installed packages that no longer exist in any repository and prefers their current replacement. This fixes leftovers from the 64-bit time change, where libraries were renamed with a `t64` suffix. He says some `t64` packages may get stuck on the upgrade to trixie and suggests trying `--solver 3.0` (he mixed up the release names while saying this; UNCERTAIN).
- [23:44] A risk: the new solver treats "manually installed" and "automatically installed" packages differently. It avoids removing manual ones, and it may replace an obsolete automatic one. Wrong markings give odd results. `apt-mark minimize-manual` can create such wrong markings.
- [25:24] A caveat for scripts: by default the new solver will not remove a manually installed package, so some upgrades may not happen. There is an option to allow such removals, and he says the `apt-get` default mode has it set, but he calls it not entirely safe: when no solution keeps all manual packages, it may remove more of them than needed. Exact option name UNCERTAIN.
- [27:23] Coming at solver level 3.1, not ready yet: `apt autoremove` removes more, keeping only the strongest provider of a need (for example one compiler version instead of every old one). A new `apt why` command reports the solver's actual reason for a package.
- [30:36] Under the hood: APT replaced GnuTLS and libgcrypt with OpenSSL for secure downloads and checksums. This fixed real connection problems, including a certificate-chain problem with Let's Encrypt servers. One regression was reported the day before: client certificates on PKCS#11 hardware tokens no longer work.
- [32:49] Signature checking moved to Sequoia. The `apt-key` shell script is gone. The ftp, rsh and ssh download methods are gone; a new SFTP method is proposed for the next release (forky).
- [34:39] Questions: there is still no stable way to script the `apt` command; he wants versioned command-line behaviour, a `--machine` output mode (exists only for `apt show` on a branch), and a varlink service to talk to APT. An automatic clean-up option to pair with `-U` is likely. The pager can be turned off with an environment variable.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use `signed-by` keyrings only; never `apt-key` | Take (we already do this) | Image build (`os/rootfs/sources`) | Our build already passes a `signed-by` keyring to mmdebstrap and writes deb822 source files. `apt-key` does not exist in Debian 13. |
| Test our own package and kit repository against APT 3's real chain: Sequoia for signatures, OpenSSL for HTTPS | Take | Our .deb repository, signed kits, update-signing key procedure | Keys or algorithms that old GnuPG accepted may be refused by Sequoia's policy. Check before the YubiKey ceremony fixes the key type. (our note) |
| Add `Include:` to every non-Debian source we ever enable, listing only the packages we want | Take | Image build, non-free firmware and vendor repositories | A vendor repository can then never replace a Debian package behind our back. It is native APT, so it fits the Debian-native-first rule. |
| Keep `apt-get` (not `apt`) in every script and CI job | Take (we already do this) | Build scripts, CI | The speaker confirms `apt` still has no stable scripting interface. Our scripts use `apt-get`. |
| Do not plan on client certificates stored on a hardware token for APT downloads | Watch | Any future private repository access with YubiKeys | The move to OpenSSL broke PKCS#11 certificate URLs; fix not promised in the talk. |
| Do not fetch packages over ssh or ftp | Not for us (already HTTP/HTTPS) | Lab repositories, R530 | Those methods were removed in APT 3; SFTP may return in forky. |
| Use `--comment` when installing debug tools on lab boxes | Adapt | Hardware lab, live-bug loop | Leaves a written reason in the history log. Less useful on the read-only production root. (our note) |
| Watch solver 3.1, `apt why`, `--machine` output and the varlink service | Watch | Future CLI and gateway features that report package state | A stable machine interface would let our daemon ask APT questions without parsing text. |

## Debian packages, tools and commands named

- apt — the package tool; version 3 is in trixie per the talk.
- `apt list`, `apt show`, `apt autoremove`, `apt why`, `apt-mark minimize-manual` — APT commands; `apt why` is new.
- `--comment`, `-U`, `--solver 3.0`, `--machine` — options; `--machine` only on a development branch.
- `Include` / `Exclude` — per-source package filters; new.
- `APT_PAGER` and `PAGER` — environment variables that control the pager (exact spelling of the first UNCERTAIN).
- apt-key — removed.
- dpkg — the low-level installer APT drives; in Debian.
- aptitude (`aptitude why`) — older alternative front end; in Debian.
- OpenSSL, GnuTLS, libgcrypt — crypto libraries; APT now uses only OpenSSL.
- Sequoia (heard as "SEOA"), and a GnuPG-compatible Sequoia package heard as "GPGSQ" — OpenPGP tools in Rust; exact package names UNCERTAIN.
- libssh2 — library for the proposed SFTP method.
- EDSP — the file format for handing a problem to an external solver.
- apport and the Ubuntu error tracker — Ubuntu's crash-report tools, used to collect solver cases; Ubuntu, not Debian.
- DNF — Fedora's package tool, named as the model for colours.
- varlink — a simple message protocol used by systemd; planned interface.
- Example packages: xterm, hello, firefox, mozillavpn, libcanberra0 and libburn4 (names UNCERTAIN), lsb-invalid-mta, postfix, sddm, pipewire, pulseaudio, gcc, dpkg-dev.

## Open questions and things to verify

- Which solver is the default in Debian 13? The talk implies the classic one, with 3.0 available on request. Verify on a trixie system.
- Check our own build and upgrade tests for stuck `t64` packages only if we ever upgrade an installed system in place; our A/B image updates replace the whole root, so this mostly does not apply. (our note)
- Exact option names for the quiet mode and for allowing removal of manual packages were not clear in the captions. UNCERTAIN.
- Does Sequoia in trixie accept the signature algorithm our signing keys will use? Test, do not assume. (our note)
- Our snapshot sources use plain HTTP with signature checking; that is safe for integrity. Whether to move to HTTPS is a separate choice the talk does not address. (our note)
- The year is inferred from the speaker's own words about the 2024 to 2025 break.

## One line from the talk

"I guess this is going to be highly controversial."
