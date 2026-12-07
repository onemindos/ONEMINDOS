# Cross-cut: updates, security and trust (all competitor groups)

**Written 2026-12-07.** Built from the 14 fact-checked group files in `research-output/competitors-2026-12/groups/` plus fresh primary reads (listed in "Sources read today"). Ties to: D-007 (Debian 13 base), D-010/D-031 (key ceremony), D-019/D-043 (Secure Boot, signed UKI), D-020 (disk encryption), D-027/D-028 (AI never actuates without human approval), D-044 (mesh, no Tailscale servers). Repo state is read from `docs/DECISIONS.md`, `os/update/KEYS.md`, `docs/leap/ALPHA-CHECKLIST.md`; `docs/leap/STATUS.md` is dated 2026-11-21 and is stale, so it is only used for "todo" rows, which can only have improved since.

**Terms (one line each).** *A/B image* = two copies of the OS on disk; update the spare, boot it, fall back if it fails. *Package-based* = updates change files in place (apt, dnf, pacman). *Signing chain* = who signs what, and which key the machine trusts. *Secure Boot* = firmware only starts software signed by a key it trusts. *TPM* = a chip that locks secrets to the machine's boot state. *Attestation* = a device proves to someone what software it runs. *CVE* = a numbered public security hole. *Telemetry* = the product reporting usage back home.

## The answer first

1. **The industry is moving to our design.** Red Hat (image mode), SUSE (SLES 16.1), Fedora Atomic/bootc, GNOME OS, Ubuntu Core, Talos, Flatcar, Bottlerocket, umbrelOS and ZimaOS all ship or are moving to read-only, image-based updates with rollback. Package-based updating (Ubuntu desktop, Debian, Arch/Omarchy, Proxmox, Olares, CasaOS) is the old way. We are on the right side of this trend.
2. **On technique, we are level with the best home-server boxes and behind the best edge/enterprise OSes.** Our two-key check (TUF "is this the newest release" plus RAUC "is this exact bundle ours"), health-gated rollback and signed boot image design match Talos, Ubuntu Core and Bottlerocket on paper. Today it is design plus code, **not a shipped, signed, externally reviewed release**: the key ceremony (F-27, Step 5) has not happened (`docs/leap/ALPHA-CHECKLIST.md` section 3).
3. **We are clearly ahead on exactly two things nobody else has together:** (a) the **owner holds the keys** (YubiKey root, owner can enrol their own Secure Boot keys, D-019/D-031) while still getting signed updates, and (b) an **approval gate on AI actions** and on installing updates. In the 14 groups, only Talos (custom Secure Boot keys) and StartOS (owner picks trusted registries/keys) come near (a); nobody matches (b). RHEL's MCP server is read-oriented and SUSE's is a tech preview "with human oversight" (enterprise-linux.md); Start9's and Omarchy's agent doors have no per-action approval (home-server-os.md, arch-and-omarchy.md, partly UNVERIFIED).
4. **We are behind on four things:** support length promised in public (Ubuntu Core 15 years, RHEL 10+, Chromebook 10, Ubuntu Pro 10 to 15), third-party audit and track record (GrapheneOS, Qubes, Apple), remote attestation others already ship, and reproducible builds (umbrelOS 2.1, Vanilla OS 3, NixOS).
5. **Ranking of camps on this axis (best first, technical trust only):** 1 Closed mobile/OS vendors (Apple, Google; strongest chain, vendor holds every key); 2 Enterprise image mode (RHEL, SUSE); 3 Edge immutable (Talos, Ubuntu Core, Flatcar, Bottlerocket, Kairos); 4 Fedora Atomic / Universal Blue / bootc; 5 Home-server OSes with A/B (umbrelOS, ZimaOS, StartOS signed but no OS rollback); 6 NAS/virtualization (TrueNAS, Unraid, Proxmox, Synology); 7 Package-based desktops (Ubuntu, Debian, Arch family, Omarchy, Mint); 8 Installer-on-top apps and AI/off-grid stacks (Olares, CasaOS, Ollama, NOMAD, TAK server tools). On **owner control of keys** the order flips: Arch/Debian/Qubes/Talos/StartOS first, Apple/Google/Amazon last. OneMind's goal is the only slot that combines camp-3 technique with camp-1-of-sovereignty control.
6. **Two live external events matter this month:** Microsoft's 2011 UEFI signing certificate expired 2026-06-27, so new Linux shims are signed with the 2023 key and old firmware may not trust them; and the Windows account/AI backlash is real (Windows 10 paid updates ended 2026-10-13). One is a risk to our boot chain, the other is a market opening.

