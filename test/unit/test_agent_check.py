# SPDX-License-Identifier: Apache-2.0
"""onemind-agent-check (WO-56): the health gate's check on a worker that runs the hub's k3s agent.

The shipped script runs against a fake root, with stub curl, systemctl, findmnt and k3s on PATH, in the shape of
LeafCheckRuns in test_edge_profile.py. The hub's /ping is a real TLS server with a real certificate, because which
certificate counts is the point. What the gate does with the lines is tested in test_health_gate_startup.py; an
update in a VM is test/qemu/worker.py (criteria test/qemu/CRITERIA-WORKER.md)."""
import hashlib
import http.server
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import subprocess
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[2]
CHECK = ROOT / "os/gate/onemind-agent-check"
LEAF_CHECK = ROOT / "os/gate/onemind-leaf-check"
CURL, OPENSSL = shutil.which("curl"), shutil.which("openssl")
GNU = bool(shutil.which("timeout")) and subprocess.run(["date", "-d", "@0", "+%s"], capture_output=True).returncode == 0
BOOT_ID = "0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0"
BTIME = 1_800_000_000
HUB_ONLY = ("onemind-gateway", "onemind-gateway-kube", "onemind-nats", "onemind-headscale", "onemind-mesh-setup",
            "onemind-starting")
LOCAL_ONLY = "judged by the local part alone: this machine never reached the hub's cluster"


class Ping(http.server.BaseHTTPRequestHandler):
    """k3s's /ping: 200 and "pong", no login (pkg/server/handlers/handlers.go)."""
    def do_GET(self):
        body = b"pong" if self.path == "/ping" else b"no"
        self.send_response(200 if self.path == "/ping" else 404)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class Hub(http.server.ThreadingHTTPServer):
    def handle_error(self, request, client_address):   # a client that refuses the certificate is expected
        pass


