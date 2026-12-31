# SPDX-License-Identifier: Apache-2.0
"""WO-143: the release's first checks share a machine, and each of them still stops the release.

Every job waits in line for its own machine, so the checks that need no key are steps of one job (`first-checks`), the
check of the RAUC keys runs beside it, and `decide` needs both. These tests walk the real job graph for every kind of run
and pin what each first job may touch: environment, permissions, secrets and tokens.
"""
import json
import os
import re
import unittest

import yaml

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
with open(os.path.join(ROOT, ".github", "workflows", "security-nightly.yml"), encoding="utf-8") as f:
    WORKFLOW = yaml.safe_load(f)
JOBS = WORKFLOW["jobs"]
BUILD_RUN = "github.event_name != 'pull_request' && !inputs.rollout_version"
FALLBACK = "steps.published.outputs.found == 'false'"

NIGHT = {"github.event_name": "schedule", "github.event.schedule": "23 2 * * *"}
DISPATCH = {"github.event_name": "workflow_dispatch"}
ROLLOUT = {"github.event_name": "workflow_dispatch", "inputs.rollout_version": "0.1.20261203022301"}
RENEWALS = [{"github.event_name": "schedule", "github.event.schedule": c}
            for c in ("41 */6 * * *", "11 3,9,15,21 * * *")]
PR = {"github.event_name": "pull_request"}
DRAFT = {"github.event_name": "pull_request", "github.event.pull_request.draft": True}


def listed(needs):
    return [needs] if isinstance(needs, str) else list(needs or [])


def holds(expr, facts):
    """The value of an `if:` for one kind of run. Only what this workflow uses: names, strings, ==, !=, !, &&, ||."""
    out = []
    for tok in re.findall(r"'[^']*'|&&|\|\||==|!=|!|[()]|[\w.-]+|\S", re.sub(r"^\$\{\{|\}\}$", "", expr.strip())):
        if tok in ("&&", "||", "!"):
            out.append({"&&": " and ", "||": " or ", "!": " not "}[tok])
        elif tok in ("==", "!=", "(", ")") or tok.startswith("'"):
            out.append(tok)
        elif re.fullmatch(r"[a-z][\w-]*(\.[\w-]+)+", tok):
            out.append(repr(facts.get(tok, "")))
        else:
            raise AssertionError(f"cannot read {tok!r} in {expr!r}")
    return bool(eval("".join(out), {"__builtins__": {}}))


def walk(facts, broken=None, result="failure"):
    """The jobs that start in one run; `broken` ends with `result`. A job whose need did not succeed is skipped, unless
    its `if:` has a status function, which `holds` refuses to read. A run that rebuilds and may publish is assumed."""
    facts = dict(facts, **{"needs.decide.outputs.rebuild": "true", "needs.decide.outputs.publish": "true"})
    results = {}
    while len(results) < len(JOBS):
        ready = [n for n, j in JOBS.items() if n not in results and all(d in results for d in listed(j.get("needs")))]
        assert ready, "the job graph has a loop"
        for n in ready:
            wants = holds(JOBS[n]["if"], facts) if "if" in JOBS[n] else True
            ok = wants and all(results[d] == "success" for d in listed(JOBS[n].get("needs")))
            results[n] = (result if n == broken else "success") if ok else "skipped"
    return {n for n, r in results.items() if r != "skipped"}


class EveryKindOfRun(unittest.TestCase):
    def test_a_build_run_starts_every_job_but_timestamp(self):
        for facts in (NIGHT, DISPATCH):
            self.assertEqual(walk(facts), set(JOBS) - {"timestamp"}, facts)

    def test_the_cheap_runs_stay_cheap(self):
        for facts in RENEWALS:
            self.assertEqual(walk(facts), {"timestamp"}, facts)
        self.assertEqual(walk(ROLLOUT), {"timestamp", "first-checks", "root-expiry"})
        self.assertEqual(walk(PR), {"first-checks"})
        self.assertEqual(walk(DRAFT), set())

    def test_nothing_is_built_when_a_first_check_does_not_pass(self):
        for name in ("first-checks", "rauc-keys", "decide"):
            for result in ("failure", "cancelled"):
                with self.subTest(name=name, result=result):
                    ran = walk(NIGHT, name, result)
                    self.assertLessEqual(ran, {"first-checks", "rauc-keys", "root-expiry", "decide", "place-inputs"})
                    self.assertEqual("decide" in ran, name == "decide")

    def test_nothing_is_built_or_signed_without_the_place_files(self):
        for result in ("failure", "cancelled"):
            self.assertEqual(walk(NIGHT, "place-inputs", result),
                             {"first-checks", "rauc-keys", "root-expiry", "decide", "place-inputs"}, result)

    def test_the_build_waits_in_line_twice_before_it_is_queued(self):
        self.assertEqual(JOBS["build-rootfs"]["needs"], ["decide", "place-inputs"])
        self.assertEqual(JOBS["decide"]["needs"], ["first-checks", "rauc-keys"])
        for name in ("first-checks", "rauc-keys", "root-expiry", "place-inputs"):   # side by side, so still twice
            self.assertNotIn("needs", JOBS[name], name)


