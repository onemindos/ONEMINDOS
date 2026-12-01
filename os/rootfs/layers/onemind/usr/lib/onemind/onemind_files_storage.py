# SPDX-License-Identifier: Apache-2.0
"""Move the appliance Files tree into the existing Snapper subvolume."""

from __future__ import annotations

import fcntl
import os
from pathlib import Path
import shutil
import stat
import subprocess

from onemind_k3s_state import atomic_write

JOURNAL_NAME = ".files-storage-migration"
WORK_NAME = ".onemind-files-migration"
SLOT_MARKER = "/usr/lib/onemind/files-storage-layout"
BIND_UNIT = "data-onemind-files.mount"
WRITERS = ("onemind-gateway.service", "onemind-smb.service", "onemindd.service")


def _real_directory(path: Path, *, private: bool = False) -> None:
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise RuntimeError(f"expected a real directory at {path}")
    if private and (info.st_uid != os.geteuid() or info.st_mode & 0o022):
        raise RuntimeError(f"expected a system-owned directory at {path}")


def _storage_is_mounted(storage: Path) -> bool:
    if not storage.is_dir():
        return False
    _real_directory(storage, private=True)
    found = subprocess.run(
        ["findmnt", "-n", "-o", "FSTYPE,FSROOT", "--mountpoint", str(storage)],
        capture_output=True, text=True, check=False,
    )
    return found.returncode == 0 and found.stdout.split() == ["btrfs", "/@storage"]


def _host_bind_is_mounted(storage: Path, legacy: Path) -> bool:
    def mount_info(path: Path) -> list[str]:
        found = subprocess.run(
            ["findmnt", "--task", "1", "-n", "-o", "MAJ:MIN,FSTYPE,FSROOT", "--mountpoint", str(path)],
            capture_output=True, text=True, check=False,
        )
        return found.stdout.split() if found.returncode == 0 else []

    source = mount_info(storage)
    return (len(source) == 3 and source[1:] == ["btrfs", "/@storage"]
            and mount_info(legacy) == [source[0], "btrfs", "/@storage/files"])


def _rollback_slot_supports_migration(*, fresh: bool) -> bool:
    # Older slots cannot recreate the bind mount. Read the inactive ext4 slot
    # directly, even if it has never booted. A fresh install can use storage
    # immediately when its other slot is still blank.
    cmdline = Path("/proc/cmdline").read_text().split()
    if "rauc.slot=A" in cmdline:
        other = "b"
    elif "rauc.slot=B" in cmdline:
        other = "a"
    else:
        return False
    device = f"/dev/disk/by-partlabel/onemind-system-{other}"
    if fresh:
        with open(device, "rb") as slot:
            slot.seek(1024)
            if slot.read(1024) == bytes(1024):
                return True
    found = subprocess.run(
        ["debugfs", "-R", f"cat {SLOT_MARKER}", device],
        capture_output=True, text=True, check=False,
    )
    return found.returncode == 0 and found.stdout.splitlines()[-1:] == ["files-storage-v1"]


def _writers_are_stopped() -> bool:
    # After=firstboot orders normal boot. Refuse a manual firstboot restart if
    # a gateway, SMB server or restore is already active. Queued starts have PID 0.
    status = subprocess.run(
        ["systemctl", "show", "--value", "-p", "MainPID", *WRITERS],
        capture_output=True, text=True, check=True,
    )
    return status.stdout.split() == ["0"] * len(WRITERS)


def _matches(source: Path, candidate: Path) -> bool:
    # A dry run with checksums compares all file contents and metadata, and
    # detects extra entries. Archive mode compares links without following them.
    differences = subprocess.run(
        ["rsync", "-aHAXnci", "--numeric-ids", "--delete", "--", f"{source}/", f"{candidate}/"],
        capture_output=True, check=True,
    )
    return not differences.stdout


def _sync(path: Path) -> None:
    # GNU sync -f calls syncfs, including on Linux filesystems with delayed writes.
    subprocess.run(["sync", "-f", str(path)], check=True)


def committed(legacy: Path) -> bool:
    journal = legacy.parent / JOURNAL_NAME
    try:
        stub = (journal / "stub-inode").read_text()
        return str((journal / "original").lstat().st_ino) != stub
    except FileNotFoundError:
        return False


