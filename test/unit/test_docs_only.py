# SPDX-License-Identifier: Apache-2.0
"""Docs fast lane (founder go 2026-12-05, changes/alpha-docs-fastlane.md).

A pull request whose changed files are all documentation gets `lint` and `unit` reported as success in seconds on
GitHub-hosted ("docs only: skipped"), while dco, hygiene, the change-fragment check and merge-gate still run for real.
scripts/docs_only.py is the one place that decides; ci.yml and hygiene.yml only read its answer.

Checked here: (1) the classifier's rules, (2) the CI step really runs the BASE commit's copy and answers false on any
doubt (in a throwaway git repository), (3) the workflows wire exactly lint and unit to skip, route only the five cheap
jobs to GitHub-hosted on docs only, and a failed or skipped classifier always means a full run.
"""
import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows"
SCRIPT = ROOT / "scripts" / "docs_only.py"
spec = importlib.util.spec_from_file_location("docs_only", SCRIPT)
docs_only = importlib.util.module_from_spec(spec)
spec.loader.exec_module(docs_only)
_hosted = importlib.util.spec_from_file_location("ci_hosted", Path(__file__).with_name("test_ci_hosted_to_droplets.py"))
ci_hosted = importlib.util.module_from_spec(_hosted)
_hosted.loader.exec_module(ci_hosted)

OUT = "needs.docs-classify.outputs.docs_only"
DOCS_FIRST = "${{ needs.docs-classify.outputs.docs_only == 'true' && 'ubuntu-24.04' || "
SKIP_IF = f"{OUT} != 'true'"
NOTICE_IF = f"{OUT} == 'true'"
# The required checks that get the docs answer. lint and unit skip their steps; the other three run in full.
SKIPS = {("ci.yml", "lint"), ("ci.yml", "unit")}
RUN_FULL = {("ci.yml", "changes"), ("ci.yml", "dco"), ("hygiene.yml", "hygiene")}
# Not required, but merge-gate waits for them: a docs PR skips the whole job (it cannot change what they build).
WHOLE_JOB_SKIP = {("ci.yml", "mqtt-bridge"), ("ci.yml", "rauc-build")}
F = "100644"


def wf(name):
    return yaml.safe_load((WF / name).read_text())


def job(name, j):
    return wf(name)["jobs"][j]


def rows(*paths, mode=F):
    return [(p, mode, mode) for p in paths]


