# SPDX-License-Identifier: Apache-2.0
"""The merge gate of a pull request (WO-85): scripts/gate-judge.py, gate-judge.yml and gate-signal.yml."""
import importlib.util
import itertools
import json
import os
import re
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows"
spec = importlib.util.spec_from_file_location("gate_judge", ROOT / "scripts" / "gate-judge.py")
J = importlib.util.module_from_spec(spec)
spec.loader.exec_module(J)

T0 = 1_800_000_000          # when the pull request's event created its runs
SHA = "a" * 40
READY_PR = [{"number": 7, "draft": False}]


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run(rid, name, status="completed", conclusion="success", at=0, again=None):
    return {"id": rid, "name": name, "workflow_id": sum(map(ord, name)), "status": status,
            "conclusion": conclusion if status == "completed" else None, "display_title": "WO-00: a title",
            "path": f".github/workflows/{'gate' if name == 'merge-gate' else name}.yml",
            "html_url": f"https://x/{rid}", "created_at": iso(T0 + at),
            "run_started_at": iso(T0 + (at if again is None else again))}


def signal(rid=100, at=0, title=J.READY, **kw):
    """As GitHub sends it: the run-name is the title and the name too, so only the path says which workflow it is."""
    return {**run(rid, "gate-signal", at=at, **kw), "name": title, "display_title": title}


GREEN = [run(1, "ci"), run(2, "hygiene"), run(3, "image")]


def passing_image(_number):
    return "passing", "full image passed"


