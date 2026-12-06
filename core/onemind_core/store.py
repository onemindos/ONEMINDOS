# SPDX-License-Identifier: Apache-2.0
"""Feature tables on the shared ledger database, and their versioned upgrade steps.

How a feature stores data (docs/leap/core/PLUMBING.md §3):

1. Declare its tables on the shared `ledger.Base` in its own module, named `<feature>_<thing>`.
2. Create `SCHEMA = FeatureSchema("<feature>")` there. Version 1 is the shape `create_all` builds.
3. Write a repository class that subclasses `SqlRepository` and takes the `Database`.
4. To change a table that has shipped: change the model AND add `@SCHEMA.step(n)` (n = 2, 3, ...)
   that brings an existing database from n-1 to n. Steps never edit another feature's tables.
   Steps are additive only: add tables, columns and indexes and fill them; never DROP or RENAME in
   the release whose code stops using them (one release later at the earliest, with a written
   `# additive-exception: <reason>`). Checked by scripts/check-additive-migrations.py
   (test/unit/test_additive_migrations.py).

`migrate(engine)` runs at gateway start: `create_all` (new tables appear at their current shape),
then, per feature, either stamps a feature seen for the first time at its head version (its
tables were just created at that shape) or runs its pending steps in order, one transaction each.

Why not Alembic: one global revision chain means five parallel streams each adding "the next
revision" collide on every merge. Per-feature chains never collide, and need no new dependency.

Going back after an upgrade (final review 2, C-02). An OS update can migrate the database
forward and then roll back: the health gate turns the new slot away, or the owner goes back.
The older gateway then finds a schema newer than it knows and cannot run on it. So, on a
SQLite database file (the image's), `migrate` keeps a local copy of the database exactly as it
was before it runs any upgrade step, in `schema-backups/` next to the file (no backup
destination needed). A gateway that later finds a newer schema restores the newest copy it can
run on, keeps the newer database beside it (`newer-*.db`, nothing is deleted) and records that
in the audit log. What changed after the upgrade (new records, revocations, settings) is undone
by that restore; the newer file still holds it. With no usable copy, or on PostgreSQL, the
gateway refuses to start, as before, and never touches the newer database.
Since 2026-12-06 an automatic rollback by the health gate also puts the whole data subvolume back
as it was before the update (internal/datasnap), so this copy is mainly what an owner's go-back
after a commit relies on.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import DateTime, Integer, String, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import Mapped, mapped_column, sessionmaker

from .ledger import Base

log = logging.getLogger("onemind.store")

FEATURE_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")

Step = Callable[[Connection], None]


class SchemaVersionRow(Base):
    """One row per feature: the version its tables are at in this database."""

    __tablename__ = "schema_versions"
    feature: Mapped[str] = mapped_column(String(40), primary_key=True)
    version: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FeatureSchema:
    """A feature's schema version chain. Version 1 is the baseline create_all builds."""

    def __init__(self, feature: str, *, register: bool = True):
        if not FEATURE_RE.match(feature):
            raise ValueError(f"feature name {feature!r} must match {FEATURE_RE.pattern}")
        self.feature = feature
        self.steps: dict[int, tuple[str, Step]] = {}
        if register:
            _register(self)

    @property
    def head(self) -> int:
        return max(self.steps, default=1)

    def step(self, version: int, description: str = "") -> Callable[[Step], Step]:
        """Register the upgrade from version-1 to version. Versions start at 2 and have no gaps."""

        def deco(fn: Step) -> Step:
            if version < 2:
                raise ValueError("version 1 is the create_all baseline; steps start at 2")
            if version in self.steps:
                raise ValueError(f"{self.feature}: step {version} registered twice")
            self.steps[version] = (description or fn.__name__, fn)
            return fn

        return deco

    def check(self) -> None:
        missing = [v for v in range(2, self.head + 1) if v not in self.steps]
        if missing:
            raise ValueError(f"{self.feature}: missing upgrade steps {missing}")


_SCHEMAS: dict[str, FeatureSchema] = {}


def _register(schema: FeatureSchema) -> None:
    if schema.feature in _SCHEMAS and _SCHEMAS[schema.feature] is not schema:
        raise ValueError(f"feature schema {schema.feature!r} registered twice")
    _SCHEMAS[schema.feature] = schema


def registered_schemas() -> list[FeatureSchema]:
    return [_SCHEMAS[k] for k in sorted(_SCHEMAS)]


# The tables ledger.py has always had (actions, app_states, agent_tokens) are feature "core", v1.
CORE_SCHEMA = FeatureSchema("core")


