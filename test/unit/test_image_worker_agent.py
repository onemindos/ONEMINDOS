# SPDX-License-Identifier: Apache-2.0
"""WO-55: exercise the image units' real conditions against a disposable data disk."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_k3s_recover import Box, ks  # noqa: E402

LAYERS = Path(__file__).resolve().parents[2] / "os/rootfs/layers"
UNITS = LAYERS / "onemind/usr/lib/systemd/system"
AGENT = UNITS / "k3s-agent.service"
SERVER = UNITS / "k3s.service.d/25-onemind-worker.conf"
LEAF = LAYERS / "base/usr/lib/systemd/system/k3s.service.d/20-onemind-leaf.conf"


class Worker(Box):
    def setUp(self):
        super().setUp()
        self.put(self.p.role, "worker\n")
        self.put(self.p.console, "")
        self.config = Path(self.p.role).with_name("k3s-agent.yaml")
        self.put(self.config, "{}\n")
        self.config.chmod(0o600)
        # The fixture belongs to the test runner. The image requires uid 0.
        self.uid = mock.patch.object(ks, "CONFIG_UID", os.getuid())
        self.uid.start()
        self.addCleanup(self.uid.stop)

    def allowed(self, *units):
        for unit in units:
            for line in re.findall(r"^ExecCondition=(.+)$", unit.read_text(), re.M):
                args = shlex.split(line)
                if args[0] == "/usr/lib/onemind/onemind-k3s-state":
                    code = ks.main(["--root", self.tmp.name, *args[1:]])
                else:
                    code = subprocess.run([x.replace("/data/", self.p.data + "/") for x in args]).returncode
                if code:
                    self.assertIn(code, range(1, 255))
                    return False
        return True

    def test_role_and_config(self):
        self.assertIn("Wants=k3s-agent.service", SERVER.read_text())
        for role in ("hub", "worker", "leaf", "unknown", "hub\nworker", None):
            for present in (False, True):
                with self.subTest(role=role, present=present):
                    if role is None:
                        Path(self.p.role).unlink(missing_ok=True)
                    else:
                        self.put(self.p.role, role + "\n")
                    if present:
                        self.put(self.config, "{}\n")
                        self.config.chmod(0o600)
                    else:
                        self.config.unlink(missing_ok=True)
                    agent = role == "worker" and present
                    self.assertEqual(self.allowed(LEAF, SERVER), role != "leaf" and not agent)
                    self.assertEqual(self.allowed(AGENT), agent)

    def test_invalid_config_holds_both_services(self):
        for problem in ("mode", "owner", "symlink", "empty"):
            with self.subTest(problem=problem), mock.patch.object(ks, "CONFIG_UID", -1 if problem == "owner" else os.getuid()):
                self.config.unlink()
                if problem == "symlink":
                    self.config.symlink_to(self.p.role)
                else:
                    self.put(self.config, "" if problem == "empty" else "{}")
                    self.config.chmod(0o644 if problem == "mode" else 0o600)
                self.assertFalse(self.allowed(LEAF, SERVER))
                self.assertFalse(self.allowed(AGENT))
                self.assertTrue(Path(self.p.server).exists())

    def test_changeover_and_restart_without_config(self):
        before = self.owner_data()
        self.assertTrue(self.allowed(AGENT))
        self.assertFalse(Path(self.p.server).exists())
        self.assertTrue(Path(self.p.store, "blob").exists())
        self.assertTrue(Path(self.p.node_password).exists())
        self.assertEqual(self.owner_data(), before)
        saved = Path(self.p.data, self.last()["quarantine"])
        self.assertTrue((saved / "k3s/server/db/state.db").exists())
        self.assertTrue((saved / "k3s/agent/client-kubelet.crt").exists())
        # Subsequent starts keep the new agent's identity.
        crt = Path(self.p.agent, "client-kubelet.crt")
        crt.touch()
        self.assertTrue(self.allowed(AGENT))
        self.assertTrue(crt.exists())
        self.config.unlink()
        self.assertFalse(self.allowed(AGENT))
        self.assertTrue(self.allowed(LEAF, SERVER))
        self.assertFalse(Path(self.p.server).exists())  # k3s server starts fresh

    def test_app_or_unreadable_stops_before_the_first_move(self):
        self.db(["/registry/deployments/notes/notebook"])
        for bad in (False, True):
            if bad:
                self.put(self.p.db, "not sqlite")
            with mock.patch("os.rename") as move:
                self.assertFalse(self.allowed(AGENT))
                move.assert_not_called()
            self.assertIn("not started", Path(self.p.console).read_text())
            self.assertTrue(Path(self.p.db).exists())
            self.assertFalse(self.allowed(LEAF, SERVER))

    def test_power_cut_after_each_rename(self):
        rename = os.rename
        moved = []
        def cut(src, dst):
            rename(src, dst)
            moved.append(dst)
            raise InterruptedError

        with mock.patch("os.rename", side_effect=cut):
            while Path(self.p.server).exists():
                count = len(moved)
                self.assertFalse(self.allowed(AGENT))
                self.assertEqual(len(moved), count + 1)
        self.assertGreater(len(moved), 2)
        self.assertTrue(self.allowed(AGENT))
        self.assertTrue(all(Path(dst).exists() for dst in moved))
        self.assertTrue(Path(self.p.store, "blob").exists())
        self.assertTrue(Path(self.p.k3s, "storage/pvc-1_apps_db/data").exists())


    def test_power_cut_before_the_first_rename(self):
        for step in ("_new_quarantine", "_record"):
            with self.subTest(step=step), mock.patch.object(ks, step, side_effect=InterruptedError), \
                    mock.patch("os.rename") as move:
                self.assertFalse(self.allowed(AGENT))
                move.assert_not_called()
        self.assertTrue(Path(self.p.db).exists())
        self.assertTrue(self.allowed(AGENT))
        self.assertFalse(Path(self.p.server).exists())

    def test_server_that_ran_this_boot_needs_a_restart(self):
        # Its containers outlive the service (KillMode=process), so a live swap would mix two clusters.
        self.put(self.p.kubeconfig, "x")
        self.assertFalse(self.allowed(AGENT))
        self.assertIn("restart the machine", Path(self.p.console).read_text())
        self.assertTrue(Path(self.p.db).exists())


class Wrapper(unittest.TestCase):
    """The shell wrapper: a fault of the program itself never stops a hub's server and never starts an agent."""

    def test_exit_codes(self):
        source = (LAYERS / "onemind/usr/lib/onemind/onemind-k3s-state").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            wrapper, python = Path(tmp, "wrapper"), Path(tmp, "python3")
            wrapper.write_text(source.replace("/usr/lib/onemind/gateway/venv/bin/python3", shlex.quote(str(python))))
            for code, server, agent in ((0, 0, 0), (3, 3, 3), (1, 0, 1), (127, 0, 127)):
                python.write_text(f"#!/bin/sh\nexit {code}\n")
                python.chmod(0o755)
                for cmd, want in (("server", server), ("recover", server), ("agent", agent)):
                    with self.subTest(code=code, cmd=cmd):
                        got = subprocess.run(["sh", str(wrapper), cmd], stderr=subprocess.DEVNULL).returncode
                        self.assertEqual(got, want)


