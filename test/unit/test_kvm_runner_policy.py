# SPDX-License-Identifier: Apache-2.0
"""CI-14 routing, secret isolation and provisioning for the R530 and the legacy KVM kit."""
import json
import re
import subprocess
import unittest
from pathlib import Path

import yaml

from test_ci_hosted_to_droplets import EVERY_VAR_ON, GUARD, HOSTED, R530, evaluate

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows"
KIT = ROOT / "scripts" / "ci-runner-kvm"
SECRET_USE = re.compile(r"secrets\.(?!GITHUB_TOKEN\b)|secrets:\s*inherit|toJSON\(secrets\)", re.I)
LABEL = "onemind-r530"
APP_LABEL = "onemind-r530-apps"
# 2026-12-19 (founder): ci-apps validate, plan and gate run GitHub-hosted; only gate-kvm (the apps measured not to fit a
# hosted runner) keeps the R530 app pool.
APP_POOL_JOBS = {"gate-kvm"}
APP_POOL_ROUTES = {("ci-apps.yml", name) for name in APP_POOL_JOBS}
R530_SELECTOR = """fromJSON('["self-hosted","onemind-r530"]')"""
APP_SELECTOR = (
    f"(vars.R530_APP_POOL == 'on' && fromJSON('[\"self-hosted\",\"onemind-r530\",\"{APP_LABEL}\"]')"
    f" || {R530_SELECTOR})"
)
# R530 CAP (image.yml, run 50261988188): the jobs that move a file over 4 GB (the fixture sets, the Secure Boot
# image) and dataenc ask for the runners on the R530's tank pool (01-05); every other R530 job keeps the plain label.
TANK_LABEL = "onemind-r530-tank"
TANK = ["self-hosted", TANK_LABEL]
TANK_SELECTOR = """fromJSON('["self-hosted","onemind-r530-tank"]')"""
TANK_ROUTES = {("image.yml", job) for job in ("build-fixtures", "build-fixtures-grub", "build-secureboot-image",
                                              "smoke", "dataenc")}
# battery.yml: a leg handed a build-once input by image.yml goes to the tank pool, nightly and manual legs do not.
BATTERY_SELECTOR = f"(inputs.built_once != '' && {TANK_SELECTOR} || {R530_SELECTOR})"
MOVED = {("ci.yml", "mqtt-bridge"), ("ci.yml", "rauc-build"), ("ci-core.yml", "test-postgresql"),
         ("ci-core.yml", "image"), ("ci-deploy.yml", "deploy-lint"),
         ("ci-deploy.yml", "e2e-systemd"), ("cli-packages.yml", "packages"), ("ci-onemindd.yml", "go"),
         ("image.yml", "scope"), ("image.yml", "dataenc"),
         ("go-fuzz.yml", "fuzz"), ("reproducible.yml", "repro"),
         ("net-2vm.yml", "two-vm"), ("restore-drill.yml", "restore-drill"),
         # I24: the pre-registered mesh suite boots VMs like net-2vm, with the same selection and no secret.
         ("net-mesh.yml", "mesh-vm"),
         # D-044 (#1648 step 5): our own Tailscale client build and its check; Go only, no secret, no environment.
         ("tailscale-build.yml", "build"), ("tailscale-build.yml", "check-can-fail"),
         # D-044 (#1648): the desktop app's built-in mesh client, cross-built from the same pin by the same workflow;
         # Go only, no secret, no environment, nothing signed or published (ci-desktop bundles its own build).
         ("tailscale-build.yml", "meshd")}
