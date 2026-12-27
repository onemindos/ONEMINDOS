# SPDX-License-Identifier: Apache-2.0
"""Signed offline packs: the format and the check (offline first boot, founder call 2026-12-07 #4 and #6).

An offline pack carries big content the OS image should not hold (AI models, offline books, region maps,
container images, scanner signatures), so the box keeps ONE image recipe and becomes useful with no internet
once a pack is on it. Every image byte is downloaded with each update and stored twice (A/B slots); a pack
sits on /data once and survives updates.

A pack is a folder in the packs directory (/data/onemind/packs by default) holding:
- `pack.json`: what the pack is and every file in it (path, size, sha256, licence);
- `pack.json.sig`: the Ed25519 signature over the exact bytes of pack.json, base64 encoded;
- the files themselves, at the paths pack.json names.

The trusted public keys are PEM files in a folder of the read-only image (/usr/lib/onemind/keys/packs), so
only an OS update changes which keys the box trusts. Until the release key ceremony certifies a pack key the
folder is empty and every pack honestly reads "untrusted": nothing is ever reported as verified without a key.

The check, in this order (the first failure is the pack's state):
1. pack.json is read with a size cap; the signature is checked against the trusted keys BEFORE the JSON is
   parsed (as the tips pack does): `unsigned`, `untrusted` (no key on this box) or `bad_signature`;
2. the document must match the format exactly (`bad_manifest`) and suit this CPU (`wrong_arch`);
3. every file is opened without following a symlink, inside the pack folder only; its size must match
   (`file_missing`, `file_mismatch`). Then the state is `signed`: authentic manifest, sizes right;
4. the full check also hashes every file (sha256, cached by the file's stat signature so an unchanged file is
   hashed once); all equal is `verified`, any difference is `file_mismatch` naming the file.

This module only reads. It never installs, moves, runs or deletes a file; adopting a pack (handing models to
legacy/modelkit.py, books to Kiwix, maps to the map inbox, images to k3s) is a separate owner-approved action.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import os
import re
import stat as stat_mod
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .filesig import cache_signature
from .sections import config_section

FORMAT = "onemind.io/offline-pack/v1"
PACK_FILE, SIG_FILE = "pack.json", "pack.json.sig"
MAX_PACK_BYTES = 4 * 1024 * 1024
MAX_SIG_BYTES = 1024
MAX_KEY_BYTES = 16384
MAX_KEYS = 32
MAX_PACKS = 64
MAX_FILES = 10000
MAX_HASH_CACHE = 20000
FOLDER_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")
PART_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ +-]{0,254}$")
O_DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
O_READ = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
ARCHES = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}
# SPDX ids a pack's files may carry: open code licences (as legacy/modelkit.py) plus the open data licences that
# offline books (Wikipedia: CC-BY-SA-4.0) and maps (OpenStreetMap: ODbL-1.0) use. Anything else is refused.
OPEN_LICENCES = frozenset({"Apache-2.0", "MIT", "BSD-2-Clause", "BSD-3-Clause", "ISC", "MPL-2.0", "CC0-1.0",
                           "CC-BY-4.0", "CC-BY-SA-4.0", "ODbL-1.0", "GPL-2.0-only", "GPL-2.0-or-later",
                           "GPL-3.0-or-later", "LGPL-2.1-or-later"})
State = Literal["verified", "signed", "unsigned", "untrusted", "bad_signature", "bad_manifest", "wrong_arch",
                "file_missing", "file_mismatch"]
FileState = Literal["ok", "not_hashed", "missing", "size_differs", "hash_differs"]


@config_section("packs")
@dataclass(frozen=True)
class PacksSettings:
    dir: Path = Path("/data/onemind/packs")                 # ONEMIND_PACKS_DIR: where packs sit on the data disk
    keys_dir: Path = Path("/usr/lib/onemind/keys/packs")    # ONEMIND_PACKS_KEYS_DIR: trusted Ed25519 keys (PEM), image only

    def validate(self) -> None:
        if not self.dir.is_absolute() or not self.keys_dir.is_absolute():
            raise ValueError("ONEMIND_PACKS_DIR and ONEMIND_PACKS_KEYS_DIR must be absolute paths")


class PackFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    path: Annotated[str, Field(min_length=1, max_length=1024)]
    size: Annotated[int, Field(ge=0, le=1 << 42)]
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    spdx: str
    source: Annotated[str, Field(max_length=2048)] | None = None

    @field_validator("path")
    @classmethod
    def _relative(cls, v: str) -> str:
        if any(not PART_RE.fullmatch(p) or p in (".", "..") for p in v.split("/")) or v in (PACK_FILE, SIG_FILE):
            raise ValueError("a file path must be relative, inside the pack, with plain names")
        return v

    @field_validator("spdx")
    @classmethod
    def _open(cls, v: str) -> str:
        if v not in OPEN_LICENCES:
            raise ValueError(f"licence {v!r} is not on the open list")
        return v

    @field_validator("source")
    @classmethod
    def _https(cls, v: str | None) -> str | None:
        if v is not None and not v.startswith("https://"):
            raise ValueError("source must be an https URL")
        return v


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    format: Literal["onemind.io/offline-pack/v1"]
    id: Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=64)]
    kind: Literal["models", "knowledge", "maps", "app-images", "scanner"]
    title: Annotated[str, Field(min_length=1, max_length=120)]
    version: Annotated[str, Field(pattern=r"^[0-9A-Za-z][0-9A-Za-z.+-]{0,31}$")]
    built_at: datetime
    arch: Literal["any", "amd64", "arm64"]
    files: Annotated[list[PackFile], Field(min_length=1, max_length=MAX_FILES)]

    @field_validator("files")
    @classmethod
    def _unique(cls, v: list[PackFile]) -> list[PackFile]:
        if len({f.path for f in v}) != len(v):
            raise ValueError("file paths must be unique")
        return v


class FileCheck(BaseModel):
    path: str
    size: int
    spdx: str
    state: FileState = Field(description="ok: size and sha256 match; not_hashed: size matches, contents not hashed in this check")


class PackCheck(BaseModel):
    folder: str = Field(description="The pack's folder name in the packs directory (the id in /v1/packs/{folder})")
    state: State = Field(description="verified, or the first check that failed (see the module docs)")
    message: str = Field(description="One plain sentence for the owner")
    id: str | None = None
    kind: str | None = None
    title: str | None = None
    version: str | None = None
    built_at: datetime | None = Field(default=None, description="When the pack was built: its content is as fresh as this, never newer")
    arch: str | None = None
    total_bytes: int | None = None
    file_count: int | None = None
    key_sha256: str | None = Field(default=None, description="sha256 of the raw public key that signed it")
    files: list[FileCheck] | None = Field(default=None, description="Per-file results; only in the full check")


class PackList(BaseModel):
    dir: str
    dir_exists: bool
    trusted_keys: int = Field(description="How many pack-signing keys this OS image trusts; 0 until the key ceremony")
    arch: str
    packs: list[PackCheck]
    message: str | None = None


def host_arch() -> str:
    return ARCHES.get(os.uname().machine, os.uname().machine)


def load_keys(keys_dir: Path) -> list[Ed25519PublicKey]:
    """Every Ed25519 PEM key (*.pub) in the image's key folder; anything else is skipped, never trusted."""
    keys: list[Ed25519PublicKey] = []
    try:
        names = sorted(p for p in os.listdir(keys_dir) if p.endswith(".pub"))[:MAX_KEYS]
    except OSError:
        return keys
    for name in names:
        try:
            raw = _read_capped(keys_dir / name, MAX_KEY_BYTES)
            key = serialization.load_pem_public_key(raw)
        except (OSError, ValueError, UnsupportedAlgorithm):
            continue
        if isinstance(key, Ed25519PublicKey):
            keys.append(key)
    return keys


