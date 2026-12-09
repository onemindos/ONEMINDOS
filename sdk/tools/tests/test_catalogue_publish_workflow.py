# SPDX-License-Identifier: Apache-2.0
"""catalogue-publish.yml: plan -> one scan job per app -> build -> publish (signed) -> report. Replaces apps-rescan.yml;
every assertion of the old test_rescan_workflow.py is kept here, moved from "the publish job writes a PR" to "the
build job writes a signed catalogue release and nothing is committed". Runs the workflow's own "Build the release"
step against fixture artifacts (allow-list, regular-file check, newly failing, tool errors). All fixtures are local."""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
WORKFLOW = yaml.safe_load((ROOT / ".github/workflows/catalogue-publish.yml").read_text())
JOBS = WORKFLOW["jobs"]
BUILD = next(s["run"] for s in JOBS["build"]["steps"] if s.get("id") == "build")
DIGEST = "sha256:" + "ab" * 32
DEPLOYMENT = ("apiVersion: apps/v1\nkind: Deployment\nmetadata: {{name: web}}\nspec:\n  template:\n    spec:\n"
              "      containers:\n        - name: web\n          image: {image}\n")


def steps(job: str) -> list[dict]:
    return JOBS[job]["steps"]


class ShapeTests(unittest.TestCase):
    def test_matrix_runs_every_app_independently(self):
        job = JOBS["scan"]
        self.assertEqual(job["needs"], "plan")
        self.assertIs(job["strategy"]["fail-fast"], False)
        self.assertEqual(job["strategy"]["max-parallel"], 8)
        self.assertIn("fromJSON(needs.plan.outputs.apps)", job["strategy"]["matrix"]["app"])
        gate = next(s["run"] for s in job["steps"] if s.get("name") == "Scan the app")
        self.assertIn("--smoke", gate)
        self.assertIn("--tier ignore", gate)          # the nightly records; it never sets a tier any more
        self.assertNotIn("--tier write", gate)
        self.assertIn('rm -f "$app_path/scan.json"', gate)   # the committed record is never uploaded as tonight's

    def test_only_publish_can_write(self):
        self.assertEqual(WORKFLOW["permissions"], {"contents": "read"})
        for job in ("plan", "scan", "build", "report"):
            self.assertEqual(JOBS[job]["permissions"], {"contents": "read"}, job)
        self.assertEqual(JOBS["publish"]["permissions"], {"contents": "write"})
        self.assertEqual(JOBS["publish"]["environment"], "catalogue-signing")

    def test_writes_no_commit_branch_or_pull_request(self):
        for name, job in JOBS.items():
            for s in job["steps"]:
                run = s.get("run", "")
                for bad in ("git commit", "git push", "git checkout -B", "gh pr", "apply-scan", "prepare-rescan-branch"):
                    self.assertNotIn(bad, run, f"{name}: {s.get('name')}")
                self.assertNotRegex(run, r"\bgit add\b", f"{name}: {s.get('name')}")
                if s.get("uses", "").startswith("actions/checkout@"):
                    self.assertIs(s["with"]["persist-credentials"], False, name)
        writes = [ln.strip() for s in steps("publish") for ln in s.get("run", "").splitlines() if "gh release" in ln]
        self.assertTrue(writes)
        self.assertEqual({re.search(r"gh release (\w+)", w).group(1) for w in writes},
                         {"view", "download", "create", "upload"})          # release assets only

    def test_scans_and_builds_the_revision_it_planned(self):
        # Ported from "does not replace newer release content": entries and scans always come from one revision.
        # main: release/next is retired since 2026-12-04 and froze on 2026-11-29 (a stale catalogue otherwise).
        self.assertEqual(steps("plan")[0]["with"]["ref"], "main")
        for job in ("scan", "build"):
            self.assertEqual(steps(job)[0]["with"]["ref"], "${{ needs.plan.outputs.revision }}", job)
        plan = next(s["run"] for s in steps("plan") if s.get("id") == "ids")
        self.assertIn("grep -v '^system\\.'", plan)    # system apps ship in the OS image, not on the channel

    def test_runs_nightly_and_publishes_only_when_switched_on(self):
        on = WORKFLOW.get(True, WORKFLOW.get("on"))
        self.assertRegex(on["schedule"][0]["cron"], r"^\d+ \d+ \* \* \*$")
        self.assertIn("workflow_dispatch", on)
        self.assertIn("vars.ONEMIND_CATALOGUE_PUBLISH == 'true'", JOBS["publish"]["if"])
        self.assertIn("github.ref == 'refs/heads/main'", JOBS["publish"]["if"])   # N-17: a dispatch from a branch never signs
        sign = next(s for s in steps("publish") if s.get("name") == "Sign and verify the catalogue release")
        self.assertIn("tuf-repo.py catalog ", sign["run"])
        self.assertIn("tuf-repo.py verify ", sign["run"])
        self.assertTrue(all(v.startswith("${{ secrets.ONEMIND_CATALOGUE_TUF_") for k, v in sign["env"].items()
                            if k in ("TK", "SK", "XK")))
        upload = next(s["run"] for s in steps("publish") if s.get("name", "").startswith("Publish"))
        self.assertTrue(upload.rstrip().endswith("out/channel/timestamp.json"))   # timestamp last

    def test_report_alerts_and_fails_on_tool_errors(self):
        self.assertEqual(JOBS["report"]["needs"], ["build", "publish"])
        names = [s["name"] for s in steps("report")]
        self.assertEqual(names, ["Alert on newly failing apps (ntfy)", "Fail on tool errors"])


