# SPDX-License-Identifier: Apache-2.0
"""app-gate --fail-on claim compares what a PR changed, not CVE drift on an untouched app."""
import io
import json
import runpy
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
NS = runpy.run_path(str(TOOLS / "app-gate"))
OK = {"ok": True, "notes": []}
BAD = {"ok": False, "notes": ["FAIL: x"]}


def make_gate(checks):
    class FakeGate:  # stands in for the network scan; the claim logic under test is real
        def __init__(self, app_dir, args, reg, gh):
            self.meta = {"tier": "verified"}
            self.report = {"checks": {k: dict(v) for k, v in checks.items()}}

        def run(self):
            res = "pass" if all(c["ok"] for c in checks.values()) else "fail"
            return {"result": res, "smoke": "pass", "quality": {"tier": "silver"}}, "verified"
    return FakeGate


class DriftTests(unittest.TestCase):
    def test_drift_only(self):
        self.assertTrue(NS["drift_only"]({"vulnerabilities": BAD, "licence": OK}))
        self.assertFalse(NS["drift_only"]({"vulnerabilities": OK}))
        for other in ("licence", "manifests", "pinning", "malware", "smoke"):
            self.assertFalse(NS["drift_only"]({"vulnerabilities": BAD, other: BAD}), other)

    def run_main(self, checks, committed, fail_on):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        app = Path(tmp.name) / "demo"
        app.mkdir()
        (app / "onemind.app.yaml").write_text("x: 1\n")
        (app / "scan.json").write_text(json.dumps(committed))
        g = NS["main"].__globals__  # run_path returns a copy; main reads the live module dict
        common = g["common"]
        old = (g["Gate"], common.Registry, common.GitHub)
        g["Gate"] = make_gate(checks)
        common.Registry = common.GitHub = lambda: None
        out = io.StringIO()
        try:
            with redirect_stdout(out):
                rc = NS["main"](["demo", "--apps-dir", tmp.name, "--tier", "check", "--no-write",
                                 "--fail-on", fail_on])
        finally:
            g["Gate"], common.Registry, common.GitHub = old
        return rc, out.getvalue()

    COMMITTED = {"result": "pass", "quality": {"tier": "silver"}}

    def test_rescan_pass_to_fail_on_cve_drift_does_not_fail_a_pr(self):
        rc, out = self.run_main({"vulnerabilities": BAD, "licence": OK}, self.COMMITTED, "claim")
        self.assertEqual(rc, 0)
        self.assertIn("[drift]", out)

    def test_cve_drift_still_fails_the_default_mode(self):
        rc, _ = self.run_main({"vulnerabilities": BAD}, self.COMMITTED, "fail")
        self.assertEqual(rc, 1)

    def test_changed_licence_still_fails_a_pr(self):
        rc, _ = self.run_main({"vulnerabilities": BAD, "licence": BAD}, self.COMMITTED, "claim")
        self.assertEqual(rc, 1)
        rc, _ = self.run_main({"licence": BAD}, self.COMMITTED, "claim")
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