class Look(unittest.TestCase):
    """The table: what one look at the commit answers."""

    def look(self, runs, pulls=READY_PR, now=3600):
        with mock.patch("builtins.print"):
            return J.look(pulls, runs, T0 + now, passing_image)

    def test_table(self):
        running = {"status": "in_progress"}
        for name, runs, state, words in (
            ("nothing ended", [signal(), run(1, "ci", **running), run(3, "image", status="queued")],
             "pending", "waiting for: ci, image"),
            ("some ended", [signal(), run(1, "ci"), run(3, "image", **running)], "pending", "waiting for: image"),
            ("all ended well", [signal(), *GREEN], "success", "3 blocking"),
            ("one failed", [signal(), *GREEN[:2], run(3, "image", conclusion="failure")], "failure", "image=failure"),
            ("one cancelled", [signal(), *GREEN[:2], run(3, "image", conclusion="cancelled")], "failure", "cancelled"),
            ("one failed, one still runs", [signal(), run(1, "ci", **running), run(3, "image", conclusion="failure")],
             "failure", "image=failure"),
            ("started again after a green", [signal(), *GREEN[:2], run(3, "image", status="queued", again=3000)],
             "pending", "waiting for: image"),
            ("an informational one failed", [signal(), *GREEN, run(4, "api-fuzz", conclusion="failure")],
             "success", "3 blocking"),
            ("no other workflow", [signal()], "pending", "no check"),
            ("only the old gate", [signal(), run(9, "merge-gate")], "pending", "no check"),
        ):
            with self.subTest(name):
                got = self.look(runs)
                self.assertEqual((got[0], got[2]), (state, 0))
                self.assertIn(words, got[1])

    def test_current_ready_signal_requires_accepted_image_evidence(self):
        r = signal(title=J.gate.image_scope.READY_PREFIX + "ready_for_review:2026-12-26T12:00:00Z")
        for result, expected in (("passing", "success"), ("pending", "pending"), ("failed", "failure")):
            self.assertEqual(J.look(READY_PR, [r, *GREEN], T0 + 3600,
                                    lambda pr: (result, "image evidence"))[0], expected)

    def test_a_draft_is_pending_even_when_all_is_green(self):
        self.assertEqual(self.look([signal(), *GREEN], [{"number": 7, "draft": True}])[0], "pending")
        # two pull requests of one commit, and an answer without the field
        self.assertEqual(self.look([signal(), *GREEN], READY_PR + [{"number": 8, "draft": True}])[0], "pending")
        self.assertEqual(self.look([signal(), *GREEN], [{"number": 7, "draft": None}])[0], "pending")

    def test_a_draft_just_marked_ready_does_not_turn_green_on_its_skipped_checks(self):
        skipped = [run(1, "ci"), run(3, "image", conclusion="skipped")]
        # GitHub already says "ready", but the ready event's runs are not in the list yet.
        self.assertEqual(self.look([signal(title="gate-signal: draft"), *skipped])[0], "pending")
        # Now they are, except image, which GitHub creates a moment later: the skipped one is too old to count.
        runs = [signal(title="gate-signal: draft"), *skipped, signal(200, at=3600), run(201, "ci", at=3600)]
        self.assertEqual(self.look(runs, now=3605)[::2], ("pending", 41))
        runs.append(run(202, "image", at=3601, status="queued"))
        self.assertEqual(self.look(runs, now=3700)[:2], ("pending", "waiting for: image"))

    def test_green_then_draft_then_ready_again_on_the_same_commit(self):
        runs = [signal(), *GREEN]
        self.assertEqual(self.look(runs)[0], "success")
        runs.append(signal(200, at=3600, title=J.BACK_TO_DRAFT))                              # converted_to_draft
        self.assertEqual(self.look(runs, [{"number": 7, "draft": True}], now=3601)[0], "pending")
        self.assertEqual(self.look(runs, now=7201)[0], "pending")       # ready, its own signal is not there yet
        runs.append(signal(300, at=7200))                                                     # ready_for_review
        self.assertEqual(self.look(runs, now=7201)[0], "pending")       # the green runs from before do not count
        runs += [run(301, "ci", at=7200, status="queued"), run(302, "image", at=7200)]
        self.assertEqual(self.look(runs, now=9000)[:2], ("pending", "waiting for: ci"))
        runs[-2] = run(301, "ci", at=7200)
        self.assertEqual(self.look(runs, now=9000)[:2], ("success", "2 blocking workflow(s) green"))

    def test_reopened_on_the_same_commit_goes_pending_before_the_fresh_decision(self):
        for since in (60, 3600):        # reopened soon after the green (its runs still count), and much later
            with self.subTest(since=since):
                runs = [signal(), *GREEN, signal(200, at=since)]
                self.assertEqual(self.look(runs, now=since + 1)[0], "pending")
                runs += [run(201, "ci", at=since, status="queued"), run(202, "hygiene", at=since),
                         run(203, "image", at=since)]
                self.assertEqual(self.look(runs, now=since + 600)[:2], ("pending", "waiting for: ci"))
                runs[-3] = run(201, "ci", at=since, conclusion="failure")
                self.assertEqual(self.look(runs, now=since + 600)[0], "failure")

    def test_a_late_first_look_never_turns_green_on_the_runs_of_an_earlier_event(self):
        # A minute after the event only its signal is in the list: the 45 seconds are over, and verdict() still counts
        # runs from up to five minutes before the signal (FRESH_WINDOW_S).
        skipped = [run(1, "ci"), run(2, "hygiene"), run(3, "image", conclusion="skipped")]
        for name, first, old in (("reopened", J.READY, GREEN), ("left draft", "gate-signal: draft", skipped)):
            for since in (0, 1, 5, 6, 60, 290, 300, 301):
                with self.subTest(name, since=since):
                    runs = [signal(title=first), *old, signal(200, at=since)]
                    self.assertEqual(self.look(runs, now=since + 60)[::2], ("pending", 0))
                    # one new run is not enough, all of them are, and no extra pending is needed then
                    runs.append(run(201, "ci", at=since))
                    if since <= 300:
                        self.assertEqual(self.look(runs, now=since + 60)[0], "pending")
                    runs += [run(202, "image", at=since), run(203, "hygiene", at=since)]
                    self.assertEqual(self.look(runs, now=since + 60)[0], "success")

    def test_which_runs_belong_to_the_newest_signal(self):
        # GitHub creates the runs of one event up to 3 seconds apart, in any order. A check from well before the signal
        # is not of its event, and verdict() alone would still count it.
        for before, want in ((3, "success"), (20, "pending"), (55, "pending")):
            with self.subTest(before=before):
                runs = [signal(), *GREEN[:2], run(3, "image", at=-before)]
                self.assertEqual(self.look(runs)[0], want)

    def test_going_back_to_draft_for_a_moment_does_not_block_for_ever(self):
        # It starts no other workflow, so it must not raise the number of runs that are waited for.
        runs = [signal(), *GREEN, signal(200, at=600, title=J.BACK_TO_DRAFT), signal(201, at=603),
                *(run(202 + i, n, at=603) for i, n in enumerate(("ci", "hygiene", "image")))]
        self.assertEqual(self.look(runs)[0], "success")

    def test_a_rerun_of_an_old_run_is_not_a_new_run(self):
        old = [run(1, "ci", again=70), run(2, "hygiene"), run(3, "image")]
        self.assertEqual(self.look([signal(), *old, signal(200, at=60)], now=300)[0], "pending")

    def test_a_commit_that_is_no_longer_a_head_gets_nothing(self):
        self.assertIsNone(self.look([signal(), *GREEN], pulls=[]))

    def test_a_commit_from_before_this_change_is_left_to_its_own_gate(self):
        self.assertIsNone(self.look([run(9, "merge-gate"), *GREEN]))

    def test_quiet_time(self):
        for name, runs, now, want in (
            ("just created", [signal(), *GREEN], 10, ("pending", 36)),
            ("one second short", [signal(), *GREEN], 44, ("pending", 2)),
            ("over", [signal(), *GREEN], 45, ("success", 0)),
            ("a new run", [signal(), *GREEN, run(5, "e2e", at=3590)], 3600, ("pending", 36)),
            ("a re-run keeps created_at", [signal(), *GREEN[:2], run(3, "image", again=3590)], 3600, ("pending", 36)),
            ("this clock is behind", [signal(), *GREEN], -30, ("pending", 46)),
        ):
            with self.subTest(name):
                self.assertEqual(self.look(runs, now=now)[::2], want)


