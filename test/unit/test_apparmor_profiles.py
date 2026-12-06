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
# The only profile flag allowed, and why: attach_disconnected changes how a disconnected path is named, never what is
# allowed or the mode. The gateway's unit has PrivateDevices=yes, so its stdin (/dev/null, opened by systemd on the
# host's /dev) is a disconnected path inside its namespace (train alpha-4: 6 getattr refusals of "dev/null").
FLAGS = {"onemind-gateway": "attach_disconnected"}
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
            flags = f" flags=({FLAGS[name]})" if name in FLAGS else ""
            self.assertEqual(lines[2], "profile %s%s {" % (name, flags), name)   # named after its file, attached by name only
            self.assertEqual(lines[-1], "}", name)
            for l in lines[3:-1]:
                self.assertTrue(l.endswith(",") or l.startswith("include <abstractions/"), f"{name}: {l!r}")
            self.assertEqual(sum(l.count("{") - l.count("}") for l in lines), 0, name)

    def test_enforce_mode_only(self):
        for name in CONFINED:
            # no complain, no unconfined, no kill: the one flag allowed (FLAGS) only names disconnected paths
            self.assertEqual(re.findall(r"flags\s*=\s*\(([^)]*)\)", rd(PROFILES, name)), [FLAGS[name]] if name in FLAGS else [], name)
            self.assertEqual(len(re.findall(r"flags\s*=", rd(PROFILES, name))), 1 if name in FLAGS else 0, name)
            # nothing that would let it leave the profile or change what the box sees
            self.assertNotRegex("\n".join(body(name)), r"\b(change_profile|pivot_root|mount|umount|remount)\b", name)


class Confinement(unittest.TestCase):
    def test_children_stay_under_the_profile(self):
        for name in CONFINED:
            for r in file_rules(name):
                if "x" in r["perms"] and r["deny"]:
                    self.assertEqual(r["perms"], "x", f"{name}: {r}")       # a deny runs nothing; plain x only
                elif "x" in r["perms"]:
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


# k3s's own data folder for a root caller (k3s pkg/datadir: DefaultDataDir). `k3s kubectl` re-executes its extracted
# binary from <data dir>/data/<hash>/bin/; a caller that is not root uses $HOME/.rancher/k3s, unless the root folder
# already holds that release (the alpha lab box: onemindd's `k3s kubectl` runs as root and extracts it there first).
K3S_ROOT_DATA_DIR = "/var/lib/rancher/k3s"
FIRSTBOOT = os.path.join(LAYER, "usr", "lib", "onemind", "onemind_firstboot.py")


def execs(name, path):
    """True when the profile lets `name` run `path` (an allow rule with x, and no deny rule for it)."""
    rules = file_rules(name)
    deny = any(r["deny"] and to_regex(r["path"]).match(path) for r in rules)
    return not deny and any(not r["deny"] and "x" in r["perms"] and to_regex(r["path"]).match(path) for r in rules)


