# SPDX-License-Identifier: Apache-2.0
"""OneRadio core (founder 2026-12-06, Debian native first): static checks on the files that put the headless ham radio
tools on the Debian image. Stdlib only.

The core comes from Debian 13 (no source builds, no pip), only on the Debian leg; the GUI programs and Meshtastic stay
off the image (they are kits); Debian's direwolf.service is masked so no modem starts by itself; and F60/F61 judge the
booted image (test/qemu/CRITERIA-FIRSTBOOT.md section 48)."""
import hashlib, importlib.util, json, os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CORE = ["libhamlib-utils", "direwolf", "rtl-sdr", "ax25-tools", "ax25-apps", "soapysdr-tools", "soapysdr-module-rtlsdr"]
GUI = {"wsjtx", "fldigi", "js8call", "jtdx", "gqrx-sdr", "cubicsdr", "gnuradio", "gpredict", "xastir", "qsstv", "freedv",
       "cqrlog", "chirp", "flrig", "wfview", "trustedqsl"}


def rd(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read().replace("\r\n", "\n")


def words(path):
    return set(re.sub(r"#.*", "", rd(path)).split())


class OneRadioImage(unittest.TestCase):
    def test_the_core_is_in_the_debian_list_only(self):
        self.assertTrue(set(CORE) <= words("os/rootfs/packages/debian-common.txt"))
        for other in ("ubuntu-common.txt", "ubuntu-amd64.txt", "debian-amd64.txt", "debian-arm64.txt"):
            self.assertFalse(set(CORE) & words(f"os/rootfs/packages/{other}"), other)

    def test_gui_programs_meshtastic_and_bluez_stay_off_the_image(self):
        listed = set()
        for f in os.listdir(os.path.join(ROOT, "os/rootfs/packages")):
            listed |= words(f"os/rootfs/packages/{f}")
        self.assertFalse((GUI | {"python3-meshtastic", "bluez"}) & listed)
        self.assertFalse({p for p in listed if p.startswith("hamradio-")})  # no blend metapackage pulls a task in

    def test_direwolf_service_is_masked_and_the_tools_are_checked_at_build_on_the_debian_leg(self):
        cf = rd("os/rootfs/Containerfile")
        debian = re.search(r'if \[ "\$\{LEG\}" = debian \]; then \\\n(.*?)\n    else rm -f /usr/lib/sysusers.d/onemind-pim-dav.conf', cf, re.S)
        self.assertIsNotNone(debian)
        block = debian.group(1)
        self.assertIn("systemctl mask direwolf.service >/dev/null", block)
        m = re.search(r"for t in ([^;]*rigctl[^;]*); do command -v \$t", block)
        self.assertIsNotNone(m)
        self.assertTrue({"rigctl", "rotctl", "direwolf", "rtl_test", "kissattach", "axlisten", "SoapySDRUtil"} <= set(m.group(1).split()))
        self.assertNotRegex(cf, r"systemctl (enable|unmask)[^;]*direwolf")

    def test_the_gateway_table_names_the_same_core(self):
        doc = json.loads(rd("sdk/schema/onemind.oneradio.json"))
        self.assertEqual([t["package"] for t in doc["core"]], CORE)

    def test_f60_and_f61_are_pre_registered(self):
        crit = rd("test/qemu/CRITERIA-FIRSTBOOT.md")
        self.assertIn("| F60 |", crit)
        self.assertIn("| F61 |", crit)
        self.assertIn("rigctl --version", crit)
        self.assertIn("direwolf -h", crit)

    def test_f60_and_f61_are_run_on_the_first_boot_and_the_hash_is_recorded(self):
        crit = rd("test/qemu/CRITERIA-FIRSTBOOT.md")
        self.assertIn(hashlib.sha256(crit.encode()).hexdigest() + "  CRITERIA-FIRSTBOOT.md", rd("test/qemu/PREREGISTRATION.sha256"))
        fb = rd("test/qemu/firstboot.py")
        self.assertIn("f60(vm)", fb)
        self.assertIn("f61(vm, token)", fb)


def load_firstboot():
    spec = importlib.util.spec_from_file_location("firstboot_f60", os.path.join(ROOT, "test", "qemu", "firstboot.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class F60(unittest.TestCase):
    def setUp(self):
        self.fb = load_firstboot()
        self.good = "\n".join(
            ["OSID=debian", *[f"PKG_{p}=install ok installed" for p in CORE],
             "RIGCTL_RC=0", "RIGCTL|rigctl Hamlib 4.6.2 2025-01-01T00:00:00Z SHA=abc",
             "DW_RC=1", "DW|Dire Wolf version 1.7", "DW|Usage: direwolf [options] [ - | stdin | UDP:nnnn ]",
             *[f"X_{x}=yes" for x in self.fb.F60_EXEC],
             "SOAPY_RC=0", "SOAPY|Lib Version: v0.8.1-5", "SOAPY|Available factories... rtlsdr",
             "DW_ENABLED=masked", "PGREP=none"])

    def test_the_whole_core_passes(self):
        c = self.fb.f60_judge(self.good)
        self.assertTrue(all(c.values()), c)

    def test_each_missing_fact_fails(self):
        for bad, key in ((self.good.replace("PKG_direwolf=install ok installed", "PKG_direwolf="), "installed"),
                         (self.good.replace("RIGCTL_RC=0", "RIGCTL_RC=127"), "rigctl"),
                         (self.good.replace("rigctl Hamlib 4.6.2", "rigctl: command not found"), "rigctl"),
                         (self.good.replace("DW_RC=1", "DW_RC=124"), "direwolf"),
                         (self.good.replace("DW|Dire Wolf version 1.7", "DW|"), "direwolf"),
                         (self.good.replace("X_/usr/sbin/kissattach=yes", "X_/usr/sbin/kissattach=no"), "executables"),
                         (self.good.replace("Available factories... rtlsdr", "Available factories... null"), "soapysdr"),
                         (self.good.replace("DW_ENABLED=masked", "DW_ENABLED=enabled"), "direwolf_masked"),
                         (self.good.replace("PGREP=none", "PGREP= direwolf"), "nothing_running"),
                         (self.good.replace("PGREP=none", "PGREP= pgrep-error"), "nothing_running")):
            c = self.fb.f60_judge(bad)
            self.assertFalse(c[key], key)

    def test_the_ubuntu_hedge_is_not_applicable(self):
        self.assertIsNone(self.fb.f60_judge("OSID=ubuntu"))
        self.assertIsNone(self.fb.f61_judge("OSID=ubuntu"))

    def test_f61_needs_every_version_to_equal_dpkg(self):
        versions = {p: f"1.0-{i}" for i, p in enumerate(CORE)}
        body = {"schema": "onemind.oneradio/v1", "kits": [{"id": "sdr", "packages": [{"name": "gqrx-sdr"}]}],
                "tools": [{"package": p, "present": True, "version": v} for p, v in versions.items()]}
        line = lambda b, d: "OSID=debian\nF61 " + json.dumps({"code": 200, "body": b, "dpkg": d})
        self.assertTrue(all(self.fb.f61_judge(line(body, versions)).values()))
        off = dict(versions, direwolf="9.9")
        self.assertFalse(self.fb.f61_judge(line(body, off))["tools_match_dpkg"])
        self.assertFalse(self.fb.f61_judge(line(body, dict(versions, direwolf=None)))["tools_match_dpkg"])
        self.assertFalse(self.fb.f61_judge(line(dict(body, kits=[]), versions))["kits_listed"])
        self.assertFalse(self.fb.f61_judge(line(dict(body, schema="x"), versions))["answers"])
        self.assertFalse(any(self.fb.f61_judge("OSID=debian\nF61 not json").values()))


if __name__ == "__main__":
    unittest.main()