def _read_capped(path: Path, cap: int) -> bytes:
    fd = os.open(path, O_READ)
    try:
        with os.fdopen(fd, "rb", closefd=False) as f:
            data = f.read(cap + 1)
    finally:
        os.close(fd)
    if len(data) > cap:
        raise ValueError(f"{path.name} is larger than {cap} bytes")
    return data


def key_sha256(key: Ed25519PublicKey) -> str:
    return hashlib.sha256(key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).hexdigest()


class PackChecker:
    """Reads and checks the packs in one folder. Thread-safe; keeps a cache of file hashes by stat signature."""

    def __init__(self, settings: PacksSettings, arch: str | None = None, clock_ns: Callable[[], int] = time.time_ns):
        self.settings = settings
        self.arch = arch or host_arch()
        self.clock_ns = clock_ns  # filesig's "changed too recently to cache" window is measured on this clock
        self._hashes: dict[tuple[str, str], tuple[tuple, str]] = {}
        self._lock = threading.Lock()

    def list(self) -> PackList:
        root, keys = self.settings.dir, load_keys(self.settings.keys_dir)
        base = {"dir": str(root), "trusted_keys": len(keys), "arch": self.arch}
        try:
            entries = sorted(e.name for e in os.scandir(root) if e.is_dir(follow_symlinks=False))
        except FileNotFoundError:
            return PackList(**base, dir_exists=False, packs=[],
                            message="No offline packs on this box yet: the packs folder has not been made.")
        except OSError:
            return PackList(**base, dir_exists=False, packs=[], message="The packs folder cannot be read.")
        names = [name for name in entries if FOLDER_RE.fullmatch(name)][:MAX_PACKS]
        packs = [self._check(root, name, keys, full=False) for name in names]
        msg = None if packs else "No offline packs on this box yet."
        if packs and not keys:
            msg = "This OS has no pack-signing key yet (it comes with the release key ceremony), so no pack can be trusted."
        return PackList(**base, dir_exists=True, packs=packs, message=msg)

    def check(self, folder: str) -> PackCheck | None:
        """The full check of one pack (hashes every file); None when there is no such pack folder."""
        if not FOLDER_RE.fullmatch(folder):
            return None
        try:
            st = os.lstat(self.settings.dir / folder)
        except OSError:
            return None
        if not stat_mod.S_ISDIR(st.st_mode):
            return None
        return self._check(self.settings.dir, folder, load_keys(self.settings.keys_dir), full=True)

    # -- the check
    def _check(self, root: Path, folder: str, keys: list[Ed25519PublicKey], *, full: bool) -> PackCheck:
        def out(state: State, message: str, **kw) -> PackCheck:
            return PackCheck(folder=folder, state=state, message=message, **kw)

        try:
            dfd = os.open(root / folder, O_DIR)
        except OSError:
            return out("bad_manifest", "The pack folder cannot be opened.")
        try:
            try:
                data = _read_at(dfd, PACK_FILE, MAX_PACK_BYTES)
            except FileNotFoundError:
                return out("bad_manifest", "The folder has no pack.json, so it is not an offline pack.")
            except (OSError, ValueError):
                return out("bad_manifest", "pack.json cannot be read or is too large.")
            try:
                sig = base64.b64decode(_read_at(dfd, SIG_FILE, MAX_SIG_BYTES).strip(), validate=True)
            except FileNotFoundError:
                return out("unsigned", "The pack has no signature (pack.json.sig), so it cannot be trusted.")
            except (OSError, ValueError, binascii.Error):
                return out("bad_signature", "The pack's signature file is unreadable.")
            if not keys:
                return out("untrusted", "This OS has no pack-signing key yet, so the pack cannot be checked.")
            signer = next((k for k in keys if _verifies(k, sig, data)), None)
            if signer is None:
                return out("bad_signature", "The signature does not match pack.json with any key this OS trusts.")
            try:
                m = Manifest.model_validate_json(data)
            except ValidationError as exc:
                first = exc.errors()[0]
                where = ".".join(str(x) for x in first.get("loc", ())) or "pack.json"
                return out("bad_manifest", f"pack.json does not match the pack format ({where}).")
            info = {"id": m.id, "kind": m.kind, "title": m.title, "version": m.version, "built_at": m.built_at,
                    "arch": m.arch, "total_bytes": sum(f.size for f in m.files), "file_count": len(m.files),
                    "key_sha256": key_sha256(signer)}
            if m.arch not in ("any", self.arch):
                return out("wrong_arch", f"The pack is built for {m.arch}; this box is {self.arch}.", **info)
            files = [self._file(dfd, folder, f, full) for f in m.files]
            listing = {"files": files} if full else {}
            bad = next((c for c in files if c.state in ("missing", "size_differs", "hash_differs")), None)
            if bad is not None:
                state: State = "file_missing" if bad.state == "missing" else "file_mismatch"
                why = {"missing": "is missing", "size_differs": "has the wrong size",
                       "hash_differs": "has different contents than the signed list"}[bad.state]
                return out(state, f"{bad.path} {why}; the pack cannot be used.", **info, **listing)
            if all(c.state == "ok" for c in files):
                return out("verified", "Signed by a trusted key, and every file matches.", **info, **listing)
            return out("signed", "Signed by a trusted key and every size matches; check every file to finish.", **info, **listing)
        finally:
            os.close(dfd)

    def _file(self, dfd: int, folder: str, f: PackFile, full: bool) -> FileCheck:
        def res(state: FileState) -> FileCheck:
            return FileCheck(path=f.path, size=f.size, spdx=f.spdx, state=state)

        try:
            fd = _open_in(dfd, f.path)
        except OSError:
            return res("missing")
        try:
            st = os.fstat(fd)
            if not stat_mod.S_ISREG(st.st_mode):
                return res("missing")
            if st.st_size != f.size:
                return res("size_differs")
            key, sig = (folder, f.path), cache_signature(st, self.clock_ns())
            with self._lock:
                hit = self._hashes.get(key)
            if hit is not None and sig is not None and hit[0] == sig:
                return res("ok" if hit[1] == f.sha256 else "hash_differs")
            if not full:
                return res("not_hashed")
            digest = _sha256_fd(fd)
            if sig is not None:
                with self._lock:
                    if len(self._hashes) >= MAX_HASH_CACHE:
                        self._hashes.clear()
                    self._hashes[key] = (sig, digest)
            return res("ok" if digest == f.sha256 else "hash_differs")
        finally:
            os.close(fd)