class Classifier(unittest.TestCase):
    def test_markdown_only_is_docs(self):
        ok, report = docs_only.classify(rows("docs/learning/x.md", "README.md", "research-output/notes.md"))
        self.assertTrue(ok, report)

    def test_one_code_file_means_full_ci(self):
        ok, report = docs_only.classify(rows("docs/learning/x.md", "scripts/thing.py"))
        self.assertFalse(ok)
        self.assertIn("FULL  scripts/thing.py: not on the docs allow-list", report)

    def test_markdown_under_github_is_never_docs(self):
        for p in (".github/workflows/x.md", ".github/README.md", ".github/pull_request_template.md"):
            self.assertFalse(docs_only.classify(rows(p))[0], p)

    def test_pictures_in_docs_are_docs(self):
        for p in ("docs/x.png", "docs/design/a.svg", "docs/learning/b.html", "docs/c.webp"):
            self.assertTrue(docs_only.classify(rows(p))[0], p)

    def test_change_fragments_are_docs(self):
        self.assertTrue(docs_only.classify(rows("changes/feat-x.md", "docs/x.md"))[0])
        self.assertFalse(docs_only.is_doc_path("changes/sub/x.md"))   # only fragments, not files below changes/

    def test_empty_diff_means_full_ci(self):
        ok, report = docs_only.classify([])
        self.assertFalse(ok)
        self.assertIn("full CI", report[0])

    def test_markdown_that_tests_read_or_hash_elsewhere_is_not_docs(self):
        # test/qemu/CRITERIA-*.md are hashed by unit tests, os/ is walked by them, tips/entries are product content.
        for p in ("test/qemu/CRITERIA-FIRSTBOOT.md", "os/README.md", "apps/alpha/README.md", "tips/entries/a.md",
                  "mobile/docs/push.md", "lab-kits/x/README.md", "internal/watchdog/LAB-KIT.md"):
            self.assertFalse(docs_only.is_doc_path(p), p)

    def test_data_and_odd_names_are_not_docs(self):
        for p in ("docs/map/features.json", "research-output/evidence/license-matrix.csv", "research/a.txt",
                  "README.MD", "docs", "docs/../scripts/x.md", "/docs/x.md", "docs\\x.md", "Makefile", "CODEOWNERS"):
            self.assertFalse(docs_only.is_doc_path(p), p)

    def test_agent_instructions_are_docs_by_path(self):
        for p in ("CLAUDE.md", "AGENTS.md", "CONTRIBUTING.md", "SECURITY.md"):
            self.assertTrue(docs_only.is_doc_path(p), p)

    def test_symlinks_and_submodules_are_never_docs(self):
        self.assertFalse(docs_only.classify(rows("docs/x.md", mode="120000"))[0])
        self.assertFalse(docs_only.classify(rows("docs/x.md", mode="160000"))[0])
        self.assertFalse(docs_only.classify([("docs/x.md", "100644", "120000")])[0])
        self.assertTrue(docs_only.classify([("docs/x.md", "000000", "100644")])[0])   # a new file
        self.assertTrue(docs_only.classify([("docs/x.md", "100644", "000000")])[0])   # a deleted file

    def test_a_doc_that_code_mentions_means_full_ci(self):
        ok, report = docs_only.classify(rows("docs/design/TAXONOMY.md"),
                                        lambda paths: {"docs/design/TAXONOMY.md": "scripts/app-taxonomy.py"})
        self.assertFalse(ok)
        self.assertIn("mentioned by scripts/app-taxonomy.py", report[-1])

    def test_the_mention_scan_is_not_asked_when_the_path_rule_already_says_full(self):
        def boom(paths):
            raise AssertionError("not needed")
        self.assertFalse(docs_only.classify(rows("x.py"), boom)[0])


def git(cwd, *args):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "ci", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "ci", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    env.pop("GIT_DIR", None)
    env.pop("GIT_WORK_TREE", None)
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout


