<!-- SPDX-License-Identifier: Apache-2.0 -->
# DebConf study: the top lessons for OneMind OS (FINAL)

> **Where the detail is:** the 621 talk summaries, the 7 topic digests, the list of unavailable talks and the interim report are kept in the project's local research archive, not in this repository (founder decision, 2026-12-11). Talk numbers and digest names below refer to that archive.

**Date:** 2026-12-11 · **Status:** FINAL research report. Nothing here is built or decided. Every lesson is an option for the founder to pick.
**What was studied:** all 2,103 talks on the DebConf video channel were ranked. 624 were picked in five tiers: must-watch 97, strong 151, useful 81, background (priority) 241, background (other) 54. 621 of them are now transcribed and summarised. 552 came from archive recordings, and a second reader checked each of those summaries against its transcript. The other 69 had no matching archive recording, so on 2026-12-11 their audio was taken from YouTube and transcribed locally; each of the 69 summaries was also checked against its transcript by a second reader. 3 still have no summary because YouTube now demands a sign-in bot check (section 8).
**Sources:** the 621 summaries in `talks/`; 552 of them are grouped into seven digests (section 9), and the 69 added on 2026-12-11 are folded straight into this report. Also used: the interim report `00-MUST-WATCH-LESSONS.md` (must-watch tier only). Transcripts are machine-made, so names and numbers can be wrong; the summaries mark those UNCERTAIN, and this report keeps those marks. The talks run from 2005 to 2025, so old details may be out of date.
**Our side, checked for this report (2026-12-11, in this branch):** `docs/leap/NEXT-MAJOR-RELEASE.md`, `docs/DECISIONS.md`, `docs/leap/BUILDER-BRIEFING.md`, `AGENTS.md`, `SECURITY.md`, `os/versions.lock.yaml`, `os/rootfs/` (sources, `repro-check.sh`, layers), `os/update/` (`scan-rootfs.sh`, `pick-snapshot.py`, `debian-vex.py`, `tuf-repo.py`, `CHANNEL.md`, `KEYS.md`, `CEREMONY*.md`), `os/secureboot/README.md`, `os/assemble/sbrelease.py`, `os/gate/`, `test/qemu/` (CRITERIA files), `test/unit/`, `scripts/release/`, `.github/workflows/`. Every "we do this" or "we do not do this yet" names the file that was checked. Where a digest's claim was not re-checked, it says "not checked".
**Ties to:** D-007 (Debian 13 base), the Debian-native-first rule (`docs/leap/BUILDER-BRIEFING.md`, 2026-12-06), D-019 and D-043 (signed boot), D-010 and D-031 (key ceremony), tracks C (testing loop), D (Debian-native master plan) and G (customer pipeline) of `docs/leap/NEXT-MAJOR-RELEASE.md`. That file has tracks A to G; work outside them is named by the part of the OS.
**Already done, so not listed as to-do:** the YubiKey signing ceremony (2026-12-07, public record in `os/update/ceremony-records/2026-12-07/SHEET.md`) and the first signed release (0.1.20261207193752, per `docs/leap/NEXT-MAJOR-RELEASE.md`).

