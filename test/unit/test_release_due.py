# SPDX-License-Identifier: Apache-2.0
"""scripts/release/release_due.py and release-on-merge.yml (WO-21): one test per rule, in a throwaway git repo."""
import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("release_due", ROOT / "scripts" / "release" / "release_due.py")
D = importlib.util.module_from_spec(spec)
spec.loader.exec_module(D)

V = "0.1.20261218024810"
OLDER = "0.1.20261216121353"
WORKFLOW = ROOT / ".github" / "workflows" / "release-on-merge.yml"


def targets(*versions, board="x86_64-efi"):
    return {"signed": {"targets": {f"{board}/{v}/onemind-{board}-{v}.raucb": {"custom": {"board": board, "version": v}}
                                   for v in versions}}}


def run(**kw):
    return {"id": 7, "name": "security-nightly", "event": "schedule", "status": "completed", "conclusion": "success",
            "head_sha": "0" * 40, "actor": {"login": "someone"}, **kw}


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.repo = self.dir / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.base = self.commit("os/a", "1")
        self.release(V)

    def git(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t",
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        return subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True, text=True,
                              env=env).stdout.strip()

    def commit(self, path, text):
        f = self.repo / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", path)
        return self.git("rev-parse", "HEAD")

    def release(self, version):
        """What the nightly's publish job does: a generated commit on main's head, tagged, not on main."""
        self.git("checkout", "-q", "--detach")
        self.git("commit", "-q", "--allow-empty", "-m", "os: security snapshot")
        self.git("tag", f"os-security-{version}")
        self.git("checkout", "-q", "main")

    def ask(self, *runs, main=None, channel=None):
        (self.dir / "runs.json").write_text(json.dumps([{"workflow_runs": list(runs)}]))
        return D.decide(self.repo, main or self.git("rev-parse", "HEAD"), channel or targets(V),
                        D.read_runs([self.dir / "runs.json"]))

    def assertDue(self, answer):
        self.assertTrue(answer[0], answer[1])

    def assertNotDue(self, answer, why):
        self.assertFalse(answer[0], answer[1])
        self.assertIn(why, answer[1])