class InARepository(unittest.TestCase):
    """The real CI step (docs-classify's run script) on a real pull_request-style merge commit."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.r = Path(self.tmp.name) / "repo"
        self.r.mkdir()
        git(self.r, "init", "-q", "-b", "main")
        self.write("scripts/docs_only.py", SCRIPT.read_text())
        self.write("scripts/reader.py", "print(open('docs/learning/used.md').read())\n")
        self.write("docs/learning/used.md", "read by a script\n")
        self.write("docs/learning/free.md", "nobody reads this\n")
        self.write("README.md", "top\n")
        self.commit("base")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, path, text):
        p = self.r / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def commit(self, msg):
        git(self.r, "add", "-A")
        git(self.r, "commit", "-q", "-m", msg)

    def pr(self, files, base_change=None):
        """Branch, change `files`, move main on (optional), check out the merge commit like actions/checkout does."""
        git(self.r, "checkout", "-q", "-b", "pr")
        for path, text in files.items():
            self.write(path, text)
        self.commit("pr")
        git(self.r, "checkout", "-q", "main")
        if base_change:
            base_change()
            self.commit("main moves on")
        git(self.r, "checkout", "-q", "--detach", "main")
        git(self.r, "merge", "-q", "--no-ff", "--no-edit", "pr")

    def step(self):
        run = next(s for s in job("ci.yml", "docs-classify")["steps"] if s.get("id") == "classify")["run"]
        out = Path(self.tmp.name) / "out"
        out.write_text("")
        env = {**os.environ, "RUNNER_TEMP": self.tmp.name, "GITHUB_OUTPUT": str(out)}
        r = subprocess.run(["bash", "-e", "-c", run], cwd=self.r, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        answers = [line for line in out.read_text().splitlines() if line.startswith("docs_only=")]
        self.assertEqual(len(answers), 1, out.read_text())
        return answers[0] == "docs_only=true", r.stdout

    def test_a_docs_only_pr_is_docs(self):
        self.pr({"docs/learning/free.md": "edited\n", "docs/learning/new.md": "new\n"})
        ok, log = self.step()
        self.assertTrue(ok, log)
        self.assertIn("docs only: lint and unit will be skipped", log)

    def test_a_doc_that_a_script_reads_is_full(self):
        self.pr({"docs/learning/used.md": "edited\n"})
        ok, log = self.step()
        self.assertFalse(ok)
        self.assertIn("mentioned by scripts/reader.py", log)

    def test_code_is_full(self):
        self.pr({"docs/learning/free.md": "edited\n", "scripts/reader.py": "print(1)\n"})
        self.assertFalse(self.step()[0])

    def test_a_pr_cannot_loosen_its_own_classifier(self):
        # The PR's copy says "always docs"; the base copy judges the PR, and sees a non-doc file.
        self.pr({"scripts/docs_only.py": SCRIPT.read_text().replace("return False, report\n    hits", "return True, report\n    hits"),
                 "docs/learning/free.md": "edited\n"})
        ok, log = self.step()
        self.assertFalse(ok)
        self.assertIn("FULL  scripts/docs_only.py", log)

    def test_no_classifier_on_the_base_means_full(self):
        git(self.r, "rm", "-q", "scripts/docs_only.py")
        self.commit("no classifier yet")
        self.pr({"docs/learning/free.md": "edited\n"})
        ok, log = self.step()
        self.assertFalse(ok)
        self.assertIn("no classifier on the base", log)

    def test_not_a_merge_commit_means_full(self):
        self.write("docs/learning/free.md", "edited on main\n")
        self.commit("plain commit")
        ok, log = self.step()
        self.assertFalse(ok)

    def test_a_broken_base_classifier_means_full(self):
        self.write("scripts/docs_only.py", "raise SystemExit(3)\n")
        self.commit("broken")
        self.pr({"docs/learning/free.md": "edited\n"})
        self.assertFalse(self.step()[0])

    def test_judged_against_the_moved_base(self):
        # main gains a reader of free.md after the PR branched: the merge commit (what CI tests) is what counts.
        self.pr({"docs/learning/free.md": "edited\n"},
                base_change=lambda: self.write("scripts/reader2.py", "open('docs/learning/free.md')\n"))
        ok, log = self.step()
        self.assertFalse(ok)
        self.assertIn("mentioned by scripts/reader2.py", log)


class Wiring(unittest.TestCase):
    def test_classifier_job_is_hosted_pr_only_and_reads_the_base_copy(self):
        for name in ("ci.yml", "hygiene.yml"):
            j = job(name, "docs-classify")
            self.assertEqual(j["runs-on"], "ubuntu-24.04", name)
            self.assertEqual(j["if"], "github.event_name == 'pull_request'", name)
            self.assertEqual(j["outputs"], {"docs_only": "${{ steps.classify.outputs.docs_only }}"}, name)
            run = next(s for s in j["steps"] if s.get("id") == "classify")["run"]
            self.assertIn("git show HEAD^1:scripts/docs_only.py", run)
            self.assertIn('python3 -I "$RUNNER_TEMP/docs_only.py" --base HEAD^1 --head HEAD', run)
            self.assertNotIn("python3 -I scripts/docs_only.py", run)   # never the PR's own copy
            self.assertNotIn("secrets.", str(j))
        self.assertEqual(job("ci.yml", "docs-classify"), job("hygiene.yml", "docs-classify"))

    def test_lint_and_unit_skip_every_step_on_docs_only_with_a_clear_message(self):
        for name, j in SKIPS:
            spec_ = job(name, j)
            steps = spec_["steps"]
            self.assertEqual(steps[0]["if"], NOTICE_IF, j)
            self.assertIn("docs only: skipped", steps[0]["run"], j)
            for s in steps[1:]:
                self.assertEqual(s.get("if"), SKIP_IF, f"{j}: {s.get('name') or s.get('run') or s.get('uses')}")

    def test_the_cheap_checks_wait_for_the_answer_and_never_skip_on_a_failed_classifier(self):
        for name, j in SKIPS | RUN_FULL:
            spec_ = job(name, j)
            # Jobs keyed on the merge-queue PR number (scripts/mq-key.sh, 2026-12-19) also need queue-key, which is
            # skipped on every other event.
            want = ["docs-classify", "queue-key"] if "queue-key" in str(spec_.get("concurrency", "")) else "docs-classify"
            self.assertEqual(spec_["needs"], want, j)
            # Without !cancelled() a failed (or, on push, skipped) classifier would skip the job, and GitHub counts a
            # skipped required check as passed.
            self.assertTrue(str(spec_["if"]).startswith("${{ !cancelled()"), j)

    def test_dco_hygiene_and_changes_run_for_real(self):
        for name, j in RUN_FULL:
            for s in job(name, j)["steps"]:
                self.assertNotIn(OUT, str(s.get("if", "")), f"{name}:{j} skips a step on docs only")

    def test_docs_only_routes_the_cheap_checks_to_hosted_and_changes_nothing_else(self):
        every = ci_hosted.EVERY_VAR_ON
        for name, j in SKIPS | RUN_FULL:
            ro = job(name, j)["runs-on"]
            self.assertTrue(ro.startswith(DOCS_FIRST), f"{name}:{j}")
            self.assertEqual(ro.count(OUT), 1, f"{name}:{j}")
            docs = ro.replace(OUT, "'true'")
            full = ro.replace(OUT, "'false'")
            for event in ("pull_request", "merge_group", "push"):
                self.assertEqual(ci_hosted.evaluate(docs, event, variables=every), "ubuntu-24.04", f"{name}:{j} {event}")
            # Not docs only (or no answer): exactly the routing without the docs branch.
            plain = "${{ " + ro[len(DOCS_FIRST):]
            for event in ("pull_request", "push", "merge_group"):
                for variables in ({}, every, {"R530_RUNNER": "on"}):
                    self.assertEqual(ci_hosted.evaluate(full, event, variables=variables),
                                     ci_hosted.evaluate(plain, event, variables=variables), f"{name}:{j} {event}")
                    self.assertEqual(ci_hosted.evaluate(ro, event, variables=variables),
                                     ci_hosted.evaluate(plain, event, variables=variables), f"{name}:{j} {event}")

    def test_heavy_ci_jobs_skip_whole_on_docs_only(self):
        for name, j in WHOLE_JOB_SKIP:
            spec_ = job(name, j)
            # queue-key (merge queue only, scripts/mq-key.sh, 2026-12-19) is skipped on every other event.
            self.assertEqual(spec_["needs"], ["docs-classify", "queue-key"], j)
            self.assertEqual(spec_["if"], "${{ !cancelled() && !github.event.pull_request.draft && "
                                          f"{SKIP_IF} }}}}", j)
            self.assertNotIn(OUT, str(spec_["runs-on"]), j)

    def test_no_other_job_reads_the_answer(self):
        allowed = SKIPS | RUN_FULL | WHOLE_JOB_SKIP
        for p in sorted(WF.glob("*.yml")):
            for j, spec_ in (yaml.safe_load(p.read_text()).get("jobs") or {}).items():
                if (p.name, j) in allowed or j == "docs-classify":
                    continue
                self.assertNotIn("docs-classify", str(spec_), f"{p.name}:{j}")

    def test_merge_gate_still_counts_skipped_jobs_as_passed(self):
        # The docs-only ci run concludes success (lint/unit succeed, mqtt-bridge/rauc-build are skipped jobs), and the
        # gate waits for every workflow of the commit as before; its own job is untouched.
        gate = (ROOT / "scripts" / "ci-gate.py").read_text()
        self.assertIn('PASSING = frozenset({"success", "skipped", "neutral"})', gate)
        self.assertNotIn("needs", job("gate.yml", "merge-gate"))


if __name__ == "__main__":
    unittest.main()