class GatewayKubectl(unittest.TestCase):
    """Every program the gateway's kubectl runs is allowed by onemind-gateway (alpha live bug: 433 denials of
    /var/lib/rancher/k3s/data/<hash>/bin/k3s, so no app could ever install). F41 in CRITERIA-FIRSTBOOT.md section 38
    is the booted proof."""

    def chain(self):
        kubectl = re.search(r"ONEMIND_KUBECTL=(/\S+?)\\n", rd(FIRSTBOOT)).group(1)        # what gateway.env names
        wrapper = rd(LAYER + kubectl)
        k3s = re.search(r"^exec (/\S+) kubectl \"\$@\"$", wrapper, re.M).group(1)          # what the wrapper runs
        home = re.search(r"^Environment=HOME=(\S+)", rd(UNITS, "onemind-gateway.service"), re.M).group(1)
        out = [kubectl, k3s]
        for data_dir in (home + "/.rancher/k3s", K3S_ROOT_DATA_DIR):
            out += [f"{data_dir}/data/{'a' * 64}/bin/k3s", f"{data_dir}/data/{'a' * 64}/bin/kubectl"]
        return out

    def test_the_profile_lets_the_gateway_run_each_program_of_its_kubectl(self):
        chain = self.chain()
        self.assertEqual(chain[:2], ["/usr/lib/onemind/bin/kubectl", "/usr/local/bin/k3s"])
        for path in chain:
            self.assertTrue(execs("onemind-gateway", path), path)

    def test_the_wrapper_runs_the_k3s_the_image_installs(self):
        self.assertIn('install -D -m 755 "$T/$BIN" "$R%s"' % self.chain()[1], rd(ROOT, "os", "rootfs", "fetch-k3s.sh"))

    def test_the_gateway_never_runs_iptables_and_the_refusal_is_quiet(self):
        # Train alpha-4: 3x exec of /usr/sbin/xtables-nft-multi by comm=kubectl (k3s kubectl), refused, and kubectl
        # still answered. Never granted; denied explicitly, which AppArmor does not log unless the rule says audit.
        for prog in ("/usr/sbin/xtables-nft-multi", "/usr/sbin/xtables-legacy-multi"):
            self.assertFalse(execs("onemind-gateway", prog), prog)
            denies = [r for r in file_rules("onemind-gateway") if r["deny"] and to_regex(r["path"]).match(prog)]
            self.assertEqual([r["perms"] for r in denies], ["x"], prog)
        self.assertNotRegex("\n".join(body("onemind-gateway")), r"^audit\s+deny", "a logged deny would fail F41 again")

    def test_disconnected_dev_null_is_named_and_allowed(self):
        unit = rd(UNITS, "onemind-gateway.service")
        self.assertRegex(unit, r"(?m)^PrivateDevices=yes$")             # the cause: a private /dev
        self.assertNotRegex(unit, r"(?m)^StandardInput=")               # stdin is systemd's default, /dev/null
        self.assertEqual(FLAGS["onemind-gateway"], "attach_disconnected")
        rules = [r for r in file_rules("onemind-gateway") if not r["deny"] and to_regex(r["path"]).match("/dev/null")]
        self.assertTrue(any(set("rw") <= set(r["perms"]) for r in rules), rules)

    def test_the_gateway_may_connect_to_every_socket_its_unit_wants(self):
        # Train alpha-4: #1756 added onemind-terminal.socket to the gateway's unit but not to its profile, so the
        # Terminal's connect() would have been refused (and logged, failing F41 (b)); media.sock had the same gap.
        unit = rd(UNITS, "onemind-gateway.service")
        sockets = sorted(set(re.findall(r"\b(onemind-[a-z-]+\.socket)\b", unit)))
        self.assertIn("onemind-terminal.socket", sockets)
        writes = [to_regex(r["path"]) for r in file_rules("onemind-gateway") if not r["deny"] and "w" in r["perms"]]
        for sock in sockets:
            paths = [p for d in glob.glob(os.path.join(ROOT, "os", "rootfs", "layers", "*", "usr", "lib", "systemd",
                                                         "system", sock))
                     for p in re.findall(r"(?m)^ListenStream=(/\S+)$", rd(d))]
            self.assertTrue(paths, sock)
            for path in paths:
                self.assertTrue(any(w.match(path) for w in writes), f"{sock}: {path}")

    def test_only_k3s_itself_runs_from_the_root_data_folder(self):
        # containerd, runc and the CNI plugins sit next to it; the gateway never runs them.
        for other in ("containerd", "runc", "cni", "containerd-shim-runc-v2"):
            self.assertFalse(execs("onemind-gateway", f"{K3S_ROOT_DATA_DIR}/data/{'a' * 64}/bin/{other}"), other)
        self.assertFalse(execs("onemind-gateway", f"{K3S_ROOT_DATA_DIR}/server/x"))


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



F41_GOOD = 'KRC=0\nVERSION={ "major": "1", "gitVersion": "v1.37.2+k3s1", "platform": "linux/amd64" }\nGWDENIED=0\n'