MOVED |= {
    ("ui-quality.yml", "visual"), ("ui-quality.yml", "build"),
    ("ci.yml", "changes"), ("ci.yml", "dco"), ("ci.yml", "lint"), ("ci.yml", "unit"),
    ("ci-core.yml", "plan"), ("ci-core.yml", "test"),
    ("ci-sdk.yml", "stale"), ("ci-sdk.yml", "test"), ("hygiene.yml", "hygiene"),
    ("e2e.yml", "e2e-unit"), ("e2e.yml", "golden-path"), ("xr-emulator.yml", "spatial"),
    ("ci-mobile.yml", "test"), ("ci-dashboard.yml", "dashboard"), ("ci-ui.yml", "ui"),
    ("site.yml", "build"), ("brand.yml", "sync"), ("brand.yml", "icons"),
}
# HOSTED (image.yml, 2026-12-19): the image jobs and the battery need a second switch, R530_IMAGE, before they pick the
# R530; without it they run GitHub-hosted (pushes to main, the nightly and train SHAs included). The rest of the guard
# is unchanged, so turning the switch on gives back exactly the R530 routing (the local build path).
IMAGE_WORKFLOWS = {"image.yml", "battery.yml"}
R530_SWITCH = "vars.R530_RUNNER == 'on'"
IMAGE_SWITCH = "vars.R530_IMAGE == 'on' && vars.R530_RUNNER == 'on'"
# Platform-specific fallbacks remain exactly as before.
EXCEPTIONS = {
    ("image.yml", "image"): ("matrix.runner == 'ubuntu-24.04'", "matrix.runner"),
    ("ci.yml", "rauc-build"): ("matrix.runner == 'ubuntu-24.04'", "matrix.runner"),
    ("ci-desktop.yml", "build"): ("matrix.os == 'ubuntu-24.04'", "matrix.os"),
    ("ui-quality.yml", "browsers"): ("matrix.browser == 'chromium'", "'ubuntu-24.04'"),
    ("battery.yml", "battery"): ("inputs.runner == 'ubuntu-24.04' && github.workflow != 'security-nightly'",
                                 "(inputs.runner == 'ubuntu-24.04-arm' && 'ubuntu-24.04-arm') || 'ubuntu-24.04'"),
}
MOVED |= {("image.yml", job) for job in ("smoke", "installer")}
# BUILD ONCE (test/qemu/CRITERIA.md section 11): the jobs that build what the legs boot, same selection as the legs.
MOVED |= {("image.yml", job) for job in ("build-rootfs", "build-fixtures", "build-fixtures-grub", "build-secureboot-image")}

# Docs fast lane (founder go 2026-12-05, scripts/docs_only.py): the required cheap jobs pick GitHub-hosted first when
# docs-classify says the PR is documentation only. That first branch is pinned whole-string, per job, in test_docs_only.py;
# this file reviews the rest of the expression, unchanged. Only the exact prefix at the very start is removed.
DOCS_FIRST = "${{ needs.docs-classify.outputs.docs_only == 'true' && 'ubuntu-24.04' || "


def without_docs_lane(ro):
    return "${{ " + ro[len(DOCS_FIRST):] if isinstance(ro, str) and ro.startswith(DOCS_FIRST) else ro


def workflows():
    for p in sorted(WF.glob("*.yml")):
        yield p.name, yaml.safe_load(p.read_text())


def kvm_jobs():
    for wf, d in workflows():
        for name, job in d["jobs"].items():
            if LABEL in str(job.get("runs-on", "")):
                yield wf, d, name, job


