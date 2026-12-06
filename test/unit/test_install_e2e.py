# SPDX-License-Identifier: Apache-2.0
"""F42 (test/qemu/CRITERIA-FIRSTBOOT.md section 39): an app installs end to end on the booted hub. Checked here without a
VM: the case is pre-registered and wired, and its verdict follows every criterion. That the test app passes the gateway's
own checks (schema, install sandbox, scan gate, the request and approval routes) is core/tests/test_battery_install_app.py.
"""
import hashlib, importlib.util, os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def rd(*p):
    with open(os.path.join(ROOT, *p)) as f:
        return f.read()


def load_firstboot():
    spec = importlib.util.spec_from_file_location("firstboot", os.path.join(ROOT, "test", "qemu", "firstboot.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GOOD = """F42 pre_no_channel=True
F42 pre_image=docker.io/rancher/mirrored-library-busybox@sha256:%s
F42 listed=True
F42 gw_denied_before=0
F42 app.install_code=201
F42 app.install_state0=awaiting_approval
F42 app.install_approve=200
F42 install=succeeded
F42 pods_ready=True
F42 status_installed=installed
F42 health=healthy
F42 lan=10.0.2.15
F42 proxy_ok=True
F42 proxy_code=200
F42 app.remove_code=201
F42 app.remove_state0=awaiting_approval
F42 app.remove_approve=200
F42 remove=succeeded
F42 gone=True
F42 status_after=not_installed
F42 gw_denied_after=0
F42 cleaned=True
""" % ("ab" * 32)


class F42(unittest.TestCase):
    def setUp(self):
        self.fb = load_firstboot()

    def test_preregistered_and_wired(self):
        crit = rd("test", "qemu", "CRITERIA-FIRSTBOOT.md")
        self.assertIn("| F42 |", crit)
        self.assertIn(hashlib.sha256(crit.encode()).hexdigest() + "  CRITERIA-FIRSTBOOT.md", rd("test", "qemu", "PREREGISTRATION.sha256"))
        src = rd("test", "qemu", "firstboot.py")
        call = '"); f42(vm, token)\n'
        self.assertEqual(src.count(call), 1)
        # after F40 and before NW1, on the slot-A boot from F1 (section 39)
        self.assertLess(src.index('"); f40(vm)\n'), src.index(call))
        self.assertLess(src.index(call), src.index("netcheck.nw1(vm, record)"))

    def test_all_met_passes(self):
        c = self.fb.f42_judge(GOOD)
        self.assertTrue(all(c.values()), c)

    def test_health_is_information(self):
        self.assertTrue(all(self.fb.f42_judge(GOOD.replace("health=healthy", "health=starting")).values()))

    def test_each_missing_fact_fails(self):
        for old, new in (("pre_no_channel=True", "pre_no_channel=False"),
                         ("pre_image=docker.io", "pre_image=None #"),
                         ("listed=True", "listed=False"),
                         ("app.install_code=201", "app.install_code=409"),
                         ("app.install_state0=awaiting_approval", "app.install_state0=succeeded"),
                         ("app.install_approve=200", "app.install_approve=409"),
                         ("install=succeeded", "install=failed"),
                         ("pods_ready=True", "pods_ready=False"),
                         ("status_installed=installed", "status_installed=failed"),
                         ("proxy_ok=True", "proxy_ok=False"),
                         ("app.remove_approve=200", "app.remove_approve=401"),
                         ("remove=succeeded", "remove=timeout"),
                         ("gone=True", "gone=False"),
                         ("status_after=not_installed", "status_after=installed"),
                         ("gw_denied_after=0", "gw_denied_after=3"),
                         ("gw_denied_before=0", "gw_denied_before=?")):
            bad = GOOD.replace(old, new)
            self.assertNotEqual(bad, GOOD, old)
            self.assertFalse(all(self.fb.f42_judge(bad).values()), old)
        self.assertFalse(all(self.fb.f42_judge("").values()))

    def test_the_app_runs_an_image_on_the_box_and_cleans_up(self):
        fb = self.fb
        dep = fb.F42_FILES["manifests/deployment.yaml"]
        self.assertIn('image: "@IMAGE@"', dep)
        self.assertIn("imagePullPolicy: IfNotPresent", dep)              # never a pull: the VM has no internet
        self.assertIn("docker.io/rancher/mirrored-library-busybox", fb.F42_PY)
        self.assertIn("k3s-airgap-images", rd("os", "rootfs", "fetch-k3s.sh"))
        self.assertEqual(set(fb.F42_RELEASE_FILES), {f"apps/{fb.F42_APP_ID}/{n}" for n in fb.F42_FILES} | {"index.json"})
        # The cleanup runs whatever happened (finally:) and removes only what F42 added.
        tail = fb.F42_PY[fb.F42_PY.index("finally:"):]
        for undo in ("delete namespace", 'os.remove(CAT + "/current")', "rmtree(os.path.join(CAT, \"releases\", RELEASE)",
                     'images rm %s" % created["tag"]'):
            self.assertIn(undo, tail)
        self.assertRegex(fb.F42_PY, r'readlink\(CAT \+ "/current"\) == "releases/" \+ RELEASE')

    def test_the_approval_binds_the_plan_and_the_proxy_uses_the_lan_address(self):
        py = self.fb.F42_PY
        self.assertIn('{"plan_sha256": a.get("plan_sha256")}', py)
        self.assertIn('host=APP + ".onemind.local"', py)
        self.assertIn("/data/onemind/etc/lan-addr", py)
        self.assertRegex(py, r"profile=\\\\\"onemind-gateway\\\\\"|profile=\\\"onemind-gateway\\\"")


if __name__ == "__main__":
    unittest.main()
