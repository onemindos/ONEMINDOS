# SPDX-License-Identifier: Apache-2.0
"""The worker's screen (#2347): onemind-worker-screen serves a worker or leaf box's screen page on loopback :8080.

The facts come from the text screen's gather(); these tests pin what each live state says (joining with the match
code, connected, hub unreachable, starting), that the server is read-only and loopback-only, that the page shows
text only as text, and that the image wires it: the unit, its sandbox, its start and the kiosk switch.
"""
import http.client, json, os, pathlib, sys, threading, unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
LIB = ROOT / "os/rootfs/layers/onemind/usr/lib/onemind"
UNITS = ROOT / "os/rootfs/layers/onemind/usr/lib/systemd/system"
PAGE = ROOT / "os/rootfs/layers/onemind/usr/share/onemind/screen/worker.html"
sys.path.insert(0, str(LIB))
import onemind_worker_screen as ws  # noqa: E402

BASE = {"host": "onemind-xs5gzz", "addrs": ["192.0.2.18"], "role": "worker", "name": "kitchen-pc"}


class Status(unittest.TestCase):
    def test_joining_shows_the_match_code_and_where_to_approve(self):
        s = ws.status({**BASE, "match_code": "7K-9QX2"})
        self.assertEqual((s["state"], s["match_code"], s["name"], s["address"], s["hub"]),
                         ("joining", "7K-9QX2", "kitchen-pc", "192.0.2.18", None))
        self.assertIn("Approvals", " ".join(s["steps"]))
        self.assertIn("7K-9QX2", " ".join(s["steps"]))

    def test_connected_names_the_hub(self):
        s = ws.status({**BASE, "joined": True, "hub": "hub.local", "link_up": True})
        self.assertEqual((s["state"], s["hub"]), ("connected", "hub.local"))
        self.assertNotIn("match_code", s)
        self.assertIn("hub.local", " ".join(s["steps"]))

    def test_a_joined_box_whose_link_is_down_says_the_hub_cannot_be_reached(self):
        s = ws.status({**BASE, "joined": True, "hub": "192.0.2.1", "link_up": False, "match_code": "7K-9QX2"})
        self.assertEqual(s["state"], "unreachable")
        self.assertNotIn("match_code", s)                  # a joined box never shows an old code
        self.assertIn("network", " ".join(s["steps"]))

    def test_before_the_code_it_is_starting_and_without_an_address_it_says_so_first(self):
        s = ws.status({**BASE, "addrs": []})
        self.assertEqual((s["state"], s["address"]), ("starting", None))
        self.assertIn("no network address", s["steps"][0])

    def test_a_join_that_ended_without_approval_needs_attention_not_starting(self):
        s = ws.status({**BASE, "join_ended": True})
        self.assertEqual(s["state"], "attention")
        self.assertIn("Restart this box", " ".join(s["steps"]))
        self.assertEqual(ws.status({**BASE, "join_ended": True, "match_code": "7K-9QX2"})["state"], "joining")

    def test_the_text_screen_says_the_same_as_the_page(self):
        for facts in ({**BASE, "match_code": "7K-9QX2"}, {**BASE, "joined": True, "hub": "hub.local", "link_up": True},
                      {**BASE, "joined": True, "link_up": False}, {**BASE, "join_ended": True}, BASE):
            card = ws.status(facts)
            head, lines, _ = ws.screen.view(facts)
            self.assertEqual(head, card["title"].upper())
            flat = " ".join(" ".join(line.split()) for line in lines)
            for step in card["steps"]:
                self.assertIn(step, flat)
            self.assertTrue(all(len(line) <= 76 for line in lines), lines)   # fits the 80-column console
        _, safe = ws.screen.worker_view({**BASE, "match_code": "7K-9QX2"}, show_match=False)[:2]
        self.assertFalse(any("7K-9QX2" in line for line in safe))     # the safe screen never shows the code

    def test_the_name_falls_back_to_the_host_and_a_hub_is_not_served(self):
        self.assertEqual(ws.status({**BASE, "name": None, "match_code": "7K-9QX2"})["name"], "onemind-xs5gzz")
        self.assertEqual(ws.status({**BASE, "role": "leaf"})["role"], "leaf")
        for role in ("hub", None, "admin"):
            self.assertIsNone(ws.status({**BASE, "role": role}))