**2026-12-11 update: 69 more talks added (621 of 624); what changed:**
- Counts and the score spread now cover 621 talks. The 69 add 9 talks scored 4, 17 scored 3, 33 scored 2 and 10 scored 1 (none scored 5). Every top-30 lesson except 17, 18 and 26 gained talks; lesson 1 (Debian's package checks) is still the most repeated, now 68 talks.
- One new lesson, 31: a disk unlock that also needs the home network (Clevis and Tang, next to our TPM unlock). It rests on one talk scored 4 (0741) and two smaller ones.
- One lesson narrowed: lesson 21. A 2020 kernel talk (0711) says Debian's kernel turns lockdown on by itself under Secure Boot, so leaving `lockdown=` off may not keep unsigned drivers loadable, as `grub.cfg.in` intends. To verify on a Debian 13 Secure Boot box; added to the flags in section 5.
- Wording sharpened where new talks clearly add to a lesson: 3 (snapshot.debian.org is about 140 TB with one mirror besides the main site, so our own copy matters most, 0118); 5 (also diffoscope each release against the last before signing, 1028); 6 (also record how many of our pinned Debian packages Debian itself has rebuilt and matched); 13 (and send fixes back to Debian, 2061); 29 (a working one-board recipe, 0273).
- Checked and folded into existing lessons, not made new: apt transparency logs (lesson 7), Debian LTS CSAF/OpenVEX feeds (lesson 16; only plans in the talk, and we already make OpenVEX), tag2upload and signed-tag builds (lessons 8 and 23), our own copy of pinned packages (lesson 3), LAVA and openQA (lessons 29 and 30).
- The five things to do first and their order are unchanged. Talks 1987, 2004 and 2010 still have no summary.

**Words used below:**
- **deb822** = the newer multi-line format for apt source files (`.sources`).
- **Signed-By** = a line in an apt source that names the one key that source may be signed with.
- **`apt-key`** = the old tool that put every key in one shared pile; Debian 13 removed it.
- **Sequoia** = the program Debian 13's apt uses to check signatures.
- **DEP-5** = Debian's machine-readable copyright file format.
- **Trivy / syft** = a security-hole scanner / a tool that lists everything in an image.
- **SBOM** = the list of everything in an image.
- **VEX** = a file saying which known holes do or do not affect us.
- **no-dsa** = Debian decided a hole is too minor for an urgent fix.
- **LTS / ELTS** = Debian's long-term support (about five years in all, run by volunteers and sponsors) / the paid extension after that.
- **SBAT** = a generation number inside a boot file that lets firmware ban old boot files.
- **shim** = the small first boot file, signed by Microsoft, that most Linux systems use to start under Secure Boot.
- **db / KEK** = the firmware's lists of trusted keys for Secure Boot (db: keys that may sign boot files; KEK: keys that may change db).
- **dm-verity** = the kernel checks every disk block against a signed hash, so a changed disk is caught.
- **DKMS** = a system that rebuilds an extra kernel driver for each new kernel.
- **AppArmor** = Debian's per-program permission lists.
- **TUF** = the signed update-list system our boxes trust.
- **RAUC** = our A/B update tool.
- **labgrid / LAVA** = tools that drive real boards for automatic tests.
- **Clevis / Tang** = a tool that unlocks an encrypted disk at boot with no typing / a tiny local-network server it needs for that, which never sees the key.
- **point release** = Debian's scheduled bundle of stable fixes (13.1, 13.2).
- **transition / mid-transition** = an archive-wide rebuild after a library change / the weeks while that rebuild is half done.
- **bisect** = a binary search between a good and a bad date to find the change that broke something.
- **backports kernel** = a newer Debian kernel rebuilt for the current stable release.
- **preseed / partman** = pre-written answers for Debian's installer / the installer's disk tool.
- **ifupdown / dhclient / Netplan** = older or extra network setup tools; Debian 13 boxes can use NetworkManager or systemd-networkd directly.
- **train** = a batch of changes landed together with one CI run; the **landing standard** is the written rule for how trains land (`AGENTS.md`, "How work lands").

## 1. The answer first

**The interim verdict holds: our design is right, our proof is thin.** Across 621 talks no one argues that a product like ours should switch to Yocto, OSTree or rebuilding Debian; the two OSTree users (Wind River 0214, Apertis 0047) have a different shape, and Apertis is looking at A/B because OSTree fits verified boot badly. Speakers who ship Debian-based products confirm our shape: Debian's own packages from one pinned date, a read-only system, A/B updates (two copies of the system; a failed update falls back to the old one), owner-held keys.

**What the full study adds is packaging.** The lower tiers are full of Debian's everyday package craft, and it lands on one gap: we build our own `.deb` files (Debian package files) by hand and check them with one smoke test. Debian has free, proven tools for exactly this. The single most repeated lesson in the whole study (68 talks) is "run Debian's own package checks on every package you build".

Scores after reading, out of 5: 4 talks scored 5, 77 scored 4, 215 scored 3, 258 scored 2, 66 scored 1, and one could not be scored (wrong transcript).

**The five things to do first:**
1. **Run Debian's package checks on the one `.deb` we build today** (the `onemind` CLI): `lintian` in CI, failing on errors, then `piuparts`. Small, and it sets the habit before the daemon, gateway and kits become packages (lesson 1).
2. **Make the security scan see inside Go and Rust programs.** Today it reads Debian packages only (lesson 2).
3. **Stop depending on Debian's snapshot service being up.** A cache with retries in front of every build, a real snapshot ID as the pin, and our own copy of every package a release was built from (lesson 3).
4. **Explain build differences now, prove releases twice next.** Run `diffoscope` when the build-twice check fails and vary the second build (small); then a second machine rebuilds each release before it is signed (lessons 5 and 6).
5. **Start a public list of every signed release, beginning with 0.1.20261207193752, and write the plan for banning a bad signed boot file** before it is needed (lessons 7 and 8).

Checked again after the 69 talks added on 2026-12-11: unchanged. The new talks back items 1, 3, 4 and 5 most; the new lesson 31 and the lesson 21 check are lab work, not first moves.

## 2. The top 30 lessons, ranked, plus one added on 2026-12-11

Ranked by: how much it protects the foundation × how many independent talks say it × how cheap it is. "Talks" counts the distinct summaries behind the lesson after merging the seven digests and the interim report. Effort: small = days, medium = a week or two, large = more. Lesson 31 was added on 2026-12-11 and put last so the other numbers stay the same; on the same scale it would sit about level with lessons 25 and 26. Counts include the 69 talks added that day.

| # | Lesson in plain words | Track or part of our OS | Effort | Talks | Do we do part of it? |
|---|---|---|---|---|---|
| 1 | Run Debian's own package checks (lintian, piuparts, autopkgtest) on every `.deb` we build | D; our packages, kits, CI | small to medium | 68 | Part: `.github/workflows/cli-packages.yml` installs and runs the CLI `.deb`; no lintian, piuparts or autopkgtest in `.github/workflows/`, `os/`, `scripts/`, `test/` (searched) |
| 2 | Look inside Go, Rust and bundled code for security holes; rebuild when a bundled library is fixed | Security pipeline, SBOM | small | 21 | Part: `os/update/scan-rootfs.sh` makes an SBOM with syft but runs Trivy with `--pkg-types os` (Debian packages only); whether the SBOM lists Go modules: not checked |
| 3 | Do not let a build depend on snapshot.debian.org being up: cache, retries, a real snapshot ID, our own copy of each release's packages | D; image build, release archive | medium | 20 | Part: pinned date in `os/versions.lock.yaml`; apt retries 8 times (`os/rootfs/sources/configure-apt.sh`); `os/update/pick-snapshot.py` fetches each file once with no retry (`http_get`), though it falls back across up to 12 candidate snapshots when one is not fully served (`newest_servable`, `MAX_CANDIDATES`); no cache or package store found |
| 4 | Every package source signed and fenced: one key per source, a named package list for outside sources, no kit ships a key, CI fails on "trust anyway" switches | D; image build, kits | small | 13 | Part: deb822 `.sources` with `Signed-By` in `configure-apt.sh`; one-line `deb [signed-by=...]` entries in `mkbase.sh`, which also turns the expiry check off for the whole base step (line 23); no trust-switch check found |
| 5 | When two builds differ, show why (diffoscope); make the second build differ on purpose; diffoscope each release against the last before signing | D; image build CI | small | 17 | Part: `os/rootfs/repro-check.sh` builds twice, only the clock differs, prints a listing diff; no diffoscope found |
| 6 | A second, separate machine rebuilds each release before it is signed; publish both hashes and the rebuild record, and write the same record into the image; record how many of our pinned Debian packages Debian itself has reproduced | Release and signing; lab | medium | 21 | Part: `.github/workflows/reproducible.yml` builds twice on one runner (the R530 or a cloud runner, never both) |
| 7 | Keep a public, add-only list of everything we sign | Release and signing | small to start | 8 | No: no transparency log or release list in `os/`, `scripts/`, `.github/workflows/` (searched) |
| 8 | Plan the ban (revocation) of a bad signed boot file now; the signer only reads and signs | Secure Boot, installer, recovery media | medium | 10 | Part: `os/secureboot/README.md` says SBAT is written but "nothing enforces it" and revocation is "work item O, not built" |
| 9 | Build our own `.deb`s the Debian way: a `debian/` folder, the short `dh` recipe, a clean network-free build (sbuild) | D; CLI, daemon, gateway, kits | medium | 44 | No: the CLI `.deb` is assembled by hand in `scripts/release/cli-packages.py`; no `sbuild` found |
| 10 | Declare, do not script: no install scripts in our packages; sysusers.d, tmpfiles.d and systemd units instead; everything under `/usr` | D; our packages, image layers, kits | small | 15 | Mostly: the CLI `.deb` has only `control` and `md5sums` (`scripts/release/cli-packages.py`); sysusers.d and tmpfiles.d files in `os/rootfs/layers/onemind/usr/lib/`; no `/usr`-only guard test found in `test/unit/` |
| 11 | Gate on regressions, rerun before blaming, label tests honestly; hardware tests report "skipped" without the device | C; CI, trains, boot tests | small | 18 | Part: `AGENTS.md` 'How work lands' says a flaky failure reruns only the failed job, never the whole train; a written known-failures list: not found |
| 12 | Move the snapshot pin for routine updates on a rhythm (after a Debian point release, never mid-transition); security rebuilds (lesson 16) may move it at any time, and still rerun all tests; keep a bisect helper | D; snapshot pin, CI | small | 30 | Part: `os/update/pick-snapshot.py` reads trixie, trixie-updates and trixie-security together; no point-release rule or bisect script found |
| 13 | Keep our difference from Debian small and written down: a delta list, the `+onemind1` / `~onemind1` version rule, clean patch habits, and send fixes back to Debian | D; whole OS | small | 48 | Part: the Debian-native-first rule (use what Debian ships, build our own only when there is none) is written in `docs/leap/BUILDER-BRIEFING.md`; no delta list, no `+onemind`/`~onemind` version rule, no `dpkg/origins` file found in `os/` or `scripts/` |
| 14 | Prove the hardening with tests: one test per guide rule, a check that every network-facing program runs under AppArmor, the sandbox ratchet extended to kits | C; security | medium | 14 | Part: `test/unit/test_unit_security.py` ratchets every `os/**/*.service` score; `test/qemu/CRITERIA-FIRSTBOOT.md` F37 checks five profiles enforce; no unconfined-listener check, no rule-ID table |
| 15 | No baked secrets: prove two fresh boxes get different keys and IDs | C; first boot, CLI | small | 15 | Part: F15 in `test/qemu/CRITERIA-FIRSTBOOT.md` checks no baked password and no SSH host keys; `test/unit/test_machine_id.py` exists; a two-boxes-differ case: not found |
| 16 | Let Debian's security tracker drive rebuilds, and publish a support window tied to Debian 13's security and LTS dates. These rebuilds are the one exception to the point-release rhythm of lesson 12 | Security pipeline, release policy | small | 22 | Mostly: `os/update/debian-vex.py` treats no-dsa, ignored and postponed as open; no support window yet (`SECURITY.md`) |
| 17 | Do not trust the PC firmware's memory: test with wiped boot settings, keep the fallback boot file | C; boot, RAUC slot switch | medium | 7 | Part: SB1 to SB4 in `test/qemu/CRITERIA-SECUREBOOT.md` boot the fallback file `EFI/BOOT/BOOTX64.EFI`; `os/assemble/sbrelease.py` checks it; no wiped-settings case found |
| 18 | Test the upgrade from what owners really run: every shipped release to the new candidate | C; updates | small to medium | 14 | Part: `test/qemu/CRITERIA.md` T3 to T9 cover good and bad updates, rollback and power cuts mid-install (T8) and in the commit window (T9), using bundles from the same run; no start from a published release found |
| 19 | Make our own `.deb`s reproducible: fixed times, build twice, keep the build record | D; our packages | small | 17 | Part: `scripts/release/build-cli-packages.sh` sets `SOURCE_DATE_EPOCH`; a build-twice check for the `.deb` itself: not found |
| 20 | Licences in machine form: a DEP-5 copyright file in every package, licensecheck on our source, "no licence file means blocked" | D; licence gate, kits | small | 28 | Mostly: `os/update/licence-gate.py` reads DEP-5 files and sends others to review (`os/update/licence-policy.yaml`); `cli-packages.py` writes DEP-5; no licensecheck found |
| 21 | Prove kernel lockdown under Secure Boot and sign out-of-tree modules (NVIDIA, DKMS) at build time | C; boot, NVIDIA board | small to medium | 8 | No: nothing in `test/` or `os/` reads `/sys/kernel/security/lockdown` (searched); module signing: not found in `os/boards/x86_64-efi-nvidia/` (digest's search). `os/assemble/grub.cfg.in` (line 91) leaves `lockdown=` off on purpose so power users can load unsigned drivers; but talk 0711 (2020) says Debian's kernel turns lockdown on by itself under Secure Boot, which would refuse unsigned drivers whatever `grub.cfg.in` says. Narrowed 2026-12-11: verify on a Debian 13 Secure Boot box before relying on that choice (section 5). |
| 22 | Key hygiene after the ceremony: a lost-or-stolen runbook with a fast lane, a scheduled rehearsal, expiry warnings for every key | Release and signing, recovery kit | small | 14 | Part: `os/update/KEYS.md`, `CEREMONY-CHECKLIST.md`, `os/update/root-expiry.py` (in `security-nightly.yml`); no separate lost-or-stolen runbook found |
| 23 | Release discipline: build only from tags in CI, keep the test report beside the build, staging first, a person promotes | Release pipeline | small | 19 | Mostly: `.github/workflows/release.yml` uses `--verify-tag`; staged rollout in `os/update/CHANNEL.md` §5.1; signed-tag enforcement: not checked |
| 24 | When we host our own package and kit repository, run it by Debian's archive rules: one version is one file, staging suite, keys by fingerprint, promotion gates | D; kits, offline packs | large | 26 | No: no reprepro or aptly in `os/`, `scripts/`, `.github/workflows/` (searched) |
| 25 | Make a failed boot explain itself: save warnings, failed services, waiting jobs and boot timing from every test run and in the diagnostics bundle | C and G; diagnostics | small | 10 | Part: `test/qemu/cloudboot.py` collects failed services and waiting jobs (interim); `systemd-analyze` only in `test/qemu/recoveryconsole.py` (digest) |
| 26 | Finish dm-verity on the read-only root, with its hash in the signed boot file | Boot chain | medium to large | 4 | Not yet: `os/secureboot/README.md` says the root is mounted read-only "but not hash-verified" |
| 27 | Scan every program in the image for compiler hardening marks | Security pipeline | small | 6 | No: no hardening-check gate found (searched) |
| 28 | Kernel and board rules: Debian kernels only, a newer kernel only as a whole backports kernel, arm64 boards that boot like a PC, a fixed driver list per board | Boards, kernel | small | 28 | Part: the real-time board uses Debian's RT kernel (`test/qemu/CRITERIA-REALTIME.md`, digest); the Pi 5 takes the maker's kernel (`os/boards/rpi5/fetch-rpi.sh`, interim) |
| 29 | Test on real boards automatically (labgrid or LAVA). Sharpened 2026-12-11: start with one Pi 5 bench where LAVA boots the board and openQA checks the screen (0273); expect real upkeep, since Debian's CI team says one LAVA lab needs constant hands-on care (0495) | C (gate 4); hardware lab | large | 27 | No: real hardware is by hand (`docs/leap/NEXT-MAJOR-RELEASE.md`); no labgrid or LAVA found |
| 30 | Screen-level tests of the installer, setup and kiosk (openQA) | C ("judged on its own display") | medium | 7 | No: no openQA found; the batteries in `test/qemu/` read the serial console |
| 31 | Disk unlock that also needs the home network: test "TPM and Tang" (Clevis) on the data disk next to today's TPM unlock, keep the recovery key slot, back up each disk's LUKS header | Disk encryption, hub role, recovery kit | medium | 3 | Not re-checked in the repo for this update; summary 0741 says our data key is sealed to the TPM only (PCR 7), with the recovery key as fallback |

Just below the line (each 2 to 6 talks): rollout habits such as a health check that proves remote access still works before a slot is marked good (0112, 0751); a per-service table of config, data, cache and secrets that drives backup and reset (1937); never editing a Debian-owned config file, only drop-ins, debconf answers or pam-auth-update profiles (1099, 2061, 1763); naming APT's solver in the image build (0197); Python on Debian's rules (0509); self-checking backups with per-destination status (1272); TPM-sealed service secrets once a recovery copy exists (0051); fast throwaway test machines with debvm (0361).

## 3. The top 10, one by one

**1. Run Debian's own package checks on every `.deb` we build.** A `.deb` is a Debian package file. `lintian` reads a built package and lists mistakes, each with an explanation. `piuparts` installs, upgrades, removes and purges a package in a clean throwaway system and checks nothing is left broken. `autopkgtest` runs small tests against the *installed* package in a fresh machine. **Do:** lintian on the CLI `.deb` in CI, failing on errors, with a reasons file for every silenced warning; then a piuparts job on amd64 and arm64 (Debian's own piuparts service runs on amd64 only, per 1069); then one or two real autopkgtest checks per package. **Why:** 68 talks, the strongest signal in the study, and cheap. The CLI `.deb` is hand-made, so expect a first batch of findings (our reading; the 0820 summary marks this as our note). It also matters for kits, which get added and removed on a live box. The 69 talks added on 2026-12-11 bring 13 more, among them a Postgres team that runs autopkgtest at install time and reruns every package's tests monthly to catch breakage with no upload (0881), and lintian profiles for warnings we break on purpose (1621).
- Best talks: E: lintian: bits-from-the-lintian-maintainers; piuparts.d.o: testing that .deb packages behave.

**2. Look inside Go, Rust and bundled code.** Go and Rust programs carry a private copy of every library inside one file (static linking). A fix reaches the box only when the program is rebuilt, and a scan of the Debian package list cannot see inside. Much of our box is Go: k3s, NATS, Headscale, restic, our own daemon (0070). **Do:** scan those programs by their built-in library lists, put the lists in the SBOM (the list of everything in an image), and treat a fixed library as "rebuild and release". **Why:** 21 talks, a confirmed gap in `os/update/scan-rootfs.sh`, small. Debian's own Go team says the same: a fixed library does nothing until every program that bundles it is rebuilt (0693). In 2019 the Go team said Go had no security support in Debian; verify for Debian 13 (0798).
- Best talks: Static linking pitfalls, harms and challenges; Rust packaging in Debian.

**3. Do not let a build depend on snapshot.debian.org.** Every OneMind image is built from one date on snapshot.debian.org, Debian's dated copy of its archive. The mmdebstrap author shows it drops connections, stalls and returns broken files under load (0522); another talk says it is one machine in one place and once stopped taking snapshots for weeks (0205). **Do:** a cache (`apt-cacher-ng` or a small mirror of only our package set) in front of every build, retries with growing waits in `pick-snapshot.py`, our own stored copy of every package and index behind each release, and a pin that is a real snapshot ID. The interim report found the pin `20261111T000000Z` was not in the service's own list on 2026-12-10; the pin is unchanged in `os/versions.lock.yaml` today (the service list was not re-checked). **Strengthened 2026-12-11:** the reproducible-builds lead says snapshot.debian.org is about 140 TB with one mirror besides the main site, that missing snapshots were a main reason only about a third of Debian could be proven rebuildable, and that losing both copies would make old builds impossible to repeat (0118; also 0360, 0888). That backs the "our own copy of each release's packages" part most.
- Best talks: Making use of snapshot.debian.org for fun and profit; Leveraging Deterministic Updates to Improve the Customer Experience on Debian.

**4. Every package source signed and fenced.** One unsigned or over-trusted source breaks the whole chain of trust (1248). Debian 13's APT dropped `apt-key`, checks signatures with Sequoia, and can limit an outside source to a named list of packages (0006). **Do:** a CI check that fails on `trusted=yes` or `allow-insecure`; scope the expiry switch per source in `mkbase.sh`; a separate key for our future package and kit repository; refuse any kit that ships a keyring. Extrepo, Debian's signed catalogue of outside sources with one key each, is a model for our kit catalogue (0746). One more reason for one key per source: by default apt lets one repository's key vouch for another (0226).
- Best talks: Bits from APT; This APT has Super Cow Powers.

**5. When two builds differ, show why.** `diffoscope` opens two files or disk images layer by layer and shows exactly where they differ. Debian's test farm varies time zone, language setting, user and file order between its two builds, because that is what finds real leaks. **Do:** run diffoscope in `repro-check.sh` on a mismatch and keep its report; vary the second build. **Why:** 17 talks, small, and today a failure shows only a file list. **Sharpened 2026-12-11:** also run diffoscope on each new release against the last one before signing, and on a security fix against the old package, to confirm the expected change is the only change (1028); `reprotest` varies time, user and path for the second build (1050).
- Best talks: Stretching out for trustworthy reproducible builds - creating bit by bit identical binaries (Worth 5, the method behind our own check); Debian Reproducible Builds: a verifiable path from source to binary (Spanish-language talk).

**6. A second machine rebuilds each release before it is signed.** A reproducible build means anyone who rebuilds the same source gets the same file, bit for bit. Debian's "93% reproducible" figure meant "built twice on our own test system"; when the packages actually shipped were checked, it fell to about a third (0854). **Do:** a machine other than the one that built the release rebuilds it from its tag, must reach the same hash before signing, and both hashes plus the rebuild record (commit, snapshot ID, package list) are published. Word claims carefully until then: "image assembly is reproducible from pinned Debian packages" (0346). **Sharpened 2026-12-11:** a second talk measured the same gap (93% in Debian's test system, 31% for what the archive really shipped, 0888). Three talks add a cheap step: record how many of the Debian packages in our image Debian's own rebuilder (reproduce.debian.net) has rebuilt and matched, and put that share in the build record (0118, 0360, 0889); the record can also list the hash of each Debian index file the build used (0226).
- Best talks: Reproducing Bullseye in practice; Reproducible Builds: The First Eleven Years.

