<!-- SPDX-License-Identifier: Apache-2.0 -->
# Area: storage, backup and files (Debian 13 "trixie")

**Status:** research, 2026-12-07. Package names, versions, sections and sizes come from the shared Debian index (trixie, trixie-backports, forky). Licences come from Debian's `debian/copyright` files for the exact source versions. Sizes are Installed-Size of the package alone, not its dependencies. This is not legal advice. Anything marked UNVERIFIED was not checked.

## (a) The answer first

1. Debian 13 already has every storage tool a home server needs, all free software (section `main`): btrfs, snapshots, five backup engines, file sync, SMB/NFS, disk health, rescue and recovery.
2. Our image already carries the core: btrfs-progs, snapper, btrfsmaintenance, smartmontools, nvme-cli, cryptsetup, Samba with wsdd2, rsync, ncdu, 7zip. The gaps are small: rescue tools, a few checks, and optional engines.
3. The one thing we do NOT take from Debian is restic. We pin upstream 0.19.1 on purpose (Debian has 0.18.0; the agent needs 0.19's "missing path" exit code). It is already recorded in `os/versions.lock.yaml`.
4. The one real licence trap is ZFS: it is in `contrib` under CDDL-1.0 and needs a kernel module built on the box (DKMS). Keep it off the base image. btrfs covers our needs.
5. Not in Debian 13: kopia, bcachefs, MinIO and other S3 servers, a ready WebDAV file server, Nextcloud, File Browser. Where people expect them we have a native alternative or a container path (section e).

**Terms.** A *snapshot* is an instant, read-only copy of a folder that costs almost no space. A *backup engine* copies data somewhere else, encrypted and deduplicated. *Dedupe* stores identical data once. A *signed tool pack* is a systemd-sysext image: an add-on that overlays `/usr` for extra tools and can be removed, so the read-only base image is untouched.

## What we do today (so a package has a place to plug in)

| Part | What exists in the repo |
|---|---|
| `/data` | btrfs with subvolumes `@` and `@storage`, encrypted with cryptsetup + TPM2 (`debian-common.txt`) |
| Snapshots | snapper timeline of the owner's files; Files "versions" and restore-as-new-entry (`core/onemind_core/files/versions.py`) |
| Care | monthly btrfs scrub (btrfsmaintenance), smartd feeding Notifications, `internal/storage/smart.go`, routers `storage.py` and `storage_care.py` |
| Backups | gateway signs jobs, `onemindd backup` runs pinned restic to USB, another box, REST or S3 (`core/onemind_core/backups/`, `docs/architecture/BACKUPS.md`); emergency kit, verified-restore badge |
| Sharing | Samba built into the image, masked until the owner approves a share (D-017, `smbshares.py`); wsdd2 so Windows sees the box; Thunar and gvfs on the desktop for WebDAV, SFTP, SMB |
| Sync | `apps/syncthing` is a Market container app (upstream image), not the Debian package |
| Screens | dashboard `backups`, `files`, `storage`, `file-sharing` |

## (b) Add to the base image

Small, universally useful, all `main`. Install with `--no-install-recommends`. Total about 4.5 MB.

| Package | Version | Component | Size MB | Licence | What it gives a OneMind box |
|---|---|---|---|---|---|
| gddrescue | 1.29-1 | main | 0.46 | GPL-2+ | Copies a dying disk, skipping bad spots and retrying later. The first tool for "my drive is failing" |
| testdisk | 7.2-0.1 | main | 1.46 | GPL-2 (Debian copyright file for 7.2-0.1) | Finds lost partitions; includes PhotoRec, which carves deleted files out of any disk |
| par2 | 0.8.1-3 | main | 0.26 | GPL-2+ | Repair data for archives and exports: a damaged kit or export can be mended, not just detected |
| hdparm | 9.65+ds-1.1 | main | 0.24 | GPL-2+ (some files BSD-2) | Disk power, spin-down and ATA secure-erase for the factory-wipe flow on SATA disks |
| btrfs-compsize | 1.5-1.1 | main | 0.04 | GPL-2 and GPL-2+ | Tells the Storage screen how much space compression really saves |
| exfatprogs | 1.2.9-1+deb13u1 | main | 0.34 | GPL-2+ | Format and repair exFAT: the USB format cameras and phones use, needed for backup and import disks |
| ntfs-3g | 1:2022.10.3-5+deb13u3 | main | 1.46 | GPL-2+ (libraries LGPL-2+) | Repair and format NTFS for Windows disks the owner plugs in to import from |
| libarchive-tools | 3.7.4-4+deb13u1 | main | 0.23 | BSD-2-clause (some files BSD-1/3/4-clause-UCB, Apache-2.0, MIT, public domain) | `bsdtar`: reads zip, rar (read), 7z, iso, cpio in one tool; handy for Files "extract here" |

Already in our image (checked against the index): btrfs-progs 6.14-1, snapper 0.10.6-1.2, btrfsmaintenance 0.5.2-1, smartmontools 7.4-3, nvme-cli 2.13-2, cryptsetup-bin 2:2.7.5-2, samba 2:4.22.11, wsdd2, rsync 3.5.0, ncdu 1.22-1, 7zip, zstd, squashfs-tools, e2fsprogs, dosfstools, gdisk, cifs-utils, udisks2, gvfs.

## (c) Kits for this area

A kit is a named set of packages the owner can add. Totals are from `q.py size` (packages alone, not dependencies).

| Kit | Packages | Total | Licences | Delivery |
|---|---|---|---|---|
| **Rescue and Recovery** (for a failing disk or a lost folder) | gddrescue, testdisk, safecopy 1.7-7, ddrutility 2.8-4, par2, hdparm, fio 3.39-1, duf 0.8.1-2 (+ ddrescueview 0.4.5-2, 3.4 MB, for the desktop) | 7.4 MB (10.8 with the viewer) | GPL-2, GPL-2+, GPL-3+ (safecopy, ddrutility), fio GPL-2; duf UNVERIFIED | Base image for gddrescue, testdisk, par2 and hdparm (section b); the rest (safecopy, ddrutility, fio, duf) in the rescue system (Lane S) and as a signed tool pack |
| **Backup Choices** (more engines than our restic) | borgbackup 1.4.0-5, borgmatic 1.9.14-0.1, duplicity 3.0.4-1, rclone 1.60.1+dfsg-4, restic-rest-server 0.13.0-2 | 76.9 MB (18.4 MB without rclone) | borg BSD-3-clause; borgmatic GPL-3.0+; duplicity GPL-2+; rclone MIT (Expat) with Apache-2.0 and BSD parts; rest-server BSD-2-clause | Signed tool pack. rclone alone is 58 MB, so it ships as its own pack. restic-rest-server is the exception: it could join the base because it is how "another OneMind box, append-only" can be offered (check the current node target first, UNVERIFIED) |
| **Pool and Space** (many disks, saving space) | mdadm 4.4-11, lvm2 2.03.31-2, mergerfs 2.40.2-5, snapraid 12.4-1, duperemove 0.11.2-3, jdupes 1.28.0-1, btrfs-compsize, btrbk 0.32.6-2 | 7.6 MB | mdadm GPL-2+; lvm2 GPL-2.0+/LGPL-2.1; mergerfs ISC and LGPL-2; snapraid GPL-3.0+ (LGPL parts); duperemove GPL-2 (MIT parts); jdupes MIT; btrbk GPL-3+ | Signed tool pack. Note: for `/data` btrfs's own RAID1 is the first choice; mdadm and lvm2 are for owners who bring existing disks |
| **Share, Sync and Vault** (reach files from anywhere, keep some private) | nfs-kernel-server 1:2.8.3-1, davfs2 1.7.1-1, sshfs 3.7.3, autofs 5.1.9, gocryptfs 2.5.1-2, exfat-fuse 1.4.0, hfsplus 1.0.4, plocate 1.1.23-1, recollcmd 1.43.0-1 | 14.5 MB | nfs-utils GPL-2+ (RPC code BSD); davfs2 GPL-3.0+; gocryptfs MIT; plocate GPL-2/GPL-2+; recoll GPL-2.0+; rest UNVERIFIED | Signed tool pack. Syncthing stays an app container (below). NFS stays off until the owner approves a share, like Samba |

Syncthing: Debian has syncthing 1.29.5 (22.5 MB, MPL-2.0) but our Market app tracks upstream 2.x; forky has 2.1.6. Keep the container, not the Debian package.

## (d) Coming in Debian 14 ("forky") or backports

| Package | trixie | newer | Why it matters |
|---|---|---|---|
| btrfs-progs | 6.14-1 | 7.3-1 (backports and forky) | newer btrfs features and fixes; the base image can take the backport |
| samba | 4.22.11 | 4.24.8 (backports), 4.25.2 (forky) | the box's file sharing; security and SMB feature updates |
| smartmontools | 7.4-3 | 7.5-2 (backports and forky) | newer drive database for new NVMe and SSD models |
| rclone | 1.60.1 | 1.75.2 (forky) | trixie's is three years of cloud-API changes behind; do not ship it as-is |
| syncthing | 1.29.5 | 2.1.6 (forky) | matches the 2.x protocol of our container app |
| borgbackup | 1.4.0-5 | 1.4.6~rc1 (forky) | patch updates (borg 2 is in trixie as `borgbackup2` 2.0.0b19, a beta: avoid) |
| duplicity | 3.0.4 | 3.1.0 (forky) | minor |
| mdadm | 4.4 | 4.6 (forky) | minor |
| nfs-kernel-server | 2.8.3 | 3.2.1 (forky) | nfs-utils major step |
| cryptsetup | 2.7.5 | 2.8.9 (forky) | LUKS fixes; matters for `/data` encryption |
| photorec | (inside testdisk) | separate package in forky, 7.2-2 | no action |
| zfs | 2.3.9 (contrib) | UNVERIFIED (the index shows no zfsutils-linux in forky or backports; an earlier claim of 2.4.4 was not confirmed) | only if ZFS is ever chosen |

restic is not in forky or backports in the index: UNVERIFIED why (possibly removed or renamed). Another reason to keep our own pin.

## (e) Not in Debian 13

| Thing people expect | Status | Native alternative or our path |
|---|---|---|
| kopia (backup with a web UI) | not in trixie, backports or forky | restic (ours) plus our own Backups screen; kopia only as a container if an owner insists |
| bcachefs | not in Debian; bcachefs-tools absent | btrfs. Do not promise bcachefs |
| MinIO and other S3 servers (garage, SeaweedFS) | not in index (only `minio-client` 27 MB, main) | restic-rest-server for box-to-box backups; garage or SeaweedFS as app containers if S3 is needed |
| Nextcloud | not in Debian (only desktop-client bits like `caja-nextcloud`) | `apps/nextcloud` container already exists in our Market |
| File Browser, SFTPGo, wsgidav (a ready WebDAV file server) | not in index | our Files service already speaks WebDAV to Thunar and the desktop; `rclone serve webdav` or the Apache/lighttpd/nginx WebDAV modules exist (`lighttpd-mod-webdav` 1.4.79-2, `libnginx-mod-http-dav-ext` 1:3.0.0-6) if a plain share is wanted |
| bees (btrfs dedupe daemon) | not in index | `duperemove` (Pool and Space kit), run on a schedule |
| VeraCrypt, Cryptomator | not in index | LUKS (cryptsetup) for disks, gocryptfs (MIT) for a private folder |
| fclones (dupe finder) | fclones absent; `czkawka` itself absent, but `czkawka-cli` 8.0.0-2 (13.0 MB) and `czkawka-gui` 8.0.0-2 (16.3 MB) are in main | jdupes, rmlint 2.10.2-0.2, fdupes, czkawka-cli |
| APFS (Mac disks) | `apfs-fuse` absent | `libfsapfs-utils` 20240429-1 (read-only, 1.4 MB); `hfsplus` for older Mac disks |
| tracker-miners (GNOME file indexer) | not in index | plocate (names) and recollcmd (contents); our own search index already covers the Files screen |
| HFS+ format tools | `hfsprogs` is `non-free` | `hfsplus` in main (read/write tools) |

## (f) Name traps

| Name | Looks like | Is actually |
|---|---|---|
| `restic` in Debian | what our agent runs | 0.18.0, older than our pinned 0.19.1; do not apt-install over our binary |
| `borgbackup` vs `borgbackup2` | upgrade | Borg 1.4 (stable) vs 2.0.0 beta 19; incompatible repositories |
| `rclone-browser` | official rclone GUI | a third-party Qt app (0.8 MB), not shipped by rclone |
| `snapper-gui`, `btrfs-assistant` | headless tools | Desktop GUIs (Qt/GTK); not for the image |
| `zfs-fuse` (main) vs `zfsutils-linux` (contrib) | same ZFS | zfs-fuse 0.7.0 is an abandoned old userspace ZFS; do not use. Real OpenZFS is contrib |
| `p7zip`, `p7zip-full` | the 7-zip tool | empty transitional packages; the real one is `7zip`. `7zip-rar` is `non-free` |
| `samba-vfs-modules` | extra modules | transitional, empty (0.07 MB); the modules are in `samba` |
| `sambamba` | Samba tool | a DNA-sequencing tool (SAM/BAM), unrelated |
| `garagemq` | Garage S3 store | an AMQP message broker |
| `smartd` | its own package | does not exist; smartd is inside `smartmontools` |
| `badblocks` | its own package | does not exist; it ships in `e2fsprogs` |
| `unar` | 7-zip | The Unarchiver, LGPL-2.1+, reads rar and old Mac formats; a different tool |
| `ceph`, `glusterfs-server`, `moosefs-*` | simple NAS | cluster storage for many machines; far too heavy for one home box |

## (g) Licence flags

| Item | Flag |
|---|---|
| **ZFS** (`zfsutils-linux`, `zfs-dkms`, `contrib`) | CDDL-1.0, not GPL-compatible for the kernel module. Debian builds it on the user's machine with DKMS to stay legal. Shipping it prebuilt inside our image is a legal question, not just a technical one. Keep it off the base image; if wanted, offer as an owner-installed pack. 1.85 MB tools plus 18.2 MB module source |
| `non-free` items | `7zip-rar`, `p7zip-rar` (unRAR licence), `hfsprogs`, `caja-dropbox`. Do not ship; use `unar` (LGPL) to read RAR |
| **AGPL** | none among the storage packages we recommend (no AGPL line in the Debian copyright files we read). restic itself is BSD-2-clause, but Debian's file also lists OFL-1.1 and GPL-3+ for some bundled parts; check those before redistributing our own pinned binary |
| **Copyleft that matters** | Samba (GPL-3.0+), btrbk, borgmatic, davfs2, snapraid (GPL-3.0+): fine as separate programs we call, never link into our Go or Python code (this is the D-017 reasoning) |
| Permissive | restic BSD-2-clause, borgbackup BSD-3-clause, rclone MIT, gocryptfs MIT, jdupes MIT, mergerfs ISC, syncthing MPL-2.0 (file-level copyleft: fine if we do not modify it) |
| Patent-encumbered codecs | none in this area. Archive formats here are all open |
| Research-only model licences | not applicable to this area |
| UNVERIFIED licences | duf, sshfs, autofs, hfsplus, exfat-fuse; check before listing in a published licence table |

## (h) How it plugs into OneMind

| Package or kit | Existing OneMind feature | Front-end need |
|---|---|---|
| gddrescue, testdisk, par2, hdparm, compsize | Storage screen and `storage_care.py`; rescue console | Storage: a "Disk is failing: copy it now" guided flow that picks a source and a target, shows progress from the ddrescue map file, and never overwrites without an approval. Recovery: "Find deleted files" (PhotoRec) writing to a new folder. Storage: show compression savings |
| exfatprogs, ntfs-3g, hfsplus, libfsapfs-utils | Import flow and USB backup destinations (`backup.destination.add`, kind `usb`) | "Format this USB disk" and "Import from a Windows or Mac disk"; format is always owner-approved |
| Backup Choices | Backups screen; destinations `usb, box, rest, s3` | A per-destination "engine" is NOT recommended: keep restic so verified-restore stays one path. These engines are for owners who want an outside tool; export as a standard repository (B-R10) |
| restic-rest-server | Destination kind `rest` and box-to-box append-only | Backups: "Use another OneMind box" |
| rclone | S3-neutral layer for off-site (Backblaze B2, provider-neutral S3, see DECISIONS.md) | Backups: add a cloud destination by picking a provider and typing keys; only after rclone is newer than 1.60 |
| Pool and Space | Storage screen | Storage: "Add a disk" (btrfs add-device), "Find duplicates" (jdupes, report only), "Save space" (duperemove, approved) |
| nfs-kernel-server, davfs2, sshfs | File sharing screen (D-017 Samba) | File sharing: an NFS tab next to SMB, same guardrails: LAN and mesh only, no guest, owner approval, AI cannot request |
| gocryptfs | Files | Files: "Private vault" folder, unlocked with a passkey or key |
| plocate, recollcmd | Files search (`search/providers.py`) | Files search: "Search inside documents" toggle |
| Syncthing | `apps/syncthing` | Files: a "Sync with my other devices" card that deep-links to the app |

## (i) Five ordered next steps

1. **Add the eight base packages in (b)** to `debian-common.txt`; verify with first-boot check F13 and measure the image growth (expect about 4.5 MB).
2. **Rescue and Recovery flow:** put gddrescue and testdisk in the rescue system (Lane S) and write the Storage "disk is failing" screen spec; one Codex agent, one PR, a test that runs ddrescue between two loop files.
3. **Fix the rclone question:** decide the off-site path before shipping rclone. Either rebuild Debian's forky 1.75.2 source for trixie, or use restic's own S3 backend (already used by us) and skip rclone in the base.
4. **Backport pull:** take btrfs-progs 7.3, smartmontools 7.5 and samba 4.24 from trixie-backports after a lab-ring boot test; keep Samba on the one that ships security fixes.
5. **Signed tool packs:** build the Pool and Space and Share kits as systemd-sysext images, with a "Tools" page in Settings to add, update and roll them back. This is also the model for the other areas' kits; ZFS stays out until legal review.

Checked against the Debian 13 index: 66 packages checked, 9 corrected.
