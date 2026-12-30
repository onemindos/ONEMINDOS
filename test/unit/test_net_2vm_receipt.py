# SPDX-License-Identifier: Apache-2.0
"""Inert checks of disposable-guest receipt correlation and output."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def load(name):
    path = ROOT / "test/net" / (name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


RECEIPT = load("filing_receipt")
HARNESS = load("two_vm")
MARKER = "INERT-RECEIPT-MARKER"


class Receipt(unittest.TestCase):
    def test_exact_row_only(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE actions (type TEXT, state TEXT, params JSON, requested_by JSON, idempotency_key TEXT)")
        for key, kind, app, actor, state, expected in (
            ("old", "app.install", "fixture", RECEIPT.OWNER, "requested", "not-seen"),
            (MARKER, "app.install", "different", RECEIPT.OWNER, "requested", "unknown"),
            (MARKER, "app.update", "fixture", RECEIPT.OWNER, "requested", "unknown"),
            (MARKER, "app.install", "fixture", {"id": "other", "kind": "person"}, "requested", "unknown"),
            (MARKER, "app.install", "fixture", {"id": "owner", "kind": "agent"}, "requested", "unknown"),
            (MARKER, "app.install", "fixture", RECEIPT.OWNER, "requested", "requested"),
            (MARKER, "app.install", "fixture", RECEIPT.OWNER, "awaiting_approval", "awaiting-approval"),
        ):
            db.execute("DELETE FROM actions")
            db.execute("INSERT INTO actions VALUES (?, ?, ?, ?, ?)",
                       (kind, state, json.dumps({"app_id": app}), json.dumps(actor), key))
            db.execute("PRAGMA query_only=ON")
            result = RECEIPT.classify(db, [], MARKER, "fixture")
            self.assertEqual(result["ledger"], expected)
            self.assertEqual(result["receipt"], "observed" if expected in ("requested", "awaiting-approval") else "unknown")
            db.execute("PRAGMA query_only=OFF")

        db.close()
        self.assertEqual(RECEIPT.classify(db, None, MARKER, "fixture"),
                         {"receipt": "unknown", "ledger": "unknown"})

    def test_only_exact_correlated_refusal_counts(self):
        data = {"attempted": "request action", "type": "app.install", "idempotency_key": MARKER,
                "params": {"app_id": "fixture"}}
        event = {"event": "action.rejected", "principal": {**RECEIPT.OWNER, "role": "owner"}, "data": data}
        scan = {"event": "app.scanned", "data": {"app_id": "fixture", "phase": "request"}}
        uncorrelated = [b'{"partial":', json.dumps(scan).encode(),
                        json.dumps({**event, "principal": {"id": "other", "kind": "person", "role": "owner"}}).encode(),
                        json.dumps({**event, "data": {**data, "idempotency_key": "old"}}).encode()]
        self.assertEqual(RECEIPT.classify(None, uncorrelated, MARKER, "fixture")["receipt"], "unknown")
        result = RECEIPT.classify(None, [*uncorrelated, json.dumps(event).encode()], MARKER, "fixture")
        self.assertEqual(result, {"receipt": "observed", "ledger": "unknown"})
        self.assertNotIn(MARKER, json.dumps(result))

    def test_one_filing_per_attempt_and_no_snapshot_on_abort(self):
        keys = []
        for case in ("empty", "partial", "unknown", "abort", "off"):
            suite = HARNESS.Suite(SimpleNamespace(observe_filing=(case != "off")), None)
            calls = []
            original = suite.file_proxy_install

            def filing(body):
                keys.append(json.loads(body)["idempotency_key"])
                return original(body)

            def hubrun(script, timeout=300):
                calls.append((timeout, "/v1/actions" in script))
                if len(calls) == 1:
                    if case == "abort":
                        raise HARNESS.Abort(MARKER)
                    return 28, '{"id":' if case == "partial" else ""
                self.assertTrue(keys[-1] in script, "snapshot did not use this attempt's key")
                return 0, (json.dumps({"receipt": "observed", "ledger": "requested"})
                           if case == "empty" else json.dumps({"untrusted": MARKER}))

            suite.file_proxy_install = filing
            suite.hubrun = hubrun
            streams = io.StringIO(), io.StringIO()
            clock = patch.object(HARNESS.time, "monotonic", side_effect=[1, 21.125, 21.125, 21.375])
            with contextlib.redirect_stdout(streams[0]), contextlib.redirect_stderr(streams[1]), clock:
                suite.R.set("N2-2", "PASS", "fixture")
                if case == "abort":
                    with self.assertRaises(HARNESS.FilingAbort):
                        suite.n26_27()
                else:
                    suite.n26_27()
            observe = case not in ("off", "abort")
            self.assertEqual(calls, [(300, True), (5, False)] if observe else [(300, True)])
            self.assertEqual("N2-6-receipt" in suite.probes, observe)
            if observe:
                self.assertEqual(suite.probes["N2-6-filing-ms"], 20125)
                self.assertEqual(suite.probes["N2-6-receipt"]["snapshot_ms"], 250)
            if case != "abort":
                self.assertEqual([suite.R.r[k]["result"] for k in ("N2-6", "N2-7")], ["BLOCKED", "BLOCKED"])
            output = json.dumps(suite.probes) + "".join(stream.getvalue() for stream in streams)
            self.assertFalse(MARKER in output or keys[-1] in output)
        self.assertEqual(len(set(keys)), len(keys))

    def test_summary_excludes_receipt_fields_and_upload_is_isolated(self):
        workflow = (ROOT / ".github/workflows/net-2vm.yml").read_text()
        condition = ("github.event_name == 'workflow_dispatch' && github.repository == 'onemindos/ONEMINDOS'"
                     " && github.ref == 'refs/heads/test/two-vm-filing-checks'"
                     " && inputs.strict == true && inputs.source_ref == 'HEAD'")
        self.assertIn(f"({condition}) && 'ubuntu-24.04' ||", workflow)
        self.assertIn(f"({condition}) && '1' || '0'", workflow)
        self.assertIn("ONEMIND_NET_SRC_REF='' python3 -I test/net/two_vm.py --observe-filing", workflow)
        self.assertIn('mktemp -d "$RUNNER_TEMP/net-2vm-results.XXXXXXXX"', workflow)
        self.assertIn("path: ${{ steps.proof.outputs.results }}", workflow)
        code = workflow.split("<<'EOF' >> \"$GITHUB_STEP_SUMMARY\" || true\n", 1)[1].split("\n          EOF", 1)[0]
        root = Path(tempfile.mkdtemp(prefix="synthetic-result-"))
        (root / "run.json").write_text(json.dumps({
            "verdict": "BLOCKED", "seconds": 30, "info": {"accel": "kvm"},
            "criteria": [{"id": "N2-6", "title": "proxy", "result": "BLOCKED", "evidence": "filing blocked"}],
            "probes": {"N2-6-receipt": {"receipt": "unknown", "ledger": "unknown"}},
        }))
        summary = io.StringIO()
        with patch.dict(os.environ, {"NET_RESULTS": str(root)}), contextlib.redirect_stdout(summary):
            exec("\n".join(line[10:] for line in code.splitlines()), {})
        self.assertEqual([p.name for p in root.iterdir()], ["run.json"])
        self.assertIn("filing blocked", summary.getvalue())
        self.assertNotIn("N2-6-receipt", summary.getvalue())
        self.assertNotIn(str(root), summary.getvalue())


if __name__ == "__main__":
    unittest.main()
