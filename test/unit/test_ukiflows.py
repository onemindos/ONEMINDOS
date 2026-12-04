# SPDX-License-Identifier: Apache-2.0
"""Lane S part S-IJ (D-019): the boot lock, owner rollback, recovery mode and factory reset on the signed-UKI route.
The boot test itself (test/qemu/ukiflows.py, U1-U5) needs QEMU and runs in CI's image workflow; these tests check
its criteria are pre-registered, every criterion is recorded, the verdict rules match CRITERIA-UKIFLOWS.md, and the
make target and the CI step exist."""
import copy, hashlib, importlib.util, os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
Q = os.path.join(ROOT, "test", "qemu")


def rd(*p):
    with open(os.path.join(ROOT, *p)) as f:
        return f.read()


def load():
    spec = importlib.util.spec_from_file_location("ukiflows_harness", os.path.join(Q, "ukiflows.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def efi(current, nxt=None, order=("0001", "0002")):
    """A parse_efi() result: A is Boot0001, B is Boot0002."""
    return {"BootCurrent": current, "BootNext": nxt, "BootOrder": list(order), "A": "0001", "B": "0002",
            "A_line": "Boot0001* A HD(1)/\\EFI\\Linux\\onemind-A.efi", "B_line": "Boot0002* B HD(1)/\\EFI\\Linux\\onemind-B.efi"}


ON_A = efi("0001")
INSTALLED = efi("0001", nxt="0002")


class Criteria(unittest.TestCase):
    def test_criteria_file_matches_a_preregistered_hash(self):
        with open(os.path.join(Q, "CRITERIA-UKIFLOWS.md"), "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        self.assertIn(f"{digest}  CRITERIA-UKIFLOWS.md", rd("test", "qemu", "PREREGISTRATION.sha256"))

    def test_harness_records_every_criterion(self):
        src = rd("test", "qemu", "ukiflows.py")
        compile(src, "ukiflows.py", "exec")
        ids = re.findall(r"^\| (U\d+) \|", rd("test", "qemu", "CRITERIA-UKIFLOWS.md"), re.M)
        self.assertEqual(ids, ["U1", "U2", "U3", "U4", "U5"])
        for tid in ids:
            self.assertIn(f'record("{tid}"', src)

    def test_the_advice_pattern_matches_what_first_boot_prints(self):
        import sys
        sys.path.insert(0, os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "onemind"))
        import onemind_firstboot as fb
        h = load()
        for tail in (fb.FIRMWARE_LOCK_SB_ON, fb.FIRMWARE_LOCK_SB_OFF):
            line = fb.FIRMWARE_LOCK + tail
            self.assertRegex(line, h.ADVICE)
            self.assertIn("firmware admin password", line)
            self.assertNotIn(h.PW_LINE, line)


class Wiring(unittest.TestCase):
    def test_make_target_runs_the_harness_on_the_secure_boot_image(self):
        mk = rd("Makefile")
        rule = mk[mk.index("\nukiflows-test:"):]
        rule = rule[:rule.index("\n\n")]
        self.assertIn("ukiflows.py --images /out/secureboot-image", rule)
        self.assertIn("$(KVM)", rule)
        self.assertRegex(mk, r"\.PHONY:[^\n]*\bukiflows-test\b")

    def test_ci_runs_it_blocking_after_the_secure_boot_step(self):
        y = rd(".github", "workflows", "battery.yml")
        sb, uf = y.index("make secureboot-test"), y.index("make ukiflows-test")
        self.assertLess(sb, uf)
        step = y[y.rindex("- name:", 0, uf):uf]
        # Runs only when the Secure Boot step ran (that step carries `if: inputs.secureboot`), also after it failed.
        # Since the Secure Boot legs (2026-12-04, test/qemu/battery_legs.py): only in a leg that owns U cases, and in a
        # leg without SB cases when every earlier step passed (the SB step is skipped there on purpose).
        self.assertIn("if: ${{ !cancelled() && steps.cases.outputs.uki == 'true' && (steps.sbtest.outcome == 'success' || "
                      "steps.sbtest.outcome == 'failure' || (success() && inputs.secureboot && (inputs.part == 'all' || "
                      "inputs.part == 'secureboot') && steps.cases.outputs.sb != 'true')) }}", step)
        sbstep = y[y.rindex("- name:", 0, sb):sb]
        self.assertIn("id: sbtest", sbstep)
        self.assertIn("if: inputs.secureboot", sbstep)
        self.assertNotIn("continue-on-error", step)
        self.assertIn("out/ukiflows-${{ inputs.board }}/results.json", y)


class Verdicts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.h = load()

    def test_on_slot(self):
        self.assertTrue(self.h.on_slot(ON_A, "A"))
        self.assertFalse(self.h.on_slot(efi("0001", nxt="0002"), "A"), "a BootNext left over is not settled")
        self.assertFalse(self.h.on_slot(efi("0001", order=("0002", "0001")), "A"), "B leading is drift")
        self.assertFalse(self.h.on_slot(efi("0002", order=("0002", "0001")), "A"))
        self.assertFalse(self.h.on_slot(dict(ON_A, A=None), "A"))

    U1 = {"sb_on": True, "configured": True, "advice": 1, "advice_ok": True, "pw_lines": 0, "gate1": ("committed-boot", "A", "1"),
          "files": {"user.cfg": "no", "grub.cfg": "no", "pw": "no"}, "already": True, "gate2": ("committed-boot", "A", "1"),
          "advice2": 0, "pw_lines2": 0}

    def test_u1(self):
        self.assertTrue(self.h.u1_verdict(self.U1))
        for k, bad in (("advice", 2), ("advice", 0), ("advice_ok", False), ("pw_lines", 1), ("advice2", 1), ("pw_lines2", 1),
                       ("gate1", ("committed-boot", "B", "1")), ("gate2", ("fell-back", "A", "1")), ("already", False),
                       ("files", {"user.cfg": "yes", "grub.cfg": "no", "pw": "no"}),
                       ("files", {"user.cfg": "no", "grub.cfg": "no", "pw": "yes"})):
            self.assertFalse(self.h.u1_verdict(dict(self.U1, **{k: bad})), (k, bad))

    U2 = {"install_rc": 0, "installed": INSTALLED, "gate_b": ("mark-good", "B", "2"), "offered": True, "post": "202",
          "gate_rb": ("committed-boot", "A", "1"), "after_rb": ON_A, "bad": "2026-12-02T00:00:00Z_version=2_verdict=owner-rollback;",
          "pending": "no", "op": "succeeded", "gate_again": ("committed-boot", "A", "1"), "after_again": ON_A}

    def test_u2(self):
        self.assertTrue(self.h.u2_verdict(self.U2))
        b_again = efi("0002", order=("0002", "0001"))
        for k, bad in (("install_rc", 1), ("installed", ON_A), ("gate_b", ("fell-back", "A", "1")), ("offered", False),
                       ("post", "409"), ("gate_rb", ("mark-good", "A", "1")), ("after_rb", efi("0001", nxt="0001")),
                       ("bad", ""), ("pending", "yes"), ("op", "failed"),
                       ("gate_again", ("committed-boot", "B", "2")), ("after_again", b_again)):
            self.assertFalse(self.h.u2_verdict(dict(self.U2, **{k: bad})), (k, bad))

    REC_A = {"slot": "A", "version": "1", "reason": "missing", "decision": "committed", "recovery_active": True,
             "no_emergency": True, "gate_k3s_never_started": True, "guest_page": True, "esp_note": True, "esp_marker": "", "efi": ON_A}
    U3 = {"gate1": ("committed-boot", "A", "1"), "recovery": REC_A, "gate_restored": ("committed-boot", "A", "1"), "note_moved": True}

    def test_u3(self):
        self.assertTrue(self.h.u3_verdict(self.U3))
        for k, bad in (("decision", "trial"), ("slot", "B"), ("reason", "unmountable"), ("recovery_active", False),
                       ("no_emergency", False), ("gate_k3s_never_started", False), ("guest_page", False), ("esp_note", False),
                       ("efi", efi("0002", order=("0002", "0001"))), ("efi", efi("0001", nxt="0002"))):
            c = copy.deepcopy(self.U3)
            c["recovery"][k] = bad
            self.assertFalse(self.h.u3_verdict(c), (k, bad))
        self.assertFalse(self.h.u3_verdict(dict(self.U3, note_moved=False)))
        self.assertFalse(self.h.u3_verdict(dict(self.U3, gate_restored=("committed-boot", "B", "1"))))

    U4 = {"install_rc": 0, "installed": INSTALLED,
          "recovery": dict(REC_A, slot="B", version="2", decision="trial", esp_marker="B:2", efi=efi("0002")),
          "gate_restored": ("fell-back", "A", "1"),
          "gate_line": "HEALTH-GATE: onemind-health-gate RESULT fell-back slot=A version=1 rejected=2 verdict=environment-bad",
          "last_bad": "version=2:verdict=environment-bad", "after": ON_A}

    def test_u4(self):
        self.assertTrue(self.h.u4_verdict(self.U4))
        self.assertFalse(self.h.u4_verdict(dict(self.U4, gate_line=self.U4["gate_line"].replace("environment", "image"))))
        self.assertFalse(self.h.u4_verdict(dict(self.U4, last_bad="version=2:verdict=image-bad")))
        self.assertFalse(self.h.u4_verdict(dict(self.U4, gate_restored=("mark-good", "B", "2"))))
        self.assertFalse(self.h.u4_verdict(dict(self.U4, after=efi("0001", order=("0002", "0001")))))
        self.assertFalse(self.h.u4_verdict(dict(self.U4, installed=ON_A)))
        for k, bad in (("decision", "committed"), ("slot", "A"), ("esp_marker", ""), ("recovery_active", False)):
            c = copy.deepcopy(self.U4)
            c["recovery"][k] = bad
            self.assertFalse(self.h.u4_verdict(c), (k, bad))

    AFTER = {"UUID": "new", "ARMED": "no", "DONE": "yes", "MA": "no", "MB": "no", "STOR": "1", "FAILED": "0", "SRC": "/dev/vda7"}
    U5 = {"ready1": True, "gate1": ("committed-boot", "A", "1"), "armed": "1", "old_uuid": "old", "after": AFTER,
          "plain_line": True, "recovered": False, "sb_boots": 3, "gate_last": ("committed-boot", "A", "1"), "efi": ON_A}

    def test_u5(self):
        self.assertTrue(self.h.u5_verdict(self.U5))
        for k, bad in (("UUID", "old"), ("ARMED", "yes"), ("DONE", "no"), ("MA", "yes"), ("MB", "yes"), ("STOR", "0"),
                       ("FAILED", "1"), ("SRC", "/dev/mapper/onemind-data")):
            self.assertFalse(self.h.u5_verdict(dict(self.U5, after=dict(self.AFTER, **{k: bad}))), (k, bad))
        for k, bad in (("armed", "0"), ("armed", ""), ("plain_line", False), ("recovered", True), ("sb_boots", 2),
                       ("gate_last", ("committed-boot", "B", "1")), ("efi", efi("0002", order=("0002", "0001")))):
            self.assertFalse(self.h.u5_verdict(dict(self.U5, **{k: bad})), (k, bad))


class SeedDrive(unittest.TestCase):
    """Chain 1's VM adds firstboot.py's NoCloud seed; chains 2 and 3 boot without one."""

    def vm(self, seed, tmp):
        h = load()
        vm = h.UKIVM.__new__(h.UKIVM)
        vm.cfg = {"qemu": "qemu-system-x86_64"}
        vm.accel, vm.cpu, vm.fx, vm.smm, vm.code = "kvm", "host", tmp, True, h.sb.CODE
        vm.disk, vm.vars, vm.bundles, vm.seed = os.path.join(tmp, "disk.img"), os.path.join(tmp, "VARS.fd"), os.path.join(tmp, "bundles.img"), seed
        return vm

    def test_seed_only_when_asked(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            open(os.path.join(tmp, "seed.img"), "w").close()
            cmd = self.vm(True, tmp).qemu_cmd()
            self.assertIn(f"if=virtio,format=raw,readonly=on,file={tmp}/seed.img", cmd)
            self.assertLess(cmd.index(f"if=virtio,format=raw,readonly=on,file={tmp}/seed.img"), cmd.index("-serial"))
            self.assertFalse(any("seed.img" in x for x in self.vm(False, tmp).qemu_cmd()))


class EnrolledStore(unittest.TestCase):
    """The chain VM must boot the ENROLLED variable store. The battery VM's constructor copies the board's plain store to
    <work>/VARS.fd; the first CI run put the enrolled store at that path first, so it was overwritten and every chain
    booted with Secure Boot off (no EFI stub Secure Boot line in U1/U5, while SB1-SB9 on the same image saw it)."""

    def test_the_vm_keeps_the_enrolled_store(self):
        import io, tempfile
        from unittest import mock
        h = load()
        with tempfile.TemporaryDirectory() as tmp:
            plain, enrolled = os.path.join(tmp, "plain.fd"), os.path.join(tmp, "enrolled.fd")
            open(plain, "w").write("PLAIN, NO KEYS")
            open(enrolled, "w").write("ENROLLED PK KEK db")
            w = os.path.join(tmp, "chain1"); os.makedirs(w)
            with mock.patch.dict(os.environ, {"ONEMIND_FW_VARS": plain}):
                vm = h.chain_vm(w, io.StringIO(), enrolled, True)
            self.assertNotEqual(os.path.basename(vm.vars), "VARS.fd")
            self.assertEqual(open(vm.vars).read(), "ENROLLED PK KEK db")
            self.assertIn(f"if=pflash,format=raw,file={vm.vars}", vm.qemu_cmd())


class SecureBootLine(unittest.TestCase):
    """U1 needs the EFI stub's Secure Boot line (criteria unchanged); a missing line fails U1 but must not stop chain 1,
    or U2 is only BLOCKED (first CI run of the train: U1 aborted on the wait, U2 never ran). The evidence must reach
    the artifact: the trimmed serial log keeps the line, the kernel's reading and the firmware variables."""

    def test_u1_still_needs_the_line_and_chain1_does_not_wait_on_it(self):
        h = load()
        self.assertFalse(h.u1_verdict(dict(Verdicts.U1, sb_on=False)))
        src = rd("test", "qemu", "ukiflows.py")
        body = src[src.index("def chain1("):src.index("def chain2(")]
        self.assertNotIn("vm.expect(sb.SB_ON", body)
        self.assertIn('c["sb_on"] = bool(re.search(sb.SB_ON, text))', body)
        self.assertLess(body.index("text = vm.since(0)"), body.index('c["sb_on"]'))
        self.assertEqual(h.sb.SB_ON, r"EFI stub: UEFI Secure Boot is enabled")

    def test_trimmed_log_keeps_the_secure_boot_evidence(self):
        import subprocess, tempfile
        lines = ["EFI stub: UEFI Secure Boot is enabled.", "[    0.000000] secureboot: Secure boot enabled",
                 "EFIVAR SecureBoot=  6   0   0   0   1", "some noise that is dropped"]
        with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as f:
            f.write("\n".join(lines) + "\n")
        try:
            out = subprocess.run(["sh", os.path.join(Q, "trim-log.sh"), f.name], capture_output=True, text=True, check=True).stdout
        finally:
            os.remove(f.name)
        for want in lines[:3]:
            self.assertIn(want, out)
        self.assertNotIn("noise", out)


if __name__ == "__main__":
    unittest.main()
