# SPDX-License-Identifier: Apache-2.0
"""C-06 (final review 2): the image ships third-party notices generated from what it holds, and a written
source offer for its GPL parts. The generator runs here over the repo's real go.mod, versions lock and dashboard
lockfile, plus a small Debian package list and gateway venv. Stdlib only."""
import importlib.util, json, os, re, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GEN = os.path.join(ROOT, "os", "rootfs", "notices", "third_party_notices.py")
spec = importlib.util.spec_from_file_location("third_party_notices", GEN)
tpn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tpn)

DEP5_GPL = ("Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/\n\nFiles: *\n"
            "Copyright: 2024 Someone\nLicense: GPL-2+\n\nFiles: lib/*\nLicense: LGPL-2.1+\n\nLicense: GPL-2+\n text\n")


def rd(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


class Generated(unittest.TestCase):
    def build(self, t):
        docs = os.path.join(t, "doc")
        for pkg, text in (("bash", DEP5_GPL), ("ca-certificates", "Old style, not machine readable\n")):
            os.makedirs(os.path.join(docs, pkg))
            with open(os.path.join(docs, pkg, "copyright"), "w") as f:
                f.write(text)
        pkgs = os.path.join(t, "packages.txt")
        with open(pkgs, "w") as f:
            f.write("bash 5.2.37-2 amd64 7000\nca-certificates 20250419 all 400\nzlib1g 1:1.3 amd64 160\n")
        site = os.path.join(t, "site")
        os.makedirs(os.path.join(site, "fastapi-0.120.0.dist-info"))
        with open(os.path.join(site, "fastapi-0.120.0.dist-info", "METADATA"), "w") as f:
            f.write("Metadata-Version: 2.4\nName: fastapi\nVersion: 0.120.0\nLicense-Expression: MIT\n\nbody\n")
        out = os.path.join(t, "usr", "share", "doc", "onemind", "THIRD-PARTY-NOTICES.txt")
        args = ["--packages", pkgs, "--doc-root", docs, "--site-packages", site, "--out", out,
                "--versions-lock", os.path.join(ROOT, "os", "versions.lock.yaml"), "--go-mod", os.path.join(ROOT, "go.mod"),
                "--npm-lock", os.path.join(ROOT, "dashboard", "package-lock.json")]
        self.assertEqual(tpn.main(args), 0)
        with open(out, encoding="utf-8") as f:
            return f.read()

    def test_notices_are_generated_non_empty_and_from_real_inputs(self):
        with tempfile.TemporaryDirectory() as t:
            text = self.build(t)
        self.assertGreater(len(text.splitlines()), 100)
        self.assertIn("bash 5.2.37-2 amd64: GPL-2+, LGPL-2.1+", text)            # machine-readable copyright
        self.assertIn("ca-certificates 20250419 all: see /usr/share/doc/ca-certificates/copyright", text)
        self.assertIn("zlib1g 1:1.3 amd64: not stated (no /usr/share/doc/zlib1g/copyright)", text)  # never guessed
        k3s = re.search(r"(?m)^k3s:\n  version: (\S+)", rd("os", "versions.lock.yaml")).group(1)
        self.assertIn(f"k3s {k3s}: Apache-2.0", text)
        for name in ("nats-server", "tailscale", "restic", "headscale"):
            self.assertRegex(text, rf"(?m)^{name} \S+: ")
        self.assertIn("github.com/nats-io/nats-server/v2 v2.15.3: see https://pkg.go.dev/", text)
        self.assertIn("fastapi 0.120.0: MIT", text)
        lock = json.loads(rd("dashboard", "package-lock.json"))["packages"]
        shipped = {k.rsplit("node_modules/", 1)[1] for k, v in lock.items() if k and not v.get("dev")}
        dev_only = {k.rsplit("node_modules/", 1)[1] for k, v in lock.items() if k and v.get("dev")} - shipped
        self.assertTrue(any(re.search(rf"(?m)^{re.escape(n)} ", text) for n in shipped))
        self.assertFalse(any(re.search(rf"(?m)^{re.escape(n)} \S+: ", text) for n in list(dev_only)[:50]))
        offer = text[text.index("== Debian packages with GPL-family licences"):]
        self.assertIn("\nbash", offer)
        self.assertNotIn("ca-certificates", offer)
        self.assertIn(tpn.SOURCE_OFFER_PATH, text)

    def test_the_same_inputs_write_the_same_bytes(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            self.assertEqual(self.build(a), self.build(b))

    def test_no_package_list_fails_the_build(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(tpn.main(["--packages", os.path.join(t, "none"), "--versions-lock", "x", "--go-mod", "x",
                                       "--site-packages", t, "--npm-lock", "x", "--out", os.path.join(t, "o")]), 1)


class Shipped(unittest.TestCase):
    def test_the_image_build_writes_the_notices_at_the_documented_path(self):
        cf = rd("os", "rootfs", "Containerfile")
        self.assertIn("os/rootfs/notices/third_party_notices.py /tmp/onemind-notices/", cf)
        self.assertIn("--out " + tpn.NOTICES_PATH, cf)
        self.assertIn("test -s " + tpn.NOTICES_PATH, cf)
        self.assertIn("test -s " + tpn.SOURCE_OFFER_PATH, cf)
        self.assertLess(cf.index("> /usr/lib/onemind/packages.txt"), cf.index("third_party_notices.py \\"))

    def test_the_source_offer_ships_and_names_only_the_public_repo(self):
        offer = rd("os", "rootfs", "layers", "onemind", *tpn.SOURCE_OFFER_PATH.strip("/").split("/"))
        self.assertIn(tpn.REPO_URL, offer)
        self.assertIn("three years", offer)
        self.assertIn("confirmed by the founder", offer)       # the wording is a draft until Zeus confirms it
        self.assertEqual(set(re.findall(r"https?://\S+", offer)) - {tpn.REPO_URL + "/issues", tpn.REPO_URL + "."}, set())


if __name__ == "__main__":
    unittest.main()