class BuildTests(unittest.TestCase):
    def build(self, apps: dict[str, dict], *, previous: dict | None = None, trust: str | None = None,
              kev: dict | None = None, vex: dict[str, object] | None = None):
        """apps: id -> {status, scan, image, extra, link, cosign, pin, archs}; trust: the trusted_root.json the
        fetch step left; kev and vex: the KEV list and VEX mirror. Returns (outputs, exit code, stderr, out dir)."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        tools = root / "sdk/tools"
        shutil.copytree(ROOT / "sdk/tools/applib", tools / "applib", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copyfile(ROOT / "sdk/tools/catalogue-build", tools / "catalogue-build")
        results = root / "tmp" / "results"
        for id_, spec in apps.items():
            app_dir = root / ("apps/_system" if id_.startswith("system.") else "apps") / id_.removeprefix("system.")
            (app_dir / "manifests").mkdir(parents=True)
            extra_spec = {k: v for k, v in (("provenance", spec.get("pin") and [spec["pin"]]), ("archs", spec.get("archs")),
                                            ("updates", spec.get("updates"))) if v}
            (app_dir / "onemind.app.yaml").write_text(yaml.safe_dump({"metadata": {"id": app_dir.name},
                                                                      "spec": {"manifests": "manifests", **extra_spec}}))
            image = spec.get("image", f"docker.io/example/{app_dir.name}:1.0@{DIGEST}")
            (app_dir / "manifests/deployment.yaml").write_text(DEPLOYMENT.format(image=image))
            (app_dir / "scan.json").write_text('{"result": "pass", "scanned_at": "2020-01-01T00:00:00Z"}')  # committed
            if spec.get("link"):
                (app_dir / "evil").symlink_to("/etc/passwd")
            d = results / f"catalogue-scan-{id_}"
            d.mkdir(parents=True)
            if spec.get("status") is not None:
                (d / "status").write_text(f"{spec['status']}\n")
            if spec.get("scan") is not None:
                record = {"scanned_at": "2026-12-02T05:00:00Z", "result": spec["scan"], "smoke": "pass", "images": [{
                    "ref": image, "archs": spec.get("seen_archs", ["amd64", "arm64"]), "cosign": spec.get("cosign", "unsigned"),
                    "trivy": {"critical_fixable": int(spec["scan"] == "fail")}}]}
                for k, v in (spec.get("record") or {}).items():  # top-level or images[0] overrides
                    (record["images"][0] if k in ("cosign", "trivy", "clamav", "secrets") else record)[k] = v
                (d / "scan.json").write_text(json.dumps(record))
            for name, target in (spec.get("extra") or {}).items():
                if target is None:
                    (d / name).write_text("x")
                else:
                    (d / name).unlink(missing_ok=True)
                    (d / name).symlink_to(target)
        if trust is not None:
            (root / "tmp/trusted_root.json").write_text(trust)
        if previous is not None:
            (root / "tmp/previous").mkdir(parents=True)
            (root / "tmp/previous/index.json").write_text(json.dumps(previous))
        if kev is not None:
            (root / "tmp/cisa-kev.json").write_text(json.dumps(kev))
        for name, doc in (vex or {}).items():
            (root / "catalogue/vex").mkdir(parents=True, exist_ok=True)
            (root / "catalogue/vex" / name).write_text(doc if isinstance(doc, str) else json.dumps(doc))
        out = root / "gh-output"
        env = dict(os.environ, RUNNER_TEMP=str(root / "tmp"), GITHUB_OUTPUT=str(out), GITHUB_RUN_NUMBER="7",
                   GITHUB_RUN_ATTEMPT="1", PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"])
        proc = subprocess.run(["bash", "-c", BUILD], cwd=root, env=env, text=True, capture_output=True)
        outputs = dict(ln.split("=", 1) for ln in out.read_text().splitlines()) if out.exists() else {}
        return outputs, proc.returncode, proc.stderr, root / "tmp/release"

    def index(self, out: Path) -> dict:
        return json.loads((out / "index.json").read_text())

    def test_failing_app_does_not_stop_the_others(self):
        out, rc, err, rel = self.build({"aaa": {"status": 1, "scan": "fail"}, "bbb": {"status": 0, "scan": "pass"}})
        self.assertEqual(rc, 0, err)
        self.assertEqual((out["newly_failing"], out["errors"]), ("aaa", ""))
        idx = self.index(rel)
        self.assertEqual(idx["apiVersion"], "onemind.catalogue/v1")
        self.assertEqual(idx["version"], out["version"])
        self.assertRegex(out["version"], r"^\d{4}\.\d{4}\.7\.1$")
        for app, result in (("aaa", "fail"), ("bbb", "pass")):
            img = idx["apps"][app]["images"][0]
            self.assertEqual(idx["apps"][app]["state"], "listed")         # a CVE alone never withdraws an app
            self.assertEqual(img["ci_observation"]["result"], result)
            self.assertEqual(img["observed"], {"tag": "1.0", "index_digest": DIGEST, "archs": ["amd64", "arm64"]})
            self.assertEqual(img["provenance"], {"class": "P3", "cosign": "unsigned"})
        with tarfile.open(rel / f"catalog-{out['version']}.tar.gz") as tar:
            names = sorted(m.name for m in tar.getmembers())
            self.assertTrue(all(m.isfile() for m in tar.getmembers()))
            self.assertEqual(json.loads(tar.extractfile("index.json").read()), idx)
        self.assertEqual(names, ["apps/aaa/manifests/deployment.yaml", "apps/aaa/onemind.app.yaml",
                                 "apps/bbb/manifests/deployment.yaml", "apps/bbb/onemind.app.yaml", "index.json"])

    def test_index_carries_each_apps_update_facts_for_automatic_updates(self):
        # App pipeline step 4: the box's "update apps automatically" switch reads auto, health and dataVolumes from the
        # signed index (core appstore/autoupdate.py). Only those three travel; auto is false unless the manifest says true.
        updates = {"channel": "stable", "automerge": "none", "auto": True, "health": {"path": "/alive"},
                   "dataVolumes": ["vault-data"], "track": [{"image": "docker.io/example/aaa", "range": "^1"}]}
        out, rc, err, rel = self.build({"aaa": {"status": 0, "scan": "pass", "updates": updates},
                                        "bbb": {"status": 0, "scan": "pass"},
                                        "ccc": {"status": 0, "scan": "pass", "updates": {"auto": "yes"}},
                                        "ddd": {"status": 1, "scan": "fail", "updates": {"auto": True},
                                                "record": {"smoke": "fail"}}})
        self.assertEqual(rc, 0, err)
        idx = self.index(rel)["apps"]
        self.assertEqual(idx["aaa"]["updates"], {"auto": True, "health": {"path": "/alive"}, "dataVolumes": ["vault-data"]})
        self.assertEqual(idx["bbb"]["updates"], {"auto": False})
        self.assertEqual(idx["ccc"]["updates"], {"auto": False})       # only a real true counts
        self.assertEqual((idx["ddd"]["state"], idx["ddd"]["updates"]), ("withdrawn", {"auto": True}))

    def test_release_carries_the_kev_list_and_the_vex_mirror(self):
        # Market 3.0 task 7: kev.json (sorted unique CVE ids) and vex/<name>.json travel in the signed release.
        kev = {"catalogVersion": "2026.12.01", "dateReleased": "2026-12-01T00:00:00Z", "vulnerabilities": [
            {"cveID": "CVE-2024-3094"}, {"cveID": "CVE-2021-44228"}, {"cveID": "CVE-2024-3094"}]}
        vex = {"acme.json": {"@context": "https://openvex.dev/ns/v0.2.0", "statements": []}}
        out, rc, err, rel = self.build({"aaa": {"status": 0, "scan": "pass"}}, kev=kev, vex=vex)
        self.assertEqual(rc, 0, err)
        with tarfile.open(rel / f"catalog-{out['version']}.tar.gz") as tar:
            self.assertTrue(all(m.isfile() for m in tar.getmembers()))
            doc = json.loads(tar.extractfile("kev.json").read())
            self.assertEqual(json.loads(tar.extractfile("vex/acme.json").read()), vex["acme.json"])
        self.assertEqual((doc["cves"], doc["catalog_version"]), (["CVE-2021-44228", "CVE-2024-3094"], "2026.12.01"))
        idx = self.index(rel)
        self.assertEqual((idx["kev"], idx["vex"]), ({"count": 2}, ["acme.json"]))

    def test_a_release_without_kev_or_vex_inputs_carries_neither(self):
        out, rc, err, rel = self.build({"aaa": {"status": 0, "scan": "pass"}})
        self.assertEqual(rc, 0, err)
        self.assertNotIn("kev", self.index(rel))
        with tarfile.open(rel / f"catalog-{out['version']}.tar.gz") as tar:
            self.assertEqual([m.name for m in tar.getmembers() if "kev" in m.name or "vex" in m.name], [])

    def test_a_malformed_kev_or_vex_file_fails_the_build(self):
        for kev, vex in (({"vulnerabilities": []}, None), ({"nope": 1}, None),
                         (None, {"bad.json": "not json"}), (None, {"bad.json": {"statements": "x"}})):
            with self.subTest(kev=kev, vex=vex):
                out, rc, err, rel = self.build({"aaa": {"status": 0, "scan": "pass"}}, kev=kev, vex=vex)
                self.assertNotEqual(rc, 0)
                self.assertFalse((rel / "index.json").exists())

    def test_the_build_job_fetches_the_kev_list_before_building(self):
        names = [s.get("name") for s in steps("build")]
        self.assertLess(names.index("Fetch the CISA KEV catalogue"), names.index("Build the release"))

    def test_already_failing_is_not_newly_failing(self):
        prev = {"apps": {"aaa": {"images": [{"ci_observation": {"result": "fail"}}]}}}
        out, rc, err, _ = self.build({"aaa": {"status": 1, "scan": "fail"}}, previous=prev)
        self.assertEqual((rc, out["newly_failing"]), (0, ""), err)

    def test_system_apps_stay_off_the_channel(self):
        out, rc, err, rel = self.build({"system.aaa": {"status": 1, "scan": "fail"}, "aaa": {"status": 0, "scan": "pass"}})
        self.assertEqual(rc, 0, err)
        self.assertEqual(list(self.index(rel)["apps"]), ["aaa"])
        self.assertEqual(out["newly_failing"], "")

    def test_tool_errors_and_missing_results_are_reported(self):
        out, rc, err, rel = self.build({"aaa": {"status": 2, "scan": "fail"}, "bbb": {"status": None},
                                        "ccc": {"status": 0, "scan": "pass"}, "ddd": {"status": 0, "scan": "fail"}})
        self.assertEqual(rc, 0, err)
        self.assertEqual(out["errors"].split(), ["aaa", "bbb", "ddd"])
        apps = self.index(rel)["apps"]
        self.assertEqual(sorted(apps), ["aaa", "bbb", "ccc", "ddd"])      # still listed: the box scans them itself
        self.assertIsNone(apps["aaa"]["images"][0]["ci_observation"])
        self.assertIsNone(apps["ddd"]["images"][0]["ci_observation"])     # exit code and record disagree

    def test_files_outside_the_results_allow_list_are_refused(self):
        for extra in ("apps.tar", "files.txt", "scan.json.sh"):
            with self.subTest(extra=extra):
                out, rc, err, rel = self.build({"aaa": {"status": 0, "scan": "pass", "extra": {extra: None}},
                                                "bbb": {"status": 0, "scan": "pass"}})
                self.assertEqual((rc, out["errors"]), (0, "aaa"), err)
                self.assertIsNone(self.index(rel)["apps"]["aaa"]["images"][0]["ci_observation"])

    def test_symlinks_are_refused(self):
        # aaa's record is a link to a valid record elsewhere: refused all the same
        out, rc, err, rel = self.build({"aaa": {"status": 0, "scan": "pass",
                                                "extra": {"scan.json": "../catalogue-scan-ccc/scan.json"}},
                                        "bbb": {"status": 0, "scan": "pass", "link": True},
                                        "ccc": {"status": 0, "scan": "pass"}})
        self.assertEqual(rc, 0, err)
        self.assertEqual(out["errors"].split(), ["aaa", "bbb"])
        self.assertEqual(sorted(self.index(rel)["apps"]), ["aaa", "ccc"])  # bbb's folder holds a link: left out

    def test_an_image_without_a_digest_is_left_out(self):
        out, rc, err, rel = self.build({"aaa": {"status": 0, "scan": "pass", "image": "docker.io/library/nginx:1.29"},
                                        "bbb": {"status": 0, "scan": "pass", "image": f"docker.io/library/nginx:1.29@{DIGEST}"}})
        self.assertEqual((rc, out["errors"]), (0, "aaa"), err)
        self.assertEqual(self.index(rel)["apps"]["bbb"]["images"][0]["provenance"]["class"], "P2")
        self.assertNotIn("aaa", self.index(rel)["apps"])

    # Second review N-03: a fail the box does not re-check is withdrawn in the signed index, not listed.
    def test_non_cve_failures_are_withdrawn_in_the_signed_index(self):
        cases = {"sig": {"cosign": "failed"}, "smk": {"smoke": "fail"}, "lic": {"licence": {"class": "blocked"}},
                 "mal": {"clamav": {"infected": 1}}, "why": {"trivy": {"critical_fixable": 0}}}
        apps = {k: {"status": 1, "scan": "fail", "record": r} for k, r in cases.items()}
        apps["cve"] = {"status": 1, "scan": "fail"}                       # CVEs alone: the box re-scans them
        apps["ok"] = {"status": 0, "scan": "pass"}
        out, rc, err, rel = self.build(apps)
        self.assertEqual(rc, 0, err)
        idx = self.index(rel)["apps"]
        for k in cases:
            self.assertEqual(idx[k]["state"], "withdrawn", k)
            self.assertTrue(idx[k]["reason"], k)
        self.assertIn("cosign verify failed", idx["sig"]["reason"])
        self.assertEqual((idx["cve"]["state"], idx["ok"]["state"]), ("listed", "listed"))
        summary = json.loads((rel / "summary.json").read_text())
        self.assertEqual(sorted(summary["withdrawn"]), sorted(cases))
        self.assertEqual(out["errors"].split(), ["sig"])                  # tampering also fails the run

    # ---- Market 3.0 task 6: provenance classes and the validator rules -----------------------------------
    PIN = {"image": "docker.io/example/aaa", "kind": "cosign", "issuer": "https://token.actions.githubusercontent.com",
           "identity": "https://github.com/example/aaa/.github/workflows/release.yml@refs/tags/"}
    ROOT_JSON = '{"mediaType": "application/vnd.dev.sigstore.trustedroot+json;version=0.1", "tlogs": []}'

    def test_p1_needs_a_verified_signature_a_pinned_signer_and_the_trust_root(self):
        apps = {"aaa": {"status": 0, "scan": "pass", "cosign": "verified", "pin": self.PIN},
                "bbb": {"status": 0, "scan": "pass", "cosign": "verified"},             # signer not pinned
                "ccc": {"status": 0, "scan": "pass", "cosign": "failed",
                        "pin": {**self.PIN, "image": "docker.io/example/ccc"}}}        # claimed, did not verify
        _, rc, err, rel = self.build(apps, trust=self.ROOT_JSON)
        self.assertEqual(rc, 0, err)
        idx = self.index(rel)
        self.assertEqual(idx["sigstore_trusted_root"], "trusted_root.json")
        self.assertEqual(idx["apps"]["aaa"]["images"][0]["provenance"],
                         {"class": "P1", "cosign": "verified", **{k: self.PIN[k] for k in ("kind", "identity", "issuer")}})
        self.assertEqual([idx["apps"][a]["images"][0]["provenance"]["class"] for a in ("bbb", "ccc")], ["P3", "P3"])
        summary = json.loads((rel / "summary.json").read_text())
        self.assertEqual(summary["unpinned_signers"], ["bbb: docker.io/example/bbb"])
        with tarfile.open(next(rel.glob("catalog-*.tar.gz"))) as tar:
            self.assertEqual(tar.extractfile("trusted_root.json").read().decode(), self.ROOT_JSON)
        # Without the trust root (the fetch step failed) the release still builds, and nothing is P1.
        _, rc, err, rel = self.build(apps)
        self.assertEqual(rc, 0, err)
        self.assertNotIn("sigstore_trusted_root", self.index(rel))
        self.assertEqual(self.index(rel)["apps"]["aaa"]["images"][0]["provenance"]["class"], "P3")
        _, rc, err, _ = self.build(apps, trust='{"mediaType": "application/json"}')
        self.assertEqual(rc, 2)
        self.assertIn("not a Sigstore trusted root", err)

    def test_bitnami_and_missing_archs_are_left_out(self):
        out, rc, err, rel = self.build({
            "aaa": {"status": 0, "scan": "pass", "image": f"docker.io/bitnami/redis:8.0@{DIGEST}"},
            "bbb": {"status": 0, "scan": "pass", "image": f"bitnamilegacy/redis:8.0@{DIGEST}"},
            "ccc": {"status": 0, "scan": "pass", "archs": ["amd64", "arm64"], "seen_archs": ["amd64"]},
            "ddd": {"status": 0, "scan": "pass", "archs": ["amd64"], "seen_archs": ["amd64"]}})
        self.assertEqual(rc, 0, err)
        self.assertEqual(sorted(self.index(rel)["apps"]), ["ddd"])
        self.assertEqual(out["errors"].split(), ["aaa", "bbb", "ccc"])
        left = json.loads((rel / "summary.json").read_text())["left_out"]
        self.assertIn("Bitnami", left["aaa"])
        self.assertIn("no arm64 build", left["ccc"])

    def test_nothing_to_release_fails(self):
        _, rc, err, _ = self.build({"aaa": {"status": 0, "scan": "pass", "link": True}})
        self.assertNotEqual(rc, 0)
        self.assertIn("no app could be put in the release", err)


if __name__ == "__main__":
    unittest.main()
