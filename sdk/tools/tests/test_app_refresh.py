# SPDX-License-Identifier: Apache-2.0
"""The daily app refresh (sdk/tools/app-refresh, refreshlib/, .github/workflows/app-refresh.yml).

Version resolution and pinning run against a fake registry (no network); the status file and issue sync against
fake gh answers; collect against fake job artifacts, including ones that try to write files they must not.
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import unittest.mock
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
REPO = TOOLS.parents[1]
sys.path.insert(0, str(TOOLS))

import yaml  # noqa: E402
from jsonschema import Draft202012Validator  # noqa: E402

from refreshlib import pins, status, versions  # noqa: E402

D = {n: "sha256:" + c * 64 for n, c in zip(range(10), "0123456789")}


def load_tool(name: str):
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), str(TOOLS / name))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


refresh = load_tool("app-refresh")


class FakeRegistry(pins.RefreshRegistry):
    """tags: {name: [tag]}; digests: {name:tag: digest}; archs: {digest: [arch]}."""

    def __init__(self, tags, digests, archs):
        super().__init__()
        self._tags, self._digests, self._archs = tags, digests, archs
        self.calls = []

    def tags(self, name):
        self.calls.append(("ls", name))
        return list(self._tags.get(name, []))

    def digest(self, ref):
        self.calls.append(("digest", ref))
        return self._digests.get(ref)

    def platforms(self, ref):
        digest = ref.split("@", 1)[1]
        return list(self._archs.get(digest, [])), {}


MANIFEST = """apiVersion: onemind.app/v1alpha1
kind: App
metadata:
  id: demo
  name: Demo
  version: "{version}"
  description: "demo"
  upstream: {{release: "v{version}", released_at: "2026-11-01T00:00:00Z", archived: false}}
  tier: community