class Rules(Case):
    def test_1_the_newest_x86_version_counts(self):
        self.commit("os/a", "2")
        self.release("0.1.20261219000000")
        both = targets(V, "0.1.20261219000000")
        both["signed"]["targets"].update(targets("0.1.20261231000000", board="arm64-efi")["signed"]["targets"])
        self.assertNotDue(self.ask(channel=both), "is the commit release 0.1.20261219000000")
        self.assertEqual(D.newest_version(targets("0.9." + V[4:], "0.10." + V[4:])), "0.10." + V[4:])

    def test_1_an_unknown_last_release_is_an_error(self):
        self.commit("os/a", "2")
        for name, channel in (("no x86 bundle", targets()), ("no such tag", targets(OLDER)),
                              ("malformed version", targets("0.1.0-dev")), ("shape", {"signed": {}}), ("list", [])):
            with self.subTest(name), self.assertRaises(D.Unknown):
                self.ask(channel=channel or {"x": 1})

    def test_1_a_parent_outside_main_is_an_error(self):
        self.git("checkout", "-q", "-b", "side")
        self.commit("os/side", "1")
        self.git("checkout", "-q", "--detach")
        self.git("commit", "-q", "--allow-empty", "-m", "generated")
        self.git("tag", f"os-security-{OLDER}")
        self.git("checkout", "-q", "main")
        self.commit("os/a", "2")
        with self.assertRaisesRegex(D.Unknown, "not in main's history"):
            self.ask(channel=targets(OLDER))

    def test_1_a_tag_without_one_parent_is_an_error(self):
        self.git("tag", f"os-security-{OLDER}", self.base)      # the root commit has no parent
        with self.assertRaisesRegex(D.Unknown, "exactly one parent"):
            self.ask(channel=targets(OLDER))

    def test_2_main_is_the_released_commit(self):
        self.assertNotDue(self.ask(), "is the commit release")

    def test_3_only_files_outside_the_image(self):
        for path in ("docs/x.md", "test/unit/x.py", "ui/package.json", "os/update/CHANNEL.md",
                     "os/update/tests/deep/x.py"):
            self.commit(path, "x")
        self.assertNotDue(self.ask(), "reaches the image")

    def test_3_a_file_moved_out_of_the_image_counts(self):
        (self.repo / "docs").mkdir()
        self.git("mv", "os/a", "docs/a")
        self.git("commit", "-q", "-m", "move")
        self.assertDue(self.ask())

    def test_4_a_run_that_is_not_finished(self):
        self.commit("os/a", "2")
        for status in ("requested", "waiting", "pending", "queued", "in_progress"):
            with self.subTest(status):
                self.assertNotDue(self.ask(run(status=status)), f"security-nightly run 7 is {status}")

    def test_4_a_waiting_renewal(self):
        self.commit("os/a", "2")
        self.assertNotDue(self.ask(run(event="schedule", status="pending")), "is pending")

    def test_4_a_running_promotion(self):
        self.commit("os/a", "2")
        self.assertNotDue(self.ask(run(name="release", event="workflow_dispatch", status="in_progress")),
                          "release run 7 is in_progress")

    def test_4_several_unfinished_runs_together(self):
        # The channel's queue holds many runs. One left over is enough, wherever it stands in the lists.
        head = self.commit("os/a", "2")
        unfinished = [run(id=1, status="in_progress"), run(id=2, status="pending"), run(id=3, status="pending"),
                      run(id=4, name="release", event="workflow_dispatch", status="queued")]
        finished = [run(id=5), run(id=6, event="workflow_dispatch", conclusion="failure"),
                    run(id=7, event="pull_request", status="in_progress")]
        self.assertNotDue(self.ask(*finished, *unfinished), "run 1 is in_progress")
        for left in unfinished:
            with self.subTest(left=left["id"]):
                self.assertNotDue(self.ask(*finished, left), f"run {left['id']} is {left['status']}")
        self.assertDue(self.ask(*finished))

        # The same across files and pages, the way the workflow hands them over.
        files = []
        for n, pages in enumerate(([[]], [finished, []], [finished, unfinished[1:]])):
            files.append(self.dir / f"runs-{n}.json")
            files[-1].write_text(json.dumps([{"workflow_runs": page} for page in pages]))
        self.assertNotDue(D.decide(self.repo, head, targets(V), D.read_runs(files)), "run 2 is pending")
        self.assertDue(D.decide(self.repo, head, targets(V), D.read_runs(files[:2])))

    def test_4_pull_request_runs_do_not_count(self):
        self.commit("os/a", "2")
        self.assertDue(self.ask(run(event="pull_request", status="in_progress")))

    def test_5_a_red_try_is_not_repeated_until_main_moves(self):
        tried = self.commit("os/a", "2")
        red = run(event="workflow_dispatch", actor={"login": "github-actions[bot]"}, head_sha=tried,
                  conclusion="failure")
        for conclusion in ("failure", "success", "cancelled"):
            with self.subTest(conclusion):
                self.assertNotDue(self.ask({**red, "conclusion": conclusion}), "run 7 was already started")
        self.commit("docs/x.md", "x")
        self.assertDue(self.ask(red))

    def test_5_only_this_workflows_runs_count_as_a_try(self):
        head = self.commit("os/a", "2")
        self.assertDue(self.ask(run(event="workflow_dispatch", head_sha=head),       # a person's own run
                                run(event="schedule", head_sha=head, actor={"login": "github-actions[bot]"})))

    def test_6_due(self):
        self.commit("core/x.py", "x")
        self.commit("docs/x.md", "x")
        due, reason = self.ask()
        self.assertTrue(due)
        self.assertEqual(reason, f"1 changed file(s) reach the image since release {V}.")


