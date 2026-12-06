"""Hash-chained JSONL audit log (contract section 3 "Audit"; v0 subset of D-B9.7).

Each line is one JSON object:

    {"seq": 7, "ts": "...", "event": "action.approved", "principal": {...},
     "action_id": "...", "data": {...}, "prev_hash": "<64 hex>", "hash": "<64 hex>"}

    hash = sha256(prev_hash + canonical_json(line without prev_hash and hash))

canonical_json = sorted keys, no whitespace, UTF-8. The first line uses prev_hash = 64 zeros.
Changing, removing or reordering any earlier line breaks every later hash, which verify() detects.
Every appended line is also published to NATS subject onemind.audit when NATS is connected.

Keyed chain and signed checkpoints (endpoint audit 2026-12-06; H-10). The plain chain shows a changed
line, but anyone who can write the file can recompute every hash after an edit, or cut the tail off,
and it still checks. With the box's audit key (`audit.key`, 32 random bytes, 0600, made once):

- every new line carries `"mac"`: HMAC-SHA256(key, "onemind-audit-v1" NUL prev_hash NUL
  canonical_json(line without prev_hash, hash and mac)). The mac is inside the hashed body, so tools
  that only check the plain chain (deploy/verify, the Go SDK, backups) keep working unchanged;
- in a log that already has unkeyed lines, the first keyed line is the event `audit.keyed` (from_seq,
  key_id); a new log is keyed from its first line. After the first keyed line every line must carry a
  valid mac, so stripping them is reported. Lines written before the key stay verifiable by the plain
  chain (the migration: nothing old is rewritten);
- every CHECKPOINT_EVERY lines (and at each start) the gateway writes `<log>.checkpoint`: {seq, hash,
  mac} signed with the key, durably (temp file, fsync, rename). verify() reports a log that ends before
  the checkpoint or whose line at that seq differs (records removed or rewritten), and a checkpoint
  that is missing or forged. A start that finds the log shorter than its checkpoint records
  `audit.checkpoint_mismatch` in the chain, so the evidence stays.
"""

from __future__ import annotations

import gzip
import hmac
import zlib
import hashlib
import json
import logging
import os
import re
import sys
import threading
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path

log = logging.getLogger("onemind.audit")

GENESIS = "0" * 64
AUDIT_SUBJECT = "onemind.audit"
PRUNED_EVENT = "audit.pruned"
KEYED_EVENT = "audit.keyed"
MISMATCH_EVENT = "audit.checkpoint_mismatch"
CHECKPOINT_EVERY = 32
_MAC_TAG = b"onemind-audit-v1\0"
_CP_TAG = b"onemind-audit-checkpoint-v1\0"
# The active file is compressed into a segment once it reaches this size. A record is about 1.4 KB
# as JSON; gzip makes a segment roughly a quarter of that, so the log costs well under 1 KB per
# event on disk instead of growing without bound in one file.
DEFAULT_MAX_BYTES = 16 * 1024 * 1024
_SEGMENT = re.compile(r"\.(\d{12})-(\d{12})\.gz$")


def segments(path: Path) -> list[tuple[int, int, Path]]:
    """Closed, compressed segments next to the active file as (first seq, last seq, path), oldest first."""
    found = []
    if path.parent.is_dir():
        for p in path.parent.glob(glob_escape(path.name) + ".*.gz"):
            m = _SEGMENT.search(p.name[len(path.name):])
            if m and p.name == f"{path.name}.{m.group(1)}-{m.group(2)}.gz":
                found.append((int(m.group(1)), int(m.group(2)), p))
    return sorted(found)


def glob_escape(name: str) -> str:
    return re.sub(r"([*?\[])", r"[\1]", name)


def chain_anchored(path: Path) -> bool:
    """True when the oldest history was pruned, so the chain starts from a recorded anchor."""
    segs = segments(path)
    return bool(segs) and segs[0][0] > 1


def iter_lines(path: Path, min_seq: int = 0) -> Iterator[bytes]:
    """Every line of the log in order: closed segments, then the active file.

    Segments whose last seq is below min_seq are skipped without being decompressed.
    """
    for _first, last, seg in segments(path):
        if last < min_seq:
            continue
        with gzip.open(seg, "rb") as fh:
            yield from fh
    if path.exists():
        with path.open("rb") as fh:
            yield from fh