**7. Keep a public, add-only list of everything we sign.** A signature proves who signed a file, not that every box got the same file. With a stolen or forced key, one box could be sent a different, validly signed update and nobody else would see it (0858). **Do now:** a public list of every signed release (name, version, hash, which key), starting with 0.1.20261207193752. **Later:** a transparency log (a public record that can only grow; 0185 suggests Sigsum over Sigstore) that boxes check before installing. Two more talks back it (1029, 0226). A caution from the second: a log does not stop a rogue signature, it only makes it public, and a rogue entry looks normal unless we also say when we release. That favours starting with the public release list.
- Best talks: Software transparency: improving package manager security; Apt Transparency.

**8. Plan the ban of a bad signed boot file now.** Revocation means banning a signed boot file that turned out to be unsafe. After a ban, old installer and rescue sticks stop booting too (0122). SBAT is a generation number that bans old builds without filling the firmware's small ban list. **Do:** write and rehearse the revocation runbook, with "reissue the installer and recovery media" as a fixed step; decide how SBAT is enforced; confirm the signing step only reads and signs and never runs code from what it signs; send boot-chain changes through the lab first, because A/B switching cannot undo a broken boot loader (0449). tag2upload, Debian's robot that turns a signed git tag into an upload, keeps its signing key in a narrow step so a faulty build step cannot misuse it; the same split fits our signer (0276).
- Best talks: Don't Fear the Secure Boot; Report from the Debian EFI team about the support of Secure Boot on Debian.

