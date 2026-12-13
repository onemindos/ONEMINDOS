# SPDX-License-Identifier: Apache-2.0
"""Lane L1: os/assemble/trial-images.py makes the UTM bundle, OVA and VHDX plan right.

qemu-img is replaced by a recorder that writes a small marker file, so the packaging (tar order, zip layout,
plist, OVF, checksums, source check) is tested for real and the disk conversion is only checked by its command
line. The conversion itself runs in CI (image workflow, trial job); no VM or image build runs here.
"""
import hashlib, importlib.util, lzma, os, plistlib, re, sys, tarfile, tempfile, unittest, zipfile
import xml.dom.minidom as minidom
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("trial_images", ROOT / "os" / "assemble" / "trial-images.py")
ti = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ti)

RAW = b"\x00" * 4096 + b"onemind-disk" + b"\x00" * 4096


class Recorder:
    """Stands in for qemu-img: records the command and writes the destination so later steps find it."""
    def __init__(self):
        self.cmds = []

    def __call__(self, cmd):
        self.cmds.append(cmd)
        Path(cmd[-1]).write_bytes(b"converted:" + cmd[cmd.index("-O") + 1].encode())


def make_src(d, xz=True, sums=True, bad_sum=False):
    name = "onemind-x86_64-efi-0.1.0-dev.7"
    if xz:
        f = Path(d, name + ".img.xz")
        f.write_bytes(lzma.compress(RAW))
    else:
        f = Path(d, name + ".img")
        f.write_bytes(RAW)
    if sums:
        h = "0" * 64 if bad_sum else hashlib.sha256(f.read_bytes()).hexdigest()
        Path(d, "SHA256SUMS").write_text(f"{h}  {f.name}\n")
    return name


class Plan(unittest.TestCase):
    def test_boards_and_formats(self):
        self.assertEqual(ti.plan("arm64-efi"), ["qcow2", "utm"])
        self.assertEqual(ti.plan("x86_64-efi"), ["qcow2", "vhdx", "ova"])

    def test_unknown_board_refused(self):
        with self.assertRaises(SystemExit):
            ti.plan("rpi5")

    def test_every_planned_board_has_an_efi_board_yaml(self):
        # the OVF/UTM configs below switch UEFI on, so a trial board must really boot via EFI
        for b in ti.PLAN:
            self.assertIn("efi", (ROOT / "os" / "boards" / b / "board.yaml").read_text().split("route:")[0] + b)