@CORE_SCHEMA.step(2, "app lifecycle: plan, plan_sha256, progress and risk on actions (app_runtime is a new table)")
def _core_v2(conn: Connection) -> None:
    from sqlalchemy import inspect, text

    have = {c["name"] for c in inspect(conn).get_columns("actions")}
    for name, ddl in (("plan", "JSON"), ("plan_sha256", "VARCHAR(80)"), ("progress", "JSON"), ("risk", "VARCHAR(16)")):
        if name not in have:
            conn.execute(text(f"ALTER TABLE actions ADD COLUMN {name} {ddl}"))


@CORE_SCHEMA.step(3, "durable approval attribution; historical approvals remain unknown")
def _core_v3(conn: Connection) -> None:
    from sqlalchemy import inspect, text

    if "approved_by" not in {c["name"] for c in inspect(conn).get_columns("actions")}:
        conn.execute(text("ALTER TABLE actions ADD COLUMN approved_by VARCHAR(200)"))


@CORE_SCHEMA.step(4, "index actions.created_at, so the agent budget reads only its 24-hour window")
def _core_v4(conn: Connection) -> None:
    from sqlalchemy import inspect, text

    if not any(ix["column_names"] == ["created_at"] for ix in inspect(conn).get_indexes("actions")):
        conn.execute(text("CREATE INDEX ix_actions_created_at ON actions (created_at)"))


SCHEMA_BACKUP_DIR = "schema-backups"
KEEP_SCHEMA_BACKUPS = 3  # per kind (before-*, newer-*): enough for an update, a go-back and one more try


def _sqlite_file(engine: Engine) -> Path | None:
    """The database file behind a SQLite engine, or None (PostgreSQL, in-memory, URI forms)."""
    db = engine.url.database if engine.dialect.name == "sqlite" else None
    if not db or db == ":memory:" or db.startswith("file:"):
        return None
    return Path(db)


def _file_versions(conn: sqlite3.Connection) -> dict[str, int]:
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_versions'").fetchone():
        return {}
    return {str(f): int(v) for f, v in conn.execute("SELECT feature, version FROM schema_versions")}


def _fresh(folder: Path, prefix: str, now: datetime) -> Path:
    """folder/<prefix><UTC time>.db, never an existing file (names sort oldest to newest)."""
    stamp, n = now.astimezone(UTC).strftime("%Y%m%dT%H%M%S%fZ"), 0
    while (dst := folder / f"{prefix}{stamp}{'_%d' % n if n else ''}.db").exists():
        n += 1
    return dst


