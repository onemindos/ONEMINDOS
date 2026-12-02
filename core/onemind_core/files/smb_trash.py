# SPDX-License-Identifier: Apache-2.0
"""Files retained by Samba's recycle module, read directly from its private tree."""

import hashlib
import os
import stat
from contextlib import contextmanager
from datetime import UTC, datetime

from . import paths
from .errors import FilesError, not_found
from .store import TrashRow

PREFIX = "smb_"


@contextmanager
def home(root, space: str | None):
    if space is None:
        yield None
        return
    try:
        base = os.open(root, paths.O_DIR)
    except (FileNotFoundError, NotADirectoryError):
        yield None
        return
    except OSError as exc:
        raise paths.os_error(exc) from None
    try:
        try:
            tree = paths.open_dir(base, (".system", "trash", ".smb", space))
        except FilesError as exc:
            if exc.status == 404 or exc.reason in ("symlink", "not_a_folder"):
                yield None
                return
            raise
        try:
            yield tree
        finally:
            os.close(tree)
    finally:
        os.close(base)


def _record(owner: str, parts: tuple[str, ...], st: os.stat_result) -> TrashRow | None:
    if not stat.S_ISREG(st.st_mode):
        return None
    path = paths.join(parts)
    try:
        paths.split_path(path)
    except paths.PathRefused:
        return None
    # Replacing a recycled path with a fresh deletion invalidates the old handle.
    key = f"{owner}\0{path}\0{st.st_dev}:{st.st_ino}:{st.st_ctime_ns}".encode()
    return TrashRow(id=PREFIX + hashlib.sha256(key).hexdigest()[:32], person_id=owner,
                    root=f"home:{owner}", path=path, kind="file", size_bytes=st.st_size,
                    trashed_at=datetime.fromtimestamp(st.st_ctime, UTC), trashed_by=owner)


def items(tree: int, owner: str) -> list[TrashRow]:
    rows = []
    for top, _dirs, files, parent in os.fwalk(".", dir_fd=tree, follow_symlinks=False):
        parts = tuple(top.split("/")[1:])
        for name in files:
            try:
                st = os.stat(name, dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                continue  # restored or expired since the scan started
            if row := _record(owner, parts + (name,), st):
                rows.append(row)
    return rows


@contextmanager
def source(tree: int, row: TrashRow):
    parts = paths.split_path(row.path)
    with paths.dir_at(tree, parts[:-1]) as parent:
        name = parts[-1]
        st = paths.lstat_at(parent, name)
        current = _record(row.person_id, parts, st)
        if current is None or current.id != row.id:
            raise not_found("no such item in your trash")
        yield parent, name, st
