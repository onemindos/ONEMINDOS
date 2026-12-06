# SPDX-License-Identifier: Apache-2.0
"""Read side of the audit log: list, get and verify (contract §12.16, API.md §5.7).

The log stays the append-only, hash-chained JSONL file of audit.py; nothing here writes to it.
Who sees what (§12.6 role defaults, F-19):
- person owner or adult (`audit:read`): all records visible to their role;
- agent (`audit:read:own`): records it wrote, plus records about actions it requested;
- anyone else (guest, child): 403.
"""

from __future__ import annotations

import fnmatch
import json
import zlib
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path

from .audit import GENESIS, PRUNED_EVENT, KeyedCheck, chain_anchored, chain_hash, checkpoint_path, iter_lines, segments
from .auth import Principal
from .boxbundle import CONFIG_APPLY
from .filesig import cache_signature

FULL_READERS = {("person", "owner"), ("person", "adult")}
DEFAULT_LIMIT = 100
MAX_LIMIT = 500


def can_read_all(p: Principal) -> bool:
    return (p.kind, p.role) in FULL_READERS


def can_read_own(p: Principal) -> bool:
    return can_read_all(p) or p.kind == "agent"


def iter_records(path: Path, start: int = 0) -> Iterator[tuple[int, dict]]:
    """Yield (byte offset after the line, record) for each parseable line from `start`."""
    if not path.exists():
        return
    with path.open("rb") as fh:
        fh.seek(start)
        pos = start
        for raw in fh:
            if not raw.endswith(b"\n"):
                break  # a line still being written
            pos += len(raw)
            if not raw.strip():
                continue
            try:
                rec = json.loads(raw)
            except ValueError:
                continue
            if isinstance(rec, dict) and isinstance(rec.get("seq"), int):
                yield pos, rec


def iter_all_records(path: Path, min_seq: int = 0) -> Iterator[dict]:
    """Every parseable record across closed segments and the active file, skipping old segments."""
    for raw in iter_lines(path, min_seq):
        if not raw.strip():
            continue
        try:
            rec = json.loads(raw)
        except ValueError:
            continue
        if isinstance(rec, dict) and isinstance(rec.get("seq"), int):
            yield rec


def parse_time(value: str | None, name: str) -> datetime | None:
    """An RFC 3339 filter bound as an aware UTC datetime; ValueError names the bad parameter.

    Records are compared as instants, not strings: "...12Z" and "...12.5Z" or "+01:00" offsets
    do not sort correctly as text.
    """
    if value is None or value == "":
        return None
    try:
        t = datetime.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{name} must be an RFC 3339 time, e.g. 2026-11-12T09:00:00Z") from None
    if t.tzinfo is None:
        raise ValueError(f"{name} must carry a time zone (Z or an offset)")
    return t.astimezone(UTC)


def _record_time(rec: dict) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(rec.get("ts", "")))
    except ValueError:
        return None
    return t if t.tzinfo is not None else t.replace(tzinfo=UTC)


def glob_any(patterns: str | None, value: str | None) -> bool:
    """§12.1 filter: comma means OR, `*` is a glob. None matches everything."""
    if not patterns:
        return True
    if value is None:
        return False
    return any(fnmatch.fnmatchcase(value, p.strip()) for p in patterns.split(",") if p.strip())


def event_location(record: dict, key: str) -> str | None:
    data = record.get("data") or {}
    if not isinstance(data, dict):
        return None
    for source in (data, data.get("payload"), data.get("resource")):
        if not isinstance(source, dict):
            continue
        if isinstance(value := source.get(key), str):
            return value
        if source.get("kind") == key.removesuffix("_id") and isinstance(value := source.get("id"), str):
            return value
    return None
def _has_private_config_patch(rec: dict) -> bool:
    data = rec.get("data") or {}
    params = data.get("params")
    # Older denial records omitted the action type. Recognize the config.apply parameter shape.
    return isinstance(params, dict) and "patch" in params and (
        data.get("type") == CONFIG_APPLY or {"revision", "base_revision", "source_sha256"} <= params.keys()
    )


