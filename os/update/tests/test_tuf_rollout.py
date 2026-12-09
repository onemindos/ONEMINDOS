# SPDX-License-Identifier: Apache-2.0
"""Staged rollout on the publishing side (founder, 2026-12-06; os/update/CHANNEL.md §5.1).

tuf-repo.py writes {"percent", "start", "paused"} into each bundle target's custom metadata inside the signed
targets.json (`build --rollout-*`), and `rollout` widens, narrows, pauses or resumes a published release by
re-signing targets/snapshot/timestamp over the same files. The box side is internal/update/rollout.go.
Needs the pinned python-tuf (os/update/requirements-tuf.txt); skipped when it is not installed."""
import contextlib, datetime, io, json, os, shutil, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _load import load  # noqa: E402
from test_tuf_repo import release  # noqa: E402

try:
    tr = load("tuf-repo")
except ImportError as e:          # pragma: no cover
    tr = None

# The fixed clock for the code under test. It is "this hour, today", not a date written into the file: tuf-repo's
# build step verifies its own metadata with a real client, which reads the real clock, so a constant date expired
# the 1-day timestamp one day later and the suite began to fail on 2026-12-07 (a time bomb).
_NOW = datetime.datetime.now(datetime.timezone.utc).replace(minute=0, second=0, microsecond=0)
NOW = _NOW.isoformat()
NOW_Z = _NOW.strftime("%Y-%m-%dT%H:%M:%SZ")
LATER_Z = (_NOW + datetime.timedelta(hours=26)).strftime("%Y-%m-%dT%H:%M:%SZ")   # an owner-chosen later start
BUNDLE = "vm/{v}/onemind-vm-{v}.raucb"


