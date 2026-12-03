# SPDX-License-Identifier: Apache-2.0
"""L5: the one-command try scripts in deploy/try/ run for real against fake tools and fake downloads.

No network, no VM, no hypervisor: `curl`, `uname`, `open`, `brew`, `virt-install`, `qemu-system-*` and the checksum
tools are small fakes first on PATH that record what they were asked. The scripts' own logic (architecture check,
consent question, checksum check, what gets opened) runs unchanged. try-windows.ps1 cannot run here (no PowerShell
on the Mac or the CI runner); it gets static checks, and a real parse and dry run when `pwsh` is installed.
"""
import hashlib, os, shutil, stat, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TRY = ROOT / "deploy" / "try"
SHA = "#!/usr/bin/env python3\nimport hashlib,sys\nargs=[a for a in sys.argv[1:] if a not in ('-a','256')]\nfor f in args:\n    print(hashlib.sha256(open(f,'rb').read()).hexdigest()+'  '+f)\n"
CURL = """#!/bin/sh
# fake curl: records the call, copies the named file out of $FAKE_SERVER
out=""; url=""; proto=""
while [ $# -gt 0 ]; do
  case "$1" in -o) out="$2"; shift ;; --proto) proto="$2"; shift ;; -*) ;; *) url="$1" ;; esac
  shift
done
echo "$url proto=$proto" >> "$FAKE_LOG/curl"
src="$FAKE_SERVER/$(basename "$url")"
[ -f "$src" ] || exit 22
cp "$src" "$out"
"""
RECORD = '#!/bin/sh\necho "$0 $*" >> "$FAKE_LOG/$(basename "$0")"\n'
UNAME = '#!/bin/sh\ncase "$1" in -s) echo "$FAKE_OS";; -m) echo "$FAKE_ARCH";; *) echo "$FAKE_OS";; esac\n'


def write_exe(path, text):
    Path(path).write_text(text)
    Path(path).chmod(0o755)


class Env:
    """A fake machine: tools dir, fake download server, log dir, home."""

    def __init__(self, tc, os_name="Darwin", arch="arm64", tools=("open", "brew"), kind="mac", good=True):
        self.tmp = Path(tempfile.mkdtemp()); tc.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin, self.server, self.log, self.home = (self.tmp / n for n in ("bin", "server", "log", "home"))
        for d in (self.bin, self.server, self.log, self.home):
            d.mkdir()
        write_exe(self.bin / "curl", CURL); write_exe(self.bin / "uname", UNAME)
        write_exe(self.bin / "shasum", SHA); write_exe(self.bin / "sha256sum", SHA)
        for t in tools:
            write_exe(self.bin / t, RECORD)
        self.vars = {"FAKE_OS": os_name, "FAKE_ARCH": arch, "FAKE_LOG": str(self.log), "FAKE_SERVER": str(self.server)}
        self.make_server(kind, good)

    def make_server(self, kind, good):
        if kind == "mac":
            name = "onemind-arm64-efi-0.1.0-dev.9.utm.zip"
            with zipfile.ZipFile(self.server / name, "w") as z:
                z.writestr("onemind-arm64-efi-0.1.0-dev.9.utm/config.plist", "<plist/>")
        else:
            name = "onemind-x86_64-efi-0.1.0-dev.9.qcow2"
            (self.server / name).write_bytes(b"qcow2-bytes")
        digest = hashlib.sha256((self.server / name).read_bytes()).hexdigest() if good else "0" * 64
        (self.server / "SHA256SUMS-trial").write_text(f"{digest}  {name}\n")
        self.name = name

    def run(self, script, answer=None, **extra):
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.home), "ONEMIND_TRY_BASE_URL": "https://example.invalid/dl",
               "ONEMIND_TRY_DIR": str(self.tmp / "dest"), "ONEMIND_TRY_APP_DIRS": str(self.tmp / "apps"), **self.vars}
        env.update({k: str(v) for k, v in extra.items()})
        if answer is not None:
            (self.tmp / "tty").write_text(answer + "\n")
            env["ONEMIND_TRY_TTY"] = str(self.tmp / "tty")
        else:
            env["ONEMIND_TRY_TTY"] = str(self.tmp / "no-such-tty")
        return subprocess.run(["sh", str(TRY / script)], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)

    def logged(self, tool):
        f = self.log / tool
        return f.read_text().splitlines() if f.exists() else []

    def install_utm(self):
        (self.tmp / "apps" / "UTM.app").mkdir(parents=True)


