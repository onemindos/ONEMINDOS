# SPDX-License-Identifier: Apache-2.0
"""The gateway runs on Debian 13's own python3 ("Debian native first", founder 2026-12-06; DEBIAN-NATIVE-AUDIT row 83).

Until this change the image downloaded a second interpreter (python-build-standalone CPython 3.12.16, through uv) for
the gateway, next to the python3 3.13 that Radicale and Gunicorn already pulled in. This pins the switch: the Debian
leg builds the venv on /usr/bin/python3 and downloads no interpreter for the target, core/ resolves for exactly the
minor version Debian 13 ships, every locked package with compiled code has a CPython 3.13 (or abi3) manylinux wheel
for both image architectures, and CI, the dev loop and the install bundle test and build on that same minor version.
The live proof is the image build itself (the rootfs stage refuses a venv that is not on /usr/bin/python3.13) and the
QEMU battery that boots it.
"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEBIAN_MINOR = "3.13"  # python3 in Debian 13 (trixie): python3-defaults 3.13.5-1, interpreter python3.13 3.13.5-2+deb13uN


def rd(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return f.read()


def stage(containerfile, name):
    m = re.search(rf"(?ms)^FROM [^\n]* AS {re.escape(name)}\n(.*?)(?=^FROM |\Z)", containerfile)
    assert m, f"stage {name} not found"
    return m.group(1)


def lock_packages(text):
    """[[package]] blocks of core/uv.lock as (name, version, wheel file names, block text); no tomllib needed."""
    out = []
    for block in text.split("\n[[package]]\n")[1:]:
        name = re.search(r'(?m)^name = "([^"]+)"', block).group(1)
        version = re.search(r'(?m)^version = "([^"]+)"', block)
        wheels = re.findall(r'url = "[^"]*/([^"/]+\.whl)"', block)
        out.append((name, version.group(1) if version else "", wheels, block))
    return out


CF = rd("os/rootfs/Containerfile")


class ImageUsesDebianPython(unittest.TestCase):
    def test_debian_leg_downloads_no_interpreter(self):
        pyprep = stage(CF, "onemind-pyprep")
        # The only `uv python install` left is inside the Ubuntu-hedge branch.
        installs = [m.start() for m in re.finditer(r"uv python install", pyprep)]
        self.assertEqual(len(installs), 1, pyprep)
        branch = pyprep.index('if [ "$LEG" = ubuntu ]; then')
        self.assertLess(branch, installs[0])
        self.assertLess(installs[0], pyprep.index("fi;", branch))
        self.assertNotIn("cpython-3.12", CF)

    def test_gateway_venv_is_built_on_debian_python3(self):
        gw = stage(CF, "onemind-gateway")
        self.assertIn("apt-get install -y python3 python3-venv", gw)
        self.assertIn("py=/usr/bin/python3", gw)
        self.assertIn('"$py" -m venv /usr/lib/onemind/gateway/venv', gw)
        self.assertIn(f"sys.version_info[:2] == ({DEBIAN_MINOR.replace('.', ', ')})", gw)
        # The reproducible .pyc step and the hash-checked, wheel-only install stay.
        self.assertIn("--invalidation-mode checked-hash", gw)
        self.assertIn("--require-hashes --no-deps --only-binary :all:", gw)

    def test_rootfs_refuses_a_venv_not_on_debian_python(self):
        rootfs = stage(CF, "rootfs")
        self.assertIn("readlink -f /usr/lib/onemind/gateway/venv/bin/python3", rootfs)
        self.assertIn(f"/usr/bin/python{DEBIAN_MINOR}) ;;", rootfs)
        self.assertIn("test ! -e /usr/lib/onemind/gateway/python", rootfs)

    def test_python3_is_named_in_the_debian_package_list(self):
        pkgs = re.sub(r"#.*", "", rd("os/rootfs/packages/debian-common.txt")).split()
        self.assertIn("python3", pkgs)  # recommends are off: name it, do not rely on radicale pulling it in

    def test_unit_wrappers_and_apparmor_keep_the_venv_path(self):
        unit = rd("os/rootfs/layers/onemind/usr/lib/systemd/system/onemind-gateway.service")
        self.assertIn("ExecStart=/usr/lib/onemind/gateway/venv/bin/python3 -m onemind_core", unit)
        profile = rd("os/rootfs/layers/onemind/etc/apparmor.d/onemind-gateway")
        # The venv's python3 is a symlink; AppArmor mediates the resolved /usr/bin/python3.13.
        self.assertIn("/usr/lib/onemind/gateway/venv/bin/python3* ix,", profile)
        self.assertIn("/usr/bin/python3* ix,", profile)


class LockMatchesDebianPython(unittest.TestCase):
    LOCK = rd("core/uv.lock")

    def test_requires_python_is_debians_minor(self):
        self.assertIn(f'requires-python = ">={DEBIAN_MINOR},<3.14"', rd("core/pyproject.toml"))
        self.assertRegex(self.LOCK, rf'(?m)^requires-python = "=={re.escape(DEBIAN_MINOR)}\.\*"$')

    def test_every_compiled_package_has_a_linux_wheel_for_both_arches(self):
        tag = "cp" + DEBIAN_MINOR.replace(".", "")
        windows_only = set()
        for name in re.findall(r'\{ name = "([^"]+)", marker = "sys_platform == \'win32\'" \}', self.LOCK):
            windows_only.add(name)
        checked = 0
        for name, version, wheels, _ in lock_packages(self.LOCK):
            compiled = [w for w in wheels if not w.endswith("-none-any.whl")]
            if not compiled or name in windows_only:
                continue
            checked += 1
            for arch in ("x86_64", "aarch64"):
                ok = [w for w in compiled
                      if re.search(rf"-(?:{tag}-{tag}|cp3\d+-abi3)-", w) and "manylinux" in w and w.endswith(f"_{arch}.whl")]
                self.assertTrue(ok, f"{name} {version}: no {tag}/abi3 manylinux wheel for {arch}")
        self.assertGreaterEqual(checked, 10)  # cryptography, pydantic-core, uvloop, ... (guards against a bad parse)

    def test_the_windows_only_exception_is_really_windows_only(self):
        for name in ("pywin32",):
            refs = re.findall(rf'\{{ name = "{name}"[^}}]*\}}', self.LOCK)
            self.assertTrue(refs)
            for r in refs:
                self.assertIn("sys_platform == 'win32'", r)


class ToolsUseTheSameMinor(unittest.TestCase):
    def test_ci_dev_loop_and_bundle(self):
        self.assertRegex(rd("core/Makefile"), rf"(?m)^PY\s+\?= {re.escape(DEBIAN_MINOR)}$")
        self.assertIn(f"uv sync --project core --frozen --python {DEBIAN_MINOR}", rd(".github/workflows/ci.yml"))
        fuzz = rd(".github/workflows/api-fuzz.yml")
        self.assertNotIn("--python 3.12", fuzz)
        self.assertIn(f"--python {DEBIAN_MINOR}", fuzz)
        for f in ("deploy/install.sh", "deploy/bundle.sh"):
            text = rd(f)
            self.assertIn(f"--managed-python --python {DEBIAN_MINOR}", text, f)
            self.assertNotIn("--python 3.12", text, f)
        self.assertIn(f"python:{DEBIAN_MINOR}-slim@sha256:", rd("core/Dockerfile"))


if __name__ == "__main__":
    unittest.main()
