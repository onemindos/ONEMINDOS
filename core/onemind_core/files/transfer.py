# SPDX-License-Identifier: Apache-2.0
"""Hub sync contract, part 2 (#699): chunked uploads, conditional commits and versions that share chunks.

A sync client cuts a file into content-defined chunks (`cut_points`: a gear-hash chunker with the
FastCDC shape, 32 KiB minimum, about 64 KiB on average, 256 KiB maximum, so a chunk fits in one
request body under the gateway's body cap), names each chunk by its SHA-256 and sends:

1. POST /v1/sync/chunks/missing   which of these chunks does the root not hold yet?
2. PUT  /v1/sync/chunks/{hash}    one chunk; refused when its bytes do not hash to {hash}
3. POST /v1/sync/commit           the manifest (the chunk list) plus `base_revision`, the file's
                                  revision the client last saw (null: the file must not exist yet)

A large file's manifest does not fit in one request body, so a client may send it as chunks too:
the binary manifest is one 36-byte record per chunk (the 32-byte SHA-256, then the size as a 4-byte
big-endian integer), cut into pieces, each PUT like any chunk, and the commit names those pieces
in order (`manifest_chunks`) instead of listing `chunks`.

Because the hub keeps every chunk it received, an upload killed part way resumes by asking step 1
again: only the chunks that never arrived are sent. A commit whose base is not the file's current
revision is refused with 412 and the current revision, so the second of two editors never
overwrites the first one's change; the client keeps its copy as a conflicted copy instead.

Chunks are kept per root (.system/chunks/<root key>/), never shared between roots, so asking
"missing?" reveals nothing about another person's files. Inside a root the chunk store answers for
the whole root, so only a caller who may write the whole root uses it: a person by role, an agent by
a read-write grant on "/" (the same rule as the change feed). An agent granted one folder writes
through /v1/files instead. A chunk a caller sent or asked about is leased for CHUNK_TTL: pruning a
version never removes a chunk another device is still uploading or about to commit, and a chunk no
version names is swept once its lease runs out, so an abandoned upload does not fill the disk. Each commit is recorded as a version
(files_sync_versions): the file's last VERSIONS_KEEP manifests are kept, and as they share chunks an
edit of a large file stores only the chunks that changed. A file changed outside sync (SMB, WebDAV,
the Files app) is cut into chunks by the hub before a commit replaces it, so it becomes a version
too. Everything here names a root id and a path inside the space, never a host path.

A commit never steps on a save made another way (the Files app, WebDAV, the office editor, a shared
folder over Samba). One lock covers every writer in the gateway (service.py), but Samba does not know
it, so the lock alone is not enough:

- Before the lock, everything that takes long: read the old file and hash it, keep it as a version,
  join the chunks into a new file. The bytes decide, not the index: a program can save a file, keep
  its size and put the old time back. Then the index learns the real hash, so the change feed shows
  that save, and the commit answers 412. `base_hash` lets a client name the content as well, because
  revision numbers are handed out again after the box is restored from an older backup.
- Under the lock: look, put in place, look again. The look compares the kernel's own change time
  (ctime), which no program can set back. A new file takes its name by a hard link, which cannot
  replace anything. An existing file swaps places with the new one in a single step (paths.exchange),
  so whatever stood there at that instant is still in hand, and goes to the Trash if it is not the
  file that was read.

POST /v1/sync/delete removes only what the client names. For a file that is its revision and its
hash: the hub hashes the bytes before the lock, and under it moves the file to the Trash, looks at
what it took and writes the Trash entry at once. If somebody saved in between, the file goes back
under its name, or stays in the Trash when that name is taken again, and the client gets the same 412
as for a stale commit. A folder's revision does not change with what is inside it, so a folder goes
only when it is empty (rmdir, which cannot take anything with it); a client deletes the files it saw
first.
"""

from __future__ import annotations

import errno
import hashlib
import logging
import os
import re
import secrets
import time
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime, Index, String, delete, select
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Mapped, mapped_column

from ..auth import Principal
from ..ledger import Base, iso
from . import paths
from .access import Root, is_person, parse_root, person_access
from .errors import FilesError, conflict
from .index import IndexRow, hash_fd
from .service import Target
from .store import SCHEMA, TrashRow, aware, new_id

log = logging.getLogger(__name__)

