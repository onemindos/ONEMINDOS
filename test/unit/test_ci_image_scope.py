# SPDX-License-Identifier: Apache-2.0
"""WO-145: classify by reviewed paths and check real jobs before accepting an exemption."""
import copy
import importlib.util
from pathlib import Path
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("scope", ROOT / "scripts/ci-image-scope.py")
scope = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scope)

REPO, SHA, BRANCH = "onemindos/ONEMINDOS", "a" * 40, "work/branch"
EPOCH = "ready_for_review:2026-12-26T12:00:00Z"
FRAGMENT = "changes/my-work.md"
USAGE = "dashboard/src/pages/Usage.tsx"


def entry(path, status="modified", **extra):
    return {"filename": path, "status": status, **extra}


class ImageScope(unittest.TestCase):
    def test_reviewed_paths_and_strictest_result(self):
        for paths, expected in (
            ([FRAGMENT], scope.NONE),
            ([USAGE], scope.ROOTFS),
            ([USAGE, FRAGMENT], scope.ROOTFS),
            (["dashboard/src/shell/lock/LockScreen.tsx"], scope.FULL),
            (["os/update/README.md"], scope.FULL),
            (["unlisted/file.py"], scope.FULL),
            ([USAGE, FRAGMENT, "os/rootfs/Containerfile"], scope.FULL),
        ):
            with self.subTest(paths=paths):
                self.assertEqual(scope.classify([entry(p) for p in paths], len(paths), []), expected)

    def test_protected_paths_and_forever_full_defaults(self):
        for files, count, labels in (
            ([], 0, []), ([entry(FRAGMENT)], 2, []), ([entry(FRAGMENT)], 3000, []),
            ([entry(FRAGMENT)], 1, [scope.FORCE]),
            ([entry("changes/README.md")], 1, []),
            ([entry("dashboard/src/pages/Another.tsx")], 1, []),
            ([entry(USAGE, "added")], 1, []),
            ([entry(USAGE, "removed")], 1, []),
            ([entry("os/boot", "removed")], 1, []),
            ([entry(FRAGMENT, "renamed", previous_filename="os/boot")], 1, []),
            ([entry("os/boot", "renamed", previous_filename=FRAGMENT)], 1, []),
            *[([entry(path)], 1, []) for path in (
                ".github/workflows/e2e.yml", "scripts/ci-image-scope.py",
                "dashboard/src/App.tsx", "dashboard/src/main.tsx", "dashboard/src/session.tsx",
                "dashboard/src/shell/Shell.tsx", "dashboard/src/shell/KioskScreenCode.tsx",
                "dashboard/public/sw.js", "dashboard/package-lock.json", "dashboard/tsconfig.json",
                "dashboard/vite.config.ts", "ui/src/components/AppShell.tsx",
                "core/onemind_core/routers/static.py",
            )],
        ):
            with self.subTest(files=files, count=count, labels=labels):
                self.assertEqual(scope.classify(files, count, labels), scope.FULL)


