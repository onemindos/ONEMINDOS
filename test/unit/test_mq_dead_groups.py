# SPDX-License-Identifier: Apache-2.0
"""Dead merge-queue groups stop (epic #2454, 2026-12-19). On 2026-12-19 six runs for dropped or rebuilt queue groups
held R530 runners for up to 2 hours: ci, ci-core and merge-gate keyed their concurrency on the run id or the sha for
merge_group, so nothing cancelled a superseded group. Now a cheap queue-key job (scripts/mq-key.sh) gives the PR
number, the heavy jobs key their job-level concurrency on it for merge_group only (a newer group for the same PR cancels
the older one), and a run whose queue branch is already gone cancels itself. merge-gate keeps its shape (no needs, no if, actions:
read) and only gets a first step that fails at once for a gone group instead of polling for up to 320 minutes. pull_request, push and schedule keep their
groups and never cancel more than before. ci-apps.yml got the same fix once #2452 (its owner) landed."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from test_ci_hosted_to_droplets import evaluate

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows"
SCRIPT = ROOT / "scripts" / "mq-key.sh"
KEYED = {"ci.yml": ("lint", "unit", "mqtt-bridge", "changes", "rauc-build"),
         "ci-core.yml": ("plan", "test", "test-postgresql"),
         "ci-apps.yml": ("gate", "gate-kvm")}
# ci-apps keeps validate and plan without needs (sdk/tools/tests/test_ci_apps_paths, test_ci_apps_plan): its key comes from a
# step in plan itself, not from a queue-key job.
QUEUE_KEY_JOB = ("ci.yml", "ci-core.yml")
QUEUE_REF = "refs/heads/gh-readonly-queue/main/pr-2440-a2872905a890e6ac566d14c2c35bc52816ff16ad"


def jobs(name):
    return yaml.safe_load((WF / name).read_text())["jobs"]


def group(expr, event, pr="2440", job_index="0", run_id="777", plan_pr=None):
    """The concurrency expressions use format(), which test_ci_hosted_to_droplets.evaluate does not read; resolve
    them here for the two branches they have."""
    mq = event == "merge_group"
    inner = expr.strip()[3:-2].strip()
    mq_fmt, other_fmt = inner.split(" || format(", 1)
    if mq:
        tmpl = mq_fmt.split("format('", 1)[1].split("'", 1)[0]
        return tmpl.format(job_index, (plan_pr if "needs.plan" in mq_fmt else pr) or run_id)
    tmpl = other_fmt.split("'", 2)[1]
    return tmpl.format(run_id, job_index)


class Workflows(unittest.TestCase):
    def test_queue_key_runs_only_in_the_merge_queue_and_needs_no_secret(self):
        for wf in QUEUE_KEY_JOB:
            qk = jobs(wf)["queue-key"]
            with self.subTest(wf=wf):
                # ci-core's jobs also carry the draft condition (test_ci_draft_policy); a queue run is never a draft.
                self.assertIn("github.event_name == 'merge_group'", qk["if"])
                self.assertEqual(evaluate(qk["if"], "merge_group"), True)
                for event in ("pull_request", "push", "schedule"):
                    self.assertEqual(evaluate(qk["if"], event), False)
                self.assertEqual(qk["runs-on"], "ubuntu-24.04")
                self.assertEqual(qk["permissions"], {"contents": "read", "actions": "write"})
                self.assertNotIn("secrets.", str(qk))
                self.assertEqual(qk["steps"][-1]["run"], "sh scripts/mq-key.sh")

    def test_merge_queue_jobs_share_a_per_pr_group_and_cancel_the_older_one(self):
        for wf, names in KEYED.items():
            for name in names:
                c = jobs(wf)[name]["concurrency"]
                with self.subTest(job=f"{wf}:{name}"):
                    self.assertEqual(c["cancel-in-progress"], "${{ github.event_name == 'merge_group' }}")
                    old = group(c["group"], "merge_group", pr="2440", run_id="1", plan_pr="2440")
                    new = group(c["group"], "merge_group", pr="2440", run_id="2", plan_pr="2440")
                    other = group(c["group"], "merge_group", pr="2448", run_id="3", plan_pr="2448")
                    self.assertEqual(old, new)          # same PR, newer group: same key, the older job is cancelled
                    self.assertNotEqual(old, other)     # another PR's group is never touched
                    self.assertIn("pr-2440", old)
                    # Matrix entries of one run never share a group.
                    self.assertNotEqual(old, group(c["group"], "merge_group", job_index="1", plan_pr="2440"))

    def test_other_events_get_a_group_of_their_own_run(self):
        for wf, names in KEYED.items():
            for name in names:
                c = jobs(wf)[name]["concurrency"]
                for event in ("pull_request", "push", "schedule", "workflow_dispatch"):
                    with self.subTest(job=f"{wf}:{name}", event=event):
                        self.assertNotEqual(group(c["group"], event, run_id="1"), group(c["group"], event, run_id="2"))
                        self.assertEqual(evaluate(c["cancel-in-progress"], event), False)

    def test_workflow_level_concurrency_is_unchanged(self):
        want = {
            "ci.yml": ("ci-${{ github.event_name == 'pull_request' && github.ref || github.run_id }}",
                       "${{ github.event_name == 'pull_request' }}"),
            "ci-core.yml": ("ci-core-${{ github.event_name == 'pull_request' && github.event.pull_request.number || github.run_id }}",
                            "${{ github.event_name == 'pull_request' }}"),
            "ci-apps.yml": ("ci-apps-${{ github.event_name == 'pull_request' && github.ref || github.run_id }}",
                            "${{ github.event_name == 'pull_request' }}"),
            "gate.yml": ("merge-gate-${{ github.event.pull_request.number || github.sha }}",
                         "${{ github.event_name == 'pull_request' }}"),
        }
        for wf, (grp, cancel) in want.items():
            c = yaml.safe_load((WF / wf).read_text())["concurrency"]
            self.assertEqual((c["group"], c["cancel-in-progress"]), (grp, cancel), wf)

    def test_jobs_still_run_when_queue_key_is_skipped(self):
        # queue-key is skipped outside the merge queue: every job that needs it must not need its success.
        for wf, names in KEYED.items():
            for name in names:
                j = jobs(wf)[name]
                needs = j.get("needs", [])
                needs = [needs] if isinstance(needs, str) else needs
                with self.subTest(job=f"{wf}:{name}"):
                    if "queue-key" in needs:
                        self.assertIn("!cancelled()", str(j.get("if", "")))
                    else:
                        self.assertEqual(needs, ["plan"])   # through plan, which carries the key
        self.assertEqual(jobs("ci-core.yml")["plan"]["outputs"]["mq_pr"], "${{ needs.queue-key.outputs.pr }}")

    def test_no_job_below_queue_key_relies_on_the_implicit_success(self):
        # A job's default if is success(), which needs every ancestor to have succeeded. queue-key is skipped outside the
        # merge queue, so a job anywhere below it without its own status check is skipped too: on PR #2460's first ready
        # run (2026-12-19) ci-core's test shards were skipped although plan said run=true.
        for wf in ("ci.yml", "ci-core.yml", "ci-apps.yml", "gate.yml"):
            js = jobs(wf)

            def needs(j):
                n = js[j].get("needs", [])
                return [n] if isinstance(n, str) else n

            def ancestors(j):
                out = set()
                for n in needs(j):
                    out |= {n} | ancestors(n)
                return out

            for name in js:
                if "queue-key" not in ancestors(name):
                    continue
                cond = str(js[name].get("if", ""))
                with self.subTest(job=f"{wf}:{name}"):
                    self.assertTrue("!cancelled()" in cond or "always()" in cond, cond)
                    for n in needs(name):
                        if n != "queue-key" and n != "docs-classify":
                            # Without success() the job must still wait for a direct need that actually passed.
                            self.assertIn(f"needs.{n}.result == 'success'", cond)

    def test_merge_gate_stops_at_once_for_a_gone_group(self):
        gate = jobs("gate.yml")["merge-gate"]
        self.assertNotIn("needs", gate)
        self.assertNotIn("if", gate)
        self.assertNotIn("permissions", gate)   # the workflow's actions: read stays; it never cancels
        step = gate["steps"][1]
        self.assertEqual(step["if"], "github.event_name == 'merge_group'")
        self.assertEqual(step["run"], "sh scripts/mq-key.sh")
        self.assertEqual(step["env"]["MQ_CANCEL"], "0")
        self.assertIn("scripts/mq-key.sh", gate["steps"][0]["with"]["sparse-checkout"])
        self.assertIn("ci-gate.py", gate["steps"][2]["run"])

    def test_ci_apps_plan_carries_the_key_and_stops_a_gone_group(self):
        apps = jobs("ci-apps.yml")
        self.assertNotIn("queue-key", apps)
        self.assertNotIn("needs", apps["plan"])
        self.assertNotIn("permissions", apps["plan"])   # read-only: it fails a gone group, it never cancels
        self.assertEqual(apps["plan"]["outputs"]["mq_pr"], "${{ steps.key.outputs.pr }}")
        steps = apps["plan"]["steps"]
        key = next(i for i, s in enumerate(steps) if s.get("id") == "key")
        self.assertEqual(steps[key]["if"], "github.event_name == 'merge_group'")
        self.assertEqual(steps[key]["run"], "sh scripts/mq-key.sh")
        self.assertEqual(steps[key]["env"]["MQ_CANCEL"], "0")
        self.assertLess(key, next(i for i, s in enumerate(steps) if s.get("id") == "changed"))   # before the plan
        self.assertIn("checkout", steps[0]["uses"])
        for name in ("gate", "gate-kvm"):
            self.assertEqual(apps[name]["needs"], "plan", name)


class Script(unittest.TestCase):
    def run_key(self, ref, gh_exit=0, gh_err="", cancel=None):
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "gh"
            calls = Path(tmp) / "calls"
            fake.write_text(f"#!/bin/sh\necho \"$*\" >> {calls}\n"
                            f"if [ \"$1\" = api ]; then printf '%s' '{gh_err}' >&2; exit {gh_exit}; fi\nexit 0\n")
            fake.chmod(0o755)
            out = Path(tmp) / "out"
            sleep = Path(tmp) / "sleep"   # no real 120 s wait in a unit test
            sleep.write_text("#!/bin/sh\nexit 0\n")
            sleep.chmod(0o755)
            env = {"PATH": f"{tmp}:{os.environ['PATH']}", "REF": ref, "REPO": "onemindos/ONEMINDOS",
                   "RUN_ID": "42", "GITHUB_OUTPUT": str(out), "RUNNER_TEMP": tmp}
            if cancel is not None:
                env["MQ_CANCEL"] = cancel
            r = subprocess.run(["sh", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=30)
            return r, (out.read_text() if out.exists() else ""), (calls.read_text() if calls.exists() else "")

    def test_a_live_group_gives_its_pr_number_and_runs_on(self):
        r, out, calls = self.run_key(QUEUE_REF)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(out, "pr=2440\n")
        self.assertIn("api repos/onemindos/ONEMINDOS/git/ref/heads/gh-readonly-queue/main/pr-2440-", calls)
        self.assertNotIn("run cancel", calls)

    def test_a_gone_group_cancels_its_run(self):
        r, out, calls = self.run_key(QUEUE_REF, gh_exit=1, gh_err="gh: Not Found (HTTP 404)")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("run cancel 42 -R onemindos/ONEMINDOS", calls)

    def test_the_gate_fails_a_gone_group_without_cancelling(self):
        r, out, calls = self.run_key(QUEUE_REF, gh_exit=1, gh_err="gh: Not Found (HTTP 404)", cancel="0")
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("run cancel", calls)
        self.assertIn("can never land", r.stdout)

    def test_any_other_api_error_never_stops_a_group(self):
        r, out, calls = self.run_key(QUEUE_REF, gh_exit=1, gh_err="gh: Server Error (HTTP 502)")
        self.assertEqual(r.returncode, 0)
        self.assertNotIn("run cancel", calls)
        self.assertEqual(out, "pr=2440\n")

    def test_a_ref_that_is_not_a_queue_ref_fails(self):
        for ref in ("refs/heads/main", "refs/heads/gh-readonly-queue/main/pr-x-abc", "refs/pull/1/merge"):
            r, out, calls = self.run_key(ref)
            self.assertNotEqual(r.returncode, 0, ref)
            self.assertEqual(out, "", ref)


if __name__ == "__main__":
    unittest.main()