class EveryCheckIsStillThere(unittest.TestCase):
    def setUp(self):
        self.steps = JOBS["first-checks"]["steps"]

    def test_the_steps_by_name_in_order(self):
        named = [(s["name"].split(" (")[0], s.get("if")) for s in self.steps if "name" in s]
        self.assertEqual(named, [
            ("update-unit: SoftHSM and age", None),
            ("update-unit: unit tests", None),
            ("check: package list of the last published build", BUILD_RUN),
            ("check: build the rootfs and extract its package lists", FALLBACK),
            ("check: hand the package list to decide", BUILD_RUN)])
        self.assertEqual([(s["uses"].split("@")[0], s.get("if")) for s in self.steps if "name" not in s],
                         [("actions/checkout", None), ("actions/setup-go", None),
                          ("docker/setup-buildx-action", FALLBACK),
                          ("./.github/actions/verified-basemap-inputs", FALLBACK)])

    def test_the_unit_tests_run_whole(self):
        unit = next(s for s in self.steps if s.get("name", "").startswith("update-unit: unit tests"))
        self.assertEqual([line for line in unit["run"].splitlines() if not line.startswith("#")], [
            "python3 -I -m unittest discover -s os/update/tests -p 'test_*.py' -v",
            'python3 -m venv "$RUNNER_TEMP/tuf"',
            '"$RUNNER_TEMP/tuf/bin/pip" install -q --require-hashes --only-binary :all: -r os/update/requirements-tuf.txt',
            'ONEMIND_TUF_REQUIRE_HSM=1 "$RUNNER_TEMP/tuf/bin/python" -I -m unittest discover -s os/update/tests '
            "-p 'test_tuf_*.py' -v"])

    def test_the_package_list_reaches_decide_whichever_way_it_was_made(self):
        found = next(s for s in self.steps if s.get("id") == "published")
        for value in ("true", "false"):                  # the fallback asks for exactly 'false', so both are always written
            self.assertIn(f'echo "found={value}" >> "$GITHUB_OUTPUT"', found["run"])
        self.assertEqual(self.steps[-1]["with"]["path"], "pk/")
        take = next(s for s in JOBS["decide"]["steps"] if "download-artifact" in s.get("uses", ""))
        self.assertEqual((take["with"]["pattern"], take["with"]["path"]), ("packages-*", "pk"))

    def test_no_first_check_may_fail_quietly(self):
        # The one exception is as old as the check: a wrong branch policy reads no secret, and decide refuses to publish.
        for name in ("first-checks", "rauc-keys", "decide", "root-expiry"):
            self.assertNotIn("continue-on-error", JOBS[name], name)
            quiet = [s.get("id") for s in JOBS[name]["steps"] if "continue-on-error" in s]
            self.assertEqual(quiet, ["policy"] if name == "rauc-keys" else [], name)
            self.assertNotRegex(json.dumps(JOBS[name]), r"\|\| *(true|:)(?![\w-])", name)

    def test_the_time_limits_are_the_old_ones_added_up(self):
        self.assertEqual(JOBS["first-checks"]["timeout-minutes"],
                         "${{ github.event_name == 'pull_request' && 15 || 75 }}")
        unit = next(s for s in self.steps if s.get("name", "").startswith("update-unit: unit tests"))
        self.assertEqual(unit["timeout-minutes"], 15)


class RootExpiryWarnsAndStopsNothing(unittest.TestCase):
    """The red run 60 days ahead is the signal to renew offline. The keys are still valid then, so security fixes keep
    going out: no job may wait for this one (the gate's answer on WO-143)."""

    def test_it_is_a_job_of_its_own_that_turns_the_run_red(self):
        job = JOBS["root-expiry"]
        self.assertEqual([(s["run"], s.get("if")) for s in job["steps"] if "run" in s], [
            ("python3 -I os/update/root-expiry.py --warn-days 60", None),
            ("sh os/update/cert-expiry.sh --warn-days 60", "success() || failure()")])
        self.assertNotIn("needs", job)

    def test_a_red_one_leaves_the_release_alone(self):
        self.assertEqual(walk(NIGHT, "root-expiry"), walk(NIGHT))
        self.assertEqual([n for n, j in JOBS.items() if "root-expiry" in listed(j.get("needs"))], [])


class RightsAreAsNarrowAsBefore(unittest.TestCase):
    def test_environment_and_permissions_job_by_job(self):
        self.assertEqual(WORKFLOW["permissions"], {"contents": "read"})
        rights = {n: (JOBS[n].get("environment"), JOBS[n].get("permissions"), JOBS[n].get("env"))
                  for n in ("first-checks", "rauc-keys", "decide", "root-expiry")}
        self.assertEqual(rights, {"first-checks": (None, {"contents": "read", "actions": "read"}, None),
                                  "rauc-keys": ("rauc-signing", {"contents": "read", "actions": "read"}, None),
                                  "decide": ("tuf-signing", None, None),
                                  "root-expiry": (None, None, None)})

    def test_what_each_step_is_handed(self):
        """Every secret, token and output in the first jobs, by the step that gets it."""
        handed = {}
        for name in ("first-checks", "rauc-keys", "decide", "root-expiry"):
            for step in JOBS[name]["steps"]:
                got = sorted(set(re.findall(r"secrets\.\w+|github\.token", json.dumps(step))))
                if got:
                    handed[(name, step.get("id"))] = got
        self.assertEqual(handed, {
            ("first-checks", "published"): ["github.token"],
            ("rauc-keys", "policy"): ["github.token"],
            ("rauc-keys", "k"): ["secrets.ONEMIND_RAUC_KEYRING_CERT", "secrets.ONEMIND_RAUC_SIGNING_CERT",
                                 "secrets.ONEMIND_RAUC_SIGNING_KEY"],
            ("decide", "switch"): ["secrets.ONEMIND_TUF_SNAPSHOT_KEY", "secrets.ONEMIND_TUF_TARGETS_KEY",
                                   "secrets.ONEMIND_TUF_TIMESTAMP_KEY"]})
        for name in ("first-checks", "root-expiry"):
            self.assertNotRegex(json.dumps(JOBS[name]), r"secrets\b|toJSON|needs\.", name)


if __name__ == "__main__":
    unittest.main()
