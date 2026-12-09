# SPDX-License-Identifier: Apache-2.0
"""Keyed audit chain and signed checkpoints (endpoint audit 2026-12-06, QUALITY-a-l: audit; H-10).

The plain hash chain shows a changed record, but anyone who can write the file can recompute every hash after an
edit, or cut the tail off, and the chain still checks. With the box's audit key each new record also carries an
HMAC of its place in the chain, and a signed checkpoint (seq, hash) is kept beside the log, so a rewrite or a cut
is reported. Records written before the key existed stay verifiable as before.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from onemind_core.audit import KEYED_EVENT, MISMATCH_EVENT, AuditLog, canonical_json, chain_hash, checkpoint_path, verify
from onemind_core.auditread import verify_file

KEY = b"k" * 32
NOW = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)


def clock():
    return NOW


def write(path, n, key=KEY, every=1):
    log = AuditLog(path, clock, key=key, checkpoint_every=every)
    for i in range(n):
        log.append("test.event", {"id": "owner", "kind": "person"}, None, {"i": i})
    return log


def records(path):
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


def rewrite(path, recs):
    """What an attacker without the key can do: recompute every plain hash after an edit."""
    prev = "0" * 64
    out = []
    for r in recs:
        body = {k: v for k, v in r.items() if k not in ("prev_hash", "hash")}
        h = chain_hash(prev, body)
        out.append(canonical_json({**body, "prev_hash": prev, "hash": h}))
        prev = h
    path.write_text("\n".join(out) + "\n")


def test_keyed_records_and_a_signed_checkpoint_verify(tmp_path):
    path = tmp_path / "audit.jsonl"
    write(path, 5)
    recs = records(path)
    assert all("mac" in r for r in recs) and KEYED_EVENT not in [r["event"] for r in recs]  # keyed from line 1
    ok, n, reason = verify(path, key=KEY)
    assert ok, reason
    assert n == 5
    result = verify_file(path, key=KEY)
    assert result["ok"] and result["last_checkpoint"]["seq"] == 5 and result["last_checkpoint"]["ok"] is True
    assert verify(path)[0]  # the plain chain still checks without the key (deploy/verify, the CLI)


def test_a_rewrite_with_recomputed_hashes_is_reported(tmp_path):
    path = tmp_path / "audit.jsonl"
    write(path, 5)
    recs = records(path)
    recs[3]["data"] = {"i": 999}
    rewrite(path, recs)
    assert verify(path)[0]  # the unkeyed chain cannot tell
    ok, _, reason = verify(path, key=KEY)
    assert not ok and "MAC" in reason
    assert not verify_file(path, key=KEY)["ok"]


def test_stripping_the_macs_is_reported(tmp_path):
    path = tmp_path / "audit.jsonl"
    write(path, 3)
    recs = records(path)
    rewrite(path, recs[:1] + [{k: v for k, v in r.items() if k != "mac"} for r in recs[1:]])
    ok, _, reason = verify(path, key=KEY)
    assert not ok and "MAC" in reason
    # every MAC stripped (a whole new unkeyed chain): the signed checkpoint no longer matches
    rewrite(path, [{k: v for k, v in r.items() if k != "mac"} for r in recs])
    ok, _, reason = verify(path, key=KEY)
    assert not ok and "checkpoint" in reason


def test_cutting_the_tail_is_reported(tmp_path):
    path = tmp_path / "audit.jsonl"
    write(path, 6)
    lines = path.read_text().splitlines(keepends=True)
    path.write_text("".join(lines[:-2]))
    assert verify(path)[0]  # the remaining chain is intact
    ok, _, reason = verify(path, key=KEY)
    assert not ok and "checkpoint" in reason
    result = verify_file(path, key=KEY)
    assert not result["ok"] and result["last_checkpoint"]["seq"] == 6


def test_a_missing_or_forged_checkpoint_is_reported(tmp_path):
    path = tmp_path / "audit.jsonl"
    write(path, 2)
    cp = checkpoint_path(path)
    saved = json.loads(cp.read_text())
    cp.write_text(json.dumps({**saved, "seq": 1}))
    assert not verify(path, key=KEY)[0]
    cp.unlink()
    ok, _, reason = verify(path, key=KEY)
    assert not ok and "checkpoint" in reason


def test_an_old_unkeyed_log_stays_verifiable_and_keying_starts_with_a_marker(tmp_path):
    path = tmp_path / "audit.jsonl"
    old = AuditLog(path, clock)
    for i in range(3):
        old.append("legacy.event", None, None, {"i": i})
    assert verify(path)[0]
    keyed = AuditLog(path, clock, key=KEY, checkpoint_every=1)
    keyed.append("new.event", None, None, {})
    recs = records(path)
    assert [r.get("mac") is None for r in recs] == [True, True, True, False, False]
    assert recs[3]["event"] == KEYED_EVENT and recs[3]["data"]["from_seq"] == 4
    ok, n, reason = verify(path, key=KEY)
    assert ok and n == 5, reason
    # reopening a keyed log adds no second marker
    AuditLog(path, clock, key=KEY, checkpoint_every=1).append("again", None, None, {})
    assert [r["event"] for r in records(path)].count(KEYED_EVENT) == 1
    assert verify(path, key=KEY)[0]


def test_a_log_cut_while_the_gateway_was_off_is_recorded_at_the_next_start(tmp_path):
    path = tmp_path / "audit.jsonl"
    write(path, 6)
    lines = path.read_text().splitlines(keepends=True)
    path.write_text("".join(lines[:-3]))
    AuditLog(path, clock, key=KEY, checkpoint_every=1)  # the next start notices and says so in the chain
    mismatch = [r for r in records(path) if r["event"] == MISMATCH_EVENT]
    assert len(mismatch) == 1 and mismatch[0]["data"]["checkpoint_seq"] == 6
    ok, _, reason = verify(path, key=KEY)
    assert not ok and "checkpoint" in reason


def test_the_gateway_keys_its_log_and_reports_the_checkpoint(client):
    assert client.get("/v1/instance").status_code in (200, 401)
    from conftest import OWNER

    r = client.get("/v1/audit/verify", headers=OWNER)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True, body
    assert body["last_checkpoint"] is not None and body["last_checkpoint"]["ok"] is True
