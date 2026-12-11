<!-- SPDX-License-Identifier: Apache-2.0 -->
# An early review of the /usr-move

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=DZdGshG7f3A |
| Event and speaker | MiniDebConf Berlin 2024 (from the archive link); speaker introduced as Helmut; he says the work was paid for by Freexian (heard as "Freakzian") |
| Length | 38 |
| Area | sys |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — lowered from 4: trixie already ships the result, so for us this is background plus one cheap build guard; it does explain why our read-only, replaceable /usr image design is sound |

## The answer first
Debian spent years making /bin, /sbin and /lib simple links into /usr, then moving every file so it really lives under /usr. The talk is the progress report on that "/usr-move", planned to finish with trixie.
For OneMind this is the foundation of a read-only OS: when all software lives in /usr, /usr can be a sealed, swappable image and /etc and /var hold the local state.
Most useful action: make our own .debs, kits and image scripts use only /usr paths (never /lib or /bin), and add a build check that fails if any file lands in the old locations.

## What the talk says
- [00:23] It is now called the "/usr-move", not "/usr-merge": the plan became moving all files into /usr.

- [00:49] History: /usr was split off long ago because a disk was too small; before initrd (the small start-up file system loaded with the kernel) the root disk had to be able to mount /usr. Both reasons are gone.

- [01:42] Reasons to merge are disputed: consistency and compatibility with other distributions (scripts hard-coding /usr/bin/bash break if Debian differs), and read-only OS images where /usr is a replaceable unit, called "hermetic /usr". The same people want an empty /etc with only local drop-in overrides.

- [03:06] Most distributions, and finally Debian, made /bin and friends symbolic links into /usr. That creates "aliasing": two names for one file, which confuses dpkg (Debian's package installer).

- [04:11] The first aliasing bug: moving a file from / to /usr while also moving it to a different package could make dpkg lose the file during upgrade. This led to the technical committee and a "file move moratorium" (a ban on such moves).

- [05:10] A developer survey run by Freexian listed fixing the merge as a top wish, so Freexian paid him to work on it. He wrote DEP 17, first proposing dpkg changes; the mailing list preferred "just move all the files to /usr", which removes aliasing once done. DEP 17 now lists about 18 to 20 problem categories.

- [07:35] Plan: move anyway, mitigate problems as found, use a scanner over all packages from all releases (data kept in an SQL database) to find issues before users do, and do the hard cases first.

- [08:51] debootstrap had to change: it now unpacks first, then creates the merge links, so that the links can later be shipped in base-files without file conflicts. This keeps it in line with mmdebstrap, cdebootstrap and multistrap.

- [11:12] Tooling fixed: dh_installsystemd, dh_installudev and the systemd and udev pkg-config files all point into /usr now. debhelper gained a "move to usr" sequence add-on (heard as dh_movetousr; exact name UNCERTAIN), a late step that moves files for you and knows when moving is safe for backports.

- [13:21] Patches sent by him and many volunteers: diversions (dpkg's way of renaming another package's file), file loss cases, the Debian installer (which broke and was then made merged), about 130 binary-only rebuilds via the release team.

- [15:04] (the list of five is named at [32:03]) The hard part is the bootstrap set: essential packages must still work on an unmerged tree, because mmdebstrap by default merged late. Moving the dynamic loader or the shell too early would break every program. The last five (bash, dash, glibc, util-linux, base-files) must migrate together in one transition.

- [18:17] Surprises: a diversion fix broke molly-guard for three months (the same fix then went to cryptsetup and isc-dhcp-client); "Conflicts" does not stop two packages being unpacked at once, so files can still be lost; diversions also exist in image builders and piuparts; the 64-bit time_t transition renamed many of the same packages, costing about a month.

- [17:00] If the last five bootstrap packages do not reach testing in the same step, trixie would not be installable with debootstrap, which would break every image build that starts from a bootstrap tool.

- [22:32] Undeclared file conflicts were common and hid problems from his scanner, so he filed bugs for all of them.

- [23:22] Reception: the heated debate calmed down; people liked the data-driven approach; maintainers cooperated; volunteers joined; feedback that updates were too detailed and also too few.

- [26:45] Status (figures as heard, partly unclear): around 500 packages, mostly fixable by adding the dh_movetousr sequence or uploading existing patches (about 130 waiting in the bug tracker). The protective diversions must be removed in forky, and the removal scripts themselves in the release after.

- [29:43] Why not change dpkg: a package cannot rely on a new dpkg being the one that unpacks it, so dpkg fixes would have delayed everything by a release. Q&A: a dpkg aliasing patch is in progress without consensus; merging /bin and /sbin has no consensus either; he notes systemd marks unmerged systems as tainted.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Ship all files of our own .debs and kits under /usr; install units to /usr/lib/systemd/system | Take (we already do this for units) | Our .debs, kits, rootfs layers | The repo's assembly scripts already use /usr/lib/systemd/system; keep it the rule everywhere |
| Add an image build check that fails if any package or kit puts files in /bin, /sbin or /lib, or in both / and /usr | Take | Image build, SBOM step | (our note) Cheap guard; aliased files are exactly what loses files on upgrade |
| Treat /usr as the sealed, replaceable part and keep local config in /etc drop-ins | Adapt | Read-only root, RAUC A/B slots | The talk names "hermetic /usr" and empty-/etc ideas, which match our A/B image design |
| Use mmdebstrap's normal trixie path and do not create merge links ourselves | Take | Image build | debootstrap was changed to unpack first and merge after, in line with the other bootstrap tools; base-files is meant to own the links eventually |
| If our build diverts or wraps files (for example to skip service starts or fsync), use /usr paths | Take | Image build scripts | Image builders and piuparts broke from diversions on old paths |
| Do not use dh_movetousr in our own packages; just install to /usr | Take | Our .debs | The talk says skip it if you do not care about backports; we only target trixie |
| Watch /bin and /sbin merging and any dpkg aliasing support | Watch | Rootfs, future Debian 14 move | No consensus yet; could mean another file move later |

## Debian packages, tools and commands named
- dpkg — Debian's low-level package installer — in Debian.

- debootstrap, mmdebstrap, cdebootstrap, multistrap — tools that build a base Debian system — in Debian.

- base-files — will own the /bin, /sbin, /lib links, the talk says.

- debhelper: dh_installsystemd, dh_installudev, dh_movetousr — packaging helpers — in Debian.

- usrmerge — the package whose script merges an existing system (mentioned as the "user merge package" postinst).

- bash, dash, glibc (libc6), util-linux — the final five with base-files.

- molly-guard, cryptsetup, isc-dhcp-client — packages with tricky diversions.

- piuparts — Debian's install/upgrade/removal tester; it diverts sync calls.

- debian-installer and udebs — installer packages, made merged.

- britney — the testing migration tool (heard as "Brittany").

- DEP 17 — the design document for the move.

## Open questions and things to verify
- The talk is from 2024, before trixie's release; (our note) check that the five-package bootstrap transition did land and that trixie released fully moved.

- (our note) Check whether our build still pulls the usrmerge package or usr-is-merged, and whether any kit or third-party .deb still ships files in /lib.

- (our note) Forky will remove the protective diversions; plan to test our upgrade path from trixie to forky with that in mind.

- "tainted flag for unmerged bin" refers to systemd behaviour; exact flag name not stated. UNCERTAIN.

- Freexian's name and the speaker's surname are not clearly captured. UNCERTAIN.

## One line from the talk
"Conflicts do not prevent concurrent unpack."