**9. Build our own `.deb`s the Debian way.** That means a real `debian/` folder per package (control, changelog, copyright, rules), the three-line `dh` build recipe, and a build in a clean throwaway system with the network off (`sbuild` in "unshare" mode, which works with no setup in Debian 13, per 0079). A clean build proves the package needs nothing hidden. **Do:** start with the CLI, then the daemon and gateway as they become packages. The talks disagree on arm64: some cross-build from x86 (0108, 1263), others build release packages on real arm64 because cross builds skip tests (0029, 0419). The talks added on 2026-12-11 lean toward native: in an older talk about half of tried cross builds failed, some silently wrong (1211), and an arm64 image took about 40 minutes under emulation on x86 against 9 on real arm64 (0273); 1533 and 0882 agree.
- Best talks: Using sbuild in 2025 (extended version); not your grandpa's debhelper.

**10. Declare, do not script.** Maintainer scripts are small shell programs inside a `.deb` that run as root at install and removal. A study of about 30,000 of them found missing error stops, tests that quietly fail and output redirected in the wrong order (0961). **Do:** keep our packages and kits free of them; make users, folders and services with sysusers.d, tmpfiles.d and systemd units; add a build check that fails if anything lands outside `/usr` (0221); later, use path units so a new app is wired into monitoring and backup by itself (0680). A Debian example of declaring: login modules switch themselves on from a short profile file through pam-auth-update, with no hand-edited files in `/etc/pam.d` (1763).
- Best talks: Mining Debian Maintainer Scripts; Dpkg: The Interface.

