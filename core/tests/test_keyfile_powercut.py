# SPDX-License-Identifier: Apache-2.0
"""CI #1627 (smoke F26-F35): a key file the gateway made on its first start must survive a power cut.

The gateway refuses to start on a malformed key (browser-profile.key, custodian/secrets.key, the
backup job key, ...). Those keys were written without fsync, so a power cut a few seconds after the
first start could leave a name with no data: an empty key, and every later start failed on it (the
gateway in a crash loop, "status=crashloop-5", healthz and the owner's token never answered again).
"""

from __future__ import annotations

import hashlib
import os
import stat
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from onemind_core import keyfile
from onemind_core.app import create_app
from onemind_core.config import Settings

FIXTURE_APPS = Path(__file__).parent / "fixtures" / "apps"
TOKEN = "f" * 64


def test_the_key_is_on_the_disk_before_its_name_is(tmp_path, monkeypatch):
    events: list[str] = []
    real_fsync, real_link = os.fsync, os.link

    def fsync(fd):
        events.append("fsync-dir" if stat.S_ISDIR(os.fstat(fd).st_mode) else "fsync-file")
        real_fsync(fd)

    def link(src, dst, *a, **kw):
        events.append("link")
        real_link(src, dst, *a, **kw)

    monkeypatch.setattr(os, "fsync", fsync)
    monkeypatch.setattr(os, "link", link)
    path = tmp_path / "secret.key"
    assert keyfile.create_once(path, b"k" * 32) is True
    assert path.read_bytes() == b"k" * 32
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    # The data reaches the disk first; only then does the name point at it, and the folder is flushed.
    assert events.index("fsync-file") < events.index("link") < events.index("fsync-dir")
    assert [p.name for p in tmp_path.iterdir()] == ["secret.key"]  # no temp file left behind


def test_an_existing_key_is_never_replaced(tmp_path):
    path = tmp_path / "secret.key"
    path.write_bytes(b"old")
    assert keyfile.create_once(path, b"new") is False
    assert path.read_bytes() == b"old"
    assert [p.name for p in tmp_path.iterdir()] == ["secret.key"]


def test_a_cut_before_the_name_leaves_no_key(tmp_path, monkeypatch):
    """A power cut before the link: the next start finds no key and makes one, never an empty one."""
    class PowerCut(Exception):
        pass

    def cut(*_a, **_kw):
        raise PowerCut

    monkeypatch.setattr(os, "link", cut)
    with pytest.raises(PowerCut):
        keyfile.create_once(tmp_path / "secret.key", b"k" * 32)
    assert list(tmp_path.iterdir()) == []


def box_env(root: Path) -> dict[str, str]:
    """The settings onemind-firstboot writes for a hub (gateway.env), on a temp data folder."""
    g = root / "gateway"
    return {
        "ONEMIND_TOKENS_FILE": str(g / "tokens.yaml"), "ONEMIND_DATA_DIR": str(g),
        "ONEMIND_DB_URL": f"sqlite:///{g}/onemind.db", "ONEMIND_AUDIT_PATH": str(g / "audit.jsonl"),
        "ONEMIND_APPS_DIR": str(FIXTURE_APPS), "ONEMIND_CATALOG_DIR": str(root / "catalog"),
        "ONEMIND_FILES_ROOT": str(root / "files"), "ONEMIND_NATS_URL": "nats://127.0.0.1:1",
        "ONEMIND_NODE_ID": "abc123", "ONEMIND_INSTANCE_NAME": "box", "ONEMIND_ALLOW_UNSCANNED": "1",
        "ONEMIND_IDENTITY_BOX_CODE_FILE": str(g / "box-code.json"),
        "ONEMIND_BACKUPS_ENABLED": "1", "ONEMIND_BACKUPS_EXPORT_DIR": str(root / "export"),
        "ONEMIND_BACKUPS_JOB_KEY_FILE": str(root / "keys" / "backup-job.key"),
    }


def test_every_key_the_gateway_makes_at_its_first_start_reached_the_disk(tmp_path, monkeypatch):
    for d in ("gateway", "files", "catalog"):
        (tmp_path / d).mkdir()
    digest = hashlib.sha256(TOKEN.encode()).hexdigest()
    (tmp_path / "gateway" / "tokens.yaml").write_text(
        f'tokens:\n  "sha256:{digest}":\n    {{id: owner, kind: person, role: owner}}\n')
    env = box_env(tmp_path)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    flushed: set[int] = set()
    real_fsync = os.fsync

    def fsync(fd):
        flushed.add(os.fstat(fd).st_ino)
        real_fsync(fd)

    monkeypatch.setattr(os, "fsync", fsync)
    with TestClient(create_app(Settings.from_env(env))) as c:
        assert c.get("/healthz").status_code == 200
        assert c.get("/v1/nodes", headers={"Authorization": f"Bearer {TOKEN}"}).status_code == 200
    keys = [p for p in tmp_path.rglob("*") if p.is_file() and p.suffix in (".key", ".pem", ".pub")]
    names = {str(p.relative_to(tmp_path)) for p in keys}
    # The keys a hub's gateway makes on its first start (the ones that stopped it after the power cut).
    assert {"gateway/browser-profile.key", "gateway/custodian/secrets.key", "keys/backup-job.key"} <= names
    unflushed = sorted(str(p.relative_to(tmp_path)) for p in keys if p.stat().st_ino not in flushed)
    assert unflushed == [], f"key files a power cut could leave empty: {unflushed}"
    # and the gateway starts again on the same folder
    with TestClient(create_app(Settings.from_env(env))) as c:
        assert c.get("/healthz").status_code == 200