CHUNK_MIN = 32 * 1024
CHUNK_AVG = 64 * 1024
CHUNK_MAX = 256 * 1024
CHUNK_LIMIT = 256 * 1024            # the largest chunk the hub accepts: the gateway's default body cap
MANIFEST_MAX_CHUNKS = 200_000       # one file: about 12 GiB at the average size, 50 GiB at the largest
RECORD = 36                         # a binary manifest record: sha256 (32 bytes) + size (4 bytes, big-endian)
VERSIONS_KEEP = 10                  # manifests kept per file
CHUNK_TTL = 24 * 3600               # seconds a chunk nobody commits is kept after it was last sent or asked about
SWEEP_EVERY = 3600                  # seconds between sweeps of one root's unreferenced chunks
TICK_NS = 20_000_000                # longer than one step of the clock the kernel stamps ctime with (10 ms at most)
HEX64 = re.compile(r"^[0-9a-f]{64}$")

# The gear table: 256 fixed 64-bit values, derived so every implementation can rebuild it.
_GEAR = [int.from_bytes(hashlib.sha256(b"onemind-sync-gear-%d" % i).digest()[:8], "big") for i in range(256)]
_M64 = (1 << 64) - 1
_MASK_SMALL = ((1 << 18) - 1) << 24  # 18 bits before the average size: a cut is unlikely
_MASK_LARGE = ((1 << 14) - 1) << 24  # 14 bits after it: a cut comes soon


def cut_point(data: bytes | bytearray | memoryview, start: int = 0) -> int:
    """Length of the chunk that starts at `start` (content-defined, so an insert moves few cuts)."""
    n = len(data) - start
    if n <= CHUNK_MIN:
        return n
    end, mid = min(n, CHUNK_MAX), min(n, CHUNK_AVG)
    h, i, gear = 0, CHUNK_MIN, _GEAR
    while i < mid:
        h = ((h << 1) + gear[data[start + i]]) & _M64
        if not h & _MASK_SMALL:
            return i + 1
        i += 1
    while i < end:
        h = ((h << 1) + gear[data[start + i]]) & _M64
        if not h & _MASK_LARGE:
            return i + 1
        i += 1
    return end


def manifest_of(data: bytes) -> list[dict]:
    """[{hash, size}] of `data` cut by `cut_point`: what a client sends to /v1/sync/commit."""
    out, at = [], 0
    while at < len(data):
        n = cut_point(data, at)
        out.append({"hash": hashlib.sha256(data[at:at + n]).hexdigest(), "size": n})
        at += n
    return out