def prepare(legacy: Path, storage: Path, log, *, ids: tuple[int, int] | None = None) -> bool:
    """Return true when the canonical tree is available through the host bind."""
    _real_directory(legacy.parent, private=True)
    if legacy.is_symlink():
        raise RuntimeError("unexpected symlink at the Files root")
    if not _storage_is_mounted(storage):
        if committed(legacy):
            raise RuntimeError("the Files storage subvolume is not mounted")
        return False  # Ext4 boards have no @storage or local Snapper history.

    live = storage / "files"
    journal = legacy.parent / JOURNAL_NAME
    if not committed(legacy):
        # The health gate needs onemindd, which starts after firstboot. Do the
        # potentially long comparison on a later boot of the committed slot.
        if (legacy.parent / "pending").exists():
            log("Files migration waits for a boot outside the RAUC update trial")
            return False
        if not _rollback_slot_supports_migration(fresh=not legacy.exists()):
            log("Files migration waits until its rollback slot supports the storage layout")
            return False
    journal.mkdir(mode=0o700, exist_ok=True)
    _real_directory(journal, private=True)
    if journal.stat().st_mode & 0o077:
        raise RuntimeError("the Files migration journal must be root-only")

    descriptor = os.open(journal, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        if not committed(legacy):
            if not _writers_are_stopped():
                raise RuntimeError("Files migration needs the gateway, Samba and backup agent stopped")
            legacy.mkdir(mode=0o750, exist_ok=True)
            _real_directory(legacy)
            _copy_and_switch(legacy, storage, live, journal)
        _real_directory(live)
        host_mounted = _host_bind_is_mounted(storage, legacy)
        if not host_mounted:
            _real_directory(legacy, private=True)
            if str(legacy.stat().st_ino) != (journal / "stub-inode").read_text() or any(legacy.iterdir()):
                raise RuntimeError("the Files mount point is not the empty migration stub; both trees were preserved")
        # The service is sandboxed. Change the real directory before PID 1
        # exposes it to other units, and leave the hidden stub root-only.
        if ids is not None:
            os.chown(live, *ids)
        os.chmod(live, 0o750)
        if not host_mounted:
            subprocess.run(["systemctl", "start", BIND_UNIT], check=True)
            if not _host_bind_is_mounted(storage, legacy):
                raise RuntimeError("PID 1 did not publish the Files bind mount")
        return True
    finally:
        os.close(descriptor)


def _copy_and_switch(legacy: Path, storage: Path, live: Path, journal: Path) -> None:
    verified = journal / "verified-inode"
    work = storage / WORK_NAME
    work.mkdir(mode=0o700, exist_ok=True)
    _real_directory(work, private=True)
    candidate = work / "files"
    if os.path.lexists(live):
        # A cut between publication and exchange. The original is still live
        # and could have changed if another boot served it in the meantime.
        _real_directory(live)
        if not verified.is_file() or verified.read_text() != str(live.stat().st_ino):
            raise RuntimeError("the storage Files directory was not published by this migration")
        if not _matches(legacy, live):
            live.rename(candidate)
    if not live.exists():
        if os.path.lexists(candidate):
            _real_directory(candidate)
            shutil.rmtree(candidate)  # a partial, unpublished copy
        subprocess.run(["cp", "-a", "--reflink=always", "--", str(legacy), str(candidate)], check=True)
        if not _matches(legacy, candidate):
            raise RuntimeError("Files migration checksum or metadata verification failed")
        _sync(storage)
        atomic_write(str(verified), str(candidate.stat().st_ino))
        candidate.rename(live)
    work.rmdir()
    _sync(storage)
    retained = journal / "original"
    retained.mkdir(mode=0o700, exist_ok=True)
    _real_directory(retained, private=True)
    if retained.stat().st_mode & 0o077 or any(retained.iterdir()):
        raise RuntimeError("the Files migration mount point is not empty and private")
    atomic_write(str(journal / "stub-inode"), str(retained.stat().st_ino))
    # The mount point lands at the old path and the entire original lands in
    # the root-only journal in one transaction, even if power is cut.
    subprocess.run(["mv", "--exchange", "--no-copy", "-T", "--", str(retained), str(legacy)], check=True)
    _sync(legacy.parent)
