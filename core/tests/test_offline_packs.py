# SPDX-License-Identifier: Apache-2.0
"""Signed offline packs: a real gateway reads real pack folders signed with a test Ed25519 key.

A pack is trusted only when its pack.json verifies against a key in the image's key folder, matches the format,
suits the CPU, and every file has the signed size (list) and sha256 (full check). No key on the box means
"untrusted", never verified. Only an owner may look.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import time
from dataclasses import replace
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from conftest import ADULT, AGENT, OWNER
from onemind_core.app import create_app
from onemind_core.identity.scopes import required_scopes
from onemind_core.offline_packs import PackChecker, PacksSettings

BOOK = b"Boil water for one minute; at altitude, three.\n" * 100
MODEL = os.urandom(4096)


def pem(key: Ed25519PrivateKey) -> bytes:
    return key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)


def entry(path: str, data: bytes, spdx: str = "CC-BY-SA-4.0") -> dict:
    return {"path": path, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "spdx": spdx}


def write_pack(root: Path, folder: str, signer: Ed25519PrivateKey | None, content: dict[str, bytes], **over) -> Path:
    d = root / folder
    d.mkdir(parents=True)
    for rel, data in content.items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_bytes(data)
    doc = {"format": "onemind.io/offline-pack/v1", "id": "survival-books", "kind": "knowledge", "title": "Survival books",
           "version": "2026.12.07", "built_at": "2026-12-07T00:00:00Z", "arch": "any",
           "files": [entry(rel, data) for rel, data in content.items()], **over}
    raw = json.dumps(doc).encode()
    (d / "pack.json").write_bytes(raw)
    if signer is not None:
        (d / "pack.json.sig").write_bytes(base64.b64encode(signer.sign(raw)))
    return d


@pytest.fixture
def key() -> Ed25519PrivateKey:
    return Ed25519PrivateKey.generate()


@pytest.fixture
def box(tmp_path, key):
    keys, packs = tmp_path / "keys", tmp_path / "packs"
    keys.mkdir()
    packs.mkdir()
    (keys / "packs-2026.pub").write_bytes(pem(key))
    return PacksSettings(dir=packs, keys_dir=keys)


def gateway(settings, clock, cfg: PacksSettings) -> TestClient:
    return TestClient(create_app(replace(settings, sections={"packs": cfg}), clock=clock))


def test_a_signed_pack_lists_as_signed_and_the_full_check_verifies_every_file(settings, clock, box, key):
    write_pack(box.dir, "survival-books-2026.12.07", key, {"water.zim": BOOK, "models/tiny.gguf": MODEL})
    with gateway(settings, clock, box) as c:
        r = c.get("/v1/packs", headers=OWNER)
        assert r.status_code == 200, r.text
        v = r.json()
        assert v["dir_exists"] and v["trusted_keys"] == 1 and v["message"] is None
        (p,) = v["packs"]
        assert p["state"] == "signed" and p["id"] == "survival-books" and p["kind"] == "knowledge"
        assert p["total_bytes"] == len(BOOK) + len(MODEL) and p["file_count"] == 2 and p["files"] is None
        assert p["key_sha256"] == hashlib.sha256(key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)).hexdigest()
        # Seen from a moment later, so filesig's racy window (a file changed in the last 2 s is not cached) has passed.
        c.app.state.offline_packs.clock_ns = lambda: time.time_ns() + 10**10
        full = c.get("/v1/packs/survival-books-2026.12.07", headers=OWNER).json()
        assert full["state"] == "verified"
        assert [f["state"] for f in full["files"]] == ["ok", "ok"]
        # The list now counts the hashes the full check made, for files that did not change since.
        assert c.get("/v1/packs", headers=OWNER).json()["packs"][0]["state"] == "verified"


def test_no_key_in_the_image_means_untrusted_never_verified(settings, clock, box, key):
    write_pack(box.dir, "books", key, {"water.zim": BOOK})
    cfg = replace(box, keys_dir=box.keys_dir.parent / "no-keys-here")
    with gateway(settings, clock, cfg) as c:
        v = c.get("/v1/packs", headers=OWNER).json()
        assert v["trusted_keys"] == 0 and v["packs"][0]["state"] == "untrusted"
        assert "key ceremony" in v["message"]
        assert c.get("/v1/packs/books", headers=OWNER).json()["state"] == "untrusted"


def test_unsigned_wrong_key_and_edited_manifest_are_refused(tmp_path, box, key):
    write_pack(box.dir, "a-unsigned", None, {"water.zim": BOOK})
    write_pack(box.dir, "b-other-key", Ed25519PrivateKey.generate(), {"water.zim": BOOK})
    d = write_pack(box.dir, "c-edited", key, {"water.zim": BOOK})
    (d / "pack.json").write_bytes((d / "pack.json").read_bytes().replace(b"Survival", b"Survivor"))
    states = {p.folder: p.state for p in PackChecker(box).list().packs}
    assert states == {"a-unsigned": "unsigned", "b-other-key": "bad_signature", "c-edited": "bad_signature"}


def test_a_changed_or_missing_file_is_named_and_the_pack_is_not_usable(box, key):
    d = write_pack(box.dir, "books", key, {"water.zim": BOOK, "food.zim": BOOK})
    (d / "water.zim").write_bytes(BOOK[:-1] + b"X")  # same size, one byte flipped: only the hash shows it
    checker = PackChecker(box, clock_ns=lambda: time.time_ns() + 10**10)
    assert checker.list().packs[0].state == "signed"
    full = checker.check("books")
    assert full.state == "file_mismatch" and "water.zim" in full.message
    assert {f.path: f.state for f in full.files} == {"water.zim": "hash_differs", "food.zim": "ok"}
    (d / "water.zim").write_bytes(BOOK)  # put right again: a changed file is never judged by its old hash
    assert checker.list().packs[0].state == "signed"
    (d / "food.zim").unlink()
    assert checker.list().packs[0].state == "file_missing"
    (d / "food.zim").write_bytes(BOOK + b"more")
    assert checker.list().packs[0].state == "file_mismatch"


def test_symlinks_and_paths_outside_the_pack_are_never_followed(tmp_path, box, key):
    secret = tmp_path / "secret.txt"
    secret.write_bytes(BOOK)
    d = write_pack(box.dir, "links", key, {"water.zim": BOOK})
    (d / "water.zim").unlink()
    (d / "water.zim").symlink_to(secret)
    assert PackChecker(box).check("links").state == "file_missing"
    write_pack(box.dir, "escape", key, {"water.zim": BOOK}, files=[entry("../secret.txt", BOOK)])
    assert PackChecker(box).check("escape").state == "bad_manifest"
    os.symlink(d, box.dir / "linked-folder")
    assert "linked-folder" not in {p.folder for p in PackChecker(box).list().packs}
    assert PackChecker(box).check("linked-folder") is None


def test_closed_licences_and_other_cpus_are_refused(box, key):
    write_pack(box.dir, "closed", key, {"m.gguf": MODEL}, files=[entry("m.gguf", MODEL, spdx="LicenseRef-Llama")])
    write_pack(box.dir, "arm", key, {"m.gguf": MODEL}, arch="arm64")
    checker = PackChecker(box, arch="amd64")
    states = {p.folder: p.state for p in checker.list().packs}
    assert states == {"closed": "bad_manifest", "arm": "wrong_arch"}
    assert "arm64" in checker.check("arm").message


def test_no_packs_folder_is_an_honest_empty_state(settings, clock, tmp_path, box):
    cfg = replace(box, dir=tmp_path / "not-made")
    with gateway(settings, clock, cfg) as c:
        v = c.get("/v1/packs", headers=OWNER).json()
        assert v == {"dir": str(cfg.dir), "dir_exists": False, "trusted_keys": 1, "arch": v["arch"], "packs": [],
                     "message": "No offline packs on this box yet: the packs folder has not been made."}
        assert c.get("/v1/packs/anything", headers=OWNER).status_code == 404


def test_only_an_owner_may_look(settings, clock, box, key):
    write_pack(box.dir, "books", key, {"water.zim": BOOK})
    with gateway(settings, clock, box) as c:
        for who in (ADULT, AGENT):
            assert c.get("/v1/packs", headers=who).status_code == 403
            assert c.get("/v1/packs/books", headers=who).status_code == 403
        assert c.get("/v1/packs").status_code == 401
        assert c.get("/v1/packs/..%2Fetc", headers=OWNER).status_code == 404
    assert required_scopes("GET", "/v1/packs") == ("system:admin",)
    assert required_scopes("GET", "/v1/packs/books") == ("system:admin",)


def test_a_file_changed_in_the_last_moments_is_hashed_again_not_served_from_the_cache(box, key):
    d = write_pack(box.dir, "books", key, {"water.zim": BOOK})
    checker = PackChecker(box)  # real clock: the file was written just now, inside filesig's racy window
    assert checker.check("books").state == "verified"
    (d / "water.zim").write_bytes(BOOK[:-1] + b"X")  # same size, written within the same moment
    assert checker.check("books").state == "file_mismatch"
