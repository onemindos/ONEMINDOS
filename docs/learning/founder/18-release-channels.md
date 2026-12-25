<!-- SPDX-License-Identifier: Apache-2.0 -->
# Release channels: one pipeline builds, channels promote the same bytes

**Asked by:** the founder, 2026-12-02, 8:10 PM ET ("the nightly security pipeline is the only thing that builds and signs; the other workflow becomes a promote step; organise the release structure based on our goals and future structure, what is best long term; we can revisit as we grow").
**Status:** founder-requested learning entry and decision record. Section 1 is the founder's decision. Sections 3 to 8 are the proposed structure, ready for a yes or no. Section 10 lists the choices that are still open. It reopens no locked decision: D-007 (Debian 13), D-010 and D-031 (keys and the ceremony) and BD-09 (update policy) stay as they are.
**Serves:** D-010, D-031, BD-09, REL-01 ([#153](https://github.com/onemindos/ONEMINDOS/issues/153)), brief 30 B4.3 (release contract), reviewer 8 findings F2, F17, F20, F25 and F26 (final review, 2026-12-01).
**Sources:** the code on the branch of PR #1618 (`.github/workflows/security-nightly.yml`, `release.yml`, `image.yml`, `dev-build.yml`, `os/update/`, `internal/update/config.go`). Anything marked UNVERIFIED has not run end to end, because nothing can publish before the key ceremony.

---

## 1. The decision in one line

**One pipeline builds and signs OS images: `security-nightly.yml`. Every other channel gets the same files by promotion, never by a rebuild.**

Why this matters: a rebuild is a new set of bytes. Even from the same commit, it can pick up a different Debian package or a different build tool, so it is no longer the thing the tests passed on. Promotion keeps the tested bytes and changes only who vouches for them.

## 2. Words used here

- **Build**: one run of the nightly that makes a RAUC bundle per board, the installer stick and their reports, and signs them. It gets a version and a tag, `os-security-<version>`.
- **RAUC bundle** (`.raucb`): the update file a box installs into its spare A/B slot. It is signed by the RAUC release key, and the box checks that signature.
- **Channel**: a stream of updates a box follows. Each channel is its own TUF repository at its own address, with its own `root.json` built into the image.
- **TUF** (The Update Framework): signed lists that say which files a channel offers and their exact hashes. The `targets.json` list names the files; `snapshot.json` and `timestamp.json` prove the list is current. Lesson 08 and `os/update/CHANNEL.md` explain it fully.
- **Promote**: write a new, signed `targets.json` for another channel that lists the **same files with the same hashes**, then publish those files there. Nothing is compiled, assembled or re-signed with the RAUC key.
- **Digest**: the sha256 fingerprint of a file. Same digest means same bytes.
- **Soak**: the time a build spends on the security channel, on real boxes, before it is promoted.
- **Throwaway keys**: keys made inside one CI run and deleted at its end. Anything signed with them can never update a real box.

## 3. The channels

| Channel | Who it is for | Where its bytes come from | Keys | Default on a box | State |
|---|---|---|---|---|---|
| **dev / lab** | Developers, the R530 and Proxmox lab, phone and desktop tests | `image.yml` on every change; `dev-build.yml` posts the newest green one as a pre-release | Throwaway | Lab images only (`channel=dev`, x86 lab updater) | Built |
| **security** (the nightly) | Every box, by default | `security-nightly.yml`: a rebuild with the newest Debian security fixes, then QEMU tests, then signing | Real (after the ceremony) | **Yes**: `channel=security`. The update is downloaded and checked, then waits for the owner's approval (F20: the automatic installer is off on purpose) | Built; publishes after the ceremony |
| **beta** | Owners who want features early | Promotion of a security build, no soak | Real | No | Not built (section 9) |
| **stable** | Owners who want the slow, safest path | Promotion of a security build **after a soak** | Real | No (the owner switches) | **This PR builds the promote step** |

Two rules hold for every channel:

1. **A `-dev` or throwaway-key build is never promoted.** The promote step refuses it by version and by the bundle's `compatible` string, and its signature check fails anyway.
2. **Versions only go up on a channel.** `tuf-repo.py build` refuses a version lower than one the channel already lists, and a box's TUF client refuses old metadata. This is the rollback protection.

## 4. What "promote" does, step by step

The promote step is `.github/workflows/release.yml`. You start it by hand with three inputs: the build tag (for example `os-security-0.1.20261203022301`), the channel (`stable`), and `dry_run` (ticked by default).

1. **gate**: finds the build's commit from its tag. The tag points at the commit the nightly generated, and that commit's message names the nightly run. The gate then checks that run with GitHub's API. It must be this repository's own scheduled or manual `security-nightly` run on `main`, for exactly the tag's parent commit. It must have succeeded, and every build, battery (QEMU test), installer, TUF and publish job must have passed. A skipped job counts as a failure here (`scripts/release/promote.py check-run`).
2. **verify** (no secrets):
   - downloads the build release;
   - checks that its `targets.json` is signed by the targets key under the committed security root;
   - checks that every file has the digest GitHub recorded when the nightly uploaded it;
   - checks that every bundle, SBOM and CVE report matches that signed `targets.json`;
   - checks the installer's checksum file against the RAUC CA committed at `os/update/rauc-ca.pem`;
   - writes the release notes from the `changes/` fragments added since the previous promotion to that channel.
3. **tuf** (environment `tuf-signing`, which only `main` can use): builds the new channel's `targets.json`, `snapshot.json` and `timestamp.json` over those same files, then runs a real TUF client against the result. On a dry run, it uses throwaway keys.
4. **publish** (only when the switch is on, see below):
   - tags the **same commit** as `os-stable-<version>`;
   - attaches the same files to that release;
   - re-reads GitHub's digests for every attached file and compares them with the nightly's (`promote.py digests-match`);
   - updates the channel: files first, `timestamp.json` last.

**The publish switch is the nightly's switch.** It needs all three online TUF keys, the channel's committed `root.json`, the repository variable `ONEMIND_SECURITY_PUBLISH = true`, and `dry_run` unticked. Without them, everything runs and nothing is published.

**Keeping the channel fresh.** `timestamp.json` expires after one day. The nightly's 6-hourly `timestamp` job now re-signs every channel listed in `os/update/channel.json` that has been published, not only security. A promoted channel never goes stale.

**Keys.** The promote step reads only the online TUF keys, and only inside `tuf-signing`. It never reads a RAUC key or the old `RELEASE_SIGNING_KEY`. `test/unit/test_tuf_secrets.py` pins exactly which jobs may read the TUF keys.

## 5. Version names that survive promotion

Today there are two schemes:

- `image.yml` and every dev or lab image: `0.1.0-dev.<run number>`. This means "development, throwaway keys". It never leaves the dev channel.
- The nightly: `<base>.<snapshot time>`, for example `0.1.20261203022301`. `<base>` is `base_version` in `os/update/channel.json` (today `0.1`). The rest is the snapshot.debian.org timestamp the build used (`os/update/pick-snapshot.py version`).

**Proposal:**

- **The version is the build's identity and never changes on promotion.** The bytes contain it (the RAUC manifest and `/etc/os-release`), so renaming it would mean a rebuild.
- The channel is a label next to the version: release names are `os-security-<v>`, `os-stable-<v>` and later `os-beta-<v>`.
- People see "OneMind OS 0.1 (stable), built 2026-12-03".
- `<major>.<minor>` moves when the founder says so, by editing `base_version`. For example, 1.0 goes in after the ceremony and the first signed release.

**One problem the proposal must fix (section 10, decision 3).** The last part is the Debian snapshot time, not the build time. The nightly rebuilds only when Debian has a new fix or someone forces it. A forced rebuild for a code change, from the same snapshot, gets the **same version** as the previous build, and the channel refuses it (versions must go up). Recommended: the last part becomes the build's own UTC time, `YYYYMMDDHHMMSS`, which always goes up. The snapshot stays recorded in each bundle's metadata (`built_from_snapshot`).

## 6. Where each image comes from

| Image | Built by | Keys | State |
|---|---|---|---|
| RAUC bundles, x86_64-efi, arm64-efi, vm, vm-do | `security-nightly.yml`, one matrix job per board (`channel.json` `boards`) | Real | Built |
| USB installer stick (x86) | `security-nightly.yml` `installer`; checksums signed by the RAUC signer (`installer-sums.sh`) and attached to `os-security-<v>` (PR #1618, F17) | Real | Built in #1618 |
| QEMU tests | `battery.yml` called by the nightly: T0 to T5 on x86_64-efi and vm-do, T0 to T1 on arm64-efi | n/a | Built |
| rpi5 disk image | `image.yml` tier 3 only | Throwaway | **Left**: add to the nightly matrix |
| Cloud and Proxmox images (aws, azure, gcp, hetzner, proxmox qcow2) | `image.yml` tier 2 and 3 only | Throwaway | **Left**: add a release-keyed `make release-image` leg per target to the nightly, attached like the stick |
| Trial images (a VM image anyone can try) | The vm and proxmox images above | Throwaway today | **Left**: same fix; a trial image is then just the promoted vm image |
| Phone app (APK) | `release-android.yml`, split out of the old `release.yml` | Android upload key; checksum signed by `RELEASE_SIGNING_KEY` | Unchanged, still waits on F-27 |

The long-term rule: **if it ships to a person, the nightly builds it with real keys, and promotion moves it.** `image.yml` stays the fast developer loop and never ships.

## 7. What a box points at

`/etc/onemind/update.conf` in the image (`os/rootfs/layers/base/etc/onemind/update.conf`):

```
channel=security
url=https://github.com/onemindos/ONEMINDOS/releases/download/os-channel-security
window=02:00-05:00
policy=auto
```

- A box follows **security** by default.
- To follow stable, it needs `channel=stable` and `url=.../os-channel-stable`. It also needs the stable `root.json` inside its image: the ceremony makes it with a second `create` (`os/update/CEREMONY.md` step 6), and the image carries every committed root.
- The box's updater accepts `security`, `stable` and `dev` (`internal/update/config.go`).
- **Left:** an owner command and a dashboard switch to change channel. `onemind update` has `status`, `check`, `apply`, `rollback` and `policy`, but no `channel` yet.
- **Left:** `beta` in the box's list.

## 8. When a promotion turns out bad

The layers, from fastest to slowest:

1. **The box protects itself.** RAUC A/B with a health gate: if the new slot does not boot healthy, the box falls back to the old slot by itself. `onemind update rollback` (root) switches back by hand.
2. **Stop the spread.** Every box asks its owner before it installs, so a bad promotion reaches only owners who approve it. Announce it, and owners decline.
3. **Fix forward.** Promote the next good security build. It has a higher version, so every box takes it. You cannot "un-promote" to an older version, on purpose: that same rule stops an attacker from replaying an old, vulnerable release.
4. **Withdraw (left).** A `tuf-repo.py` command that publishes a new `targets.json` without the bad version, so boxes that have not installed it never see it. Not built.

## 9. How this grows

- **beta:**
  - add `beta` to `channel.json`;
  - make its root at a ceremony;
  - add it to the box's channel list and to the `release.yml` choice.
  The promote step needs no other change.
- **Per-customer or per-fleet channels:** the same pattern.
  - A channel is just another TUF repository with its own root and its own address, fed by promotion of the same builds.
  - A fleet can hold its own root keys (sovereign ownership) and still receive OneMind's bytes.
  - Later, TUF **delegations** can give one fleet its own targets key without a new root.
- **Soak as a rule:** `promote.py` can refuse a build younger than N days, once the founder picks N.
- **Hosting:** files and metadata are verified by hash and signature, not by where they sit. Moving from GitHub Releases to a mirror, or to the box owner's own server, changes `url=` and nothing else.
- **Staged rollouts:** a channel can offer an update to a share of boxes first. That is box-side work, after 1.0.

## 10. What is built, what this PR builds, what is left

**Built before this PR:** the nightly build, QEMU tests and signing; the security channel; the 6-hourly timestamp job; the release-keyed installer with signed checksums (#1618); the dev channel and dev pre-releases.

**This PR:**
- `release.yml` is now the promote step (section 4);
- `scripts/release/promote.py` and its tests (`test/unit/test_release_promote.py`);
- the nightly's timestamp job re-signs every published channel;
- the phone release moves to `release-android.yml`;
- `test_tuf_secrets.py` allows exactly one more job (`release.yml` `tuf`, in `tuf-signing`) to read the online TUF keys.

**Left:**
- rpi5, cloud, Proxmox and trial images built release-keyed by the nightly;
- the owner's channel switch (CLI and dashboard);
- `beta`;
- a withdraw command;
- a minimum soak age;
- a downloads-page manifest written by the promote step (the old one came from the removed rebuild path);
- the nightly rebuilding when `main` changed, not only when Debian has a fix (built since: section 11, off until the founder turns it on);
- QEMU Secure Boot (SB1 to SB7) and first-boot checks in the nightly's tests, so promotion can require them as #1607 does for image runs.

**Open decisions for the founder:**

1. **Soak length** before stable. Proposed: 7 days on security with no open regression.
2. **Beta now or later.** Proposed: later; stable first.
3. **Version scheme** (section 5). Proposed: `<major>.<minor>.<build UTC time>`.
4. **`RELEASE_SIGNING_KEY`** now signs only the phone app's checksum. Either keep it (add K-RELEASE to `KEYS.md` and the ceremony) or sign the APK checksum another way. Reviewer 8 F2 asked for this choice.
5. **The stable root at the first ceremony.** Proposed: yes, a second `create` in the same sitting, so every image can follow stable from day one.
6. **The nightly rebuilding on every change to `main`.** Proposed: yes, so feature work reaches a channel without a forced run.

## 11. A merge to `main` becomes a release (WO-21, 2026-12-25)

**Why.** The nightly builds only when Debian has a new security fix or a person ticks "force". A fix of our own could merge and never reach a box.

**How it works.** `.github/workflows/release-on-merge.yml` looks at `main` after every merge, after every finished nightly run, and every 4 hours in case GitHub drops one of those events. `scripts/release/release_due.py` answers one question, "is a release due?", with these rules in this order:

1. Find the newest x86_64-efi version on the security channel. The parent of its tag is the commit it was built from. If any of this cannot be read, the look fails with an error. It never guesses.
2. `main` is that commit: not due.
3. No changed file reaches the image (only docs or tests outside the image's folders, for example): not due.
4. A `security-nightly` or `release` run is waiting or running: not now. It looks again later. So it never stands in the line next to a waiting signature renewal.
5. A run was already started for this exact commit: not due, whatever its result. A red build is a person's job. Without this rule, a failing build would start itself again forever. The next commit on `main` gets a new try.
6. Otherwise: due.

When a release is due it starts one normal nightly run with `force_rebuild=true` and `dry_run=false`. That run builds, tests and signs like any other, and uses the repository's own rollout percent. Merges that land during a build go out together in the next one.

**The switch.** It starts runs only while the repository variable `ONEMIND_RELEASE_ON_MERGE` is `true`. That is the founder's to set. Without it, each look only writes its answer and the reason in the run summary. A look started by hand always only reports.

**It holds no key.** The job can read the code and start workflows, nothing more. The keys stay in the nightly's own protected environments. The look trusts `targets.json` without checking its signature: a false list could at most hold a release back or start a build of `main`, and a box still verifies everything itself.
