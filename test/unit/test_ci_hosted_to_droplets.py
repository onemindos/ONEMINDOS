# SPDX-License-Identifier: Apache-2.0
"""CI speed-up 2 (founder go 2026-12-03, changes/ci-hosted-to-droplets.md): the heavy, frequent GitHub-hosted jobs run
on our self-hosted droplets (label onemind-kvm, switch KVM_RUNNER) so the free plan's ~20 concurrent hosted jobs stop
being the bottleneck, and a pull request from a fork still runs only on GitHub-hosted runners.

Every moved job must (1) carry image.yml's guarded KVM expression exactly once, and (2) when the expression is really
evaluated, send a fork PR (or any event off the allow-list) to GitHub-hosted whatever the repository variables say, send
a same-repository PR to the droplets when KVM_RUNNER is on, and fall back to the old routing when it is off. The SDKs
the hosted image has preinstalled (JDK 17, the Android SDK, rustup) come from a pinned script into RUNNER_TEMP.
"""
import json
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows"
TOOLS = ROOT / "scripts" / "ci-self-hosted-tools.sh"

GUARD = ("(vars.KVM_RUNNER == 'on' && (contains(fromJSON('[\"push\",\"schedule\",\"workflow_dispatch\",\"merge_group\"]'), "
         "github.event_name) || (github.event_name == 'pull_request' && "
         "github.event.pull_request.head.repo.full_name == github.repository))) && fromJSON('[\"self-hosted\",\"onemind-kvm\"]')")
# The x86 leg of a matrix job: the same guard with the matrix condition inside the parenthesis.
GUARD_MATRIX = GUARD.replace("(vars.KVM_RUNNER", "(matrix.os == 'ubuntu-24.04' && vars.KVM_RUNNER", 1)
# ui-quality browsers: only Chromium moves; WebKit (2 of 2) and Firefox (2 of 3) failed droplet timing tests.
GUARD_BROWSER = GUARD.replace("(vars.KVM_RUNNER", "(matrix.browser == 'chromium' && vars.KVM_RUNNER", 1)
MOVED = {
    "ci.yml": {"lint", "unit", "changes", "dco"},
    "ci-core.yml": {"plan"},
    "ci-sdk.yml": {"stale", "test"},
    "ui-quality.yml": {"build", "browsers", "visual"},
    "e2e.yml": {"e2e-unit"},
    "hygiene.yml": {"hygiene"},
    "ci-mobile.yml": {"test"},
    "ci-desktop.yml": {"build"},
}
# Stay GitHub-hosted on purpose: macOS/Windows runners; golden-path boots an 8 GiB QEMU guest (droplets have 8 GB).
# The SQLite core shards stay on their old routing: about 3x slower on a droplet, past their 30-minute hang net.
# merge-gate only polls the API and sleeps, for up to 330 min per waiting PR: on a droplet it would hold a pool slot
# doing no work and starve the real jobs, so it keeps main's routing (gate pool when LOCAL_GATE is on, else hosted).
# The dashboard vitest suite stays on its old routing: its timing tests failed on droplets twice (train/ci run 47347202486).
# The Android Gradle build stays hosted: it ran past its 1 h limit on two droplets (ci-mobile runs 47358762766, 47367413009).
STAY_HOSTED = {("ci-mobile.yml", "android"), ("ci-dashboard.yml", "dashboard"), ("ci-mobile.yml", "ios"), ("e2e.yml", "golden-path"), ("ci-core.yml", "test"), ("gate.yml", "merge-gate")}
GATE_RUNS_ON = ("${{ (vars.LOCAL_GATE == 'on' && (github.event_name != 'pull_request' || "
                "github.event.pull_request.head.repo.full_name == github.repository)) && "
                "fromJSON('[\"self-hosted\",\"onemind-gate\"]') || 'ubuntu-24.04' }}")
HOSTED = "ubuntu-24.04"
DROPLET = ["self-hosted", "onemind-kvm"]
EVERY_VAR_ON = {"KVM_RUNNER": "on", "MQ_RUNNER": "on", "LOCAL_RUNNER": "on", "LOCAL_GATE": "on", "DO_RUNNER": "on"}


def job(wf, name):
    return yaml.safe_load((WF / wf).read_text())["jobs"][name]


