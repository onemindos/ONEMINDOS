# SPDX-License-Identifier: Apache-2.0
"""Where the text of a built-in app's items lies: one file for each item, with all its versions in it.

This is the lowest piece. It knows ids, files and versions, and nothing about who may read, which version is
allowed, in what order a list comes or what "deleted" means: records.py decides all of that and calls only the
functions of RecordStore. An app whose items live somewhere else gets another class with the same functions."""

import json
import os
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from fcntl import LOCK_EX, flock
from functools import lru_cache
from importlib import import_module
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated
from uuid import UUID

from pydantic import ConfigDict, Field, StringConstraints

from ..errors import ApiError
from ..jsonbody import JsonBody
from . import Role

SmallText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
LinkID = Annotated[str, StringConstraints(min_length=1, max_length=100)]

REMOVED = ".removed"           # one empty file for each item deleted for good: its id and nothing else
SIDE_FILES = "attachments"     # an app may keep files beside an item in attachments/<item id>/

# Tells whether a file changed since it was read: every write makes a new file, so the inode changes too.
Stamp = tuple[str, int, int, int, int]


class RecordInput(JsonBody):
    model_config = ConfigDict(extra="forbid")
    kind: SmallText
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    body: str = Field(default="", max_length=65536)
    place_id: LinkID | None = None
    node_id: LinkID | None = None
    tags: list[SmallText] = Field(default_factory=list, max_length=20)
    shared_roles: list[Role] = Field(default_factory=list, max_length=5)
    shared_agents: list[LinkID] = Field(default_factory=list, max_length=20)


class BuiltinRecord(RecordInput):
    id: UUID
    author: str
    created_at: datetime
    updated_at: datetime
    version: int
    deleted: bool = False


@lru_cache(maxsize=None)
def extension(app_id: str):
    """The app's own record.py (its file format, checks and search text), or None."""
    name = f"{__package__}.{app_id}.record"
    try:
        return import_module(name)
    except ModuleNotFoundError as exc:
        if exc.name not in (name, name.rsplit(".", 1)[0]):
            raise
        return None


def sync_folder(folder: Path) -> None:
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_write(path: Path, content: str | bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="wb", dir=path.parent, delete=False) as tmp:
        pending = Path(tmp.name)
        try:
            tmp.write(content.encode() if isinstance(content, str) else content)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.replace(pending, path)
            for directory in (path.parent, path.parent.parent):
                sync_folder(directory)
        finally:
            pending.unlink(missing_ok=True)


class RecordStore:
    def __init__(self, root: Path):
        self.root = root

    def available(self) -> None:
        try:
            self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        except OSError:
            raise ApiError(503, "unavailable", "built-in app storage is unavailable", reason="storage_unavailable") from None
        if self.root.is_symlink():
            raise ApiError(503, "unavailable", "built-in app storage is unavailable", reason="storage_unavailable")

    def folder(self, app_id: str) -> Path:
        return self.root / app_id

    @contextmanager
    def locked(self, app_id: str) -> Iterator[None]:
        """One writer at a time for an app."""
        self.available()
        folder = self.folder(app_id)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(folder / ".write-lock", os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        try:
            flock(fd, LOCK_EX)
            yield
        finally:
            os.close(fd)

    def path(self, app_id: str, id: UUID | str) -> Path:
        return self.folder(app_id) / f"{id}{getattr(extension(app_id), 'STORAGE_SUFFIX', '.json')}"

    def stamps(self, app_id: str) -> dict[str, Stamp]:
        """The id of every item and the stamp of its file. Opens no file."""
        self.available()
        suffix = self.path(app_id, "record").suffix
        out: dict[str, Stamp] = {}
        try:
            entries = list(os.scandir(self.folder(app_id)))
        except FileNotFoundError:
            return out
        for entry in entries:
            id, end = os.path.splitext(entry.name)
            # An app that moved from JSON to its own format may still have an item in the old file; the new one wins.
            if end not in (suffix, ".json") or id[:1] not in tuple("0123456789abcdef") or (end != suffix and id in out):
                continue
            try:
                stat = entry.stat(follow_symlinks=False)
            except FileNotFoundError:
                continue
            out[id] = (entry.name, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size, stat.st_ino)
        return dict(sorted(out.items()))

    def used(self, app_id: str) -> bool:
        """Whether the app holds an item, or held one that was deleted for good."""
        return bool(self.stamps(app_id)) or (self.folder(app_id) / REMOVED).is_dir()

    def _open(self, path: Path) -> list[BuiltinRecord]:
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        except FileNotFoundError:
            return []
        with os.fdopen(fd, encoding="utf-8", newline="") as stream:
            if path.suffix != ".json":
                return extension(path.parent.name).decode_revisions(stream.read())
            return [BuiltinRecord.model_validate(row) for row in json.load(stream)]

    def read(self, app_id: str, id: UUID | str) -> list[BuiltinRecord]:
        """Every version of an item, the oldest first; nothing when there is no such item."""
        path = self.path(app_id, id)
        rows = self._open(path)
        if rows or path.suffix == ".json":
            return rows
        # A concurrent first Markdown write may already have removed the old JSON.
        return self._open(path.with_suffix(".json")) or self._open(path)

    def write(self, app_id: str, id: UUID | str, rows: list[BuiltinRecord]) -> None:
        path = self.path(app_id, id)
        encoder = getattr(extension(app_id), "encode_revisions", None)
        atomic_write(path, encoder(rows) if encoder else
                     json.dumps([row.model_dump(mode="json") for row in rows], ensure_ascii=False))
        if encoder:
            path.with_suffix(".json").unlink(missing_ok=True)

    def remove(self, app_id: str, id: UUID | str) -> None:
        """Take an item, all its versions and the files beside it off the disk. Only its id stays, so that a later
        import or a repeated request does not make it again. The item's own file goes last: after a power cut
        halfway it is still in the list of deleted items and can be deleted again."""
        folder, path = self.folder(app_id), self.path(app_id, id)
        side = folder / SIDE_FILES / str(id)
        if side.is_dir() and not side.is_symlink():
            shutil.rmtree(side)
            sync_folder(side.parent)
        atomic_write(folder / REMOVED / str(id), b"")
        path.unlink(missing_ok=True)
        path.with_suffix(".json").unlink(missing_ok=True)
        sync_folder(folder)

    def removed(self, app_id: str, id: UUID | str) -> bool:
        return (self.folder(app_id) / REMOVED / str(id)).exists()
