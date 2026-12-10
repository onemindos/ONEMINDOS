# SPDX-License-Identifier: Apache-2.0
"""The security nightly's publish job passes every asset name once (release preflight, 2026-12-07).

GitHub refuses a second asset with the same name on one release (422 already_exists), and the publish job pushes the
tag before it creates the release, so a duplicate name fails the first signed release half-way. The tuf job's meta/
copy and the publish job's `gh release create` are run here exactly as written in the workflow, on a TUF repo laid out
the way os/update/tuf-repo.py build leaves it (targets copied next to the metadata; the SBOM and CVE report end in
.json), with a stand-in gh that refuses a repeated name and a missing file.

Run: python3 -I -m unittest discover -s test/unit -p 'test_nightly_publish_assets.py' (needs PyYAML).
"""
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
TIER2_BOARDS = ("arm64-efi", "vm", "vm-do", "cloud", "cloud-aws", "cloud-azure", "cloud-gcp", "cloud-hetzner",
                "cloud-proxmox", "rpi5", "jetson-orin", "x86_64-efi-nvidia", "x86_64-efi-rt")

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

    def test_external_release_publishes_receipts_and_requires_public_readback(self):
        for b in BOARDS:
            open(os.path.join(self.d, "rel", f"onemind-{b}-{V}.raucb.sha256"), "w").close()
        run = self.sh(run_lines(self.jobs["tuf"], "mkdir -p meta"))
        self.assertEqual(run.returncode, 0, run.stderr)
        run = self.sh("DISTRIBUTION=external\n" + run_lines(self.jobs["publish"], "cd rel"))
        self.assertEqual(run.returncode, 0, run.stderr)
        with open(os.path.join(self.d, "assets.txt")) as f:
            names = f.read().splitlines()
        self.assertFalse(any(n.endswith(".raucb") for n in names))
        self.assertEqual(len([n for n in names if n.endswith(".raucb.sha256")]), len(BOARDS))
        self.assertIn("bundle-store", self.jobs["publish"]["needs"])
        self.assertIn("needs.bundle-store.result == 'success'", self.jobs["publish"]["if"])
        self.assertIn("refs/heads/main", self.jobs["bundle-store"]["if"])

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
        for job in ("check", "build"):
            boards = [row["board"] for row in self.jobs[job]["strategy"]["matrix"]["include"]]
            self.assertEqual(sorted(boards), sorted(BOARDS), job)
        with open(NIGHTLY, encoding="utf-8") as f:
            code = "\n".join(line for line in f.read().splitlines() if not line.lstrip().startswith("#"))
        for board in TIER2_BOARDS:
            self.assertNotRegex(code, rf"(?<![\w-]){re.escape(board)}(?![\w-])", f"{board} is named outside a comment")

    def test_every_published_board_has_a_battery_that_gates_publishing(self):
        # Every board the nightly publishes has a battery, and that battery must pass before tuf (and so publish)
        # can start. No tier 2 board has one here: it could then hold a release back.
        batteries = sorted(n for n in self.jobs if n.startswith("battery-"))
        self.assertEqual(batteries, sorted("battery-" + b for b in BOARDS))
        for name in batteries:
            self.assertIn(name, self.jobs["tuf"]["needs"])
            self.assertEqual(self.jobs[name]["with"]["board"], name[len("battery-"):])
            self.assertEqual(self.jobs[name]["with"]["upto"], "T5")
        self.assertIn("tuf", self.jobs["publish"]["needs"])


if __name__ == "__main__":
    unittest.main()
