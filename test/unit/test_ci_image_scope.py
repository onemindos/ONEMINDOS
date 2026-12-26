# SPDX-License-Identifier: Apache-2.0
"""WO-145: classify by reviewed paths and check real jobs before accepting an exemption."""
import copy
import importlib.util
from pathlib import Path
import unittest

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
            (["dashboard/src/shell/lock/LockScreen.tsx"], scope.PAYLOAD_MODE),
            (["os/update/README.md"], scope.NONE),
            (["unlisted/file.py"], scope.FULL),
            ([USAGE, FRAGMENT, "os/rootfs/Containerfile"], scope.FULL),
        ):
            with self.subTest(paths=paths):
                self.assertEqual(scope.classify([entry(p) for p in paths], len(paths), []), expected)

    def mode(self, *paths):
        return scope.classify([entry(path) for path in paths], len(paths), [])

    def test_payload_only_prs_get_the_smoke_only(self):
        for path in ("core/onemind_core/routers/agents.py", "apps/ntfy/scan.json",
                     "apps/archivebox/onemind.app.yaml", "dashboard/src/session.tsx",
                     "dashboard/src/App.tsx", "dashboard/src/main.tsx", "dashboard/public/sw.js",
                     "dashboard/package-lock.json", "dashboard/tsconfig.json", "dashboard/vite.config.ts",
                     "dashboard/src/shell/ambient/Ambient.tsx", "dashboard/src/shell/keyboard/KioskKeyboard.tsx",
                     "dashboard/src/pages/IdentitySetup.tsx", "dashboard/src/pages/RecoverLockedOut.tsx",
                     "dashboard/src/lib/gateway.ts", "ui/src/components/AppShell.tsx"):
            with self.subTest(path=path):
                self.assertEqual(self.mode(path), scope.PAYLOAD_MODE)

    def test_os_prs_get_the_full_matrix(self):
        for path in ("os/rootfs/Containerfile", "test/qemu/run.sh", "internal/rescue/unit.go",
                     "cmd/onemindd/main.go", "go.sum", "Makefile", ".dockerignore", scope.IMAGE,
                     ".github/workflows/battery.yml", *scope.PAYLOAD_EXCEPTIONS):
            self.assertEqual(self.mode(path), scope.FULL, path)

    def test_printing_fixture_changes_trigger_smoke_only(self):
        self.assertTrue(scope.starts_image("test/printing/check.py"))
        self.assertEqual(self.mode("test/printing/check.py"), scope.PAYLOAD_MODE)

    def test_every_trigger_path_is_classified(self):
        for path in scope.IMAGE_TRIGGER + tuple(sorted(scope.IMAGE_TRIGGER_FILES)):
            sample = path + "x" if path.endswith("/") else path
            self.assertIn(self.mode(sample), (scope.PAYLOAD_MODE, scope.ROOTFS, scope.FULL), sample)

    def test_every_build_context_path_is_classified(self):
        for line in (ROOT / ".dockerignore").read_text().splitlines():
            if line.startswith("!"):
                path = line[1:]
                sample = path + "x" if path.endswith("/") else path
                self.assertTrue(scope.known_path(sample), sample)

    def test_no_growth_across_previous_scopes(self):
        levels = [scope.NONE, scope.ROOTFS, scope.PAYLOAD_MODE, scope.FULL]
        for paths, previous in (
            ((FRAGMENT,), scope.NONE), (("mobile/x.ts",), scope.NONE),
            ((".github/workflows/docs.yml",), scope.NONE), (("sdk/openapi/onemind-v1.json",), scope.NONE),
            (("os/update/CEREMONY.md",), scope.NONE), ((USAGE,), scope.PAYLOAD_MODE),
            (("ui/src/cards/SeriesCard.tsx",), scope.PAYLOAD_MODE),
            ((USAGE, "core/onemind_core/guard.py"), scope.PAYLOAD_MODE),
            ((USAGE, "os/boot"), scope.FULL),
        ):
            self.assertLessEqual(levels.index(self.mode(*paths)), levels.index(previous), paths)

    def test_force_incomplete_and_rename_default_to_stricter_scope(self):
        for files, count, labels in (
            ([], 0, []), ([entry(FRAGMENT)], 2, []), ([entry(FRAGMENT)], 3000, []),
            ([entry(FRAGMENT)], 1, [scope.FORCE]),
            ([entry("os/boot", "removed")], 1, []),
            ([entry(FRAGMENT, "renamed", previous_filename="os/boot")], 1, []),
            ([entry("os/boot", "renamed", previous_filename=FRAGMENT)], 1, []),
        ):
            self.assertEqual(scope.classify(files, count, labels), scope.FULL)
        self.assertEqual(scope.classify([entry(USAGE, "removed")], 1, []), scope.PAYLOAD_MODE)
        self.assertEqual(scope.classify([entry(USAGE, "renamed", previous_filename=FRAGMENT)], 1, []),
                         scope.PAYLOAD_MODE)


class ImageEvidence(unittest.TestCase):
    def setUp(self):
        self.pr = {
            "state": "open", "draft": False, "changed_files": 1, "updated_at": EPOCH, "labels": [],
            "head": {"sha": SHA, "repo": {"full_name": REPO}},
            "base": {"ref": "main", "sha": "b" * 40, "repo": {"full_name": REPO}},
        }
        self.files = [entry(USAGE)]
        self.runs = [
            self.workflow_run(1, scope.SIGNAL, scope.READY_PREFIX + EPOCH),
            self.workflow_run(2, scope.IMAGE, f"image | {EPOCH} | PR"),
            self.workflow_run(3, scope.E2E, f"e2e | {EPOCH} | PR"),
        ]
        self.results = {
            2: {"scope": "success", scope.ROOTFS_JOB: "success", "smoke": "skipped", "battery-secureboot": "skipped"},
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

    def test_fragment_needs_neither_image_nor_golden_path(self):
        self.files = [entry(FRAGMENT)]
        self.runs = self.runs[:1]
        self.check("passing")

    def test_payload_requires_all_smoke_jobs_without_golden(self):
        self.files = [entry("core/onemind_core/guard.py")]
        self.runs.pop()
        self.results[2] = dict.fromkeys(scope.PAYLOAD_JOBS, "success")
        self.check("passing")
        del self.results[2]["smoke-leg (bootlock)"]
        self.check("failed")

    def test_legacy_ready_signal_cannot_downgrade_current_runs(self):
        self.runs[0]["display_title"] = "gate-signal: ready"
        self.check("pending")
        self.runs[1]["display_title"] = "Previous image workflow run"
        self.runs[2]["display_title"] = "Previous e2e workflow run"
        self.check("passing")

    def test_rootfs_is_also_required_for_reviewed_dashboard_source(self):
        self.results[2][scope.ROOTFS_JOB] = "skipped"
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
