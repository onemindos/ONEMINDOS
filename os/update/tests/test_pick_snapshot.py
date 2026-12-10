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


class HttpGetRetries(unittest.TestCase):
    """Release run 48203517473 (2026-12-08): snapshot.debian.org cut the 2 MB /mr/timestamp/ answer short twice
    (http.client.IncompleteRead) and the decide job failed. A dropped download is retried; an HTTP status is not."""

    class Resp:
        def __init__(self, body=None, exc=None):
            self.body, self.exc = body, exc

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            if self.exc:
                raise self.exc
            return self.body

    def get(self, answers):
        import http.client, urllib.error
        calls, sleeps = [], []

        def opener(req, timeout=0):
            calls.append(req.full_url)
            a = answers[len(calls) - 1]
            if isinstance(a, urllib.error.HTTPError):
                raise a
            return a

        try:
            out = ps.http_get("https://snapshot.debian.org/mr/timestamp/", opener=opener, sleep=sleeps.append)
        except Exception as exc:  # noqa: BLE001
            out = exc
        return out, calls, sleeps

    def test_a_short_read_is_retried_and_the_full_answer_returned(self):
        import http.client
        cut = self.Resp(exc=http.client.IncompleteRead(b"x" * 10, 90))
        out, calls, sleeps = self.get([cut, cut, self.Resp(body=b"full")])
        self.assertEqual(out, b"full")
        self.assertEqual(len(calls), 3)
        self.assertEqual(sleeps, list(ps.HTTP_BACKOFF_S[:2]))

    def test_it_gives_up_after_the_last_try_with_the_real_error(self):
        import http.client
        cut = self.Resp(exc=http.client.IncompleteRead(b"x", 9))
        out, calls, sleeps = self.get([cut] * ps.HTTP_TRIES)
        self.assertIsInstance(out, http.client.IncompleteRead)
        self.assertEqual(len(calls), ps.HTTP_TRIES)
        self.assertEqual(len(sleeps), ps.HTTP_TRIES - 1)

    def test_an_http_status_is_an_answer_and_is_not_retried(self):
        import urllib.error
        nf = urllib.error.HTTPError("u", 404, "Not Found", None, None)
        out, calls, sleeps = self.get([nf, self.Resp(body=b"never")])
        self.assertIsInstance(out, urllib.error.HTTPError)
        self.assertEqual((len(calls), sleeps), (1, []))


if __name__ == "__main__":
    unittest.main()