class F41(unittest.TestCase):
    def setUp(self):
        self.fb = load_firstboot()

    def test_preregistered_and_wired(self):
        crit = rd(ROOT, "test", "qemu", "CRITERIA-FIRSTBOOT.md")
        self.assertIn("| F41 |", crit)
        self.assertIn(hashlib.sha256(crit.encode()).hexdigest() + "  CRITERIA-FIRSTBOOT.md", rd(ROOT, "test", "qemu", "PREREGISTRATION.sha256"))
        self.assertIn("f41(vm)", rd(ROOT, "test", "qemu", "firstboot.py"))

    def test_the_check_runs_the_gateway_kubectl_with_the_gateway_identity_and_profile(self):
        unit = rd(UNITS, "onemind-gateway.service")
        run = self.fb.F41_RUN
        for setting in ("User", "Group", "AppArmorProfile", "EnvironmentFile"):
            value = re.search(rf"^{setting}=(\S+)$", unit, re.M).group(1)
            self.assertIn(f"-p {setting}={value} ", run)
        self.assertIn("-p Environment=HOME=%s " % re.search(r"^Environment=HOME=(\S+)", unit, re.M).group(1), run)
        self.assertIn('"$ONEMIND_KUBECTL" get --raw /version', run)

    def test_the_check_hands_the_unit_no_terminal(self):
        # Train alpha-4 (run 47637790291): F41 failed with kubectl_runs_confined=True no_gateway_denials=False. With
        # --pipe the unit inherits the caller's descriptors; the harness types into a shell on the serial console, so
        # stdin was /dev/ttyS0, which onemind-gateway does not allow: the check made its own file_inherit denial.
        self.assertTrue(self.fb.F41_RUN.endswith(" </dev/null"), self.fb.F41_RUN)
        self.assertIn("--pipe", self.fb.F41_RUN)
        line = next(l for l in rd(ROOT, "test", "qemu", "firstboot.py").splitlines() if "V=$({F41_RUN}" in l)
        self.assertIn("{F41_RUN} 2>/dev/null)", line)                  # stdout a pipe, stderr /dev/null
        # /dev/null is what the profile lets every program inherit (abstractions/base); a terminal is not
        self.assertFalse(any(to_regex(r["path"]).match("/dev/ttyS0") for r in file_rules("onemind-gateway") if not r["deny"]))

    def test_the_detail_names_each_kind_of_denial(self):
        out = F41_GOOD.replace("GWDENIED=0", "GWDENIED=3") + (
            'GWDENY 2 apparmor="DENIED" operation="file_inherit" class="file" namespace="root" profile="onemind-gateway" '
            'name="/dev/ttyS0" comm="sh" requested_mask="wr" denied_mask="wr"\n'
            'GWDENY 1 apparmor="DENIED" operation="capable" class="cap" profile="onemind-gateway" comm="python3" '
            'capability=2 capname="dac_read_search"\n'
            'GWDENY 6 apparmor="DENIED" operation="getattr" class="file" info="Failed name lookup - disconnected path" '
            'error=-13 profile="onemind-gateway" name="dev/null" comm="python3" requested_mask="r" denied_mask="r"\n')
        self.assertEqual(self.fb.f41_denials(out), [
            "2x operation=file_inherit class=file name=/dev/ttyS0 requested_mask=wr denied_mask=wr comm=sh",
            "1x operation=capable class=cap capname=dac_read_search comm=python3",
            "6x operation=getattr class=file info=Failed name lookup - disconnected path name=dev/null requested_mask=r "
            "denied_mask=r comm=python3"])
        self.assertEqual(self.fb.f41_denials(F41_GOOD), [])
        self.assertIn("F41_DENIALS]", rd(ROOT, "test", "qemu", "firstboot.py"))   # collected after the kubectl run

    def test_a_confined_kubectl_and_no_denials_passes(self):
        c = self.fb.f41_judge(F41_GOOD)
        self.assertTrue(all(c.values()), c)

    def test_each_missing_fact_fails(self):
        for bad in (F41_GOOD.replace("GWDENIED=0", "GWDENIED=433"),      # the alpha lab box
                    F41_GOOD.replace("GWDENIED=0", "GWDENIED="),
                    F41_GOOD.replace("KRC=0", "KRC=1"),
                    F41_GOOD.replace("KRC=0", "KRC=64"),                  # ONEMIND_KUBECTL unset
                    F41_GOOD.replace("v1.37.2+k3s1", "v1.37.2"),
                    F41_GOOD.replace('{ "major"', '"major"'),
                    "KRC=0\nVERSION=\nGWDENIED=0\n"):
            self.assertFalse(all(self.fb.f41_judge(bad).values()), bad)


def allows(name, path, perm):
    """True when the profile grants `perm` on `path` (an allow rule with it, and no deny rule for it)."""
    rules = file_rules(name)
    deny = any(r["deny"] and to_regex(r["path"]).match(path) for r in rules)
    return not deny and any(not r["deny"] and perm in r["perms"] and to_regex(r["path"]).match(path) for r in rules)


