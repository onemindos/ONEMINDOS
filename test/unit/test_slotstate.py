# SPDX-License-Identifier: Apache-2.0
"""Lane S part S-K: the battery reads slot state on both boot routes (test/qemu/slotstate.py, CRITERIA.md section 5).

No VM. Canned grubenv and efibootmgr output go through the two readers; the EFI reader is checked against the health
gate's own (os/gate/gate-slot-env-efi, run with a fake efibootmgr), so the battery and the gate cannot drift apart.
That the readings match a real OVMF after `rauc install` is the KVM battery's job (UNVERIFIED here).
"""
import importlib.util, os, re, shutil, stat, subprocess, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
QEMU = os.path.join(ROOT, "test", "qemu")


def text(path):
    with open(path) as f:
        return f.read()


def put(path, data):
    with open(path, "w") as f:
        f.write(data)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ss = load("slotstate", os.path.join(QEMU, "slotstate.py"))

# efibootmgr 18 output shape: the label ends at a tab before the device path.
EFI_ENTRIES = ("Boot0000* UiApp\tFvVol(7cb8bdc9-f8eb-4f34-aaea-3ee4af6516a1)/FvFile(462caa21-7614-4503-836e-8ab6f4662331)\n"
               "Boot0001* A\tHD(1,GPT,0b3c1d4e-0000-4000-8000-000000000001,0x800,0x100000)/File(\\EFI\\onemind\\A.efi)\n"
               "Boot0002* B\tHD(1,GPT,0b3c1d4e-0000-4000-8000-000000000001,0x800,0x100000)/File(\\EFI\\onemind\\B.efi)\n")
# A committed, nothing pending.
COMMITTED_A = "BootCurrent: 0001\nTimeout: 0 seconds\nBootOrder: 0001,0002,0000\n" + EFI_ENTRIES
# `rauc install` to B: BootNext=B, A still first in BootOrder (A stays the fall-back).
TRIAL_B = "BootCurrent: 0001\nBootNext: 0002\nTimeout: 0 seconds\nBootOrder: 0001,0002,0000\n" + EFI_ENTRIES
# The trial of A failed and the gate on B marked A bad: A is out of BootOrder.
FELL_BACK_TO_B = "BootCurrent: 0002\nTimeout: 0 seconds\nBootOrder: 0002,0000\n" + EFI_ENTRIES
# B committed after an update: B first.
COMMITTED_B = "BootCurrent: 0002\nTimeout: 0 seconds\nBootOrder: 0002,0001,0000\n" + EFI_ENTRIES
CASES = {"committed_a": COMMITTED_A, "trial_b": TRIAL_B, "fell_back_to_b": FELL_BACK_TO_B, "committed_b": COMMITTED_B}


class GrubReader(unittest.TestCase):
    def test_whole_lines_only_and_escapes_stripped(self):
        out = ("\x1b[?2004l\rORDER=A B\nA_OK=1\nA_TRY=0\nB_OK=1\nB_TRY=0\nnoise A_OK=0\n"
               "root@onemind:~# grub-editenv list\n")
        self.assertEqual(ss.grub_env(out.replace("\r", "")),
                         ["A_OK=1", "A_TRY=0", "B_OK=1", "B_TRY=0", "ORDER=A B"])

    def test_battery_keeps_the_old_name(self):
        battery = load("battery", os.path.join(QEMU, "run-tests.py"))
        self.assertIs(battery.envkv, battery.slotstate.grub_env)
        self.assertEqual(battery.ENV, ss.GRUB.env_cmd)
        self.assertIn("grubenv", battery.ENV)


