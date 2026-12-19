# SPDX-License-Identifier: Apache-2.0
"""Exercise the real publication and consumption helpers with small on-disk fixtures."""
import hashlib
import io
import json
import os
import re
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "test" / "qemu" / "built-once.sh"
ENV = {"GITHUB_RUN_ID": "1234", "GITHUB_SHA": "b" * 40}


class BuiltOnce(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.download = self.tmp / "download"
        self.download.mkdir()

    def sh(self, *args, check=True, env=None, cwd=None):
        proc = subprocess.run(["sh", str(SCRIPT), *args], cwd=cwd or self.tmp, capture_output=True, text=True,
                              env=os.environ | ENV | (env or {}))
        if check:
            self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc

    def fixture_files(self, kind):
        files = {"disk.img": b"disk", "bundles.img": b"bundle"}
        if kind != "fixtures-grub":
            files["db.crt"] = b"public cert"
        if kind != "secureboot-image":
            route = "efi" if kind == "fixtures-uki" else "grub"
            files["dev-ca.cert.pem"] = b"public CA"
            files["boot-route"] = f"{route}\n".encode()
            bundles = {"bad-boot.raucb": {}} if route == "grub" else {}
            files["t0.json"] = json.dumps({"test": "T0", "board": "x86_64-efi", "route": route, "bundles": bundles}).encode()
        covered = {"disk.img", "bundles.img", "dev-ca.cert.pem", "db.crt"}
        files["SHA256SUMS"] = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n"
                                     for name, data in files.items() if name in covered).encode()
        files["build-origin.json"] = json.dumps({"run": ENV["GITHUB_RUN_ID"], "commit": ENV["GITHUB_SHA"],
                                                "kind": kind}).encode()
        return files

    def archive(self, kind="fixtures-uki", files=None, extra=None):
        name = "secureboot-image" if kind == "secureboot-image" else "fx-x86_64-efi"
        archive = self.download / f"{kind}.tar"
        with tarfile.open(archive, "w") as tar:
            top = tarfile.TarInfo(name)
            top.type = tarfile.DIRTYPE
            top.mode = 0o755
            tar.addfile(top)
            for file, data in (self.fixture_files(kind) if files is None else files).items():
                member = tarfile.TarInfo(f"{name}/{file}")
                member.size = len(data)
                tar.addfile(member, io.BytesIO(data))
            if extra:
                tar.addfile(extra)
        return hashlib.sha256(archive.read_bytes()).hexdigest()

    def install(self, sha, kind="fixtures-uki", **kwargs):
        return self.sh("install", kind, str(self.download), sha, **kwargs)

    def refuse(self, sha, error, **kwargs):
        result = self.install(sha, check=False, **kwargs)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(error, result.stderr)
        self.assertFalse((self.tmp / "out" / "fx-x86_64-efi").exists())

    def test_each_fixture_recipe_installs(self):
        for kind in ("fixtures-uki", "fixtures-grub", "secureboot-image"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as work:
                self.install(self.archive(kind), kind, cwd=work)
                path = Path(work) / "out" / ("secureboot-image" if kind == "secureboot-image" else "fx-x86_64-efi")
                self.assertEqual((path / "disk.img").read_bytes(), b"disk")
                self.assertEqual((path / "db.crt").exists(), kind != "fixtures-grub")

    def test_missing_archive_or_bad_sha_fails(self):
        self.refuse("0" * 64, "expected only")
        sha = self.archive()
        for bad in ("", "missing", "0" * 64):
            self.refuse(bad, "SHA-256")
        (self.download / "fixtures-uki.tar").write_bytes(b"changed archive")
        self.refuse(sha, "refusing")

    def test_cross_run_or_cross_commit_fails_with_valid_archive_digest(self):
        sha = self.archive()
        for env in ({"GITHUB_RUN_ID": "9876"}, {"GITHUB_SHA": "a" * 40}):
            self.refuse(sha, "recipe, commit or workflow run", env=env)

    def test_wrong_route_or_fixture_limit_fails(self):
        files = self.fixture_files("fixtures-uki")
        files["boot-route"] = b"grub\n"
        self.refuse(self.archive(files=files), "incompatible")
        files = self.fixture_files("fixtures-uki")
        t0 = json.loads(files["t0.json"])
        t0["bundles"]["bad-boot.raucb"] = {}
        files["t0.json"] = json.dumps(t0).encode()
        self.refuse(self.archive(files=files), "incompatible")

    def test_wrong_inner_checksum_and_missing_entries_fail(self):
        files = self.fixture_files("fixtures-uki")
        files["bundles.img"] = b"changed bundles"
        self.refuse(self.archive(files=files), "checksum mismatch")
        files["SHA256SUMS"] = b""
        self.refuse(self.archive(files=files), "missing checksums")

    def test_unsafe_missing_or_duplicate_members_fail(self):
        for name in ("other", "fx-x86_64-efi/../escape", "fx-x86_64-efi/disk.img"):
            self.refuse(self.archive(extra=tarfile.TarInfo(name)), "unexpected archive member")
        files = self.fixture_files("fixtures-uki")
        del files["disk.img"]
        self.refuse(self.archive(files=files), "missing members")
        link = tarfile.TarInfo("fx-x86_64-efi/disk.img")
        for kind in (tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE):
            link.type = kind
            link.linkname = "../../outside"
            self.refuse(self.archive(files=files, extra=link), "unexpected archive member")

    def test_manifest_cannot_read_arbitrary_file(self):
        files = self.fixture_files("fixtures-uki")
        files["SHA256SUMS"] = b"0" * 64 + b"  ../outside\n"
        self.refuse(self.archive(files=files), "unexpected or duplicate checksum entry")

    def test_rootfs_requires_exact_regular_name_and_fresh_destination(self):
        valid = self.download / "rootfs-debian-x86_64-efi.tar"
        target = self.tmp / "elsewhere"
        target.write_bytes(b"rootfs")
        sha = hashlib.sha256(target.read_bytes()).hexdigest()
        valid.symlink_to(target)
        result = self.install(sha, "rootfs-x86_64-efi", check=False)
        self.assertIn("not a regular file", result.stderr)
        valid.unlink()
        valid.write_bytes(target.read_bytes())
        self.install(sha, "rootfs-x86_64-efi")
        out = self.tmp / "out" / valid.name
        valid.write_bytes(target.read_bytes())
        result = self.install(sha, "rootfs-x86_64-efi", check=False)
        self.assertIn("refusing to overwrite", result.stderr)
        self.assertEqual(out.read_bytes(), target.read_bytes())
        self.assertIn("expected only", self.install(sha, "rootfs-arm64-efi", check=False).stderr)

    @unittest.skipUnless("GNU tar" in subprocess.check_output(["tar", "--version"], text=True), "needs GNU tar")
    def test_real_publisher_preserves_sparse_disk_and_checks_build_sums(self):
        for kind in ("fixtures-uki", "fixtures-grub", "secureboot-image"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as build, tempfile.TemporaryDirectory() as consumer:
                name = "secureboot-image" if kind == "secureboot-image" else "fx-x86_64-efi"
                fx = Path(build) / "out" / name
                fx.mkdir(parents=True)
                files = self.fixture_files(kind)
                del files["build-origin.json"]
                files.pop("SHA256SUMS")
                for file, data in files.items():
                    (fx / file).write_bytes(data)
                with (fx / "disk.img").open("r+b") as disk:
                    disk.seek(16 * 1024 * 1024)
                    disk.write(b"DATA")
                if kind != "secureboot-image":
                    (fx / "SHA256SUMS").write_text("".join(
                        f"{hashlib.sha256((fx / f).read_bytes()).hexdigest()}  {f}\n"
                        for f in sorted(files.keys() & {"disk.img", "bundles.img", "dev-ca.cert.pem", "db.crt"})))
                archive = self.download / f"{kind}.tar"
                result = self.sh("pack", kind, str(archive), cwd=build)
                sha = result.stdout.strip().split("=", 1)[1]
                self.assertLess(archive.stat().st_size, 1024 * 1024)
                self.install(sha, kind, cwd=consumer)
                disk = Path(consumer) / "out" / name / "disk.img"
                self.assertEqual(disk.read_bytes(), (fx / "disk.img").read_bytes())
                self.assertLess(disk.stat().st_blocks * 512, 1024 * 1024)
                self.assertFalse(archive.exists())


class WorkflowBuildOnce(unittest.TestCase):
    def test_image_consumers_require_the_right_producer(self):
        import yaml

        path = ROOT / ".github" / "workflows" / "image.yml"
        workflow = yaml.safe_load(path.read_text())
        jobs = workflow["jobs"]
        self.assertEqual(workflow["env"]["REQUIRE_PREBUILT"], "1")
        expected = {
            "build-fixtures": {"rootfs-x86_64-efi": "build-rootfs"},
            "build-fixtures-grub": {"rootfs-x86_64-efi": "build-rootfs"},
            "build-secureboot-image": {"rootfs-x86_64-efi": "build-rootfs"},
            "dataenc": {"rootfs-x86_64-efi": "build-rootfs"},
            "image": {"rootfs-x86_64-efi": "build-rootfs", "rootfs-arm64-efi": "build-rootfs-arm64"},
            "installer": {"rootfs-x86_64-efi": "build-rootfs"},
            "smoke": {"rootfs-x86_64-efi": "build-rootfs", "fixtures-uki": "build-fixtures",
                      "fixtures-grub": "build-fixtures-grub"},
        }
        for job, builds in expected.items():
            needs = jobs[job]["needs"]
            needs = [needs] if isinstance(needs, str) else needs
            steps = [s["with"] for s in jobs[job]["steps"] if s.get("uses") == "./test/qemu/fetch-build"]
            self.assertEqual(steps, [
                {"kind": kind, "artifact-id": f"${{{{ needs.{producer}.outputs.artifact_id }}}}",
                 "sha256": f"${{{{ needs.{producer}.outputs.sha256 }}}}"}
                for kind, producer in builds.items()
            ], job)
            self.assertTrue(set(builds.values()) <= set(needs), job)
        root_builds = [(name, step.get("if")) for name, job in jobs.items() for step in job.get("steps", [])
                       if "--target rootfs" in step.get("run", "")]
        self.assertEqual(root_builds, [("build-rootfs", None), ("build-rootfs-arm64", None),
                                       ("image", "matrix.board == 'rpi5'")])
        for producer in {producer for builds in expected.values() for producer in builds.values()} | {"build-secureboot-image"}:
            output = jobs[producer]["outputs"]
            self.assertEqual(output["artifact_id"], "${{ steps.upload.outputs.artifact-id }}")
            upload = next(s for s in jobs[producer]["steps"] if s.get("id") == "upload")
            self.assertTrue(upload["with"]["name"].endswith("-${{ github.run_attempt }}"))
            self.assertEqual(upload["with"]["if-no-files-found"], "error")

    def test_download_supplies_single_id_and_no_cross_run_credentials(self):
        import yaml

        action = yaml.safe_load((ROOT / "test/qemu/fetch-build/action.yml").read_text())
        steps = {st["id"]: st for st in action["runs"]["steps"] if "id" in st}
        stage = steps["staging"]
        for n, folder in ((1, "staging"), (2, "staging-2"), (3, "staging-3")):
            download, install = steps[f"download-{n}"], steps[f"check-{n}"]
            self.assertEqual(set(download["with"]), {"artifact-ids", "path", "merge-multiple"})
            self.assertEqual(download["with"]["artifact-ids"], "${{ inputs.artifact-id }}")
            self.assertEqual(download["with"]["path"], f"${{{{ steps.{folder}.outputs.path }}}}")
            self.assertEqual(install["env"]["STAGING"], download["with"]["path"])
        with tempfile.TemporaryDirectory() as tmp:
            inputs = {"GITHUB_OUTPUT": str(Path(tmp) / "output"), "SHA": "b" * 64}
            for id_, status in (("", 1), ("12,13", 1), ("3x", 1), ("456", 0)):
                result = subprocess.run(["bash", "-e", "-c", stage["run"]], cwd=tmp, capture_output=True, text=True,
                                        env=os.environ | inputs | {"ARTIFACT_ID": id_})
                self.assertEqual(result.returncode, status, result.stderr)
            stage_dir = Path((Path(tmp) / "output").read_text().strip().removeprefix("path="))
            self.assertTrue(stage_dir.is_dir())

    def fetch_steps(self):
        import yaml

        return yaml.safe_load((ROOT / "test/qemu/fetch-build/action.yml").read_text())["runs"]["steps"]

    def test_fetch_retries_three_times_each_into_a_fresh_folder_with_the_same_check(self):
        # Run 50227041417: download-artifact ended success on two truncated downloads; only the SHA-256 check caught
        # them. Every attempt downloads into its own new mktemp folder and runs the unchanged install check.
        steps = self.fetch_steps()
        ids = [st.get("id") for st in steps]
        mktemp = 'echo "path=$(mktemp -d "$PWD/.built-once.XXXXXXXX")" >> "$GITHUB_OUTPUT"'
        check = 'sh test/qemu/built-once.sh install "$KIND" "$STAGING" "$SHA"'
        folders = ("staging", "staging-2", "staging-3")
        for n, folder in enumerate(folders, 1):
            with self.subTest(attempt=n):
                stage, download, install = (steps[ids.index(i)] for i in (folder, f"download-{n}", f"check-{n}"))
                self.assertIn(mktemp, stage["run"])
                self.assertTrue(ids.index(folder) < ids.index(f"download-{n}") < ids.index(f"check-{n}"))
                self.assertTrue(download["uses"].startswith("actions/download-artifact@"))
                self.assertEqual(download["with"]["path"], f"${{{{ steps.{folder}.outputs.path }}}}")
                self.assertEqual(install["run"], check)
                self.assertEqual(install["env"], {"KIND": "${{ inputs.kind }}", "SHA": "${{ inputs.sha256 }}",
                                                  "STAGING": f"${{{{ steps.{folder}.outputs.path }}}}"})
                self.assertIs(download.get("continue-on-error"), True)
                self.assertIs(install.get("continue-on-error"), True)
                cond = None if n == 1 else f"steps.check-{n - 1}.outcome == 'failure'"
                for st in (download, install) + ((stage,) if n > 1 else ()):
                    self.assertEqual(st.get("if"), cond)
                logs = [st for st in steps if f"attempt {n} of 3" in st.get("run", "")]
                self.assertEqual(len(logs), 1)
        self.assertEqual(sum(1 for st in steps if "download-artifact" in st.get("uses", "")), 3)
        self.assertEqual(sum(1 for st in steps if st.get("run") == check), 3)
        self.assertNotIn("staging-4", ids)
        self.assertFalse(any(word in st.get("run", "") for st in steps for word in ("rm ", "rmdir", "unlink")))

    def simulate_fetch(self, outcomes):
        """Walk the action's steps the way the runner does: an `if` on a previous check outcome decides whether a
        step runs; `outcomes` gives each check's result in turn. Returns (checks run, folders made, final status)."""
        steps = self.fetch_steps()
        results, made, ran = {}, [], []
        tries = iter(outcomes)
        for st in steps[:-1]:
            cond = st.get("if")
            if cond:
                prev, want = re.fullmatch(r"steps\.(check-\d)\.outcome == '(\w+)'", cond).groups()
                if results.get(prev) != want:
                    continue
            sid = st.get("id", "")
            if sid.startswith("staging"):
                made.append(sid)
            if sid.startswith("check-"):
                results[sid] = next(tries)
                ran.append(sid)
        final = steps[-1]
        env = {"CHECKS": " ".join(results.get(f"check-{n}", "") for n in (1, 2, 3))}
        status = subprocess.run(["bash", "-e", "-c", final["run"]], capture_output=True, text=True,
                                env=os.environ | env).returncode
        return ran, made, status

    def test_fetch_stops_at_the_first_attempt_that_passes(self):
        self.assertEqual(self.simulate_fetch(["success"]), (["check-1"], ["staging"], 0))
        self.assertEqual(self.simulate_fetch(["failure", "success"]),
                         (["check-1", "check-2"], ["staging", "staging-2"], 0))
        self.assertEqual(self.simulate_fetch(["failure", "failure", "success"]),
                         (["check-1", "check-2", "check-3"], ["staging", "staging-2", "staging-3"], 0))

    def test_fetch_fails_when_all_three_attempts_fail_the_check(self):
        ran, made, status = self.simulate_fetch(["failure", "failure", "failure"])
        self.assertEqual((ran, made), (["check-1", "check-2", "check-3"], ["staging", "staging-2", "staging-3"]))
        self.assertNotEqual(status, 0)

    HEAVY = ("build-rootfs", "build-fixtures", "build-fixtures-grub", "build-secureboot-image", "image", "installer",
             "smoke", "battery", "battery-secureboot", "dataenc")

    def test_at_most_four_heavy_jobs_can_run_at_once(self):
        # R530 CAP (run 50261988188: six heavy jobs at once starved the R530's disks). Two jobs can overlap unless
        # one (transitively) needs the other, so the most that can ever run at once is the heaviest set of jobs none
        # of which needs another; a matrix job counts as its max-parallel. This holds whatever each job takes.
        import itertools

        import yaml

        jobs = yaml.safe_load((ROOT / ".github" / "workflows" / "image.yml").read_text())["jobs"]

        def needs(name):
            n = jobs[name].get("needs", [])
            return [n] if isinstance(n, str) else n

        def before(name, seen=None):
            seen = set() if seen is None else seen
            for n in needs(name):
                if n not in seen:
                    seen.add(n)
                    before(n, seen)
            return seen

        weight = {}
        for name in self.HEAVY:
            strategy = jobs[name].get("strategy") or {}
            if name == "image":
                weight[name] = 1   # one R530 entry (x86_64-efi); the arm64 and rpi5 entries run hosted
            elif "matrix" in strategy:
                self.assertIn("max-parallel", strategy, f"{name}: a heavy matrix needs max-parallel")
                # HOSTED (image.yml, 2026-12-19): `${{ needs.scope.outputs.r530 == 'true' && R || H }}`; the CAP is
                # about the R530, so the R530 value R counts here.
                m = re.fullmatch(r"\$\{\{ needs\.scope\.outputs\.r530 == 'true' && (\d+) \|\| (\d+) \}\}",
                                 str(strategy["max-parallel"]))
                self.assertTrue(m, f"{name}: max-parallel must follow the route: {strategy['max-parallel']}")
                weight[name] = int(m.group(1))
            else:
                weight[name] = 1
        order = {name: before(name) for name in self.HEAVY}
        worst = max(sum(weight[n] for n in group)
                    for r in range(1, len(self.HEAVY) + 1) for group in itertools.combinations(self.HEAVY, r)
                    if not any(a in order[b] for a in group for b in group))
        self.assertEqual(worst, 4)
        self.assertEqual({n: weight[n] for n in ("smoke", "battery", "battery-secureboot")},
                         {"smoke": 2, "battery": 1, "battery-secureboot": 1})
        # The lanes: nothing waits for the smoke but its gate, and every heavy job comes after the rootfs build.
        for name in self.HEAVY[1:]:
            self.assertIn("build-rootfs", order[name], name)
        self.assertEqual([n for n, j in jobs.items() if "smoke" in needs(n)], ["smoke-gate"])

    def test_build_jobs_have_room_for_their_loaded_r530_time(self):
        # A timeout only catches a hang, so it must sit above the slowest real pass. Measured on the R530 under the
        # real concurrency (run 50188766375; GRUB from its 6-of-8 bundle progress, dataenc from its per-boot times,
        # the Secure Boot image from the 2-HDD pool's 2.6x slowdown): loaded minutes per job, and each limit keeps
        # at least half as much again. 90 and 120 cancelled all three while their work was still passing.
        import yaml

        jobs = yaml.safe_load((ROOT / ".github" / "workflows" / "image.yml").read_text())["jobs"]
        # Run 50261988188 (six heavy jobs at once): fixtures 131 min, GRUB fixtures about 185 (stopped in its upload).
        loaded = {"build-fixtures": 131, "build-fixtures-grub": 185, "build-secureboot-image": 100, "dataenc": 175}
        for job, minutes in loaded.items():
            with self.subTest(job=job):
                self.assertGreaterEqual(jobs[job]["timeout-minutes"], minutes * 3 // 2)
                self.assertLessEqual(jobs[job]["timeout-minutes"], 360)   # a GitHub-hosted job (the fallback) stops at 360

    def test_make_consumers_fail_before_their_fallback_build(self):
        # These targets begin with the input check. No tools target, Docker or VM is reached.
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            output = Path(tmp).relative_to(ROOT)
            for target in ("battery", "firstboot", "firewall", "bootlock", "rollback", "powercut",
                           "dataenc", "secureboot-test", "ukiflows-test", "rescue-test"):
                with self.subTest(target=target):
                    result = subprocess.run(["make", target, "REQUIRE_PREBUILT=1", f"OUT={output}"],
                                            cwd=ROOT, capture_output=True, text=True)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Missing required build input", result.stderr)
