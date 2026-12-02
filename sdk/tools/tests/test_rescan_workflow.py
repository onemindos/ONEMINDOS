# SPDX-License-Identifier: Apache-2.0
"""apps-rescan.yml: plan -> one matrix job per app -> publish. Checks the shape and runs the publish job's
"Collect" step against fixture artifacts (allow-list, regular-file check, newly-blocked, tool errors).
All artifacts and repository refs are local fixtures."""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
WORKFLOW = yaml.safe_load((ROOT / ".github/workflows/apps-rescan.yml").read_text())
JOBS = WORKFLOW["jobs"]
COLLECT = next(s["run"] for s in JOBS["publish"]["steps"] if s.get("id") == "collect")
MANIFEST = "metadata:\n  id: {id}\n  tier: {tier}\n"


class ShapeTests(unittest.TestCase):
    def test_matrix_runs_every_app_independently(self):
        job = JOBS["rescan"]
        self.assertEqual(job["needs"], "plan")
        self.assertIs(job["strategy"]["fail-fast"], False)
        self.assertEqual(job["strategy"]["max-parallel"], 8)
        self.assertIn("fromJSON(needs.plan.outputs.apps)", job["strategy"]["matrix"]["app"])
        gate = next(s["run"] for s in job["steps"] if s.get("name") == "Rescan the app")
        self.assertIn("--tier write", gate)
        self.assertIn("--smoke", gate)

    def test_only_publish_can_write(self):
        self.assertEqual(JOBS["rescan"]["permissions"], {"contents": "read"})
        self.assertEqual(JOBS["plan"]["permissions"], {"contents": "read"})
        self.assertEqual(JOBS["publish"]["permissions"]["contents"], "write")