class Build(unittest.TestCase):
    def run_build(self, board="x86_64-efi", **kw):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        src, out = Path(d.name, "src"), Path(d.name, "out")
        src.mkdir()
        name = make_src(src, **kw)
        rec = Recorder()
        r = ti.build(board, str(src), str(out), run=rec, run_json=lambda p: 34359738368, can_stamp=False)
        return name, out, rec, r

    def test_x86_makes_qcow2_vhdx_ova_with_checksums(self):
        name, out, rec, r = self.run_build()
        self.assertEqual(sorted(r["files"]), sorted([name + ".qcow2", name + ".vhdx", name + ".ova"]))
        self.assertTrue(r["source_verified"])
        sums = ti.read_sums(str(out / "SHA256SUMS-trial"))
        self.assertEqual(sorted(sums), sorted(r["files"]))
        for f, h in sums.items():
            self.assertEqual(h, hashlib.sha256((out / f).read_bytes()).hexdigest())

    def test_conversion_command_lines(self):
        _, _, rec, _ = self.run_build()
        fmts = {c[c.index("-O") + 1]: c for c in rec.cmds}
        self.assertEqual(set(fmts), {"qcow2", "vhdx", "vmdk"})
        self.assertIn("subformat=dynamic", fmts["vhdx"])
        self.assertIn("subformat=streamOptimized", fmts["vmdk"])
        self.assertIn("-c", fmts["qcow2"])
        for c in rec.cmds:
            self.assertEqual(c[:2], ["qemu-img", "convert"])
            self.assertEqual(c[c.index("-f") + 1], "raw")

    def test_xz_source_is_decompressed_to_the_raw_bytes(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        name = make_src(d.name)
        raw = ti.to_raw(str(Path(d.name, name + ".img.xz")), d.name)
        self.assertEqual(Path(raw).read_bytes(), RAW)

    def test_raw_img_source_works_and_work_dir_is_removed(self):
        name, out, rec, r = self.run_build(xz=False)
        self.assertFalse((out / ".work").exists())
        self.assertIn(name + ".ova", r["files"])

    def test_wrong_source_checksum_refused_and_nothing_converted(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        src = Path(d.name, "src"); src.mkdir()
        make_src(src, bad_sum=True)
        rec = Recorder()
        with self.assertRaises(SystemExit) as e:
            ti.build("x86_64-efi", str(src), str(Path(d.name, "out")), run=rec, can_stamp=False)
        self.assertIn("does not match", str(e.exception))
        self.assertEqual(rec.cmds, [])

    def test_missing_sums_file_still_builds_but_says_unverified(self):
        _, _, _, r = self.run_build(sums=False)
        self.assertFalse(r["source_verified"])

    def test_empty_source_dir_refused(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        with self.assertRaises(SystemExit):
            ti.build("x86_64-efi", d.name, str(Path(d.name, "o")), run=Recorder(), can_stamp=False)

    def test_ova_has_descriptor_first_then_vmdk(self):
        name, out, _, _ = self.run_build()
        with tarfile.open(out / (name + ".ova")) as t:
            self.assertEqual(t.getnames(), [name + ".ovf", name + ".vmdk"])
            ovf = t.extractfile(name + ".ovf").read().decode()
        doc = minidom.parseString(ovf)  # well-formed XML
        self.assertIn(f'ovf:href="{name}.vmdk"', ovf)
        self.assertIn('ovf:capacity="%d"' % len(RAW), ovf)
        self.assertIn('vmw:key="firmware" vmw:value="efi"', ovf)
        self.assertEqual(doc.documentElement.getAttribute("xmlns:vmw"), "http://www.vmware.com/schema/ovf")
        self.assertNotIn("@", re.sub(r"[\w.-]+@[\w.-]+", "", ovf))  # no unreplaced @TOKEN@

    def test_ova_sizing_matches_the_docs_promise(self):
        ovf = ti.ovf_text("n", 1)
        self.assertIn("<rasd:VirtualQuantity>2</rasd:VirtualQuantity>", ovf)
        self.assertIn("<rasd:VirtualQuantity>4096</rasd:VirtualQuantity>", ovf)

    def test_arm64_makes_utm_zip_with_config_and_disk(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        src, out = Path(d.name, "src"), Path(d.name, "out"); src.mkdir()
        name = "onemind-arm64-efi-0.1.0-dev.7"
        Path(src, name + ".qcow2").write_bytes(b"QFI\xfb-arm64")
        r = ti.build("arm64-efi", str(src), str(out), run=Recorder(), can_stamp=False)
        self.assertEqual(sorted(r["files"]), [name + ".qcow2", name + ".utm.zip"])
        with zipfile.ZipFile(out / (name + ".utm.zip")) as z:
            self.assertEqual(sorted(z.namelist()), [f"{name}.utm/Data/{name}.qcow2", f"{name}.utm/config.plist"])
            cfg = plistlib.loads(z.read(f"{name}.utm/config.plist"))
            self.assertEqual(z.read(f"{name}.utm/Data/{name}.qcow2"), b"QFI\xfb-arm64")
        self.assertEqual(cfg["System"]["Architecture"], "aarch64")
        self.assertTrue(cfg["QEMU"]["UEFIBoot"])
        self.assertEqual(cfg["Drive"][0]["ImageName"], name + ".qcow2")
        self.assertEqual(cfg["Drive"][0]["Interface"], "VirtIO")
        self.assertEqual((cfg["System"]["CPUCount"], cfg["System"]["MemorySize"]), (2, 4096))
        self.assertEqual(cfg["Network"][0]["Mode"], "Shared")

    def test_utm_machine_uuid_is_valid(self):
        import uuid
        uuid.UUID(ti.utm_config("n", "d.qcow2")["Information"]["UUID"])


class Workflow(unittest.TestCase):
    """The trial job must stay off pull requests so the normal image job time does not grow."""
    def setUp(self):
        import yaml
        self.wf = yaml.safe_load((ROOT / ".github" / "workflows" / "image.yml").read_text())

    def test_trial_job_is_gated_off_pull_requests(self):
        job = self.wf["jobs"]["trial"]
        cond = job["if"]
        self.assertIn("refs/heads/main", cond)
        self.assertIn("schedule", cond)
        self.assertIn("inputs.trial", cond)
        self.assertNotIn("pull_request'", cond.replace("!=", ""))
        # `image` built the files it converts; `scope` says whether this run also built arm64-efi (a full dispatch),
        # because since 2026-12-08 every other run builds x86_64-efi only (tier 1; test_boards_weekly.py).
        self.assertEqual(job["needs"], ["scope", "image"])
        self.assertIn("needs.image.result == 'success'", cond)

    def test_dispatch_input_defaults_off(self):
        inp = self.wf[True if True in self.wf else "on"]["workflow_dispatch"]["inputs"]["trial"]
        self.assertIs(inp["default"], False)

    def test_no_release_publishing_or_signing_in_trial_job(self):
        txt = str(self.wf["jobs"]["trial"]).lower()
        for bad in ("gh release", "cosign", "gpg", "secrets."):
            self.assertNotIn(bad, txt)
        self.assertEqual(self.wf["jobs"]["trial"]["permissions"], {"contents": "read"})


if __name__ == "__main__":
    unittest.main()


def gpt_disk(path, esp_lba=2048):
    """A tiny raw disk with a GPT header and one ESP entry (enough for esp_offset; no filesystem)."""
    import struct
    entries_lba = 2
    hdr = bytearray(92)
    hdr[:8] = b"EFI PART"
    hdr[72:88] = struct.pack("<QII", entries_lba, 128, 128)
    other = bytearray(128); other[:16] = b"\x01" * 16; other[32:40] = struct.pack("<Q", 100)  # a non-ESP entry first
    esp = bytearray(128); esp[:16] = ti.ESP_TYPE_GUID; esp[32:40] = struct.pack("<Q", esp_lba)
    disk = bytearray(512 * 4)
    disk[512:512 + 92] = hdr
    disk[1024:1024 + 256] = bytes(other) + bytes(esp)
    Path(path).write_bytes(bytes(disk))


class StampTrialFlag(unittest.TestCase):
    """L5: the packager writes `trial = yes` into onemind.conf on the ESP when mtools is there (CI), else says why not."""

    def test_with_trial_line_adds_replaces_and_keeps_the_rest(self):
        self.assertEqual(ti.with_trial_line(""), "trial = yes\n")
        self.assertEqual(ti.with_trial_line("role = hub\n"), "role = hub\ntrial = yes\n")
        self.assertEqual(ti.with_trial_line("trial = no\nname = X\n# trial = yes\ntrial=yes\n"), "name = X\ntrial = yes\n")

    def test_esp_offset_finds_the_esp_entry_and_none_without_gpt(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        gpt_disk(Path(d.name, "a.img"), esp_lba=2048)
        self.assertEqual(ti.esp_offset(str(Path(d.name, "a.img"))), 2048 * 512)
        Path(d.name, "b.img").write_bytes(RAW)
        self.assertIsNone(ti.esp_offset(str(Path(d.name, "b.img"))))

    def test_without_mtools_it_says_so_and_runs_nothing(self):
        cmds = []
        msg = ti.stamp_trial_conf("x", run=cmds.append, which=lambda n: None)
        self.assertTrue(msg.startswith("not stamped: mtools"))
        self.assertIn("onemind.trial=1", msg)
        self.assertEqual(cmds, [])

    def test_no_esp_is_reported_not_fatal(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        Path(d.name, "b.img").write_bytes(RAW)
        cmds = []
        msg = ti.stamp_trial_conf(str(Path(d.name, "b.img")), run=cmds.append, which=lambda n: "/x/" + n)
        self.assertIn("no GPT", msg)
        self.assertEqual(cmds, [])

    def test_stamp_runs_mcopy_on_the_esp_with_the_merged_conf(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        img = Path(d.name, "a.img"); gpt_disk(img)
        seen = {}

        def run(cmd):
            seen["cmd"] = cmd
            seen["text"] = Path(cmd[-2]).read_text()

        msg = ti.stamp_trial_conf(str(img), run=run, which=lambda n: "/x/" + n, mtype=lambda i: "role = hub\n")
        self.assertTrue(msg.startswith("stamped"))
        self.assertEqual(seen["cmd"][:4], ["mcopy", "-o", "-i", f"{img}@@{2048 * 512}"])
        self.assertEqual(seen["cmd"][-1], "::onemind.conf")
        self.assertEqual(seen["text"], "role = hub\ntrial = yes\n")
        self.assertFalse(Path(seen["cmd"][-2]).exists())  # temp file removed

    def test_build_stamps_a_copy_never_the_ci_artifact_and_reports_it(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        src, out = Path(d.name, "src"), Path(d.name, "out"); src.mkdir()
        f = Path(src, "onemind-x86_64-efi-0.1.0-dev.7.img"); gpt_disk(f)
        before = f.read_bytes()
        stamped = []
        r = ti.build("x86_64-efi", str(src), str(out), run=Recorder(), run_json=lambda p: 1,
                     stamp=lambda raw: stamped.append(raw) or "stamped: test", can_stamp=True)
        self.assertEqual(r["trial_flag"], "stamped: test")
        self.assertEqual(len(stamped), 1)
        self.assertNotEqual(stamped[0], str(f))      # a work copy, which is removed afterwards
        self.assertEqual(f.read_bytes(), before)
        self.assertFalse((out / ".work").exists())

    def test_build_reports_not_stamped_when_mtools_is_missing(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        src = Path(d.name, "src"); src.mkdir()
        make_src(src, xz=False)
        r = ti.build("x86_64-efi", str(src), str(Path(d.name, "o")), run=Recorder(), run_json=lambda p: 1, can_stamp=False)
        self.assertTrue(r["trial_flag"].startswith("not stamped"))