## Comparison across camps

Legend: **A/B** = image with two slots; **IP** = in-place package updates; "keys held by" = who owns the signing roots the machine trusts. "UNV" = UNVERIFIED in the group file.

| Camp (examples) | Update model | Rollback | Signing / keys held by | Secure Boot / disk encryption | Attestation | Support length / CVE speed | Telemetry / account |
|---|---|---|---|---|---|---|---|
| Closed vendors (Windows 11, macOS, Android, ChromeOS, Fire OS) | IP or A/B, vendor-pushed | Windows: uninstall update only; Apple: downgrades blocked on purpose; Android/ChromeOS: A/B auto | Vendor holds all keys | Windows 11 requires Secure Boot + TPM 2.0; BitLocker; Verified Boot on Android | Play Integrity (Google decides), App Attest (Apple) | Chromebook 10 years from platform release; Windows 10 ESU ended 2026-10-13 | Account pushed at setup (Windows removed local-account bypasses in 2025); telemetry on |
| Enterprise (RHEL, SUSE, Oracle, Alma/Rocky) | RPM plus image mode (bootc) / immutable SLES 16.1 | bootc rollback; Oracle/Alma/Rocky: UNV | Vendor keys; RHEL sealed images allow customer keys (UNV detail) | RHEL 10.3 sealed images GA (fs-verity plus signed chain); FDE standard | Via Red Hat tooling (UNV) | 10 years or more, paid per machine; Debian-derived LTS sold by Freexian to 2035 | Subscription registration for updates; Alma/Rocky/Oracle need no account |
| Edge immutable (Talos, Ubuntu Core 26, Flatcar, Bottlerocket, Kairos, EVE-OS) | A/B image or snaps; Talos never automatic | Talos auto-revert only on boot error; Core: snap rollback; Kairos can commit a bad boot too early | Talos: owner can generate own keys; Core: Canonical store and assertions; Bottlerocket: TUF | Talos signed UKI plus TPM disk keys; Core FDE needs UEFI SB + TPM 2.0 | Core/Talos: TPM-sealed keys; remote attestation UNV | Core 26: up to 15 years; others fast channel cadence | Core: Canonical account for store/fleet tools; Talos Omni is source-available (BSL 1.1) |
| Fedora Atomic / Universal Blue / bootc / Vanilla OS / GNOME OS | Image (rpm-ostree, bootc, ABRoot, sysupdate) | Yes, previous image | Project holds keys; Sigstore signatures (Universal Blue) | Fedora 44-45 sealed test images; NVIDIA under Secure Boot needs key enrolment | None | Fedora about 13 months per release | No account; telemetry mostly UNV |
| Home-server OSes | umbrelOS 2.0.1: A/B (Rugix); ZimaOS: RAUC A/B (3 boot tries); StartOS: signed packages, no OS rollback; Olares/CasaOS/YunoHost/Cloudron: IP or script | Only umbrelOS and ZimaOS have automatic rollback; Cloudron/YunoHost back up before app update | Vendor keys (Umbrel, IceWhale); StartOS owner chooses registries; Olares update check was MD5 (teardown, not re-verified) | None found (ZimaOS UNV); Pi-class mostly unencrypted | None | Fast kernel-CVE patches reported (umbrelOS 2.0.1; ZimaOS 1.8.1 fixed 9 CVEs) | Mostly no account; Olares/Zima remote features account-linked |
| NAS / virtualization (TrueNAS, Unraid, Proxmox, Synology, QNAP) | ZFS boot environment (TrueNAS), RAM-loaded (Unraid), IP apt (Proxmox) | TrueNAS manual; Unraid 7.3 warns no rollback after TPM licence move; Proxmox none | TrueNAS checks checksums, not signatures; vendor keys | Proxmox Secure Boot since 8.1; Unraid licence keys to TPM | None | Proxmox 8 EOL Aug 2026; vendors vary | Synology/QNAP accounts for remote; TrueNAS Connect optional |
| Package desktops (Ubuntu 26.04, Debian, Arch, Omarchy, CachyOS, Mint) | IP (apt, pacman); Arch rolling | None built in; Btrfs snapshots are the user's job (CachyOS recovery tool Nov 2026) | Distro archive keys; Arch: owner can hold own; Omarchy 4.6 ships Secure Boot | Ubuntu TPM FDE; Omarchy mandatory LUKS; Arch breaks (mkinitcpio 42 vs TPM2 unlock, 2026-09-22) | None | Ubuntu 5 years free, 10 with Pro, 15 with Legacy; Debian 13 to 2028-08-10 then LTS to 2030-06-30 then ELTS to 2035-06-30 | Ubuntu Insights opt-in; Pro needs a Canonical token |
| Privacy/mobile OSes (GrapheneOS, Qubes, Tails, CalyxOS, Murena, postmarketOS) | GrapheneOS/Calyx A/B OTA; Qubes per-template; Tails USB image | Android-style A/B auto; Tails none | GrapheneOS: owner re-locks bootloader, project signs OS; Tails: OpenPGP | Verified Boot; Qubes recommends TPM | **GrapheneOS Auditor: owner-checkable** | Short stable cycles; CalyxOS paused 2025 and stranded users | No account, no telemetry |
| Off-grid, AI-box and tactical stacks (NOMAD, TAK tools, Meshtastic, Ollama, Open WebUI, Jetson, DGX) | App/script/Docker updates; Jetson and DGX flash images on vendor Ubuntu | None | Vendor or none; NVIDIA developer account for downloads | Little | None | Follows Ubuntu patches | Open WebUI: PostHog telemetry on by default (README); NVIDIA account |