class KvmRunnerPolicy(unittest.TestCase):
    def test_the_x86_kvm_jobs_use_it(self):
        found = {(wf, name) for wf, _, name, _ in kvm_jobs()}
        self.assertEqual(found, MOVED | EXCEPTIONS.keys() | {("ci-apps.yml", "gate-kvm")})

    def test_selection_is_exactly_the_reviewed_expression(self):
        # Match the whole expression so a missing guard or a swapped operator fails the test.
        want = {}
        for key in MOVED | EXCEPTIONS.keys() | APP_POOL_ROUTES:
            condition, fallback = EXCEPTIONS.get(key, ("", "'ubuntu-24.04'"))
            selector = f"({condition} && {GUARD[1:]}" if condition else GUARD
            if key in APP_POOL_ROUTES:
                selector = selector.replace(R530_SELECTOR, APP_SELECTOR)
            if key in TANK_ROUTES:
                selector = selector.replace(R530_SELECTOR, TANK_SELECTOR)
            if key == ("battery.yml", "battery"):
                selector = selector.replace(R530_SELECTOR, BATTERY_SELECTOR)
            if key[0] in IMAGE_WORKFLOWS:
                selector = selector.replace(R530_SWITCH, IMAGE_SWITCH, 1)
            want[key] = f"${{{{ {selector} || {fallback} }}}}"
        got = {(wf, name): without_docs_lane(job["runs-on"]) for wf, _, name, job in kvm_jobs()}
        self.assertEqual(got, want)

        # The hosted gate takes the plan's hosted list; gate-kvm takes only the R530 list, under the same guard the plan
        # used to split it (test_ci_apps_plan.R530Split runs the split itself).
        apps = yaml.safe_load((WF / "ci-apps.yml").read_text())["jobs"]
        guard = GUARD.rsplit(" && fromJSON", 1)[0]
        draft = "!github.event.pull_request.draft"
        self.assertEqual(apps["gate-kvm"]["if"], f"${{{{ {draft} && (needs.plan.outputs.apps_r530 != '[]') && {guard} }}}}")
        self.assertEqual(apps["gate"]["if"], f"${{{{ {draft} && (needs.plan.outputs.apps != '[]') }}}}")
        split = next(st for st in apps["plan"]["steps"] if st.get("id") == "changed")
        self.assertEqual(split["env"]["R530_OK"], f"${{{{ {guard} }}}}")
        for name in ("validate", "plan", "gate"):
            self.assertEqual(apps[name]["runs-on"], HOSTED, name)

    def test_only_r530_app_jobs_opt_into_the_shared_pool(self):
        routes = {(wf, name): job.get("runs-on") for wf, doc in workflows() for name, job in doc["jobs"].items()}
        self.assertEqual({key for key, route in routes.items() if APP_LABEL in str(route)}, APP_POOL_ROUTES)
        queue_ref = "refs/heads/gh-readonly-queue/main/pr-1"
        for pool in ({}, {"R530_APP_POOL": "off"}, {"R530_APP_POOL": "on"}):
            variables = {**EVERY_VAR_ON, **pool}
            expected = [*R530, APP_LABEL] if pool.get("R530_APP_POOL") == "on" else R530
            for name in APP_POOL_JOBS:
                route = routes["ci-apps.yml", name]
                # These event types can overlap and must all ask for the same runner labels.
                for event in ("schedule", "workflow_dispatch", "merge_group", "pull_request"):
                    with self.subTest(pool=pool, job=name, event=event):
                        ref = queue_ref if event == "merge_group" else None
                        self.assertEqual(evaluate(route, event, variables=variables, ref=ref), expected)
                self.assertEqual(evaluate(route, "pull_request", fork=True, variables=variables), HOSTED)
                self.assertEqual(evaluate(route, "pull_request", variables=variables, sha="b" * 40), HOSTED)
                self.assertEqual(evaluate(route, "merge_group", variables=variables, sha="b" * 40,
                                          ref=queue_ref), HOSTED)
                self.assertEqual(evaluate(route, "schedule", variables=pool), HOSTED)

    def test_only_the_big_file_jobs_ask_for_the_tank_pool(self):
        routes = {(wf, name): job.get("runs-on") for wf, doc in workflows() for name, job in doc["jobs"].items()}
        self.assertEqual({key for key, route in routes.items() if TANK_LABEL in str(route)},
                         TANK_ROUTES | {("battery.yml", "battery")})
        for key in TANK_ROUTES:
            with self.subTest(job=key):
                route = routes[key]
                for event in ("push", "schedule", "workflow_dispatch"):
                    self.assertEqual(evaluate(route, event, variables=EVERY_VAR_ON), TANK)
                # The hosted fallback is unchanged: switch off, fork, or a SHA not on the train list.
                self.assertEqual(evaluate(route, "workflow_dispatch", variables={}), HOSTED)
                self.assertEqual(evaluate(route, "workflow_dispatch", variables={**EVERY_VAR_ON, "R530_RUNNER": "off"}),
                                 HOSTED)
                self.assertEqual(evaluate(route, "pull_request", fork=True, variables=EVERY_VAR_ON), HOSTED)
                self.assertEqual(evaluate(route, "pull_request", variables=EVERY_VAR_ON, sha="b" * 40), HOSTED)
        # The light image.yml jobs keep the plain label.
        for name in ("scope", "build-rootfs", "installer"):
            self.assertEqual(evaluate(routes["image.yml", name], "workflow_dispatch", variables=EVERY_VAR_ON), R530)
        self.assertEqual(evaluate(routes["image.yml", "image"], "workflow_dispatch", variables=EVERY_VAR_ON,
                                  matrix={"runner": HOSTED}), R530)
        battery = routes["battery.yml", "battery"]
        x86 = {"runner": HOSTED}
        self.assertEqual(evaluate(battery, "workflow_dispatch", variables=EVERY_VAR_ON, workflow="image",
                                  inputs={**x86, "built_once": "a" * 64}), TANK)
        self.assertEqual(evaluate(battery, "schedule", variables=EVERY_VAR_ON, workflow="nightly", inputs=x86), R530)
        self.assertEqual(evaluate(battery, "workflow_dispatch", variables={}, workflow="image",
                                  inputs={**x86, "built_once": "a" * 64}), HOSTED)
        self.assertEqual(evaluate(battery, "workflow_dispatch", variables=EVERY_VAR_ON, workflow="image",
                                  inputs={"runner": "ubuntu-24.04-arm", "built_once": "a" * 64}), "ubuntu-24.04-arm")

    def test_gate_kvm_is_the_hosted_gate_without_its_secret(self):
        apps = yaml.safe_load((WF / "ci-apps.yml").read_text())["jobs"]
        hosted, kvm = apps["gate"], apps["gate-kvm"]
        # The hosted twin keeps the Docker Hub login (D18); the KVM job must not mention a secret at all, because a
        # job that mentions one gets it delivered to its runner even when the step is skipped.
        self.assertTrue(any("docker/login-action" in str(s.get("uses", "")) for s in hosted["steps"]))
        self.assertNotIn("HAS_DOCKERHUB", kvm.get("env", {}))
        self.assertNotRegex(json.dumps(kvm), SECRET_USE)
        # Same work: the KVM steps are the hosted steps minus the login, plus the host clean-up bookends.
        steps = [s for s in hosted["steps"] if "docker/login-action" not in str(s.get("uses", ""))]
        core = [s for s in kvm["steps"] if "k3d-gate" not in s.get("run", "")]
        self.assertEqual(core, steps)
        self.assertEqual(kvm["strategy"]["max-parallel"], 48)
        self.assertEqual(hosted["strategy"]["max-parallel"], 8)
        self.assertEqual(hosted["strategy"]["matrix"], {"app": "${{ fromJSON(needs.plan.outputs.apps) }}"})
        self.assertEqual(kvm["strategy"]["matrix"], {"app": "${{ fromJSON(needs.plan.outputs.apps_r530) }}"})
        self.assertEqual(kvm["needs"], hosted["needs"])

    def test_every_self_hosted_job_is_a_reviewed_one(self):
        for wf, d in workflows():
            for name, job in d["jobs"].items():
                ro = str(job.get("runs-on", ""))
                self.assertNotRegex(ro, r"onemind-(?:kvm|do|local|mq|gate)\b", f"{wf}:{name}")
                if "self-hosted" in ro:
                    self.assertIn(LABEL, ro, f"{wf}:{name} asks for an unreviewed self-hosted runner")

    def test_no_job_that_can_pick_it_can_read_a_secret(self):
        for wf, d, name, job in kvm_jobs():
            where = f"{wf}:{name}"
            self.assertNotRegex(json.dumps(job), SECRET_USE, where)
            self.assertNotRegex(json.dumps(d.get("env", {})), SECRET_USE, f"{wf} top-level env")
            self.assertNotIn("environment", job, where)
            self.assertNotIn("docker/login-action", json.dumps(job), where)

    def test_no_caller_hands_the_battery_a_secret(self):
        for wf, d in workflows():
            for name, job in d["jobs"].items():
                if str(job.get("uses", "")).endswith("workflows/battery.yml"):
                    self.assertNotIn("secrets", job, f"{wf}:{name}")

    def test_only_allow_listed_events_can_reach_a_kvm_job(self):
        # A new workflow that calls battery.yml (or a kvm job's own workflow) from issue_comment,
        # workflow_run, pull_request_target... would otherwise be routed by an expression it inherits.
        allowed = {"push", "schedule", "workflow_dispatch", "merge_group", "pull_request", "workflow_call"}
        kvm_wfs = {wf for wf, *_ in kvm_jobs()}
        for wf, d in workflows():
            calls = any(str(j.get("uses", "")).endswith("workflows/battery.yml") for j in d["jobs"].values())
            if wf in kvm_wfs or calls:
                on = d.get(True, d.get("on"))   # YAML 1.1 reads the key `on` as True
                events = set(on) if isinstance(on, (dict, list)) else {on}
                self.assertLessEqual(events, allowed, f"{wf} has triggers {sorted(events - allowed)}")

    def test_the_release_path_stays_hosted(self):
        for wf, _, name, _ in kvm_jobs():
            self.assertNotIn(wf, {"release.yml", "security-nightly.yml", "catalogue-publish.yml", "changes-collect.yml"})
        battery = yaml.safe_load((WF / "battery.yml").read_text())["jobs"]["battery"]["runs-on"]
        self.assertEqual(evaluate(battery, "schedule", variables=EVERY_VAR_ON,
                                  workflow="security-nightly", inputs={"runner": HOSTED}), HOSTED)
        self.assertEqual(evaluate(battery, "schedule", variables=EVERY_VAR_ON,
                                  workflow="nightly", inputs={"runner": HOSTED}), R530)
        self.assertEqual(yaml.safe_load((WF / "security-nightly.yml").read_text())["name"], "security-nightly")