class LiveReviewE3(unittest.TestCase):
    """The two smaller refusals of the alpha live review (E3), derived from the code that made them: neither access can
    be granted usefully, so the code stopped trying (F43 in CRITERIA-FIRSTBOOT.md section 40 is the booted proof)."""

    def test_the_host_helper_cannot_reach_chronyd_so_it_does_not_run_chronyc(self):
        chrony = rd(ROOT, "os", "rootfs", "layers", "debian-services", "usr", "lib", "systemd", "system", "chrony.service")
        self.assertRegex(chrony, r"(?m)^User=_chrony$")
        self.assertRegex(chrony, r"(?m)^RuntimeDirectory=chrony$")
        self.assertRegex(chrony, r"(?m)^RuntimeDirectoryMode=0700$")
        conf = rd(ROOT, "os", "rootfs", "layers", "debian-services", "etc", "chrony", "conf.d", "20-onemind-lan.conf")
        self.assertRegex(conf, r"(?m)^cmdport 0$")       # no UDP command port: chronyc has only the socket folder
        caps, rw, _ = unit_settings("onemind-host.service")
        self.assertNotIn("dac_override", caps)           # root without it cannot write into a 0700 _chrony folder
        self.assertFalse(any(p.startswith("/run") for p in rw))
        self.assertFalse(allows("onemind-host", "/run/chrony/chronyc.123.sock", "w"))
        go = rd(ROOT, "internal", "host", "timezone.go")
        self.assertIn('DefaultChronyDir = "/run/chrony"', go)
        gate, call = go.index("if t.chronyReachable() {"), go.index('run(ctx, "chronyc"')
        self.assertLess(gate, call)
        self.assertEqual(go.count('run(ctx, "chronyc"'), 1)

    def test_onemindd_runs_no_login_shell_as_root(self):
        _, _, profiles = unit_settings("onemindd.service")
        self.assertEqual(profiles, ["onemindd"])
        self.assertRegex(rd(UNITS, "onemindd.service"), r"(?m)^User=root$")
        self.assertFalse(allows("onemindd", "/dev/tty", "r"))
        self.assertFalse(allows("onemindd", "/dev/tty", "w"))
        detect = rd(ROOT, "internal", "detect", "detect.go")
        self.assertIn('Shell: personShell(os.Geteuid(), os.Getenv("SHELL"))', detect)
        self.assertNotIn('Shell: os.Getenv("SHELL")', detect)
        self.assertRegex(rd(ROOT, "internal", "detect", "agents_probe.go"), r"if euid == 0 \{\n\t\treturn \"\"")


F43_GOOD = "ACTIVE=active\nUP=842\nTIME=200\nDENIED=0\n"


class F43(unittest.TestCase):
    def setUp(self):
        self.fb = load_firstboot()

    def test_preregistered_and_wired_right_after_f41(self):
        crit = rd(ROOT, "test", "qemu", "CRITERIA-FIRSTBOOT.md")
        self.assertIn("| F43 |", crit)
        self.assertIn(hashlib.sha256(crit.encode()).hexdigest() + "  CRITERIA-FIRSTBOOT.md", rd(ROOT, "test", "qemu", "PREREGISTRATION.sha256"))
        src = rd(ROOT, "test", "qemu", "firstboot.py")
        self.assertIn("f41(vm)\n        vm.mark(\"F43", src)
        self.assertEqual(set(self.fb.F43_PROFILES), {"onemindd", "onemind-host"})

    def test_the_check_reads_the_host_time_route_and_both_profiles(self):
        import inspect
        code = inspect.getsource(self.fb.f43)
        self.assertIn("http://host/v1/time", code)
        self.assertIn("journalctl -k -b", code)
        self.assertIn("onemindd.service", code)

    def test_nothing_refused_passes(self):
        c = self.fb.f43_judge(F43_GOOD)
        self.assertTrue(all(c.values()), c)

    def test_each_missing_fact_fails(self):
        for bad in (F43_GOOD.replace("DENIED=0", "DENIED=8"),            # the alpha lab box: onemindd on /dev/tty
                    F43_GOOD.replace("DENIED=0", "DENIED=1"),            # onemind-host on chronyc's socket
                    F43_GOOD.replace("DENIED=0", "DENIED="),
                    F43_GOOD.replace("TIME=200", "TIME=404"),
                    F43_GOOD.replace("TIME=200", "TIME=000"),
                    F43_GOOD.replace("UP=842", "UP=12"),
                    F43_GOOD.replace("UP=842\n", ""),
                    F43_GOOD.replace("ACTIVE=active", "ACTIVE=failed")):
            self.assertFalse(all(self.fb.f43_judge(bad).values()), bad)


if __name__ == "__main__":
    unittest.main()
