# SPDX-License-Identifier: Apache-2.0
"""One optional, read-only snapshot for the disposable two-VM filing test."""
import json
from pathlib import Path
import sqlite3
import sys

LIMIT = 64 * 1024
STATE = Path("/var/lib/onemind")
OWNER = {"id": "owner", "kind": "person"}


def tail(path):
    with path.open("rb") as stream:
        size = stream.seek(0, 2)
        stream.seek(max(0, size - LIMIT))
        data = stream.read(min(size, LIMIT))
    if size > LIMIT:
        data = data.partition(b"\n")[2]
    return data.split(b"\n")[:-1]  # only complete lines, even if the writer is active


def classify(db, lines, key, app):
    state = "unknown"
    receipt = "unknown"
    if db is not None:
        try:
            row = db.execute(
                "SELECT type, state, params, requested_by FROM actions WHERE idempotency_key = ?",
                (key,),
            ).fetchone()
            if row is None:
                state = "not-seen"
            elif (row[0] == "app.install" and json.loads(row[2]) == {"app_id": app}
                  and json.loads(row[3]) == OWNER):
                state = {"requested": "requested", "awaiting_approval": "awaiting-approval"}.get(
                    row[1], "other-committed",
                )
                receipt = "observed"
        except (sqlite3.Error, ValueError, TypeError, RecursionError):
            pass
    for line in lines or ():
        try:
            entry = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(entry, dict) or not isinstance(entry.get("data"), dict):
            continue
        data = entry["data"]
        if (entry.get("event") == "action.rejected"
                and entry.get("principal") == {**OWNER, "role": "owner"}
                and data.get("attempted") == "request action"
                and data.get("type") == "app.install"
                and data.get("idempotency_key") == key
                and data.get("params") == {"app_id": app}):
            receipt = "observed"
    return {"receipt": receipt, "ledger": state}



def main(key, app):
    db = None
    try:
        db = sqlite3.connect((STATE / "onemind.db").as_uri() + "?mode=ro", uri=True, timeout=0.25)
        db.execute("PRAGMA query_only=ON")
    except sqlite3.Error:
        if db is not None:
            db.close()
        db = None
    try:
        try:
            lines = tail(STATE / "audit.jsonl")
        except OSError:
            lines = None
        print(json.dumps(classify(db, lines, key, app)))
    finally:
        if db is not None:
            db.close()


if __name__ == "__main__":
    main(*sys.argv[1:])