## 4. By the founder's three priorities

### Packaging
1. Debian's package checks on every `.deb` (lesson 1): 0820, 1432, 1077.
2. Build the Debian way, in a clean network-free build (lesson 9): 0079, 0338, 1754.
3. Reproducible `.deb`s: Univention found git does not keep file times, so builds from git need fixed times (0478) (lesson 19).
4. A written delta from Debian and a version rule: `+onemind1` sorts after Debian's version, `~onemind1` before it; never reuse a version for different bytes (0043, 1262) (lesson 13). A panel of eight Debian derivatives, from HP to Ubuntu, agrees that every change away from Debian costs years of upkeep: change only what you must, write down why, send fixes back (2061).
5. Licences in machine form; the most common reason Debian's FTP team rejected new packages (2011) was a copyright file listing one licence when the source has several (1623) (lesson 20).
6. Keep each package's source in Git (DEP-14 branch names), build only from signed tags, and record the commit inside the package (0884, 0885, 0276) (lessons 9 and 23).

### Adding capabilities the Debian way
1. Every capability arrives as a real package, built and checked the Debian way (lessons 1, 9, 10).
2. Outside sources are fenced: named package lists, one key each, extrepo as the model for our kit catalogue (0006, 0746) (lesson 4).
3. Kernel and hardware: stay on Debian's kernels; for new hardware take the whole backports kernel and keep it moving, never single driver backports (0956); buy arm64 boards that boot like a PC (0451); a fixed early-boot driver list per board (0282); publish a support level per board (1190); arm64 only, never built for a CPU level above Debian's (0446) (lesson 28).
4. Drivers outside the kernel (NVIDIA, accelerators) ship as DKMS plus a pre-built module signed with our key at build time, so no key sits on the box (0859, 0470) (lesson 21). Local AI: use engines Debian packages and keep GPU driver stacks out of the base image, as kits (0032).
5. When kits need a home, our own package repository with a staging suite and Debian's archive rules (0426, 1220, 1731) (lesson 24). Two talks show it can start small: a signed tag builds the package with sbuild into a reprepro repository (0884), and the Postgres team adds a testing suite, promotion by copy and a nightly installability check (0881). Describing hub, worker and leaf roles as Debian metapackages is a tidy later step (1039).