class VersionRow(Base):
    __tablename__ = "files_sync_versions"
    __table_args__ = (Index("ix_files_sync_versions_file", "root", "file_id", "revision"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)        # ver_...
    root: Mapped[str] = mapped_column(String(220))
    file_id: Mapped[str] = mapped_column(String(40))                     # the index row (fil_...)
    path: Mapped[str] = mapped_column(String(4200))                      # where it was at the time
    revision: Mapped[int] = mapped_column(BigInteger)                    # the file's revision then
    size: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    chunks: Mapped[list] = mapped_column(JSON)                           # [[hash, size], ...]
    origin: Mapped[str] = mapped_column(String(8))                       # sync | hub (cut by the hub)
    created_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


@SCHEMA.step(3, "sync transfer: files_sync_versions (#699)")
def _files_v3(conn: Connection) -> None:
    VersionRow.__table__.create(conn, checkfirst=True)


class StaleBase(FilesError):
    """412: the commit's base is not the file's current revision. Carries the current one."""

    def __init__(self, revision: int | None, digest: str | None):
        super().__init__(412, "stale_precondition", "the file changed since your base revision; fetch it and merge",
                         reason="stale_base", headers={"ETag": f'"{revision}"'} if revision is not None else None)
        self.revision, self.digest = revision, digest

    def body(self) -> dict:
        return {**super().body(), "details": [{"current_revision": self.revision, "current_hash": self.digest}]}


class ChunksMissing(FilesError):
    def __init__(self, missing: list[str]):
        super().__init__(409, "conflict", f"{len(missing)} chunk(s) of the manifest are not on the hub; send them",
                         reason="chunks_missing")
        self.missing = missing

    def body(self) -> dict:
        return {**super().body(), "details": [{"hash": h} for h in self.missing[:1000]]}


def _hash_error(message: str) -> FilesError:
    return FilesError(422, "conflict", message, reason="hash_mismatch")


@dataclass(frozen=True)
class Look:
    """What is at a path, read without the lock. `st` and `digest` are None unless a file was read in peace."""
    row: IndexRow | None
    st: os.stat_result | None = None
    digest: str | None = None

    def stale(self) -> StaleBase:
        return StaleBase(self.row.revision if self.row is not None else None, self.digest)


class Transfer:
    """Chunk store, commits and versions on top of FilesService (its access checks, spaces and index)."""

    def __init__(self, files, keep: int = VERSIONS_KEEP, chunk_ttl: float = CHUNK_TTL, locks=None):
        self.files = files
        self.db = files.repo.db
        self.keep = keep
        self.chunk_ttl = chunk_ttl
        self._swept: dict[str, float] = {}   # root id -> monotonic time of its last sweep
        self.locks = locks  # locks.Locks: a commit names the advisory locks of others it went over

    # ---- who may write ------------------------------------------------------------------
    def writable_root(self, p: Principal, root: str | None) -> Root:
        """A root the caller may write as a whole: a person by role, an agent by a read-write grant on "/".
        A grant on one folder is not enough: the chunk store answers for the whole root."""
        r = parse_root(root)
        ok = person_access(p, r).write if is_person(p) else any(
            g.root == r.id and g.access == "rw" and not paths.split_path(g.path) for g in self.files.grants_for(p))
        if not ok:
            raise self.files._deny(p, f"sync write {r.id}", f"{p.kind}/{p.role} may not write to {r.id}",
                                   "role" if is_person(p) else "no_grant")
        return r

    # ---- the chunk store ----------------------------------------------------------------
    @staticmethod
    def _root_key(root: Root) -> str:
        return hashlib.sha256(root.id.encode()).hexdigest()[:32]

    def _chunks_dir(self, root: Root):
        return self.files._system("chunks", self._root_key(root))

    @staticmethod
    def _chunk_name(digest: str) -> str:
        return digest  # one flat folder per root; names are fixed-length hex

    def missing(self, p: Principal, root: str | None, hashes: list[str]) -> list[str]:
        r = self.writable_root(p, root)
        bad = [h for h in hashes if not HEX64.match(h)]
        if bad:
            raise FilesError(422, "conflict", "a chunk hash is 64 lowercase hex digits", reason="invalid_hash")
        out = []
        with self._chunks_dir(r) as d:
            for h in dict.fromkeys(hashes):
                if not self._touch(d, self._chunk_name(h)):   # present: leased, so a prune keeps it
                    out.append(h)
        return out

    @staticmethod
    def _touch(d: int, name: str) -> bool:
        """Renew a chunk's lease (its mtime). False: there is no such chunk."""
        try:
            fd = os.open(name, paths.O_FILE_READ, dir_fd=d)
        except OSError:
            return False
        try:
            os.utime(fd)
        finally:
            os.close(fd)
        return True

    def _leased(self, d: int, name: str, now: float) -> bool:
        try:
            st = os.stat(name, dir_fd=d, follow_symlinks=False)
        except FileNotFoundError:
            return False
        return now - st.st_mtime < self.chunk_ttl

    def put_chunk(self, p: Principal, root: str | None, digest: str, data: bytes) -> dict:
        r = self.writable_root(p, root)
        if not HEX64.match(digest):
            raise FilesError(422, "conflict", "a chunk hash is 64 lowercase hex digits", reason="invalid_hash")
        if not data or len(data) > CHUNK_LIMIT:
            raise FilesError(413, "payload_too_large", f"a chunk is 1 to {CHUNK_LIMIT} bytes", reason="chunk_too_large")
        if hashlib.sha256(data).hexdigest() != digest:
            raise _hash_error("the chunk's bytes do not hash to its name")
        free = self.files.free_bytes()
        if free is not None and free - len(data) < self.files.settings.min_free_bytes:
            raise FilesError(413, "payload_too_large", "not enough free space on the disk", reason="insufficient_space")
        with self._chunks_dir(r) as d:
            stored = self._write_chunk(d, digest, data)
        return {"hash": digest, "size": len(data), "stored": stored}

    def _write_chunk(self, d: int, digest: str, data: bytes) -> bool:
        name = self._chunk_name(digest)
        if self._touch(d, name):
            return False
        tmp = f".{name}.{secrets.token_hex(6)}.part"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=d)
        try:
            view = memoryview(data)
            while view:
                view = view[os.write(fd, view):]
            os.fsync(fd)
        finally:
            os.close(fd)
        os.rename(tmp, name, src_dir_fd=d, dst_dir_fd=d)
        return True

    # ---- commits ------------------------------------------------------------------------
    def _current(self, root: Root, parts: tuple[str, ...]) -> IndexRow | None:
        """The index row at `parts` after reconciling it with the disk (an SMB edit counts)."""
        self.files.reindex(root, parts, depth=0)
        return self.files.index.rows(root.id, [paths.join(parts)]).get(paths.join(parts))

    def delete(self, p: Principal, root: str, path: str, kind: str, base: int, base_hash: str | None) -> dict:
        """A folder revision says nothing about its children. Only rmdir can safely remove it.
        For a file, check the bytes even when an outside edit preserved the size and timestamp."""
        files = self.files
        t = files.target(p, root, path, "entry")
        self.writable_root(p, root)
        if not t.parts:
            raise paths.PathRefused("cannot delete a space")
        name = t.parts[-1]
        cur = self._current(t.root, t.parts)
        with files._space(t.root) as space, paths.dir_at(space, t.parts[:-1]) as d:
            there = paths.kind_of(paths.lstat_at(d, name))  # 404 only when the disk says so: a client takes 404 as "gone"
        if there != kind or (cur is not None and cur.type != kind):
            raise conflict("a different kind of entry is at that path", "type_mismatch")
        if cur is None:
            raise conflict("the entry is not in the index yet; ask for changes and retry", "raced")
        look = self._look(t, cur) if kind == "file" else Look(cur)  # reads the whole file, so before the lock
        if kind == "file" and look.st is None:
            raise self._stale(t)
        if look.row is None or look.row.revision != base or look.digest != base_hash:
            raise look.stale()
        with files._lock:
            trash_id = None
            try:
                with files._space(t.root) as space, paths.dir_at(space, t.parts[:-1]) as d:
                    if kind == "dir":
                        os.rmdir(name, dir_fd=d)
                        os.fsync(d)
                    else:
                        trash_id = self._trash_checked(p, t, d, look.st)
            except OSError as exc:
                if exc.errno in (errno.ENOTEMPTY, errno.EEXIST):
                    raise conflict("the folder is not empty", "not_empty") from None
                raise paths.os_error(exc) from None
            taken = kind == "dir" or trash_id is not None
            if taken:
                files.reindex(t.root, t.parts, hash_max=0)
                result = {"root": t.root.id, "path": t.path, "id": look.row.file_id,
                          "revision": files.index.revision(t.root.id), "trash_id": trash_id}
        if not taken:
            raise self._stale(t)
        files.event("sync.deleted", p, {**result, "base_revision": base})
        return result

    # ---- looking, without the lock --------------------------------------------------------
    @staticmethod
    def _read(d: int, name: str) -> tuple[os.stat_result, str] | None:
        """(stat, hash) of a file nobody touched meanwhile, else None. The stat then proves the bytes: a later
        write moves ctime. For that the last write must lie a clock step back (filesig.py says why)."""
        fd, st = paths.open_file_at(d, name)
        try:
            age = time.time_ns() - st.st_ctime_ns
            if 0 <= age < TICK_NS:
                time.sleep((TICK_NS - age) / 1e9)
            digest = hash_fd(fd)
        except OSError as exc:
            raise paths.os_error(exc) from None
        finally:
            os.close(fd)
        return (st, digest) if paths.untouched(st, paths.lstat_at(d, name)) else None

    def _look(self, t: Target, cur: IndexRow | None) -> Look:
        """Read what is at `t`, where the index has `cur`. When the index holds another hash for these bytes, it
        learns the real one: the entry gets a new revision, so the change feed shows the edit it had missed."""
        if cur is None or cur.type != "file":
            return Look(cur)
        try:
            with self.files._space(t.root) as space, paths.dir_at(space, t.parts[:-1]) as d:
                read = self._read(d, t.parts[-1])
        except FilesError as exc:
            if exc.status != 404:
                raise
            read = None
        if read is None:
            return Look(cur)
        st, digest = read
        if (cur.ino, cur.size, cur.mtime_ns) != (f"{st.st_dev}:{st.st_ino}", st.st_size, st.st_mtime_ns):
            return Look(cur)  # saved after the index looked
        if cur.hash not in (None, digest):
            self.files.reindex(t.root, t.parts, depth=0, known_hash=digest, known_stat=st)
            cur = self.files.index.rows(t.root.id, [t.path]).get(t.path)
        return Look(cur, st, digest)

    def _stale(self, t: Target) -> StaleBase:
        return self._look(t, self._current(t.root, t.parts)).stale()

    @staticmethod
    def _put_back(tr: int, trash_id: str, d: int, name: str) -> bool:
        """Claim the name without ever replacing a concurrent save, including a Samba write.
        False: the name is taken, or the disk refused the link. The file is still in the Trash folder."""
        try:
            os.link(trash_id, name, src_dir_fd=tr, dst_dir_fd=d, follow_symlinks=False)
        except OSError:
            return False
        os.fsync(d)
        os.unlink(trash_id, dir_fd=tr)
        os.fsync(tr)
        return True

    def _trash_checked(self, p: Principal, t: Target, d: int, seen: os.stat_result) -> str | None:
        """Under the lock: take the file that was read to the Trash. None: it is not that file any more. No byte is
        read here, so the time between the move and the Trash entry does not grow with the file."""
        files = self.files
        owner = files.trash_owner(t.root)
        trash_id, name = new_id("trs"), t.parts[-1]
        if not paths.untouched(paths.lstat_at(d, name), seen):
            return None
        with files._trash(owner) as tr:
            # A file destination makes rename refuse even a whole folder swapped in at the last instant.
            os.close(os.open(trash_id, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=tr))
            try:
                os.rename(name, trash_id, src_dir_fd=d, dst_dir_fd=tr)
            except OSError as exc:
                os.unlink(trash_id, dir_fd=tr)
                if exc.errno in (errno.EISDIR, errno.ENOTDIR):
                    return None
                raise
            taken = paths.lstat_at(tr, trash_id)
            changed = paths.stamp(taken) != paths.stamp(seen)
            if changed and self._put_back(tr, trash_id, d, name):
                return None
            try:
                os.fsync(tr)
                os.fsync(d)
                self._trash_row(p, t, owner, trash_id, "file", taken.st_size)
            except Exception:  # keep disk and ledger in step
                if not self._put_back(tr, trash_id, d, name):
                    log.error("files trash: %s in %s has no Trash entry and could not be put back", trash_id, t.root.id)
                raise
        if changed:
            self._trashed(p, t, trash_id, taken.st_size)
            return None
        return trash_id

    def _trash_row(self, p: Principal, t: Target, owner: str, trash_id: str, kind: str, size: int) -> None:
        self.files.repo.add_trash(TrashRow(id=trash_id, person_id=owner, root=t.root.id, path=t.path, kind=kind,
                                           size_bytes=size, trashed_at=self.files.clock(), trashed_by=p.id))

    def _trashed(self, p: Principal, t: Target, trash_id: str, size: int) -> None:
        self.files.event("trashed", p, {"root": t.root.id, "path": t.path, "trash_id": trash_id, "size": size})

    def _manifest_from_chunks(self, root: Root, pieces: list[str]) -> list[dict]:
        cap = MANIFEST_MAX_CHUNKS * RECORD
        blob = bytearray()
        with self._chunks_dir(root) as d:
            for h in pieces:
                data = self._read_chunk(d, h)
                if data is None:
                    raise ChunksMissing([h])
                blob += data
                if len(blob) > cap:  # stop at once: repeating one large piece must not cost memory or time
                    raise FilesError(422, "conflict", f"the binary manifest is over {MANIFEST_MAX_CHUNKS} records",
                                     reason="invalid_manifest")
        if len(blob) % RECORD:
            raise FilesError(422, "conflict", "the binary manifest is not whole 36-byte records", reason="invalid_manifest")
        return [{"hash": blob[i:i + 32].hex(), "size": int.from_bytes(blob[i + 32:i + RECORD], "big")}
                for i in range(0, len(blob), RECORD)]

    def commit(self, p: Principal, root: str | None, path: str | None, size: int, sha256: str,
               chunks: list[dict] | None, base: int | None, manifest_chunks: list[str] | None = None,
               base_hash: str | None = None) -> dict:
        t = self.files.target(p, root, path, "entry")   # a read-only grant or role is refused here
        if not t.parts:
            raise FilesError(422, "conflict", "commit names a file, not the root", reason="invalid_path")
        if (chunks is None) == (manifest_chunks is None):
            raise FilesError(422, "conflict", "send either chunks or manifest_chunks", reason="chunks_or_manifest")
        if manifest_chunks is not None:
            if any(not HEX64.match(h) for h in manifest_chunks):
                raise FilesError(422, "conflict", "hashes are 64 lowercase hex digits", reason="invalid_hash")
            self.writable_root(p, root)
            chunks = self._manifest_from_chunks(t.root, manifest_chunks)
        if not HEX64.match(sha256) or any(not HEX64.match(c["hash"]) for c in chunks):
            raise FilesError(422, "conflict", "hashes are 64 lowercase hex digits", reason="invalid_hash")
        if len(chunks) > MANIFEST_MAX_CHUNKS or any(not 0 < c["size"] <= CHUNK_LIMIT for c in chunks):
            raise FilesError(422, "conflict", "the manifest's chunks are out of range", reason="invalid_manifest")
        if sum(c["size"] for c in chunks) != size:
            raise FilesError(422, "conflict", "the chunk sizes do not add up to the file size", reason="invalid_manifest")
        missing = self.missing(p, root, [c["hash"] for c in chunks])
        if missing:
            raise ChunksMissing(missing)
        files = self.files
        cur = self._current(t.root, t.parts)
        if cur is not None and cur.type != "file":
            raise conflict("a folder or link is at that path", "not_a_file")
        have = cur.revision if cur is not None else None
        if base != have:
            raise StaleBase(have, cur.hash if cur is not None else None)
        look = self._look(t, cur)
        if cur is not None and look.st is None:
            raise self._stale(t)
        if base != (look.row.revision if look.row is not None else None) or base_hash not in (None, look.digest):
            raise look.stale()
        grows = size - (look.st.st_size if look.st is not None else 0)
        files.check_space(t.root, grows)  # 413 quota_exceeded, before anything is written
        if look.st is not None and not self._keep_previous(t, look):
            raise self._stale(t)
        with files._system("uploads") as up:
            tmp, placed = self._join(t, up, chunks, sha256)
            try:
                files.check_space(t.root, grows, staged=True)  # joining can take long: others may have filled the space
                with files._lock:
                    done = self._place(p, t, up, tmp, look.st)
                    if done:
                        files.reindex(t.root, t.parts, depth=0, known_hash="sha256:" + sha256, known_stat=placed)
                        row = files.index.rows(t.root.id, [t.path]).get(t.path)
            except OSError as exc:
                raise paths.os_error(exc) from None
            finally:
                self._drop(up, tmp, placed)
        if not done:
            raise self._stale(t)
        if row is None:  # the file vanished between the rename and the index (another writer)
            raise conflict("the file changed while it was committed; ask for changes and retry", "raced")
        version = self._add_version(t.root, row, chunks, size, sha256, "sync", p.id)
        self._prune(t.root, row.file_id)
        self.sweep(t.root)
        files.event("sync.committed", p, {"root": t.root.id, "path": t.path, "id": row.file_id,
                                          "revision": row.revision, "size": size, "sha256": sha256,
                                          "base_revision": base, "chunks": len(chunks)})
        return {"root": t.root.id, "path": t.path, "id": row.file_id, "revision": row.revision,
                "size": size, "hash": "sha256:" + sha256, "version_id": version.id,
                "locks": self.locks.held_by_others(p, t.root.id, t.path) if self.locks is not None else []}

    def _join(self, t: Target, up: int, chunks: list[dict], sha256: str) -> tuple[str, os.stat_result]:
        """Join the chunks into a new file beside the uploads and check it: (its name there, its stat)."""
        with self.files._space(t.root) as space, paths.dir_at(space, t.parts[:-1]):
            pass  # no folder to put it in: say so before joining
        tmp = f"sync-{secrets.token_hex(12)}.part"
        h = hashlib.sha256()
        with self._chunks_dir(t.root) as cd:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o640, dir_fd=up)
            try:
                for c in chunks:
                    data = self._read_chunk(cd, c["hash"])
                    if data is None or len(data) != c["size"]:
                        raise ChunksMissing([c["hash"]])
                    h.update(data)
                    view = memoryview(data)
                    while view:
                        view = view[os.write(fd, view):]
                os.fsync(fd)
                if h.hexdigest() != sha256:
                    raise _hash_error("the joined chunks do not hash to the file's sha256")
                return tmp, os.fstat(fd)
            except BaseException:
                os.unlink(tmp, dir_fd=up)
                raise
            finally:
                os.close(fd)

    def _place(self, p: Principal, t: Target, up: int, tmp: str, seen: os.stat_result | None) -> bool:
        """Under the lock: look, put the joined file in place, look again. False: what is there is not what was read
        (`seen`, None for "nothing"), and nothing was replaced."""
        name = t.parts[-1]
        with self.files._space(t.root) as space, paths.dir_at(space, t.parts[:-1]) as d:
            if seen is None:
                try:  # a hard link takes the name only while it is free, also against Samba
                    os.link(tmp, name, src_dir_fd=up, dst_dir_fd=d, follow_symlinks=False)
                except FileExistsError:
                    return False
                os.fsync(d)
                return True
            try:
                if not paths.untouched(os.stat(name, dir_fd=d, follow_symlinks=False), seen):
                    return False
                paths.exchange(up, tmp, d, name)
            except FileNotFoundError:
                return False
            old = paths.lstat_at(up, tmp)
            if paths.stamp(old) == paths.stamp(seen):
                os.unlink(tmp, dir_fd=up)  # its content is a version already
            else:
                self._keep_swapped_out(p, t, up, tmp, d)
            os.fsync(d)
        return True

    def _keep_swapped_out(self, p: Principal, t: Target, up: int, tmp: str, d: int) -> None:
        """Somebody saved between the last look and the swap: their file goes to the Trash, where it can be restored."""
        files = self.files
        owner, trash_id = files.trash_owner(t.root), new_id("trs")
        with files._trash(owner) as tr:
            os.rename(tmp, trash_id, src_dir_fd=up, dst_dir_fd=tr)
            try:
                os.fsync(tr)
                kind = paths.kind_of(paths.lstat_at(tr, trash_id))
                size = paths.tree_size(tr, trash_id)
                self._trash_row(p, t, owner, trash_id, "dir" if kind == "dir" else "file", size)
            except Exception:  # no Trash entry: their file goes back to its name, and the commit fails
                paths.exchange(tr, trash_id, d, t.parts[-1])
                os.rename(trash_id, tmp, src_dir_fd=tr, dst_dir_fd=up)
                raise
        self._trashed(p, t, trash_id, size)

    @staticmethod
    def _drop(up: int, tmp: str, placed: os.stat_result) -> None:
        """Leave no joined file behind. Only our own: after a swap that name can hold somebody's save."""
        try:
            if os.path.samestat(os.stat(tmp, dir_fd=up, follow_symlinks=False), placed):
                os.unlink(tmp, dir_fd=up)
        except FileNotFoundError:
            pass

    @staticmethod
    def _read_chunk(d: int, digest: str) -> bytes | None:
        try:
            fd = os.open(digest, paths.O_FILE_READ, dir_fd=d)
        except OSError:
            return None
        try:
            parts = []
            while block := os.read(fd, CHUNK_LIMIT):
                parts.append(block)
            data = b"".join(parts)
        finally:
            os.close(fd)
        return data if hashlib.sha256(data).hexdigest() == digest else None

    # ---- versions -----------------------------------------------------------------------
    def _latest(self, root: Root, file_id: str) -> VersionRow | None:
        with self.db.session() as s:
            q = select(VersionRow).where(VersionRow.root == root.id, VersionRow.file_id == file_id)
            return s.scalars(q.order_by(VersionRow.revision.desc(), VersionRow.created_at.desc()).limit(1)).first()

    def _keep_previous(self, t: Target, look: Look) -> bool:
        """The bytes about to be replaced are a version already unless they came from outside sync; then cut them now.
        False: the file changed while it was read."""
        root, cur = t.root, look.row
        last = self._latest(root, cur.file_id)
        if last is not None and look.digest == "sha256:" + last.sha256:
            return True
        manifest, whole = [], hashlib.sha256()
        with self.files._space(root) as space, paths.dir_at(space, t.parts[:-1]) as d, self._chunks_dir(root) as cd:
            fd, _st = paths.open_file_at(d, t.parts[-1])
            try:
                buf, eof = bytearray(), False
                while buf or not eof:
                    while not eof and len(buf) < CHUNK_MAX:
                        block = os.read(fd, 1 << 20)
                        eof = not block
                        buf += block
                    if not buf:
                        break
                    n = cut_point(buf)
                    piece = bytes(buf[:n])
                    del buf[:n]
                    whole.update(piece)
                    digest = hashlib.sha256(piece).hexdigest()
                    self._write_chunk(cd, digest, piece)
                    manifest.append({"hash": digest, "size": n})
            finally:
                os.close(fd)
        if "sha256:" + whole.hexdigest() != look.digest:
            return False
        self._add_version(root, cur, manifest, sum(c["size"] for c in manifest), whole.hexdigest(), "hub", None)
        return True

    def _add_version(self, root: Root, row: IndexRow, chunks: list[dict], size: int, sha256: str,
                     origin: str, by: str | None) -> VersionRow:
        v = VersionRow(id=new_id("ver"), root=root.id, file_id=row.file_id, path=row.path, revision=row.revision,
                       size=size, sha256=sha256, chunks=[[c["hash"], c["size"]] for c in chunks], origin=origin,
                       created_by=by, created_at=self.files.clock())
        with self.db.session.begin() as s:
            s.add(v)
        return v

    def _prune(self, root: Root, file_id: str) -> int:
        """Drop the file's versions past `keep`, then the chunks no version of this root still names
        and no device has sent or asked about within CHUNK_TTL (an upload in progress keeps its chunks)."""
        with self.db.session.begin() as s:
            q = select(VersionRow).where(VersionRow.root == root.id, VersionRow.file_id == file_id)
            rows = list(s.scalars(q.order_by(VersionRow.revision.desc(), VersionRow.created_at.desc())))
            old = rows[self.keep:]
            if not old:
                return 0
            dropped = {c[0] for v in old for c in v.chunks}
            s.execute(delete(VersionRow).where(VersionRow.id.in_([v.id for v in old])))
            s.flush()
            still = {c[0] for v in s.scalars(select(VersionRow).where(VersionRow.root == root.id)) for c in v.chunks}
        now = time.time()
        with self._chunks_dir(root) as d:
            for h in dropped - still:
                if not self._leased(d, h, now):
                    self._unlink(d, h)
        return len(old)

    def sweep(self, root: Root, force: bool = False) -> int:
        """Remove chunks (and interrupted .part writes) that no version names once their lease ran out:
        an abandoned upload's chunks do not stay on the disk. Runs at most every SWEEP_EVERY per root."""
        mono = time.monotonic()
        last = self._swept.get(root.id)
        if not force and last is not None and mono - last < SWEEP_EVERY:
            return 0
        self._swept[root.id] = mono
        with self.db.session() as s:
            named = {c[0] for v in s.scalars(select(VersionRow).where(VersionRow.root == root.id)) for c in v.chunks}
        now, removed = time.time(), 0
        with self._chunks_dir(root) as d:
            for name in os.listdir(d):
                is_part = name.startswith(".") and name.endswith(".part")
                if (is_part or (HEX64.match(name) and name not in named)) and not self._leased(d, name, now):
                    removed += self._unlink(d, name)
        return removed

    @staticmethod
    def _unlink(d: int, name: str) -> int:
        try:
            os.unlink(name, dir_fd=d)
            return 1
        except FileNotFoundError:
            return 0

    def versions(self, p: Principal, root: str | None, path: str | None) -> dict:
        t = self.files.target(p, root, path, "read")
        cur = self._current(t.root, t.parts) if t.parts else None
        if cur is None or cur.type != "file":
            raise FilesError(404, "not_found", "no such file")
        with self.db.session() as s:
            q = select(VersionRow).where(VersionRow.root == t.root.id, VersionRow.file_id == cur.file_id)
            rows = list(s.scalars(q.order_by(VersionRow.revision.desc(), VersionRow.created_at.desc())))
        self.files._audit_read(p, "sync.versions", t)
        return {"root": t.root.id, "path": t.path, "id": cur.file_id, "revision": cur.revision,
                "versions": [{"id": v.id, "revision": v.revision, "size": v.size, "sha256": v.sha256,
                              "chunks": len(v.chunks), "origin": v.origin, "created_by": v.created_by,
                              "created_at": iso(aware(v.created_at)),
                              "current": cur.hash == "sha256:" + v.sha256 and v.revision == cur.revision}
                             for v in rows]}


__all__ = ["CHUNK_AVG", "CHUNK_LIMIT", "CHUNK_MAX", "CHUNK_MIN", "CHUNK_TTL", "ChunksMissing", "MANIFEST_MAX_CHUNKS",
           "StaleBase", "Transfer", "VERSIONS_KEEP", "VersionRow", "cut_point", "manifest_of"]