class Judge(unittest.TestCase):
    """The whole job against a stand-in for GitHub, with a clock that only sleep() moves."""

    def judge(self, *answers, now=3600, heads=(SHA, SHA, SHA, SHA), variable="", **more):
        """answers: what each request for the runs gets (a list of runs, or an error). Returns exit code, statuses."""
        self.now, self.slept, self.written = T0 + now, [], []
        answers, heads = iter(answers), iter(heads)

        def api(path, body=None):
            if path.startswith("statuses/"):
                self.written.append((path.split("/")[1], body))
                return {}
            self.assertEqual(path, "pulls?state=open&head=onemindos%3Awo%2Fx&per_page=100")
            return [{"number": 7, "draft": False, "head": {"sha": next(heads)}}]

        def fetch(repo, sha, event, token):
            self.assertEqual((repo, sha, event), ("onemindos/ONEMINDOS", SHA, "pull_request"))
            got = next(answers)
            if isinstance(got, Exception):
                raise got
            return got

        def sleep(s):
            self.slept.append(s)
            self.now += s
        env = {"REPO": "onemindos/ONEMINDOS", "GH_TOKEN": "t", "RUN_URL": "https://x/run", "HEAD_SHA": SHA,
               "HEAD_REPO": "onemindos/ONEMINDOS", "HEAD_BRANCH": "wo/x", "STATUS_NAME": variable, **more}
        if variable is None:
            del env["STATUS_NAME"]
        with mock.patch.dict(os.environ, env), mock.patch.object(J, "api", api), \
                mock.patch.object(J.gate, "fetch_runs", fetch), mock.patch.object(J.gate, "check_image", return_value=("passing", "")), \
                mock.patch.object(J.time, "sleep", sleep), \
                mock.patch.object(J.time, "time", lambda: self.now), mock.patch("builtins.print"):
            code = J.main(["judge"])
        for sha, body in self.written:
            self.assertEqual((sha, body["context"], body["target_url"]), (SHA, variable or "merge-gate-trial", "https://x/run"))
        return code, [body["state"] for _, body in self.written]

    def test_the_status_is_a_trial_until_the_variable_says_otherwise(self):
        for variable in (None, "", "merge-gate-trial", "merge-gate"):       # missing, empty, trial, live
            with self.subTest(variable=variable), mock.patch.dict(os.environ):
                os.environ.pop("STATUS_NAME", None)
                self.assertEqual(self.judge([signal(), *GREEN], variable=variable), (0, ["success"]))
                self.assertEqual(self.written[0][1]["context"],
                                 "merge-gate" if variable == "merge-gate" else "merge-gate-trial")

    def test_any_other_name_writes_nothing(self):
        for variable in ("unit", "Merge-Gate", "merge-gate ", "true"):
            with self.subTest(variable), self.assertRaisesRegex(SystemExit, "Nothing is written"):
                self.judge([signal(), *GREEN], variable=variable)
            self.assertEqual(self.written, [])

    def test_a_merge_queue_commit_gets_nothing(self):
        self.assertEqual(self.judge(variable="merge-gate", HEAD_BRANCH="gh-readonly-queue/main/pr-7-" + "b" * 40), (0, []))

    def test_one_look_one_status(self):
        self.assertEqual(self.judge([signal(), *GREEN]), (0, ["success"]))
        self.assertEqual(self.slept, [])

    def test_the_last_event_inside_the_quiet_time_waits_out_the_rest_and_looks_once_more(self):
        # The last check ends 10 s after the runs were created: no later event would come to turn it green.
        self.assertEqual(self.judge([signal(), *GREEN], [signal(), *GREEN], now=10), (0, ["pending", "success"]))
        self.assertEqual(self.slept, [36])

    def test_the_second_look_reads_everything_afresh(self):
        late = [signal(), *GREEN, run(5, "e2e", at=20, status="queued")]
        self.assertEqual(self.judge([signal(), *GREEN], late, now=10), (0, ["pending", "pending"]))
        red = [signal(), *GREEN[:2], run(3, "image", conclusion="failure")]
        self.assertEqual(self.judge([signal(), *GREEN], red, now=10), (0, ["pending", "failure"]))
        # a push during the wait: the commit is not the head any more, so its pending stays
        self.assertEqual(self.judge([signal(), *GREEN], [signal(), *GREEN], now=10, heads=(SHA, "b" * 40)),
                         (0, ["pending"]))

    def test_there_is_no_third_look(self):
        again = [signal(), *GREEN, run(5, "e2e", at=30)]
        self.assertEqual(self.judge([signal(), *GREEN], again, now=10), (0, ["pending", "pending"]))
        self.assertEqual(len(self.slept), 1)

    def test_a_stale_commit_writes_nothing(self):
        self.assertEqual(self.judge([signal(), *GREEN], heads=("b" * 40,)), (0, []))

    def test_no_answer_from_github_is_pending_never_success(self):
        down = OSError("503")
        self.assertEqual(self.judge(down, down, down), (1, ["pending"]))
        self.assertEqual(self.judge(down, [signal(), *GREEN]), (0, ["success"]))      # a hiccup is tried again
        self.assertEqual(self.judge(KeyError("workflow_runs"), ValueError("html"), down), (1, ["pending"]))

    def test_a_status_that_cannot_be_written_makes_the_job_red(self):
        def api(path, body=None):
            if body:
                raise OSError("403")
            return [{"number": 7, "draft": False, "head": {"sha": SHA}}]
        env = {"REPO": "o/r", "GH_TOKEN": "t", "RUN_URL": "u"}
        with mock.patch.dict(os.environ, env), mock.patch.object(J, "api", api), mock.patch.object(J, "PAUSE_S", 0), \
                mock.patch.object(J.gate, "fetch_runs", lambda *a: [signal(), *GREEN]), mock.patch("builtins.print"), \
                self.assertRaises(OSError):
            J.judge(SHA, "o/r", "b")

    def test_a_long_description_fits_github(self):
        many = [run(i, f"a-workflow-with-a-long-name-{i}", status="queued") for i in range(9)]
        self.judge([signal(), *many])
        self.assertEqual(len(self.written[0][1]["description"]), 140)

    def test_only_a_full_commit_id_is_judged(self):
        with mock.patch.dict(os.environ, {"HEAD_SHA": "main"}), mock.patch("sys.stderr"):
            self.assertEqual(J.main(["judge"]), 2)


