# SPDX-License-Identifier: Apache-2.0
"""Private, portable JSON revisions. The file is authoritative; search is a rebuildable index."""

import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from fcntl import LOCK_EX, flock
from functools import lru_cache
from importlib import import_module
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated, Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import ConfigDict, Field, StringConstraints

from ..auth import Principal
from ..errors import ApiError
from ..jsonbody import JsonBody
from ..sections import config_section
from . import BuiltinAppEntry, Role

SmallText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
LinkID = Annotated[str, StringConstraints(min_length=1, max_length=100)]


@config_section("builtin_records")
@dataclass(frozen=True)
class RecordSettings:
    root: Path | None = None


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


class RecordUpdate(RecordInput):
    version: int = Field(ge=1, strict=True)


class BuiltinRecord(RecordInput):
    id: UUID
    author: str
    created_at: datetime
    updated_at: datetime
    version: int
    deleted: bool = False


class CreateRecordRequest(JsonBody):
    change: Literal["create"]
    record: RecordInput


class UpdateRecordRequest(JsonBody):
    change: Literal["update"]
    record_id: UUID
    record: RecordUpdate


class DeleteRecordRequest(JsonBody):
    change: Literal["delete"]
    record_id: UUID
    version: int = Field(ge=1, strict=True)


RecordChange = Annotated[CreateRecordRequest | UpdateRecordRequest | DeleteRecordRequest, Field(discriminator="change")]


def missing() -> ApiError:
    return ApiError(404, "not_found", "no such built-in app record")


def may_read(p: Principal, record: BuiltinRecord) -> bool:
    if p.kind == "agent":
        return p.id in record.shared_agents
    return p.kind == "person" and (p.id == record.author or p.role in record.shared_roles)


@lru_cache(maxsize=None)
def _extension(app_id: str):
    name = f"{__package__}.{app_id}.record"
    try:
        return import_module(name)
    except ModuleNotFoundError as exc:
        if exc.name not in (name, name.rsplit(".", 1)[0]):
            raise
        return None


def managed_records(app: BuiltinAppEntry) -> bool:
    return getattr(_extension(app.id), "READ_ONLY", False)


def record_events(app: BuiltinAppEntry) -> tuple[str, ...]:
    return getattr(_extension(app.id), "EVENTS", ("created", "updated", "deleted"))


def private_records(app: BuiltinAppEntry) -> bool:
    return getattr(_extension(app.id), "PRIVATE", False)


def author_only(app: BuiltinAppEntry, rows: list[BuiltinRecord]) -> bool:
    # A later edit cannot make a private revision shareable by removing its tag.
    check = getattr(_extension(app.id), "author_only", None)
    return check is not None and any(check(row) for row in rows)


def validate_record(app: BuiltinAppEntry, record: RecordInput) -> None:
    if record.kind not in app.kinds:
        raise ApiError(422, "conflict", "record kind is not in this app's manifest")
    extension = _extension(app.id)
    if validator := getattr(extension, "validate_input", None):
        validator(record)
    elif validator := getattr(extension, "validate_body", None):
        validator(record.body)


def searchable_body(app_id: str, body: str) -> str:
    formatter = getattr(_extension(app_id), "search_body", None)
    return formatter(body) if formatter else body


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
                fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
        finally:
            pending.unlink(missing_ok=True)