class ImageHosted(unittest.TestCase):
    """Without R530_IMAGE every image and battery job runs GitHub-hosted, whatever the other switches say."""

    def test_image_and_battery_stay_hosted_without_the_image_switch(self):
        off = {k: v for k, v in EVERY_VAR_ON.items() if k != "R530_IMAGE"}
        cases = [("push", {}), ("schedule", {}), ("workflow_dispatch", {}),
                 ("workflow_dispatch", {"ref": "refs/heads/train/ci"}), ("pull_request", {})]
        image = yaml.safe_load((WF / "image.yml").read_text())["jobs"]
        battery = yaml.safe_load((WF / "battery.yml").read_text())["jobs"]["battery"]["runs-on"]
        routed = [name for name, job in image.items() if LABEL in str(job.get("runs-on", ""))]
        self.assertEqual(len(routed), 9)
        for event, ctx in cases:
            for name in routed:
                with self.subTest(job=name, event=event, ctx=ctx):
                    self.assertEqual(evaluate(image[name]["runs-on"], event, variables=off, matrix={"runner": HOSTED},
                                              **ctx), HOSTED)
                    self.assertEqual(evaluate(image[name]["runs-on"], event, variables={**off, "R530_IMAGE": "off"},
                                              matrix={"runner": HOSTED}, **ctx), HOSTED)
            for workflow in ("image", "nightly"):
                self.assertEqual(evaluate(battery, event, variables=off, workflow=workflow,
                                          inputs={"runner": HOSTED, "built_once": "a" * 64}, **ctx), HOSTED)

    def test_the_cap_follows_the_route(self):
        # The R530 CAP's max-parallel limits hold on the R530 route only; scope (same runs-on as the heavy jobs)
        # reports its own runner, and hosted runs start every leg at once.
        image = yaml.safe_load((WF / "image.yml").read_text())["jobs"]
        self.assertEqual(image["scope"]["outputs"]["r530"],
                         "${{ runner.environment == 'self-hosted' && 'true' || 'false' }}")
        self.assertEqual(image["scope"]["runs-on"], image["build-rootfs"]["runs-on"])
        for name, r530, hosted in (("smoke", 2, 4), ("battery", 1, 3), ("battery-secureboot", 1, 3)):
            with self.subTest(job=name):
                self.assertIn("scope", image[name]["needs"])
                self.assertEqual(image[name]["strategy"]["max-parallel"],
                                 f"${{{{ needs.scope.outputs.r530 == 'true' && {r530} || {hosted} }}}}")