class MacTry(unittest.TestCase):
    def test_happy_path_downloads_verifies_unzips_and_opens_in_utm(self):
        e = Env(self); e.install_utm()
        r = e.run("try.sh")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Checksum OK", r.stdout)
        opened = e.logged("open")
        self.assertEqual(len(opened), 1)
        self.assertTrue(opened[0].endswith("onemind-arm64-efi-0.1.0-dev.9.utm"), opened)
        self.assertTrue((self.tmp_dest(e) / "onemind-arm64-efi-0.1.0-dev.9.utm" / "config.plist").exists())
        self.assertEqual(e.logged("brew"), [])
        self.assertIn("onemind.local:8080", r.stdout)

    @staticmethod
    def tmp_dest(e):
        return e.tmp / "dest"

    def test_only_https_downloads_from_the_given_base_url(self):
        e = Env(self); e.install_utm(); e.run("try.sh")
        calls = e.logged("curl")
        self.assertEqual(len(calls), 2)
        for c in calls:
            self.assertTrue(c.startswith("https://example.invalid/dl/"), c)
            self.assertTrue(c.endswith("proto==https"), c)

    def test_dry_run_opens_and_installs_nothing(self):
        e = Env(self); e.install_utm()
        r = e.run("try.sh", ONEMIND_TRY_DRY_RUN=1)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("[dry run] would run: open", r.stdout)
        self.assertEqual(e.logged("open"), [])

    def test_missing_utm_dry_run_says_it_would_ask_and_does_not_install(self):
        e = Env(self)
        r = e.run("try.sh", ONEMIND_TRY_DRY_RUN=1)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("would ask, then run: brew install --cask utm", r.stdout)
        self.assertEqual(e.logged("brew"), [])

    def test_missing_utm_without_a_yes_never_installs_silently(self):
        for answer in (None, "n", "", "maybe"):
            e = Env(self)
            r = e.run("try.sh", answer=answer)
            self.assertNotEqual(r.returncode, 0, answer)
            self.assertEqual(e.logged("brew"), [], answer)
            self.assertEqual(e.logged("open"), [], answer)
            self.assertEqual(e.logged("curl"), [], answer)  # declined before any download

    def test_missing_utm_with_an_explicit_yes_installs_then_opens(self):
        e = Env(self)
        r = e.run("try.sh", answer="y")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([c.split(" ", 1)[1] for c in e.logged("brew")], ["install --cask utm"])
        self.assertEqual(len(e.logged("open")), 1)

    def test_yes_variable_is_the_only_non_interactive_consent(self):
        e = Env(self)
        r = e.run("try.sh", ONEMIND_TRY_YES=1)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(e.logged("brew")), 1)

    def test_missing_utm_and_no_homebrew_points_to_the_utm_site(self):
        e = Env(self, tools=("open",))
        r = e.run("try.sh")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("mac.getutm.app", r.stderr)

    def test_a_wrong_checksum_deletes_the_file_and_opens_nothing(self):
        e = Env(self, good=False); e.install_utm()
        r = e.run("try.sh")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("checksum mismatch", r.stderr)
        self.assertFalse((e.tmp / "dest" / e.name).exists())
        self.assertEqual(e.logged("open"), [])

    def test_a_sums_file_without_a_utm_bundle_stops(self):
        e = Env(self); e.install_utm()
        (e.server / "SHA256SUMS-trial").write_text("0" * 64 + "  something-else.ova\n")
        r = e.run("try.sh")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(e.logged("open"), [])

    def test_a_failed_download_stops(self):
        e = Env(self); e.install_utm()
        (e.server / e.name).unlink()
        r = e.run("try.sh")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(e.logged("open"), [])

    def test_intel_mac_and_other_systems_are_refused_with_a_pointer(self):
        r = Env(self, arch="x86_64").run("try.sh")
        self.assertNotEqual(r.returncode, 0); self.assertIn("not Apple silicon", r.stderr)
        r = Env(self, os_name="Linux").run("try.sh")
        self.assertNotEqual(r.returncode, 0); self.assertIn("try-linux.sh", r.stderr)

    def test_a_non_https_base_url_is_refused(self):
        e = Env(self); e.install_utm()
        r = e.run("try.sh", ONEMIND_TRY_BASE_URL="http://example.invalid/dl")
        self.assertNotEqual(r.returncode, 0); self.assertIn("https://", r.stderr)
        self.assertEqual(e.logged("curl"), [])

    def test_default_url_is_the_github_releases_pattern(self):
        text = (TRY / "try.sh").read_text()
        self.assertIn("https://github.com/onemindos/ONEMINDOS/releases/latest/download", text)


