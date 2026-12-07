# SPDX-License-Identifier: Apache-2.0
"""F48 and F49 (test/qemu/CRITERIA-FIRSTBOOT.md sections 46 and 47), proven without a VM: pre-registration, the wiring into
the first-boot run, and each verdict from canned guest output (every sub-check must be able to fail on its own).

F48 (section 47): the rescue console's owner terminal is off by default, the owner turns it on and off at the box, and
the owner token alone never opens a shell (SEC-TERM-01; the gateway terminal section 46 judged left the train). F49: first boot turns the box's voice on when the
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
        i47, i48, i49 = src.index("f47(vm, token)\n"), src.index("f48(vm, token)\n"), src.index("f49(vm, token)\n")
        self.assertLess(i47, i48)
        self.assertLess(i48, i49)


class F48(unittest.TestCase):
    """Section 47: F48 judges the rescue console's owner terminal (SEC-TERM-01); section 46's socket check is withdrawn."""

    def setUp(self):
        self.fb = load(ROOT / "test/qemu/firstboot.py", "firstboot_f48")

    GOOD = "\n".join(["UP=401", "STATUS0=off", "OFF_TOKEN=404", "ENABLE_OUT=terminal enabled", "ENABLE_RC=0",
                      "SWITCH=regular file root 600", "STATUS1=on (the console still refuses every shell until passkey sign-in exists)",
                      "ON_NOTOKEN=401", "ON_TOKEN=200", "CSRF_LEN=64", "START=401", "START_NOCSRF=403", "AUDIT_SWITCH=1", "AUDIT_START=0", "AUDIT_FILE=yes",
                      "DISABLE_RC=0", "SWITCH_GONE=yes", "OFF_AGAIN=404", "ACTIVE=active"])

    def test_the_owners_switch_and_no_shell_on_the_token_passes(self):
        self.assertTrue(all(self.fb.f48_judge(self.GOOD).values()), self.fb.f48_judge(self.GOOD))
        self.assertTrue(all(self.fb.f48_judge(self.GOOD.replace("START=401", "START=503")).values()))

    def test_any_miss_fails(self):
        for k, bad in [("STATUS0=off", "STATUS0=on"), ("OFF_TOKEN=404", "OFF_TOKEN=200"), ("ENABLE_RC=0", "ENABLE_RC=1"),
                       ("ENABLE_OUT=terminal enabled", "ENABLE_OUT=read-only file system"),
                       ("SWITCH=regular file root 600", "SWITCH=regular file root 644"), ("SWITCH=regular file root 600", "SWITCH="),
                       ("STATUS1=on", "STATUS1=off"), ("ON_NOTOKEN=401", "ON_NOTOKEN=200"), ("ON_TOKEN=200", "ON_TOKEN=404"),
                       ("START=401", "START=200"), ("START=401", "START=201"), ("AUDIT_SWITCH=1", "AUDIT_SWITCH=0"),
                       # section 52: the start must reach the step-up (CSRF token sent), and without it be 403
                       ("START=401", "START=403"), ("CSRF_LEN=64", "CSRF_LEN=0"), ("CSRF_LEN=64", "CSRF_LEN="),
                       ("START_NOCSRF=403", "START_NOCSRF=401"), ("START_NOCSRF=403", "START_NOCSRF=200"),
                       ("AUDIT_START=0", "AUDIT_START=1"), ("AUDIT_FILE=yes", "AUDIT_FILE=no"), ("DISABLE_RC=0", "DISABLE_RC=1"),
                       ("SWITCH_GONE=yes", "SWITCH_GONE=no"), ("OFF_AGAIN=404", "OFF_AGAIN=200"), ("ACTIVE=active", "ACTIVE=failed")]:
            self.assertFalse(all(self.fb.f48_judge(self.GOOD.replace(k, bad)).values()), bad)
        self.assertFalse(all(self.fb.f48_judge("").values()))

    def test_it_asks_the_rescue_console_with_the_box_ca_and_the_paths_on_data(self):
        script = self.fb.f48_script("om_owner_probe")
        for want in ("--cacert /data/onemind/identity/ca.pem", "onemind.local:7443", "onemindd rescue terminal enable",
                     "onemindd rescue terminal disable", "/terminal/sessions", "/data/onemind/rescue/terminal.on",
                     "/data/onemind/rescue/audit.jsonl"):
            self.assertIn(want, script)
        self.assertNotIn("terminal.sock", (ROOT / "test/qemu/firstboot.py").read_text())  # the withdrawn check is gone

    def test_the_probe_reads_the_pages_csrf_token_and_the_sorted_audit_line(self):
        # F48's first run on #1785: START=403 (no X-CSRF-Token, section 52) and AUDIT_SWITCH=0 although the line was there
        # (canonical JSON sorts keys, so "enabled" comes before "terminal.switch"). Run the probe's own shell pieces.
        import os, re, subprocess, tempfile
        script = self.fb.f48_script("om_owner_probe").split("; ")
        grab = next(c for c in script if c.startswith("csrf=$("))
        audit = next(c for c in script if c.startswith("echo AUDIT_SWITCH="))
        tmpl = (ROOT / "internal/rescue/terminal.go").read_text()
        self.assertIn("const h={'X-CSRF-Token':'{{.CSRF}}'};", tmpl)   # the page form the probe reads
        page = "<script>\nconst h={'X-CSRF-Token':'" + "ab12" * 16 + "'};\n</script>\n"
        line = ('{"action_id":null,"data":{"state":"enabled"},"event":"terminal.switch","hash":"h","prev_hash":"",'
                '"principal":{"kind":"local","role":"root"},"seq":1,"ts":"2026-12-06T19:58:00.000000Z"}\n')
        with tempfile.TemporaryDirectory() as d:
            fake = os.path.join(d, "curl")
            with open(fake, "w") as f:
                f.write("#!/bin/sh\ncat " + os.path.join(d, "page") + "\n")
            os.chmod(fake, 0o755)
            with open(os.path.join(d, "page"), "w") as f:
                f.write(page)
            with open(os.path.join(d, "audit.jsonl"), "w") as f:
                f.write(line)
            env = dict(os.environ, PATH=d + os.pathsep + os.environ["PATH"])
            out = subprocess.run(["bash", "-c", grab.replace("csrf=$(curl", "csrf=$(" + fake) + "; echo CSRF_LEN=${#csrf}; "
                                  "echo CSRF=$csrf; " + audit.replace(self.fb.F48_AUDIT, os.path.join(d, "audit.jsonl"))],
                                 capture_output=True, text=True, env=env).stdout
        self.assertIn("CSRF=" + "ab12" * 16, out)
        self.assertEqual(re.findall(r"^AUDIT_SWITCH=(\d+)$", out, re.M), ["1"])
        start = next(c for c in script if c.startswith("echo START="))
        self.assertIn('-H "X-CSRF-Token: $csrf"', start)
        self.assertNotIn("X-CSRF-Token", next(c for c in script if c.startswith("echo START_NOCSRF=")))

    def test_section_52_corrects_47d_and_is_preregistered(self):
        crit = (ROOT / "test/qemu/CRITERIA-FIRSTBOOT.md").read_text()
        self.assertLess(crit.index("## 47. Amendment"), crit.index("## 52. Amendment"))
        self.assertIn("| F48 (d), replaces section 47 (d) |", crit)
        self.assertIn(hashlib.sha256(crit.encode()).hexdigest() + "  CRITERIA-FIRSTBOOT.md",
                      (ROOT / "test/qemu/PREREGISTRATION.sha256").read_text())

    def test_section_46s_f48_is_withdrawn_by_section_47(self):
        crit = (ROOT / "test/qemu/CRITERIA-FIRSTBOOT.md").read_text()
        i46, i47 = crit.index("## 46. Amendment"), crit.index("## 47. Amendment")
        self.assertLess(i46, i47)
        self.assertIn("section 46's F48 is withdrawn", crit[i47:])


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