class CommandLine(Case):
    def call(self, channel, runs='{"workflow_runs": []}'):
        (self.dir / "t.json").write_text(channel)
        (self.dir / "r.json").write_text(runs)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = D.main(["--git", str(self.repo), "--main", self.git("rev-parse", "HEAD"),
                           "--targets", str(self.dir / "t.json"), "--runs", str(self.dir / "r.json")])
        return code, out.getvalue(), err.getvalue()

    def test_answer(self):
        self.commit("go.mod", "x")
        code, out, _ = self.call(json.dumps(targets(V)))
        self.assertEqual(code, 0)
        self.assertRegex(out, r"\Adue=true\nreason=[^\n]+\n\Z")

    def test_unreadable_input_is_an_error_and_never_due(self):
        self.commit("os/a", "2")
        good = json.dumps(targets(V))
        for channel, runs in (("", '{"workflow_runs": []}'), ("<html>", '{"workflow_runs": []}'),
                              (good, '{"message": "rate limited"}'), (good, "")):
            with self.subTest(channel=channel[:9], runs=runs):
                code, out, err = self.call(channel, runs)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("::error::", err)


class ImageInputs(unittest.TestCase):
    def test_every_repo_file_the_image_copies_is_an_input(self):
        text = (ROOT / "os/rootfs/Containerfile").read_text().replace("\\\n", " ")
        sources = []
        for line in re.findall(r"^\s*(?:COPY|ADD)\s+(.+)$", text, re.M | re.I):
            words = line.split()
            if any(w.startswith("--from=") for w in words):
                continue
            sources += [w for w in words if not w.startswith("--")][:-1]
        self.assertGreater(len(sources), 30)
        for src in sources:
            with self.subTest(src):
                self.assertTrue(D.reaches_image(src), f"{src} is copied into the image build but release_due.py "
                                                      "does not count it: add it to IMAGE_DIRS or IMAGE_FILES")

    def test_the_listed_inputs_exist(self):
        for p in D.IMAGE_DIRS + D.IMAGE_FILES:
            self.assertTrue((ROOT / p).exists(), p)


class Workflow(unittest.TestCase):
    def setUp(self):
        self.text = WORKFLOW.read_text()
        self.wf = yaml.safe_load(self.text)
        self.jobs = self.wf["jobs"]

    def test_triggers(self):
        on = self.wf.get("on", self.wf.get(True))       # PyYAML reads a bare `on` as True
        self.assertEqual(set(on), {"push", "workflow_run", "schedule", "workflow_dispatch"})
        self.assertEqual(on["push"], {"branches": ["main"]})
        self.assertEqual(on["workflow_run"],
                         {"workflows": ["security-nightly"], "types": ["completed"], "branches": ["main"]})
        nightly = yaml.safe_load((WORKFLOW.parent / "security-nightly.yml").read_text())
        self.assertEqual(nightly["name"], "security-nightly")       # workflow_run matches by name
        self.assertRegex(on["schedule"][0]["cron"], r"^[1-5]?[13579] \*/4 \* \* \*$")
        self.assertIn("github.event.workflow_run.event != 'pull_request'", self.jobs["look"]["if"])

    def test_no_key_and_no_place_in_the_channel_queue(self):
        self.assertNotRegex(self.text, r"secrets\s*[.\[]|secrets:")
        self.assertEqual(self.wf["permissions"], {"contents": "read", "actions": "write"})
        self.assertEqual(self.wf["concurrency"], {"group": "release-on-merge", "cancel-in-progress": False})
        for name, job in self.jobs.items():
            self.assertEqual(job["runs-on"], "ubuntu-24.04", name)
            for key in ("environment", "permissions", "concurrency", "uses"):
                self.assertNotIn(key, job, name)

    def test_checkout_is_full_and_keeps_no_token(self):
        self.assertEqual(self.jobs["look"]["steps"][0]["with"],
                         {"ref": "main", "fetch-depth": 0, "persist-credentials": False})

    def test_only_the_guarded_step_starts_a_run(self):
        steps = self.jobs["look"]["steps"]
        starts = [s for s in steps if "gh workflow run" in s.get("run", "")]
        self.assertEqual(len(starts), 1)
        self.assertEqual(starts[0]["if"], "steps.due.outputs.due == 'true' && vars.ONEMIND_RELEASE_ON_MERGE == 'true'"
                                          " && github.event_name != 'workflow_dispatch'")
        self.assertEqual(starts[0]["run"].strip(),
                         'gh workflow run security-nightly.yml -R "$GITHUB_REPOSITORY" --ref main '
                         "-f force_rebuild=true -f dry_run=false")
        self.assertNotIn("rollout", self.text.lower())


if __name__ == "__main__":
    unittest.main()
