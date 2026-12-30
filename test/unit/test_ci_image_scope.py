# SPDX-License-Identifier: Apache-2.0
"""WO-145: classify by reviewed paths and check real jobs before accepting an exemption."""
import copy
import importlib.util
import subprocess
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
        # Freeze the old PR trigger independently of the classifier's named groups.
        positive = (
            "os/**", "test/qemu/**", "test/printing/**", "cmd/**", "internal/**", "core/**",
            "dashboard/**", "ui/src/**", "apps/**", "go.mod", "go.sum", ".dockerignore", "Makefile",
            ".github/workflows/image.yml", ".github/workflows/battery.yml",
        )
        negative = (
            "os/update/*.md", "os/update/ceremony-records/**", "os/update/tests/**",
            "os/update/rehearsal-standins.py",
        )
        include = [scope.glob_re(path) for path in positive]
        exclude = [scope.glob_re(path) for path in negative]
        levels = [scope.NONE, scope.ROOTFS, scope.PAYLOAD_MODE, scope.FULL]
        paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT, text=True).split("\0")
        growth = []
        for path in filter(None, paths):
            if not any(rule.match(path) for rule in include) or any(rule.match(path) for rule in exclude):
                previous = scope.NONE
            else:
                previous = scope.FULL if scope.needs_full_image([path]) else scope.PAYLOAD_MODE
            current = self.mode(path)
            if levels.index(current) > levels.index(previous):
                growth.append((path, previous, current))
        self.assertEqual(growth, [])

    def test_screen_tests_can_accompany_only_an_eligible_page(self):
        for path in ("tests/e2e/specs/notes.spec.ts", "ui/test/notes.test.ts", "ui/demo/Notes.tsx"):
            self.assertEqual(self.mode(path), scope.NONE)
            self.assertEqual(self.mode(path, USAGE), scope.ROOTFS)
            self.assertEqual(self.mode(path, "dashboard/src/pages/KioskCard.tsx"), scope.PAYLOAD_MODE)
        for protected in ("dashboard/src/brand.generated.ts", "dashboard/src/assets/brand.svg",
                          "dashboard/src/pages/parts.tsx", "ui/src/cards/SeriesCard.tsx",
                          "dashboard/src/apps/registry.ts", "dashboard/src/apps/weather/MenuBarWeather.tsx",
                          "dashboard/src/files/browser.ts", "dashboard/src/pages/records.ts",
                          "dashboard/src/pages/map/SetupBasemap.tsx", "dashboard/src/pages/DisplayCard.tsx"):
            self.assertEqual(self.mode(protected), scope.PAYLOAD_MODE, protected)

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

    def successive_pr_reads(self, current):
        responses = iter((copy.deepcopy(self.pr), current))

        def api(path):
            return next(responses) if path == "pulls/7" else self.api(path)

        return api

    def check(self, wanted, api=None):
        self.assertEqual(scope.proof(api or self.api, self.runs, 7, SHA, REPO, REPO, BRANCH)[0], wanted)

    def test_scope_only_rejects_changes_to_decision_inputs(self):
        cases = (
            ("unchanged", lambda pr: None, False),
            ("repository push", lambda pr: pr["base"]["repo"].update(pushed_at="later"), False),
            ("new issue", lambda pr: pr["head"]["repo"].update(open_issues_count=24), False),
            ("comment", lambda pr: pr.update(updated_at="later"), False),
            ("unrelated label", lambda pr: pr["labels"].append({"name": "notes"}), False),
            ("label metadata", lambda pr: pr["labels"][0].update(description="edited"), False),
            ("new head", lambda pr: pr["head"].update(sha="c" * 40), True),
            ("new head repository", lambda pr: pr["head"]["repo"].update(full_name="other/repo"), True),
            ("new base branch", lambda pr: pr["base"].update(ref="other"), True),
            ("new base commit", lambda pr: pr["base"].update(sha="c" * 40), True),
            ("file count", lambda pr: pr.update(changed_files=2), True),
            ("force full", lambda pr: pr["labels"].append({"name": scope.FORCE}), True),
            ("draft", lambda pr: pr.update(draft=True), True),
            ("closed", lambda pr: pr.update(state="closed"), True),
        )
        self.pr["labels"] = [{"name": "review", "description": "original"}]
        for path, eligible in ((USAGE, scope.ROOTFS), ("docs/example.md", scope.NONE)):
            self.files = [entry(path)]
            for name, change, material in cases:
                with self.subTest(path=path, between_reads=name):
                    current = copy.deepcopy(self.pr)
                    change(current)
                    api = self.successive_pr_reads(current)
                    self.assertEqual(scope.scope(api, 7, SHA, REPO), scope.FULL if material else eligible)

    def test_docs_proof_survives_an_unrelated_repository_push(self):
        self.files = [entry("docs/example.md")]
        self.runs = self.runs[:1]
        current = copy.deepcopy(self.pr)
        current["base"]["repo"]["pushed_at"] = "later"
        self.check("passing", self.successive_pr_reads(current))

    def test_fragment_needs_neither_image_nor_golden_path(self):
        self.files = [entry(FRAGMENT)]
        self.runs = self.runs[:1]
        self.check("passing")

    def test_page_with_screen_test_still_requires_golden_path(self):
        self.files.append(entry("tests/e2e/specs/usage.spec.ts"))
        self.pr["changed_files"] = 2
        self.check("passing")
        self.runs.pop()
        self.check("pending")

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
