# SPDX-License-Identifier: Apache-2.0
"""Two tiers of boards (founder, 2026-12-08: "remove the cloud image from being built, period ... focus on the
foundation images").

Tier 1 (x86_64-efi and its installer stick) is what a pull request tests and a release ships. Every other board is
tier 2: built once a week and on demand by boards-weekly.yml, never a gate. These tests hold the split:
  - every folder under os/boards/ is in exactly one tier, so a new board cannot go unbuilt;
  - no tier 2 board is built by a pull request, a push or the release workflow, except those in RELEASED_APART, which
    every release run builds and tests in jobs of their own (test_nightly_publish_assets.py: x86 never waits for one);
  - the weekly workflow only builds: no battery, no secret, no publishing, and it keeps an image only on demand.
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
import unittest

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WF = os.path.join(ROOT, ".github", "workflows")
SCRIPT = os.path.join(ROOT, "scripts", "ci-tier2-boards.py")
_spec = importlib.util.spec_from_file_location("ci_tier2_boards", SCRIPT)
t2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(t2)


def text(name):
    with open(os.path.join(WF, name), encoding="utf-8") as f:
        return f.read()


def load(name):
    return yaml.safe_load(text(name))


def code(name):
    """The workflow without its comment lines: comments may still name a board that is no longer built."""
    return "\n".join(line for line in text(name).splitlines() if not line.lstrip().startswith("#"))


def named(board, where):
    return re.search(rf"(?<![\w-]){re.escape(board)}(?![\w-])", where) is not None


class TheList(unittest.TestCase):
    def test_every_board_folder_is_in_exactly_one_tier(self):
        self.assertEqual(t2.unlisted(), [])
        boards = sorted(d for d in os.listdir(os.path.join(ROOT, "os", "boards"))
                        if os.path.isfile(os.path.join(ROOT, "os", "boards", d, "board.yaml")))
        tier2, shared = set(t2.names()), set(t2.SHARED_ROOTFS)
        self.assertFalse(set(t2.TIER1) & tier2)
        self.assertEqual(sorted(set(t2.TIER1) | tier2 | shared), boards)
        self.assertEqual(len(t2.names()), len(tier2), "a board is listed twice")
        for rootfs, users in t2.SHARED_ROOTFS.items():        # a shared rootfs is built by the boards that use it
            self.assertTrue(users and set(users) <= tier2, rootfs)
            for r in t2.TIER2:
                if r["board"] in users:
                    self.assertEqual(r["kind"], rootfs)

    def test_a_new_board_folder_is_caught(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for b in list(t2.TIER1) + t2.names() + list(t2.SHARED_ROOTFS) + ["brand-new-board"]:
                os.makedirs(os.path.join(d, b))
                open(os.path.join(d, b, "board.yaml"), "w").close()
            self.assertEqual(t2.unlisted(d), ["brand-new-board"])

    def test_a_board_released_apart_stays_in_the_weekly_list(self):
        self.assertEqual(t2.RELEASED_APART, ("arm64-efi",))
        self.assertLessEqual(set(t2.RELEASED_APART), set(t2.names()))
        self.assertFalse(set(t2.RELEASED_APART) & set(t2.TIER1))
        self.assertEqual([r["kind"] for r in t2.matrix("arm64-efi")], ["image"])

    def test_rows_match_the_boards_architecture_and_use_github_hosted_runners(self):
        for r in t2.TIER2:
            with open(os.path.join(ROOT, "os", "boards", r["board"], "board.yaml")) as f:
                arch = re.search(r"^arch: *(\S+)", f.read(), re.M).group(1)
            self.assertEqual(r["runner"], {"amd64": "ubuntu-24.04", "arm64": "ubuntu-24.04-arm"}[arch], r["board"])
            self.assertIn(r["kind"], ("image", "cloud", "jetson"))
            self.assertEqual("cloud" in r, r["kind"] == "cloud", r["board"])

    def test_cli_prints_one_board_or_all_and_refuses_an_unknown_one(self):
        run = lambda *a: subprocess.run([sys.executable, "-I", SCRIPT, *a], capture_output=True, text=True)
        allb = json.loads(run("matrix").stdout.split("=", 1)[1])
        self.assertEqual([r["board"] for r in allb], t2.names())
        self.assertEqual(json.loads(run("matrix", "--board", "all").stdout.split("=", 1)[1]), allb)
        one = json.loads(run("matrix", "--board", "cloud-proxmox").stdout.split("=", 1)[1])
        self.assertEqual(one, [{"board": "cloud-proxmox", "runner": "ubuntu-24.04", "kind": "cloud", "cloud": "proxmox"}])
        for bad in ("x86_64-efi", "installer-x86_64", "cloud", "nope"):      # tier 1 and the bare rootfs are not buildable here
            self.assertNotEqual(run("matrix", "--board", bad).returncode, 0, bad)
        self.assertEqual(run("check").returncode, 0)


class Tier2NeverGates(unittest.TestCase):
    def test_pull_requests_pushes_and_the_nightly_build_tier_1_only(self):
        expr = load("image.yml")["jobs"]["image"]["strategy"]["matrix"]["include"]
        full, default = re.search(r"&& '(\[.*?\])' \|\| '(\[.*?\])'", expr).groups()
        self.assertEqual([r["board"] for r in json.loads(default)], ["x86_64-efi"])
        # A full dispatch (by hand only) may add arm64-efi and rpi5: a dev build and the UTM trial bundle come from it.
        self.assertEqual([r["board"] for r in json.loads(full)], ["x86_64-efi", "arm64-efi", "rpi5"])
        self.assertNotIn("cloud", load("image.yml")["jobs"])
        for board in ("vm", "vm-do", "jetson-orin", "x86_64-efi-nvidia", "x86_64-efi-rt",
                      "cloud-aws", "cloud-azure", "cloud-gcp", "cloud-hetzner", "cloud-proxmox"):
            self.assertFalse(named(board, code("image.yml")), f"image.yml still names {board} outside a comment")

    def test_the_release_and_the_nightly_battery_name_no_tier_2_board(self):
        for wf in ("security-nightly.yml", "nightly.yml", "release.yml"):
            apart = t2.RELEASED_APART if wf == "security-nightly.yml" else ()
            for board in t2.names() + list(t2.SHARED_ROOTFS):
                if board in apart:
                    self.assertTrue(named(board, code(wf)), f"{wf} does not build {board}, which is released apart")
                    continue
                self.assertFalse(named(board, code(wf)), f"{wf} still names {board} outside a comment")
        jobs = load("security-nightly.yml")["jobs"]
        self.assertEqual([r["board"] for r in jobs["build"]["strategy"]["matrix"]["include"]], ["x86_64-efi"])
        self.assertEqual({s["env"]["BOARD"] for s in jobs["first-checks"]["steps"] if "BOARD" in s.get("env", {})},
                         {"x86_64-efi"})

    def test_the_trial_job_only_asks_for_what_the_run_built(self):
        job = load("image.yml")["jobs"]["trial"]
        self.assertIn("scope", job["needs"])
        full, default = re.search(r"&& '(\[.*?\])' \|\| '(\[.*?\])'", job["strategy"]["matrix"]["board"]).groups()
        self.assertEqual(json.loads(default), ["x86_64-efi"])
        self.assertEqual(json.loads(full), ["x86_64-efi", "arm64-efi"])


class WeeklyWorkflow(unittest.TestCase):
    def setUp(self):
        self.wf = load("boards-weekly.yml")
        self.on = self.wf.get(True) or self.wf["on"]
        self.jobs = self.wf["jobs"]
        self.code = code("boards-weekly.yml")

    def test_runs_weekly_at_an_off_minute_and_by_hand_never_on_a_pull_request_or_push(self):
        self.assertEqual(sorted(self.on), ["schedule", "workflow_dispatch"])
        crons = [c["cron"] for c in self.on["schedule"]]
        self.assertEqual(len(crons), 1)
        minute, hour, dom, month, dow = crons[0].split()
        self.assertNotIn(minute, ("0", "30", "*"))
        self.assertTrue(hour.isdigit() and dom == "*" and month == "*" and dow.isdigit(), crons[0])    # once a week

    def test_the_dispatch_input_offers_every_tier_2_board(self):
        inp = self.on["workflow_dispatch"]["inputs"]["board"]
        self.assertEqual((inp["type"], inp["default"]), ("choice", "all"))
        self.assertEqual(inp["options"], ["all"] + t2.names())

    def test_the_matrix_is_the_scripts_and_one_red_board_does_not_stop_the_others(self):
        plan = "\n".join(s.get("run", "") for s in self.jobs["plan"]["steps"])
        self.assertIn("scripts/ci-tier2-boards.py check", plan)
        self.assertIn("scripts/ci-tier2-boards.py matrix", plan)
        build = self.jobs["build"]
        self.assertEqual(build["needs"], ["plan", "place-inputs"])
        self.assertIs(build["strategy"]["fail-fast"], False)
        self.assertEqual(build["strategy"]["matrix"]["include"], "${{ fromJSON(needs.plan.outputs.matrix) }}")
        self.assertEqual(build["runs-on"], "${{ matrix.runner }}")     # GitHub-hosted labels from the list: no KVM pool

    def test_it_builds_every_kind_and_only_builds(self):
        runs = "\n".join(s.get("run", "") for s in self.jobs["build"]["steps"])
        for cmd in ("make image BOARD=${{ matrix.board }}", "make cloud-image CLOUD=${{ matrix.cloud }}", "make jetson-layer"):
            self.assertIn(cmd, runs)
        kinds = {s.get("if") for s in self.jobs["build"]["steps"] if "make " in s.get("run", "")}
        self.assertEqual(kinds, {"matrix.kind == 'image'", "matrix.kind == 'cloud'", "matrix.kind == 'jetson'"})
        # No test suite, no signing, no release: tier 2 is built, never judged or shipped here.
        self.assertNotRegex(self.code, r"make (battery|fixtures|firstboot|cloud-test|installer-test|secureboot-test|rollback|powercut|bootlock)\b")
        self.assertNotIn("battery.yml", self.code)
        self.assertNotIn("secrets.", self.code)
        self.assertNotIn("environment:", self.code)
        self.assertNotRegex(self.code, r"gh release|rauc sign|tuf-repo|cosign|gpg ")

    def test_the_shared_build_cache_is_read_never_written(self):
        runs = "\n".join(s.get("run", "") for s in self.jobs["build"]["steps"])
        builds = re.findall(r"sh os/rootfs/buildx-cache\.sh [^\n]+?( --read-only)? -- docker buildx build", runs)
        self.assertEqual(builds, [" --read-only", " --read-only"])
        self.assertNotIn("BUILDX_CACHE_WRITE", self.code)

    def test_an_image_is_kept_only_for_one_board_asked_for_by_hand(self):
        ups = [s for s in self.jobs["build"]["steps"] if str(s.get("uses", "")).startswith("actions/upload-artifact@")]
        self.assertEqual(len(ups), 1)
        self.assertEqual(ups[0]["if"], "github.event_name == 'workflow_dispatch' && inputs.board != 'all'")
        self.assertEqual(ups[0]["with"]["name"], "tier2-${{ matrix.board }}")

    def test_a_red_weekly_run_opens_or_updates_one_issue_and_nothing_else_may_write(self):
        self.assertEqual(self.wf["permissions"], {"contents": "read"})
        for name in ("plan", "build"):
            self.assertNotIn("permissions", self.jobs[name], name)
        rep = self.jobs["report"]
        self.assertEqual(rep["permissions"], {"contents": "read", "actions": "read", "issues": "write"})
        self.assertIn("github.event_name == 'schedule'", rep["if"])
        self.assertIn("needs.build.result != 'success'", rep["if"])
        run = rep["steps"][0]["run"]
        self.assertIn("gh issue comment", run)
        self.assertIn("gh issue create", run)
        self.assertIn("boards-weekly: a tier 2 board does not build", rep["steps"][0]["env"]["TITLE"])

    def test_actions_are_pinned_and_forks_do_not_run_it(self):
        for job in self.jobs.values():
            for s in job.get("steps", [job]):                    # a job without steps calls a workflow
                if "uses" in s and not s["uses"].startswith("./.github/"):   # this commit's own files
                    self.assertRegex(s["uses"], r"@[0-9a-f]{40}$", s["uses"])
        for name in ("plan", "place-inputs"):
            self.assertIn("github.repository == 'onemindos/ONEMINDOS'", self.jobs[name]["if"])


if __name__ == "__main__":
    unittest.main()