class AuditReader:
    def __init__(self, path: Path, clock: Callable[[], datetime], owned_action_ids: Callable[[str], set[str]],
                 key: bytes | None = None):
        self.path = path
        self.key = key  # the box's audit key: keyed MACs and the signed checkpoint (audit.py)
        self.clock = clock
        self.owned_action_ids = owned_action_ids
        self._verify_cache: tuple[tuple, dict] | None = None

    def visible(self, p: Principal) -> Callable[[dict], bool]:
        if p.is_owner:
            return lambda rec: True
        if can_read_all(p):
            return lambda rec: not _has_private_config_patch(rec)
        own = self.owned_action_ids(p.id)

        def check(rec: dict) -> bool:
            who = rec.get("principal") or {}
            return not _has_private_config_patch(rec) and (
                who.get("id") == p.id and who.get("kind") == p.kind or rec.get("action_id") in own
            )

        return check

    def list(
        self,
        p: Principal,
        *,
        after_seq: int | None = None,
        before_seq: int | None = None,
        event: str | None = None,
        principal_id: str | None = None,
        action_id: str | None = None,
        node_id: str | None = None,
        place_id: str | None = None,
        since: str | None = None,
        until: str | None = None,
        limit: int = DEFAULT_LIMIT,
    ) -> tuple[list[dict], bool]:
        """Matching records in seq order and whether more follow the last one returned.

        Raises ValueError for a `since` or `until` that is not an RFC 3339 time.
        """
        t_since, t_until = parse_time(since, "since"), parse_time(until, "until")
        ok = self.visible(p)
        out: list[dict] = []
        for rec in iter_all_records(self.path, (after_seq or 0) + 1):
            seq = rec["seq"]
            if after_seq is not None and seq <= after_seq:
                continue
            if before_seq is not None and seq >= before_seq:
                break
            if not ok(rec) or not glob_any(event, rec.get("event")):
                continue
            if principal_id and (rec.get("principal") or {}).get("id") != principal_id:
                continue
            if action_id and rec.get("action_id") != action_id:
                continue
            if node_id and event_location(rec, "node_id") != node_id:
                continue
            if place_id and event_location(rec, "place_id") != place_id:
                continue
            if t_since or t_until:
                ts = _record_time(rec)
                if ts is None or (t_since and ts < t_since) or (t_until and ts >= t_until):
                    continue
            if len(out) == limit:
                return out, True
            out.append(rec)
        return out, False

    def get(self, p: Principal, seq: int) -> dict | None:
        ok = self.visible(p)
        for rec in iter_all_records(self.path, seq):
            if rec["seq"] == seq:
                return rec if ok(rec) else None
            if rec["seq"] > seq:
                break
        return None

    def verify(self, from_seq: int | None = None) -> dict:
        """Recompute the chain. A full check is cached until the file changes (#364).

        The cache key is filesig.cache_signature: (size, mtime) alone missed a same-size change
        within one kernel tick, so verify() could report the old "ok" for a tampered log. A file
        whose ctime is younger than the racy window is verified again on every call."""
        try:
            sig = cache_signature(self.path.stat())
            # The live file's signature plus the names of the rotated segments: pruning or rotating
            # changes the chain without touching the live file's stat.
            # The signed checkpoint too: replacing only it changes the answer.
            cp = checkpoint_path(self.path)
            cp_sig = cache_signature(cp.stat()) if cp.exists() else ()
            key = None if sig is None or cp_sig is None else (sig, tuple(p.name for _, _, p in segments(self.path)), cp_sig)
        except OSError:
            key = None
        if from_seq is None and key is not None and self._verify_cache and self._verify_cache[0] == key:
            return self._verify_cache[1]
        result = verify_file(self.path, from_seq, self.key)
        result["checked_at"] = self.clock().isoformat().replace("+00:00", "Z")
        if from_seq is None:
            self._verify_cache = (key, result) if key is not None else None
        return result


def verify_lines(lines: Iterator[bytes], from_seq: int | None = None, anchored: bool = False,
                 keyed: KeyedCheck | None = None) -> dict:
    """The audit.py rule, reporting the first bad seq. Shared by the API and its tests. `keyed` adds the keyed
    MACs and the signed checkpoint (audit.KeyedCheck)."""
    keyed = keyed or KeyedCheck(None, None)
    prev, n, head = GENESIS, 0, None
    anchor, accounted, first = None, False, True
    lines = iter(lines)
    while True:
        try:
            raw = next(lines)
        except StopIteration:
            break
        except (EOFError, OSError, zlib.error) as exc:
            return _bad(n, head, n + 1, f"seq {n + 1}: audit segment is damaged ({type(exc).__name__})")
        if not raw.strip():
            continue
        bad_seq = n + 1
        try:
            rec = json.loads(raw)
            got_prev, got_hash = rec.pop("prev_hash"), rec.pop("hash")
        except (ValueError, KeyError, TypeError, AttributeError):
            return _bad(n, head, bad_seq, f"seq {bad_seq}: not a JSON audit record")
        seq = rec.get("seq")
        if first and anchored and isinstance(seq, int):
            # Oldest history was pruned: the chain starts from the prev_hash an audit.pruned
            # event later in the chain must account for.
            prev, n, anchor = got_prev, seq - 1, (seq - 1, got_prev)
        first = False
        if from_seq is not None and isinstance(seq, int) and seq < from_seq:
            # Before the range: only follow the chain (and what the keyed check needs to know).
            keyed.record(rec, got_prev, got_hash)
            prev, n, head = got_hash, seq, {"seq": seq, "hash": got_hash}
            continue
        if got_prev != prev:
            return _bad(n, head, bad_seq, f"seq {bad_seq}: prev_hash does not match the previous record")
        if seq != n + 1:
            return _bad(n, head, bad_seq, f"seq {seq!r} out of order (expected {bad_seq})")
        if chain_hash(prev, rec) != got_hash:
            return _bad(n, head, bad_seq, f"seq {bad_seq}: hash mismatch (record changed after it was written)")
        why = keyed.record(rec, prev, got_hash)
        if why:
            return _bad(n, head, bad_seq, why)
        if anchor and rec.get("event") == PRUNED_EVENT:
            d = rec.get("data") or {}
            accounted = accounted or (d.get("through_seq"), d.get("through_hash")) == anchor
        prev, n, head = got_hash, seq, {"seq": seq, "hash": got_hash}
    if anchor and not accounted:
        return _bad(n, head, n + 1, "old records are missing and no audit.pruned event in the chain accounts for them")
    why, checkpoint = keyed.finish(n)
    if why:
        return {**_bad(n, head, n + 1, why), "last_checkpoint": checkpoint}
    return {"ok": True, "records": n, "head": head, "first_bad_seq": None, "reason": "ok", "last_checkpoint": checkpoint}


def _bad(n: int, head: dict | None, seq: int, reason: str) -> dict:
    return {"ok": False, "records": n, "head": head, "first_bad_seq": seq, "reason": reason, "last_checkpoint": None}


def verify_file(path: Path, from_seq: int | None = None, key: bytes | None = None) -> dict:
    return verify_lines(iter_lines(path), from_seq, chain_anchored(path), KeyedCheck(key, path))