class LinuxTry(unittest.TestCase):
    def kvm(self, e):
        k = e.tmp / "kvm"; k.write_text(""); return k

    def test_kvm_missing_stops_before_downloading(self):
        e = Env(self, os_name="Linux", arch="x86_64", tools=("virt-install",), kind="linux")
        r = e.run("try-linux.sh", ONEMIND_TRY_KVM=e.tmp / "no-kvm")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("KVM is not usable", r.stderr)
        self.assertEqual(e.logged("curl"), [])

    def test_virt_install_gets_4gb_2cores_uefi_and_the_verified_disk(self):
        e = Env(self, os_name="Linux", arch="x86_64", tools=("virt-install",), kind="linux")
        r = e.run("try-linux.sh", ONEMIND_TRY_KVM=self.kvm(e))
        self.assertEqual(r.returncode, 0, r.stderr)
        call = e.logged("virt-install")
        self.assertEqual(len(call), 1)
        for want in ("--memory 4096", "--vcpus 2", "--boot uefi", "--import", f"path={e.tmp}/dest/{e.name},format=qcow2"):
            self.assertIn(want, call[0])

    def test_dry_run_starts_nothing(self):
        e = Env(self, os_name="Linux", arch="x86_64", tools=("virt-install",), kind="linux")
        r = e.run("try-linux.sh", ONEMIND_TRY_KVM=self.kvm(e), ONEMIND_TRY_DRY_RUN=1)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(e.logged("virt-install"), [])
        self.assertIn("[dry run] not starting the VM", r.stdout)

    def test_plain_qemu_path_forwards_8080_and_uses_kvm(self):
        e = Env(self, os_name="Linux", arch="x86_64", tools=("qemu-system-x86_64",), kind="linux")
        fw = e.tmp / "OVMF.fd"; fw.write_text("")
        r = e.run("try-linux.sh", ONEMIND_TRY_KVM=self.kvm(e), ONEMIND_TRY_OVMF=fw)
        self.assertEqual(r.returncode, 0, r.stderr)
        call = e.logged("qemu-system-x86_64")[0]
        for want in ("-accel kvm", "-m 4096", "-smp 2", "hostfwd=tcp:127.0.0.1:8080-:8080", f"-bios {fw}"):
            self.assertIn(want, call)

    def test_neither_virt_install_nor_qemu_says_which_package(self):
        e = Env(self, os_name="Linux", arch="x86_64", tools=(), kind="linux")
        r = e.run("try-linux.sh", ONEMIND_TRY_KVM=self.kvm(e))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("apt install", r.stderr)

    def test_wrong_checksum_deletes_and_starts_nothing(self):
        e = Env(self, os_name="Linux", arch="x86_64", tools=("virt-install",), kind="linux", good=False)
        r = e.run("try-linux.sh", ONEMIND_TRY_KVM=self.kvm(e))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("checksum mismatch", r.stderr)
        self.assertEqual(e.logged("virt-install"), [])
        self.assertFalse((e.tmp / "dest" / e.name).exists())

    def test_a_mac_is_pointed_to_try_sh(self):
        r = Env(self, os_name="Darwin", arch="arm64", kind="linux").run("try-linux.sh")
        self.assertNotEqual(r.returncode, 0); self.assertIn("try.sh", r.stderr)


