# SPDX-License-Identifier: Apache-2.0
"""Runner selection on the jobs that previously moved off hosted CI, including matrix fallbacks."""
import json
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows"
TOOLS = ROOT / "scripts" / "ci-self-hosted-tools.sh"

GUARD = ("(vars.R530_RUNNER == 'on' && (contains(fromJSON('[\"push\",\"schedule\",\"workflow_dispatch\",\"merge_group\"]'), "
         "github.event_name) || (github.event_name == 'pull_request' && "
         "github.event.pull_request.head.repo.full_name == github.repository))) && fromJSON('[\"self-hosted\",\"onemind-r530\"]')")
# The x86 leg of a matrix job: the same guard with the matrix condition inside the parenthesis.
GUARD_MATRIX = GUARD.replace("(vars.R530_RUNNER", "(matrix.os == 'ubuntu-24.04' && vars.R530_RUNNER", 1)
# ui-quality browsers: only Chromium moves; WebKit (2 of 2) and Firefox (2 of 3) failed droplet timing tests.
GUARD_BROWSER = GUARD.replace("(vars.R530_RUNNER", "(matrix.browser == 'chromium' && vars.R530_RUNNER", 1)
MOVED = {
    "ci.yml": {"docs-classify", "lint", "unit", "changes", "dco"},
    "ci-core.yml": {"plan"},
    "ci-sdk.yml": {"stale", "test"},
    "ui-quality.yml": {"build", "browsers", "visual"},
    "e2e.yml": {"e2e-unit"},
    "hygiene.yml": {"docs-classify", "hygiene"},
    "image.yml": {"scope", "smoke"},
    "ci-mobile.yml": {"test"},
    "ci-desktop.yml": {"build"},
}
# These jobs keep their platform-specific hosted runners. The merge gate's polling consumes no R530 slot.
STAY_HOSTED = {("ci-mobile.yml", "android"), ("ci-mobile.yml", "ios"), ("gate.yml", "merge-gate")}
HOSTED = "ubuntu-24.04"
R530 = ["self-hosted", "onemind-r530"]
TRAIN_SHA = "a" * 40
EVERY_VAR_ON = {
    "R530_RUNNER": "on", "R530_TRAIN_SHAS": json.dumps([TRAIN_SHA]),
    "KVM_RUNNER": "on", "MQ_RUNNER": "on", "LOCAL_RUNNER": "on", "LOCAL_GATE": "on", "DO_RUNNER": "on",
}


def job(wf, name):
    return yaml.safe_load((WF / wf).read_text())["jobs"][name]


def evaluate(expr, event, fork=False, variables=None, matrix=None, ref=None, sha=TRAIN_SHA, workflow="x", inputs=None,
             docs_only=""):
    """Evaluate a GitHub Actions runs-on expression of the kind these workflows use (&&, ||, !, ==, !=, contains,
    fromJSON; JavaScript-style operand results, which Python's and/or share)."""
    m = re.fullmatch(r"\$\{\{(.*)\}\}", expr.strip(), re.S)
    if not m:
        return expr
    ctx = {
        "needs.docs-classify.outputs.docs_only": docs_only,
        "github.event_name": event,
        "github.repository": "onemindos/ONEMINDOS",
        "github.event.pull_request.head.repo.full_name": ("someone/ONEMINDOS" if fork else "onemindos/ONEMINDOS")
        if event.startswith("pull_request") else None,
        "github.workflow": workflow,
        "github.ref": ref or ("refs/pull/1/merge" if event.startswith("pull_request") else "refs/heads/main"),
        "github.sha": sha,
    }
    for k, v in (variables or {}).items():
        ctx[f"vars.{k}"] = v
    for k, v in (matrix or {}).items():
        ctx[f"matrix.{k}"] = v
    for k, v in (inputs or {}).items():
        ctx[f"inputs.{k}"] = v
    src, out, i = m.group(1), [], 0
    tok = re.compile(r"\s+|'(?:[^']|'')*'|&&|\|\||==|!=|!|\(|\)|,|[0-9]+|[A-Za-z_][\w.-]*")
    while i < len(src):
        t = tok.match(src, i)
        if not t:
            raise ValueError(f"cannot read {src[i:]!r}")
        s, i = t.group(0), t.end()
        if s.isspace():
            continue
        if s.startswith("'"):
            out.append(repr(s[1:-1].replace("''", "'")))
        elif s.isdecimal():
            out.append(s)
        elif s in ("&&", "||"):
            out.append({"&&": " and ", "||": " or "}[s])
        elif s == "!":
            out.append(" not ")
        elif s in ("==", "!=", "(", ")", ","):
            out.append(s)
        elif s in ("fromJSON", "contains"):
            out.append(f"_{s}")
        else:
            out.append(repr(ctx.get(s, "")))
    env = {"_fromJSON": json.loads, "_contains": lambda seq, item: item in seq}
    return eval("".join(out), {"__builtins__": {}}, env)  # noqa: S307 - our own workflow text, tokens checked above


