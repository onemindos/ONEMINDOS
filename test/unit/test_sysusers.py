# SPDX-License-Identifier: Apache-2.0
"""Debian native first (founder rule 2026-12-06, audit row 26): OneMind's system accounts come from sysusers.d files
applied by systemd-sysusers when the image is built, not from groupadd/useradd lines in the Containerfile.

The fixed ids 961-965 never change: files on /data carry them (the gateway's tree, the NATS leaf and Headscale state,
the kiosk's runtime directory /run/user/965), so a new image must hand out the same numbers. Each account is defined
exactly once. That the accounts really get these ids is checked by the build itself (the Containerfile stops on a
mismatch); these are the static parts. Stdlib only."""
import os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SYSUSERS = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "sysusers.d")
CONTAINERFILE = os.path.join(ROOT, "os", "rootfs", "Containerfile")

# name -> (type, id, home): the accounts the image made with groupadd/useradd before, with the same ids and homes.
FIXED = {
    "onemind": ("u", "961", "/data/onemind/gateway"),
    "onemind-nats": ("u", "962", "/nonexistent"),
    "onemind-headscale": ("u", "963", "/nonexistent"),
    "onemind-radio": ("g", "964", None),
    "onemind-kiosk": ("u", "965", None),   # its home is the kiosk/desktop layer's business (PR #1744 moves it)
}


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def entries():
    """Every sysusers.d line of the onemind layer as (file, fields), quotes kept together."""
    out = []
    for name in sorted(os.listdir(SYSUSERS)):
        for line in read(os.path.join(SYSUSERS, name)).splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                out.append((name, re.findall(r'"[^"]*"|\S+', line)))
    return out


class SysusersFiles(unittest.TestCase):
    def test_each_fixed_account_is_declared_once_with_its_id(self):
        for name, (kind, uid, home) in FIXED.items():
            found = [(f, e) for f, e in entries() if e[1] == name]
            self.assertEqual(len(found), 1, f"{name} must be declared exactly once: {found}")
            fields = found[0][1]
            self.assertEqual((fields[0], fields[2]), (kind, uid), name)
            if kind == "u":
                self.assertEqual(fields[5], "/usr/sbin/nologin", name)
                if home:
                    self.assertEqual(fields[4], home, name)

    def test_ids_are_unique_and_in_the_onemind_block(self):
        ids = [e[2] for _, e in entries() if e[0] in ("u", "g") and e[2] != "-"]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(sorted(ids), ["961", "962", "963", "964", "965"])


class ImageBuild(unittest.TestCase):
    def setUp(self):
        self.c = read(CONTAINERFILE)

    def test_no_groupadd_or_useradd_for_system_accounts(self):
        for name in FIXED:
            self.assertNotRegex(self.c, rf"(groupadd|useradd)[^;]*\b{re.escape(name)};", name)
        self.assertNotRegex(self.c, r"--(uid|gid) 96[1-5]\b")

    def test_the_build_applies_the_files_and_checks_every_id(self):
        # The root is read-only at boot (F15): systemd-sysusers.service cannot add an account then, so the accounts
        # must be in the image. One call for the fixed ids, before the Debian leg's allocated pim-dav account.
        call = "systemd-sysusers /usr/lib/sysusers.d/onemind.conf /usr/lib/sysusers.d/onemind-kiosk.conf;"
        self.assertIn(call, self.c)
        self.assertLess(self.c.index(call), self.c.index("systemd-sysusers /usr/lib/sysusers.d/onemind-pim-dav.conf;"))
        check = re.search(r"for a in ([^;]+); do \\\n(.*?)done;", self.c, re.S)
        self.assertIsNotNone(check, "the build checks the uid and gid of every fixed user")
        self.assertEqual(set(check.group(1).split()),
                         {f"{n}:{v[1]}" for n, v in FIXED.items() if v[0] == "u"})
        self.assertIn('test "$(getent group onemind-radio | cut -d: -f3)" = 964;', self.c)


if __name__ == "__main__":
    unittest.main()
