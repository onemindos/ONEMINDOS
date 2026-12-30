# SPDX-License-Identifier: Apache-2.0
"""os/update/pick-snapshot.py: timestamp choice, fix coverage per arch, and the generated change."""
import json, lzma, os, shutil, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _load import load, UPDATE  # noqa: E402

ps = load("pick-snapshot")
REPO = os.path.dirname(os.path.dirname(UPDATE))

OLD, NEW = "20261111T000000Z", "20261112T025704Z"
PKGS = {   # (timestamp, suite) -> Packages paragraphs (same for both arches here)
    (OLD, "trixie"): "Package: zlib1g\nSource: zlib (1:1.3.dfsg+really1.3.1-1)\nVersion: 1:1.3.dfsg+really1.3.1-1+b1\n\n"
                     "Package: libc6\nSource: glibc\nVersion: 2.41-12+deb13u4\n",
    (OLD, "trixie-security"): "Package: zlib1g\nSource: zlib\nVersion: 1:1.3.dfsg+really1.3.1-1+deb13u1\n",
    (NEW, "trixie"): "Package: libc6\nSource: glibc\nVersion: 2.41-12+deb13u5\n",
    (NEW, "trixie-security"): "Package: zlib1g\nSource: zlib\nVersion: 1:1.3.dfsg+really1.3.1-1+deb13u1\n\n"
                              "Package: openssl\nVersion: 3.5.7-1~deb13u3\n",
}


def fake_fetch(url):
    if url.endswith("/mr/timestamp/"):
        return json.dumps({"result": {"debian": ["20261101T000000Z", NEW], "debian-security": ["20261112T010000Z"]}}).encode()
    if url.endswith("/InRelease") and any(f"/{ts}/dists/" in url for ts in (OLD, NEW)):
        return b"signed index"
    for (ts, suite), text in PKGS.items():
        if f"/{ts}/dists/{suite}/main/" in url:
            return lzma.compress(text.encode())
    raise OSError("404 " + url)


# A fresh import that /mr/timestamp/ already lists but that does not serve all its files yet (2026-12-07: three
# debian-security imports in an hour; one had InRelease without Packages, one Packages without InRelease).
HALF_A, HALF_B = "20261112T031500Z", "20261112T033000Z"


def fetch_with_fresh_imports(url):
    if url.endswith("/mr/timestamp/"):
        return json.dumps({"result": {"debian": ["20261101T000000Z", NEW],
                                      "debian-security": ["20261112T010000Z", HALF_A, HALF_B]}}).encode()
    if f"/{HALF_A}/" in url:                       # InRelease answers, Packages is 404
        if url.endswith("/InRelease"):
            return b"signed index"
        raise OSError("404 " + url)
    if f"/{HALF_B}/" in url:                       # Packages answers, InRelease is 404
        if url.endswith("/InRelease"):
            raise OSError("404 " + url)
        return lzma.compress(b"Package: x\nVersion: 1\n")
    return fake_fetch(url)


def report(*fixes):
    return {"fixes": [{"source": s, "fixed_version": v, "available": a} for s, v, a in fixes]}