class CollectTests(unittest.TestCase):
    def collect(self, apps: dict[str, dict], *, moved_app: str | None = None):
        """apps: id -> {status, files:{path: bytes|None}, tier_before}. Returns (outputs, exit code, stderr, root)."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        tools = root / "sdk/tools"
        shutil.copytree(ROOT / "sdk/tools/applib", tools / "applib", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copyfile(ROOT / "sdk/tools/app-select", tools / "app-select")
        for id_, spec in apps.items():
            app_id = id_.removeprefix("system.")
            path = root / ("apps/_system" if id_.startswith("system.") else "apps") / app_id
            path.mkdir(parents=True)
            (path / "onemind.app.yaml").write_text(MANIFEST.format(id=app_id, tier=spec["tier_before"]))
            d = root / "tmp" / "results" / f"apps-rescan-{id_}"
            d.mkdir(parents=True)
            if spec.get("status") is not None:
                (d / "status").write_text(f"{spec['status']}\n")
            files = spec.get("files") or {}
            if files:
                (d / "files.txt").write_text("".join(f"{p}\n" for p in files))
                with tarfile.open(d / "apps.tar", "w") as tar:
                    for p, data in files.items():
                        info = tarfile.TarInfo(p)
                        if data is None:  # a symlink instead of a regular file
                            info.type, info.linkname = tarfile.SYMTYPE, "/etc/passwd"
                            tar.addfile(info)
                        else:
                            info.size = len(data)
                            tar.addfile(info, io.BytesIO(data))
        out = root / "gh-output"
        env = dict(os.environ, RUNNER_TEMP=str(root / "tmp"), GITHUB_OUTPUT=str(out),
                   PLANNED=json.dumps(list(apps)), PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"])
        if moved_app:
            def git(*args):
                return subprocess.check_output(["git", *args], cwd=root, text=True, stderr=subprocess.DEVNULL).strip()

            git("init", "-q")
            git("config", "user.email", "rescan-test@localhost")
            git("config", "user.name", "Rescan Test")
            git("add", "apps")
            git("commit", "-qm", "planned release")
            env["SCAN_REV"] = git("rev-parse", "HEAD")
            (root / "apps" / moved_app / "README.md").write_text("newer release content\n")
            git("add", "apps")
            git("commit", "-qm", "new release content")
        proc = subprocess.run(["bash", "-c", COLLECT], cwd=root, env=env, text=True, capture_output=True)
        outputs = dict(ln.split("=", 1) for ln in out.read_text().splitlines()) if out.exists() else {}
        return outputs, proc.returncode, proc.stderr, root

    def files_for(self, directory: str, tier: str) -> dict:
        prefix = f"apps/{directory}"
        return {f"{prefix}/scan.json": b"{}\n", f"{prefix}/README.md": b"r\n",
                f"{prefix}/onemind.app.yaml": MANIFEST.format(id=Path(directory).name, tier=tier).encode()}

    def test_blocked_app_does_not_stop_the_others(self):
        out, rc, err, root = self.collect({
            "aaa": {"status": 1, "tier_before": "verified", "files": self.files_for("aaa", "blocked")},
            "bbb": {"status": 0, "tier_before": "verified", "files": self.files_for("bbb", "verified")},
        })
        self.assertEqual(rc, 0, err)
        self.assertEqual(out["newly_blocked"], "aaa")
        self.assertEqual(out["errors"], "")
        self.assertTrue((root / "apps/bbb/scan.json").is_file())   # new file picked up
        self.assertIn("tier: blocked", (root / "apps/aaa/onemind.app.yaml").read_text())

    def test_already_blocked_is_not_newly_blocked(self):
        out, rc, _, _ = self.collect({"aaa": {"status": 1, "tier_before": "blocked",
                                              "files": self.files_for("aaa", "blocked")}})
        self.assertEqual((rc, out["newly_blocked"]), (0, ""))

    def test_collects_builtin_results_and_reports_their_status(self):
        out, rc, err, root = self.collect({
            "system.aaa": {"status": 1, "tier_before": "verified", "files": self.files_for("_system/aaa", "blocked")},
            "system.bbb": {"status": 2, "tier_before": "verified"},
            "aaa": {"status": 0, "tier_before": "verified"},
        })
        self.assertEqual(rc, 0, err)
        self.assertEqual(out["newly_blocked"], "system.aaa")
        self.assertEqual(out["errors"], "system.bbb")
        self.assertTrue((root / "apps/_system/aaa/scan.json").is_file())
        self.assertFalse((root / "apps/aaa/scan.json").exists())

    def test_tool_errors_and_missing_results_are_reported(self):
        out, rc, _, root = self.collect({
            "aaa": {"status": 2, "tier_before": "verified", "files": self.files_for("aaa", "blocked")},
            "bbb": {"status": None, "tier_before": "verified"},
            "ccc": {"status": 0, "tier_before": "verified"},
        })
        self.assertEqual(rc, 0)
        self.assertEqual(out["errors"].split(), ["aaa", "bbb"])
        self.assertFalse((root / "apps/aaa/scan.json").exists())

    def test_does_not_replace_newer_release_content(self):
        out, rc, err, root = self.collect({
            "aaa": {"status": 1, "tier_before": "verified", "files": self.files_for("aaa", "blocked")},
            "bbb": {"status": 0, "tier_before": "verified", "files": self.files_for("bbb", "verified")},
        }, moved_app="aaa")
        self.assertEqual(rc, 0, err)
        self.assertEqual(out["errors"], "aaa")
        self.assertEqual(out["newly_blocked"], "")
        self.assertEqual((root / "apps/aaa/README.md").read_text(), "newer release content\n")
        self.assertTrue((root / "apps/bbb/scan.json").exists())

    def test_files_outside_the_apps_own_allow_list_are_refused(self):
        for bad in ("apps/bbb/scan.json", "apps/aaa/manifests/x.yaml", "core/app.py", "apps/aaa/scan.json.sh"):
            with self.subTest(bad=bad):
                _, rc, err, root = self.collect({"aaa": {"status": 0, "tier_before": "verified",
                                                         "files": {bad: b"x"}},
                                                 "bbb": {"status": 0, "tier_before": "verified"}})
                self.assertNotEqual(rc, 0)
                self.assertFalse((root / "core").exists())

    def test_symlinks_are_refused(self):
        _, rc, err, _ = self.collect({"aaa": {"status": 0, "tier_before": "verified",
                                              "files": {"apps/aaa/scan.json": None}}})
        self.assertNotEqual(rc, 0)
        self.assertIn("not a regular file", err)


class PublishTests(unittest.TestCase):
    def test_can_refresh_existing_bot_branch_with_normal_push(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)

            def git(*args):
                return subprocess.check_output(["git", *args], cwd=root, text=True, stderr=subprocess.DEVNULL).strip()

            remote = root / "remote.git"
            git("init", "-q", "--bare", str(remote))
            git("init", "-q", "-b", "release/next")
            git("config", "user.email", "rescan-test@localhost")
            git("config", "user.name", "Rescan Test")
            git("remote", "add", "origin", str(remote))
            data = root / "scan.json"
            data.write_text("base")
            git("add", "scan.json")
            git("commit", "-qm", "planned release")
            git("switch", "-qc", "bot/apps-rescan")
            data.write_text("previous refresh")
            git("commit", "-qam", "previous refresh")
            old = git("rev-parse", "HEAD")
            git("push", "-q", "origin", "bot/apps-rescan")
            git("switch", "-q", "release/next")
            data.write_text("current refresh")
            git("commit", "-qam", "current refresh")
            prepare = ROOT / "sdk/tools/ci/prepare-rescan-branch.sh"
            subprocess.run(["bash", str(prepare), "bot/apps-rescan"], cwd=root, check=True, capture_output=True)
            git("push", "-q", "origin", "HEAD:refs/heads/bot/apps-rescan")
            git("merge-base", "--is-ancestor", old, "HEAD")
            self.assertEqual(git("show", "HEAD:scan.json"), "current refresh")
            self.assertIn("Signed-off-by: Rescan Test", git("log", "-1", "--format=%B"))


if __name__ == "__main__":
    unittest.main()