## Recurring patterns

Each pattern: what it is, who shows it, source (group file; primary URL where I read one).

**P1. Image-based, signed, roll-back-able is becoming the norm, from every side.**
Red Hat image mode and sealed images (enterprise-linux.md [3]); SUSE SLES 16.1 immutable (same [8]); Fedora 44-45 sealed test images and bootc (fedora-and-atomic.md); GNOME OS with systemd-sysupdate (same); Talos, Flatcar, Bottlerocket (TUF-secured A/B), Kairos (edge-and-immutable.md); umbrelOS and ZimaOS (home-server-os.md). Meaning: customers will soon assume it. It stops being a differentiator and becomes a bar to clear.

**P2. Almost everyone holds the keys for you.**
Apple, Google, Amazon, Microsoft (big-platforms.md, privacy-and-mobile.md); Canonical's archive and Secure Boot keys (ubuntu-and-canonical.md); Universal Blue and Fedora (fedora-and-atomic.md); Umbrel and IceWhale (home-server-os.md); even GrapheneOS: owner locks the phone but the project signs updates (privacy-and-mobile.md). Exceptions: Talos documents generating your own Secure Boot certificate, PCR-signing key and enrolment database, and warns that losing them means the node cannot boot the new image or unlock its disk ([Sidero docs v1.13 via search, 2026-12-07](https://docs.siderolabs.com/talos/v1.13/platform-specific-installations/bare-metal-platforms/secureboot.md)); StartOS lets the owner choose which registries and keys to trust (home-server-os.md); Arch lets you hold everything. **Owner-held keys with a working signed-update service is a thin field.**

**P3. Secure Boot plus a TPM is the new baseline for "serious", and it hurts when it changes.**
Windows 11 requires both (big-platforms.md); Ubuntu Core full-disk encryption needs UEFI Secure Boot, TPM 2.0 and IOMMU (ubuntu-and-canonical.md); Talos uses signed UKI with TPM-sealed keys (PCR 7 plus signed PCR 11 policy); Omarchy 4.6 shipped Secure Boot (arch-and-omarchy.md). The pain: when firmware trust lists change (PCR 7 changes) TPM auto-unlock and attestation break. Red Hat's own guidance after the Microsoft 2011 certificate expiry (2026-06-27 per [Red Hat blog, read 2026-12-07](https://www.redhat.com/en/blog/expiration-secure-boot-signing-certificates-2026)): update shim, add the 2023 certificate to the firmware db, **keep the 2011 certificate**, reseal or disable TPM sealing before the db update. Also seen: Arch mkinitcpio 42 breaking TPM2 unlock (2026-09-22), NVIDIA drivers under Secure Boot on Universal Blue (fedora-and-atomic.md), some HP/Fujitsu machines cannot receive db updates (Red Hat).

