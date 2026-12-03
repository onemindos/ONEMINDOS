# SPDX-License-Identifier: Apache-2.0
"""The OneMind AppArmor profiles (Lane I I28, os/rootfs/layers/onemind/etc/apparmor.d), checked without a VM.

Each profile must compile (apparmor_parser when this host has an AppArmor 4 userland, else a syntax check), stay in
enforce mode, run programs only under itself (ix) and never from a folder it may write, and agree with the unit it
confines: the same capabilities as the unit's CapabilityBoundingSet, write access to every ReadWritePaths and
RuntimeDirectory, and no write outside them except connecting to sockets. The booted proof (loaded in enforce mode, the
services running under them) is F37 in test/qemu/CRITERIA-FIRSTBOOT.md, run by CI's image battery.
"""
import glob, hashlib, importlib.util, os, re, shutil, subprocess, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LAYER = os.path.join(ROOT, "os", "rootfs", "layers", "onemind")
PROFILES = os.path.join(LAYER, "etc", "apparmor.d")
UNITS = os.path.join(LAYER, "usr", "lib", "systemd", "system")
# profile -> the unit it confines
CONFINED = {"onemind-gateway": "onemind-gateway.service", "onemindd": "onemindd.service",
            "onemind-host": "onemind-host.service", "onemind-firewall-read": "onemind-firewall-read@.service",
            "onemind-setup-helper": "onemind-setup-helper@.service"}
# The one exec from a writable folder, and why: `k3s kubectl` extracts its binaries under the caller's HOME
# (k3s cmd/k3s stageAndRun; the gateway's HOME is /data/onemind/gateway). A read-only kubectl is the follow-up.
WRITABLE_EXEC = {("onemind-gateway", "/data/onemind/gateway/.rancher/k3s/data/*/bin/*")}
RULE = re.compile(r"^(?P<deny>deny\s+)?(?:owner\s+)?(?P<path>[/@]\S*)\s+(?P<perms>[rwaklmixuUpPcC]+)\s*,$")


def rd(*p):
    with open(os.path.join(*p)) as f:
        return f.read()


def body(name):
    return [l.split("#", 1)[0].strip() for l in rd(PROFILES, name).splitlines() if l.split("#", 1)[0].strip()]


def file_rules(name):
    return [m.groupdict() for m in (RULE.match(l) for l in body(name)) if m]


def to_regex(pat):
    """An AppArmor path glob as a Python regex (the subset these profiles use)."""
    pat = pat.replace("@{PROC}", "/proc/").replace("@{pid}", "[0-9]+")
    out, i = "", 0
    while i < len(pat):
        if pat.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pat[i] == "[":                     # a character class, copied as it is
            j = pat.index("]", i)
            out, i = out + pat[i:j + 1], j + 1
        else:
            out, i = out + {"*": "[^/]*", "?": "[^/]", "{": "(?:", "}": ")", ",": "|"}.get(pat[i], re.escape(pat[i])), i + 1
    return re.compile("^" + out + "$")


def sample(pat):
    """One concrete path an exec rule's glob matches."""
    s = re.sub(r"\{([^,}]*)[^}]*\}", r"\1", pat)
    return s.replace("**", "a/b").replace("*", "x")


def unit_settings(unit):
    """CapabilityBoundingSet, ReadWritePaths, RuntimeDirectory, OpenFile and AppArmorProfile of a unit and its drop-ins."""
    texts = [rd(UNITS, unit)] + [rd(f) for f in sorted(glob.glob(os.path.join(UNITS, unit + ".d", "*.conf")))]
    caps, rw, profiles = set(), [], []
    for t in texts:
        for k, v in re.findall(r"(?m)^(CapabilityBoundingSet|ReadWritePaths|RuntimeDirectory|OpenFile|AppArmorProfile)=(.*)$", t):
            if k == "CapabilityBoundingSet":
                assert not v.startswith("~"), unit
                caps = set() if not v.strip() else caps | {c.lower().removeprefix("cap_") for c in v.split()}
            elif k == "ReadWritePaths":
                rw += [p.lstrip("-+") for p in v.split()]
            elif k == "RuntimeDirectory":
                rw += ["/run/" + p for p in v.split()]
            elif k == "OpenFile":
                rw.append(v.split(":", 1)[0])
            else:
                profiles.append(v)
    return caps, rw, profiles