@unittest.skipIf(tr is None, "python-tuf not installed (pip install --require-hashes -r os/update/requirements-tuf.txt)")
class Rollout(unittest.TestCase):
    def setUp(self):
        os.environ["ONEMIND_TUF_NOW"] = NOW
        self.addCleanup(os.environ.pop, "ONEMIND_TUF_NOW", None)
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.k = os.path.join(self.d, "keys")
        tr.keygen(self.k, ["root", "targets", "snapshot", "timestamp", "rogue"])
        self.key = lambda r: os.path.join(self.k, r + ".key")
        pub = lambda r: os.path.join(self.k, r + ".pub")
        tr.init_root([self.key("root")], [], 1, pub("targets"), pub("snapshot"), pub("timestamp"),
                     os.path.join(self.d, "root"))
        self.root = os.path.join(self.d, "root", "root.json")
        self.rel = os.path.join(self.d, "rel")
        os.makedirs(self.rel)

    def build(self, repo, rels, prev=None, rollout=None):
        with contextlib.redirect_stdout(io.StringIO()):
            return tr.build(os.path.join(self.d, repo), self.root, prev and os.path.join(self.d, prev), rels,
                            self.key("targets"), self.key("snapshot"), self.key("timestamp"), rollout=rollout)

    def roll(self, repo, version, tk="targets", **kw):
        return tr.rollout(os.path.join(self.d, repo), self.root, version, self.key(tk), self.key("snapshot"),
                          self.key("timestamp"), **kw)

    def signed(self, repo, role="targets"):
        with open(os.path.join(self.d, repo, f"{role}.json")) as f:
            return json.load(f)["signed"]

    def custom(self, repo, v):
        return self.signed(repo)["targets"][BUNDLE.format(v=v)]["custom"]

    # ---- build ---------------------------------------------------------------------------------
    def test_default_is_every_box_at_once(self):
        self.build("repo", [release(self.rel, "vm", "0.1.1")])
        self.assertEqual(self.custom("repo", "0.1.1")["rollout"],
                         {"percent": 100, "start": NOW_Z, "paused": False})
        self.assertEqual(tr.verify(os.path.join(self.d, "repo"), self.root)[1], [])

    def test_build_writes_the_chosen_rollout_into_signed_metadata(self):
        self.build("repo", [release(self.rel, "vm", "0.1.1")],
                   rollout=tr.rollout_spec(10, False, LATER_Z))
        self.assertEqual(self.custom("repo", "0.1.1")["rollout"],
                         {"percent": 10, "start": LATER_Z, "paused": False})
        # the sidecar targets (SBOM, CVE report) carry no rollout; only bundles are installed
        t = self.signed("repo")["targets"]
        self.assertNotIn("rollout", t["vm/0.1.1/onemind-vm-0.1.1.spdx.json"]["custom"])
        self.assertEqual(tr.verify(os.path.join(self.d, "repo"), self.root)[1], [])

    def test_the_rollout_is_covered_by_the_targets_signature(self):
        self.build("repo", [release(self.rel, "vm", "0.1.1")], rollout=tr.rollout_spec(10))
        p = os.path.join(self.d, "repo", "targets.json")
        with open(p) as f:
            md = json.load(f)
        md["signed"]["targets"][BUNDLE.format(v="0.1.1")]["custom"]["rollout"]["percent"] = 100   # push to all, no key
        with open(p, "w") as f:
            json.dump(md, f)
        from tuf.api.exceptions import UnsignedMetadataError
        with self.assertRaises(UnsignedMetadataError):        # a real TUF client refuses the edited targets.json
            tr.verify(os.path.join(self.d, "repo"), self.root)
        with self.assertRaises(SystemExit):
            self.roll("repo", "0.1.1", percent=50)          # and nobody re-signs on top of a forged file

    def test_a_new_build_keeps_each_older_release_rollout(self):
        self.build("r1", [release(self.rel, "vm", "0.1.1")], rollout=tr.rollout_spec(50))
        self.build("r2", [release(self.rel, "vm", "0.1.2")], prev="r1", rollout=tr.rollout_spec(10))
        self.assertEqual(self.custom("r2", "0.1.1")["rollout"]["percent"], 50)
        self.assertEqual(self.custom("r2", "0.1.2")["rollout"]["percent"], 10)

    def test_bad_rollout_values_are_refused(self):
        for kw in ({"percent": 101}, {"percent": -1}, {"percent": True}, {"percent": "50"}, {"paused": "yes"},
                   {"start": "tomorrow"}, {"start": LATER_Z[:-1]}):
            with self.subTest(kw=kw), self.assertRaises(SystemExit):
                tr.rollout_spec(**kw)

    # ---- rollout: widen, pause, resume without a rebuild ----------------------------------------
    def test_widen_10_50_100_re_signs_the_same_files(self):
        self.build("repo", [release(self.rel, "vm", "0.1.1")], rollout=tr.rollout_spec(10))
        before = self.signed("repo")
        start = before["targets"][BUNDLE.format(v="0.1.1")]["custom"]["rollout"]["start"]
        for n, pct in enumerate((50, 100), start=1):
            res = self.roll("repo", "0.1.1", percent=pct)
            self.assertEqual(res["targets"], before["version"] + n)
            after = self.signed("repo")
            for path, tf in before["targets"].items():          # same files: same lengths, same hashes
                self.assertEqual((after["targets"][path]["length"], after["targets"][path]["hashes"]),
                                 (tf["length"], tf["hashes"]))
            c = after["targets"][BUNDLE.format(v="0.1.1")]["custom"]
            self.assertEqual(c["rollout"], {"percent": pct, "start": start, "paused": False})
            self.assertEqual({k: v for k, v in c.items() if k != "rollout"},
                             {k: v for k, v in before["targets"][BUNDLE.format(v="0.1.1")]["custom"].items() if k != "rollout"})
            self.assertEqual(self.signed("repo", "snapshot")["meta"]["targets.json"]["version"], after["version"])
            # a real TUF client accepts the new metadata and every file still matches it
            checked, problems = tr.verify(os.path.join(self.d, "repo"), self.root)
            self.assertEqual((len(checked), problems), (3, []))

    def test_pause_and_resume_keep_the_percent(self):
        self.build("repo", [release(self.rel, "vm", "0.1.1")], rollout=tr.rollout_spec(30))
        self.roll("repo", "0.1.1", paused=True)
        self.assertEqual(self.custom("repo", "0.1.1")["rollout"]["paused"], True)
        self.assertEqual(self.custom("repo", "0.1.1")["rollout"]["percent"], 30)
        self.roll("repo", "0.1.1", paused=False)
        self.assertEqual(self.custom("repo", "0.1.1")["rollout"], {"percent": 30, "start": NOW_Z,
                                                                   "paused": False})

    def test_only_the_named_version_and_boards_change(self):
        self.build("r1", [release(self.rel, "vm", "0.1.1"), release(self.rel, "vm-do", "0.1.1")],
                   rollout=tr.rollout_spec(10))
        self.build("r2", [release(self.rel, "vm", "0.1.2")], prev="r1", rollout=tr.rollout_spec(10))
        self.roll("r2", "0.1.1", percent=60, boards=["vm"])
        t = self.signed("r2")["targets"]
        self.assertEqual(t["vm/0.1.1/onemind-vm-0.1.1.raucb"]["custom"]["rollout"]["percent"], 60)
        self.assertEqual(t["vm-do/0.1.1/onemind-vm-do-0.1.1.raucb"]["custom"]["rollout"]["percent"], 10)
        self.assertEqual(t["vm/0.1.2/onemind-vm-0.1.2.raucb"]["custom"]["rollout"]["percent"], 10)

    def test_a_bundle_published_before_rollouts_counts_as_100(self):
        self.build("repo", [release(self.rel, "vm", "0.1.1")])
        # strip the field as an older publisher wrote it, and re-sign with the real keys
        repo = os.path.join(self.d, "repo")
        tmd = tr.Metadata.from_file(os.path.join(repo, "targets.json"))
        del tmd.signed.targets[BUNDLE.format(v="0.1.1")].unrecognized_fields["custom"]["rollout"]
        smd = tr.Metadata.from_file(os.path.join(repo, "snapshot.json"))
        xmd = tr.Metadata.from_file(os.path.join(repo, "timestamp.json"))
        tr._sign_chain(repo, tmd, smd, xmd, *(tr.load_signer(self.key(r)) for r in ("targets", "snapshot", "timestamp")))
        self.assertEqual(tr.verify(repo, self.root)[1], [])          # absent = every box, not a problem
        self.roll("repo", "0.1.1", paused=True)
        self.assertEqual(self.custom("repo", "0.1.1")["rollout"],
                         {"percent": 100, "start": NOW_Z, "paused": True})

    def test_refusals(self):
        self.build("repo", [release(self.rel, "vm", "0.1.1")])
        with self.assertRaises(SystemExit) as e:
            self.roll("repo", "0.1.9", percent=50)
        self.assertIn("lists no bundle of 0.1.9", str(e.exception))
        self.assertIn("0.1.1", str(e.exception))                     # it says what the channel does list
        with self.assertRaises(SystemExit):
            self.roll("repo", "0.1.1")                               # nothing to change
        with self.assertRaises(SystemExit):
            self.roll("repo", "0.1.1", percent=150)
        with self.assertRaises(SystemExit):
            self.roll("repo", "0.1.1", tk="rogue", percent=50)       # only the targets key widens a rollout
        self.assertEqual(self.signed("repo")["version"], 1)           # nothing was written by any refusal

    def test_verify_reports_a_rollout_a_box_would_hold(self):
        self.build("repo", [release(self.rel, "vm", "0.1.1")])
        repo = os.path.join(self.d, "repo")
        tmd = tr.Metadata.from_file(os.path.join(repo, "targets.json"))
        tmd.signed.targets[BUNDLE.format(v="0.1.1")].unrecognized_fields["custom"]["rollout"] = {"percent": "all"}
        smd = tr.Metadata.from_file(os.path.join(repo, "snapshot.json"))
        xmd = tr.Metadata.from_file(os.path.join(repo, "timestamp.json"))
        tr._sign_chain(repo, tmd, smd, xmd, *(tr.load_signer(self.key(r)) for r in ("targets", "snapshot", "timestamp")))
        problems = tr.verify(repo, self.root)[1]
        self.assertTrue(any("rollout percent" in p for p in problems), problems)
        # and `rollout` replaces the broken value instead of carrying it on
        self.roll("repo", "0.1.1", percent=20)
        self.assertEqual(self.custom("repo", "0.1.1")["rollout"]["percent"], 20)
        self.assertEqual(tr.verify(repo, self.root)[1], [])

    # ---- the command line, as the workflow runs it ----------------------------------------------
    def test_command_line(self):
        rel = release(self.rel, "vm", "0.1.1")
        repo = os.path.join(self.d, "cli")
        keys = ["--targets-key", self.key("targets"), "--snapshot-key", self.key("snapshot"),
                "--timestamp-key", self.key("timestamp")]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(tr.main(["build", "--repo", repo, "--root", self.root, "--release", rel,
                                      "--rollout-percent", "10", "--rollout-paused"] + keys), 0)
        self.assertEqual(self.custom("cli", "0.1.1")["rollout"]["percent"], 10)
        self.assertIs(self.custom("cli", "0.1.1")["rollout"]["paused"], True)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(tr.main(["rollout", "--repo", repo, "--root", self.root, "--version", "0.1.1",
                                      "--percent", "50", "--resume"] + keys), 0)
        self.assertEqual(json.loads(out.getvalue())["rollout"][BUNDLE.format(v="0.1.1")]["percent"], 50)
        self.assertIs(self.custom("cli", "0.1.1")["rollout"]["paused"], False)
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            tr.main(["rollout", "--repo", repo, "--root", self.root, "--version", "0.1.1", "--pause", "--resume"] + keys)


if __name__ == "__main__":
    unittest.main()