class Unit(unittest.TestCase):
    def test_settings_and_memory(self):
        unit = AGENT.read_text()
        self.assertNotIn("/etc/rancher/k3s", unit)
        self.assertIn("EnvironmentFile=-/data/onemind/etc/k3s.env", unit)
        for setting in ("Type=notify", "TimeoutStartSec=0", "StartLimitIntervalSec=0",
                        "k3s-airgap-images.tar.zst", "k3s-starter-images", "onemindd mesh wait-ip"):
            self.assertIn(setting, unit)
        args = shlex.split(re.search(r"^ExecStart=(.*)$", unit.replace("\\\n", " "), re.M)[1].replace("%%", "%"))
        self.assertEqual(args[:2], ["/usr/local/bin/k3s", "agent"])
        self.assertEqual(args[args.index("--data-dir") + 1], "/data/k3s")
        self.assertEqual(args[args.index("--config") + 1], "/data/onemind/etc/k3s-agent.yaml")
        registry = LAYERS / "onemind" / args[args.index("--private-registry") + 1].lstrip("/")
        self.assertEqual(yaml.safe_load(registry.read_text()), {"mirrors": {}})
        server = LAYERS / "base/etc/rancher/k3s/config.yaml.d"
        reserves = yaml.safe_load((server / "10-onemind-reserve.yaml").read_text())
        self.assertEqual([a.split("=", 1)[1] for a in args if a.startswith("--kubelet-arg=")], reserves["kubelet-arg"])
        self.assertIn("--protect-kernel-defaults", args)
        self.assertIn("protect-kernel-defaults: true", (server / "20-onemind-hardening.yaml").read_text())
        self.assertNotRegex(unit, r"(?<!%)%(?!%)")


if __name__ == "__main__":
    unittest.main()
