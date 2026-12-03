# SPDX-License-Identifier: Apache-2.0
"""app-gate --fail-on claim compares what a PR changed, not CVE drift on an untouched app."""
import io
import json
import runpy
import subprocess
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

    @staticmethod
    def git(cwd, *args):
        return subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               "-c", "commit.gpgsign=false", *args],
                              check=True, capture_output=True, text=True).stdout.strip()

    def run_main(self, checks, committed, fail_on, change=None, base=True):
        """change(repo) edits the checkout after the base commit (the PR); base=False omits --base-sha."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name)
        apps = repo / "apps"
        app = apps / "demo"
        app.mkdir(parents=True)
        (apps / "_bases").mkdir()
        (apps / "_bases" / "kustomization.yaml").write_text("resources: []\n")
        (app / "onemind.app.yaml").write_text("x: 1\n")
        (app / "README.md").write_text("demo\n")
        (app / "scan.json").write_text(json.dumps(committed))
        self.git(repo, "init", "-q")
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-qm", "base")
        base_sha = self.git(repo, "rev-parse", "HEAD")
        if change:
            change(repo)
            self.git(repo, "add", "-A")
            self.git(repo, "commit", "-qm", "pr")
        g = NS["main"].__globals__  # run_path returns a copy; main reads the live module dict
        common = g["common"]
        old = (g["Gate"], common.Registry, common.GitHub)
        g["Gate"] = make_gate(checks)
        common.Registry = common.GitHub = lambda: None
        out = io.StringIO()
        try:
            with redirect_stdout(out):
                rc = NS["main"](["demo", "--apps-dir", str(apps), "--tier", "check", "--no-write",
                                 "--fail-on", fail_on] + (["--base-sha", base_sha] if base else []))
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


    # N-01: drift is excused only on an app the PR leaves untouched; a PR that changes it is judged.
    DRIFT = {"vulnerabilities": BAD, "licence": OK}

    def test_readme_only_change_is_still_drift(self):
        rc, out = self.run_main(self.DRIFT, self.COMMITTED, "claim",
                                change=lambda r: (r / "apps/demo/README.md").write_text("new\n"))
        self.assertEqual(rc, 0)
        self.assertIn("[drift]", out)

    def test_pr_that_changes_the_image_is_judged(self):
        rc, out = self.run_main(self.DRIFT, self.COMMITTED, "claim",
                                change=lambda r: (r / "apps/demo/onemind.app.yaml").write_text("x: 2\n"))
        self.assertEqual(rc, 1)
        self.assertNotIn("[drift]", out)
        self.assertIn("committed scan.json says result 'pass'", out)

    def test_pr_that_commits_a_fresh_pass_is_judged(self):
        fresh = dict(self.COMMITTED, scanned_at="2026-12-02T00:00:00Z")
        rc, out = self.run_main(self.DRIFT, self.COMMITTED, "claim",
                                change=lambda r: (r / "apps/demo/scan.json").write_text(json.dumps(fresh)))
        self.assertEqual(rc, 1)
        self.assertNotIn("[drift]", out)

    def test_pr_that_changes_a_shared_base_is_judged(self):
        rc, out = self.run_main(self.DRIFT, self.COMMITTED, "claim",
                                change=lambda r: (r / "apps/_bases/kustomization.yaml").write_text("x: 1\n"))
        self.assertEqual(rc, 1)
        self.assertNotIn("[drift]", out)

    def test_no_base_means_no_drift_excuse(self):
        rc, out = self.run_main(self.DRIFT, self.COMMITTED, "claim", base=False)
        self.assertEqual(rc, 1)
        self.assertNotIn("[drift]", out)

    def test_unknown_base_means_no_drift_excuse(self):
        self.assertTrue(NS["pr_touches_app"](Path(tempfile.gettempdir()), "0" * 40))


if __name__ == "__main__":
    unittest.main()
