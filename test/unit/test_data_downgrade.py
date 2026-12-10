# SPDX-License-Identifier: Apache-2.0
"""A downgrade never damages a newer data disk (#1117).

Three parts, each run here against stub system tools in a scratch directory:
  - every update bundle says which data disk format it reads ([meta.onemind] data-format, from the image's
    data-format file); a bundle without it is from before #1117 and reads only format 1 (ext4);
  - rauc-pre-install, the RUNNING system's handler, refuses a bundle that cannot read this box's data disk,
    before it writes the trial marker or anything else;
  - onemind-data-check writes the format marker on a good boot (raised, never lowered), and a version that finds a
    newer format refuses to write to the disk: recovery mode with reason data-too-new, the disk remounted read-only.
What only a boot proves (RAUC really aborting, GRUB walking back to the newer slot) is in CRITERIA-DATAFAIL's
plan in the PR, UNVERIFIED here."""
import configparser, os, re, shutil, stat, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "os", "assemble"))
PRE = os.path.join(ROOT, "os", "rauc", "handlers", "rauc-pre-install")
CHECK = os.path.join(ROOT, "os", "recovery", "onemind-data-check")
FORMAT_FILE = os.path.join(ROOT, "os", "rootfs", "layers", "base", "usr", "lib", "onemind", "data-format")


def read(p):
    with open(os.path.join(ROOT, p)) as f:
        return f.read()


def put(p, text):
    with open(p, "w") as f:
        f.write(text)


def image_format():
    return int(re.search(r"(?m)^ONEMIND_DATA_FORMAT=([0-9]+)$", read(FORMAT_FILE)).group(1))


# Stand-ins for the Linux tools the scripts call. Each answers from environment variables the test sets.
STUBS = {
    "findmnt": """#!/bin/sh
case "$*" in
  *--fstab*) echo "PARTLABEL=onemind-data" ;;
  *OPTIONS*) echo "${FAKE_OPTIONS:-rw,noatime}" ;;
  *FSTYPE*) [ -n "${FAKE_FSTYPE:-}" ] && echo "$FAKE_FSTYPE" ;;
  *SOURCE*) [ -n "${FAKE_SOURCE:-}" ] && echo "$FAKE_SOURCE" ;;
esac
exit 0
""",
    "mountpoint": """#!/bin/sh
for a in "$@"; do last=$a; done
for m in ${FAKE_MOUNTED:-}; do [ "$m" = "$last" ] && exit 0; done
exit 1
""",
    "findfs": "#!/bin/sh\necho /dev/fake-data\n",
    "blkid": "#!/bin/sh\n[ -n \"${FAKE_BLKID:-}\" ] && echo \"$FAKE_BLKID\"\nexit 0\n",
    "mount": "#!/bin/sh\necho \"mount $*\" >> \"$FAKE_LOG\"\nexit 0\n",
    "stat": "#!/bin/sh\necho 755\n",
    "sync": "#!/bin/sh\nexit 0\n",
}