**P4. "Rollback" is often weaker than it sounds.**
Manual only: TrueNAS (nas-and-virtualization.md), Fedora CoreOS (the updater can move past a rolled-back version; edge-and-immutable.md). Commits too early: Kairos can finalize a new image before the boot is proven (same). Deliberately blocked: Apple downgrades (privacy-and-mobile.md); Unraid 7.3 tells you not to roll back after the TPM licence move (nas-and-virtualization.md). None: Proxmox, Olares, CasaOS (home-server-os.md). Hard parts are *when to commit* and *whether to allow going back to a vulnerable version*. Our health gate (`os/gate/onemind-health-gate`, commits or rejects a trial slot) addresses the first; anti-downgrade is planned under D-019.

**P5. Update integrity in the home-server field is often weak.**
Olares update check was an MD5 from the same server (home-server-os.md, teardown 2026-11-10, not re-verified); a self-updating container used MD5 file replacement (same); TrueNAS checks checksums, not signatures (nas-and-virtualization.md); CasaOS downloads a script from the vendor server (home-server-os.md). This is the weakness we most clearly beat, but only once our own chain is live.

**P6. Long support is a product, and it is account-tied.**
Ubuntu Pro (10 years, 15 with Legacy, attached with a Canonical token) and Core 26 (up to 15 years) (ubuntu-and-canonical.md); RHEL/SUSE subscriptions (enterprise-linux.md); Debian's free security team hands over to the LTS team and then Freexian's paid ELTS: DSAs from the security team, LTS handover 2028-08-10, support to 2030-06-30, ELTS to 2035-06-30 per [Freexian, Debian 13 page](https://www.freexian.com/lts/extended/docs/debian-13-support/) as cited in enterprise-linux.md [12]; Chromebook 10 years from platform release (big-platforms.md); Start9 sells USD 200/year premium support. Debian's own security page states no formal time-to-fix; it says DSAs are CVE-compatible and published the same day as public disclosure when coordinated, and aims to fix "within a reasonable timeframe" ([Debian security page, last modified 2026-06-28, read 2026-12-07](https://www.debian.org/security/)). **No group file gives a measured median time-to-patch for anyone. Every "fast CVE response" claim above is anecdotal (UNVERIFIED as a number).**

**P7. Accounts and telemetry are the trust fault line, and the market is angry.**
Windows forces a Microsoft account at setup (The Register, 2025-10-07, via big-platforms.md); Ring/Amazon and Google account models (big-platforms.md); Android developer verification for sideloading took effect 2026-09-30 in several countries (privacy-and-mobile.md). On the clean side: Ubuntu Insights is opt-in; Qubes, Tails, GrapheneOS: no telemetry. Counter-example: Open WebUI ships PostHog telemetry on by default (ai-native-boxes.md). Chrome-style Enterprise upgrade needed for ChromeOS Flex enrolment (fedora-and-atomic.md).

**P8. The AI/agent layer is a brand-new, mostly ungated attack surface.**
OpenClaw malicious skills and DGX update regressions (ai-native-boxes.md); Omarchy agents run with the user's own permissions and no approval step (arch-and-omarchy.md); Start9 MCP with full admin power (home-server-os.md, claim UNVERIFIED this pass); RHEL MCP read-oriented, SUSE with "human oversight" (enterprise-linux.md). Nobody ships a human approval queue as the core design. This is our most distinctive trust feature.

**P9. Reproducibility and transparency are how small projects earn trust.**
umbrelOS 2.1 beta: anyone can rebuild the image and compare bit for bit, plus signed manifest with OpenTimestamps (home-server-os.md); Vanilla OS 3 and NixOS (fedora-and-atomic.md); Apple's Private Cloud Compute publishes its software image and runs a bounty (big-platforms.md); Qubes security bulletins and warrant canary (privacy-and-mobile.md); Universal Blue images signed with Sigstore (fedora-and-atomic.md).

**P10. Small trust-based projects can vanish and strand users.**
CalyxOS paused in 2025 (privacy-and-mobile.md); Vanilla OS had a small team and "alpha" reputation in v2; Tails has no rollback. Update signing infrastructure is a continuity risk, not only a security one. Our answer is three key-holder places, but with Zeus as sole key holder (D-031, 2026-11-27) that bus factor is one person.

## Where OneMind stands, line by line

| Topic | Verdict | Why (evidence) |
|---|---|---|
| Image-based A/B with health-gated rollback | **Level** with Talos/Core/umbrelOS/ZimaOS; **ahead** of every package-based and installer-on-top competitor | RAUC A/B plus `os/gate/onemind-health-gate`; merged (PR #10); not yet proven on real hardware per the group files |
| Two-layer signature check (TUF plus RAUC keyring) | **Level** with Bottlerocket (TUF); **ahead** of MD5/checksum updaters (Olares, TrueNAS) | `os/update/KEYS.md` map; threshold root 2-of-3 |
| Owner holds the root keys | **Ahead** of nearly all; level with Talos and StartOS in spirit | D-010/D-031 (3 YubiKeys, any 2 sign); but online signing keys sit in GitHub Environments (see risks) |
| Owner can enrol their own Secure Boot keys ("sovereign mode") | **Ahead** in the home-box field; level with Talos custom keys | D-019; designed under Z-19 (#148), "not built now" |
| Secure Boot shipping | **Behind** Omarchy 4.6, Talos, Core, RHEL | Lane S started 2026-12-02 (D-043); throwaway test keys until the ceremony |
| Disk encryption | **Level on paper** with Core/Talos (TPM default); **behind** Omarchy (mandatory LUKS) on no-TPM boards | D-020: encrypted by default with TPM; unencrypted by default without (Pi 5); STATUS row CORE-SEC-5 (LUKS2 data) was "todo" on 2026-11-21 |
| Approval gate for AI and for installs | **Ahead of everyone** | D-027/D-028; owner approval for `os.update.install`; standing approvals scoped and expiring (D-027 detail) |
| Remote attestation | **Behind** GrapheneOS Auditor, Talos/Core TPM sealing | Planned (`onemind-box-trust`, per privacy-and-mobile.md); none shipped |
| Reproducible builds | **Behind** umbrelOS 2.1, Vanilla OS 3, NixOS | Not in the repo today (UNVERIFIED; no decision found) |
| CVE response and support length | **Dependent and unproven**: we inherit Debian's timetable; **behind** Core (15y), RHEL, Chromebook (10y) in public promises | Nightly Debian check, SBOM, CVE and VEX pipeline (PR #14, "done"); no published support policy found in the decisions |
| Telemetry and accounts | **Ahead** or level with Qubes/Tails/Debian: no account, offline, default-deny egress | D-020 setup, sovereignty rule; D-044 CI check that no packet goes to Tailscale company addresses |
| Track record and external audit | **Behind** everyone with years in the field | No signed release, no independent audit (fedora-and-atomic.md, privacy-and-mobile.md, ai-native-boxes.md all say this) |

## What this means for OneMind

### Take (use as is; keep our locked decisions)

| Take | From | Repo today | Concrete next step |
|---|---|---|---|
| Keep signing-key custody warnings and a documented key-loss recovery path | Talos docs (losing the UKI and PCR signing keys = no boot, no unlock) | `os/update/KEYS.md` documents the map; SB keys "Proposed, needs Zeus" | Add a "if a key is lost" page to KEYS.md; rehearse a lost-YubiKey case in the ceremony rehearsal |
| Plan every Secure Boot db change as a TPM reseal event | Red Hat blog (PCR 7 changes, keep 2011 cert, dual-signed shim) | D-043 keeps Microsoft's keys enrolled and says toggling SB asks for the recovery key once | Write a test: simulate a db update on a VM and show recovery-key unlock works; confirm shim in our image is dual-signed (2011 and 2023) |
| Publish security bulletins and a "no secret orders" canary statement | Qubes (QSB numbering, canary) | `SECURITY.md` exists per the group file | Add a bulletin format and release-notes template tied to the VEX output |
| Owner-checkable proof of the box state | GrapheneOS Auditor, Talos TPM policy | `onemind-box-trust` named in the group file; not shipped | Define "box proves its boot state to the phone app" as one issue; keep the verdict owner-side, never a vendor server |
| RAUC extras: encrypted bundles, streaming, PKCS#11 hardware-token keys | RAUC docs (enterprise-linux.md [26]) | RAUC in use; YubiKey path #1172 | Check PKCS#11 support against the YubiKey PIV slot 9c plan before the real ceremony |
| Delta updates for slow or paid links | Ubuntu Core 26 (base update 16 MB to 1.5 MB, vendor claim) | Not in repo (UNVERIFIED) | Measure our bundle size; consider RAUC adaptive/streaming for field boxes on radio or metered links |

### Adapt (take the idea, change it to fit sovereignty)

| Adapt | From | How we change it | Repo today | Next step |
|---|---|---|---|---|
| Public transparency record for each release | Sigstore (Universal Blue), umbrelOS OpenTimestamps, Apple PCC | Add transparency **next to** owner-held keys, never in place of them; mirrored offline | KEYS.md; downloads page waits for signing (F-27) | After the ceremony publish a signed manifest plus a timestamp; test that a box verifies offline |
| Reproducible build as a headline | umbrelOS 2.1, Vanilla OS 3, NixOS | Debian image assembled from a pinned snapshot (`pick-snapshot.py`, `versions.lock.yaml` exist) | Pinned snapshots exist; bit-for-bit comparison not shown | Run a two-builder rebuild and diff; report the result honestly even if it fails |
| A written support promise | Chromebook 10 years, Ubuntu Pro, Freexian ELTS | Tie to Debian 13's published dates (LTS to 2030-06-30, ELTS to 2035-06-30 via Freexian) and promise no account needed for security fixes | Pipeline exists; no policy found | Draft a one-page "how long, what we patch, how fast" for Zeus to decide (flag it as a decision, not a fact) |
| Anti-downgrade with owner override | Apple (blocked), Unraid (accidental) | Block downgrades by default; allow an owner-approved downgrade to a signed older release (TUF version rule) | D-019 lists anti-downgrade as a separate PR on #148 | Add the owner-override case to the signed-update test (#1188) |
| Reseal-safe remote attestation | Play Integrity (Google decides), App Attest | Owner is the verifier, never a vendor server | D-027 L2 "make and model the gateway can prove"; `os/update/piv-attest.py` for YubiKeys | Reuse the same pattern for box boot attestation |
| Paid long-life tier | Freexian ELTS, Ubuntu Pro, Start9 USD 200/yr | Optional support, never required to receive security fixes | Not decided | Park as an open question for Zeus |
| Sealed / verified runtime files | Fedora 44 sealed images, RHEL 10.3 sealed images (fs-verity) | Compare with our RAUC plus dm-verity path (per fedora-and-atomic.md; confirm in `os/rootfs`) | Not confirmed by me | One-page comparison inside D-007; do not change the decision |

### Avoid

| Avoid | Who does it | Why for us |
|---|---|---|
| Vendor-only keys and a vendor account for updates | Ubuntu Pro token, ChromeOS Flex enrolment, Apple, Google | Breaks "no outside account, owner holds keys" |
| TPM-bound features that remove rollback or recovery | Unraid 7.3 | Doomsday-ready means recoverable; D-027 already says recovery puts the owner's data first |
| Committing a new image before the boot is proven | Kairos | Our health gate must stay strict; add a test that a half-booted slot is not committed |
| Telemetry or analytics on by default | Open WebUI (PostHog) | Violates the sovereignty rule; keep the CI egress check |
| MD5 or checksum-only update checks | Olares, TrueNAS, CasaOS | Already avoided; keep a test that rejects an unsigned bundle |
| Agent doors with full admin and no approval | Start9 MCP (UNVERIFIED), Omarchy agents | Our D-027/D-028 gate is our edge; never add a bypass for convenience |
| Rolling-release breakage exposure | Arch family (mkinitcpio 42, kea, iptables) | We ship pinned, tested snapshots |

## The 5 biggest risks to us on this axis

1. **No signed release exists yet, and one person holds the root.** Every trust claim (signed, rollback, owner-held keys) is a claim until the ceremony (F-27, Step 5) runs. Zeus is sole key holder with 3 YubiKeys in 3 places (D-031); YubiKey steps remain UNVERIFIED until a rehearsal. A lost or damaged key without a tested recovery path = no future updates. *Next step:* run the rehearsal on a spare YubiKey; write and test the lost-key procedure; document an emergency "re-root" for owners.
2. **Online signing keys in GitHub.** The RAUC signer, TUF online keys and the proposed Secure Boot db key live in GitHub Environments (`main` only) so nightly builds sign without a person (`os/update/KEYS.md`, D-043 "Assumed, needs Zeus"). A compromise of that GitHub account or workflow could sign a malicious bundle. Mitigations that exist: TUF thresholds, the offline root, owner approval of `os.update.install`. *Next step:* make owner approval of every OS update the default, with auto-install only inside an owner-set window; add alerts for any signing run not from a tagged commit.
3. **The Secure Boot and TPM transition.** Microsoft's 2011 certificate expired 2026-06-27; new shims are 2023-signed; firmware db updates change PCR 7 and break TPM auto-unlock (Red Hat blog). Our data disk unlocks via TPM by default (D-020), our Pi 5 class boxes are unencrypted by default, and the LUKS2 row (CORE-SEC-5) was still "todo" on the last status page. A bad first-boot or firmware update could lock an owner out of their own data during a crisis. *Next step:* test shim dual-signing, db update and recovery-key unlock in the VM battery; keep the recovery kit chain (#1191, #1193, #1194, #1319) on the critical path.
4. **Patch speed and support length are inherited, unmeasured and unpromised.** We depend on Debian (no formal time-to-fix, DSA same day only when coordinated), on k3s/NATS/restic and on Market app images. Rivals sell 10 to 15 years (Ubuntu Core 15, Pro 10 to 15, RHEL 10+, Chromebook 10). Debian 13's free window ends well before those. *Next step:* measure our own median time from a Debian DSA to a signed image on a test channel (the nightly pipeline already produces CVE and VEX data), then publish a support policy for Zeus's decision.
5. **Trust by track record, and the agent layer.** GrapheneOS, Qubes, Tails and Apple have years of public scrutiny; we have no independent audit and no field time, and our headline ("AI never actuates without approval") is the one claim a single prompt-injection or approval-bypass incident would break. Local-AI neighbours already had malicious-skill incidents (OpenClaw). *Next step:* a published threat model, an external review of the gateway approval path, and a public bug-bounty or "break the gate" test once the first signed release is out.

## Open questions for Zeus (decisions, not facts)

- Confirm or change the "Proposed" key plan in `os/update/KEYS.md` (RAUC CA on two LUKS sticks; Secure Boot PK/KEK offline; db key in GitHub Environment). It decides risk 2.
- Do you want a public support promise tied to Debian 13's dates, and is a paid long-life tier acceptable under "no outside account"?
- Should owner approval of OS updates be mandatory (never automatic), or automatic inside an owner-set window?

## What I could not confirm (UNVERIFIED)

- Measured time-to-patch for any competitor (no source in any group gives one).
- Whether Ubuntu Core's rollback after a failed boot is health-checked (Core 26 blog does not say), and Ubuntu Core's full-disk-encryption defaults (the docs page I tried returned 404; I rely on the group file).
- Fedora/bootc docs and Fedora sealed-image details (the Fedora docs site blocked my fetch tool; group file says the same).
- Whether Talos or others offer remote attestation to the owner (docs only describe TPM sealing).
- The current state of anything in `docs/leap/STATUS.md` after 2026-11-21.
- Whether our image already uses dm-verity or fs-verity on the root (group files say "RAUC plus dm-verity path"; I did not open `os/rootfs`).

## Sources read today (2026-12-07)

- Debian security page, last modified 2026-06-28: https://www.debian.org/security/
- Red Hat, expiration of Secure Boot signing certificates 2026: https://www.redhat.com/en/blog/expiration-secure-boot-signing-certificates-2026
- Sidero Talos Secure Boot docs (via search result summary, v1.13): https://docs.siderolabs.com/talos/v1.13/platform-specific-installations/bare-metal-platforms/secureboot.md
- AlmaLinux note on the 2023 certificates (search result only, not opened): https://almalinux.org/blog/2026-07-14-secure-boot-2023-certificates/
- Freexian, Debian 13 extended support (cited in enterprise-linux.md [12], not re-opened): https://www.freexian.com/lts/extended/docs/debian-13-support/
- The 14 group files and repo files named above (all dated 2026-12-07 unless stated).