class Compiles(unittest.TestCase):
    def test_the_profiles_and_the_units_match_one_to_one(self):
        self.assertEqual(sorted(os.listdir(PROFILES)), sorted(CONFINED))

    def test_apparmor_parser_compiles_each_profile(self):
        parser = shutil.which("apparmor_parser") or ("/sbin/apparmor_parser" if os.path.exists("/sbin/apparmor_parser") else None)
        if not parser or not os.path.exists("/etc/apparmor.d/abi/4.0"):
            self.skipTest("no AppArmor 4 userland on this host; Syntax below and the image build (Containerfile) compile them")
        for name in CONFINED:
            r = subprocess.run([parser, "--skip-kernel-load", "--skip-cache", "--skip-read-cache", os.path.join(PROFILES, name)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f"{name}: {r.stderr}")

    def test_the_image_build_compiles_them_and_loads_them_at_boot(self):
        cf = rd(ROOT, "os", "rootfs", "Containerfile")
        self.assertIn('for f in /etc/apparmor.d/onemind*; do apparmor_parser --skip-kernel-load --skip-cache --skip-read-cache "$f"; done', cf)
        self.assertIn("systemctl enable apparmor.service", cf)


class Syntax(unittest.TestCase):
    def test_each_statement_is_well_formed(self):
        for name in CONFINED:
            lines = body(name)
            self.assertEqual(lines[0], "abi <abi/4.0>,", name)
            self.assertEqual(lines[1], "include <tunables/global>", name)
            self.assertEqual(lines[2], "profile %s {" % name, name)   # named after its file, attached by name only
            self.assertEqual(lines[-1], "}", name)
            for l in lines[3:-1]:
                self.assertTrue(l.endswith(",") or l.startswith("include <abstractions/"), f"{name}: {l!r}")
            self.assertEqual(sum(l.count("{") - l.count("}") for l in lines), 0, name)

    def test_enforce_mode_only(self):
        for name in CONFINED:
            self.assertNotRegex(rd(PROFILES, name), r"flags\s*=", name)   # no complain, no unconfined, no kill
            # nothing that would let it leave the profile or change what the box sees
            self.assertNotRegex("\n".join(body(name)), r"\b(change_profile|pivot_root|mount|umount|remount)\b", name)


class Confinement(unittest.TestCase):
    def test_children_stay_under_the_profile(self):
        for name in CONFINED:
            for r in file_rules(name):
                if "x" in r["perms"]:
                    self.assertIn("ix", r["perms"], f"{name}: {r}")
                    self.assertFalse(set(r["perms"]) & set("uUpPcC"), f"{name}: {r}")

    def test_no_program_runs_from_a_folder_the_profile_can_write(self):
        for name in CONFINED:
            rules = file_rules(name)
            writes = [to_regex(r["path"]) for r in rules if not r["deny"] and set(r["perms"]) & set("wa")]
            for r in rules:
                if "x" in r["perms"] and (name, r["path"]) not in WRITABLE_EXEC:
                    s = sample(r["path"])
                    self.assertFalse([w.pattern for w in writes if w.match(s)], f"{name}: {r['path']} is writable")

    def test_secrets_of_others_are_denied(self):
        for name in ("onemind-gateway", "onemind-host", "onemind-setup-helper", "onemindd"):
            denied = [to_regex(r["path"]) for r in file_rules(name) if r["deny"]]
            self.assertTrue(any(d.match("/etc/shadow") for d in denied), name)
        gw = [to_regex(r["path"]) for r in file_rules("onemind-gateway") if r["deny"]]
        self.assertTrue(any(d.match("/data/onemind/nats/keys/onemindd.nk") for d in gw))


class MatchesTheUnit(unittest.TestCase):
    def test_each_unit_attaches_its_profile_and_fails_without_it(self):
        for name, unit in CONFINED.items():
            self.assertEqual(unit_settings(unit)[2], [name], unit)   # no "-": never unconfined by accident

    def test_capabilities_equal_the_bounding_set(self):
        for name, unit in CONFINED.items():
            caps = set(re.findall(r"^capability (\w+),$", "\n".join(body(name)), re.M))
            self.assertEqual(caps, unit_settings(unit)[0], name)

    def test_every_writable_path_of_the_unit_is_writable_in_the_profile(self):
        for name, unit in CONFINED.items():
            writes = [to_regex(r["path"]) for r in file_rules(name) if not r["deny"] and "w" in r["perms"]]
            m = lambda p: any(w.match(p) for w in writes)
            for p in unit_settings(unit)[1]:
                self.assertTrue(m(p) or (m(p + "/") and m(p + "/x")), f"{name}: {p}")

    def test_nothing_else_is_writable_except_sockets_devices_and_private_tmp(self):
        for name, unit in CONFINED.items():
            rw = [p.rstrip("/") for p in unit_settings(unit)[1]] + ["/tmp", "/var/tmp", "/dev/shm"]
            for r in file_rules(name):
                if r["deny"] or not set(r["perms"]) & set("wa"):
                    continue
                s = sample(r["path"]).rstrip("/")
                inside = any(s == p or s.startswith(p + "/") for p in rw)
                connect = re.search(r"(\.sock|\.ctl|^/run/systemd/private)$", s) or s.startswith("/dev/")
                self.assertTrue(inside or connect, f"{name}: {r['path']} is writable but not in {unit}")


def load_firstboot():
    spec = importlib.util.spec_from_file_location("firstboot", os.path.join(ROOT, "test", "qemu", "firstboot.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GOOD = "\n".join(["AAENABLED=Y"] + [f"AAPROF {p} (enforce)" for p in CONFINED]
                 + [f"ACTIVE_{u}=active\nLABEL_{u}={u} (enforce)" for u in ("onemind-gateway", "onemindd", "onemind-host")]
                 + ["FWJSON=1", "HEALTHZ=200", "DENIED=0"])


class F37(unittest.TestCase):
    def setUp(self):
        self.fb = load_firstboot()

    def test_preregistered_and_wired(self):
        crit = rd(ROOT, "test", "qemu", "CRITERIA-FIRSTBOOT.md")
        self.assertIn("| F37 |", crit)
        self.assertIn(hashlib.sha256(crit.encode()).hexdigest() + "  CRITERIA-FIRSTBOOT.md", rd(ROOT, "test", "qemu", "PREREGISTRATION.sha256"))
        self.assertIn("f37(vm)", rd(ROOT, "test", "qemu", "firstboot.py"))
        self.assertEqual(set(self.fb.AA_PROFILES), set(CONFINED))

    def test_all_enforced_passes(self):
        c = self.fb.f37_judge(GOOD)
        self.assertTrue(all(c.values()), c)

    def test_each_missing_fact_fails(self):
        for bad in (GOOD.replace("AAENABLED=Y", "AAENABLED=N"),
                    GOOD.replace("AAPROF onemindd (enforce)", "AAPROF onemindd (complain)"),
                    GOOD.replace("AAPROF onemind-setup-helper (enforce)\n", ""),
                    GOOD.replace("LABEL_onemind-gateway=onemind-gateway (enforce)", "LABEL_onemind-gateway=unconfined"),
                    GOOD.replace("LABEL_onemind-host=onemind-host (enforce)", "LABEL_onemind-host=onemindd (enforce)"),
                    GOOD.replace("ACTIVE_onemindd=active", "ACTIVE_onemindd=failed"),
                    GOOD.replace("FWJSON=1", "FWJSON=0"), GOOD.replace("HEALTHZ=200", "HEALTHZ=000")):
            self.assertFalse(all(self.fb.f37_judge(bad).values()), bad)

    def test_denials_are_information_not_a_verdict(self):
        self.assertTrue(all(self.fb.f37_judge(GOOD.replace("DENIED=0", "DENIED=7")).values()))


if __name__ == "__main__":
    unittest.main()