class Find(unittest.TestCase):
    def find(self, number, pull=None):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "out"
            out.touch()
            env = {"PR": number, "GITHUB_OUTPUT": str(out)}
            with mock.patch.dict(os.environ, env), mock.patch.object(J, "api", lambda path: pull), \
                    mock.patch("builtins.print"):
                return J.main(["find"]), out.read_text()

    def test_find(self):
        head = {"sha": SHA, "ref": "wo/x", "repo": {"full_name": "someone/ONEMINDOS"}}
        self.assertEqual(self.find("7", {"state": "open", "head": head}),
                         (0, f"sha={SHA}\nrepo=someone/ONEMINDOS\nbranch=wo/x\n"))
        for number, pull in (("7", {"state": "closed", "head": head}), ("7", {"state": "open", "head": {**head, "repo": None}}),
                             ("7; ls", None), ("0", None), ("", None)):
            with self.subTest(number=number):
                self.assertEqual(self.find(number, pull), (1, ""))


def load(name):
    d = yaml.safe_load((WF / name).read_text())
    return d, d.get("on", d.get(True))       # PyYAML reads the bare key `on` as True


def triggers(on):
    return {on} if isinstance(on, str) else set(on or ())


class Workflows(unittest.TestCase):
    def setUp(self):
        self.judge, self.on = load("gate-judge.yml")
        self.jobs = self.judge["jobs"]

    def test_no_pull_request_workflow_is_forgotten(self):
        names = [d["name"] for p in WF.glob("*.y*ml") for d, on in [load(p.name)]
                 if triggers(on) & {"pull_request", "pull_request_target"} and p.name != "gate.yml"]
        self.assertCountEqual(self.on["workflow_run"]["workflows"], names)
        self.assertCountEqual(self.on["workflow_run"]["types"], ["requested", "in_progress", "completed"])

    def test_every_pull_request_workflow_starts_on_every_event_that_signals(self):
        # left_over() waits for a new run of each. converted_to_draft is the exception it knows.
        for p in WF.glob("*.y*ml"):
            on = load(p.name)[1]
            if "pull_request" in triggers(on):
                self.assertLessEqual({"opened", "synchronize", "reopened", "ready_for_review"},
                                     set(on["pull_request"]["types"]), p.name)

    def test_an_event_that_the_signal_does_not_hear_still_gets_a_look(self):
        # A run that starts on such an event could turn red under a green. Only ui-quality has any, for labels; its
        # run-name tells the judge. A new one needs its own line in the `if` of gate-judge.yml.
        heard = set(load("gate-signal.yml")[1]["pull_request"]["types"])
        extra = {p.name: set(on["pull_request"]["types"]) - heard for p in WF.glob("*.y*ml")
                 for on in [load(p.name)[1]] if "pull_request" in triggers(on)}
        self.assertEqual({name: types for name, types in extra.items() if types}, {
            "ui-quality.yml": {"labeled", "unlabeled"}, "image.yml": {"labeled"}, "gate.yml": {"labeled"},
        })
        self.assertTrue(load("ui-quality.yml")[0]["run-name"].startswith(
            "${{ (github.event.action == 'labeled' || github.event.action == 'unlabeled') && format('" + LABEL_RUN + " ("))
        self.assertIn(f"startsWith(github.event.workflow_run.display_title, '{LABEL_RUN}')", self.jobs["judge"]["if"])

    def test_no_job_but_the_waiting_gate_is_called_merge_gate(self):
        for p in WF.glob("*.y*ml"):
            if p.name == "gate.yml":
                continue
            for job, body in load(p.name)[0]["jobs"].items():
                for name in (job, str(body.get("name", ""))):
                    self.assertNotIn("merge-gate", name.lower(), p.name)

    def test_only_the_judge_job_can_write_a_status(self):
        found = []
        for p in WF.glob("*.y*ml"):
            d, _ = load(p.name)
            for where, perms in [("", d.get("permissions"))] + [(j, b.get("permissions")) for j, b in d["jobs"].items()]:
                if perms == "write-all" or (isinstance(perms, dict) and perms.get("statuses") == "write"):
                    found.append((p.name, where))
        self.assertEqual(found, [("gate-judge.yml", "judge")])

    def test_rights(self):
        self.assertEqual(self.judge["permissions"], {})
        self.assertEqual(self.jobs["judge"]["permissions"],
                         {"contents": "read", "actions": "read", "pull-requests": "read", "statuses": "write"})
        self.assertEqual(self.jobs["find"]["permissions"], {"contents": "read", "pull-requests": "read"})
        self.assertEqual(set(self.jobs), {"find", "judge"})
        text = (WF / "gate-judge.yml").read_text()
        self.assertNotRegex(text, r"secrets\s*[.\[]|environment:|download-artifact|actions/cache")

    def test_only_mains_code_runs_and_nothing_of_the_pull_request_reaches_a_shell(self):
        for name, job in self.jobs.items():
            with self.subTest(name):
                self.assertEqual(job["runs-on"], "ubuntu-24.04-arm")     # GitHub's machine, never one of ours
                checkout, script = job["steps"]
                self.assertTrue(checkout["uses"].startswith("actions/checkout@"))
                self.assertEqual((checkout["with"]["ref"], checkout["with"]["persist-credentials"]), ("main", False))
                self.assertEqual(script["run"], f"python3 -I scripts/gate-judge.py {name}")      # no ${{ }} in a shell

    def test_one_look_at_a_time_and_find_only_by_hand_on_main(self):
        # which events get a look, and the group of each: the class Events
        self.assertEqual(set(self.jobs["judge"]["concurrency"]), {"group", "cancel-in-progress"})
        self.assertIs(self.jobs["judge"]["concurrency"]["cancel-in-progress"], False)
        self.assertNotIn("concurrency", self.judge)     # there an event without a look would replace one that waits
        self.assertEqual(self.jobs["find"]["if"],
                         "github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main'")

    def test_the_status_name_comes_from_the_repository_variable(self):
        self.assertEqual(self.jobs["judge"]["steps"][1]["env"]["STATUS_NAME"], "${{ vars.MERGE_GATE_STATUS }}")

    def test_signal(self):
        d, on = load("gate-signal.yml")
        self.assertEqual(on, {"pull_request": {"types": ["opened", "synchronize", "reopened", "ready_for_review",
                                                          "converted_to_draft"]}})
        self.assertEqual(d["permissions"], {})
        self.assertEqual(J.SIGNAL, ".github/workflows/gate-signal.yml")      # the file loaded above
        self.assertEqual(d["name"], "gate-signal")
        self.assertIn("format('ready | {0}:{1}', github.event.action, github.event.pull_request.updated_at)",
                      d["run-name"])
        self.assertEqual(J.BACK_TO_DRAFT, "gate-signal: back to draft")
        self.assertEqual(list(d["jobs"]), ["signal"])
        self.assertNotIn("uses", json.dumps(d["jobs"]))
        self.assertNotIn("permissions", d["jobs"]["signal"])