class MovedJobs(unittest.TestCase):
    def test_every_moved_job_uses_the_guarded_expression_once(self):
        for wf, names in MOVED.items():
            for name in names:
                ro, where = job(wf, name)["runs-on"], f"{wf}:{name}"
                guard = GUARD_MATRIX if "matrix.os" in ro else GUARD_BROWSER if "matrix.browser" in ro else GUARD
                self.assertEqual(ro.count(guard), 1, where)
                self.assertEqual(ro.count("onemind-r530"), 1, where)
                self.assertTrue(ro.endswith(("|| 'ubuntu-24.04' }}", "|| matrix.os }}")), where)

    def test_a_fork_pr_always_runs_on_github_hosted(self):
        for wf, names in MOVED.items():
            for name in names:
                j = job(wf, name)
                for matrix in self.matrices(j):
                    got = evaluate(j["runs-on"], "pull_request", fork=True, variables=EVERY_VAR_ON, matrix=matrix)
                    self.assertEqual(got, matrix.get("os", HOSTED), f"{wf}:{name} {matrix}")

    def test_untrusted_events_never_reach_the_r530(self):
        for wf, names in MOVED.items():
            for name in names:
                j = job(wf, name)
                for event in ("pull_request_target", "workflow_run", "issue_comment"):
                    got = evaluate(j["runs-on"], event, variables=EVERY_VAR_ON, matrix={"os": HOSTED, "browser": "chromium"})
                    self.assertEqual(got, HOSTED, f"{wf}:{name} {event}")

    def test_eligible_events_use_the_r530_without_a_sha_allow_list(self):
        cases = {
            "pull_request": "refs/pull/1/merge",
            "push": "refs/heads/train/ci",
            "workflow_dispatch": "refs/heads/train/ci",
            "schedule": "refs/heads/main",
            "merge_group": "refs/heads/gh-readonly-queue/main/train",
        }
        variables = {"R530_RUNNER": "on"}
        matrix = {"os": HOSTED, "runner": HOSTED, "browser": "chromium"}
        inputs = {"runner": HOSTED}
        for path in sorted(WF.glob("*.yml")):
            for name, job_spec in yaml.safe_load(path.read_text())["jobs"].items():
                route = job_spec.get("runs-on")
                if not isinstance(route, str) or '"self-hosted","onemind-r530"' not in route:
                    continue
                for event, ref in cases.items():
                    with self.subTest(workflow=path.name, job=name, event=event):
                        self.assertEqual(evaluate(route, event, ref=ref, variables=variables,
                                                  matrix=matrix, inputs=inputs), R530)
                self.assertEqual(evaluate(route, "pull_request", fork=True, variables=EVERY_VAR_ON,
                                          matrix=matrix, inputs=inputs), HOSTED, f"{path.name}:{name}")

    def test_switch_off_keeps_the_hosted_routing(self):
        for wf, names in MOVED.items():
            for name in names:
                j = job(wf, name)
                for event in ("pull_request", "push"):
                    got = evaluate(j["runs-on"], event, variables={}, matrix={"os": HOSTED, "browser": "chromium"})
                    self.assertEqual(got, HOSTED, f"{wf}:{name} {event}")

    def test_desktop_moves_only_its_linux_leg(self):
        j = job("ci-desktop.yml", "build")
        for leg in j["strategy"]["matrix"]["include"]:
            got = evaluate(j["runs-on"], "pull_request", variables=EVERY_VAR_ON, matrix={"os": leg["os"]})
            self.assertEqual(got, R530 if leg["os"] == HOSTED else leg["os"], leg["os"])

    def test_no_moved_workflow_has_an_untrusted_trigger(self):
        for wf in MOVED:
            on = yaml.safe_load((WF / wf).read_text())
            on = on.get(True, on.get("on"))
            events = {on} if isinstance(on, str) else set(on)
            self.assertFalse(events & {"pull_request_target", "workflow_run", "issue_comment"}, wf)

    def test_only_chromium_moves(self):
        j = job("ui-quality.yml", "browsers")
        for browser in j["strategy"]["matrix"]["browser"]:
            got = evaluate(j["runs-on"], "pull_request", variables=EVERY_VAR_ON, matrix={"browser": browser})
            self.assertEqual(got, R530 if browser == "chromium" else HOSTED, browser)

    def test_android_gets_swap_and_switches_it_off(self):
        text = TOOLS.read_text()
        self.assertIn('sudo swapon "$root/swapfile"', text)
        self.assertIn("org.gradle.workers.max=2", text)
        steps = job("ci-mobile.yml", "android")["steps"]
        off = [s for s in steps if "swapoff" in s.get("run", "")]
        self.assertEqual(len(off), 1)
        self.assertTrue(off[0]["if"].startswith("always() && runner.environment == 'self-hosted'"))

    def test_the_jobs_that_must_stay_hosted_do(self):
        for wf, name in STAY_HOSTED:
            self.assertNotIn("onemind-r530", str(job(wf, name)["runs-on"]), f"{wf}:{name}")

    def test_merge_gate_stays_hosted_whatever_the_switch_says(self):
        ro = job("gate.yml", "merge-gate")["runs-on"]
        self.assertEqual(ro, HOSTED)
        for event in ("pull_request", "push", "merge_group", "workflow_dispatch", "schedule"):
            self.assertEqual(evaluate(ro, event, variables=EVERY_VAR_ON), HOSTED, event)
        self.assertEqual(evaluate(ro, "pull_request", fork=True, variables=EVERY_VAR_ON), HOSTED)

    def test_the_evaluator_reads_the_reviewed_pattern(self):
        image = yaml.safe_load((WF / "image.yml").read_text())["jobs"]["smoke"]["runs-on"]
        self.assertEqual(evaluate(image, "pull_request", variables=EVERY_VAR_ON), R530)
        self.assertEqual(evaluate(image, "pull_request", fork=True, variables=EVERY_VAR_ON), HOSTED)
        self.assertEqual(evaluate(image, "merge_group", variables={"R530_RUNNER": "off"}), HOSTED)
        self.assertEqual(evaluate(image, "pull_request", variables={"R530_RUNNER": "on"}), R530)
        self.assertEqual(evaluate(image, "pull_request", variables=EVERY_VAR_ON, sha="b" * 40), R530)
        self.assertEqual(evaluate(image, "workflow_dispatch", variables=EVERY_VAR_ON, ref="refs/heads/train/ci"), R530)

    @staticmethod
    def matrices(j):
        inc = (j.get("strategy") or {}).get("matrix", {})
        inc = inc.get("include") if isinstance(inc, dict) else None
        return [{"os": leg["os"]} for leg in inc] if inc and all("os" in leg for leg in inc) else [{}]