def evaluate(expr, event, fork=False, variables=None, matrix=None):
    """Evaluate a GitHub Actions runs-on expression of the kind these workflows use (&&, ||, !, ==, !=, contains,
    fromJSON; JavaScript-style operand results, which Python's and/or share)."""
    m = re.fullmatch(r"\$\{\{(.*)\}\}", expr.strip(), re.S)
    if not m:
        return expr
    ctx = {
        "github.event_name": event,
        "github.repository": "onemindos/ONEMINDOS",
        "github.event.pull_request.head.repo.full_name": ("someone/ONEMINDOS" if fork else "onemindos/ONEMINDOS")
        if event.startswith("pull_request") else None,
        "github.workflow": "x",
    }
    for k, v in (variables or {}).items():
        ctx[f"vars.{k}"] = v
    for k, v in (matrix or {}).items():
        ctx[f"matrix.{k}"] = v
    src, out, i = m.group(1), [], 0
    tok = re.compile(r"\s+|'(?:[^']|'')*'|&&|\|\||==|!=|!|\(|\)|,|[A-Za-z_][\w.-]*")
    while i < len(src):
        t = tok.match(src, i)
        if not t:
            raise ValueError(f"cannot read {src[i:]!r}")
        s, i = t.group(0), t.end()
        if s.isspace():
            continue
        if s.startswith("'"):
            out.append(repr(s[1:-1].replace("''", "'")))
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
                self.assertEqual(ro.count("onemind-kvm"), 1, where)
                self.assertTrue(ro.endswith(("|| 'ubuntu-24.04' }}", "|| matrix.os }}")), where)

    def test_a_fork_pr_always_runs_on_github_hosted(self):
        for wf, names in MOVED.items():
            for name in names:
                j = job(wf, name)
                for matrix in self.matrices(j):
                    got = evaluate(j["runs-on"], "pull_request", fork=True, variables=EVERY_VAR_ON, matrix=matrix)
                    self.assertEqual(got, matrix.get("os", HOSTED), f"{wf}:{name} {matrix}")

    def test_untrusted_events_never_reach_a_droplet(self):
        # The droplet branch itself refuses them. (The older Mac branches only check `!= 'pull_request'`; no workflow
        # with such a trigger may pick a Mac pool, which test_local_runner_policy.py checks, and none is added here.)
        for wf, names in MOVED.items():
            for name in names:
                j = job(wf, name)
                for event in ("pull_request_target", "workflow_run", "issue_comment"):
                    got = evaluate(j["runs-on"], event, variables={"KVM_RUNNER": "on"}, matrix={"os": HOSTED, "browser": "chromium"})
                    self.assertEqual(got, HOSTED, f"{wf}:{name} {event}")

    def test_trusted_events_use_the_droplets_when_the_switch_is_on(self):
        for wf, names in MOVED.items():
            for name in names:
                j = job(wf, name)
                for event in ("pull_request", "push", "workflow_dispatch", "schedule"):
                    got = evaluate(j["runs-on"], event, variables={"KVM_RUNNER": "on"}, matrix={"os": HOSTED, "browser": "chromium"})
                    self.assertEqual(got, DROPLET, f"{wf}:{name} {event}")

    def test_switch_off_keeps_the_old_routing(self):
        for wf, names in MOVED.items():
            for name in names:
                j = job(wf, name)
                for event in ("pull_request", "push"):
                    got = evaluate(j["runs-on"], event, variables={}, matrix={"os": HOSTED, "browser": "chromium"})
                    self.assertEqual(got, HOSTED, f"{wf}:{name} {event}")

    def test_desktop_moves_only_its_linux_leg(self):
        j = job("ci-desktop.yml", "build")
        for leg in j["strategy"]["matrix"]["include"]:
            got = evaluate(j["runs-on"], "pull_request", variables={"KVM_RUNNER": "on"}, matrix={"os": leg["os"]})
            self.assertEqual(got, DROPLET if leg["os"] == HOSTED else leg["os"], leg["os"])

    def test_no_moved_workflow_has_an_untrusted_trigger(self):
        for wf in MOVED:
            on = yaml.safe_load((WF / wf).read_text())
            on = on.get(True, on.get("on"))
            events = {on} if isinstance(on, str) else set(on)
            self.assertFalse(events & {"pull_request_target", "workflow_run", "issue_comment"}, wf)

    def test_only_chromium_moves(self):
        j = job("ui-quality.yml", "browsers")
        for browser in j["strategy"]["matrix"]["browser"]:
            got = evaluate(j["runs-on"], "pull_request", variables={"KVM_RUNNER": "on"}, matrix={"browser": browser})
            self.assertEqual(got, DROPLET if browser == "chromium" else HOSTED, browser)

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
            self.assertNotIn("onemind-kvm", str(job(wf, name)["runs-on"]), f"{wf}:{name}")

    def test_merge_gate_stays_hosted_whatever_the_droplet_switch_says(self):
        # Exactly main's expression; with KVM_RUNNER on (and the gate pool off) every event lands on GitHub-hosted,
        # a fork PR lands there even with every switch on.
        ro = job("gate.yml", "merge-gate")["runs-on"]
        self.assertEqual(ro, GATE_RUNS_ON)
        for event in ("pull_request", "push", "merge_group", "workflow_dispatch", "schedule"):
            self.assertEqual(evaluate(ro, event, variables={"KVM_RUNNER": "on"}), HOSTED, event)
        self.assertEqual(evaluate(ro, "pull_request", fork=True, variables=EVERY_VAR_ON), HOSTED)

    def test_the_evaluator_reads_the_reviewed_pattern(self):
        image = yaml.safe_load((WF / "image.yml").read_text())["jobs"]["smoke"]["runs-on"]
        self.assertEqual(evaluate(image, "pull_request", variables={"KVM_RUNNER": "on"}), DROPLET)
        self.assertEqual(evaluate(image, "pull_request", fork=True, variables={"KVM_RUNNER": "on"}), HOSTED)
        self.assertEqual(evaluate(image, "merge_group", variables={"KVM_RUNNER": "off"}), HOSTED)

    @staticmethod
    def matrices(j):
        inc = (j.get("strategy") or {}).get("matrix", {})
        inc = inc.get("include") if isinstance(inc, dict) else None
        return [{"os": leg["os"]} for leg in inc] if inc and all("os" in leg for leg in inc) else [{}]


class SelfHostedSetup(unittest.TestCase):
    def test_android_and_desktop_get_the_preinstalled_sdks_on_droplets_only(self):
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
