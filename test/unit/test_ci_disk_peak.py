# SPDX-License-Identifier: Apache-2.0
"""Peak disk use of the image jobs (scripts/ci-disk-peak.sh): every heavy job samples it for its whole run and reports
the lowest free space it saw, so the hosted runners' disk headroom comes from real runs (image move, 2026-12-19)."""
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows"
SCRIPT = ROOT / "scripts" / "ci-disk-peak.sh"
CHECKOUT = "actions/checkout@"
HEAVY = {"image.yml": ("build-rootfs", "build-fixtures", "build-fixtures-grub", "build-secureboot-image", "image",
                       "installer", "smoke", "dataenc"),
         "battery.yml": ("battery",)}


class Wiring(unittest.TestCase):
    def test_every_heavy_job_samples_from_the_checkout_and_reports_always(self):
        for wf, names in HEAVY.items():
            jobs = yaml.safe_load((WF / wf).read_text())["jobs"]
            for name in names:
                with self.subTest(job=f"{wf}:{name}"):
                    steps = jobs[name]["steps"]
                    uses = [str(s.get("uses", "")) for s in steps]
                    runs = [str(s.get("run", "")) for s in steps]
                    checkout = next(i for i, u in enumerate(uses) if u.startswith(CHECKOUT))
                    self.assertEqual(runs[checkout + 1], "sh scripts/ci-disk-peak.sh start")
                    report = [i for i, r in enumerate(runs) if r == "sh scripts/ci-disk-peak.sh report"]
                    self.assertEqual(len(report), 1)
                    self.assertEqual(steps[report[0]]["if"], "always()")
                    # It only measures: never a step that can fail the job on its own (the script exits 0).
                    self.assertNotIn("continue-on-error", steps[report[0]])


class Script(unittest.TestCase):
    def run_script(self, arg, env):
        return subprocess.run(["sh", str(SCRIPT), arg], env=env, capture_output=True, text=True, timeout=30)

    def test_start_then_report_prints_the_lowest_free_space_and_stops_the_sampler(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = Path(tmp) / "summary.md"
            env = {"PATH": os.environ["PATH"], "RUNNER_TEMP": tmp, "GITHUB_WORKSPACE": tmp,
                   "GITHUB_STEP_SUMMARY": str(summary), "GITHUB_JOB": "fixtures", "DISK_PEAK_INTERVAL": "1"}
            self.assertEqual(self.run_script("start", env).returncode, 0)
            pid = int((Path(tmp) / "disk-peak.pid").read_text())
            time.sleep(2.5)
            out = self.run_script("report", env)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertIn("lowest free", out.stdout)
            self.assertIn("peak used", out.stdout)
            self.assertIn("Peak disk use (fixtures", summary.read_text())
            self.assertGreaterEqual(len((Path(tmp) / "disk-peak.log").read_text().splitlines()), 3)
            time.sleep(0.2)
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)

    def test_report_without_start_never_fails_the_job(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = self.run_script("report", {"PATH": os.environ["PATH"], "RUNNER_TEMP": tmp})
            self.assertEqual(out.returncode, 0)
            self.assertIn("no samples", out.stdout)

    def test_the_lowest_free_value_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Size 100 GiB; free 60, then 20, then 50 GiB: the report shows the low point, 20 free and 80 used.
            gib = 1048576
            (Path(tmp) / "disk-peak.log").write_text(f"/ {100 * gib} {60 * gib}\n/ {100 * gib} {20 * gib}\n"
                                                     f"/ {100 * gib} {50 * gib}\n")
            fake = Path(tmp) / "bin"
            fake.mkdir()
            (fake / "df").write_text("#!/bin/sh\nexit 1\n")   # the final sample adds nothing
            (fake / "df").chmod(0o755)
            out = self.run_script("report", {"PATH": f"{fake}:{os.environ['PATH']}", "RUNNER_TEMP": tmp})
            self.assertIn("/: size 100.0 GiB, lowest free 20.0 GiB, peak used 80.0 GiB (3 samples)", out.stdout)


if __name__ == "__main__":
    unittest.main()