class ImageEvidence(unittest.TestCase):
    def setUp(self):
        self.pr = {
            "state": "open", "draft": False, "changed_files": 1, "updated_at": EPOCH, "labels": [],
            "head": {"sha": SHA, "repo": {"full_name": REPO}},
            "base": {"ref": "main", "sha": "b" * 40, "repo": {"full_name": REPO}},
        }
        self.files = [entry(FRAGMENT)]
        self.runs = [
            self.workflow_run(1, scope.SIGNAL, scope.READY_PREFIX + EPOCH),
            self.workflow_run(2, scope.IMAGE, f"image | {EPOCH} | PR"),
            self.workflow_run(3, scope.E2E, f"e2e | {EPOCH} | PR"),
        ]
        self.results = {
            2: {"scope": "success", scope.ROOTFS_JOB: "skipped", "smoke": "skipped", "battery-secureboot": "skipped"},
            3: {"e2e-unit": "success", "golden-path": "success"},
        }

    def workflow_run(self, rid, path, title):
        return {"id": rid, "path": path, "created_at": "2026-12-26T12:00:00Z", "display_title": title,
                "head_repository": {"full_name": REPO}, "head_sha": SHA, "head_branch": BRANCH,
                "pull_requests": [{"number": 7, "head": {"sha": SHA}, "base": self.pr["base"].copy()}],
                "event": "pull_request", "status": "completed", "conclusion": "success"}

    def api(self, path):
        if path == "pulls/7":
            return self.pr
        if path == "pulls/7/files?per_page=100&page=1":
            return self.files
        rid = int(path.split("/")[2])
        jobs = self.results[rid]
        return {"total_count": len(jobs), "jobs": [
            {"run_id": rid, "head_sha": SHA, "name": name, "conclusion": conclusion}
            for name, conclusion in jobs.items()
        ]}

    def check(self, wanted):
        self.assertEqual(scope.proof(self.api, self.runs, 7, SHA, REPO, REPO, BRANCH)[0], wanted)

    def test_no_image_build_for_fragment_only_with_a_green_current_golden_path(self):
        self.check("passing")

    def test_rootfs_is_also_required_for_reviewed_dashboard_source(self):
        self.files = [entry(USAGE)]
        self.check("failed")
        self.results[2][scope.ROOTFS_JOB] = "success"
        self.check("passing")

    def test_full_scope_missing_job_fails_then_all_required_jobs_pass(self):
        self.files = [entry("os/boot")]
        self.check("failed")
        self.results[2] = dict.fromkeys(scope.FULL_JOBS | {"scope"}, "success")
        self.check("passing")
        self.results[2]["smoke-leg (bootlock)"] = "skipped"
        self.check("failed")

    def test_force_full_and_incomplete_or_moved_diff_reject_exemption(self):
        for update in ({"labels": [{"name": scope.FORCE}]}, {"changed_files": 2}, {"draft": True}):
            before = self.pr.copy()
            self.pr.update(update)
            self.check("failed")
            self.pr = before
        self.pr["head"]["sha"] = "c" * 40
        self.check("failed")

    def test_absent_or_stale_runs_cannot_exempt(self):
        original = copy.deepcopy(self.runs)
        for update in (
            {"display_title": "e2e | opened:2026-12-26T11:59:59Z | PR"},
            {"head_sha": "c" * 40}, {"event": "workflow_dispatch"},
            {"head_repository": {"full_name": "another/fork"}},
            {"status": "queued"},
        ):
            self.runs = copy.deepcopy(original)
            self.runs[-1].update(update)
            self.check("pending")
        self.runs = original[:-1]
        self.check("pending")
        self.runs = original[::2]
        self.check("pending")

    def test_successful_workflow_without_successful_golden_job_does_not_exempt(self):
        for result in ("skipped", "failure", "neutral"):
            self.results[3]["golden-path"] = result
            self.check("failed")
        del self.results[3]["golden-path"]
        self.check("failed")

    def test_golden_job_must_be_linked_to_the_same_pr_and_base(self):
        self.runs[-1]["pull_requests"][0]["base"]["sha"] = "c" * 40
        self.check("failed")
        self.runs[-1]["pull_requests"] = []
        self.check("failed")

    def test_image_scope_waits_for_current_golden_or_falls_back(self):
        def api(path):
            if path.startswith("actions/workflows/e2e.yml/runs?"):
                return {"total_count": 1, "workflow_runs": self.runs[-1:]}
            return self.api(path)

        args = api, 7, SHA, REPO, self.pr["base"]["sha"], EPOCH
        self.assertTrue(scope.wait_for_golden(*args))
        self.results[3]["golden-path"] = "skipped"
        self.assertFalse(scope.wait_for_golden(*args))
        self.runs[-1]["display_title"] = "e2e | opened:2026-12-26T11:59:59Z | PR"
        with mock.patch.object(scope.time, "monotonic", side_effect=[0, 3601]):
            self.assertFalse(scope.wait_for_golden(*args))

    def test_label_only_run_cannot_be_mistaken_for_an_image_skip(self):
        self.runs.append(self.workflow_run(4, scope.IMAGE, scope.IRRELEVANT_LABEL))
        self.check("passing")
        self.runs[-1]["display_title"] = scope.FORCE_RUN
        self.runs[-1]["status"] = "queued"
        self.check("pending")


    def test_an_old_force_run_cannot_replace_the_current_image_result(self):
        self.runs[1]["status"] = "queued"
        old = self.workflow_run(4, scope.IMAGE, scope.FORCE_RUN)
        old["created_at"] = "2026-12-26T11:59:59Z"
        self.runs.append(old)
        self.results[4] = dict.fromkeys(scope.FULL_JOBS | {"scope"}, "success")
        self.check("pending")