class SelfHostedSetup(unittest.TestCase):
    def test_android_and_desktop_get_the_sdks_on_self_hosted_runners(self):
        for wf, name, tools in (("ci-mobile.yml", "android", "jdk17 android"), ("ci-desktop.yml", "build", "rust")):
            steps = job(wf, name)["steps"]
            hits = [s for s in steps if "ci-self-hosted-tools.sh" in s.get("run", "")]
            self.assertEqual(len(hits), 1, f"{wf}:{name}")
            self.assertEqual(hits[0].get("if"), "runner.environment == 'self-hosted'", f"{wf}:{name}")
            self.assertTrue(hits[0]["run"].endswith(tools), f"{wf}:{name}")
            # before the first step that needs the SDK
            first_use = next(i for i, s in enumerate(steps) if re.search(r"ANDROID_HOME|rustup show", s.get("run", "")))
            self.assertLess(steps.index(hits[0]), first_use, f"{wf}:{name}")

    def test_every_download_is_pinned_and_lands_in_runner_temp(self):
        text = TOOLS.read_text()
        fetches = re.findall(r'fetch "(https://[^"]+)" \\\n\s+([0-9a-f]{64}) ', text)
        self.assertEqual(len(fetches), 3, fetches)
        self.assertNotRegex(text, r"latest/download|curl [^\n]*\| *(ba)?sh")
        self.assertIn('root="$RUNNER_TEMP/sdk"', text)
        for var in ("JAVA_HOME", "ANDROID_HOME", "GRADLE_USER_HOME", "ANDROID_USER_HOME", "RUSTUP_HOME", "CARGO_HOME"):
            self.assertRegex(text, rf'echo "{var}=\$root/', var)
        self.assertNotRegex(text, r"\$HOME|~/")

    def test_it_does_nothing_on_github_hosted(self):
        import subprocess
        out = subprocess.run(["bash", str(TOOLS), "jdk17"], env={"PATH": "/usr/bin:/bin", "RUNNER_ENVIRONMENT": "github-hosted"},
                             capture_output=True, text=True, check=True).stdout
        self.assertIn("GitHub-hosted runner", out)


if __name__ == "__main__":
    unittest.main()
