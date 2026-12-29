# SPDX-License-Identifier: Apache-2.0
"""CI speed wiring (CI-03, issue 228): the gateway shards really run in parallel, stay inside their
timeout, and the non-blocking Secure Boot step can never hold up the required battery steps.

Why: until 2026-11-25 `make -C core test` dropped PYTEST_ARGS, so every ci-core shard ran on one core
(PostgreSQL shard 3/4: 2262 tests in 3441 s against a 60-minute timeout), and the Secure Boot step ran
for about 50 minutes before the required firewall and battery steps.
"""
import importlib.util
import re
import shlex
import subprocess
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows"
spec = importlib.util.spec_from_file_location("ci_core_matrix", ROOT / "scripts" / "ci-core-matrix.py")
cm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cm)

# Minutes. The timeout only catches a hang. A SQLite shard takes well under 20 (CI-03 target). A PostgreSQL
# shard takes about 17 min of pytest plus about 3 of setup on the onemind-kvm droplets even at 20 shards
# (PR 1458: 4 shards hit 60 min at about 60%), so its job keeps the 60-minute net, not the SQLite 30.
SHARD_TIMEOUT_MAX = {"test": 30, "test-postgresql": 60}


def load(name):
    return yaml.safe_load((WF / name).read_text(encoding="utf-8"))


def step(steps, prefix):
    hits = [i for i, s in enumerate(steps) if s.get("name", "").startswith(prefix)]
    if len(hits) != 1:
        raise AssertionError(f"expected one step named {prefix!r}, found {len(hits)}")
    return hits[0], steps[hits[0]]


class CoreShards(unittest.TestCase):
    def test_make_test_passes_pytest_args(self):
        mk = (ROOT / "core" / "Makefile").read_text(encoding="utf-8")
        recipe = re.search(r"^test: sync\n((?:\t.*\n)+)", mk, re.M)
        self.assertIsNotNone(recipe, "core/Makefile has no `test: sync` target")
        self.assertIn("$(PYTEST_ARGS)", recipe.group(1), "ci-core's -n auto would be dropped again")
        expanded = subprocess.check_output(
            ["make", "-C", "core", "-n", "-o", "sync", "test",
             "PYTEST_ARGS=-n 2 --dist loadgroup --durations=20"],
            cwd=ROOT, text=True,
        )
        commands = [shlex.split(line) for line in expanded.splitlines()]
        self.assertIn(
            ["uv", "run", "python", "-m", "test_runner", "-q", "-n", "2",
             "--dist", "loadgroup", "--durations=20"], commands,
        )

    def test_both_backends_run_xdist_on_their_shard(self):
        jobs = load("ci-core.yml")["jobs"]
        for name in ("test", "test-postgresql"):
            job = jobs[name]
            _, suite = step(job["steps"], "Core suite")
            self.assertRegex(suite["run"], r"^make -C core test PYTEST_ARGS=\"[^\"]*-n auto", name)
            self.assertIn("--dist loadgroup", suite["run"], name)   # keeps the real-NATS group on one worker
            self.assertIn("--durations=", suite["run"], name)       # the slowest tests show in every log
            self.assertEqual(suite["env"]["ONEMIND_TEST_SHARD"], "${{ matrix.shard }}", name)
            self.assertLessEqual(job["timeout-minutes"], SHARD_TIMEOUT_MAX[name], name)

    def test_shard_counts_match_the_matrix(self):
        for backend in ("sqlite", "postgresql"):
            shards = [j["shard"] for j in cm.shards("push") if j["backend"] == backend]
            n = len(shards)
            self.assertGreaterEqual(n, 3, backend)
            self.assertEqual(sorted(shards), sorted(f"{k}/{n}" for k in range(1, n + 1)), backend)

    def test_postgresql_shards_fit_their_timeout(self):
        # 20 shards (scripts/ci-core-matrix.py) at about 20 min each on the droplets: 4 shards hit the
        # 60-minute timeout (PR 1458), and a 30-minute net leaves no room for a droplet 1.4x slower.
        jobs = load("ci-core.yml")["jobs"]
        self.assertEqual(jobs["test-postgresql"]["timeout-minutes"], 60)
        self.assertEqual(cm.POSTGRES_SHARDS, 20)

    def test_runner_routing_keeps_core_on_the_r530_for_approved_runs(self):
        jobs = load("ci-core.yml")["jobs"]
        for name in ("plan", "test"):
            ro = jobs[name]["runs-on"]
            self.assertIn("vars.R530_RUNNER == 'on'", ro, name)
            self.assertIn("vars.R530_TRAIN_SHAS", ro, name)
            self.assertIn('"self-hosted","onemind-r530"', ro, name)
        self.assertIn("merge_group", load("ci-core.yml")[True])   # yaml reads `on:` as True