### Security
1. Look inside Go and Rust programs (lesson 2): 0070.
2. Prove releases twice and explain differences (lessons 5 and 6): 1242, 0673.
3. A public list of every signed release (lesson 7): 0858.
4. Revocation plan and signer discipline (lesson 8): 0122, 0954.
5. Hardening proved by tests, not words (lesson 14): 0048 (Worth 5), 1236.
6. **New 2026-12-11: a disk unlock that also needs the home network (lesson 31).** Clevis unlocks an encrypted disk at boot with no typing. Tang is a tiny server on the local network that helps rebuild the key but never sees or stores it. A rule such as "TPM and Tang" means a stolen box, TPM included, does not unlock away from home; a hub could run Tang. Keep the recovery key slot, because a box waits at boot while Tang is down, and back up each LUKS header. Debian packages all of it, but in 2020 Clevis in Debian stable was weak, so check Debian 13 first (0741). Two smaller talks add: LUKS2's unlock needs a lot of memory, so test passphrase unlock on the Pi 5 (0878), and users want a hardware-key option (0950).
7. Support window and LTS (lesson 16): Debian LTS uses the same security address, so Debian 13's LTS fixes reach our snapshot pick with no change. Write the box lifecycle as Debian 13, then Debian 13 LTS, then Debian 14, and check our image against Debian's list of packages with limited security support (`debian-security-support`) (0690, 0068). LTS plans CSAF and OpenVEX feeds; compare them with our `debian-vex.py` output once they exist. Firmware security fixes come only by upgrading, so test kernel and firmware as a pair (0068).

