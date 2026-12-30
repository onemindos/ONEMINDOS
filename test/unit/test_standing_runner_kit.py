# SPDX-License-Identifier: Apache-2.0
"""The standing Proxmox runner kit (scripts/ci-runner-standing): fail-closed guard, no machine data, wiring."""
import ipaddress
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "scripts" / "ci-runner-standing"
REPO = "onemindos/ONEMINDOS"


def guard(event_name, payload, repo=REPO, want=REPO):
    with tempfile.TemporaryDirectory() as d:
        ev = Path(d) / "event.json"
        ev.write_text(json.dumps(payload))
        env = {"PATH": os.environ["PATH"], "GITHUB_EVENT_PATH": str(ev), "GITHUB_REPOSITORY": repo,
               "GITHUB_EVENT_NAME": event_name, "ONEMIND_CI_SKIP_CLEAN": "1"}
        if want is not None:
            env["ONEMIND_CI_REPO"] = want
        return subprocess.run(["sh", str(KIT / "job-started.sh")], env=env, capture_output=True, text=True)


def pr(head):
    return {"pull_request": {"head": {"repo": {"full_name": head} if head else None}}}


class Guard(unittest.TestCase):
    def test_trusted_events_pass(self):
        for name, payload in (("push", {}), ("merge_group", {}), ("schedule", {}), ("workflow_dispatch", {}),
                              ("pull_request", pr(REPO))):
            r = guard(name, payload)
            self.assertEqual(r.returncode, 0, (name, r.stderr))
            self.assertIn("guard: ok", r.stdout)

    def test_refused(self):
        cases = {
            "fork PR": ("pull_request", pr("someone/ONEMINDOS"), REPO, REPO),
            "deleted head repo": ("pull_request", pr(None), REPO, REPO),
            "PR event without payload": ("pull_request", {}, REPO, REPO),
            "event off the allow-list": ("pull_request_target", pr(REPO), REPO, REPO),
            "other repository": ("push", {}, "someone/else", REPO),
            "repository not configured": ("push", {}, REPO, None),
        }
        for why, (name, payload, repo, want) in cases.items():
            r = guard(name, payload, repo, want)
            self.assertNotEqual(r.returncode, 0, why)
            self.assertIn("REFUSED", r.stderr, why)

    def test_clean_runs_after_the_guard(self):
        text = (KIT / "job-started.sh").read_text()
        self.assertLess(text.index("PY\n"), text.index("onemind-ci-job-clean.sh\n"))


class NoMachineData(unittest.TestCase):
    """The kit is public: addresses, keys and host paths belong in runner.env, which git ignores."""

    def files(self):
        return [p for p in KIT.iterdir() if p.is_file()]

    def test_no_private_addresses_keys_or_home_paths(self):
        for p in self.files():
            text = p.read_text()
            for ip in re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", text):
                addr = ipaddress.ip_address(ip)
                self.assertFalse(addr.is_private and not (addr.is_loopback or ip.startswith("192.0.2.")), f"{p.name}: {ip}")
            self.assertNotRegex(text, r"ssh-(ed25519|rsa) AAAA|PRIVATE KEY-----|/Users/|/home/(?!runner)", p.name)

    def test_machine_files_are_ignored(self):
        ignored = (KIT / ".gitignore").read_text().split()
        for name in ("runner.env", "vms.txt", "known_hosts*", "logs/"):
            self.assertIn(name, ignored)


class Wiring(unittest.TestCase):
    def test_every_setting_is_in_the_example(self):
        example = set(re.findall(r"^([A-Z_]+)=", (KIT / "runner.env.example").read_text(), re.M))
        used, local = set(), set()
        for name in ("up.sh", "down.sh", "register.sh", "provision.sh"):
            text = (KIT / name).read_text()
            used |= set(re.findall(r"\$\{?([A-Z][A-Z0-9_]+)", text))
            local |= set(re.findall(r"(?:^|[\s;])([A-Z][A-Z0-9_]+)=", text))
        used -= local | {"HOME", "RUNNER_VERSION", "RUNNER_SHA256"}  # the shell's own, and runner.pin
        self.assertEqual(used - example, set())

    def test_provision_installs_every_hook_and_register_wires_them(self):
        prov = (KIT / "provision.sh").read_text()
        reg = (KIT / "register.sh").read_text()
        up = (KIT / "up.sh").read_text()
        for hook in ("job-started.sh", "job-clean.sh", "job-done.sh"):
            self.assertIn(f"install -m 0755 -o root -g root {hook} ", prov)
            self.assertIn(hook, up)
        self.assertIn("ACTIONS_RUNNER_HOOK_JOB_STARTED=/usr/local/bin/onemind-ci-job-started.sh", reg)
        self.assertIn("ACTIONS_RUNNER_HOOK_JOB_COMPLETED=/usr/local/bin/onemind-ci-job-done-wrap.sh", reg)
        self.assertIn("ONEMIND_CI_REPO=$GH_REPO", reg)

    def test_runner_pin_is_shared_with_the_kvm_kit(self):
        self.assertIn('-C "$D/../ci-runner-kvm" runner.pin', (KIT / "up.sh").read_text())
        self.assertTrue((ROOT / "scripts" / "ci-runner-kvm" / "runner.pin").is_file())


if __name__ == "__main__":
    unittest.main()
