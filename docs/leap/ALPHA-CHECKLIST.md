<!-- SPDX-License-Identifier: Apache-2.0 -->
# v0.1.0-alpha checklist (Wave G #9)

**Why this exists.** Alpha means a stranger can download an image, install it, get updates they can trust, and read how it works. This is the list of what that takes and where each item stands. Source: [NEXT-WAVE.md](NEXT-WAVE.md) item 9, [LANES.md](LANES.md) B8. Regenerated on 2026-12-02 against `origin/train/lanes-all` (head commit dated 2026-12-02); rows from 2026-11-13 that were provably out of date are updated, each with a PR and a date. Rows not touched keep their 2026-11-13 wording. Anything I could not confirm in git is marked UNVERIFIED.

**Words used.** *Image*: the disk file you flash onto a board or USB stick. *TUF*: the signed-metadata scheme our updater uses so a fake update is rejected. *Root ceremony*: the one-time, offline step where the founder creates the signing keys. *LUKS2*: disk encryption.

Status key: **DONE** (merged, PR cited), **IN PROGRESS** (open PR), **BLOCKED ON FOUNDER** (decision named), **TODO** (nobody has started, not blocked).

## 1. Images

| Item | Status | Evidence |
|---|---|---|
| Installer, os/ patches, first-boot and QEMU boot battery, release job | DONE (merged) | #66 (`feat/image-line`), merged 2026-11-13 (merge commit 0194ebec, an ancestor of this branch). Whether a signed image has shipped: no, see section 3. |
| Image build skeleton (os/ layout: rauc, rootfs, boards, assemble, gate) | DONE | `os/` exists on main; `image.yml` and `battery.yml` workflows exist. Which PR added it: UNVERIFIED. |
| Developer install script (`deploy/install.sh`, offline bundle) | DONE | #26 (deploy v0), #78 (deploy port). |
| LUKS2 disk encryption in the image | BLOCKED ON FOUNDER | F-61 / F-62 (LANES.md B1). F-62 has no entry in DECISIONS-NEEDED.md: UNVERIFIED what it asks. |
| Boot on real Raspberry Pi 5 / Jetson / x86 USB | BLOCKED ON FOUNDER | F-25 hardware order. QEMU in CI covers the software until then. |

## 2. Downloads page

| Item | Status | Evidence |
|---|---|---|
| Website (Astro + Starlight) builds in CI | DONE | `site/` and `.github/workflows/site.yml` on main. |
| A page that lists the image, checksums and signature | DONE (page); publishing BLOCKED | #66 (merged 2026-11-13) added `site/src/pages/downloads.astro`, fed by `scripts/release/collect.py`; both exist on this branch. Publishing real artefacts is BLOCKED ON FOUNDER: F-27 (nothing is signed before that). |
| Hosting and domain | BLOCKED ON FOUNDER | F-5 (site.yml says it does not deploy until decided). |

## 3. Signed releases

| Item | Status | Evidence |
|---|---|---|
| Updater verifies TUF metadata (rollback and replay refused) | DONE | #15 (`internal/update`); replay test in commit 139f1cb. |
| Release job refuses unsigned images | DONE (merged) | #66, merged 2026-11-13: `.github/workflows/release.yml` gate job refuses without `os/release/release-pubkey.pem` (the file is still not committed: F-27). |
| Create the TUF root and signing secrets, publish a signed release | BLOCKED ON FOUNDER | F-27 (offline root ceremony). Nothing can be published as "signed" before this. |

## 4. Upgrade path

| Item | Status | Evidence |
|---|---|---|
| OS update service and `onemind update` CLI | DONE | #15. |
| Pre-update snapshot of `/data` | DONE | `internal/update/engine.go`; its snapshotter reads the backup agent's config (`backup.ConfigPath()`, engine.go:96). Whether it now goes through a signed `backup.run` job: UNVERIFIED (PR #97 merged 2026-11-13 and fixed the docs route). |
| App updates: health-gated, with rollback | DONE | #72 (app lifecycle). |
| A/B slots with automatic rollback on a real board | DONE in QEMU; real board TODO | RAUC config is in `os/rauc`; the QEMU battery from #66 (merged 2026-11-13) covers the booted image. A real-board run waits on F-25. |
| First alpha-to-next upgrade tested end to end | TODO | Needs a signed release first (F-27). |

## 5. Docs

| Item | Status | Evidence |
|---|---|---|
| Install and first steps | DONE | `site/src/content/docs/docs/getting-started/` (install, first-steps, mac). First-run owner settings: #96, merged 2026-11-13. |
| Backups and restore | DONE (code and pages) | #86, #91 (both merged 2026-11-13); the user pages `concepts/backups.md` and `guides/backups.md` were rewritten to match the code in this branch's `fix(docs)` commit (they had said there were no backups). Whether backups work out of the box on a released image: UNVERIFIED. |
| Security basics | DONE | #71 threat model refresh; `concepts/security.md`. |
| Updates and rollback | DONE | `concepts/updates-and-rollback.md`, `guides/updates.md`. |
| Remote access (mesh, HTTPS, joining machines) | DONE (code); docs check UNVERIFIED | #88, merged 2026-11-14 (merge commit b3399ab7). `guides/remote-access.md` was not re-read against the code for this regeneration. |
| Docs say only what the code does | IN PROGRESS | Slop audit 2 landed (#81); #97 merged 2026-11-13. The backup pages drifted again and are fixed in this branch; the review report rv9 lists more. |

## Founder decisions that gate alpha

| Id | Decision | Blocks |
|---|---|---|
| F-27 | Run the offline TUF root ceremony, add signing secrets | Signed releases, upgrade test |
| F-25 | Order the hardware | Real-board boot and A/B proof |
| F-61 / F-62 | LUKS2 decisions | Encrypted image |
| F-5 | Website domain and hosting | Downloads page |
| F-32 | Headscale vs Tailscale for the mesh (default chosen: Headscale) | Final wording of remote-access docs and #88 |

## Next steps

1. #66 (image line) and #88 (mesh, HTTPS, join) are merged. Next: a full `image.yml` run on the commit to sign, checked by `scripts/release/check-release-runs.py`.
2. Founder: F-27 and F-25 unblock the most.
3. After F-27: publish the first signed artefacts to the downloads page (built in #66) and run the first signed-release upgrade test.