## 5. What the full study changed versus the interim report

| Change | Interim (95 talks) | Final (621 talks) | Why |
|---|---|---|---|
| Package checks moved to the top | #2, 12 talks | #1, 68 talks | The strong and background tiers are full of lintian, piuparts and autopkgtest talks |
| Snapshot and "real snapshot ID" merged | #1 and #5 | #3 | One lesson, one fix; still medium effort |
| Building our packages the Debian way rose | #11, 9 talks | #9, 44 talks | Many packaging talks in the lower tiers |
| Delta from Debian rose and grew | #16, 10 talks | #13, 48 talks | Adds the version-marker rule and patch habits |
| New in the top 30 | not ranked | #10 declare, do not script; #19 reproducible `.deb`s; #20 licences; #21 lockdown and module signing; #22 key hygiene; #24 own repository; #26 dm-verity; #27 hardening marks; #28 kernel and board rules; #30 screen tests | Found in the strong and background tiers |
| Moved down | #15 staging and report beside build | #23 | Mostly done already (`release.yml`, `CHANNEL.md` §5.1) |
| Moved down | #18 real-board lab | #29 | Still important, but large; the cheap lessons rank higher |
| Unchanged in spirit | #3, #4, #6, #7, #8 | #6, #5, #2, #7, #8 | The lower tiers repeat them |
| Repo facts updated | "first signed release" as future | done (0.1.20261207193752) | `docs/leap/NEXT-MAJOR-RELEASE.md` |
| Digest claim corrected | | | One digest said no test cuts power in the middle of an OS update; `test/qemu/CRITERIA.md` T8 and T9 do |
| Added 2026-12-11 | | #31 disk unlock with Clevis and Tang; #21 narrowed | 69 more talks from YouTube audio; counts above include them |

Points to note for the founder, not reopened here:
- **`SECURITY.md` is out of date.** It still says "pre-alpha and has no signed release yet". The signed release exists.
- **D-031 (sole key holder) and lesson 22.** One digest lists "no single key holder" from 0921 and 1457. D-031 records the founder's call to be the sole holder, with 2-of-3 YubiKeys and a sealed succession note. This report does not recommend changing it.
- **D-043 and the Secure Boot db key in CI.** `os/secureboot/RELEASE-SIGNING.md` (line 13) puts the db key, made at the 2026-12-07 ceremony, in the GitHub environment `secureboot-signing` with no required reviewer (`os/update/KEYS.md` still labels this plan 'Proposed, needs Zeus') so nightly updates sign without a person. Debian keeps its signing keys in hardware only (0859), and one talk raises a human look before a real-key signature (0954). Same note as the interim report.
- **"Never weaken a test" and lesson 11.** Gating on regressions plus a visible, shrinking known-failures list (1053, 1077) keeps every test; it changes only what blocks. Summary 1077 marks this "founder call".
- **Lockdown and `grub.cfg.in` (new 2026-12-11).** `os/assemble/grub.cfg.in` (line 91) leaves `lockdown=` off so power users can load unsigned drivers. A Debian kernel-team talk from 2020 says Debian's kernel switches lockdown on by itself under Secure Boot, at the level that refuses unsigned modules (0711). If Debian 13 still does this, the comment and the power-user promise do not hold on a Secure Boot box. Reading `/sys/kernel/security/lockdown` on a booted box settles it; this report does not recommend a change before that.
- **The next ceremony.** `os/update/CEREMONY-RUNBOOK.md` step 1 goes online once; pre-staging the tools on a stick is still open there. An option for the next ceremony only.

## 6. What to skip

The talks either argue against these or they do not fit a small team with an image-based OS.
- **Another builder or update system:** Yocto, Isar, ELBE, live-build, FAI, debos as the main image builder; OSTree, Flatpak or Snap for the OS; unattended-upgrades or `apt upgrade` on the box. Our pinned mmdebstrap build and RAUC A/B already do more (build-and-update, packaging-2).
- **Debian's own infrastructure:** dak, wanna-build, Open Build Service, our own debci, rebuilderd, a full snapshot mirror (about 90 TB in 2019, per 0522), our own dgit server or bug tracker.
- **Rebuilding Debian from source** or rebuilding upstream Debian packages: needs a team we do not have.
- **Packaging our Go, Rust or JavaScript dependencies one by one** in Debian's library-package style: built for hundreds of library packages, not one app (0004, 0798).
- **Following Debian testing** instead of stable: the main pain in the Kali and HP stories (1174, 1262).
- **debian-installer, preseed or partman as our product installer:** we write a finished signed image (0306 backs few questions and an explicit disk choice).
- **The Microsoft-signed shim as our default:** at most a founder-decided fallback (0954).
- **Single driver backports or 'compat' backported-driver bundles that replace the kernel's own drivers** (0956, 1482); live kernel patching (we reboot into the other slot). (vendor drivers such as NVIDIA are handled by lesson 21)
- **SELinux** (Debian 13 uses AppArmor), **paid ELTS**, **Qubes or Xen on boxes**, **web of trust and keyservers**.
- **Skipping CPU microcode for speed** (0867, 0711): rejected; keep microcode and mitigations.
- **Docker or LXD next to k3s** on the box (0307, 1076).
- **ifupdown, ISC dhclient, Netplan as an extra layer** (0157, 0339).