class Hygiene(unittest.TestCase):
    FILES = ("try.sh", "try-linux.sh", "try-windows.ps1")

    def test_files_exist_with_spdx_and_the_shell_ones_are_executable(self):
        for f in self.FILES:
            self.assertIn("SPDX-License-Identifier: Apache-2.0", "\n".join((TRY / f).read_text().splitlines()[:3]), f)
        for f in self.FILES[:2]:
            self.assertTrue(os.access(TRY / f, os.X_OK), f)

    def test_no_telemetry_no_sudo_no_eval_no_piping_downloads_into_a_shell(self):
        import re
        for f in self.FILES:
            code = "\n".join(l for l in (TRY / f).read_text().splitlines() if not l.lstrip().startswith("#"))
            # hints that tell the person to run sudo themselves sit inside quoted messages; a command never starts with it
            self.assertIsNone(re.search(r"(^|[;&|(]\s*)(sudo|doas)\b", code, re.M), f"{f}: runs sudo")
            for bad in ("eval ", "Invoke-Expression", "iex ", "| sh", "| bash", "uuidgen", "ifconfig", "ip addr"):
                self.assertNotIn(bad, code, f"{f}: {bad}")
            urls = set(re.findall(r"https?://[A-Za-z0-9.-]+", code))
            self.assertLessEqual(urls, {"https://github.com", "https://mac.getutm.app", "https://www.virtualbox.org", "http://onemind.local",
                                        "http://127.0.0.1", "https://example.invalid"}, f"{f}: unexpected host {urls}")

    def test_every_script_checks_a_sha256_and_has_a_dry_run_and_an_https_rule(self):
        for f in self.FILES:
            t = (TRY / f).read_text()
            self.assertTrue("SHA256SUMS-trial" in t and ("sha256" in t.lower()), f)
            self.assertIn("DRY", t.upper(), f)
            self.assertIn("https://", t, f)

    def test_consent_before_installing_a_hypervisor(self):
        self.assertIn("[y/N]", (TRY / "try.sh").read_text())
        ps = (TRY / "try-windows.ps1").read_text()
        self.assertIn("[y/N]", ps)
        self.assertLess(ps.index("Ask 'Install VirtualBox"), ps.index("winget install --id Oracle.VirtualBox -e\n"))

    @unittest.skipUnless(shutil.which("shellcheck"), "shellcheck not installed (CI has it)")
    def test_shellcheck_is_clean(self):
        r = subprocess.run(["shellcheck", "-S", "warning", str(TRY / "try.sh"), str(TRY / "try-linux.sh")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)

    @unittest.skipUnless(shutil.which("pwsh"), "pwsh not installed: try-windows.ps1 is checked statically only")
    def test_powershell_script_parses(self):
        # pwsh joins every argument after -Command into the command text, so $args stays empty: the path goes
        # in through the environment. Each parse error prints as "line: message".
        cmd = ("$e=$null;[void][System.Management.Automation.Language.Parser]::ParseFile($env:ONEMIND_PS_FILE,[ref]$null,[ref]$e);"
               "if($e){$e | ForEach-Object { [string]$_.Extent.StartLineNumber + ': ' + $_.Message };exit 1}")
        env = {**os.environ, "ONEMIND_PS_FILE": str(TRY / "try-windows.ps1")}
        r = subprocess.run(["pwsh", "-NoProfile", "-Command", cmd], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_the_windows_script_picks_virtualbox_ova_or_hyperv_vhdx(self):
        ps = (TRY / "try-windows.ps1").read_text()
        for want in ("\\.ova$", "\\.vhdx$", "import", "--firmware", "New-VM", "-Generation 2", "-Count 2", "4GB", "Get-FileHash"):
            self.assertIn(want, ps)


if __name__ == "__main__":
    unittest.main()