def _last_record(seg: Path) -> dict | None:
    """The last readable record. A damaged segment yields what precedes the damage, so the
    gateway still starts and verify() reports the damage instead of the start-up crashing."""
    rec = None
    try:
        with gzip.open(seg, "rb") as fh:
            for line in fh:
                if line.strip():
                    rec = _record(line)
    except (EOFError, OSError, zlib.error):
        pass
    return rec


_SURROGATES = re.compile("[\ud800-\udfff]")


def clean(value: object) -> object:
    """V-07: audit text is always valid UTF-8, so the chain hash (which encodes the record as UTF-8) and the
    JSONL file can never fail on it. A lone UTF-16 surrogate (also what invalid UTF-8 becomes after
    surrogateescape) turns into U+FFFD; bytes are decoded with replacement. Valid text is returned unchanged."""
    if isinstance(value, str):
        return _SURROGATES.sub("\ufffd", value) if _SURROGATES.search(value) else value
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).decode("utf-8", "replace")
    if isinstance(value, dict):
        return {clean(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    return value


def canonical_json(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def chain_hash(prev_hash: str, body: dict) -> str:
    return hashlib.sha256((prev_hash + canonical_json(body)).encode("utf-8")).hexdigest()


def record_mac(key: bytes, prev_hash: str, body: dict) -> str:
    """The keyed MAC of a line: its place in the chain (prev_hash) and its content, without the mac itself."""
    plain = {k: v for k, v in body.items() if k != "mac"}
    return hmac.new(key, _MAC_TAG + prev_hash.encode() + b"\0" + canonical_json(plain).encode("utf-8"),
                    hashlib.sha256).hexdigest()


def checkpoint_mac(key: bytes, seq: int, digest: str) -> str:
    return hmac.new(key, _CP_TAG + f"{seq}\0{digest}".encode(), hashlib.sha256).hexdigest()


def key_id(key: bytes) -> str:
    return hashlib.sha256(b"onemind-audit-key-id\0" + key).hexdigest()[:16]


def checkpoint_path(path: Path) -> Path:
    return path.with_name(path.name + ".checkpoint")


def read_checkpoint(path: Path) -> dict | None:
    """The checkpoint beside the log as written ({seq, hash, mac}), or None when there is none. A file that
    cannot be read as one is returned as {"unreadable": True}."""
    try:
        raw = checkpoint_path(path).read_bytes()
    except FileNotFoundError:
        return None
    except OSError:
        return {"unreadable": True}
    try:
        cp = json.loads(raw)
        if isinstance(cp, dict) and type(cp.get("seq")) is int and isinstance(cp.get("hash"), str) \
                and isinstance(cp.get("mac"), str):
            return cp
    except (ValueError, UnicodeError):
        pass
    return {"unreadable": True}


def load_key(path: Path) -> bytes:
    """The box's audit key: 32 random bytes (hex, 0600), created once (keyfile.create_once)."""
    from .keyfile import create_once

    try:
        key = bytes.fromhex(path.read_text().strip())
    except FileNotFoundError:
        path.parent.mkdir(parents=True, exist_ok=True)
        key = os.urandom(32)
        if not create_once(path, key.hex().encode()):
            key = bytes.fromhex(path.read_text().strip())
    if len(key) != 32:
        raise ValueError(f"{path.name} must hold 32 bytes")
    return key


class KeyedCheck:
    """The keyed part of verify(), shared with auditread.verify_lines. Feed it every record in order."""

    def __init__(self, key: bytes | None, path: Path | None):
        self.key = key
        self.keyed = False
        self.mismatch: dict | None = None
        self.hashes: dict[int, str] = {}
        self.cp = read_checkpoint(path) if (key is not None and path is not None) else None
        self.want = self.cp.get("seq") if self.cp and not self.cp.get("unreadable") else None

    def record(self, rec: dict, prev: str, digest: str) -> str | None:
        """rec without prev_hash and hash. Returns why it fails, or None."""
        if self.key is None:
            return None
        seq = rec.get("seq")
        if seq == self.want:
            self.hashes[seq] = digest
        mac = rec.get("mac")
        if mac is not None:
            if not isinstance(mac, str) or not hmac.compare_digest(mac, record_mac(self.key, prev, rec)):
                return f"seq {seq}: the keyed MAC does not match (record forged, or written with another key)"
            self.keyed = True
        elif self.keyed:
            return f"seq {seq}: no keyed MAC after the chain was keyed (MACs stripped or record forged)"
        if rec.get("event") == KEYED_EVENT and mac is None:
            return f"seq {seq}: the audit.keyed marker has no keyed MAC"
        if rec.get("event") == MISMATCH_EVENT and self.mismatch is None:
            self.mismatch = rec
        return None

    def finish(self, last_seq: int) -> tuple[str | None, dict | None]:
        """(why it fails or None, last_checkpoint for the API)."""
        if self.key is None:
            return None, None
        if self.mismatch is not None:
            d = self.mismatch.get("data") or {}
            return (f"seq {self.mismatch.get('seq')}: at a start the log ended at seq {d.get('log_seq')} but the "
                    f"signed checkpoint covered seq {d.get('checkpoint_seq')}: records were removed or rewritten"), None
        cp = self.cp
        if cp is None:  # the gateway writes one at every start, so a log with lines and no checkpoint lost it
            return ("the signed checkpoint is missing" if (self.keyed or last_seq) else None), None
        if cp.get("unreadable"):
            return "the signed checkpoint cannot be read", {"ok": False}
        view = {"seq": cp["seq"], "hash": cp["hash"], "ok": False}
        if not hmac.compare_digest(cp["mac"], checkpoint_mac(self.key, cp["seq"], cp["hash"])):
            return "the signed checkpoint's signature does not match (forged or another key)", view
        if cp["seq"] > last_seq:
            return (f"the log ends at seq {last_seq} but the signed checkpoint covers seq {cp['seq']}: "
                    "records were removed"), view
        if self.hashes.get(cp["seq"], GENESIS if cp["seq"] == 0 else None) != cp["hash"]:
            return f"seq {cp['seq']} differs from the signed checkpoint: records were rewritten", view
        view["ok"] = True
        return None, view


def _record(line: str | bytes) -> dict:
    """Read one unambiguous UTF-8 object, including nested objects.

    Last-key-wins JSON would let different readers see different events in the same chain.
    Use the same decoder for verification and crash recovery.
    """
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    if isinstance(line, bytes):
        line = line.decode("utf-8")
    rec = json.loads(line, object_pairs_hook=unique)
    if not isinstance(rec, dict):
        raise ValueError("audit record is not an object")
    return rec


class AuditLog:
    def __init__(
        self,
        path: Path,
        clock: Callable[[], datetime],
        publish: Callable[[str, bytes], None] | None = None,
        max_bytes: int | None = DEFAULT_MAX_BYTES,
        keep_segments: int | None = None,
        key: bytes | None = None,
        checkpoint_every: int = CHECKPOINT_EVERY,
    ):
        """max_bytes: compress the active file into a segment at this size (None = never).

        keep_segments: keep only the newest N segments (None = keep all). Older ones are deleted
        and an audit.pruned event, inside the chain, records the seq and hash the chain resumes
        from, so verify still works on what is left.
        """
        self.max_bytes = max_bytes
        self.keep_segments = keep_segments
        self.path = path
        self.clock = clock
        self.publish = publish
        # Called with no argument after each line is on disk (the live event fan-out reads it, #606).
        self.listeners: list[Callable[[], None]] = []
        self._lock = threading.Lock()  # orders lines in the chain and the file write
        self._sync_lock = threading.Lock()  # one fsync at a time; waiters share it (group commit)
        self._written = 0  # lines written (flushed to the OS), guarded by _lock
        self._synced = 0  # lines known to be on disk, guarded by _sync_lock
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.key = key  # keyed chain and signed checkpoints (module docstring); None: the plain chain only
        self.checkpoint_every = max(1, checkpoint_every)
        self._cp_lock = threading.Lock()
        self._cp_seq = 0
        self._since_cp = 0
        self._head_keyed = False
        self._seq, self._last_hash, recovered = self._resume()
        if key is not None:
            self._start_keyed()
        if recovered is not None:
            log.warning("audit log had an incomplete tail; moved it to %s", recovered["moved_to"])
            self.append("audit.recovered", None, None, recovered)
        if key is not None:
            self._checkpoint(self._seq, self._last_hash)

    def _start_keyed(self) -> None:
        """At a start: say in the chain when the log is shorter than (or differs from) its signed checkpoint,
        then begin keying with the audit.keyed marker when the head is not keyed yet."""
        assert self.key is not None
        cp = read_checkpoint(self.path)
        if cp is not None:
            forged = cp.get("unreadable") or not hmac.compare_digest(
                cp["mac"], checkpoint_mac(self.key, cp["seq"], cp["hash"]))
            behind = not forged and (cp["seq"] > self._seq or (cp["seq"] == self._seq and cp["hash"] != self._last_hash))
            if forged or behind:
                log.error("audit log does not match its signed checkpoint (records removed or rewritten)")
                self.append(MISMATCH_EVENT, None, None, {
                    "checkpoint_seq": None if forged else cp["seq"], "checkpoint_hash": None if forged else cp["hash"],
                    "log_seq": self._seq, "reason": "checkpoint unreadable or forged" if forged else "log behind checkpoint"})
        if self._seq and not self._head_keyed:  # an empty log is keyed from its first line: no marker needed
            self.append(KEYED_EVENT, None, None, {"from_seq": self._seq + 1, "key_id": key_id(self.key)})

    def _checkpoint(self, seq: int, digest: str) -> None:
        """Write the signed checkpoint durably (temp file, fsync, rename, fsync the folder). Never moves back."""
        assert self.key is not None
        with self._cp_lock:
            if seq < self._cp_seq:
                return
            target = checkpoint_path(self.path)
            tmp = target.with_name(target.name + ".tmp")
            data = canonical_json({"seq": seq, "hash": digest, "mac": checkpoint_mac(self.key, seq, digest)})
            try:
                with tmp.open("w", encoding="utf-8") as fh:
                    fh.write(data + "\n")
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp, target)
                _fsync_dir(target.parent)
            except OSError:  # the log itself is the record; a missed checkpoint is retried at the next one
                log.exception("audit checkpoint not written")
                return
            self._cp_seq, self._since_cp = seq, 0

    @staticmethod
    def _parse_record(line: bytes) -> dict | None:
        """A line that parses and whose own hash is right, else None."""
        try:
            rec = _record(line)
            body = {k: v for k, v in rec.items() if k not in ("prev_hash", "hash")}
            if type(rec["seq"]) is int and chain_hash(rec["prev_hash"], body) == rec["hash"]:
                return rec
        except (ValueError, KeyError, TypeError, UnicodeError):
            pass
        return None

    def _resume(self) -> tuple[int, str, dict | None]:
        """Continue the chain after a restart from the last complete, self-consistent line.

        A crash or power loss can leave a partial last line. Instead of refusing to start, the
        bytes after the last good line are moved to <name>.corrupt (appended, never lost), the
        file is truncated there, and the caller writes an audit.recovered event. Damage earlier
        in the file is left in place for verify() to report.
        """
        segs = segments(self.path)
        if segs and self.path.exists():
            # A crash after the segment was saved but before the active file was emptied leaves
            # the same records in both places; the segment is complete, so empty the file.
            first_line = next((ln for ln in self.path.read_bytes().splitlines() if ln.strip()), None)
            rec = self._parse_record(first_line) if first_line else None
            if rec is not None and rec["seq"] <= segs[-1][1]:
                with self.path.open("r+b") as fh:
                    fh.truncate(0)
                    os.fsync(fh.fileno())
        if not self.path.exists():
            return self._after_segments(segs)
        data = self.path.read_bytes()
        seq, last_hash, good_end, pos = 0, GENESIS, 0, 0
        for line in data.splitlines(keepends=True):
            pos += len(line)
            if line.strip():
                rec = self._parse_record(line)
                if rec is not None:
                    seq, last_hash, good_end = rec["seq"], rec["hash"], pos
                    self._head_keyed = "mac" in rec
        if good_end == 0:
            seq, last_hash = self._after_segments(segs)[:2]
        tail = data[good_end:]
        if not tail.strip():
            if data and not data.endswith(b"\n"):
                with self.path.open("ab") as fh:
                    fh.write(b"\n")
            return seq, last_hash, None
        corrupt = self.path.with_name(self.path.name + ".corrupt")
        with corrupt.open("ab") as fh:
            fh.write(tail if tail.endswith(b"\n") else tail + b"\n")
            fh.flush()
            os.fsync(fh.fileno())
        with self.path.open("r+b") as fh:
            fh.truncate(good_end)
            if good_end and not data[:good_end].endswith(b"\n"):
                fh.seek(good_end)
                fh.write(b"\n")
            fh.flush()
            os.fsync(fh.fileno())
        return seq, last_hash, {"moved_bytes": len(tail), "moved_to": corrupt.name}

    def _sync_to(self, mine: int) -> None:
        """Return once line number `mine` is on disk. Group commit.

        append() returns (and the caller acknowledges the request) only after the line is fsynced,
        so no acknowledged event is lost on a crash. The fsync runs outside the chain lock: while
        one thread waits for the disk, other threads write their lines, and the next fsync makes
        all of them durable together. An unloaded writer still costs one fsync per line; N
        concurrent writers cost about one fsync per batch instead of N.
        """
        with self._sync_lock:
            if self._synced >= mine:  # an earlier fsync already covered this line
                return
            with self._lock:
                upto = self._written
            fd = os.open(self.path, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
            self._synced = upto

    def _after_segments(self, segs: list[tuple[int, int, Path]]) -> tuple[int, str, None]:
        if not segs:
            return 0, GENESIS, None
        rec = _last_record(segs[-1][2])
        if rec is None:
            raise ValueError(f"audit segment {segs[-1][2].name} is empty")
        self._head_keyed = "mac" in rec
        return rec["seq"], rec["hash"], None

    def _rotate(self) -> None:
        """Compress the active file into a closed segment, then empty it (the chain carries on)."""
        first = next(
            (r["seq"] for ln in self.path.read_bytes().splitlines() if ln.strip()
             and (r := self._parse_record(ln)) is not None),
            None,
        )
        if first is None:
            return
        seg = self.path.with_name(f"{self.path.name}.{first:012d}-{self._seq:012d}.gz")
        tmp = seg.with_name(seg.name + ".tmp")
        with self.path.open("rb") as src, tmp.open("wb") as out:
            with gzip.GzipFile(fileobj=out, mode="wb", mtime=0) as gz:
                while chunk := src.read(1 << 20):
                    gz.write(chunk)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, seg)
        _fsync_dir(seg.parent)
        with self.path.open("r+b") as fh:
            fh.truncate(0)
            os.fsync(fh.fileno())
        self._prune()

    def _prune(self) -> None:
        segs = segments(self.path)
        if self.keep_segments is None or len(segs) <= self.keep_segments:
            return
        drop = segs[: len(segs) - self.keep_segments]
        last = _last_record(drop[-1][2])
        if last is None:
            return
        for _f, _l, p in drop:
            p.unlink()
        _fsync_dir(self.path.parent)
        self._append_locked(PRUNED_EVENT, None, None, {
            "through_seq": last["seq"], "through_hash": last["hash"], "segments": len(drop),
        })

    @property
    def sequence(self) -> int:
        """Latest sequence assigned in this process, without scanning the log."""
        with self._lock:
            return self._seq

    def append(
        self,
        event: str,
        principal: dict | None = None,
        action_id: str | None = None,
        data: dict | None = None,
    ) -> dict:
        with self._lock:
            record, line = self._append_locked(event, principal, action_id, data)
            mine = self._written
            if self.max_bytes and self.path.stat().st_size >= self.max_bytes:
                self._rotate()
        self._sync_to(mine)
        if self.key is not None:  # only after the line is on disk, so a checkpoint never runs ahead of the log
            with self._cp_lock:
                self._since_cp += 1
                due = self._since_cp >= self.checkpoint_every
            if due:
                self._checkpoint(record["seq"], record["hash"])
        if self.publish is not None:
            try:
                self.publish(AUDIT_SUBJECT, line.encode("utf-8"))
            except Exception:  # the file is the record of truth; the bus is best effort
                log.exception("audit publish failed")
        for listener in self.listeners:
            try:
                listener()
            except Exception:  # a live reader failing never fails the write
                log.exception("audit listener failed")
        return record

    def _append_locked(self, event, principal, action_id, data) -> tuple[dict, str]:
        body = {
            "seq": self._seq + 1,
            "ts": self.clock().isoformat().replace("+00:00", "Z"),
            "event": clean(event),
            "principal": clean(principal),
            "action_id": clean(action_id),
            "data": clean(data or {}),
        }
        if self.key is not None:  # inside the hashed body: plain-chain readers keep working
            body["mac"] = record_mac(self.key, self._last_hash, body)
        digest = chain_hash(self._last_hash, body)
        record = {**body, "prev_hash": self._last_hash, "hash": digest}
        line = canonical_json(record) + "\n"
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(line)
            fh.flush()
        self._seq, self._last_hash = body["seq"], digest
        self._written += 1  # made durable by _sync_to (group commit), or by _rotate
        return record, line


def _fsync_dir(d: Path) -> None:
    try:
        fd = os.open(d, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def verify(path: Path, key: bytes | None = None) -> tuple[bool, int, str]:
    """Check the whole chain, across closed segments and the active file.

    Returns (ok, number of lines checked, reason). When old segments were pruned the chain starts
    at the first retained record; its prev_hash must be the one an audit.pruned event inside the
    chain recorded, so deleting history without that event is reported. With the box's audit key,
    also the keyed MACs and the signed checkpoint (module docstring).
    """
    keyed = KeyedCheck(key, path)
    prev = GENESIS
    n = 0
    segs = segments(path)
    if not path.exists() and not segs:
        return True, 0, "no audit log yet"
    anchor: tuple[int, str] | None = None
    accounted = False
    # Decode per line: a text stream may decode a later damaged line while buffering an
    # earlier one, losing the exact verified-prefix count.
    lines = iter_lines(path)
    lineno = 0
    while True:
        try:
            line = next(lines)
        except StopIteration:
            break
        except (EOFError, OSError, zlib.error) as exc:
            return False, n, f"line {lineno + 1}: audit segment is damaged ({type(exc).__name__})"
        lineno += 1
        if not line.strip():
            continue
        try:
            rec = _record(line)
        except (ValueError, UnicodeError):
            return False, n, f"line {lineno}: not JSON"
        got_prev, got_hash = rec.pop("prev_hash", None), rec.pop("hash", None)
        if n == 0 and chain_anchored(path) and type(rec.get("seq")) is int:
            prev, n = got_prev, rec["seq"] - 1
            anchor = (n, got_prev)
        if got_prev != prev:
            return False, n, f"line {lineno}: prev_hash does not match the previous line"
        if type(rec.get("seq")) is not int or rec["seq"] != n + 1:
            return False, n, f"line {lineno}: seq {rec.get('seq')} out of order"
        try:
            digest = chain_hash(prev, rec)
        except UnicodeError:
            return False, n, f"line {lineno}: invalid Unicode in record"
        if digest != got_hash:
            return False, n, f"line {lineno}: hash mismatch (line was altered)"
        why = keyed.record(rec, prev, got_hash)
        if why:
            return False, n, f"line {lineno}: {why}"
        if anchor and rec.get("event") == PRUNED_EVENT:
            d = rec.get("data") or {}
            accounted = accounted or (d.get("through_seq"), d.get("through_hash")) == anchor
        prev = got_hash
        n += 1
    if anchor and not accounted:
        return False, n, "old records are missing and no audit.pruned event in the chain accounts for them"
    why, _ = keyed.finish(n)
    if why:
        return False, n, why
    return True, n, "ok"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: onemind-audit-verify <audit.jsonl>", file=sys.stderr)
        return 2
    log_path = Path(argv[0])
    key_file = log_path.with_name("audit.key")  # beside the log, as the gateway keeps it
    try:
        key = bytes.fromhex(key_file.read_text().strip()) if key_file.exists() else None
    except (OSError, ValueError):
        print(f"cannot read {key_file.name}; checking the plain chain only", file=sys.stderr)
        key = None
    ok, n, reason = verify(log_path, key)
    print(f"{'OK' if ok else 'BROKEN'}: {n} lines verified; {reason}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
