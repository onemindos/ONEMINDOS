# SPDX-License-Identifier: Apache-2.0
"""os/update/tuf-repo.py: offline root, signed channel metadata, client-side verification, refresh.
Needs the pinned python-tuf (os/update/requirements-tuf.txt); skipped when it is not installed."""
import contextlib, io, json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _load import load  # noqa: E402

try:
    tr = load("tuf-repo")
except ImportError as e:          # pragma: no cover
    tr = None
    WHY = str(e)


def release(d, board, ver, payload=b"bundle", dry_run=False):
    b = f"onemind-{board}-{ver}"
    for ext, data in ((".raucb", payload), (".spdx.json", b"{}"), (".cve-report.json", b"{}")):
        open(os.path.join(d, b + ext), "wb").write(data)
    p = os.path.join(d, f"release-{board}-{ver}.json")
    json.dump({"board": board, "version": ver, "compatible": f"onemind-{board}", "snapshot": "20261112T025704Z",
               "security": True, "dry_run": dry_run, "files": {"bundle": b + ".raucb", "sbom": b + ".spdx.json",
                                           "cve_report": b + ".cve-report.json"}}, open(p, "w"))
    return p


@unittest.skipIf(tr is None, "python-tuf not installed (pip install --require-hashes -r os/update/requirements-tuf.txt)")
class Channel(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.k = os.path.join(self.d, "keys")
        tr.keygen(self.k, ["root", "root2", "targets", "snapshot", "timestamp", "rogue"])
        self.key = lambda r: os.path.join(self.k, r + ".key")
        self.pub = lambda r: os.path.join(self.k, r + ".pub")
        tr.init_root([self.key("root"), self.key("root2")], [], 2, self.pub("targets"), self.pub("snapshot"),
                     self.pub("timestamp"), os.path.join(self.d, "root"))
        self.root = os.path.join(self.d, "root", "root.json")
        self.rel = os.path.join(self.d, "rel")
        os.makedirs(self.rel)

    def build(self, repo, rels, prev=None, **kw):
        with contextlib.redirect_stdout(io.StringIO()):
            return tr.build(os.path.join(self.d, repo), self.root, prev and os.path.join(self.d, prev), rels,
                            kw.get("tk", self.key("targets")), self.key("snapshot"), self.key("timestamp"), kw.get("keep"),
                            kw.get("allow_dry_run", False), kw.get("dev_only", False))

    def test_dev_and_release_publishers_are_separate(self):
        path = release(self.rel, "x86_64-efi", "0.1.1-dev")
        with open(path) as f:
            row = json.load(f)
        with self.assertRaises(SystemExit):
            self.build("lab", [path], dev_only=True)
        row.update(compatible=tr.DEV_COMPAT, security=False)
        with open(path, "w") as f:
            json.dump(row, f)
        with self.assertRaises(SystemExit):
            self.build("release", [path])
        row["channel"] = "dev"
        row["files"] = {"bundle": row["files"]["bundle"]}
        with open(path, "w") as f:
            json.dump(row, f)
        with self.assertRaises(SystemExit):
            self.build("release", [path])
        self.build("lab", [path], dev_only=True)
        repo = os.path.join(self.d, "lab")
        checked, problems = tr.verify(repo, self.root, dev_only=True)
        self.assertEqual((len(checked), problems), (1, []))
        self.assertTrue(any("different trust channel" in err for err in tr.verify(repo, self.root)[1]))
        with self.assertRaises(SystemExit):
            self.build("release", [release(self.rel, "vm", "0.1.1")], prev="lab")

    def test_dry_run_release_needs_allow_flag(self):
        rel = release(self.rel, "vm", "0.1.1", dry_run=True)
        with self.assertRaises(SystemExit):
            self.build("repo", [rel])
        p = os.path.join(self.rel, "release-vm-0.1.1.json")
        r = json.load(open(p)); del r["dry_run"]; json.dump(r, open(p, "w"))     # missing field = dry run
        with self.assertRaises(SystemExit):
            self.build("repo", [p])
        self.assertEqual(self.build("repo", [p], allow_dry_run=True)["targets"], 1)

    def forge(self, repo, name, mutate, key="rogue"):
        """Rewrite one role file in repo, re-signed with `key` (rogue = not trusted by root)."""
        from tuf.api.metadata import Metadata
        p = os.path.join(self.d, repo, name)
        md = Metadata.from_file(p)
        mutate(md.signed)
        md.signatures.clear()
        md.sign(tr.load_signer(self.key(key)))
        md.to_file(p, tr.SER)

    def test_previous_metadata_must_verify(self):
        self.build("r1", [release(self.rel, "vm", "0.1.1")])
        evil = tr.TargetFile.from_data("vm/9.9.9/onemind-vm-9.9.9.raucb", b"evil", ["sha256"])
        self.forge("r1", "targets.json", lambda t: t.targets.__setitem__(evil.path, evil))
        with self.assertRaises(SystemExit):                       # planted targets.json is not re-signed
            self.build("r2", [release(self.rel, "vm", "0.1.2")], prev="r1")
        self.build("r3", [release(self.rel, "vm", "0.1.1")])
        os.remove(os.path.join(self.d, "r3", "timestamp.json"))
        with self.assertRaises(SystemExit):                       # partial previous channel
            self.build("r4", [release(self.rel, "vm", "0.1.2")], prev="r3")

    def test_refresh_refuses_forged_metadata(self):
        self.build("repo", [release(self.rel, "vm", "0.1.1")])
        repo = os.path.join(self.d, "repo")
        # targets.json swapped for one signed by the real targets key but not matching snapshot.json
        self.forge("repo", "targets.json", lambda t: setattr(t, "version", t.version + 5), key="targets")
        with self.assertRaises(SystemExit):
            tr.refresh(repo, self.key("timestamp"), self.key("snapshot"), self.key("targets"), force=True,
                       root_path=self.root)
        # a root.json planted next to the metadata is not trusted: the committed root is
        self.build("repo2", [release(self.rel, "vm", "0.1.1")])
        repo2 = os.path.join(self.d, "repo2")
        self.forge("repo2", "snapshot.json", lambda s: None)       # rogue-signed snapshot
        with self.assertRaises(SystemExit):
            tr.refresh(repo2, self.key("timestamp"), root_path=self.root)

    def catalog(self, repo, ver, prev=None, key="targets", name=None):
        p = os.path.join(self.rel, name or f"catalog-{ver}.tar.gz")
        with open(p, "wb") as f:
            f.write(f"catalogue {ver}".encode())
        with contextlib.redirect_stdout(io.StringIO()):
            return tr.catalog(os.path.join(self.d, repo), self.root, prev and os.path.join(self.d, prev), p,
                              self.key(key), self.key("snapshot"), self.key("timestamp"))

    def test_catalogue_release_signs_verifies_and_refuses_rollback(self):
        res = self.catalog("c1", "2026.1202.1")
        self.assertEqual(res["files"], ["catalog/catalog-2026.1202.1.tar.gz"])
        checked, problems = tr.verify(os.path.join(self.d, "c1"), self.root)     # a python-tuf client's view
        self.assertEqual((checked, problems), (["catalog/catalog-2026.1202.1.tar.gz"], []))
        t = json.load(open(os.path.join(self.d, "c1", "targets.json")))["signed"]["targets"]
        self.assertEqual(t["catalog/catalog-2026.1202.1.tar.gz"]["custom"], {"version": "2026.1202.1"})
        for older in ("2026.1202.1", "2026.1201.9"):                            # same or older: never signed
            with self.subTest(older=older), self.assertRaises(SystemExit):
                self.catalog("c2", older, prev="c1")
        self.catalog("c2", "2026.1203.1", prev="c1")
        res = self.catalog("c3", "2026.1204.1", prev="c2")
        self.assertEqual((res["targets"], res["files"]), (3, ["catalog/catalog-2026.1203.1.tar.gz",
                                                              "catalog/catalog-2026.1204.1.tar.gz"]))
        self.assertEqual(tr.verify(os.path.join(self.d, "c3"), self.root, allow_absent=True)[1], [])

    def test_catalogue_refuses_os_bundles_bad_names_and_untrusted_keys(self):
        self.build("os", [release(self.rel, "vm", "0.1.1")])
        with self.assertRaises(SystemExit):                       # never on top of an OS channel
            self.catalog("c1", "2026.1202.1", prev="os")
        with self.assertRaises(SystemExit):
            self.catalog("c2", "2026.1202.1", name="catalog-latest.tar.gz")
        with self.assertRaises(SystemExit):                       # a key the catalogue root does not trust
            self.catalog("c3", "2026.1202.1", key="rogue")
        self.catalog("c4", "2026.1202.1")
        self.forge("c4", "targets.json", lambda t: None)          # planted metadata is never built upon
        with self.assertRaises(SystemExit):
            self.catalog("c5", "2026.1203.1", prev="c4")

    def test_root_threshold(self):
        r = json.load(open(self.root))
        self.assertEqual(r["signed"]["roles"]["root"]["threshold"], 2)
        self.assertEqual(len(r["signatures"]), 2)
        self.assertFalse(r["signed"]["consistent_snapshot"])
        self.assertTrue(os.path.exists(os.path.join(self.d, "root", "1.root.json")))
        with self.assertRaises(SystemExit):
            tr.init_root([self.key("root")], [], 2, self.pub("targets"), self.pub("snapshot"), self.pub("timestamp"),
                         os.path.join(self.d, "r2"))

    def test_build_verify_and_shape(self):
        res = self.build("repo", [release(self.rel, "vm", "0.1.20261112025704")])
        self.assertEqual((res["targets"], res["snapshot"], res["timestamp"]), (1, 1, 1))
        checked, problems = tr.verify(os.path.join(self.d, "repo"), self.root)
        self.assertEqual(problems, [])
        self.assertEqual(len(checked), 3)
        t = json.load(open(os.path.join(self.d, "repo", "targets.json")))["signed"]
        c = t["targets"]["vm/0.1.20261112025704/onemind-vm-0.1.20261112025704.raucb"]["custom"]
        # every required field, plus the staged rollout (CHANNEL.md §5.1), which defaults to every box at once
        self.assertEqual(sorted(c), sorted(tr.BUNDLE_FIELDS + ("rollout",)))
        self.assertEqual((c["rollout"]["percent"], c["rollout"]["paused"]), (100, False))
        self.assertEqual(c["compatible"], "onemind-vm")
        self.assertIs(c["security"], True)
        # expiry per CHANNEL.md: timestamp 1 d, snapshot 7 d, targets 30 d
        x = json.load(open(os.path.join(self.d, "repo", "timestamp.json")))["signed"]
        s = json.load(open(os.path.join(self.d, "repo", "snapshot.json")))["signed"]
        left = lambda m: (tr.datetime.datetime.fromisoformat(m["expires"].replace("Z", "+00:00")) - tr.now()).total_seconds()
        for m, d in ((x, 1), (s, 7), (t, 30)):
            self.assertAlmostEqual(left(m), d * 86400, delta=120)

    def test_tamper_detected(self):
        self.build("repo", [release(self.rel, "vm", "0.1.1")])
        with open(os.path.join(self.d, "repo", "onemind-vm-0.1.1.raucb"), "ab") as f:
            f.write(b"x")
        _, problems = tr.verify(os.path.join(self.d, "repo"), self.root)
        self.assertEqual(len(problems), 1)

    def test_untrusted_key_refused(self):
        with self.assertRaises(SystemExit):
            self.build("repo", [release(self.rel, "vm", "0.1.1")], tk=self.key("rogue"))

    def test_next_build_keeps_and_prunes(self):
        self.build("r1", [release(self.rel, "vm", "0.1.1")])
        self.build("r2", [release(self.rel, "vm", "0.1.2")], prev="r1")
        res = self.build("r3", [release(self.rel, "vm", "0.1.3"), release(self.rel, "vm-do", "0.1.3")], prev="r2", keep=2)
        self.assertEqual(res["targets"], 3)
        raucb = sorted(p for p in res["files"] if p.endswith(".raucb"))
        self.assertEqual(raucb, ["vm-do/0.1.3/onemind-vm-do-0.1.3.raucb", "vm/0.1.2/onemind-vm-0.1.2.raucb",
                                 "vm/0.1.3/onemind-vm-0.1.3.raucb"])
        checked, problems = tr.verify(os.path.join(self.d, "r3"), self.root, allow_absent=True)
        self.assertEqual(problems, [])
        with self.assertRaises(SystemExit):                       # anti-rollback: not older than listed
            self.build("r4", [release(self.rel, "vm", "0.1.2")], prev="r3")

    def test_storage_bridge_required_and_retained(self):
        from pathlib import Path

        def record(ver, mode, floor=None):
            path = Path(release(self.rel, "vm", ver))
            data = json.loads(path.read_text())
            location = {"base": "https://downloads.example.org", "mode": mode}
            if floor:
                location["bridge_version"] = floor
            data.update(bundle_store=location, min_from_version=floor or "0.1.0")
            path.write_text(json.dumps(data))
            return str(path)

        bridge = record("0.1.1", "dual")
        future = record("0.1.2", "external", "0.1.1")
        with self.assertRaisesRegex(SystemExit, "dual-hosted bridge"):
            self.build("unbridged", [future])
        self.build("bridge", [bridge])
        invalid = Path(future)
        good = invalid.read_text()
        invalid.write_text(json.dumps({**json.loads(good), "min_from_version": "0.1.2"}))
        with self.assertRaisesRegex(SystemExit, "bridge version floor"):
            self.build("stranded", [future], prev="bridge")
        invalid.write_text(good)
        result = self.build("next", [future], prev="bridge", keep=1)
        self.assertEqual(len([p for p in result["files"] if p.startswith("vm/0.1.1/")]), 3)
        repo = Path(self.d, "next")
        self.assertEqual(tr.verify(str(repo), self.root, allow_absent=True, require_version="0.1.2")[1], [])
        with self.assertRaisesRegex(SystemExit, "GitHub recovery"):
            self.build("premature", [release(self.rel, "vm", "0.1.3")], prev="next")
        recovery = record("0.1.3", "recovery")
        self.build("return", [recovery], prev="next", keep=1)
        self.build("github", [release(self.rel, "vm", "0.1.4")], prev="return", keep=1)
        final = self.build("later", [release(self.rel, "vm", "0.1.5")], prev="github", keep=1)
        self.assertEqual(len([p for p in final["files"] if p.startswith("vm/0.1.3/")]), 3)
        final_targets = json.loads(Path(self.d, "later", "targets.json").read_text())["signed"]["targets"]
        latest = final_targets["vm/0.1.5/onemind-vm-0.1.5.raucb"]["custom"]
        self.assertEqual(latest["min_from_version"], "0.1.3")
        self.assertEqual(latest["github_recovery_version"], "0.1.3")
        promoted = Path(release(self.rel, "vm", "0.1.5"))
        promoted.write_text(json.dumps({**json.loads(promoted.read_text()), "github_recovery_version": "0.1.3"}))
        with self.assertRaisesRegex(SystemExit, "promote the signed GitHub recovery"):
            self.build("stable-no-recovery", [str(promoted)])
        (repo / "onemind-vm-0.1.2.raucb").unlink()
        self.assertTrue(tr.verify(str(repo), self.root, allow_absent=True, require_version="0.1.2")[1])

    def test_a_board_that_leaves_the_release_does_not_break_the_channel(self):
        # 2026-12-08: the nightly stopped building vm-do (no cloud images). The next build has fewer boards than the
        # channel lists. It must still build and verify; the departed board gets no new target, and what the channel
        # still lists for it stays installable until `keep` prunes it. A vm-do box then simply finds nothing newer.
        self.build("r1", [release(self.rel, "vm", "0.1.1"), release(self.rel, "vm-do", "0.1.1")])
        res = self.build("r2", [release(self.rel, "vm", "0.1.2")], prev="r1", keep=2)
        raucb = sorted(p for p in res["files"] if p.endswith(".raucb"))
        self.assertIn("vm/0.1.2/onemind-vm-0.1.2.raucb", raucb)
        self.assertFalse([p for p in raucb if p.startswith("vm-do/0.1.2/")])
        self.assertIn("vm-do/0.1.1/onemind-vm-do-0.1.1.raucb", raucb)          # still listed, not re-made
        checked, problems = tr.verify(os.path.join(self.d, "r2"), self.root, allow_absent=True)
        self.assertEqual(problems, [])
        res = self.build("r3", [release(self.rel, "vm", "0.1.3")], prev="r2", keep=2)
        checked, problems = tr.verify(os.path.join(self.d, "r3"), self.root, allow_absent=True)
        self.assertEqual(problems, [])

    def test_refresh_timestamp_then_snapshot(self):
        self.build("repo", [release(self.rel, "vm", "0.1.1")])
        repo = os.path.join(self.d, "repo")
        self.assertEqual(tr.refresh(repo, self.key("timestamp")), ["timestamp"])
        os.environ["ONEMIND_TUF_NOW"] = (tr.now() + tr.datetime.timedelta(days=5)).isoformat()
        try:
            done = tr.refresh(repo, self.key("timestamp"), self.key("snapshot"), self.key("targets"),
                              root_path=self.root)
            self.assertEqual(done, ["snapshot", "timestamp"])
            _, problems = tr.verify(repo, self.root)
            self.assertEqual(problems, [])
        finally:
            del os.environ["ONEMIND_TUF_NOW"]
        x = json.load(open(os.path.join(repo, "timestamp.json")))["signed"]
        self.assertEqual(x["version"], 3)


if __name__ == "__main__":
    unittest.main()
