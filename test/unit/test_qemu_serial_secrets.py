# SPDX-License-Identifier: Apache-2.0
"""test/qemu/run-tests.py: the secrets a test VM shows on its serial console (the owner token, the boot menu password,
the setup code, and values the harness registers) reach the harness in memory but never its serial log (issue #2384:
the R530 lab runs keep serial.log raw, and each held the owner token line)."""
import importlib.util, io, os, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("run_tests", os.path.join(HERE, "..", "qemu", "run-tests.py"))
rt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rt)

TOKEN = "3f" * 32                       # made up: the shape onemind-firstboot prints
BOOT_PW = "hYq7-ZZ41-pp0w"
CODE = "482915"


class FakeStdout:
    def __init__(self, chunks):
        self.chunks = list(chunks)

    def read(self, n):
        return self.chunks.pop(0) if self.chunks else b""


def run_reader(chunks, secrets=()):
    vm = object.__new__(rt.VM)
    import threading
    vm.buf, vm.lock, vm.secrets, vm._pending, vm._quiet = "", threading.Lock(), set(), "", [False]
    for s in secrets:
        vm.secret(s)
    vm.logf = io.StringIO()
    vm.proc = type("P", (), {"stdout": FakeStdout(chunks)})()
    vm._reader()
    return vm


class SerialSecrets(unittest.TestCase):
    def test_the_owner_token_line_never_reaches_the_log_even_split_between_reads(self):
        line = f"ONEMIND OWNER TOKEN: {TOKEN}\n".encode()
        vm = run_reader([b"boot ok\nONEMIND OWNER TO", line[16:40], line[40:] + b"root@box:~# "])
        log = vm.logf.getvalue()
        self.assertNotIn(TOKEN, log)
        self.assertIn("ONEMIND OWNER TOKEN: <secret>", log)
        self.assertIn("boot ok", log)
        self.assertTrue(log.endswith("root@box:~# "))            # the last partial line is written at the end
        # The harness still reads it from memory (firstboot.py TOKEN.findall(vm.since(0))).
        self.assertEqual(rt.re.findall(r"ONEMIND OWNER TOKEN: ([0-9a-f]{64})", vm.since(0)), [TOKEN])

    def test_a_shown_secret_is_masked_wherever_it_recurs(self):
        vm = run_reader([f"ONEMIND OWNER TOKEN: {TOKEN}\n".encode(),
                         f"root@box:~# curl -H 'Authorization: Bearer {TOKEN}' http://127.0.0.1:8080/\n".encode()])
        self.assertNotIn(TOKEN, vm.logf.getvalue())
        self.assertEqual(vm.logf.getvalue().count("<secret>"), 2)

    def test_the_boot_menu_password_and_the_setup_code_are_masked(self):
        vm = run_reader([f"ONEMIND BOOT MENU PASSWORD (user onemind, shown once, only its hash is stored): {BOOT_PW}\n"
                         f"ONEMIND SETUP CODE: {CODE} (type it on the setup page from another device)\n".encode()])
        log = vm.logf.getvalue()
        self.assertNotIn(BOOT_PW, log)
        self.assertNotIn(CODE, log)
        self.assertIn("(type it on the setup page from another device)", log)

    def test_a_secret_the_harness_typed_is_masked(self):
        # firstboot.py F81: the throwaway owner password is passed to the guest script on the command line.
        pw = "p532lxac5idtbubjidlmhpdd"
        vm = run_reader([f"root@box:~# python3 -I /run/f81-owner.py {pw}; rm -f /run/f81-owner.py\n".encode()],
                        secrets=[pw])
        self.assertNotIn(pw, vm.logf.getvalue())
        self.assertIn(pw, vm.since(0))
        import inspect
        src = inspect.getsource(rt.VM.mark)
        self.assertIn("redact(", src)

    def test_short_values_and_plain_text_are_left_alone(self):
        known = set()
        self.assertEqual(rt.redact("ONEMIND SETUP CODE: 12\n", known), "ONEMIND SETUP CODE: 12\n")
        self.assertEqual(known, set())
        self.assertEqual(rt.redact("A_OK=1\n", {TOKEN}), "A_OK=1\n")

    def test_the_firstboot_harness_registers_the_password_it_types(self):
        src = open(os.path.join(HERE, "..", "qemu", "firstboot.py")).read()
        i = src.index("password = base64.b32encode")
        self.assertIn("vm.secret(password)", src[i:i + 200])


if __name__ == "__main__":
    unittest.main()