LABEL_RUN = "ui-quality: label re-check"
RUN_ID = 4242       # of the gate-judge run itself


def label_run(rid, **kw):
    title = LABEL_RUN + " (unlabeled visual:accepted)"
    return {**run(rid, "ui-quality", **kw), "name": title, "display_title": title}


def github_value(text, ctx):
    """What GitHub makes of a value with ${{ }} in it; only the few things gate-judge.yml uses."""
    def lookup(name):
        value = ctx
        for part in name.split("."):
            value = value.get(part) if isinstance(value, dict) else None
        return value
    words = {"&&": " and ", "||": " or ", "!": " not ", "true": "True", "false": "False",
             "cancelled": "cancelled", "startsWith": "startsWith"}

    def one(match):
        body, out, at = match[1], [], 0
        for tok in re.finditer(r"\s+|'[^']*'|&&|\|\||==|!=|!|>|[(),]|[0-9]+|[A-Za-z_][\w.-]*", body):
            if tok.start() != at:
                break
            at, s = tok.end(), tok[0]
            out.append(words.get(s) or (f"lookup({s!r})" if s[0].isalpha() else s))
        if at != len(body):
            raise ValueError(f"cannot read {body[at:]!r}")
        value = eval("".join(out).strip(), {"__builtins__": {}}, {     # noqa: S307 (only the tokens above)
            "lookup": lookup, "cancelled": lambda: False,
            "startsWith": lambda a, b: str(a or "").lower().startswith(b.lower())})
        return "" if value is None else str(value).lower() if isinstance(value, bool) else str(value)
    return re.sub(r"\$\{\{(.*?)\}\}", one, text, flags=re.S)


