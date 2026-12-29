# SPDX-License-Identifier: Apache-2.0
"""Track only SQLite files exclusively created for an isolated pytest pilot.

PYTEST_DONT_REWRITE
"""

import os
import re
import stat
import tempfile
from pathlib import Path

import pytest

TRANSFER = "onemind_sqlite_scratch"
ALLOCATIONS = pytest.StashKey()
MAX_RECORDS = 8192
PHASES = ("setup", "call", "teardown")


def identity(info):
    # After the creation descriptor closes, platforms without birth time
    # cannot distinguish all inode reuses. They keep every candidate.
    return [info.st_dev, info.st_ino, getattr(info, "st_birthtime", None)]


def owned(info, kind, mode):
    return kind(info.st_mode) and stat.S_IMODE(info.st_mode) == mode and info.st_uid == os.getuid()


class Allocations:
    def __init__(self, root):
        self.root = root
        self.root_identity = identity(root.lstat())
        self.records = []

    def create(self, nodeid, fallback):
        if len(self.records) >= MAX_RECORDS:
            return fallback
        folder = Path(tempfile.mkdtemp(prefix="db-", dir=self.root))
        path = folder / "database.sqlite"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            self.records.append([nodeid, folder.name, identity(folder.lstat()), identity(os.fstat(fd))])
        finally:
            os.close(fd)
        return path

    def verify(self, records, owner, outcomes):
        if (
            len(records) > MAX_RECORDS or None in self.root_identity
            or self.root.resolve(strict=True) != self.root
            or identity(self.root.lstat()) != self.root_identity
            or not owned(self.root.lstat(), stat.S_ISDIR, 0o700)
        ):
            return []
        names = set()
        candidates = []
        for record in records:
            if not isinstance(record, list) or len(record) != 4:
                return []
            nodeid, name, directory_id, file_id = record
            if not isinstance(nodeid, str) or not isinstance(name, str) or not re.fullmatch(r"db-[a-z0-9_]{8}", name):
                return []
            if name in names:
                return []
            names.add(name)
            if all(outcomes.get((owner, nodeid, phase)) for phase in PHASES):
                candidate = self.inspect(name, directory_id, file_id)
                if candidate is not None:
                    candidates.append({"owner": owner, "nodeid": nodeid, **candidate})
        return candidates

    def inspect(self, name, directory_id, file_id):
        folder = self.root / name
        path = folder / "database.sqlite"
        try:
            directory = folder.lstat()
            if not owned(directory, stat.S_ISDIR, 0o700) or identity(directory) != directory_id:
                return None
            with os.scandir(folder) as entries:
                first = next(entries, None)
                if first is None or first.name != path.name or next(entries, None) is not None:
                    return None
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            try:
                info = os.fstat(fd)
                if (
                    owned(info, stat.S_ISREG, 0o600) and info.st_nlink == 1
                    and identity(info) == file_id and os.path.samestat(info, path.lstat())
                    and identity(folder.lstat()) == directory_id
                ):
                    return {"folder": str(folder), "bytes": info.st_size}
            finally:
                os.close(fd)
        except OSError:
            return None
        return None


def database(request, fallback):
    scope = request.config.stash.get(ALLOCATIONS, None)
    return scope.create(request.node.nodeid, fallback) if scope is not None else fallback


def pytest_configure(config):
    if parent := getattr(config, "workerinput", {}).get(TRANSFER):
        config.stash[ALLOCATIONS] = Allocations(Path(parent))


def pytest_sessionfinish(session):
    config = session.config
    if hasattr(config, "workeroutput"):
        if scope := config.stash.get(ALLOCATIONS, None):
            config.workeroutput[TRANSFER] = scope.records
