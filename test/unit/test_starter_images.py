# SPDX-License-Identifier: Apache-2.0
"""Alpha item 9: the starter apps' container images ship in the OS image so they install with no internet.

Proven here without a network or a VM: the fetch script's pure parts (the starter list, the image names the
container runtime looks up, the OCI archive it writes, the scan it ships, the CPU it picks), the k3s link step,
the image wiring (Containerfile, k3s.service), and F47's verdict (CRITERIA-FIRSTBOOT.md section 44). The gateway
side (offline plan, release scan rule) is proven in core/tests/test_offline_install.py."""
import hashlib
import importlib.util
import json
import os
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "os/rootfs/fetch-starter-images.py"
LINK = ROOT / "os/rootfs/layers/base/usr/lib/onemind/k3s-starter-images"
D = "sha256:" + "ab" * 32


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FetchScript(unittest.TestCase):
    def setUp(self):
        self.f = load(SCRIPT, "fetch_starter_images")

    def test_names_are_the_runtime_s_digest_references(self):
        self.assertEqual(self.f.digest_name(f"ghcr.io/usememos/memos:26.11.0@{D}"), f"ghcr.io/usememos/memos@{D}")
        self.assertEqual(self.f.digest_name(f"docker.io/vikunja/vikunja:2.8.0@{D}"), f"docker.io/vikunja/vikunja@{D}")
        self.assertEqual(self.f.digest_name(f"redis:7@{D}"), f"docker.io/library/redis@{D}")
        self.assertEqual(self.f.digest_name(f"localhost:5000/x/y:1@{D}"), f"localhost:5000/x/y@{D}")
        self.assertEqual(self.f.split_ref(f"docker.io/adguard/adguardhome:v0.107.80@{D}"),
                         ("docker.io", "adguard/adguardhome", "v0.107.80", D))
        self.assertEqual(self.f.archive_name(f"ghcr.io/usememos/memos:26.11.0@{D}"), "usememos-memos-abababababab.tar")

    def test_the_list_is_read_strictly(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t, "l.txt")
            p.write_text("# c\nmemos   # notes\n\nntfy\n")
            self.assertEqual(self.f.read_list(p), ["memos", "ntfy"])
            p.write_text("memos\nmemos\n")
            with self.assertRaises(SystemExit):
                self.f.read_list(p)
            p.write_text("../etc\n")
            with self.assertRaises(SystemExit):
                self.f.read_list(p)

    def test_the_shipped_list_is_short_and_real(self):
        ids = self.f.read_list(ROOT / "os/rootfs/starter-apps.txt")
        self.assertTrue(1 <= len(ids) <= 4, ids)
        for i in ids:
            self.assertTrue((ROOT / "apps" / i / "onemind.app.yaml").is_file(), i)
            self.assertTrue(self.f.manifest_images(ROOT / "apps" / i), i)

    def test_only_a_passing_malware_counted_scan_of_the_exact_digests_ships(self):
        ref = f"ghcr.io/x/y:1@{D}"
        good = {"scanned_at": "2026-11-21T14:53:47Z", "result": "pass",
                "images": [{"ref": ref, "clamav": {"signatures": "daily-28190", "infected": 0}}]}
        with tempfile.TemporaryDirectory() as t:
            app = Path(t)

            def scan(doc):
                (app / "scan.json").write_text(json.dumps(doc))
                return self.f.shipped_scan(app, [ref])

            self.assertEqual(scan(good)[0], {"scanned_at": "2026-11-21T14:53:47Z", "result": "pass", "malware": 0})
            self.assertIsNone(scan({**good, "result": "fail"})[0])
            self.assertIsNone(scan({**good, "images": [{**good["images"][0], "ref": "ghcr.io/x/y:0@sha256:" + "cd" * 32}]})[0])
            self.assertIsNone(scan({**good, "images": [{"ref": ref, "clamav": {"signatures": "daily-unknown", "infected": 0}}]})[0])
            self.assertIsNone(scan({**good, "images": [{"ref": ref, "clamav": {"signatures": "daily-1", "infected": 2}}]})[0])
            self.assertIsNone(scan({**good, "scanned_at": "yesterday"})[0])
            (app / "scan.json").unlink()
            self.assertIsNone(self.f.shipped_scan(app, [ref])[0])

    def test_it_picks_this_cpu_s_build(self):
        idx = {"manifests": [{"digest": "a", "platform": {"os": "linux", "architecture": "amd64"}},
                             {"digest": "b", "platform": {"os": "linux", "architecture": "arm", "variant": "v7"}},
                             {"digest": "c", "platform": {"os": "linux", "architecture": "arm64", "variant": "v8"}},
                             {"digest": "d", "platform": {"os": "unknown", "architecture": "unknown"}}]}
        self.assertEqual(self.f.pick_platform(idx, "amd64")["digest"], "a")
        self.assertEqual(self.f.pick_platform(idx, "arm64")["digest"], "c")
        with self.assertRaises(SystemExit):
            self.f.pick_platform({"manifests": []}, "amd64")

    def test_the_archive_is_an_oci_layout_named_by_digest_and_reproducible(self):
        ref = f"ghcr.io/usememos/memos:26.11.0@{D}"
        oci = self.f.oci_index({"mediaType": self.f.INDEX_TYPES[0], "digest": D, "size": 10}, ref)
        names = [m["annotations"]["io.containerd.image.name"] for m in oci["manifests"]]
        self.assertEqual(names, [f"ghcr.io/usememos/memos@{D}", "ghcr.io/usememos/memos:26.11.0"])
        self.assertTrue(all(m["digest"] == D for m in oci["manifests"]))
        with tempfile.TemporaryDirectory() as t:
            blob = Path(t, "blob")
            blob.write_bytes(b"layer")
            a, b = Path(t, "a.tar"), Path(t, "b.tar")
            self.f.write_archive(a, oci, {"sha256:" + hashlib.sha256(b"layer").hexdigest(): blob})
            self.f.write_archive(b, oci, {"sha256:" + hashlib.sha256(b"layer").hexdigest(): blob})
            self.assertEqual(a.read_bytes(), b.read_bytes())
            with tarfile.open(a) as tf:
                self.assertEqual(tf.getnames()[:2], ["oci-layout", "index.json"])
                self.assertTrue(all(m.mtime == 0 and m.uid == 0 for m in tf.getmembers()))
                self.assertEqual(json.load(tf.extractfile("index.json")), oci)

    def test_the_index_totals_its_archives(self):
        idx = self.f.build_index("amd64", 1765000000, [{"bytes": 5}, {"bytes": 7}], [])
        self.assertEqual((idx["version"], idx["arch"], idx["bytes"]), (1, "amd64", 12))
        self.assertTrue(idx["released_at"].endswith("Z"))
        self.assertIsNone(self.f.build_index("arm64", None, [], [])["released_at"])