class EfiReader(unittest.TestCase):
    def test_committed_a(self):
        self.assertEqual(ss.efi_env(COMMITTED_A), ["A_OK=1", "A_TRY=0", "B_OK=1", "B_TRY=0", "ORDER=A B"])

    def test_trial_b(self):
        self.assertEqual(ss.efi_env(TRIAL_B), ["A_OK=1", "A_TRY=0", "B_OK=1", "B_TRY=1", "ORDER=A B"])

    def test_fell_back(self):
        # T6/T7 on the UKI route: "the slot state shows A_OK=0" (CRITERIA.md section 5).
        env = ss.efi_env(FELL_BACK_TO_B)
        self.assertIn("A_OK=0", env)
        self.assertIn("ORDER=B", env)

    def test_tabs_expanded_by_the_console(self):
        # A serial console can turn the tab into spaces; the label must still read A and B.
        spaced = TRIAL_B.replace("\t", "    ")
        self.assertEqual(ss.efi_env(spaced), ss.efi_env(TRIAL_B))
        single = TRIAL_B.replace("\t", " ")
        self.assertEqual(ss.efi_env(single), ss.efi_env(TRIAL_B))

    def test_escape_sequences_and_carriage_returns(self):
        noisy = "\x1b[?2004l" + TRIAL_B.replace("\n", "\r\n")
        self.assertEqual(ss.efi_env(noisy), ss.efi_env(TRIAL_B))

    def test_lower_case_hex(self):
        self.assertEqual(ss.efi_env(TRIAL_B.replace("BootNext: 0002", "BootNext: 000a")
                                    .replace("Boot0002* B", "Boot000A* B").replace("0001,0002", "0001,000a")),
                         ["A_OK=1", "A_TRY=0", "B_OK=1", "B_TRY=1", "ORDER=A B"])

    def test_no_slot_entries_reads_empty(self):
        # T2/T11 compare before == after != []: two unreadable states must never pass as "unchanged".
        self.assertEqual(ss.efi_env("BootCurrent: 0000\nBootOrder: 0000\n" + EFI_ENTRIES.splitlines()[0] + "\n"), [])
        self.assertEqual(ss.efi_env(""), [])

    def test_label_must_be_exact(self):
        self.assertEqual(ss.parse_efi("Boot0005* Abc\tHD(1)\nBootOrder: 0005\n")["A"], None)

    def test_secureboot_harness_uses_the_same_parser(self):
        # secureboot.py imports run-tests.py; reading its source is enough here (no QEMU, no firmware on a Mac).
        src = text(os.path.join(QEMU, "secureboot.py"))
        self.assertIn("parse_efi = battery.slotstate.parse_efi", src)
        self.assertNotIn("def parse_efi", src)


@unittest.skipUnless(shutil.which("bash") and shutil.which("awk"), "needs bash and awk")
class EfiReaderAgreesWithTheGate(unittest.TestCase):
    """os/gate/gate-slot-env-efi's envget, run against a fake efibootmgr, gives the same OK/TRY values."""

    def gate_env(self, text):
        with tempfile.TemporaryDirectory() as d:
            put(os.path.join(d, "out.txt"), text)
            fake = os.path.join(d, "efibootmgr")
            put(fake, f"#!/bin/sh\ncat '{d}/out.txt'\n")
            os.chmod(fake, stat.S_IRWXU)
            script = (f". '{ROOT}/os/gate/gate-slot-env-efi'; "
                      "for k in A_OK A_TRY B_OK B_TRY; do echo \"$k=$(envget $k)\"; done")
            r = subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                               env={"PATH": d + os.pathsep + "/usr/bin:/bin"}, check=True)
            return sorted(r.stdout.split())

    def test_every_case(self):
        for name, text in CASES.items():
            with self.subTest(name):
                ours = [x for x in ss.efi_env(text) if not x.startswith("ORDER=")]
                self.assertEqual(ours, self.gate_env(text))