spec:
  archs: [amd64, arm64]
  requires: {{gpu: false, minMemoryMb: 64}}
  web: {{port: 8080}}
  manifests: manifests/
{updates}"""

DEPLOY = """apiVersion: apps/v1
kind: Deployment
metadata: {{name: demo}}
spec:
  template:
    spec:
      containers:
{containers}"""


def make_app(root: Path, images: list[str], *, version="1.2.3", updates="  updates: {channel: stable, automerge: none}\n",
             app="demo") -> Path:
    d = root / app
    (d / "manifests").mkdir(parents=True)
    (d / "onemind.app.yaml").write_text(MANIFEST.format(version=version, updates=updates).replace("id: demo", f"id: {app}"))
    containers = "".join(f"        - name: c{i}\n          image: {img}  # pinned\n" for i, img in enumerate(images))
    (d / "manifests" / "deployment.yaml").write_text(DEPLOY.format(containers=containers))
    return d


class VersionTests(unittest.TestCase):
    def test_default_pattern_keeps_the_tag_shape(self):
        cases = {
            "1.37.5": ("1.38.0", "1.38.0-alpine"),
            "v2.37.2": ("v2.38.3", "2.38.3"),
            "2.5.12-rootless": ("2.5.13-rootless", "2.5.13"),
            "v1.6.2-ls374": ("v1.6.3-ls375", "v1.6.3"),
            "2026.11.11-626105eec": ("2026.12.6-fb4f59582", "2026.12.6"),
            "16.16-trixie": ("16.17-trixie", "16.17-alpine"),
        }
        for tag, (good, bad) in cases.items():
            rx = versions.compile_pattern(versions.default_pattern(tag))
            self.assertIsNotNone(versions.parse(good, rx), (tag, good))
            self.assertIsNone(versions.parse(bad, rx), (tag, bad))
        # a build hash is never a version number
        rx = versions.compile_pattern(versions.default_pattern("2026.11.11-626105eec"))
        self.assertEqual(versions.parse("2026.12.6-fb4f59582", rx), (2026, 12, 6))

    def test_floating_tags_are_never_followed(self):
        for tag in ("latest", "edge", "stable", "nightly"):
            self.assertIsNone(versions.default_pattern(tag))
            with self.assertRaises(versions.PolicyError):
                versions.policy_for(tag, None)
        with self.assertRaisesRegex(versions.PolicyError, "floating"):
            versions.compile_pattern(r"^.*$")
        with self.assertRaisesRegex(versions.PolicyError, "not a valid"):
            versions.compile_pattern(r"^(\d+$")

    def test_ranges(self):
        r = versions.parse_range("^1.37")
        self.assertTrue(r.allows((1, 37, 0)) and r.allows((1, 99)))
        self.assertFalse(r.allows((2, 0, 0)) or r.allows((1, 36, 9)))
        r = versions.parse_range("~1.37")
        self.assertTrue(r.allows((1, 37, 9)))
        self.assertFalse(r.allows((1, 38, 0)))
        r = versions.parse_range("^0.40")
        self.assertTrue(r.allows((0, 40, 19)))
        self.assertFalse(r.allows((0, 41, 0)))
        r = versions.parse_range(">=26.11, <28")
        self.assertTrue(r.allows((27, 1, 0)))
        self.assertFalse(r.allows((28, 0, 0)) or r.allows((26, 10, 9)))
        for bad in ("", "≥1", "1.2.x", ">=a"):
            with self.assertRaises(versions.PolicyError):
                versions.parse_range(bad)

    def test_default_range_is_todays_major_except_for_dates(self):
        self.assertFalse(versions.default_range((16, 16)).allows((17, 0)))
        self.assertTrue(versions.default_range((16, 16)).allows((16, 99)))
        self.assertTrue(versions.default_range((2026, 11, 2)).allows((2027, 1, 0)))
        self.assertTrue(versions.default_range((261029,)).allows((270101,)))

    def test_candidates_newest_first_never_older_and_held_shown(self):
        p = versions.policy_for("1.2.3", None)
        allowed, held = p.candidates(["1.2.2", "1.2.3", "1.10.0", "1.9.9", "2.0.0", "1.11.0-rc1", "latest"])
        self.assertEqual([t for _, t in allowed], ["1.10.0", "1.9.9", "1.2.3"])
        self.assertEqual([t for _, t in held], ["2.0.0"])

    def test_helper_images_only_move_their_last_number(self):
        p = versions.policy_for("9.1.3-trixie", None, helper=True)
        allowed, held = p.candidates(["9.1.4-trixie", "9.2.1-trixie", "10.0.0-trixie"])
        self.assertEqual([t for _, t in allowed], ["9.1.4-trixie"])
        self.assertEqual([t for _, t in held], ["10.0.0-trixie", "9.2.1-trixie"])
        p = versions.policy_for("14-vectorchord0.4.3-pgvectors0.2.0", None, helper=True)
        allowed, _ = p.candidates(["14-vectorchord0.4.3-pgvectors0.3.0", "14-vectorchord0.4.3-pgvectors0.2.1"])
        self.assertEqual([t for _, t in allowed], ["14-vectorchord0.4.3-pgvectors0.2.1"])
        # a track entry without a range is a person's choice: same major
        self.assertTrue(versions.policy_for("9.1.3", {"image": "x"}, helper=True).range.allows((9, 2, 0)))

    def test_policy_refuses_a_pin_off_its_own_rule(self):
        with self.assertRaisesRegex(versions.PolicyError, "does not match"):
            versions.policy_for("1.2.3-alpine", {"tags": r"^(\d+)\.(\d+)\.(\d+)$"})
        with self.assertRaisesRegex(versions.PolicyError, "outside the range"):
            versions.policy_for("1.2.3", {"range": ">=2"})


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_picks_newest_allowed_with_every_arch(self):
        app = make_app(self.tmp, [f"docker.io/acme/demo:1.2.3@{D[1]}"])
        reg = FakeRegistry({"docker.io/acme/demo": ["1.2.3", "1.3.0", "1.4.0", "2.0.0", "latest"]},
                           {"docker.io/acme/demo:1.4.0": D[4], "docker.io/acme/demo:1.3.0": D[3],
                            "docker.io/acme/demo:1.2.3": D[1]},
                           {D[4]: ["amd64"], D[3]: ["amd64", "arm64"], D[1]: ["amd64", "arm64"]})
        plan = pins.plan_app(app, reg)
        self.assertEqual(len(plan.changes), 1)
        c = plan.changes[0]
        self.assertEqual((c.to_tag, c.kind, c.to_ref), ("1.3.0", "version", f"docker.io/acme/demo:1.3.0@{D[3]}"))
        self.assertIn("docker.io/acme/demo:1.4.0: skipped, no arm64 image", plan.notes)
        self.assertEqual(plan.held, ["docker.io/acme/demo: 2.0.0 is newer but outside the range '>=1.2.3 <2'"])
        self.assertEqual(plan.primary, "docker.io/acme/demo")

    def test_plan_file_lists_new_pins_and_rescans_in_the_matrix(self):
        refs = [f"docker.io/acme/demo:1.2.3@{D[1]}"]
        make_app(self.tmp, refs)
        make_app(self.tmp, [f"ghcr.io/acme/recheck:1.2.3@{D[2]}"], app="recheck")
        current = make_app(self.tmp, [f"ghcr.io/acme/current:1.2.3@{D[3]}"], app="current")
        (current / "scan.json").write_text(json.dumps({"images": [{"ref": f"ghcr.io/acme/current:1.2.3@{D[3]}"}]}))
        reg = FakeRegistry({"docker.io/acme/demo": ["1.2.4"]}, {"docker.io/acme/demo:1.2.4": D[4]},
                           {D[4]: ["amd64", "arm64"]})
        path = self.tmp / "plan.json"
        output = io.StringIO()
        with unittest.mock.patch.object(pins, "RefreshRegistry", return_value=reg), unittest.mock.patch("sys.stdout", output):
            self.assertEqual(refresh.main(["--apps-dir", str(self.tmp), "plan", "--out", str(path)]), 0)
        self.assertEqual(json.loads(path.read_text())["matrix"], ["demo", "recheck"])
        self.assertEqual(json.loads(output.getvalue()), ["demo", "recheck"])

    def test_nothing_newer_is_no_change_and_a_rebuilt_tag_is_a_digest_change(self):
        app = make_app(self.tmp, [f"docker.io/acme/demo:1.2.3@{D[1]}"])
        same = FakeRegistry({"docker.io/acme/demo": ["1.2.3", "1.2.2"]}, {"docker.io/acme/demo:1.2.3": D[1]},
                            {D[1]: ["amd64", "arm64"]})
        self.assertEqual(pins.plan_app(app, same).changes, [])
        rebuilt = FakeRegistry({"docker.io/acme/demo": ["1.2.3"]}, {"docker.io/acme/demo:1.2.3": D[2]},
                               {D[2]: ["amd64", "arm64"]})
        c = pins.plan_app(app, rebuilt).changes[0]
        self.assertEqual((c.kind, c.to_ref), ("digest", f"docker.io/acme/demo:1.2.3@{D[2]}"))

    def test_floating_pin_is_manual_and_onemind_images_and_untracked_images_are_kept(self):
        app = make_app(self.tmp, [f"docker.io/acme/ui:latest@{D[1]}", f"ghcr.io/onemindos/apps/x:1.0.0-om1@{D[2]}"])
        plan = pins.plan_app(app, FakeRegistry({}, {}, {}))
        self.assertEqual(plan.changes, [])
        self.assertIn("floating", plan.manual[0])
        self.assertTrue(any("app-factory" in n for n in plan.notes))
        tracked = make_app(self.tmp, [f"docker.io/acme/demo:1.2.3@{D[1]}", f"docker.io/library/postgres:16.1@{D[2]}"],
                           updates="  updates:\n    channel: stable\n    automerge: none\n    track:\n"
                                   "      - {image: docker.io/acme/demo, range: '>=1'}\n", app="tracked")
        reg = FakeRegistry({"docker.io/acme/demo": ["2.0.0"], "docker.io/library/postgres": ["16.2"]},
                           {"docker.io/acme/demo:2.0.0": D[3], "docker.io/library/postgres:16.2": D[4]},
                           {D[3]: ["amd64", "arm64"], D[4]: ["amd64", "arm64"]})
        plan = pins.plan_app(tracked, reg)
        self.assertEqual([c.to_tag for c in plan.changes], ["2.0.0"])   # range allows the new major
        self.assertIn("docker.io/library/postgres: not in spec.updates.track, pin kept", plan.notes)
        self.assertNotIn(("ls", "docker.io/library/postgres"), reg.calls)

    def test_a_hand_pin_without_a_matching_scan_is_rescanned(self):
        ref = f"docker.io/acme/demo:1.2.3@{D[1]}"
        app = make_app(self.tmp, [ref])
        reg = FakeRegistry({"docker.io/acme/demo": ["1.2.3"]}, {"docker.io/acme/demo:1.2.3": D[1]}, {D[1]: ["amd64", "arm64"]})
        (app / "scan.json").write_text(json.dumps({"images": [{"ref": f"docker.io/acme/demo:1.2.2@{D[0]}"}]}))
        plan = pins.plan_app(app, reg)
        self.assertEqual(plan.changes, [])
        self.assertIn("does not cover the pinned images", plan.rescan)
        self.assertTrue(plan.needs_gate)
        (app / "scan.json").write_text(json.dumps({"images": [{"ref": ref}]}))
        plan = pins.plan_app(app, reg)
        self.assertIsNone(plan.rescan)
        self.assertFalse(plan.needs_gate)

    def test_own_images_follow_the_major_and_helpers_only_their_last_number(self):
        app = make_app(self.tmp, [f"docker.io/acme/web:1.2.3@{D[1]}", f"docker.io/acme/worker:1.2.3@{D[1]}",
                                  f"docker.io/valkey/valkey:9.1.3-trixie@{D[2]}"])
        reg = FakeRegistry({"docker.io/acme/web": ["1.4.0"], "docker.io/acme/worker": ["1.4.0"],
                            "docker.io/valkey/valkey": ["9.2.0-trixie", "9.1.4-trixie"]},
                           {"docker.io/acme/web:1.4.0": D[3], "docker.io/acme/worker:1.4.0": D[4],
                            "docker.io/valkey/valkey:9.1.4-trixie": D[5]},
                           {D[3]: ["amd64", "arm64"], D[4]: ["amd64", "arm64"], D[5]: ["amd64", "arm64"]})
        plan = pins.plan_app(app, reg)
        self.assertEqual([(c.image, c.to_tag) for c in plan.changes],
                         [("docker.io/acme/web", "1.4.0"), ("docker.io/acme/worker", "1.4.0"),
                          ("docker.io/valkey/valkey", "9.1.4-trixie")])
        self.assertEqual(plan.primary, "docker.io/acme/web")

    def test_probing_is_bounded(self):
        app = make_app(self.tmp, [f"docker.io/acme/demo:1.0.0@{D[1]}"], version="1.0.0")
        tags = [f"1.{i}.0" for i in range(1, 40)]
        reg = FakeRegistry({"docker.io/acme/demo": tags}, {f"docker.io/acme/demo:{t}": D[2] for t in tags}, {D[2]: ["amd64"]})
        plan = pins.plan_app(app, reg)
        self.assertEqual(plan.changes, [])
        self.assertEqual(sum(1 for c in reg.calls if c[0] == "digest"), pins.MAX_PROBE)
        self.assertTrue(any("none of the 5 newest" in n for n in plan.notes))


class ApplyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.app = make_app(self.tmp, [f"docker.io/acme/demo:v1.2.3@{D[1]}", f"docker.io/library/redis:7.1@{D[5]}"])
        self.change = {"image": "docker.io/acme/demo", "from_ref": f"docker.io/acme/demo:v1.2.3@{D[1]}",
                       "to_ref": f"docker.io/acme/demo:v1.3.0@{D[3]}", "from_tag": "v1.2.3", "to_tag": "v1.3.0",
                       "kind": "version"}

    def test_rewrites_pin_version_and_upstream_keeping_comments(self):
        plan = {"changes": [self.change], "primary": "docker.io/acme/demo"}
        changed = pins.apply_plan(self.app, plan, {"tag": "v1.3.0", "published_at": "2026-12-01T10:00:00Z"})
        self.assertEqual(changed, ["manifests/deployment.yaml", "onemind.app.yaml"])
        deploy = (self.app / "manifests/deployment.yaml").read_text()
        self.assertIn(f"image: docker.io/acme/demo:v1.3.0@{D[3]}  # pinned", deploy)
        self.assertIn(f"docker.io/library/redis:7.1@{D[5]}", deploy)
        meta = yaml.safe_load((self.app / "onemind.app.yaml").read_text())["metadata"]
        self.assertEqual(meta["version"], "1.3.0")   # metadata.version had no v, so the new one has none
        self.assertEqual(meta["upstream"], {"release": "v1.3.0", "released_at": "2026-12-01T10:00:00Z", "archived": False})

    def test_unknown_release_date_is_unverified_and_a_missing_ref_is_an_error(self):
        pins.apply_plan(self.app, {"changes": [self.change], "primary": "docker.io/acme/demo"}, None)
        meta = yaml.safe_load((self.app / "onemind.app.yaml").read_text())["metadata"]
        self.assertEqual(meta["upstream"]["released_at"], "UNVERIFIED")   # caps the tier until a person confirms it
        with self.assertRaises(pins.RewriteError):
            pins.apply_plan(self.app, {"changes": [self.change], "primary": None})   # already rewritten

    def test_a_sidecar_change_leaves_the_app_version(self):
        side = {"image": "docker.io/library/redis", "from_ref": f"docker.io/library/redis:7.1@{D[5]}",
                "to_ref": f"docker.io/library/redis:7.2@{D[6]}", "from_tag": "7.1", "to_tag": "7.2", "kind": "version"}
        self.assertEqual(pins.apply_plan(self.app, {"changes": [side], "primary": "docker.io/acme/demo"}),
                         ["manifests/deployment.yaml"])
        self.assertEqual(yaml.safe_load((self.app / "onemind.app.yaml").read_text())["metadata"]["version"], "1.2.3")


class PolicyValidationTests(unittest.TestCase):
    OBJECTS = [{"kind": "Deployment", "metadata": {"name": "d"}, "spec": {"template": {"spec": {"containers": [
        {"name": "a", "image": f"docker.io/acme/demo:1.2.3@{D[1]}"}]}}}},
        {"kind": "PersistentVolumeClaim", "metadata": {"name": "demo-data"}}]

    def problems(self, updates, web=True):
        spec = {"updates": dict({"channel": "stable", "automerge": "none"}, **updates)}
        if web:
            spec["web"] = {"port": 80}
        return pins.policy_problems({"spec": spec}, self.OBJECTS)

    def test_good_policy_passes(self):
        self.assertEqual(self.problems({"track": [{"image": "docker.io/acme/demo", "range": "^1"}],
                                        "health": {"path": "/alive"}, "dataVolumes": ["demo-data"], "auto": True}), [])

    def test_each_mistake_is_named(self):
        cases = [
            ({"track": [{"image": "docker.io/acme/other"}]}, "not an image the app runs"),
            ({"track": [{"image": "docker.io/acme/demo", "tags": ".*"}]}, "floating"),
            ({"track": [{"image": "docker.io/acme/demo", "range": ">=2"}]}, "outside the range"),
            ({"track": [{"image": "docker.io/acme/demo"}, {"image": "docker.io/acme/demo"}]}, "listed twice"),
            ({"dataVolumes": ["nope"]}, "not a PersistentVolumeClaim"),
        ]
        for updates, needle in cases:
            self.assertTrue(any(needle in p for p in self.problems(updates)), (updates, self.problems(updates)))
        self.assertTrue(any("needs spec.web" in p for p in self.problems({"health": {"path": "/"}}, web=False)))

    def test_schema_accepts_the_fields_and_refuses_unknown_ones(self):
        schema = json.loads((REPO / "sdk/schema/onemind.app.schema.json").read_text())
        updates = schema["properties"]["spec"]["properties"]["updates"]
        v = Draft202012Validator(updates)
        good = {"channel": "stable", "automerge": "none", "auto": False, "health": {"path": "/alive"},
                "dataVolumes": ["vaultwarden-data"],
                "track": [{"image": "docker.io/vaultwarden/server", "tags": r"^(\d+)\.(\d+)\.(\d+)$", "range": "^1"}]}
        self.assertEqual(list(v.iter_errors(good)), [])
        for bad in ({"track": [{"image": "docker.io/x:1.0"}]}, {"track": [{"tags": "x"}]}, {"health": {"path": "alive"}},
                    {"track": [{"image": "docker.io/x", "extra": 1}]}, {"autoUpdate": True}):
            self.assertTrue(list(v.iter_errors(dict({"channel": "stable", "automerge": "none"}, **bad))), bad)

    def test_gate_probes_the_declared_health_path(self):
        gate = load_tool("app-gate")
        self.assertEqual(gate.health_path({"updates": {"health": {"path": "/alive"}}}), "/alive")
        self.assertEqual(gate.health_path({"updates": {"channel": "stable"}}), "/")
        self.assertEqual(gate.health_path({}), "/")


class StatusAndIssueTests(unittest.TestCase):
    def test_since_moves_only_when_state_or_reason_changes(self):
        doc = status.merge_status({}, {"a": {"state": "current"}, "b": {"state": "broken", "reason": "x"}}, "2026-12-01")
        doc = status.merge_status(doc, {"a": {"state": "current"}, "b": {"state": "broken", "reason": "y"}}, "2026-12-02")
        self.assertEqual(doc["apps"]["a"]["since"], "2026-12-01")
        self.assertEqual(doc["apps"]["b"]["since"], "2026-12-02")
        doc = status.merge_status(doc, {"c": {"state": "manual", "reason": "floating", "held": None}}, "2026-12-03")
        self.assertEqual(set(doc["apps"]), {"a", "b", "c"})   # apps not in this run keep their entry
        self.assertNotIn("held", doc["apps"]["c"])

    def test_reasons(self):
        report = [{"checks": {"vulnerabilities": {"ok": False, "notes": ["FAIL: CVE-2026-1 (openssl) fixed in 3.1", "info"]},
                              "smoke": {"ok": True, "notes": []}}}]
        self.assertEqual(status.reason_from_report(report, 1), "vulnerabilities: CVE-2026-1 (openssl) fixed in 3.1")
        self.assertIn("could not run", status.reason_from_report(None, 2))
        scan = {"result": "fail", "smoke": "fail", "licence": {"spdx": "MIT", "class": "L1"},
                "images": [{"ref": "r", "trivy": {"critical_fixable": 4}, "clamav": {"infected": 0}, "secrets": 0}]}
        self.assertEqual(status.reason_from_scan(scan, 1).splitlines(),
                         ["r: 4 CRITICAL CVE(s) with a fix available",
                          "install test failed (pods not ready or the web port did not answer)"])

    def test_issue_lifecycle_across_two_sources(self):
        ops = status.issue_actions("nightly", {"vaultwarden": "4 CVEs", "ntfy": None}, [], "RUN1")
        self.assertEqual([(o["op"], o["app"]) for o in ops], [("create", "vaultwarden")])   # healthy + no issue: nothing
        issue = {"number": 7, "title": "app-broken: vaultwarden", "body": ops[0]["body"]}
        # the refresh also fails: same issue, its own section
        ops = status.issue_actions("refresh", {"vaultwarden": "1.38.0 fails smoke"}, [issue], "RUN2")
        self.assertEqual(ops[0]["op"], "edit")
        secs = status.sections(ops[0]["body"])
        self.assertEqual(secs, {"refresh": "1.38.0 fails smoke", "nightly": "4 CVEs"})
        issue["body"] = ops[0]["body"]
        # nightly clears, refresh still failing: edit, not close
        ops = status.issue_actions("nightly", {"vaultwarden": None}, [issue], "RUN3")
        self.assertEqual(ops[0]["op"], "edit")
        issue["body"] = ops[0]["body"]
        # same failure again: nothing to do (no edit churn)... except the run link, which is only in the head
        self.assertEqual(status.issue_actions("nightly", {"vaultwarden": None}, [issue], "RUN3"), [])
        # refresh clears too: close
        ops = status.issue_actions("refresh", {"vaultwarden": None}, [issue], "RUN4")
        self.assertEqual((ops[0]["op"], ops[0]["number"]), ("close", 7))
        with self.assertRaises(ValueError):
            status.issue_actions("other", {}, [], "x")


def tar_of(files: dict[str, bytes], *, link: str | None = None) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name, body in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(body)
            tar.addfile(info, io.BytesIO(body))
        if link:
            info = tarfile.TarInfo(link)
            info.type = tarfile.SYMTYPE
            info.linkname = "/etc/passwd"
            tar.addfile(info)
    return buf.getvalue()


class CollectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.apps = self.tmp / "repo" / "apps"
        self.results = self.tmp / "results"
        self.out = self.tmp / "out"
        self.plan = {"apps": {}, "errors": {"gone": "registry said 500"}}
        for app in ("good", "bad", "sneaky", "quiet", "floaty", "rescanned"):
            make_app(self.apps, [f"docker.io/acme/{app}:1.0.0@{D[1]}"], app=app, version="1.0.0")
            self.plan["apps"][app] = {"app": app, "changes": [], "held": [], "manual": [], "notes": [],
                                      "primary": f"docker.io/acme/{app}"}
        for app in ("good", "bad", "sneaky"):
            self.plan["apps"][app]["changes"] = [{"image": f"docker.io/acme/{app}", "from_tag": "1.0.0",
                                                  "to_tag": "1.1.0", "kind": "version",
                                                  "from_ref": f"docker.io/acme/{app}:1.0.0@{D[1]}",
                                                  "to_ref": f"docker.io/acme/{app}:1.1.0@{D[2]}"}]
        self.plan["apps"]["floaty"]["manual"] = ["docker.io/acme/floaty: floating"]
        self.plan["apps"]["rescanned"]["rescan"] = "scan.json does not cover the pinned images"
        self.plan["apps"]["quiet"]["held"] = ["docker.io/acme/quiet: 2.0.0 is newer but outside the range"]
        (self.tmp / "plan.json").write_text(json.dumps(self.plan))
        new_deploy = (self.apps / "good/manifests/deployment.yaml").read_text().replace(f"1.0.0@{D[1]}", f"1.1.0@{D[2]}")
        self.result("good", 0, {"apps/good/manifests/deployment.yaml": new_deploy.encode(),
                                "apps/good/scan.json": b'{"result": "pass"}',
                                "apps/good/README.md": b"# good\n"})
        self.result("rescanned", 0, {"apps/rescanned/scan.json": b'{"result": "pass", "images": []}'})
        self.result("bad", 1, None, report=[{"checks": {"smoke": {"ok": False, "notes": ["FAIL: pods not ready"]}}}])
        self.result("sneaky", 0, {"apps/sneaky/scan.json": b'{"result": "pass"}',
                                  ".github/workflows/evil.yml": b"on: push"})

    def result(self, app, code, files, report=None):
        d = self.results / f"refresh-{app}"
        d.mkdir(parents=True)
        (d / "status").write_text(f"{code}\n")
        if report is not None:
            (d / "report.json").write_text(json.dumps(report))
        if files is not None:
            (d / "files.tar").write_bytes(tar_of(files))

    def collect(self):
        rc = refresh.main(["--apps-dir", str(self.apps), "collect", "--plan", str(self.tmp / "plan.json"),
                           "--results", str(self.results), "--today", "2026-12-06", "--out-dir", str(self.out),
                           "--status-file", str(self.apps / "_status/refresh.json"), "--run-url", "RUN"])
        self.assertEqual(rc, 0)
        return json.loads((self.apps / "_status/refresh.json").read_text())["apps"]

    def test_only_passing_apps_change_and_everything_lands_in_the_status_file(self):
        apps = self.collect()
        self.assertIn(f"1.1.0@{D[2]}", (self.apps / "good/manifests/deployment.yaml").read_text())
        self.assertEqual((self.apps / "good/scan.json").read_text(), '{"result": "pass"}')
        self.assertIn(f"1.0.0@{D[1]}", (self.apps / "bad/manifests/deployment.yaml").read_text())   # old pin kept
        self.assertFalse((self.apps.parent / ".github").exists())
        self.assertFalse((self.apps / "sneaky/scan.json").exists())
        self.assertEqual({a: e["state"] for a, e in apps.items()},
                         {"good": "update-ready", "bad": "broken", "sneaky": "broken", "quiet": "current",
                          "floaty": "manual", "gone": "error", "rescanned": "update-ready"})
        self.assertIn('"pass"', (self.apps / "rescanned/scan.json").read_text())   # fresh scan, same pins
        self.assertEqual(apps["bad"]["reason"], "smoke: pods not ready")
        self.assertIn("file not allowed", apps["sneaky"]["reason"])
        self.assertIn("2.0.0 is newer", apps["quiet"]["held"])
        results = json.loads((self.out / "results.json").read_text())
        self.assertIsNone(results["good"])
        self.assertIsNone(results["quiet"])
        self.assertIn("pods not ready", results["bad"])
        self.assertNotIn("floaty", results)   # a policy problem is the status file's, not an app-broken issue
        self.assertNotIn("gone", results)
        pr = (self.out / "pr.md").read_text()
        self.assertIn("| good |", pr)
        self.assertIn("**bad**", pr)
        self.assertNotIn("| bad |", pr)

    def test_a_pass_without_a_passing_scan_or_the_new_pin_is_refused(self):
        shutil.rmtree(self.results / "refresh-good")
        self.result("good", 0, {"apps/good/scan.json": b'{"result": "pass"}'})   # the pin was not rewritten
        self.assertIn("does not pin", self.collect()["good"]["reason"])
        shutil.rmtree(self.results / "refresh-good")
        self.result("good", 0, {"apps/good/scan.json": b'{"result": "fail"}'})
        self.assertIn("does not say pass", self.collect()["good"]["reason"])

    def test_links_and_unknown_names_in_the_archive_are_refused(self):
        archive = self.tmp / "x.tar"
        archive.write_bytes(tar_of({"apps/good/scan.json": b"{}"}, link="apps/good/README.md"))
        allowed = refresh.allowed_paths(self.apps, "good")
        with self.assertRaisesRegex(ValueError, "regular file"):
            refresh.extract_allowed(archive, allowed, self.apps.parent)
        archive.write_bytes(tar_of({"apps/good/manifests/new.yaml": b"kind: Secret"}))   # not an existing manifest
        with self.assertRaisesRegex(ValueError, "not allowed"):
            refresh.extract_allowed(archive, allowed, self.apps.parent)

    def test_pack_holds_only_the_allowed_files(self):
        (self.apps / "good/scan.json").write_text("{}")
        (self.apps / "good/notes.txt").write_text("x")
        out = self.tmp / "p.tar"
        self.assertEqual(refresh.main(["--apps-dir", str(self.apps), "pack", "good", "--out", str(out)]), 0)
        with tarfile.open(out) as tar:
            self.assertEqual(sorted(tar.getnames()), ["apps/good/manifests/deployment.yaml", "apps/good/onemind.app.yaml",
                                                      "apps/good/scan.json"])

    def test_nightly_issues_dry_run(self):
        for app, code, scan in (("vaultwarden", 1, {"result": "fail", "images": [{"ref": "r", "trivy": {"critical_fixable": 4}}]}),
                                ("ntfy", 0, {"result": "pass"}), ("flaky", 2, None), ("system.files", 1, None)):
            d = self.tmp / "nightly" / f"catalogue-scan-{app}"
            d.mkdir(parents=True)
            (d / "status").write_text(str(code))
            if scan:
                (d / "scan.json").write_text(json.dumps(scan))
        (self.tmp / "open.json").write_text(json.dumps([{"number": 3, "title": "app-broken: ntfy",
                                                         "body": status.render_body("ntfy", {"nightly": "old"}, "R")}]))
        buf = io.StringIO()
        with unittest.mock.patch("sys.stdout", buf):
            rc = refresh.main(["issues", "--source", "nightly", "--results", str(self.tmp / "nightly"), "--dry-run",
                               "--open-issues-json", str(self.tmp / "open.json")])
        self.assertEqual(rc, 0)
        self.assertEqual(buf.getvalue().splitlines(), ["close: ntfy (#3)", "create: vaultwarden"])


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.wf = yaml.safe_load((REPO / ".github/workflows/app-refresh.yml").read_text())
        self.jobs = self.wf["jobs"]

    def test_daily_and_manual(self):
        on = self.wf.get(True, self.wf.get("on"))
        self.assertRegex(on["schedule"][0]["cron"], r"^\d+ \d+ \* \* \*$")
        self.assertIn("workflow_dispatch", on)
        self.assertEqual(set(on), {"schedule", "workflow_dispatch"})   # never on pull requests: blocks no OS merge

    def test_plan_step_reads_the_matrix_file_even_with_extra_tool_output(self):
        run = next(s["run"] for s in self.jobs["plan"]["steps"] if s.get("id") == "plan")
        with tempfile.TemporaryDirectory() as scratch:
            temp = Path(scratch)
            tool = temp / "sdk" / "tools" / "app-refresh"
            tool.parent.mkdir(parents=True)
            tool.write_text(
                "import pathlib, sys\n"
                "print('registry startup trace')\n"
                "pathlib.Path(sys.argv[sys.argv.index('--out') + 1]).write_text('{\"matrix\": [\"demo\"]}')\n"
                "print('[\"demo\"]')\n"
            )
            out = temp / "workflow-output"
            result = subprocess.run(["bash", "-c", run], cwd=temp, capture_output=True, text=True,
                                    env={**os.environ, "APPS": "", "RUNNER_TEMP": scratch, "GITHUB_OUTPUT": str(out)})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(out.read_text(), 'apps=["demo"]\n')

    def test_only_jobs_that_run_no_app_code_can_write(self):
        self.assertEqual(self.wf["permissions"], {"contents": "read"})
        self.assertEqual(self.jobs["refresh"]["permissions"], {"contents": "read"})
        self.assertEqual(self.jobs["pr"]["permissions"], {"contents": "write", "pull-requests": "write"})
        self.assertEqual(self.jobs["issues"]["permissions"], {"contents": "read", "issues": "write"})
        pr = "\n".join(s.get("run", "") for s in self.jobs["pr"]["steps"])
        for forbidden in ("app-gate", "kubectl", "k3d", "--admin", "gh pr merge", "push --force", "push -f"):
            self.assertNotIn(forbidden, pr)
        self.assertIn("git commit -s", pr)   # DCO sign-off on the bot's commit

    def test_refresh_runs_the_unchanged_gate_with_the_install_test(self):
        run = next(s["run"] for s in self.jobs["refresh"]["steps"] if s.get("name", "").startswith("Pin the newer"))
        self.assertIn("app-refresh apply", run)
        self.assertIn("sdk/tools/app-gate \"$APP\" --smoke --tier write", run)
        self.assertIs(self.jobs["refresh"]["strategy"]["fail-fast"], False)

    def test_catalogue_rebuilds_after_a_merged_refresh(self):
        cat = yaml.safe_load((REPO / ".github/workflows/catalogue-publish.yml").read_text())
        push = cat.get(True, cat.get("on"))["push"]
        self.assertEqual(push["branches"], ["main"])
        self.assertIn("apps/*/manifests/**", push["paths"])
        self.assertIn("apps/*/onemind.app.yaml", push["paths"])
        self.assertNotIn("apps/_status/**", push["paths"])   # a status-only refresh does not rebuild the catalogue
        issues = cat["jobs"]["issues"]
        self.assertEqual(issues["permissions"], {"contents": "read", "issues": "write"})
        self.assertIn("github.ref == 'refs/heads/main'", issues["if"])
        run = "\n".join(s.get("run", "") for s in issues["steps"])
        self.assertIn("app-refresh issues --source nightly", run)
        self.assertNotIn("app-gate", run)

    def test_status_file_is_outside_every_app_and_gate_plan(self):
        from applib import selection
        self.assertEqual(selection.changed_apps(["demo"], "apps/_status/refresh.json"), [])
        self.assertFalse(selection.is_shared_gate_input("sdk/tools/refreshlib/pins.py"))


if __name__ == "__main__":
    unittest.main()