@unittest.skipUnless(GNU and CURL and OPENSSL, "runs the bash check with GNU date, timeout, curl and openssl (Linux, as in CI)")
class AgentCheckRuns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pki = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.pki.cleanup)
        cls.ports = {}
        for name in ("cluster", "stranger"):
            pem, key = os.path.join(cls.pki.name, name + ".pem"), os.path.join(cls.pki.name, name + ".key")
            subprocess.run([OPENSSL, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", f"/CN={name}",
                            "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", key, "-out", pem], check=True, capture_output=True)
            hub = Hub(("127.0.0.1", 0), Ping)
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(pem, key)
            hub.socket = ctx.wrap_socket(hub.socket, server_side=True, do_handshake_on_connect=False)
            threading.Thread(target=hub.serve_forever, daemon=True).start()
            cls.addClassCleanup(hub.server_close)
            cls.addClassCleanup(hub.shutdown)
            cls.ports[name] = hub.server_port

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.put("proc/stat", f"cpu 1 2 3\nbtime {BTIME}\n")
        self.put("proc/uptime", "500.00 900.00\n")
        self.put("proc/sys/kernel/random/boot_id", BOOT_ID + "\n")
        self.put("data/onemind/etc/k3s.env", "K3S_NODE_NAME=Worker-1\n")
        self.active = {"onemindd.service"}
        self.server = "inactive"
        self.agent = {"ActiveState": "active", "MainPID": 42, "NRestarts": 0, "ExecMainStartTimestampMonotonic": 20_000_000}
        self.mesh = True
        self.engine = True
        self.node = f"True {self.iso(BTIME + 60)}"
        self.rw = "rw,noatime"
        self.urls = {"http://127.0.0.1:7480/healthz": json.dumps({"ok": True, "boot_id": BOOT_ID}),
                     "http://127.0.0.1:7070/health": f"ok boot_id={BOOT_ID}"}
        self.hub("cluster")
        self.put("data/k3s/agent/server-ca.crt", Path(self.pki.name, "cluster.pem").read_text())
        self.put("data/k3s/agent/kubelet.kubeconfig", "{}\n")

    def put(self, name, text, mode=None):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        if mode:
            path.chmod(mode)

    def hub(self, name):
        port = self.ports.get(name, 1)          # port 1: nothing listens there
        self.put("data/onemind/etc/k3s-agent.yaml", f'server: "https://127.0.0.1:{port}"\ntoken: "not-a-real-token"\n')

    def iso(self, t):
        return subprocess.run(["date", "-u", "-d", f"@{t}", "+%Y-%m-%dT%H:%M:%SZ"], capture_output=True, text=True,
                              check=True).stdout.strip()

    def run_check(self):
        urls = "\n".join(f'  "{u}") printf %s {json.dumps(b)} ;;' for u, b in self.urls.items())
        self.put("bin/curl", f'#!/bin/bash\nu="${{@: -1}}"\ncase "$u" in\n  https://*) exec {CURL} "$@" ;;\n{urls}\n  *) exit 7 ;;\nesac\n', 0o755)
        show = "\\n".join(f"{k}={v}" for k, v in self.agent.items())
        self.put("bin/systemctl", '#!/bin/bash\ncase "$*" in\n'
                 f'  "show -p ActiveState --value k3s.service") echo {self.server} ;;\n'
                 f'  show*" k3s-agent.service") printf "{show}\\n" ;;\n'
                 f'  is-active*) for a in {" ".join(sorted(self.active))}; do [ "$a" = "${{@: -1}}" ] && exit 0; done; exit 3 ;;\n'
                 '  *) exit 1 ;;\nesac\n', 0o755)
        self.put("bin/findmnt", f"#!/bin/bash\necho {self.rw}\n", 0o755)
        self.put("usr/bin/onemindd", f'#!/bin/bash\n[ "$1 $2" = "mesh wait-ip" ] || exit 2\nexit {0 if self.mesh else 1}\n', 0o755)
        self.put("usr/local/bin/k3s", f'#!/bin/bash\necho "$K3S_DATA_DIR $*" >> "{self.root}/k3s-calls"\n'
                 f'[ "$1" != ctr ] || exit {0 if self.engine else 1}\necho "{self.node}"\n', 0o755)
        env = dict(os.environ, PATH=f"{self.root}/bin:{os.environ['PATH']}", ONEMIND_GATE_ROOT=str(self.root))
        p = subprocess.run(["bash", str(CHECK)], capture_output=True, text=True, env=env, timeout=40)
        self.assertEqual(len(p.stdout.splitlines()), 1, p.stdout + p.stderr)
        self.assertNotIn("not-a-real-token", p.stdout + p.stderr)
        self.assertNotIn("127.0.0.1", p.stdout)                      # the log names no address of the mesh
        return p.returncode, p.stdout.strip()

    def assert_fails(self, stage, text=""):
        rc, out = self.run_check()
        self.assertEqual(rc, 1, out)
        self.assertTrue(out.startswith(f"fail {stage}: "), out)
        self.assertIn(text, out)

    def assert_waits(self, stage):
        rc, out = self.run_check()
        self.assertEqual(rc, 2, out)
        self.assertTrue(out.startswith(f"wait {stage}: "), out)
        self.assertIn("waiting for the hub", out)

    # ---- good
    def test_healthy(self):
        rc, out = self.run_check()
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("ok (fresh: onemindd boot_id, no hub services, agent up"), out)
        self.assertIn("Ready in the hub's cluster", out)
        self.assertIn(BOOT_ID, (self.root / "data/onemind/.rw-probe").read_text())
        calls = (self.root / "k3s-calls").read_text()
        self.assertIn(f"{self.root}/data/k3s ctr --address {self.root}/run/k3s/containerd/containerd.sock version", calls)
        self.assertIn(f"kubectl --kubeconfig {self.root}/data/k3s/agent/kubelet.kubeconfig --request-timeout=5s get node worker-1 -o", calls)

    def test_the_settings_file_names_the_machine_first(self):
        settings = (self.root / "data/onemind/etc/k3s-agent.yaml").read_text()
        for name in ('"Den-2"', "'Den-2'", "Den-2"):
            self.put("data/onemind/etc/k3s-agent.yaml", settings + f"node-name: {name}\n")
            self.assertEqual(self.run_check()[0], 0)
            self.assertIn("get node den-2 -o", (self.root / "k3s-calls").read_text().splitlines()[-1])

    # ---- old boot data
    def test_onemindd_from_before_this_boot(self):
        self.urls["http://127.0.0.1:7480/healthz"] = json.dumps({"ok": True, "boot_id": "an-old-boot"})
        self.assert_fails("G1", "not from this boot")
        del self.urls["http://127.0.0.1:7480/healthz"]
        self.assert_fails("G1")
        self.active.clear()
        self.assert_fails("G1", "not active")

    def test_local_api_from_before_this_boot(self):
        self.urls["http://127.0.0.1:7070/health"] = "ok boot_id=an-old-boot"
        self.assert_fails("G6")

    def test_ready_from_before_this_boot(self):
        """The hub keeps the last report of a machine that restarts, so "Ready" alone says nothing."""
        self.node = f"True {self.iso(BTIME - 60)}"
        self.assert_fails("C2", "stale")

    # ---- services
    def test_a_server_still_running(self):
        for state in ("active", "activating", "deactivating", ""):
            with self.subTest(state=state):
                self.server = state
                self.assert_fails("G2", "k3s server")

    def test_a_hub_service_running(self):
        for unit in HUB_ONLY:
            with self.subTest(unit=unit):
                self.active = {"onemindd.service", unit + ".service"}
                self.assert_fails("G2", f"hub service {unit} is running on a worker")
        # k3s.service is judged by its state; every other hub service of the leaf check is on this list too.
        leaf = re.search(r'^HUB="([^"]+)"$', LEAF_CHECK.read_text(), re.M)[1].split()
        self.assertEqual(sorted(leaf), sorted(("k3s", *HUB_ONLY)))

    def test_agent_not_running(self):
        for state in ("inactive", "failed", "deactivating"):
            with self.subTest(state=state):
                self.agent["ActiveState"] = state
                self.assert_fails("G2", f"k3s-agent.service is {state}")

    def test_agent_that_falls_over_again_and_again(self):
        """Whatever the hub does: also with nobody there to answer."""
        for hub in ("cluster", "nobody"):
            with self.subTest(hub=hub, seen="between two starts"):
                self.hub(hub)
                self.agent = {"ActiveState": "activating", "MainPID": 0, "NRestarts": 7, "ExecMainStartTimestampMonotonic": 495_000_000}
                self.assert_fails("G2", "keeps falling over (7 restarts")
            with self.subTest(hub=hub, seen="just started again"):
                self.agent["MainPID"] = 77
                self.assert_fails("G2", "now running for 5s")

    def test_agent_that_waits_is_not_falling_over(self):
        self.hub("nobody")
        self.engine = False
        waiting = {"ActiveState": "activating", "MainPID": 0, "NRestarts": 0, "ExecMainStartTimestampMonotonic": 0}
        with self.subTest("k3s runs and retries"):
            self.agent = dict(waiting, MainPID=42, ExecMainStartTimestampMonotonic=20_000_000)
            self.assert_waits("C1")
        with self.subTest("no mesh address yet: the unit's own wait ends after 120 s and starts again"):
            self.agent, self.mesh = dict(waiting, NRestarts=4), False
            self.assert_waits("C1")
        with self.subTest("the mesh came late, k3s has run since"):
            self.mesh = True
            self.agent = dict(waiting, MainPID=42, NRestarts=4, ExecMainStartTimestampMonotonic=430_000_000)
            self.assert_waits("C1")

    # ---- the bus link
    AUTH = 'authorization {\n  users: [\n    {nkey: "a-public-key", permissions: {}}\n  ]\n}\n'

    def bus(self, start, auth=AUTH):
        self.put("data/onemind/etc/nats/leaf.conf", 'http: "127.0.0.1:8222"\n' + auth)
        self.active.add("onemind-nats-leaf.service")
        self.urls["http://127.0.0.1:8222/healthz?js-enabled-only=true"] = '{"status":"ok"}'
        self.urls["http://127.0.0.1:8222/varz"] = json.dumps({"start": start})

    def test_bus_link(self):
        self.bus(self.iso(BTIME + 20))
        rc, out = self.run_check()
        self.assertEqual(rc, 0, out)
        self.assertIn("bus link since", out)
        self.active.discard("onemind-nats-leaf.service")
        self.assert_fails("G3", "not active")
        self.bus(self.iso(BTIME - 600))
        self.assert_fails("G3", "stale")
        self.bus(self.iso(BTIME + 20), auth="")
        self.assert_fails("G3", "no local nkey users")
        self.bus(self.iso(BTIME + 20), auth=self.AUTH + 'no_auth_user: "sensor"\n')
        self.assert_fails("G3", "no_auth_user")
        self.bus(self.iso(BTIME + 20))
        del self.urls["http://127.0.0.1:8222/healthz?js-enabled-only=true"]
        self.assert_fails("G3", "healthz")

    def test_data_disk(self):
        self.rw = "ro,noatime"
        self.assert_fails("G5", "not mounted rw")

    # ---- the cluster part and who answers at the hub's address
    def break_cluster_part(self, how):
        self.engine = how != "engine"
        self.node = {"unready": f"False {self.iso(BTIME + 60)}", "silent": ""}.get(how, self.node)

    def test_hub_answers_so_the_fault_is_here(self):
        for how, stage in (("engine", "C1"), ("unready", "C2"), ("silent", "C2")):
            with self.subTest(how):
                self.break_cluster_part(how)
                self.assert_fails(stage, "and the hub answers")

    def test_the_hubs_words_do_not_reach_the_log(self):
        self.node = "RESULT-mark-good now"
        rc, out = self.run_check()
        self.assertEqual((rc, out), (1, "fail C2: the hub's cluster does not show this machine Ready (unreadable), and the hub answers"))

    def test_nobody_answers(self):
        self.hub("nobody")
        for how, stage in (("engine", "C1"), ("unready", "C2"), ("silent", "C2")):
            with self.subTest(how):
                self.break_cluster_part(how)
                self.assert_waits(stage)

    def test_a_wrong_certificate_is_not_the_hub(self):
        """Another machine at the hub's address must not turn a silent hub into a bad image, or into a pass."""
        self.hub("stranger")
        self.break_cluster_part("engine")
        self.assert_waits("C1")

    def test_a_certificate_the_machine_cannot_read_proves_nothing(self):
        self.put("data/k3s/agent/server-ca.crt", "")
        self.break_cluster_part("engine")
        self.assert_waits("C1")

    def test_settings_without_a_hub_are_not_a_silent_hub(self):
        self.put("data/onemind/etc/k3s-agent.yaml", "token: x\n")
        self.break_cluster_part("engine")
        self.assert_fails("C1", "names no hub")

    def test_first_contact_still_open(self):
        agent = self.root / "data/k3s/agent"
        self.hub("nobody")
        self.engine = False
        (agent / "kubelet.kubeconfig").unlink()
        self.assert_waits("C1")                      # one file is enough: it has been in
        (agent / "server-ca.crt").unlink()
        rc, out = self.run_check()
        self.assertEqual(rc, 0, out)
        self.assertIn(LOCAL_ONLY, out)
        self.active.clear()
        self.assert_fails("G1")


