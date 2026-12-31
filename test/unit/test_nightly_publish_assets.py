# SPDX-License-Identifier: Apache-2.0
"""The security nightly's publish job passes every asset name once (release preflight, 2026-12-07).

GitHub refuses a second asset with the same name on one release (422 already_exists), and the publish job pushes the
tag before it creates the release, so a duplicate name fails the first signed release half-way. The tuf job's meta/
copy and the publish job's `gh release create` are run here exactly as written in the workflow, on a TUF repo laid out
the way os/update/tuf-repo.py build leaves it (targets copied next to the metadata; the SBOM and CVE report end in
.json), with a stand-in gh that refuses a repeated name and a missing file.

Run: python3 -I -m unittest discover -s test/unit -p 'test_nightly_publish_assets.py' (needs PyYAML).
"""
import fnmatch
import importlib.util
import json
import os
import re
import stat
import subprocess
import tempfile
import textwrap
import unittest

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NIGHTLY = os.path.join(ROOT, ".github", "workflows", "security-nightly.yml")
V = "0.1.20261207083805"
# Tier 1 (founder, 2026-12-08): the one board the nightly builds, gates on and publishes; its installer stick is
# attached after publishing. Every other board is tier 2 (boards-weekly.yml: built weekly and on demand, never a
# release gate). test_the_nightly_builds_exactly_these_boards holds the workflow to this list.
BOARDS = ("x86_64-efi",)
TIER2_BOARDS = ("vm", "vm-do", "cloud", "cloud-aws", "cloud-azure", "cloud-gcp", "cloud-hetzner",
                "cloud-proxmox", "rpi5", "jetson-orin", "x86_64-efi-nvidia", "x86_64-efi-rt")
# Built and tested with every release run, in jobs no x86 job waits for (WO-22): class Arm64NeverHoldsBackX86.
_spec = importlib.util.spec_from_file_location("ci_tier2_boards", os.path.join(ROOT, "scripts", "ci-tier2-boards.py"))
_t2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_t2)
RELEASED_APART = _t2.RELEASED_APART

GH = textwrap.dedent("""\
    #!/bin/sh
    # stand-in gh: `release create <tag> ...` checks the asset arguments like GitHub would
    [ "$1 $2" = "release create" ] || { echo "unexpected: gh $*" >&2; exit 1; }
    shift 3; seen=" "; skip=
    for a in "$@"; do
      if [ -n "$skip" ]; then skip=; continue; fi
      case "$a" in -R|--title|--notes) skip=1; continue ;; -*) continue ;; esac
      [ -e "$a" ] || { echo "no such file: $a" >&2; exit 1; }
      n=$(basename "$a")
      case "$seen" in *" $n "*) echo "HTTP 422: already_exists: $n" >&2; exit 1 ;; esac
      seen="$seen$n "; echo "$n" >> "$ASSETS"
    done
    """)


def run_lines(job, marker):
    """The lines of the run: block of `job`'s step that holds `marker`, from that line on."""
    for s in job["steps"]:
        run = s.get("run", "")
        if marker in run:
            return run[run.index(marker):]
    raise AssertionError(f"no step runs {marker!r}")