class Kit(unittest.TestCase):
    def test_scripts_exist_and_parse(self):
        for f, sh in (("up", "bash"), ("down", "bash"), ("status", "bash"), ("cycle", "bash"),
                      ("instances-check", "bash"), ("template.sh", "sh"), ("net.sh", "sh"), ("provision.sh", "sh"), ("run-one.sh", "sh"),
                      ("job-started.sh", "sh")):
            path = KIT / f
            self.assertTrue(path.is_file(), f)
            self.assertTrue(path.stat().st_mode & 0o111, f"{f} is not executable")
            subprocess.run([sh, "-n", str(path)], check=True)

    def test_no_token_and_no_host_path_in_the_kit(self):
        for p in KIT.iterdir():
            text = p.read_text()
            self.assertNotRegex(text, r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_", p.name)
            self.assertNotRegex(text, r"/Users/|192\.168\.(?!0\.0/16)\d+\.\d+", p.name)

    def test_downloads_are_pinned_and_checked(self):
        pin = (KIT / "runner.pin").read_text()
        self.assertRegex(pin, r"(?m)^RUNNER_SHA256=[0-9a-f]{64}$")
        self.assertRegex(pin, r"(?m)^UBUNTU_IMAGE_SHA256=[0-9a-f]{64}$")
        self.assertRegex(pin, r"(?m)^UBUNTU_IMAGE_URL=https://cloud-images\.ubuntu\.com/noble/\d{8}/")
        self.assertIn('"${RUNNER_SHA256}  /tmp/runner.tgz" | sha256sum -c -', (KIT / "provision.sh").read_text())
        self.assertIn('"$UBUNTU_IMAGE_SHA256  $img" | sha256sum -c -', (KIT / "template.sh").read_text())

    def test_runners_are_single_use_jit_with_fixed_labels(self):
        cycle = (KIT / "cycle").read_text()
        self.assertIn("actions/runners/generate-jitconfig", cycle)
        self.assertIn('\\"labels\\":[\\"self-hosted\\",\\"onemind-kvm\\"]', cycle)
        self.assertNotIn("registration-token", cycle)   # never the org-wide registration token
        self.assertIn('api DELETE "orgs/$ORG/actions/runners/$rid"', cycle)
        run = (KIT / "run-one.sh").read_text()
        self.assertIn("ACTIONS_RUNNER_INPUT_JITCONFIG", run)
        self.assertIn('rm -f "$f"', run)   # the config file is gone before the runner starts
        self.assertNotIn("config.sh", run)

    def test_every_job_gets_a_fresh_isolated_vm_and_the_switch_goes_off_on_exit(self):
        text = (KIT / "cycle").read_text()
        self.assertIn('qm clone "$TID" "$id"', text)
        self.assertIn('qm destroy "$1" --purge', text)
        self.assertIn('qm unlock "$1"', text)          # a killed clone's lock cannot wedge the loop
        self.assertIn('bridge link set dev "tap${id}i0" isolated on', text)   # job VMs cannot see each other
        self.assertIn("switch off", text)
        self.assertIn("trap cleanup EXIT INT TERM", text)
        self.assertIn("pgrep -f Runner.Worker", text)  # the job limit counts from the job's start, not idle time
        self.assertIn("ExecStopPost=+/usr/bin/systemctl --no-block poweroff", (KIT / "provision.sh").read_text())

    def test_the_github_token_never_reaches_a_command_line(self):
        text = (KIT / "cycle").read_text()
        self.assertIn("curl -fsS -K -", text)
        self.assertNotRegex(text, r"curl[^\n]*Authorization")
        self.assertIn("--pass-stdin 1", text)   # the JIT config goes to the VM on stdin

    def test_clones_do_not_change_under_a_job(self):
        self.assertIn("--ciupgrade 0", (KIT / "template.sh").read_text())
        prov = (KIT / "provision.sh").read_text()
        self.assertIn("apt-daily.timer apt-daily-upgrade.timer", prov)
        self.assertIn("purge -y -qq unattended-upgrades", prov)

    def test_fork_pull_requests_are_refused_on_the_machine(self):
        prov = (KIT / "provision.sh").read_text()
        self.assertIn("ACTIONS_RUNNER_HOOK_JOB_STARTED=/usr/local/bin/onemind-ci-job-started.sh", prov)
        # the runner accepts only paths ending in .sh/.ps1/.js, and the file installed must be that path
        self.assertIn("job-started.sh /usr/local/bin/onemind-ci-job-started.sh", prov)
        hook = KIT / "job-started.sh"
        import os, tempfile
        fork = {"head": {"repo": {"full_name": "someone/ONEMINDOS"}}}
        same = {"head": {"repo": {"full_name": "onemindos/ONEMINDOS"}}}
        cases = [   # (event payload or None for "no event file", GITHUB_REPOSITORY, expected rc)
            ({"pull_request": fork}, "onemindos/ONEMINDOS", 1),                        # pull_request from a fork
            ({"pull_request": fork, "action": "submitted", "review": {}}, "onemindos/ONEMINDOS", 1),  # pull_request_review
            ({"pull_request": fork, "action": "opened"}, "onemindos/ONEMINDOS", 1),    # pull_request_target shape
            ({"pull_request": {"head": {"repo": None}}}, "onemindos/ONEMINDOS", 1),    # deleted fork
            ({"pull_request": same}, "onemindos/ONEMINDOS", 0),
            ({"ref": "refs/heads/main"}, "onemindos/ONEMINDOS", 0),                   # push / dispatch / schedule
            ({"ref": "refs/heads/main"}, "onemindos/ONEMINDOS", 1, "issue_comment"),  # not on the allow-list
            ({"workflow_run": {}}, "onemindos/ONEMINDOS", 1, "workflow_run"),
            ({"pull_request": same}, "onemindos/ONEMINDOS", 1, "pull_request_target"),
            ({"ref": "refs/heads/main"}, "onemindos/ONEMINDOS", 1, ""),               # no event name: fail closed
            ({"merge_group": {}}, "onemindos/ONEMINDOS", 0, "merge_group"),
            ({"ref": "refs/heads/main"}, "", 1),                                       # no GITHUB_REPOSITORY: fail closed
            (None, "onemindos/ONEMINDOS", 1),                                          # no event file: fail closed
        ]
        for event, repo, rc, *name in cases:
            ev_name = name[0] if name else ("pull_request" if event and "pull_request" in event else "push")
            env = {"PATH": os.environ["PATH"], "GITHUB_REPOSITORY": repo, "GITHUB_EVENT_NAME": ev_name}
            path = None
            if event is not None:
                with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
                    json.dump(event, f)
                path = env["GITHUB_EVENT_PATH"] = f.name
            try:
                r = subprocess.run(["sh", str(hook)], env=env, capture_output=True, text=True)
                self.assertEqual(r.returncode, rc, (event, repo, r.stderr))
                self.assertIn("onemind-kvm guard:", r.stdout + r.stderr)   # every job log shows the guard ran
            finally:
                if path:
                    os.unlink(path)

    def test_it_never_touches_vms_that_are_not_its_own(self):
        cycle = (KIT / "cycle").read_text()
        self.assertIn("[[ $n == onemind-kvm-[0-9]* ]]", cycle)
        self.assertIn('if ! ours "$1"; then', cycle)
        self.assertIn("grep -qx 'name: onemind-kvm-template'", cycle)
        for f in ("up", "down"):
            self.assertIn("grep -qx 'name: onemind-kvm-template'", (KIT / f).read_text(), f)
        self.assertIn('exit "$rc"', cycle)                  # a failed loop exits non-zero, so systemd restarts it
        self.assertIn('if [ -n "$tj" ]; then fail=0; else', cycle)   # a round with no job backs off

    def test_net_rules_generate_valid_idempotent_commands(self):
        # Run net.sh's own rule generator (not a text search) and check the exact commands.
        text = (KIT / "net.sh").read_text()
        funcs = text[text.index("rules() {"):text.index("{\n  echo \"# OneMind CI job network")]
        out = subprocess.run(["sh", "-c", "BR=vmbr1; NET=10.10.0; UP=vmbr0\n" + funcs + "\nadd; echo ---; del"],
                             capture_output=True, text=True, check=True).stdout
        add, dele = out.split("---\n")
        self.assertIn("iptables -t nat -C POSTROUTING -s 10.10.0.0/24 -o vmbr0 -j MASQUERADE 2>/dev/null || "
                      "iptables -t nat -I POSTROUTING 1 -s 10.10.0.0/24 -o vmbr0 -j MASQUERADE", add)
        self.assertIn("iptables  -I FORWARD 1 -i vmbr1 ! -s 10.10.0.0/24 -j DROP", add)
        self.assertIn("iptables  -I FORWARD 1 -i vmbr1 -d 192.168.0.0/16 -j DROP", add)
        self.assertIn("ip6tables  -I INPUT 1 -i vmbr1 -j DROP", add)
        self.assertIn("iptables  -I FORWARD 1 -i vmbr1 ! -o vmbr0 -j DROP", add)   # internet only, allow-list
        self.assertEqual(len(add.strip().splitlines()), 12)
        self.assertEqual(len(dele.strip().splitlines()), 12)
        for line in dele.strip().splitlines():
            self.assertRegex(line, r"^ip6?tables +(-t nat )?-D \S+ .* 2>/dev/null \|\| true$")

    def test_job_network_has_no_lan_no_host_no_ipv6_no_spoofing(self):
        text = (KIT / "net.sh").read_text()
        for rng in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "169.254.0.0/16"):
            self.assertIn(rng, text)
        self.assertIn("iptables FORWARD -i $BR -d $d -j DROP", text)
        self.assertIn("iptables INPUT -i $BR -j DROP", text)
        self.assertIn("iptables FORWARD -i $BR ! -s $NET.0/24 -j DROP", text)
        self.assertIn("ip6tables INPUT -i $BR -j DROP", text)
        self.assertIn("iptables FORWARD -i $BR ! -o $UP -j DROP", text)
        self.assertIn("iptables -S FORWARD 1", text)      # --check also wants our rules first, not just present
        cycle = (KIT / "cycle").read_text()
        self.assertIn('net.sh" --check', cycle)          # no clone without the firewall rules in place
        self.assertIn("not isolated: not starting", cycle)
        self.assertIn(".busy", cycle)                    # the job clock starts from GitHub's view, not the guest's
        self.assertIn("ip6tables FORWARD -i $BR -j DROP", text)
        self.assertIn("net.ipv6.conf.$BR.disable_ipv6=1", text)
        self.assertIn(" -C $chain $spec 2>/dev/null || ", text)   # no duplicate rules on ifreload
        self.assertIn("is not ours", text)                         # never takes over someone else's bridge
        self.assertIn("bridge-ports none", text)
        self.assertIn('--net0 "virtio,bridge=$BR"', (KIT / "template.sh").read_text())


