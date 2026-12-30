# SPDX-License-Identifier: Apache-2.0
import hashlib
from io import BytesIO
from pathlib import Path
import tempfile
import unittest

from noble_inputs import apt_config, path_in_pool, required_paths, resolve, verify_bytes


class NobleInputs(unittest.TestCase):
    def test_config_uses_native_official_tls_indexes_and_distro_trust(self):
        for arch, host in (("amd64", "archive.ubuntu.com"), ("arm64", "ports.ubuntu.com")):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                config = apt_config(root, arch).read_text()
                sources = (root / "sources.list").read_text()
                self.assertEqual(len(sources.splitlines()), 3)
                self.assertEqual(sources.count(f"arch={arch} signed-by=/etc/apt/trusted.gpg.d/ubuntu-keyring-2018-archive.gpg,F6ECB3762474EDA9D21B7022871920D1991BC93C!"), 3)
                self.assertIn(f"https://{host}/", sources)
                self.assertIn('APT::Update::Error-Mode "any"', config)
                self.assertIn('Acquire::AllowInsecureRepositories "false"', config)
                self.assertIn('Acquire::https::AllowRedirect "false"', config)

    def test_plan_joins_package_size_and_sha256_to_signed_index(self):
        data = b"inert fake package"
        digest = hashlib.sha256(data).hexdigest()
        part = "pool/main/q/qemu/qemu-utils_1_amd64.deb"
        uri = "https://archive.ubuntu.com/ubuntu/" + part
        request = f"'{uri}' qemu-utils_1_amd64.deb {len(data)} MD5Sum:ignored"
        signed = (f"Package: qemu-utils\nVersion: 1\nArchitecture: amd64\n"
                  f"Filename: {part}\nSize: {len(data)}\nSHA256: {digest}\n")
        (receipt,) = resolve(request, "amd64", ("qemu-utils",), lambda _: signed)
        self.assertEqual(receipt.sha256, digest)
        for bad in (signed.replace("amd64", "arm64", 1), signed.replace("SHA256:", "MD5Sum:"), "", signed.replace("Version: 1", "Version: 2") + "\n" + signed):
            with self.assertRaises(ValueError):
                resolve(request, "amd64", ("qemu-utils",), lambda _: bad)
        with self.assertRaises(ValueError):
            resolve(request, "amd64", ("qemu-system-x86",), lambda _: signed)
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory) / "good"
            verify_bytes(BytesIO(data), dest, receipt)
            self.assertEqual(dest.read_bytes(), data)
            for i, bad in enumerate((data[:-1], data + b"!", b"!" * len(data))):
                with self.assertRaises(ValueError):
                    verify_bytes(BytesIO(bad), dest.with_name(f"bad-{i}"), receipt)

    def test_origin_architecture_and_pool_restrictions(self):
        path = "pool/main/q/qemu/example.deb"
        for prefix in ("http://archive.ubuntu.com/ubuntu/", "https://archive.ubuntu.com.example/ubuntu/",
                       "https://ports.ubuntu.com/ubuntu-ports/", "https://archive.ubuntu.com/ubuntu/%2e%2e/"):
            with self.assertRaises(ValueError):
                path_in_pool(prefix + path, "amd64")
        self.assertEqual(path_in_pool("https://ports.ubuntu.com/ubuntu-ports/" + path, "arm64"), path)
        self.assertEqual(required_paths("amd64")["ovmf"], {"usr/share/OVMF/OVMF_CODE_4M.fd", "usr/share/OVMF/OVMF_VARS_4M.fd"})
        self.assertEqual(required_paths("arm64")["qemu-efi-aarch64"], {"usr/share/AAVMF/AAVMF_CODE.fd", "usr/share/AAVMF/AAVMF_VARS.fd"})
