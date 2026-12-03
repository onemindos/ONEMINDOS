# SPDX-License-Identifier: Apache-2.0
"""C-02 (final review 2): an update that upgraded the schema, then rolled back, still leaves a
working gateway. The newer release keeps a copy of the database before its first upgrade step;
the older release restores that copy instead of refusing to start, and keeps the newer database."""

from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from onemind_core import ledger
from onemind_core import store as store_module
from onemind_core.app import create_app
from onemind_core.store import CORE_SCHEMA, SCHEMA_BACKUP_DIR, FeatureSchema, migrate, registered_schemas

pytestmark = pytest.mark.skipif(
    "postgresql" in (__import__("os").environ.get("ONEMIND_TEST_DB_URL") or ""),
    reason="the pre-upgrade copy is for the SQLite file the image uses",
)


def release(head: int) -> FeatureSchema:
    """Feature 'rbtest' as one release knows it: v2 adds rb_items.note, v3 adds rb_items.tag."""
    s = FeatureSchema("rbtest", register=False)

    @s.step(2, "add note")
    def _v2(conn):
        conn.execute(text("ALTER TABLE rb_items ADD COLUMN note VARCHAR(40)"))

    if head >= 3:
        @s.step(3, "add tag")
        def _v3(conn):
            conn.execute(text("ALTER TABLE rb_items ADD COLUMN tag VARCHAR(40)"))

    return s


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "onemind.db"
    engine = ledger.make_engine(f"sqlite:///{path}")
    migrate(engine, [release(2)])  # the older release, fresh: stamped at v2
    with engine.begin() as c:
        c.execute(text("CREATE TABLE rb_items (id INTEGER PRIMARY KEY, name VARCHAR(40), note VARCHAR(40))"))
        c.execute(text("INSERT INTO rb_items (name) VALUES ('before the update')"))
    yield engine, path
    engine.dispose()


def rows(engine) -> list[str]:
    with engine.connect() as c:
        return [r[0] for r in c.execute(text("SELECT name FROM rb_items ORDER BY id"))]


def version(engine, feature="rbtest") -> int:
    with engine.connect() as c:
        return c.execute(text("SELECT version FROM schema_versions WHERE feature = :f"), {"f": feature}).scalar()


def file_rows(path) -> tuple[int, list[str]]:
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        v = c.execute("SELECT version FROM schema_versions WHERE feature = 'rbtest'").fetchone()[0]
        return v, [r[0] for r in c.execute("SELECT name FROM rb_items ORDER BY id")]
    finally:
        c.close()


def test_update_then_rollback_restores_the_copy_and_keeps_the_newer_database(db):
    engine, path = db
    folder = path.parent / SCHEMA_BACKUP_DIR
    # The update: the newer gateway keeps a copy, then runs step 3.
    assert migrate(engine, [release(3)]) == {"rbtest": 3}
    copies = list(folder.glob("before-*.db"))
    assert len(copies) == 1 and file_rows(copies[0]) == (2, ["before the update"])
    assert copies[0].stat().st_mode & 0o077 == 0
    with engine.begin() as c:
        c.execute(text("INSERT INTO rb_items (name, tag) VALUES ('after the update', 'x')"))

    # The rollback: the older gateway starts on the newer database.
    notes: list[dict] = []
    assert migrate(engine, [release(2)], on_restore=notes.append) == {"rbtest": 2}
    assert version(engine) == 2 and rows(engine) == ["before the update"]
    with engine.connect() as c:
        assert "tag" not in {r[1] for r in c.execute(text("PRAGMA table_info(rb_items)"))}
    # Nothing is lost: the newer database is kept as it was.
    kept = list(folder.glob("newer-*.db"))
    assert len(kept) == 1 and file_rows(kept[0]) == (3, ["before the update", "after the update"])
    assert len(notes) == 1 and notes[0]["restored_from"] == copies[0].name
    assert notes[0]["kept_newer_as"] == kept[0].name and notes[0]["newer_versions"] == {"rbtest": 3}
    assert json.loads((folder / "last-restore.json").read_text()) == notes[0]
    # The older gateway keeps working and starting again changes nothing.
    with engine.begin() as c:
        c.execute(text("INSERT INTO rb_items (name) VALUES ('after the rollback')"))
    assert migrate(engine, [release(2)], on_restore=notes.append) == {"rbtest": 2}
    assert len(notes) == 1 and rows(engine)[-1] == "after the rollback"
    # Updating again runs step 3 again from a fresh copy.
    assert migrate(engine, [release(3)]) == {"rbtest": 3}
    assert len(list(folder.glob("before-*.db"))) == 2