class K3sLink(unittest.TestCase):
    def run_link(self, src, dst):
        env = {**os.environ, "ONEMIND_STARTER_IMAGES": str(src), "ONEMIND_K3S_IMAGES": str(dst)}
        subprocess.run(["sh", str(LINK)], check=True, env=env)

    def test_links_every_archive_and_drops_links_an_update_removed(self):
        with tempfile.TemporaryDirectory() as t:
            src, dst = Path(t, "slot"), Path(t, "images")
            src.mkdir()
            (src / "a-111.tar").write_bytes(b"a")
            (src / "index.json").write_text("{}")
            dst.mkdir()
            (dst / "k3s-airgap-images.tar.zst").write_bytes(b"k")
            os.symlink(src / "old-000.tar", dst / "onemind-starter-old-000.tar")  # from the previous release
            self.run_link(src, dst)
            self.assertEqual(sorted(p.name for p in dst.iterdir()),
                             ["k3s-airgap-images.tar.zst", "onemind-starter-a-111.tar"])
            self.assertEqual(os.readlink(dst / "onemind-starter-a-111.tar"), str(src / "a-111.tar"))
            self.run_link(src, dst)  # idempotent, at every k3s start
            self.run_link(Path(t, "none"), dst)  # an image without starter images: nothing breaks

    def test_k3s_runs_it_before_starting(self):
        unit = (ROOT / "os/rootfs/layers/base/usr/lib/systemd/system/k3s.service").read_text()
        pre = [l for l in unit.splitlines() if l.startswith("ExecStartPre=")]
        self.assertIn("ExecStartPre=/usr/lib/onemind/k3s-starter-images", pre)
        self.assertLess(unit.index("k3s-airgap-images.tar.zst"), unit.index("k3s-starter-images"))
        self.assertTrue(os.access(LINK, os.X_OK))


class ImageWiring(unittest.TestCase):
    def test_the_image_build_fetches_for_the_target_cpu_and_copies_into_the_slot(self):
        cf = (ROOT / "os/rootfs/Containerfile").read_text()
        self.assertIn("FROM onemind-buildbase AS starter-images", cf)
        self.assertIn('fetch-starter-images.py "$TARGETARCH"', cf)
        self.assertIn('--released-at "$MAN_DATE_EPOCH"', cf)
        self.assertIn("COPY --from=starter-images /out/ /usr/lib/onemind/starter-images/", cf)
        self.assertIn("apt-get install -y python3", cf)  # Debian's own python3; recommends are off


class F47(unittest.TestCase):
    def setUp(self):
        self.fb = load(ROOT / "test/qemu/firstboot.py", "firstboot_f47")

    GOOD = "\n".join("F47 " + l for l in [
        "index_ok=True", "lists_app=True", "files_ok=True", "imported=True", "plan_code=200", "plan_offline=True",
        "app.install_code=201", "app.install_state0=awaiting_approval", "app.install_scan_confirm=asked",
        "app.install_approve=200", "install=succeeded", "pods_ready=True", "events_read=True", "pulled_nothing=True",
        "app.remove_code=201", "app.remove_state0=awaiting_approval", "app.remove_approve=200", "remove=succeeded",
        "gone=True"])

    def test_preregistered_and_wired(self):
        crit = (ROOT / "test/qemu/CRITERIA-FIRSTBOOT.md").read_text()
        self.assertIn("| F47 |", crit)
        self.assertIn(hashlib.sha256(crit.encode()).hexdigest() + "  CRITERIA-FIRSTBOOT.md",
                      (ROOT / "test/qemu/PREREGISTRATION.sha256").read_text())
        self.assertIn("f47(vm, token)", (ROOT / "test/qemu/firstboot.py").read_text())

    def test_a_clean_offline_install_passes(self):
        self.assertTrue(all(self.fb.f47_judge(self.GOOD).values()), self.fb.f47_judge(self.GOOD))

    def test_any_miss_fails(self):
        for k, bad in [("pulled_nothing=True", "pulled_nothing=False"), ("imported=True", "imported=False"),
                       ("plan_offline=True", "plan_offline=False"), ("lists_app=True", "lists_app=False"),
                       ("install=succeeded", "install=failed"), ("gone=True", "gone=False"),
                       ("files_ok=True", "files_ok=False"), ("events_read=True", "events_read=False")]:
            self.assertFalse(all(self.fb.f47_judge(self.GOOD.replace(k, bad)).values()), bad)
        self.assertFalse(all(self.fb.f47_judge("").values()))


if __name__ == "__main__":
    unittest.main()