class SecureBootStep(unittest.TestCase):
    def setUp(self):
        self.steps = load("battery.yml")["jobs"]["battery"]["steps"]

    def test_secure_boot_runs_after_the_required_steps(self):
        sb, sb_step = step(self.steps, "Secure Boot and signed UKI")
        bat, _ = step(self.steps, "Battery up to")
        fw, _ = step(self.steps, "Host firewall scan")
        fb, _ = step(self.steps, "First boot into OneMind")
        self.assertGreater(sb, bat)
        self.assertGreater(bat, fw)
        self.assertGreater(fw, fb)
        trim, _ = step(self.steps, "Trim and mask the serial log")
        self.assertLess(sb, trim, "its serial log and verdicts are collected by the trim step")

    def test_secure_boot_is_bounded_and_blocking(self):
        # Blocking since the final review (rv9 T1, core train #1627): a broken signed-boot path must not ship green.
        _, sb = step(self.steps, "Secure Boot and signed UKI")
        self.assertNotIn("continue-on-error", sb)
        self.assertEqual(sb["timeout-minutes"], 90)  # the real step took 56 min (lanes-all) and 41 min (main nightly); 20 killed it every run
        # Since the fast pipeline (2026-12-02) the step also runs only in battery.yml part `all` or `secureboot` (the
        # battery-secureboot leg of image.yml); it is still gated by inputs.secureboot exactly as before.
        # Since the Secure Boot legs (2026-12-04) also only when the leg owns SB cases (empty `cases`: always, as before).
        self.assertEqual(sb["if"], "inputs.secureboot && (inputs.part == 'all' || inputs.part == 'secureboot') "
                                   "&& steps.cases.outputs.sb == 'true'")
        m = re.search(r"timeout --signal=INT --kill-after=\S+ (\d+)m make secureboot-test", sb["run"])
        self.assertIsNotNone(m, "SIGINT first, so secureboot.py writes partial verdicts and stops QEMU")
        self.assertLess(int(m.group(1)), sb["timeout-minutes"])
        # Room to write the verdicts and stop QEMU after the SIGINT, and headroom over the slowest real run (56 min).
        self.assertGreaterEqual(sb["timeout-minutes"] - int(m.group(1)), 5)
        self.assertGreaterEqual(int(m.group(1)), 56 + 15)

    def test_rootfs_tar_survives_the_battery_cleanup(self):
        _, bat = step(self.steps, "Battery up to")
        run = bat["run"]
        keep = run.index("out/sb-keep/")
        # sudo-free clean-up since #1512 (FU5): safe on every runner.
        self.assertLess(keep, run.index("rm -f out/rootfs-*.tar"), "the tar is kept before it is deleted")
        self.assertLess(run.index("rm -f out/rootfs-*.tar"), run.index("make battery"))
        self.assertNotIn("sudo", run)
        self.assertEqual(bat["env"]["SECUREBOOT"], "${{ inputs.secureboot }}")
        _, sb = step(self.steps, "Secure Boot and signed UKI")
        self.assertLess(sb["run"].index("out/sb-keep/rootfs-*.tar out/"), sb["run"].index("make secureboot-test"))


if __name__ == "__main__":
    unittest.main()
