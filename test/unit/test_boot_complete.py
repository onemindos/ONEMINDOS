# SPDX-License-Identifier: Apache-2.0
"""The health gate is the unit systemd's boot-complete.target requires (Debian-native audit rank 10, row 77).

systemd.special(7): a unit that decides whether a boot succeeded orders itself Before=boot-complete.target and the
target Requires= it; units that should run only on good boots (systemd-bless-boot.service, meta-rauc's
rauc-mark-good.service) order themselves After= the target and pull it in with Requires=. RAUC stays the A/B decider:
the gate still runs `rauc status mark-good` itself. F45 (CRITERIA-FIRSTBOOT.md section 42) checks the loaded wiring on
a booted image."""
import glob, hashlib, importlib.util, os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UNIT = os.path.join(ROOT, "os", "gate", "onemind-health-gate.service")
GATE = os.path.join(ROOT, "os", "gate", "onemind-health-gate")
CONTAINERFILE = os.path.join(ROOT, "os", "rootfs", "Containerfile")


def rd(*p):
    with open(os.path.join(*p)) as f:
        return f.read()


def sections(text):
    """{section: {key: [values, space-split, in order]}} of a unit file (comments and blank lines dropped)."""
    out, cur = {}, None
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(("#", ";")):
            continue
        m = re.fullmatch(r"\[(\w+)\]", line)
        if m:
            cur = out.setdefault(m.group(1), {})
            continue
        k, _, v = line.partition("=")
        cur.setdefault(k.strip(), []).extend(v.split())
    return out


def image_units():
    """Every systemd unit file the image ships from this repo (layers, gate, recovery, rauc, boards)."""
    pats = ["os/rootfs/layers/**/systemd/system/**/*", "os/gate/*.service", "os/recovery/*.service",
            "os/rauc/*.service", "os/boards/**/systemd/system/**/*"]
    seen = set()
    for p in pats:
        for f in glob.glob(os.path.join(ROOT, p), recursive=True):
            if os.path.isfile(f) and re.search(r"\.(service|target|mount|timer|socket|path|conf)$", f):
                seen.add(f)
    return sorted(seen)


def load_firstboot():
    spec = importlib.util.spec_from_file_location("firstboot_f45", os.path.join(ROOT, "test", "qemu", "firstboot.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class GateBeforeBootComplete(unittest.TestCase):
    def setUp(self):
        self.u = sections(rd(UNIT))

    def test_ordered_before_the_target(self):
        self.assertIn("boot-complete.target", self.u["Unit"]["Before"])

    def test_the_target_requires_it_once_enabled(self):
        # [Install] RequiredBy= is what `systemctl enable` turns into boot-complete.target.requires/<gate>.
        self.assertEqual(self.u["Install"]["RequiredBy"], ["boot-complete.target"])
        self.assertIn("multi-user.target", self.u["Install"]["WantedBy"])   # the gate still runs on every boot

    def test_the_containerfile_enables_the_gate(self):
        enable = re.findall(r"systemctl enable ([^;]*?)>/dev/null", rd(CONTAINERFILE), re.S)
        self.assertTrue(any("onemind-health-gate.service" in e.split() for e in
                            (x.replace("\\\n", " ") for x in enable)), "the RequiredBy link is made by enable")

    def test_started_means_decided(self):
        # Type=notify: the target waits for READY=1, which the gate sends only after its decision.
        self.assertEqual(self.u["Service"]["Type"], ["notify"])
        gate = rd(GATE)
        trial = re.search(r"(?ms)^trial\)\n(.*?);;", gate).group(1)
        self.assertLess(trial.index("if commit; then"), trial.index("notify_ready mark-good"))
        # a trial that fails reboots (mark-bad) or exits 1 (unit failed): neither says READY, so the target is not reached
        tail = trial[trial.index("verdict=image-bad"):]
        self.assertNotIn("notify_ready", tail)
        self.assertIn("systemctl reboot", tail)
        self.assertIn("exit 1", tail)

    def test_the_target_is_not_pulled_into_every_boot(self):
        # systemd.special(7): pulled in only by units that want to run on good boots. Nothing in the image does yet,
        # so this change alters no boot transaction.
        for k in ("Wants", "Requires", "Requisite", "BindsTo", "Upholds"):
            self.assertNotIn("boot-complete.target", self.u["Unit"].get(k, []), k)

    def test_rauc_stays_the_decider(self):
        self.assertIn("rauc status mark-good booted", rd(GATE))
        shipped = [os.path.basename(f) for f in image_units()]
        self.assertNotIn("rauc-mark-good.service", shipped, "the gate is the only mark-good caller")


class NoCycleThroughTheTarget(unittest.TestCase):
    """A unit the gate needs first must never wait for boot-complete.target (an ordering cycle systemd would break by
    dropping a job, possibly the gate's)."""

    def test_nothing_the_gate_waits_for_is_after_the_target(self):
        gate = sections(rd(UNIT))["Unit"]
        before_gate = set(gate.get("After", []) + gate.get("Wants", []) + gate.get("Requires", []))
        for f in image_units():
            name = os.path.basename(f)
            u = sections(rd(f)).get("Unit", {})
            after_target = "boot-complete.target" in u.get("After", [])
            if after_target:
                self.assertNotIn(name, before_gate, f)
                self.assertNotIn("onemind-health-gate.service", u.get("Before", []), f)


class F45(unittest.TestCase):
    def setUp(self):
        self.fb = load_firstboot()

    GOOD = "\n".join(["REQBY=boot-complete.target", "AFTER=sysinit.target onemind-health-gate.service systemd-journald.socket",
                      "GATE=active", "START=0", "TARGET=active", "JOURNAL=ok"])

    def test_preregistered_and_wired(self):
        crit = rd(ROOT, "test", "qemu", "CRITERIA-FIRSTBOOT.md")
        self.assertIn("| F45 |", crit)
        self.assertIn(hashlib.sha256(crit.encode()).hexdigest() + "  CRITERIA-FIRSTBOOT.md",
                      rd(ROOT, "test", "qemu", "PREREGISTRATION.sha256"))
        self.assertIn("f45(vm)", rd(ROOT, "test", "qemu", "firstboot.py"))

    def test_wired_and_reached_passes(self):
        c = self.fb.f45_judge(self.GOOD)
        self.assertTrue(all(c.values()), c)

    def test_an_unrelated_cycle_is_not_this_change(self):
        out = self.GOOD + "\nCYCLE=foo.service: Found ordering cycle on bar.service/start"
        self.assertTrue(all(self.fb.f45_judge(out).values()))

    def test_each_missing_fact_fails(self):
        for bad in (self.GOOD.replace("REQBY=boot-complete.target", "REQBY="),
                    self.GOOD.replace(" onemind-health-gate.service", ""),
                    self.GOOD.replace("GATE=active", "GATE=activating"),
                    self.GOOD.replace("START=0", "START=124"),
                    self.GOOD.replace("TARGET=active", "TARGET=inactive"),
                    self.GOOD.replace("JOURNAL=ok", ""),
                    self.GOOD + "\nCYCLE=boot-complete.target: Found ordering cycle on onemind-health-gate.service/start",
                    self.GOOD.replace("REQBY=boot-complete.target", "REQBY=boot-complete.targetx")):
            self.assertFalse(all(self.fb.f45_judge(bad).values()), bad)


if __name__ == "__main__":
    unittest.main()