class Routes(unittest.TestCase):
    def test_trial_boots(self):
        # GRUB: three tries; the firmware's BootNext: one (CRITERIA.md section 5, rauc v1.15.2 efi backend).
        self.assertEqual(ss.GRUB.trial_boots, 3)
        self.assertEqual(ss.EFI.trial_boots, 1)
        self.assertEqual(ss.EFI.env_cmd, "efibootmgr")
        self.assertTrue(re.search(ss.GRUB.boot_line, "GRUB-RAUC: try B B_TRY=2"))

    def test_for_fixtures(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIs(ss.for_fixtures(d), ss.GRUB)          # fixtures made before boot-route existed
            p = os.path.join(d, ss.ROUTE_FILE)
            for word, route in (("efi\n", ss.EFI), ("grub", ss.GRUB)):
                put(p, word)
                self.assertIs(ss.for_fixtures(d), route)
            put(p, "uki\n")
            with self.assertRaises(ValueError):
                ss.for_fixtures(d)

    def test_td3_boots(self):
        # CRITERIA-DATAFAIL.md section 2 (GRUB: three trial boots) and section 4 (UKI route: one).
        self.assertEqual(ss.td3_boots(ss.GRUB, "A", "B"), [("A", "trial")] * 3 + [("B", "fell-back")])
        self.assertEqual(ss.td3_boots(ss.EFI, "A", "B"), [("A", "trial"), ("B", "fell-back")])

    def test_slot_env_follows_the_vm_route(self):
        battery = load("battery", os.path.join(QEMU, "run-tests.py"))

        class FakeVM:
            def __init__(self, route, out):
                self.route, self.out, self.cmds = route, out, []

            def run(self, cmd, timeout=None):
                self.cmds.append(cmd)
                return 0, self.out

        vm = FakeVM(ss.EFI, TRIAL_B)
        self.assertEqual(battery.slot_env(vm), ss.efi_env(TRIAL_B))
        self.assertEqual(vm.cmds, ["efibootmgr"])
        vm = FakeVM(ss.GRUB, "A_OK=1\nA_TRY=0\nB_OK=0\nB_TRY=0\nORDER=A\n")
        self.assertEqual(battery.slot_env(vm), ["A_OK=1", "A_TRY=0", "B_OK=0", "B_TRY=0", "ORDER=A"])
        self.assertIn("grubenv", vm.cmds[0])


class FixturesAndCi(unittest.TestCase):
    """The fixtures record their route, and the jobs that need GRUB fixtures ask for them."""

    def test_mkfixtures_writes_the_route(self):
        src = text(os.path.join(QEMU, "mkfixtures.sh"))
        self.assertIn('echo "$ROUTE" > "$OUT/boot-route"', src)
        self.assertIn('ROUTE=grub; [ "${SECUREBOOT:-0}" = 1 ] && ROUTE=efi', src)
        self.assertNotIn("db.key\" \"$OUT", src)                 # only the public db certificate leaves the container

    def test_makefile_passes_the_route(self):
        mk = text(os.path.join(ROOT, "Makefile"))
        fixtures = mk.split("\nfixtures: tools\n", 1)[1].split("\n\n", 1)[0]
        self.assertIn("SECUREBOOT=$(SECUREBOOT)", fixtures)

    def test_bootlock_gets_grub_fixtures_in_ci(self):
        # bootlock.py refuses UKI-route fixtures; the smoke job must remake GRUB-route fixtures right before it.
        wf = text(os.path.join(ROOT, ".github", "workflows", "image.yml"))
        steps = wf.split("\n      - name: ")
        names = [s.split("\n", 1)[0] for s in steps]
        lock = next(i for i, n in enumerate(names) if n.startswith("Boot menu lock"))
        before = steps[lock - 1]
        # BUILD ONCE (CRITERIA.md section 11): the step before it unpacks the GRUB-route set build-fixtures-grub made,
        # checked by SHA-256; that job makes the set with SECUREBOOT=0.
        self.assertIn("kind: fixtures-grub", before)
        self.assertIn("needs.build-fixtures-grub.outputs.artifact_id", before)
        self.assertIn("needs.build-fixtures-grub.outputs.sha256", before)
        grub_job = wf.split("\n  build-fixtures-grub:\n", 1)[1].split("\n  build-secureboot-image:\n", 1)[0]
        self.assertIn("run: make fixtures BOARD=x86_64-efi UPTO=T1 SECUREBOOT=0 TOOLS=onemind-tools:ci", grub_job)
        self.assertIn("built-once.sh pack fixtures-grub built-once/fixtures-grub.tar", grub_job)
        # The UKI-route boot tests run before that, on the board's default (UKI-route) fixtures.
        for later in steps[lock + 1:]:
            for t in ("make firstboot", "make rollback", "make powercut"):
                self.assertNotIn(t, later)
        first = next(s for s in steps if s.startswith("Fixtures"))
        self.assertNotIn("SECUREBOOT=0", first)

    def test_ubuntu_hedge_stays_on_grub(self):
        nightly = text(os.path.join(ROOT, ".github", "workflows", "nightly.yml"))
        hedge = nightly.split("ubuntu-hedge:", 1)[1]
        self.assertIn("route: grub", hedge)
        wf = text(os.path.join(ROOT, ".github", "workflows", "battery.yml"))
        self.assertIn("inputs.route == 'grub' && 'SECUREBOOT=0'", wf)


class DataencPcr7(unittest.TestCase):
    def test_pcr7_bound(self):
        src = text(os.path.join(QEMU, "dataenc.py"))
        ns = {}
        exec(compile(re.search(r"^def pcr7_bound\(value\):\n(?:    .*\n|\n)+?(?=\S)", src, re.M).group(0), "pcr7", "exec"), ns)
        f = ns["pcr7_bound"]
        self.assertTrue(f("7"))
        self.assertTrue(f("7,11"))
        self.assertTrue(f("11;7"))
        self.assertFalse(f("17"))
        self.assertFalse(f("11"))
        self.assertFalse(f(""))
        self.assertFalse(f(None))


if __name__ == "__main__":
    unittest.main()