class Events(unittest.TestCase):
    """Which events get a look, and what the status says after each one."""

    def setUp(self):
        self.job = load("gate-judge.yml")[0]["jobs"]["judge"]

    def looks(self, action, r, event="pull_request", attempt=1):
        """Does this event get a look? Checked with it: only a look is in the group of its commit."""
        ctx = {"github": {"run_id": RUN_ID, "event": {"action": action, "workflow_run": {
            **r, "event": event, "run_attempt": attempt, "head_sha": SHA}}}, "needs": {"find": {"result": "skipped"}}}
        look = github_value(self.job["if"], ctx)
        self.assertIn(look, ("true", "false"))
        self.assertEqual(github_value(self.job["concurrency"]["group"], ctx),
                         f"gate-judge-pull_request-{SHA if look == 'true' else RUN_ID}")
        return look == "true"

    def test_table(self):
        queued, runs = {"status": "queued"}, {"status": "in_progress"}
        draft, back = "gate-signal: draft", J.BACK_TO_DRAFT
        for name, action, r, attempt, want in (
            ("a check is created", "requested", run(1, "ci", **queued), 1, False),
            ("a check starts for the first time", "in_progress", run(1, "ci", **runs), 1, False),
            ("a check ends well", "completed", run(1, "ci"), 1, True),
            ("a check fails", "completed", run(1, "ci", conclusion="failure"), 1, True),
            ("a check is cancelled", "completed", run(1, "ci", conclusion="cancelled"), 1, True),
            ("a check runs out of time", "completed", run(1, "ci", conclusion="timed_out"), 1, True),
            ("a check waits for an approval", "completed", run(1, "ci", conclusion="action_required"), 1, True),
            ("a check is skipped", "completed", run(1, "ci", conclusion="skipped"), 1, False),
            ("a check was started again and runs", "in_progress", run(1, "ci", **runs), 2, True),
            ("the same, the tenth time", "in_progress", run(1, "ci", **runs), 10, True),
            ("a check that was started again ends", "completed", run(1, "ci"), 2, True),
            ("the signal, ready", "requested", signal(**queued), 1, True),
            ("the signal runs", "in_progress", signal(**runs), 1, True),
            ("the signal ends", "completed", signal(), 1, True),
            ("the signal, a draft", "requested", signal(title=draft, **queued), 1, True),
            ("the signal of a draft is skipped", "completed", signal(title=draft, conclusion="skipped"), 1, True),
            ("the signal, back to draft", "requested", signal(title=back, **queued), 1, True),
            ("a label starts its check", "requested", label_run(5, **queued), 1, True),
            ("the label's check runs", "in_progress", label_run(5, **runs), 1, True),
            ("the label's check ends", "completed", label_run(5, conclusion="failure"), 1, True),
            ("the label's check is skipped", "completed", label_run(5, conclusion="skipped"), 1, True),
            ("the full ui-quality run", "requested", run(6, "ui-quality", **queued), 1, False),
        ):
            with self.subTest(name):
                self.assertIs(self.looks(action, r, attempt=attempt), want)
                for event in ("push", "merge_group", "schedule", "workflow_dispatch"):       # not a pull request's
                    self.assertIs(self.looks(action, r, event, attempt), False)

    def test_by_hand(self):
        ctx = {"github": {"run_id": RUN_ID, "event": {"inputs": {"pr": "7"}}}}
        for result, look, group in (("success", "true", SHA), ("failure", "false", RUN_ID), ("skipped", "false", RUN_ID)):
            with self.subTest(result):
                ctx["needs"] = {"find": {"result": result, "outputs": {"sha": SHA} if result == "success" else {}}}
                self.assertEqual(github_value(self.job["if"], ctx), look)
                self.assertEqual(github_value(self.job["concurrency"]["group"], ctx), f"gate-judge-pull_request-{group}")

    def story(self, runs, *steps, pulls=READY_PR, status=None):
        """steps: (action, the run as it is now, attempt, the status after it). Only an event with a look changes it."""
        runs = {r["id"]: r for r in runs}
        for n, (action, r, attempt, want) in enumerate(steps):
            runs[r["id"]] = r
            if self.looks(action, r, attempt=attempt):
                with mock.patch("builtins.print"):
                    status = J.look(pulls, list(runs.values()), T0 + 9000, passing_image)[0]
            self.assertEqual(status, want, f"step {n}: {action} {r['name']}")
        return status

    def test_a_label_takes_a_green_back_at_once(self):
        # visual:accepted is removed: the old gate stayed green here even after the re-check had failed.
        self.story([signal(), *GREEN, run(4, "ui-quality")],
                   ("requested", label_run(5, status="queued", at=5000), 1, "pending"),
                   ("in_progress", label_run(5, status="in_progress", at=5000), 1, "pending"),
                   ("completed", label_run(5, conclusion="failure", at=5000), 1, "failure"), status="success")

    def test_a_label_can_turn_a_red_green(self):
        self.story([signal(), *GREEN, run(4, "ui-quality", conclusion="failure")],
                   ("requested", label_run(5, status="queued", at=5000), 1, "pending"),
                   ("completed", label_run(5, at=5000), 1, "success"), status="failure")

    def test_started_again_after_a_green(self):
        for end, want in (("success", "success"), ("failure", "failure"), ("cancelled", "failure")):
            with self.subTest(end):
                self.story([signal(), *GREEN],
                           ("in_progress", run(3, "image", status="in_progress", again=5000), 2, "pending"),
                           ("completed", run(3, "image", conclusion=end, again=5000), 2, want), status="success")

    def test_a_cancelled_run_is_red_until_its_new_run_ends(self):
        waiting = [signal(), *GREEN[:2], run(3, "image", status="in_progress")]
        self.story(waiting, ("completed", run(3, "image", conclusion="cancelled"), 1, "failure"),
                   ("in_progress", run(3, "image", status="in_progress", again=5000), 2, "pending"),
                   ("completed", run(3, "image", again=5000), 2, "success"), status="pending")

    def test_a_skipped_run_that_ends_last_leaves_pending_never_green(self):
        waiting = [signal(), run(1, "ci", status="in_progress"), run(3, "image", status="queued")]
        self.story(waiting, ("completed", run(1, "ci"), 1, "pending"),
                   ("completed", run(3, "image", conclusion="skipped"), 1, "pending"), status="pending")
        # a look by hand, or any later one, finds it green
        done = [signal(), run(1, "ci"), run(3, "image", conclusion="skipped")]
        with mock.patch("builtins.print"):
            self.assertEqual(J.look(READY_PR, done, T0 + 9000, passing_image)[0], "success")

    def test_back_to_draft_takes_a_green_back(self):
        self.story([signal(), *GREEN], ("requested", signal(200, at=5000, title=J.BACK_TO_DRAFT, status="queued"), 1, "pending"),
                   ("completed", signal(200, at=5000, title=J.BACK_TO_DRAFT, conclusion="skipped"), 1, "pending"),
                   pulls=[{"number": 7, "draft": True}], status="success")

    def test_a_check_that_github_creates_late_is_seen_at_its_end(self):
        # Not seen in 155 events: runs of one event came up to 3 s apart. The old gate never looked again at all.
        self.story([signal(), *GREEN], ("requested", run(5, "e2e", status="queued", at=5000), 1, "success"),
                   ("completed", run(5, "e2e", conclusion="failure", at=5000), 1, "failure"), status="success")

    def test_in_every_order_of_ending_green_comes_last_or_not_at_all(self):
        ends = {1: ("ci", "success"), 2: ("hygiene", "success"), 3: ("image", "skipped"), 4: ("e2e", "neutral")}
        for order in itertools.permutations(ends):
            with self.subTest(order=order):
                steps = [("requested", signal(status="queued"), 1, "pending"), ("completed", signal(), 1, "pending")]
                for n, i in enumerate(order, 1):
                    green = n == len(order) and ends[i][1] != "skipped"
                    steps.append(("completed", run(i, ends[i][0], conclusion=ends[i][1]), 1, "success" if green else "pending"))
                self.story([run(i, name, status="in_progress") for i, (name, _) in ends.items()], *steps)


if __name__ == "__main__":
    unittest.main()