class PublishAssets(unittest.TestCase):
    def setUp(self):
        with open(NIGHTLY, encoding="utf-8") as f:
            self.jobs = yaml.safe_load(f)["jobs"]
        self.d = tempfile.mkdtemp()
        self.addCleanup(subprocess.run, ["rm", "-rf", self.d])
        os.makedirs(os.path.join(self.d, "repo"))
        os.makedirs(os.path.join(self.d, "rel"))
        os.makedirs(os.path.join(self.d, "bin"))
        put = lambda rel, name: open(os.path.join(self.d, rel, name), "w").write("x")
        for name in ("1.root.json", "root.json", "targets.json", "snapshot.json", "timestamp.json"):
            put("repo", name)
        for b in BOARDS:
            base = f"onemind-{b}-{V}"
            for ext in ("raucb", "spdx.json", "cve-report.json"):        # what tuf-repo.py build copies into repo/
                put("repo", f"{base}.{ext}")
            for ext in ("raucb", "spdx.json", "cve-report.json", "vex.json", "gate.json", "packages.txt",
                        "debsecan.txt", "licences.json"):
                put("rel", f"{base}.{ext}")
            put("rel", f"release-{b}.json")
        gh = os.path.join(self.d, "bin", "gh")
        open(gh, "w").write(GH)
        os.chmod(gh, os.stat(gh).st_mode | stat.S_IEXEC)

    def sh(self, script):
        env = dict(os.environ, PATH=os.path.join(self.d, "bin") + os.pathsep + os.environ["PATH"],
                   ASSETS=os.path.join(self.d, "assets.txt"), CHANNEL="security", VERSION=V,
                   SNAPSHOT="20261207T083805Z", GITHUB_REPOSITORY="onemindos/ONEMINDOS")
        return subprocess.run(["bash", "-euo", "pipefail", "-c", script], cwd=self.d, env=env,
                              capture_output=True, text=True)

    def test_meta_holds_only_the_tuf_metadata(self):
        r = self.sh(run_lines(self.jobs["tuf"], "mkdir -p meta"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(os.listdir(os.path.join(self.d, "meta"))),
                         ["1.root.json", "root.json", "snapshot.json", "targets.json", "timestamp.json"])

    def test_the_build_release_names_every_asset_once(self):
        r = self.sh(run_lines(self.jobs["tuf"], "mkdir -p meta"))
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.sh(run_lines(self.jobs["publish"], "cd rel"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        names = open(os.path.join(self.d, "assets.txt")).read().split()
        self.assertEqual(len(names), len(set(names)))
        for b in BOARDS:
            for ext in ("raucb", "spdx.json", "cve-report.json", "debsecan.txt", "licences.json"):
                self.assertIn(f"onemind-{b}-{V}.{ext}", names)
        for name in ("root.json", "1.root.json", "targets.json", "snapshot.json", "timestamp.json"):
            self.assertIn(name, names)


    def test_the_nightly_builds_exactly_these_boards(self):
        # check and build walk the same boards; what is built is what is scanned, bundled and published.
        boards = [row["board"] for row in self.jobs["build"]["strategy"]["matrix"]["include"]]
        self.assertEqual(sorted(boards), sorted(BOARDS))
        # The check is steps of first-checks (WO-143): each step that names a board names this one.
        steps = self.jobs["first-checks"]["steps"]
        self.assertEqual([s["env"]["BOARD"] for s in steps if "BOARD" in s.get("env", {})], ["x86_64-efi"] * 2)
        self.assertEqual([s["with"]["name"] for s in steps if "upload-artifact" in s.get("uses", "")],
                         ["packages-" + b for b in BOARDS])
        with open(NIGHTLY, encoding="utf-8") as f:
            code = "\n".join(line for line in f.read().splitlines() if not line.lstrip().startswith("#"))
        for board in TIER2_BOARDS:
            self.assertNotRegex(code, rf"(?<![\w-]){re.escape(board)}(?![\w-])", f"{board} is named outside a comment")

    def test_every_published_board_has_a_battery_that_gates_publishing(self):
        # Every board the nightly publishes has a battery, and that battery must pass before tuf (and so publish)
        # can start. The only other batteries are those of the boards released apart, and no job waits for one of them.
        batteries = sorted(n for n in self.jobs if n.startswith("battery-"))
        self.assertEqual(batteries, sorted("battery-" + b for b in BOARDS + RELEASED_APART))
        for name in ("battery-" + b for b in BOARDS):
            self.assertIn(name, self.jobs["tuf"]["needs"])
            self.assertEqual(self.jobs[name]["with"]["board"], name[len("battery-"):])
            self.assertEqual(self.jobs[name]["with"]["upto"], "T5")
        self.assertIn("tuf", self.jobs["publish"]["needs"])


class Arm64NeverHoldsBackX86(unittest.TestCase):
    """WO-22: ARM64 is built, scanned and tested with every release run, and a fault on it never stops x86."""

    def setUp(self):
        with open(NIGHTLY, encoding="utf-8") as f:
            self.jobs = yaml.safe_load(f)["jobs"]
        self.arm = {n: j for n, j in self.jobs.items() if "arm64" in n}

    def waits_for(self, job):
        """Every job `job` waits for, directly or through other jobs."""
        seen, todo = set(), [job]
        while todo:
            needs = self.jobs[todo.pop()].get("needs", [])
            for n in [needs] if isinstance(needs, str) else needs:
                if n not in seen:
                    seen.add(n)
                    todo.append(n)
        return seen

    def test_no_arm64_job_is_on_the_way_to_publishing(self):
        for end in ("publish", "installer-attach"):
            way = self.waits_for(end)
            self.assertLessEqual({"tuf", "build", "bundle-x86_64-efi", "battery-x86_64-efi", "decide"}, way, end)
            self.assertEqual([n for n in way if "arm64" in n], [], end)

    def test_nothing_at_all_waits_for_an_arm64_job(self):
        for job in self.jobs:
            self.assertEqual([n for n in self.waits_for(job) if "arm64" in n], [], job)
        for name, job in self.arm.items():       # they start as soon as the run knows it rebuilds, like the x86 ones
            self.assertEqual((job["needs"], job["if"]), (["decide", "place-inputs"], "needs.decide.outputs.rebuild == 'true'"), name)

    def test_every_board_released_apart_has_a_build_and_a_battery(self):
        self.assertEqual(RELEASED_APART, ("arm64-efi",))
        self.assertEqual(sorted(self.arm), sorted(k + b for b in RELEASED_APART for k in ("battery-", "build-")))
        for board in RELEASED_APART:
            runner = next(r["runner"] for r in _t2.TIER2 if r["board"] == board)
            build, battery = self.jobs["build-" + board], self.jobs["battery-" + board]
            self.assertEqual((build["env"]["BOARD"], build["runs-on"], build["timeout-minutes"]), (board, runner, 60))
            self.assertEqual(battery["uses"], "./.github/workflows/battery.yml")
            self.assertEqual(battery["with"], {"board": board, "upto": "T1", "firstboot": True, "runner": runner,
                                               "snapshot": "${{ needs.decide.outputs.snapshot }}",
                                               "places_id": "${{ needs.place-inputs.outputs.artifact_id }}"})

    def test_the_arm64_jobs_hold_no_key_and_write_nothing(self):
        for name, job in self.arm.items():
            self.assertNotIn("environment", job, name)
            self.assertNotRegex(json.dumps(job), r"secrets\b|KEYDIR|PUBLISH|github\.token|gh release", name)
        self.assertEqual(self.jobs["build-arm64-efi"]["permissions"], {"contents": "read"})
        self.assertNotIn("permissions", self.jobs["battery-arm64-efi"])       # the workflow's own: contents: read
        assemble = self.jobs["build-arm64-efi"]["steps"][-2]["run"]
        self.assertIn("/src/os/update/build-release.sh /rel", assemble)
        self.assertIn("""grep -q '"dry_run": true' "rel/release-$BOARD.json" ||""", assemble)
        self.assertIn('scripts/release/asset-size.sh "rel/onemind-$BOARD-$VERSION.raucb"', assemble)

    def test_no_arm64_artifact_is_picked_up_by_tuf_or_publish(self):
        uploads = [s["with"]["name"] for j in self.arm.values() for s in j.get("steps", ())
                   if s.get("uses", "").startswith("actions/upload-artifact@")]
        self.assertEqual(uploads, ["arm64-efi-bundle"])
        with open(os.path.join(ROOT, ".github", "workflows", "battery.yml"), encoding="utf-8") as f:
            uploads += [s["with"]["name"] for s in yaml.safe_load(f)["jobs"]["battery"]["steps"]
                        if s.get("uses", "").startswith("actions/upload-artifact@")]
        self.assertGreater(len(uploads), 1)
        taken = {s["with"].get("pattern") or s["with"]["name"] for n, j in self.jobs.items() if n not in self.arm
                 for s in j.get("steps", ()) if s.get("uses", "").startswith("actions/download-artifact@")}
        self.assertIn("release-*", taken)
        for name in uploads:
            self.assertEqual([p for p in taken if fnmatch.fnmatch(name, p)], [], name)

    def test_arm64_is_built_and_scanned_like_x86(self):
        # Two copies of the same steps: a change to one that forgets the other fails here.
        def steps(job):
            return {s["name"]: s for s in self.jobs[job]["steps"] if "name" in s}
        x86, arm = steps("build"), steps("build-arm64-efi")
        # x86 builds its rootfs in build-rootfs and its tools image in build (WO-142); ARM64 runs both commands in one step.
        rootfs = steps("build-rootfs")["Build rootfs"]["run"].replace("out/rootfs-debian-$BOARD.tar", "out/rootfs.tar")
        move, tools = x86["Build tools image"]["run"].split("\n", 1)
        self.assertEqual(move, "mv out/rootfs-debian-x86_64-efi.tar out/rootfs.tar")
        x86["Build rootfs and tools image"] = {"name": "Build rootfs and tools image", "run": rootfs + tools,
                                               "env": steps("build-rootfs")["Build rootfs"]["env"]}
        for name in ("Free disk space", "Apply the security snapshot (generated change)", "Build rootfs and tools image",
                     "Scan (check, VEX, SBOM, Trivy, ClamAV) and gate"):
            self.assertEqual(arm[name], {**x86[name], "run": x86[name]["run"].replace("${{ matrix.runner }}",
                                                                                         "ubuntu-24.04-arm")}, name)


if __name__ == "__main__":
    unittest.main()