def test_no_copy_when_nothing_is_upgraded(db):
    engine, path = db
    assert migrate(engine, [release(2)]) == {"rbtest": 2}
    assert not (path.parent / SCHEMA_BACKUP_DIR).exists()


def test_without_a_usable_copy_the_gateway_refuses_and_leaves_the_database_alone(db):
    engine, path = db
    migrate(engine, [release(3)])
    folder = path.parent / SCHEMA_BACKUP_DIR
    for copy in folder.glob("before-*.db"):
        # A copy this older gateway cannot run on either is never restored.
        c = sqlite3.connect(copy)
        c.execute("UPDATE schema_versions SET version = 3 WHERE feature = 'rbtest'")
        c.commit()
        c.close()
    (folder / "before-99990101T000000000000Z.db").write_bytes(b"not a database")
    with pytest.raises(RuntimeError, match="downgrade is not supported.*schema-backups"):
        migrate(engine, [release(2)])
    assert version(engine) == 3 and not list(folder.glob("newer-*.db"))


def test_old_copies_are_pruned(db):
    engine, path = db
    for head in range(3, 3 + store_module.KEEP_SCHEMA_BACKUPS + 2):
        s = release(3)
        for v in range(4, head + 1):
            s.step(v, f"no-op {v}")(lambda conn: None)
        migrate(engine, [s])
    assert len(list((path.parent / SCHEMA_BACKUP_DIR).glob("before-*.db"))) == store_module.KEEP_SCHEMA_BACKUPS


def test_a_failed_copy_does_not_block_the_upgrade(db, monkeypatch, caplog):
    engine, _ = db

    def boom(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(store_module, "_sqlite_copy", boom)
    assert migrate(engine, [release(3)]) == {"rbtest": 3}
    assert "could not keep a copy" in caplog.text


def newer_core() -> FeatureSchema:
    """The core schema as a later release would have it: one more step than this gateway knows."""
    s = FeatureSchema("core", register=False)
    for v, (desc, fn) in CORE_SCHEMA.steps.items():
        s.step(v, desc)(fn)
    s.step(CORE_SCHEMA.head + 1, "a later release's column")(
        lambda conn: conn.execute(text("ALTER TABLE actions ADD COLUMN later_col VARCHAR(10)")))
    return s


def test_this_gateway_starts_on_a_database_a_later_release_upgraded(settings, clock, executor):
    """The previous release (this code) boots after a later release migrated its database."""
    with TestClient(create_app(settings, clock=clock, executor=executor)) as c:
        assert c.get("/healthz").status_code == 200
    engine = ledger.make_engine(settings.db_url)
    later = [newer_core() if s.feature == "core" else s for s in registered_schemas()]
    migrate(engine, later)  # what the later release does at its first start
    assert version(engine, "core") == CORE_SCHEMA.head + 1
    engine.dispose()

    with TestClient(create_app(settings, clock=clock, executor=executor)) as c:
        assert c.get("/healthz").status_code == 200
        gw = c.app.state.gateway
        assert version(gw.db.engine, "core") == CORE_SCHEMA.head
    events = [json.loads(line) for line in settings.audit_path.read_text().splitlines()]
    restored = [e for e in events if e.get("event") == "gateway.schema_restored"]
    assert len(restored) == 1 and restored[0]["data"]["newer_versions"] == {"core": CORE_SCHEMA.head + 1}


def test_without_a_copy_this_gateway_refuses_a_later_schema(settings, clock, executor):
    with TestClient(create_app(settings, clock=clock, executor=executor)):
        pass
    engine = ledger.make_engine(settings.db_url)
    with engine.begin() as c:
        c.execute(text("UPDATE schema_versions SET version = version + 1 WHERE feature = 'core'"))
    engine.dispose()
    with pytest.raises(RuntimeError, match="downgrade is not supported"):
        create_app(settings, clock=clock, executor=executor)