def _verifies(key: Ed25519PublicKey, sig: bytes, data: bytes) -> bool:
    try:
        key.verify(sig, data)
    except InvalidSignature:
        return False
    return True


def _read_at(dfd: int, name: str, cap: int) -> bytes:
    fd = os.open(name, O_READ, dir_fd=dfd)
    try:
        if not stat_mod.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError(f"{name} is not a regular file")
        data = os.read(fd, cap + 1)
    finally:
        os.close(fd)
    if len(data) > cap:
        raise ValueError(f"{name} is larger than {cap} bytes")
    return data


def _open_in(dfd: int, rel: str) -> int:
    """A descriptor for `rel` under the pack folder; no component may be a symlink (O_NOFOLLOW at every step)."""
    parts = rel.split("/")
    cur = dfd
    try:
        for p in parts[:-1]:
            nxt = os.open(p, O_DIR, dir_fd=cur)
            if cur != dfd:
                os.close(cur)
            cur = nxt
        return os.open(parts[-1], O_READ, dir_fd=cur)
    finally:
        if cur != dfd:
            os.close(cur)


def _sha256_fd(fd: int) -> str:
    h = hashlib.sha256()
    os.lseek(fd, 0, os.SEEK_SET)
    for block in _blocks(fd):
        h.update(block)
    return h.hexdigest()


def _blocks(fd: int) -> Iterator[bytes]:
    while block := os.read(fd, 1 << 20):
        yield block