def _sqlite_copy(src: Path, dst: Path) -> None:
    """An online, consistent copy of src (SQLite's backup API reads through the WAL) written to dst
    durably: a temporary file, fsync, rename, fsync of the folder. The copy uses a rollback journal,
    so it opens read-only without -wal/-shm files."""
    tmp = dst.with_name(dst.name + ".partial")
    tmp.unlink(missing_ok=True)
    s = sqlite3.connect(src)  # read-write open: a read-only one cannot always open a WAL database
    d = sqlite3.connect(tmp)
    try:
        s.backup(d)
        d.execute("PRAGMA journal_mode=DELETE")
    finally:
        d.close()
        s.close()
    os.chmod(tmp, 0o600)
    with open(tmp, "rb") as f:
        os.fsync(f.fileno())
    os.replace(tmp, dst)
    fd = os.open(dst.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _prune(folder: Path, prefix: str) -> None:
    for old in sorted(folder.glob(prefix + "*.db"), reverse=True)[KEEP_SCHEMA_BACKUPS:]:
        old.unlink(missing_ok=True)


def _keep_copy_before_steps(path: Path, schemas: list[FeatureSchema], now: datetime) -> None:
    """Before any upgrade step runs, keep the database as this older schema left it."""
    conn = sqlite3.connect(path)
    try:
        have = _file_versions(conn)
    finally:
        conn.close()
    pending = sorted(s.feature for s in schemas if s.feature in have and have[s.feature] < s.head)
    if not pending:
        return
    folder = path.parent / SCHEMA_BACKUP_DIR
    try:
        folder.mkdir(mode=0o700, exist_ok=True)
        dst = _fresh(folder, "before-", now)
        _sqlite_copy(path, dst)
        _prune(folder, "before-")
        log.info("kept the database as it was before upgrading %s: %s", ", ".join(pending), dst)
    except (OSError, sqlite3.Error) as exc:
        # Refusing to upgrade here would leave the box with no gateway on the new release, which the
        # health gate does not catch. Upgrading without the copy is what happened before this copy existed.
        log.error("could not keep a copy of the database before upgrading %s (%s); going back to an older "
                  "release will need a restore from backup", ", ".join(pending), exc)


def _restore_if_newer(path: Path, engine: Engine, schemas: list[FeatureSchema], now: datetime,
                      on_restore: Callable[[dict], None] | None) -> None:
    """This gateway is older than its database (an update rolled back): restore the newest copy kept
    before the upgrade that this gateway can run on. Without one, do nothing: migrate() refuses."""
    heads = {s.feature: s.head for s in schemas}
    conn = sqlite3.connect(path)
    try:
        live = _file_versions(conn)
    finally:
        conn.close()
    newer = {f: v for f, v in live.items() if f in heads and v > heads[f]}
    if not newer:
        return
    folder = path.parent / SCHEMA_BACKUP_DIR
    for copy in sorted(folder.glob("before-*.db"), reverse=True):
        try:
            c = sqlite3.connect(f"file:{copy}?mode=ro", uri=True)
            try:
                if c.execute("PRAGMA quick_check").fetchone() != ("ok",):
                    continue
                theirs = _file_versions(c)
            finally:
                c.close()
        except sqlite3.Error:
            continue
        if not theirs or any(v > heads[f] for f, v in theirs.items() if f in heads):
            continue
        engine.dispose()  # no pooled connection may hold the old pages while they are replaced
        kept = _fresh(folder, "newer-", now)
        _sqlite_copy(path, kept)
        src = sqlite3.connect(f"file:{copy}?mode=ro", uri=True)
        dst = sqlite3.connect(path)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        _prune(folder, "newer-")
        note = {"at": now.astimezone(UTC).isoformat(), "restored_from": copy.name, "kept_newer_as": kept.name,
                "newer_versions": newer, "restored_versions": {f: v for f, v in theirs.items() if f in heads}}
        tmp = folder / "last-restore.json.partial"
        tmp.write_text(json.dumps(note, indent=1, sort_keys=True) + "\n")
        os.replace(tmp, folder / "last-restore.json")
        log.warning("the database was newer than this gateway (%s): restored %s, the copy kept before that "
                    "upgrade; the newer database is kept as %s. Changes made after the upgrade are not in "
                    "the restored database.", newer, copy, kept)
        if on_restore is not None:
            on_restore(note)
        return


def migrate(engine: Engine, schemas: Iterable[FeatureSchema] | None = None, now: datetime | None = None,
            on_restore: Callable[[dict], None] | None = None) -> dict[str, int]:
    """Create missing tables, then bring each feature to its head version. Returns feature -> version.

    On a SQLite file it first restores a pre-upgrade copy when the database is newer than this
    gateway, and keeps such a copy before running any step (module docstring). on_restore gets a
    short note when a restore happened (the gateway writes it to the audit log)."""
    schemas = registered_schemas() if schemas is None else list(schemas)
    now = now or datetime.now(UTC)
    path = _sqlite_file(engine)
    if path is not None and path.is_file():
        _restore_if_newer(path, engine, schemas, now, on_restore)
        _keep_copy_before_steps(path, schemas, now)
    Base.metadata.create_all(engine)
    result: dict[str, int] = {}
    for schema in schemas:
        schema.check()
        with engine.begin() as conn:
            current = conn.execute(
                select(SchemaVersionRow.version).where(SchemaVersionRow.feature == schema.feature)
            ).scalar()
            if current is None:  # first time: create_all just built its tables at the head shape
                conn.execute(_insert(engine)(SchemaVersionRow).values(
                    feature=schema.feature, version=schema.head, updated_at=now
                ).on_conflict_do_nothing(index_elements=[SchemaVersionRow.feature]))
                result[schema.feature] = schema.head
                continue
        if current > schema.head:
            raise RuntimeError(
                f"database has {schema.feature} schema v{current}, this gateway knows only v{schema.head}"
                " (downgrade is not supported, and no copy kept before that upgrade fits this gateway;"
                f" restore the database from before the upgrade, see {SCHEMA_BACKUP_DIR}/ next to it)"
            )
        for version in range(current + 1, schema.head + 1):
            description, fn = schema.steps[version]
            log.info("upgrading %s schema to v%d: %s", schema.feature, version, description)
            with engine.begin() as conn:  # the step and its version bump commit together, or neither
                fn(conn)
                conn.execute(
                    SchemaVersionRow.__table__.update()
                    .where(SchemaVersionRow.feature == schema.feature)
                    .values(version=version, updated_at=now)
                )
        result[schema.feature] = schema.head
    return result


def _insert(engine: Engine):
    return (postgresql if engine.dialect.name == "postgresql" else sqlite).insert


class Database:
    """The ledger engine plus a session factory, shared by every feature repository."""

    def __init__(self, engine: Engine):
        self.engine = engine
        self.session = sessionmaker(engine, expire_on_commit=False)

    def insert(self):
        """Dialect insert with on_conflict_do_*; read the outcome with RETURNING (psycopg 3 rowcount is -1)."""
        return _insert(self.engine)


class SqlRepository:
    """Base class for a feature repository: `self.db.session.begin()` for writes, `self.db.session()` for reads."""

    def __init__(self, db: Database):
        self.db = db