## 7. The 20 talks most worth watching

| # | Talk | Worth | Why watch |
|---|---|---|---|
| 1 | Making use of snapshot.debian.org for fun and profit | 5 | The service our build depends on, by the author of the tool we build with |
| 2 | Stretching out for trustworthy reproducible builds - creating bit by bit identical binaries | 5 | The method behind our build-twice check and the tools it still lacks |
| 3 | Hardening Debian from UEFI to Userland, an example with LF Energy SEAPATH | 5 | A full appliance hardening checklist and the one-test-per-rule proof |
| 4 | Testing Debian on embedded systems using labgrid and gitlab-ci. | 5 | A working recipe for automated real-board tests |
| 5 | E: lintian: bits-from-the-lintian-maintainers | 4 | Why and how to put lintian in CI, overrides done right |
| 6 | piuparts.d.o: testing that .deb packages behave | 4 | The install, upgrade, remove and purge test our packages and kits need |
| 7 | Patterns for Testing Debian Packages | 4 | Seven ready recipes for package tests |
| 8 | Using sbuild in 2025 (extended version) | 4 | Clean, network-free package builds in Debian 13 |
| 9 | Automating "downstream" Debian package builds and updates in CI | 4 | Carrying our own change on a Debian package and still getting Debian's fixes |
| 10 | Bits from APT | 4 | APT 3 in Debian 13: no `apt-key`, Sequoia, source filters |
| 11 | Extrepo | 4 | A signed catalogue of outside sources; a model for kits |
| 12 | Static linking pitfalls, harms and challenges | 4 | Why our Go-heavy stack needs its own CVE tracking |
| 13 | Fixing CVEs on Debian: Everything you probably know already | 4 | How Debian judges and fixes a CVE; confirms our gate design |
| 14 | Software transparency: improving package manager security | 4 | The one attack a signature cannot stop, and the public-log fix |
| 15 | Reproducing Bullseye in practice | 4 | "Can be rebuilt" versus "was rebuilt and matched" |
| 16 | Leveraging Deterministic Updates to Improve the Customer Experience on Debian | 4 | The weak spots of the snapshot service, a small mirror, four rollout rules |
| 17 | Don't Fear the Secure Boot | 4 | The to-do list for keeping Secure Boot working after launch |
| 18 | Report from the Debian EFI team about the support of Secure Boot on Debian | 4 | Signing-key rules to copy |
| 19 | Adventures in bootloading - How the SteamOS bootloader works (and why it works that way) | 4 | A shipped two-slot design and the PC firmware traps it met |
| 20 | Creating bootable Debian images | 4 | The classic image-builder mistakes, a ready review checklist |

Also worth watching from the 69 added on 2026-12-11 (each Worth 4): Testing, A journey from Kernel testing to testing Debian unstable (a one-board LAVA and openQA bench); Clevis and tang overcoming the disk unlocking problem; Reproducible Builds - rebuilding what is distributed from ftp.debian.org; Can your diff(1) do this?! Improving software review & QA with diffoscope; Packstation (our own package repository in a few scripts); Debian Derivatives (eight derivatives' lessons).

## 8. Gaps: what this study did not cover

- **3 picked talks have no summary** (talks 1987, 2004 and 2010, all background tier): YouTube now demands a sign-in bot check before it gives their audio. Titles, links and reasons are in `01-UNMATCHED-TALKS.md`. The other 69 that had no archive match were added on 2026-12-11 from YouTube audio, so every must-watch talk now has a summary.
- **Two summaries hold nothing usable:** 0137 (the transcript is a different talk) and 0599 (garbled transcript).
- **Other sources, not yet studied.** `sources/OTHER-CONFERENCE-SOURCES.md` rates five of them A and ranks them in this order: **All Systems Go!** (the systemd and image-based Linux community), **FOSDEM** (eight devrooms), **Embedded Linux Conference / Open Source Summit**, **Linux Security Summit**, and **RAUC and Pengutronix talks** (the makers of RAUC, our update tool; a small set). MiniDebConf and the other Debian channels are listed in `sources/OTHER-DEBIAN-SOURCES.md`. Expect All Systems Go! and RAUC to sharpen lessons 8, 17, 18 and 26.
- **Not checked for this report:** whether syft lists Go modules in our SBOM; whether release tags must be signed; whether the snapshot pin is now in the service's list; Debian 13 availability of each tool named (openQA, rtla, debian-security-support); Market app images (`.github/workflows/apps-gate-all.yml`); kit and Market service sandboxing; and, for the 69 talks added on 2026-12-11, the repo claims inside their summaries (for example that our data key is sealed to the TPM only, the Clevis version in Debian 13, and whether Debian 13's kernel still turns on lockdown by itself).

## 9. The seven digests

Each digest ranks its own lessons, lists its best talks and what to skip.
- Packaging, part 1 (69 talks)
- Packaging, part 2 (68 talks)
- Image building, reproducible builds, derivatives, release and updates (112 talks)
- Security, signing, keys, CVEs, hardening, licences and legal (105 talks)
- Testing and CI, containers and apps (80 talks)
- Hardware and arm boards, boot chain and Secure Boot, installers (77 talks)
- systemd and services, networking, AI, desktop and other (41 talks)
- The 69 talks added on 2026-12-11 are not in these digests; they are folded straight into this report. By area: packaging 25, security 17, hardware 8, image building 7, testing 5, and 7 others (installer, systemd, updates, containers, boot).

The interim report, kept for its per-area notes, tool table and repo findings: 00-MUST-WATCH-LESSONS.md.