class Pick(unittest.TestCase):
    def test_latest_timestamp(self):
        self.assertEqual(ps.latest_timestamp(json.loads(fake_fetch("x/mr/timestamp/"))), NEW)

    def test_a_half_imported_snapshot_is_skipped_for_the_newest_servable_one(self):
        r = ps.pick([report()], current=OLD, archs=["amd64", "arm64"], fetch=fetch_with_fresh_imports)
        self.assertEqual(r["snapshot"], NEW)          # not HALF_B or HALF_A, the two newest imports
        self.assertFalse(ps.servable(HALF_A, ["amd64"], fetch_with_fresh_imports))
        self.assertFalse(ps.servable(HALF_B, ["amd64"], fetch_with_fresh_imports))
        self.assertTrue(ps.servable(NEW, ["amd64", "arm64"], fetch_with_fresh_imports))

    def test_servable_is_checked_even_when_no_fix_is_needed(self):
        # force_rebuild with an empty fix list was the case that let a half-imported snapshot through.
        r = ps.pick([report()], current=None, archs=["amd64"], fetch=fetch_with_fresh_imports)
        self.assertEqual(r["snapshot"], NEW)

    def test_nothing_servable_keeps_the_current_snapshot_or_fails_without_one(self):
        def only_listing(url):
            if url.endswith("/mr/timestamp/"):
                return fetch_with_fresh_imports(url)
            raise OSError("404 " + url)
        r = ps.pick([report()], current=NEW, archs=["amd64"], fetch=only_listing)
        self.assertEqual(r["snapshot"], NEW)
        with self.assertRaises(RuntimeError):
            ps.pick([report()], current=None, archs=["amd64"], fetch=only_listing)

    def test_source_versions(self):
        sv = ps.source_versions(PKGS[(OLD, "trixie")])
        self.assertEqual(sv, {"zlib": "1:1.3.dfsg+really1.3.1-1", "glibc": "2.41-12+deb13u4"})

    def test_pick_new_fix_and_stale_base_package(self):
        r = ps.pick([report(("glibc", "2.41-12+deb13u5", True), ("zlib", "1:1.3.dfsg+really1.3.1-1+deb13u1", True),
                            ("nginx", "9", False))],
                    current=OLD, archs=["amd64", "arm64"], fetch=fake_fetch)
        self.assertEqual(r["snapshot"], NEW)
        self.assertEqual([c["source"] for c in r["covered"]], ["glibc", "zlib"])
        self.assertEqual(r["missing"], [])
        self.assertEqual(r["not_picked_by_build"], ["zlib"])   # was already in OLD: the build never upgraded it
        self.assertEqual(r["new_fixes"], ["glibc"])
        self.assertTrue(r["rebuild_useful"])
        self.assertNotIn("nginx", r["needed"])                  # not in the archive: nothing to pick

    def test_missing_fix_and_never_go_backwards(self):
        r = ps.pick([report(("openssl", "3.5.8-1", True))], current=NEW, archs=["amd64"],
                    override="20261101T000000Z", fetch=fake_fetch)
        self.assertEqual(r["snapshot"], NEW)                     # older override clamps to the current one
        self.assertEqual([m["source"] for m in r["missing"]], ["openssl"])
        self.assertFalse(r["rebuild_useful"])

    def test_apply_and_version(self):
        with tempfile.TemporaryDirectory() as d:
            for f in ("os/rootfs/debian.args", "os/versions.lock.yaml", "os/update/channel.json"):
                os.makedirs(os.path.join(d, os.path.dirname(f)), exist_ok=True)
                shutil.copyfile(os.path.join(REPO, f), os.path.join(d, f))
            self.assertTrue(ps.apply(NEW, d))
            self.assertFalse(ps.apply(NEW, d))
            self.assertIn(f"SNAPSHOT={NEW}\n", open(os.path.join(d, "os/rootfs/debian.args")).read())
            lock = open(os.path.join(d, "os/versions.lock.yaml")).read()
            self.assertIn(f'snapshot: "{NEW}"', lock)
            self.assertIn("snapshot: none", lock)                # the ubuntu entry is untouched
            self.assertEqual(ps.release_version(d), "0.1.20261112025704")
            with self.assertRaises(ValueError):
                ps.apply("latest", d)


class ReleaseVersions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = temp.name
        for name in ("os/rootfs/debian.args", "os/versions.lock.yaml", "os/update/channel.json"):
            os.makedirs(os.path.join(self.root, os.path.dirname(name)), exist_ok=True)
            shutil.copyfile(os.path.join(REPO, name), os.path.join(self.root, name))
        ps.apply("20261213T022943Z", self.root)

    def refs(self, *versions):
        # Actual ls-remote record shape. Ordering and commit IDs cannot affect allocation.
        return [f"{'a' * 40}\trefs/tags/os-security-{v}\n" for v in versions]

    def test_same_snapshot_allocates_multiple_successive_versions(self):
        v1212, v1213 = "0.1.20261212155306", "0.1.20261213022943"
        tags = self.refs(v1213, v1212)
        baseline = ps.release_version(self.root, tags)
        self.assertEqual(baseline, "0.1.20261213022944")
        self.assertEqual(ps.release_version(self.root, tags + self.refs(baseline)), "0.1.20261213022945")
        self.assertEqual(ps.current_snapshot(self.root), "20261213T022943Z")

    def test_new_snapshot_takes_precedence_over_the_tag_floor(self):
        ps.apply("20261213T082627Z", self.root)
        self.assertEqual(ps.release_version(self.root, self.refs("0.1.20261213022944")), "0.1.20261213082627")

    def test_next_release_carries_across_midnight(self):
        self.assertEqual(ps.release_version(self.root, self.refs("0.1.20261213235959")), "0.1.20261214000000")

    def test_bad_ref_and_base_regression_are_refused(self):
        with self.assertRaisesRegex(ValueError, "bad security release ref"):
            ps.release_version(self.root, self.refs("0.1.20261213022943-dev"))
        with self.assertRaisesRegex(ValueError, "older than"):
            ps.release_version(self.root, self.refs("0.2.20261212155306"))


if __name__ == "__main__":
    unittest.main()