class Scratch(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.bin = os.path.join(self.d, "bin")
        os.makedirs(self.bin)
        for name, body in STUBS.items():
            p = os.path.join(self.bin, name)
            put(p, body)
            os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
        self.log = os.path.join(self.d, "calls.log")
        put(self.log, "")

    def tearDown(self):
        shutil.rmtree(self.d)

    def env(self, **extra):
        return {"PATH": self.bin + os.pathsep + os.environ["PATH"], "FAKE_LOG": self.log,
                "ONEMIND_CONSOLE": os.devnull, **extra}


class Bundle(unittest.TestCase):
    def test_every_bundle_says_which_data_format_it_reads(self):
        import assemble
        self.assertEqual(assemble.data_format(), image_format())
        for efi in (False, True):
            c = configparser.ConfigParser(interpolation=None)
            c.read_string(assemble.bundle_manifest(assemble.load_board("x86_64-efi"), "3", "verity", efi=efi))
            self.assertEqual(c["meta.onemind"]["data-format"], str(image_format()))
        # The Raspberry Pi 5 writes its own manifest; it carries the same metadata.
        self.assertIn("A.bundle_meta()", read("os/boards/rpi5/assemble_rpi5.py"))

    def test_this_image_reads_btrfs_and_luks2(self):
        self.assertGreaterEqual(image_format(), 2, "#975 made /data btrfs (in LUKS2 on a TPM box): format 2")


class PreInstall(Scratch):
    def install(self, manifest_extra="", marker=None, fstype="", source=""):
        root = os.path.join(self.d, "root")
        bundle = os.path.join(self.d, "bundle")
        for p in (os.path.join(root, "data", "onemind"), bundle):
            os.makedirs(p, exist_ok=True)
        if marker is not None:
            put(os.path.join(root, "data", "onemind", "data-format"), f"format={marker}\nwritten_by=9\n")
        put(os.path.join(bundle, "manifest.raucm"), 
            "[update]\ncompatible=onemind-x86_64-efi\nversion=3\n\n[bundle]\nformat=verity\n" + manifest_extra)
        r = subprocess.run(["sh", PRE], capture_output=True, text=True, timeout=20, env=self.env(
            ONEMIND_ROOT=root, RAUC_TARGET_SLOTS="1", RAUC_SLOT_BOOTNAME_1="B", RAUC_BUNDLE_MOUNT_POINT=bundle,
            FAKE_FSTYPE=fstype, FAKE_SOURCE=source))
        return r, os.path.join(root, "data", "onemind", "pending")

    def test_refuses_a_pre_1117_bundle_on_a_btrfs_or_luks2_box(self):
        for case in (dict(fstype="btrfs"), dict(fstype="btrfs", source="/dev/mapper/onemind-data"), dict(marker=2)):
            r, pending = self.install(**case)
            self.assertEqual(r.returncode, 1, (case, r.stderr))
            self.assertIn("REFUSED version 3", r.stderr)
            self.assertIn("Nothing was changed", r.stderr)
            self.assertFalse(os.path.exists(pending), f"{case}: a refused bundle leaves no trial marker")

    def test_refuses_a_bundle_older_than_the_marker_even_if_the_mount_looks_old(self):
        r, pending = self.install("\n[meta.onemind]\ndata-format=2\n", marker=3, fstype="btrfs")
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertFalse(os.path.exists(pending))

    def test_installs_a_bundle_that_reads_the_disk(self):
        r, pending = self.install("\n[meta.onemind]\ndata-format=2\n", marker=2, fstype="btrfs",
                                  source="/dev/mapper/onemind-data")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(read(pending), "B 3\n")

    def test_an_ext4_box_still_takes_an_old_bundle(self):
        # Boxes installed before #975 keep ext4 for good (data_encrypt.py never converts): downgrades stay allowed.
        r, pending = self.install(fstype="ext4", marker=1)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(read(pending), "B 3\n")

    def test_a_garbled_number_falls_back_to_the_safe_side(self):
        r, pending = self.install("\n[meta.onemind]\ndata-format=two\n", fstype="btrfs")
        self.assertEqual(r.returncode, 1, r.stderr)


class DataCheck(Scratch):
    def check(self, *, marker=None, fstype="btrfs", source="/dev/disk/by-partlabel/onemind-data", mounted=True,
              blkid="", reads=None):
        data = os.path.join(self.d, "data")
        run = os.path.join(self.d, "run")
        os.makedirs(os.path.join(data, "onemind"), exist_ok=True)
        if marker is not None:
            put(os.path.join(data, "onemind", "data-format"), f"format={marker}\n")
        fstab = os.path.join(self.d, "fstab")
        put(fstab, "# no binds in this test\n")
        fmt = FORMAT_FILE
        if reads is not None:  # an older version that reads only up to `reads`
            fmt = os.path.join(self.d, "data-format")
            put(fmt, f"ONEMIND_DATA_FORMAT={reads}\n")
        r = subprocess.run(["bash", CHECK], capture_output=True, text=True, timeout=20, env=self.env(
            ONEMIND_DATA=data, ONEMIND_RECOVERY_RUN=run, ONEMIND_FSTAB=fstab, ONEMIND_DATA_FORMAT_FILE=fmt,
            ONEMIND_ESP=os.path.join(self.d, "esp"), FAKE_MOUNTED=data if mounted else "", FAKE_FSTYPE=fstype,
            FAKE_SOURCE=source, FAKE_BLKID=blkid))
        status = os.path.join(run, "status")
        return r, data, (read(status) if os.path.exists(status) else "")

    def marker(self, data):
        return read(os.path.join(data, "onemind", "data-format"))

    def test_a_good_boot_writes_the_marker(self):
        r, data, status = self.check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(status, "")
        self.assertTrue(self.marker(data).startswith("format=2\n"))
        r, data, _ = self.check(fstype="ext4")  # marker 2 already there: never lowered
        self.assertTrue(self.marker(data).startswith("format=2\n"))

    def test_an_ext4_box_is_marked_format_1(self):
        r, data, _ = self.check(fstype="ext4")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(self.marker(data).startswith("format=1\n"))

    def test_a_newer_marker_is_refused_without_a_single_write(self):
        r, data, status = self.check(marker=9)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("REASON=data-too-new", status)
        self.assertIn("newer\\ OneMind\\ version", status)  # the status file is shell-quoted (%q)
        self.assertFalse(os.path.exists(os.path.join(data, "onemind", ".boot-probe")), "not even the boot probe")
        self.assertEqual(self.marker(data), "format=9\n", "the newer marker is left exactly as it was")
        calls = read(self.log)
        self.assertIn("-o remount,ro " + data, calls)
        self.assertIn("-t tmpfs", calls, "recovery mode still gets its RAM state over the read-only binds")

    def test_a_mounted_btrfs_disk_is_refused_without_a_marker(self):
        r, data, status = self.check(reads=1, fstype="btrfs")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("REASON=data-too-new", status)
        self.assertFalse(os.path.exists(os.path.join(data, "onemind", ".boot-probe")))
        self.assertFalse(os.path.exists(os.path.join(data, "onemind", "data-format")))
        self.assertIn("-o remount,ro " + data, read(self.log))

    def test_a_mounted_encrypted_disk_is_refused_with_an_old_marker(self):
        r, data, status = self.check(reads=1, marker=1, fstype="ext4", source="/dev/mapper/onemind-data")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("REASON=data-too-new", status)
        self.assertFalse(os.path.exists(os.path.join(data, "onemind", ".boot-probe")))
        self.assertEqual(self.marker(data), "format=1\n")
        self.assertIn("-o remount,ro " + data, read(self.log))

    def test_an_older_version_names_a_disk_it_cannot_open(self):
        # A version that reads only ext4, booted against a LUKS2 disk it cannot mount (the #1117 case, for every
        # version from this change on).
        r, _, status = self.check(mounted=False, reads=1, blkid="crypto_LUKS")
        self.assertEqual(r.returncode, 1)
        self.assertIn("REASON=data-too-new", status)
        r, _, status = self.check(mounted=False, blkid="crypto_LUKS")  # this version reads it: plain unmountable
        self.assertIn("REASON=unmountable", status)
        r, _, status = self.check(mounted=False, reads=1, blkid="")    # no signature at all: not "too new"
        self.assertIn("REASON=unmountable", status)


class Wiring(unittest.TestCase):
    def test_recovery_explains_and_never_pins_the_older_slot(self):
        rec = read("os/recovery/onemind-recovery")
        branch = rec[rec.index("data-too-new:*)"):rec.index("*:committed|*:fell-back)")]
        self.assertNotIn("mark-good", branch, "the try counter must run out so GRUB returns to the newer slot")
        self.assertIn("data-too-new) WHAT=", rec)
        self.assertIn("newer OneMind version", rec)

    def test_gate_never_reoffers_a_version_older_than_the_disk(self):
        gate = read("os/gate/onemind-health-gate")
        self.assertIn('reason=data-too-new', gate)
        i = gate.index('reason=data-too-new')
        self.assertIn("verdict=image-bad", gate[i:i + 300])

    def test_refusal_comes_before_any_write(self):
        pre = read("os/rauc/handlers/rauc-pre-install")
        self.assertLess(pre.index("REFUSED"), pre.index('mkdir -p "$R/data/onemind"'))


if __name__ == "__main__":
    unittest.main()