class Server(unittest.TestCase):
    def setUp(self):
        self.facts = {**BASE, "match_code": "7K-9QX2"}

        class H(ws.Handler):
            page = b"<!DOCTYPE html><title>worker</title>"
            gather = staticmethod(lambda: self.facts)
        self.httpd = ws.http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def get(self, path, host="localhost:8080", method="GET"):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request(method, path, headers={"Host": host})
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, dict(r.getheaders()), body

    def test_the_page_status_and_health(self):
        st, h, body = self.get("/?kiosk=1")
        self.assertEqual((st, body[:15]), (200, b"<!DOCTYPE html>"))
        self.assertIn("default-src 'none'", h["Content-Security-Policy"])
        self.assertEqual(h["Cache-Control"], "no-store")
        st, h, body = self.get("/status.json", host="127.0.0.1:8080")
        self.assertEqual((st, json.loads(body)["state"], json.loads(body)["match_code"]), (200, "joining", "7K-9QX2"))
        self.assertEqual(self.get("/healthz")[:3:2], (200, b"worker\n"))

    def test_read_only_and_only_its_own_names(self):
        self.assertEqual(self.get("/etc/passwd")[0], 404)
        self.assertEqual(self.get("/status.json", host="evil.example:8080")[0], 421)   # DNS rebinding
        for method in ("POST", "PUT", "DELETE"):
            self.assertEqual(self.get("/status.json", method=method)[0], 405)
        self.facts = {**BASE, "role": "hub"}
        self.assertEqual(self.get("/status.json")[0], 503)

    def test_it_listens_on_loopback_8080_only(self):
        self.assertEqual(ws.BIND, ("127.0.0.1", 8080))


class Page(unittest.TestCase):
    def test_text_is_set_as_text_and_the_page_needs_nothing_outside(self):
        html = PAGE.read_text()
        self.assertNotIn("innerHTML", html)
        self.assertNotIn("insertAdjacentHTML", html)
        self.assertNotIn("http", html.split("<script>")[1].split("</script>")[0])   # only its own /status.json
        self.assertIn('fetch("/status.json"', html)
        for state in ("joining", "connected", "unreachable", "starting"):
            self.assertIn(state, html)
        self.assertNotIn("<link", html)
        self.assertNotIn("src=", html)


class Wiring(unittest.TestCase):
    def unit(self):
        return (UNITS / "onemind-worker-screen.service").read_text().splitlines()

    def test_the_unit_runs_only_on_a_worker_with_the_screen_on_sandboxed_and_loopback_only(self):
        u = self.unit()
        for line in ("ExecCondition=/usr/lib/onemind/onemind-worker-screen check",
                     "ExecStart=/usr/lib/onemind/onemind-worker-screen serve",
                     "ConditionPathExists=/data/onemind/kiosk/enabled", "DynamicUser=yes", "NoNewPrivileges=yes",
                     "ProtectSystem=strict", "CapabilityBoundingSet=", "IPAddressDeny=any", "IPAddressAllow=localhost",
                     "Before=onemind-kiosk.service greetd.service", "After=onemind-firstboot.service"):
            self.assertIn(line, u)
        self.assertTrue((UNITS / "multi-user.target.wants/onemind-worker-screen.service").is_symlink())
        self.assertTrue(os.access(LIB / "onemind-worker-screen", os.X_OK))

    def test_the_kiosk_switch_restarts_it_with_the_screen(self):
        apply = (UNITS / "onemind-kiosk-apply.service").read_text()
        self.assertIn("onemind-worker-screen.service", apply.split("ExecStart=")[1])
        pc = ROOT / "os/rootfs/layers/desktop-pc/usr/lib/systemd/system/onemind-kiosk-apply.service.d/20-onemind-desktop.conf"
        self.assertIn("onemind-worker-screen.service", pc.read_text().split("ExecStart=")[-1])

    def test_check_says_worker_only_from_first_boots_state(self):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            st = pathlib.Path(root, "data/onemind/firstboot/state.json")
            self.assertFalse(ws.is_worker(root))
            st.parent.mkdir(parents=True)
            for role, want in (("worker", True), ("leaf", True), ("hub", False)):
                st.write_text(json.dumps({"role": role}))
                self.assertEqual(ws.is_worker(root), want, role)


if __name__ == "__main__":
    unittest.main()
