# SPDX-License-Identifier: Apache-2.0
"""F48 and F49 (test/qemu/CRITERIA-FIRSTBOOT.md section 45), proven without a VM: pre-registration, the wiring into
the first-boot run, and each verdict from canned guest output (every sub-check must be able to fail on its own).

F48: the dashboard Terminal's socket is up at first boot and, through it, the gateway's user and AppArmor profile get a
PAM login shell for admin that runs `id` (PR #1756's open risk). F49: first boot turns the box's voice on when the
image ships Debian's espeak-ng (the first-boot side is in test_firstboot.py)."""
import hashlib
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Preregistered(unittest.TestCase):
    def test_preregistered_and_wired_after_f47(self):
        crit = (ROOT / "test/qemu/CRITERIA-FIRSTBOOT.md").read_text()
        self.assertIn("| F48 |", crit)
        self.assertIn("| F49 |", crit)
        self.assertIn(hashlib.sha256(crit.encode()).hexdigest() + "  CRITERIA-FIRSTBOOT.md",
                      (ROOT / "test/qemu/PREREGISTRATION.sha256").read_text())
        src = (ROOT / "test/qemu/firstboot.py").read_text()
        i47, i48, i49 = src.index("f47(vm, token)\n"), src.index("f48(vm)\n"), src.index("f49(vm, token)\n")
        self.assertLess(i47, i48)
        self.assertLess(i48, i49)


class F48(unittest.TestCase):
    def setUp(self):
        self.fb = load(ROOT / "test/qemu/firstboot.py", "firstboot_f48")

    GOOD = "\n".join(["ACTIVE=active", "STAT=socket onemind onemind 600"] + ["F48 " + l for l in [
        "connect=ok", "first_output=True", "marker=True", "uid=1000", "user=admin", "ended=True",
        "tail=admin@onemind-abc123:~$ exit logout"]] + ["PAM=1", "LAST=admin pts/0 ..."])

    def test_an_admin_shell_through_the_socket_passes(self):
        self.assertTrue(all(self.fb.f48_judge(self.GOOD).values()), self.fb.f48_judge(self.GOOD))

    def test_any_miss_fails(self):
        for k, bad in [("ACTIVE=active", "ACTIVE=inactive"), ("STAT=socket onemind onemind 600", "STAT=socket root root 666"),
                       ("F48 connect=ok", "F48 connect=PermissionError"), ("F48 user=admin", "F48 user=root"),
                       ("F48 uid=1000", "F48 uid=0"), ("F48 uid=1000", "F48 uid="), ("F48 marker=True", "F48 marker=False"),
                       ("F48 ended=True", "F48 ended=False"), ("PAM=1", "PAM=0"), ("PAM=1", "PAM=")]:
            self.assertFalse(all(self.fb.f48_judge(self.GOOD.replace(k, bad)).values()), bad)
        self.assertFalse(all(self.fb.f48_judge("").values()))

    def test_wtmp_is_information_only(self):
        self.assertTrue(all(self.fb.f48_judge(self.GOOD.replace("LAST=admin pts/0 ...", "LAST=")).values()))

    def test_the_client_runs_as_the_gateway_and_never_as_root(self):
        run = self.fb.F48_RUN
        for want in ("User=onemind", "Group=onemind", "AppArmorProfile=onemind-gateway", self.fb.F48_CLIENT):
            self.assertIn(want, run)
        # The profile may read the client only under the gateway's own folder.
        self.assertTrue(self.fb.F48_CLIENT.startswith("/data/onemind/gateway/"))
        # The marker can only come from the shell's arithmetic, never from the echoed input.
        self.assertIn("F48-END-$((6*7))", self.fb.F48_PY)
        self.assertIn('b"F48-END-42" in buf', self.fb.F48_PY)


class F49(unittest.TestCase):
    def setUp(self):
        self.fb = load(ROOT / "test/qemu/firstboot.py", "firstboot_f49")

    ON = "\n".join(["BIN=yes", "ANY=1", "ENV=1", "AICODE=200",
                    'VOICE={"available": true, "engine": "espeak-ng", "message": "Legacy can read answers aloud."}',
                    "SPEAK=200", "HEAD=RIFF", "SIZE=48210", "DENIED=0"])
    OFF = "\n".join(["BIN=no", "ANY=0", "ENV=0", "AICODE=200",
                     'VOICE={"available": false, "engine": null, "message": "No voice engine on this box."}'])

    def test_a_speaking_box_passes(self):
        self.assertTrue(all(self.fb.f49_judge(self.ON).values()), self.fb.f49_judge(self.ON))

    def test_a_box_without_espeak_passes_when_it_says_so(self):
        self.assertTrue(all(self.fb.f49_judge(self.OFF).values()), self.fb.f49_judge(self.OFF))

    def test_any_miss_fails(self):
        for k, bad in [("ANY=1", "ANY=2"), ("ENV=1", "ENV=0"), ("AICODE=200", "AICODE=401"),
                       ('"available": true', '"available": false'), ('"engine": "espeak-ng"', '"engine": null'),
                       ("SPEAK=200", "SPEAK=503"), ("HEAD=RIFF", "HEAD="), ("SIZE=48210", "SIZE=44"),
                       ("DENIED=0", "DENIED=3"), ("DENIED=0", "DENIED=")]:
            self.assertFalse(all(self.fb.f49_judge(self.ON.replace(k, bad)).values()), bad)
        for k, bad in [("ANY=0", "ANY=1"), ('"available": false', '"available": true'), ("AICODE=200", "AICODE=500")]:
            self.assertFalse(all(self.fb.f49_judge(self.OFF.replace(k, bad)).values()), bad)
        self.assertFalse(all(self.fb.f49_judge("").values()))
        self.assertFalse(all(self.fb.f49_judge(self.ON.replace("VOICE={", "VOICE=not json {")).values()))


if __name__ == "__main__":
    unittest.main()