if __name__ == "__main__":
    unittest.main()


class InstancesCap(unittest.TestCase):
    def check(self, n, gib=78, threads=32, **env):
        import os
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".meminfo") as f:
            f.write(f"MemTotal: {gib * 1048576} kB\n")
            f.flush()
            e = {**os.environ, "MEMINFO": f.name, "THREADS": str(threads), **env}
            return subprocess.run(["bash", str(KIT / "instances-check"), str(n)], env=e,
                                  capture_output=True, text=True)

    def test_seven_and_sixteen_are_allowed_on_a_big_enough_host(self):
        self.assertEqual(self.check(7).returncode, 0)          # the R530 today: 78 GB, 32 threads
        self.assertEqual(self.check(16, gib=256).returncode, 0)  # after the RAM upgrade

    def test_out_of_range_counts_are_refused(self):
        for n in ("0", "17", "-1", "x", ""):
            self.assertEqual(self.check(n, gib=512, threads=64).returncode, 2, n)

    def test_ram_is_checked_against_host_memory_minus_16_gib(self):
        self.assertEqual(self.check(7, gib=72).returncode, 0)   # 56 + 16 = 72
        r = self.check(7, gib=71)
        self.assertEqual(r.returncode, 2)
        self.assertIn("GiB", r.stderr)
        self.assertEqual(self.check(8, gib=78).returncode, 2)   # 64 + 16 > 78

    def test_cpu_overcommit_is_capped_at_2x(self):
        self.assertEqual(self.check(8, gib=256, threads=16).returncode, 0)
        self.assertEqual(self.check(9, gib=256, threads=16).returncode, 2)

    def test_ids_cannot_collide_with_the_template(self):
        self.assertEqual(self.check(2, BASE="9099").returncode, 2)
        self.assertEqual(self.check(2, BASE="9100").returncode, 0)

    def test_cycle_uses_it_and_the_old_cap_is_gone(self):
        text = (KIT / "cycle").read_text()
        self.assertIn('instances-check" "$n"', text)
        self.assertNotIn("1 to 6", text)


