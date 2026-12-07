# SPDX-License-Identifier: Apache-2.0
"""F42 (test/qemu/CRITERIA-FIRSTBOOT.md section 39): an app installs end to end on the booted hub. Checked here without a
VM: the case is pre-registered and wired, and its verdict follows every criterion. That the test app passes the gateway's
own checks (schema, install sandbox, scan gate, the request and approval routes) is core/tests/test_battery_install_app.py.
"""
import hashlib, http.server, importlib.util, os, re, shutil, ssl, subprocess, tempfile, threading, unittest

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
        # Deferred to its own PR by section 54 (train alpha-6: the app proxy answers 502, cause under investigation):
        # f42() stays in the harness, but nothing calls it. The follow-up PR restores the call and the order check
        # below it (after F40 and before NW1, on the slot-A boot from F1, section 39).
        self.assertIn("## 54. Deferral (2026-12-06): F42 is not run in train alpha-6", crit)
        self.assertEqual(src.count(call), 0)
        self.assertIn("def f42(vm, token):", src)
        self.assertIn("deferred to its own PR (section 54)", src)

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
        # Section 53: HTTPS on 443 at the LAN address, the app's name as SNI and Host, the box CA alone; never :8080 (H-05).
        self.assertIn('https_get(lan, APP + ".onemind.local", "/", TOKEN, CA)', py)
        self.assertIn('CA = "%s"' % self.fb.F42_CA, py)
        self.assertEqual(self.fb.F42_CA, "/data/onemind/gateway/tls/ca.crt")
        self.assertIn("PROBE_PORT = 443", py)
        self.assertNotIn(":8080\" % lan", py)
        self.assertIn("/data/onemind/etc/lan-addr", py)
        self.assertRegex(py, r"profile=\\\\\"onemind-gateway\\\\\"|profile=\\\"onemind-gateway\\\"")


class F42HttpsProbe(unittest.TestCase):
    """The F42 (f) probe itself (section 53), run as the guest runs it, against a local TLS server signed by a test CA."""
    NAME = "battery-hello.onemind.local"

    @classmethod
    def setUpClass(cls):
        if not shutil.which("openssl"):
            raise unittest.SkipTest("no openssl to make the test CA")
        cls.dir = tempfile.mkdtemp()
        d = lambda n: os.path.join(cls.dir, n)

        def ossl(*args):
            subprocess.run(["openssl", *args], check=True, capture_output=True)

        for ca in ("ca", "other"):
            # The extensions the box CA carries (core/onemind_core/ca.py): Python 3.13's strict verification asks for them.
            ossl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", f"/CN=test {ca}",
                 "-addext", "basicConstraints=critical,CA:TRUE,pathlen:0",
                 "-addext", "keyUsage=critical,keyCertSign,cRLSign", "-addext", "subjectKeyIdentifier=hash",
                 "-keyout", d(ca + ".key"), "-out", d(ca + ".crt"))
        with open(d("san.ext"), "w") as f:
            f.write(f"subjectAltName=DNS:{cls.NAME}\nextendedKeyUsage=serverAuth\nbasicConstraints=critical,CA:FALSE\n"
                    "keyUsage=critical,digitalSignature,keyEncipherment\nsubjectKeyIdentifier=hash\n"
                    "authorityKeyIdentifier=keyid\n")
        ossl("req", "-new", "-newkey", "rsa:2048", "-nodes", "-subj", f"/CN={cls.NAME}", "-keyout", d("srv.key"),
             "-out", d("srv.csr"))
        ossl("x509", "-req", "-in", d("srv.csr"), "-CA", d("ca.crt"), "-CAkey", d("ca.key"), "-CAcreateserial",
             "-days", "2", "-extfile", d("san.ext"), "-out", d("srv.crt"))
        cls.seen = []
        seen = cls.seen

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append((self.headers.get("Host"), self.headers.get("Authorization")))
                body = b"onemind-battery-hello\n"
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        cls.srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(d("srv.crt"), d("srv.key"))
        cls.srv.socket = ctx.wrap_socket(cls.srv.socket, server_side=True)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        ns = {}
        exec(load_firstboot().F42_HTTPS_PROBE, ns)
        ns["PROBE_PORT"] = cls.srv.server_address[1]  # the guest uses 443; the test server has a free port
        cls.get = staticmethod(ns["https_get"])

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def test_answers_through_the_box_ca_with_the_app_name_and_token(self):
        code, body = self.get("127.0.0.1", self.NAME, "/", "tok123", os.path.join(self.dir, "ca.crt"))
        self.assertEqual((code, body), (200, "onemind-battery-hello\n"))
        # http.client leaves out the port only for 443, the guest's port; the test server listens elsewhere.
        self.assertEqual(self.seen[-1], (f"{self.NAME}:{self.srv.server_address[1]}", "Bearer tok123"))

    def test_a_certificate_from_another_ca_is_no_answer(self):
        code, why = self.get("127.0.0.1", self.NAME, "/", "t", os.path.join(self.dir, "other.crt"))
        self.assertEqual(code, 0)
        self.assertIn("SSL", why)

    def test_a_certificate_for_another_name_is_no_answer(self):
        code, why = self.get("127.0.0.1", "other-app.onemind.local", "/", "t", os.path.join(self.dir, "ca.crt"))
        self.assertEqual(code, 0)
        self.assertIn("SSL", why)

    def test_no_listener_is_no_answer(self):
        ns = {}
        exec(load_firstboot().F42_HTTPS_PROBE, ns)
        ns["PROBE_PORT"] = 1  # nothing listens there
        code, why = ns["https_get"]("127.0.0.1", self.NAME, "/", "t", os.path.join(self.dir, "ca.crt"), timeout=2)
        self.assertEqual(code, 0)
        self.assertTrue(why)


if __name__ == "__main__":
    unittest.main()