class Records:
    def __init__(self, root: Path, gw):
        self.root = root
        self.gw = gw

    def app_dir(self, app: BuiltinAppEntry) -> Path:
        return self.root / app.id

    @staticmethod
    def id_for_create(app: BuiltinAppEntry, p: Principal, key: str) -> UUID:
        return uuid5(NAMESPACE_URL, json.dumps([app.id, p.id, key]))

    def available(self) -> None:
        try:
            self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        except OSError:
            raise ApiError(503, "unavailable", "built-in app storage is unavailable", reason="storage_unavailable") from None
        if self.root.is_symlink():
            raise ApiError(503, "unavailable", "built-in app storage is unavailable", reason="storage_unavailable")

    @contextmanager
    def locked(self, app: BuiltinAppEntry) -> Iterator[None]:
        self.available()
        folder = self.app_dir(app)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(folder / ".write-lock", os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        try:
            flock(fd, LOCK_EX)
            yield
        finally:
            os.close(fd)

    def path(self, app: BuiltinAppEntry, id: UUID | str) -> Path:
        suffix = getattr(_extension(app.id), "STORAGE_SUFFIX", ".json")
        return self.app_dir(app) / f"{id}{suffix}"

    def paths(self, app: BuiltinAppEntry) -> list[Path]:
        self.available()
        suffix = self.path(app, "record").suffix
        folder = self.app_dir(app)
        paths = {path.stem: path for path in folder.glob("[0-9a-f]*.json")}
        if suffix != ".json":
            paths.update((path.stem, path) for path in folder.glob(f"[0-9a-f]*{suffix}"))
        return [paths[key] for key in sorted(paths)]

    def revisions(self, path: Path) -> list[BuiltinRecord]:
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        except FileNotFoundError:
            return []
        with os.fdopen(fd, encoding="utf-8", newline="") as stream:
            if path.suffix != ".json":
                return _extension(path.parent.name).decode_revisions(stream.read())
            return [BuiltinRecord.model_validate(row) for row in json.load(stream)]

    def read_revisions(self, path: Path) -> list[BuiltinRecord]:
        rows = self.revisions(path)
        if rows or path.suffix == ".json":
            return rows
        # A concurrent first Markdown write may already have removed the old JSON.
        return self.revisions(path.with_suffix(".json")) or self.revisions(path)

    def current(self, app: BuiltinAppEntry, id: UUID, p: Principal) -> BuiltinRecord:
        history = self.history(app, id, p)
        if history[-1].deleted:
            raise missing()
        return history[-1]

    def history(self, app: BuiltinAppEntry, id: UUID, p: Principal) -> list[BuiltinRecord]:
        self.available()
        rows = self.read_revisions(self.path(app, id))
        if not rows or not may_read(p, rows[-1]):
            raise missing()
        if p.kind == "person" and p.id == rows[-1].author:
            return rows
        if rows[-1].deleted or author_only(app, rows):
            raise missing()
        return [row for row in rows if may_read(p, row)]

    def list(self, app: BuiltinAppEntry, p: Principal, q: str, after: str, *,
             place_id: str | None = None, tag: str | None = None) -> Iterator[BuiltinRecord]:
        terms = q.casefold().split()
        for path in self.paths(app):
            if path.stem <= after or not (rows := self.read_revisions(self.path(app, path.stem))):
                continue
            row = rows[-1]
            if row.deleted or not may_read(p, row):
                continue
            if (p.kind != "person" or p.id != row.author) and author_only(app, rows):
                continue
            if place_id is not None and row.place_id != place_id:
                continue
            if tag is not None and all(value.casefold() != tag.casefold() for value in row.tags):
                continue
            content = " ".join([row.title, searchable_body(app.id, row.body), *row.tags]).casefold()
            if all(term in content for term in terms):
                yield row

    @staticmethod
    def create_id(app: BuiltinAppEntry, p: Principal, key: str) -> UUID:
        return uuid5(NAMESPACE_URL, json.dumps([app.id, p.id, key]))

    def change(self, app: BuiltinAppEntry, p: Principal, change: RecordChange, key: str = "", *,
               agent_id: str | None = None) -> tuple[BuiltinRecord, bool]:
        if p.kind != "person" or p.role == "guest":
            raise ApiError(403, "permission_denied", "this principal cannot edit built-in app records")
        create = change.change == "create"
        id = self.id_for_create(app, p, key) if create else change.record_id
        data = change.record.model_dump(exclude={"version"}) if change.change != "delete" else None
        if change.change != "delete":
            validate_record(app, change.record)
        path = self.path(app, id)
        now = self.gw.clock()
        with self.locked(app):
            history = self.read_revisions(path)
            if create:
                if history:
                    original = history[0]
                    if original.author != p.id or original.model_dump(include=set(data)) != data:
                        raise ApiError(409, "conflict", "idempotency key belongs to a different record")
                    return original, False
                row = BuiltinRecord(**data, id=id, author=p.id, created_at=now, updated_at=now, version=1)
            else:
                if not history or history[-1].author != p.id:
                    raise missing()
                current = history[-1]
                if agent_id is not None and (agent_id not in current.shared_agents or author_only(app, history)):
                    raise missing()
                version = change.version if change.change == "delete" else change.record.version
                if current.version != version or current.deleted:
                    raise ApiError(409, "stale_precondition", "record changed; reload it and try again")
                row = current.model_copy(update={**(data or {}), "updated_at": now,
                                                 "version": version + 1, "deleted": change.change == "delete"})
            history.append(row)
            if (row.shared_roles or row.shared_agents) and not row.deleted and author_only(app, history):
                raise ApiError(422, "conflict", "a private record cannot be shared")
            encoder = getattr(_extension(app.id), "encode_revisions", None)
            data = encoder(history) if encoder else json.dumps([r.model_dump(mode="json") for r in history], ensure_ascii=False)
            atomic_write(path, data)
            if encoder:
                path.with_suffix(".json").unlink(missing_ok=True)
            verb = {"create": "created", "update": "updated", "delete": "deleted"}[change.change]
            self.gw.events.publish_event(app.id, verb, {"record_id": str(id), "version": row.version},
                                         principal=p.as_dict(), resource={"kind": "record", "id": str(id)})
            return row, True