class OrphanVolumes(unittest.TestCase):
    """A killed clone can leave vm-<id>-cloudinit behind with no VM; every later clone to that ID then
    fails ("dataset already exists"). gone() must free such leftovers, and only that VM ID's volumes."""

    FAKE_PVESM = r'''#!/bin/bash
case "$1" in
  status) printf 'Name Type Status\nlocal-zfs zfspool active\ntank-vm zfspool active\noff zfspool inactive\n' ;;
  list)   echo "Volid Format Type Size VMID"
          for v in $(cat "$VOLS"); do s=${v%%:*}; id=${v#*:vm-}; id=${id%%-*}
            [ "$s" = "$2" ] && [ "$id" = "$4" ] && echo "$v raw images 1 $id"; done ;;
  free)   [ -n "${FAIL:-}" ] && exit 1; grep -vx "$2" "$VOLS" > "$VOLS.n"; mv "$VOLS.n" "$VOLS"; echo "$2" >> "$FREED" ;;
esac
'''

    def run_orphans(self, vmid, vols, fail=False):
        import os
        import tempfile
        text = (KIT / "cycle").read_text()
        fn = re.search(r"^orphans\(\) \{.*?^\}$", text, re.S | re.M).group(0)
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "pvesm").write_text(self.FAKE_PVESM)
            (d / "pvesm").chmod(0o755)
            (d / "vols").write_text("\n".join(vols) + "\n")
            (d / "freed").write_text("")
            env = {**os.environ, "PATH": f"{d}:{os.environ['PATH']}", "VOLS": str(d / "vols"),
                   "FREED": str(d / "freed"), **({"FAIL": "1"} if fail else {})}
            r = subprocess.run(["bash", "-c", f'log() {{ echo "$*"; }}\n{fn}\norphans {vmid}'],
                               env=env, capture_output=True, text=True)
            return r, (d / "freed").read_text().split(), (d / "vols").read_text().split()

    def test_frees_only_the_missing_vms_volumes(self):
        vols = ["tank-vm:vm-9111-cloudinit", "tank-vm:vm-9111-disk-0", "local-zfs:vm-9111-disk-1",
                "tank-vm:vm-9112-disk-0", "tank-vm:vm-91110-disk-0", "local-zfs:vm-400-disk-0"]
        r, freed, left = self.run_orphans(9111, vols)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(freed), ["local-zfs:vm-9111-disk-1", "tank-vm:vm-9111-cloudinit",
                                         "tank-vm:vm-9111-disk-0"])
        self.assertEqual(sorted(left), ["local-zfs:vm-400-disk-0", "tank-vm:vm-91110-disk-0",
                                        "tank-vm:vm-9112-disk-0"])

    def test_nothing_left_is_a_no_op(self):
        r, freed, _ = self.run_orphans(9111, ["tank-vm:vm-9112-disk-0"])
        self.assertEqual((r.returncode, freed), (0, []))

    def test_a_volume_that_cannot_be_freed_stops_the_clone(self):
        r, _, _ = self.run_orphans(9111, ["tank-vm:vm-9111-cloudinit"], fail=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("could not free", r.stdout)

    def test_gone_frees_leftovers_only_after_the_vm_is_destroyed(self):
        text = (KIT / "cycle").read_text()
        gone = re.search(r"^gone\(\) \{.*?^\}$", text, re.S | re.M).group(0)
        self.assertLess(gone.index("could not be destroyed"), gone.index('orphans "$1"'))
        self.assertTrue(gone.rstrip("}").rstrip().endswith('orphans "$1"'))   # its failure fails gone()