class AgentCheckShips(unittest.TestCase):
    def test_image_ships_it_and_the_gate_calls_it(self):
        self.assertRegex((ROOT / "os/rootfs/Containerfile").read_text(),
                         r"COPY --chmod=755 (?:[^\n]*\\\n)*[^\n]*os/gate/onemind-agent-check[^\n]* /usr/lib/onemind/")
        self.assertTrue(os.access(CHECK, os.X_OK), "executable in git")
        self.assertIn("/usr/lib/onemind/onemind-agent-check", (ROOT / "os/gate/onemind-health-gate").read_text())

    def test_no_freshness_switch_and_no_core_pod_verdict(self):
        text = CHECK.read_text()
        self.assertNotIn("NAIVE", text)
        self.assertNotIn("fail G4", text)            # G4 is a hub's "environment-bad"; an agent has no core pods


class WorkerHarness(unittest.TestCase):
    def test_criteria_preregistered(self):
        digest = hashlib.sha256((ROOT / "test/qemu/CRITERIA-WORKER.md").read_bytes()).hexdigest()
        self.assertIn(f"{digest}  CRITERIA-WORKER.md", (ROOT / "test/qemu/PREREGISTRATION.sha256").read_text())

    def test_harness_matches_the_criteria(self):
        spec = importlib.util.spec_from_file_location("worker_h", ROOT / "test/qemu/worker.py")
        worker = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(worker)
        criteria = (ROOT / "test/qemu/CRITERIA-WORKER.md").read_text()
        self.assertEqual(worker.ORDER, re.findall(r"^\| (WK\d) \|", criteria, re.M))
        for text in (worker.CONFIGURED_AS, worker.SETTINGS, worker.CA_FILE, worker.NEVER, worker.HUB_ADDR):
            self.assertIn(text, criteria)
        self.assertIn(worker.NEVER, LOCAL_ONLY)      # the words the check really prints
        self.assertIn("role: worker", worker.seed_userdata())
        makefile = (ROOT / "Makefile").read_text()
        self.assertRegex(makefile, r"(?m)^worker:")
        self.assertIn("/src/test/qemu/worker.py", makefile)

    def test_harness_reads_the_lines_the_scripts_print(self):
        spec = importlib.util.spec_from_file_location("worker_h", ROOT / "test/qemu/worker.py")
        worker = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(worker)
        head = "HEALTH-GATE: 10:00:00 "
        text = "\n".join((head + "CHECK wait at 0s: wait C1: the app engine does not answer; waiting for the hub",
                          head + f"CHECK pass 1/3 at 10s: ok (fresh: x; {LOCAL_ONLY})",
                          head + "CHECK pass 2/3 at 20s: ok (fresh: x, Ready in the hub's cluster at y)"))
        self.assertEqual(len(worker.WAITS.findall(text)), 1)
        self.assertEqual(len(worker.PASSES.findall(text)), 2)
        self.assertEqual(len(worker.LOCAL_PASSES.findall(text)), 1)
        self.assertEqual(worker.decided_after("RESULT mark-bad slot=B version=2 verdict=environment-bad after 903s (last: wait"), 903)


if __name__ == "__main__":
    unittest.main()
