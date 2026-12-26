# SPDX-License-Identifier: Apache-2.0
"""WO-145: every PR and main push reaches the image scope; every exempt path starts e2e."""
import importlib.util
import re
from pathlib import Path
import unittest

import yaml

WF = Path(__file__).resolve().parents[2] / ".github" / "workflows"

spec = importlib.util.spec_from_file_location("ci_image_scope", WF.parents[1] / "scripts/ci-image-scope.py")
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)

LEGACY_PUSH_PATHS = [
    "os/**", "test/qemu/**", "test/printing/**", "cmd/**", "internal/**", "core/**", "dashboard/**",
    "ui/src/**", "apps/**", "go.mod", "go.sum", ".dockerignore", "Makefile",
    ".github/workflows/image.yml", ".github/workflows/battery.yml",
]


def desktop_scope_errors(jobs):
    """A desktop build or boot cannot run on exempt PRs, directly or by inheritance."""
    scope_guard = "needs.scope.outputs.os == 'true'"

    def guarded(job, seen):
        if job in seen or job not in jobs:
            return False
        spec = jobs[job]
        condition = str(spec.get("if", "")).removeprefix("${{").removesuffix("}}").strip()
        needs = spec.get("needs", [])
        needs = [needs] if isinstance(needs, str) else needs
        # Accept simple positive conjunctions. Complex expressions need an explicit
        # regression case before they can be relied on as a scope or event guard.
        without_only = condition.replace("inputs.only || 'all'", "inputs.only")
        terms = set(re.split(r"\s*&&\s*", without_only)) if "||" not in without_only else set()
        if terms & {"github.event_name == 'push'", "github.ref == 'refs/heads/main'",
                    "github.event_name != 'pull_request'"}:
            return True
        if "scope" in needs and scope_guard in terms:
            return True
        if re.search(r"\b(always|cancelled|failure)\s*\(", condition):
            return False
        return any(guarded(dep, seen | {job}) for dep in needs)

    return [job for job, spec in jobs.items()
            if ("desktop" in f"{job} {spec.get('name', '')}".lower() or "FDESKTOP=1" in str(spec.get("steps", [])))
            and not guarded(job, set())]


class ImageTriggerPaths(unittest.TestCase):
    def test_scope_receives_unknown_paths_and_every_main_push(self):
        workflow = yaml.safe_load((WF / "image.yml").read_text())
        on = workflow[True]
        self.assertNotIn("paths", on["pull_request"])
        self.assertEqual(on["push"]["paths"], LEGACY_PUSH_PATHS)
        self.assertIn("main", on["push"]["branches"])
        self.assertEqual(on["schedule"], [{"cron": "17 8 * * *"}])
        self.assertIn("workflow_dispatch", on)
        self.assertNotIn("merge_group", on)
        self.assertIn("labeled", on["pull_request"]["types"])
        self.assertIn("ready_for_review", on["pull_request"]["types"])

    def test_only_base_policy_selects_a_skip(self):
        jobs = yaml.safe_load((WF / "image.yml").read_text())["jobs"]
        checkout = next(step for step in jobs["scope"]["steps"] if step.get("with", {}).get("path") == "image-policy")
        self.assertEqual(checkout["with"]["ref"], "${{ github.event.repository.default_branch }}")
        gate = yaml.safe_load((WF / "gate.yml").read_text())["jobs"]["merge-gate"]["steps"][0]
        self.assertEqual(gate["with"]["ref"],
                         "${{ github.event_name == 'pull_request' && github.event.repository.default_branch || github.sha }}")
        self.assertIn("mode != 'none'", jobs["scope"]["outputs"]["rootfs"])
        self.assertIn("outputs.rootfs == 'true'", jobs["build-rootfs"]["if"])
        for job in ("image", "installer", "build-secureboot-image", "battery",
                    "battery-secureboot", "battery-secureboot-gate"):
            self.assertIn("outputs.os == 'true'", jobs[job]["if"], job)
        for job in ("smoke", "smoke-gate", "build-fixtures", "build-fixtures-grub"):
            self.assertIn("outputs.smoke == 'true'", jobs[job]["if"], job)
        self.assertLessEqual(jobs["scope"]["timeout-minutes"], 5)

    def test_the_smoke_has_room_to_pass_on_a_busy_runner(self):
        jobs = yaml.safe_load((WF / "image.yml").read_text())["jobs"]
        self.assertGreaterEqual(jobs["smoke"]["timeout-minutes"], 90)

    def test_december_5_exclusions_are_pr_only(self):
        for path in ("os/update/CEREMONY.md", "os/update/ceremony-records/root.json",
                     "os/update/tests/test_tuf_repo.py", "os/update/rehearsal-standins.py"):
            self.assertFalse(policy.starts_image(path), path)
            self.assertTrue(policy.not_image(path), path)
            self.assertTrue(any(policy.glob_re(p).match(path) for p in LEGACY_PUSH_PATHS), path)
        self.assertTrue(policy.starts_image("os/update/nested/README.md"))

    def test_desktop_jobs_cannot_bypass_full_scope(self):
        jobs = yaml.safe_load((WF / "image.yml").read_text())["jobs"]
        self.assertEqual(desktop_scope_errors(jobs), [])
        for job, body, rejected in (
            ("desktop", {"if": "!github.event.pull_request.draft"}, True),
            ("desktop", {"needs": "build-rootfs"}, True),
            ("desktop", {"needs": "build-fixtures"}, True),
            ("desktop", {"needs": "installer"}, False),
            ("desktop", {"needs": "build-fixtures", "if": "!cancelled()"}, True),
            ("desktop", {"needs": "build-fixtures", "if": "always()"}, True),
            ("desktop", {"needs": "scope", "if": "always() && needs.scope.outputs.os == 'true'"}, False),
            ("desktop", {"needs": "scope", "if": "needs.scope.outputs.os == 'true' || always()"}, True),
            ("desktop", {"if": "github.event_name == 'push'"}, False),
            ("display-check", {"steps": [{"run": "make firstboot FDESKTOP=1"}]}, True),
        ):
            with self.subTest(body=body):
                self.assertEqual(desktop_scope_errors({**jobs, job: body}), [job] if rejected else [])

    def test_e2e_runs_on_dashboard_and_shared_ui_without_requiring_fragments(self):
        on = yaml.safe_load((WF / "e2e.yml").read_text())[True]
        self.assertIn("ready_for_review", on["pull_request"]["types"])
        self.assertLessEqual({"dashboard/**", "ui/src/**", "core/**", "tests/e2e/**"},
                             set(on["pull_request"]["paths"]))
