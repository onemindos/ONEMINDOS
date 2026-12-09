# SPDX-License-Identifier: Apache-2.0
"""IMG-BACKUP-01 (#163, #145): the OS image ships restic and the backup agent wiring, so a booted hub can
back up and restore. Static checks on the files that do it. Stdlib only. The first-boot behaviour is in
test_firstboot.py (Hub.test_backup_*)."""
import json, os, re, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib")
sys.path.insert(0, os.path.join(LIB, "onemind"))
import onemind_firstboot as fb  # noqa: E402


def rd(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read().replace("\r\n", "\n")


def go_pin(arch, group):
    m = re.search(r'\{"restic", "([0-9.]+)", "%s",\s*"[^"]+",\s*"([0-9a-f]{64})",\s*"([0-9a-f]{64})"' % arch,
                  rd("internal", "backup", "pins.go"))
    assert m, arch
    return {"version": m.group(1), "archive": m.group(2), "binary": m.group(3)}[group]


class Pins(unittest.TestCase):
    def test_upstream_restic_is_kept_over_debians_for_a_written_reason(self):
        # Debian native first (2026-12-06, audit row 82): trixie ships restic 0.18.0. The image keeps upstream 0.19.1
        # because the agent treats only exit code 3 as an incomplete backup, which 0.18 does not give for a missing
        # source path (restic #4467). If the agent ever stops relying on that, this reason must be revisited.
        lock = rd("os/versions.lock.yaml")
        block = lock[lock.index("  restic:"):lock.index("  map_assets:")]
        self.assertIn("not_debian:", block)
        self.assertIn("#4467", block)
        self.assertIn("exitIncomplete = 3", rd("internal", "backup", "restic.go"))
        self.assertIn("code == exitIncomplete", rd("internal", "backup", "restic.go"))

    def test_restic_pins_agree_with_the_agent(self):
        fetch, lock = rd("os/rootfs/fetch-onemind.sh"), rd("os/versions.lock.yaml")
        self.assertIn("RESTIC_VERSION=" + go_pin("amd64", "version"), fetch)
        self.assertIn("version: " + go_pin("amd64", "version"), lock[lock.index("  restic:"):])
        for arch in ("amd64", "arm64"):
            for group in ("archive", "binary"):
                h = go_pin(arch, group)
                self.assertIn(h, fetch, (arch, group))
                self.assertIn(h, lock, (arch, group))
            self.assertRegex(fetch, r"(?m)^restic-%s\)" % arch)

    def test_fetch_checks_the_binary_not_only_the_archive(self):
        fetch = rd("os/rootfs/fetch-onemind.sh")
        self.assertIn('bunzip2 -c "$T/a.dl" > "$T/restic"', fetch)
        self.assertIn('echo "$BIN_SHA  $T/restic" | sha256sum -c -', fetch)


class Image(unittest.TestCase):
    def test_containerfile_ships_restic_and_sqlite(self):
        cf = rd("os", "rootfs", "Containerfile")
        self.assertIn('fetch-onemind restic "$TARGETARCH" /opt/restic', cf)
        self.assertIn("COPY --from=onemind-fetch /opt/restic/restic /usr/lib/onemind/restic", cf)
        self.assertRegex(cf, r"apt-get install -y ca-certificates curl bzip2")
        for leg in ("debian", "ubuntu"):
            self.assertRegex(rd("os", "rootfs", "packages", leg + "-common.txt"), r"(?m)^sqlite3$")

    def test_dropin_grants_only_what_a_restore_needs(self):
        d = rd("os/rootfs/layers/onemind/usr/lib/systemd/system/onemindd.service.d/backup.conf")
        self.assertIn("CapabilityBoundingSet=CAP_DAC_READ_SEARCH CAP_DAC_OVERRIDE CAP_CHOWN CAP_FOWNER\n", d)
        self.assertIn("ExecStartPre=-/usr/bin/onemindd backup-init\n", d)
        self.assertNotIn("/usr/local/bin", d)
        self.assertNotIn("CacheDirectory", d)            # /var/cache is on the read-only root
        for path in ("/data/onemind", "/data/k3s/storage", "/run/onemind/backup",
                     "/data/k3s/server/db"):
            self.assertIn("-" + path, d)

    def test_tmpfiles_creates_every_writable_folder(self):
        d = rd("os/rootfs/layers/onemind/usr/lib/systemd/system/onemindd.service.d/backup.conf")
        t = rd("os/rootfs/layers/onemind/usr/lib/tmpfiles.d/onemind-backup.conf")
        for path in re.findall(r"-(/run/onemind/backup|/data/k3s/storage)\b", d):
            self.assertRegex(t, r"(?m)^d %s " % re.escape(path))
        self.assertRegex(t, r"(?m)^d /data/onemind/backup 0700 ")


class K3sPaths(unittest.TestCase):
    """The image runs k3s with --data-dir, so every backup path must live under it (not /var/lib/rancher/k3s)."""

    def data_dir(self):
        unit = rd("os/rootfs/layers/base/usr/lib/systemd/system/k3s.service")
        m = re.search(r"k3s server .*?--data-dir (\S+)", unit)
        self.assertTrue(m)
        return m.group(1).rstrip("/")

    def test_agent_conf_paths_follow_the_data_dir(self):
        dd, c = self.data_dir(), fb.backup_agent_conf(fb.Paths("/"), "0123456789ab")
        k3s = c["units"]["k3s"]
        self.assertIn(dd + "/storage", c["storage_roots"])
        self.assertEqual(k3s["state_db"], dd + "/server/db/state.db")
        for p in list(c["storage_roots"]) + k3s["paths"] + [k3s["state_db"]]:
            self.assertTrue(p.startswith(dd + "/"), p)
            self.assertNotIn("/var/lib/rancher", p)

    def test_sandbox_and_tmpfiles_follow_the_data_dir(self):
        dd = self.data_dir()
        d = rd("os/rootfs/layers/onemind/usr/lib/systemd/system/onemindd.service.d/backup.conf")
        t = rd("os/rootfs/layers/onemind/usr/lib/tmpfiles.d/onemind-backup.conf")
        for path in (dd + "/storage", dd + "/server/db"):
            self.assertIn("-" + path, d)
        self.assertRegex(t, r"(?m)^d %s/storage " % re.escape(dd))
        self.assertNotIn("/var/lib/rancher", d + t)


class AgentConf(unittest.TestCase):
    def test_generator_matches_the_fixture_the_agent_loads(self):
        # internal/backup/image_conf_test.go loads this file with the agent's own LoadConfig.
        got = fb.backup_agent_conf(fb.Paths("/"), "0123456789ab")
        want = json.loads(rd("internal", "backup", "testdata", "image-agent.json"))
        self.assertEqual(got, want)

    def test_same_keys_as_the_developer_install(self):
        sh = rd("deploy", "backup.sh")
        heredoc = sh[sh.index('<<EOF\n{') :]
        keys = set(re.findall(r'^  "(\w+)":', heredoc[: heredoc.index("\nEOF")], re.M))
        self.assertEqual(keys, set(fb.backup_agent_conf(fb.Paths("/"), "x").keys()))

    def test_k3s_version_follows_the_lock(self):
        m = re.search(r"(?m)^k3s:\n  version: (\S+)", rd("os", "versions.lock.yaml"))
        self.assertEqual(fb.K3S_BACKUP_VERSION, m.group(1).replace("+", "-"))

    def test_an_os_update_moves_the_k3s_tag_and_keeps_the_rest(self):
        # C-08 (final review 2): agent.json was written at first boot with that image's k3s; after an update bumps
        # k3s, the next boot must retag the k3s unit, or snapshots carry the old version into ExactRecoveryPoint.
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            p = fb.Paths(t)
            os.makedirs(os.path.dirname(p.backup_conf))
            old = fb.backup_agent_conf(p, "0123456789ab")
            old["units"]["k3s"]["version"] = "v1.31.0-k3s1"                         # the first-boot image's k3s
            old["retention"]["daily"] = 9                                              # an owner's own change
            with open(p.backup_conf, "w") as f:
                json.dump(old, f)
            fb.upgrade_agent_conf(p)
            got = json.load(open(p.backup_conf))
            self.assertEqual(got["units"]["k3s"]["version"], fb.K3S_BACKUP_VERSION)
            self.assertEqual(got["retention"]["daily"], 9)
            self.assertEqual(got["units"]["k3s"]["paths"], old["units"]["k3s"]["paths"])
            before = os.stat(p.backup_conf).st_mtime_ns
            fb.upgrade_agent_conf(p)                                                   # idempotent: no rewrite
            self.assertEqual(os.stat(p.backup_conf).st_mtime_ns, before)

    def test_no_destination_and_loopback_only(self):
        c = fb.backup_agent_conf(fb.Paths("/"), "0123456789ab")
        self.assertEqual(c["targets"], [])
        self.assertTrue(c["listen"].startswith("127.0.0.1:"))



class StorageMount(unittest.TestCase):
    """#1148: the owner's files on a btrfs box are the @storage subvolume at /data/storage. The backup must carry that
    folder, from the one path firstboot knows, which must be where the mount unit, snapper and data_encrypt.py put it."""

    def test_one_storage_path_for_the_mount_snapper_and_the_backup(self):
        storage = fb.Paths("/").storage
        mount = rd("os/rootfs/layers/base/usr/lib/systemd/system/data-storage.mount")
        self.assertEqual(re.search(r"(?m)^Where=(\S+)$", mount).group(1), storage)
        self.assertRegex(mount, r"(?m)^Options=subvol=@storage\b")
        self.assertEqual(re.search(r'(?m)^SUBVOLUME="([^"]+)"$', rd("os/rootfs/layers/base/etc/snapper/configs/storage")).group(1),
                         storage)
        de = rd("os/rootfs/layers/base/usr/lib/onemind/data_encrypt.py")
        self.assertIn('SUBVOLS = ("@", "@storage")', de)
        self.assertIn("@storage the owner's files, mounted at " + storage, de)

    def test_the_system_unit_carries_the_storage_mount_without_its_snapshots(self):
        p = fb.Paths("/")
        self.assertIn(p.storage, fb.backup_system_paths(p, has_storage=True))
        self.assertEqual(fb.backup_system_excludes(p, has_storage=True), [p.storage + "/.snapshots"])
        # an ext4 box installed before #152 has no /data/storage; a missing source fails the whole unit
        self.assertNotIn(p.storage, fb.backup_system_paths(p, has_storage=False))
        self.assertEqual(fb.backup_system_excludes(p, has_storage=False), [])

    def test_a_hub_gets_the_storage_mount_in_its_agent_conf_new_or_upgraded(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            p = fb.Paths(t)
            os.makedirs(p.storage)
            system = fb.backup_agent_conf(p, "0123456789ab")["units"]["system"]
            self.assertIn(p.storage, system["paths"])
            self.assertEqual(system["excludes"], [os.path.join(p.storage, ".snapshots")])
            os.makedirs(os.path.dirname(p.backup_conf))
            old = fb.backup_agent_conf(p, "0123456789ab")
            old["units"]["system"]["paths"] = old["units"]["system"]["paths"][:-1]      # written before #1148
            del old["units"]["system"]["excludes"]
            with open(p.backup_conf, "w") as f:
                json.dump(old, f)
            fb.upgrade_agent_conf(p)
            fb.upgrade_agent_conf(p)                                                  # idempotent
            got = json.load(open(p.backup_conf))["units"]["system"]
            self.assertEqual(got["paths"].count(p.storage), 1)
            self.assertEqual(got["excludes"], [os.path.join(p.storage, ".snapshots")])

    def test_a_restore_may_write_the_storage_mount_and_nothing_creates_it_on_ext4(self):
        storage = fb.Paths("/").storage
        d = rd("os/rootfs/layers/onemind/usr/lib/systemd/system/onemindd.service.d/backup.conf")
        self.assertRegex(d, r"(?m)^ReadWritePaths=.*-%s(\s|$)" % re.escape(storage))
        self.assertNotRegex(rd("os/rootfs/layers/onemind/usr/lib/tmpfiles.d/onemind-backup.conf"),
                            r"(?m)\s%s(\s|$)" % re.escape(storage))


UNIT = "os/rootfs/layers/onemind/usr/lib/systemd/system/onemind-box-recovery.service"


def go_profile(name):
    """One profile's literal fields from internal/backup/recoveryprofile.go."""
    src = rd("internal", "backup", "recoveryprofile.go")
    body = src[src.index("Recovery%s: {" % name.capitalize()):]
    body = body[: body.index("\n\t},")]
    out = dict(re.findall(r'(?m)^\t\t(\w+):\s+"([^"]*)",', body))
    for key in ("Custodians", "Stop", "Start"):
        out[key] = re.findall(r'"([^"]+)"', re.search(r"(?m)^\t\t%s:\s+\[\]string\{([^}]*)\}" % key, body).group(1))
    return out


def put(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class BoxRecovery(unittest.TestCase):
    """Lane S, S-X (final review 2, C-03): the image writes the recovery index and ships the recovery tool, and the
    image recovery profile in Go names the paths this image really uses. Activation stays off (steps 4-6)."""

    def test_the_image_builds_and_ships_the_tool(self):
        cf = rd("os", "rootfs", "Containerfile")
        self.assertRegex(cf, r"RUN for b in [^;]*\bonemind-box-recovery\b[^;]*; do")
        self.assertRegex(cf, r"COPY --from=onemind-go [^\n]*/out/onemind-box-recovery [^\n]*/usr/bin/")

    def test_the_unit_only_writes_staging_and_its_request_folder(self):
        u = rd(UNIT)
        main = rd("cmd", "onemind-box-recovery", "main.go")
        root = re.search(r'imageStagingRoot = "([^"]+)"', main).group(1)
        req = re.search(r'requestDir\s+= "([^"]+)"', main).group(1)
        self.assertEqual(re.findall(r"(?m)^ReadWritePaths=(.*)$", u), [f"{root} {req}"])
        self.assertEqual(root, fb.Paths("/").backup)
        self.assertIn("ProtectSystem=strict\n", u)
        self.assertIn("PrivateNetwork=yes\n", u)
        self.assertIn("Type=oneshot\n", u)
        self.assertNotIn("[Install]", u)                   # never starts by itself
        self.assertIn(f"ConditionPathExists={req}/request.env\n", u)
        self.assertIn(f"StandardInput=file:{req}/key\n", u)
        self.assertIn(f"EnvironmentFile={req}/request.env\n", u)
        self.assertIn(f"Environment=ONEMIND_BACKUP_CONF={fb.Paths('/').backup_conf}\n", u)
        self.assertIn("Environment=ONEMIND_BOX_RECOVERY_UNIT=1\n", u)
        exec_start = re.search(r"(?m)^ExecStart=(.*)$", u).group(1)
        self.assertNotIn("${", exec_start)                 # $NAME keeps each checked value one argument
        self.assertNotIn("--confirm", exec_start)          # the unit never activates
        for name in re.findall(r"ONEMIND_RECOVERY_\w+", main):
            self.assertIn("$" + name, exec_start)

    def test_the_go_image_profile_names_this_images_paths(self):
        p, g = fb.Paths("/"), go_profile("image")
        self.assertEqual(g["Etc"], p.etc)
        self.assertEqual(g["AgentConf"], p.backup_conf)
        self.assertEqual(g["AgentState"], p.backup)
        self.assertEqual(g["GatewayDB"], p.gateway + "/onemind.db")
        self.assertEqual(g["AuditLog"], p.gateway + "/audit.jsonl")
        self.assertEqual(g["Custodians"], [p.gateway_custodian, p.custodian])
        self.assertEqual(g["K3sData"], K3sPaths.data_dir(self))
        conf = fb.backup_agent_conf(p, "0123456789ab")
        self.assertEqual(conf["units"]["system"]["sqlite"][0]["path"], g["GatewayDB"])
        self.assertEqual(conf["units"]["system"]["audit_log"], g["AuditLog"])
        self.assertEqual(conf["units"]["k3s"]["state_db"], g["K3sData"] + "/server/db/state.db")
        self.assertEqual(conf["device_key_file"], g["AgentState"] + "/secrets/device.key")
        # The gateway's units on the image: no token timer, and every name is a unit this image ships.
        for unit in g["Stop"] + g["Start"]:
            self.assertNotIn("token.timer", unit)
        self.assertEqual(sorted(g["Stop"]), sorted(g["Start"]))

    def test_the_go_image_profile_names_this_images_box_name_files(self):
        # A whole-box restore adopts the backed-up name (#1719): it writes the files the image really reads.
        g = go_profile("image")
        name_unit = rd("os", "rootfs", "layers", "onemind", "usr", "lib", "systemd", "system", g["HostnameUnit"])
        self.assertIn("ConditionPathExists=%s\n" % g["HostnameFile"], name_unit)
        k3s_pin = rd("os", "rootfs", "layers", "base", "usr", "lib", "systemd", "system", "k3s.service.d",
                     "30-onemind-node-name.conf")
        self.assertIn("EnvironmentFile=-%s\n" % g["K3sEnv"], k3s_pin)
        rename = rd("internal", "host", "rename.go")
        self.assertIn('DefaultHostnameFile = "%s"' % g["HostnameFile"], rename)
        self.assertIn('DefaultK3sEnv = "%s"' % g["K3sEnv"], rename)

    def test_a_new_image_hub_writes_the_recovery_index_with_the_image_profile(self):
        c = fb.backup_agent_conf(fb.Paths("/"), "0123456789ab")
        self.assertIs(c["exact_recovery"], True)
        self.assertEqual(c["recovery_profile"], "image")

    def test_identity_files_and_node_password_join_once_they_exist(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            p = fb.Paths(t)
            c = fb.backup_agent_conf(p, "0123456789ab")
            self.assertIn(p.backup_conf, c["units"]["system"]["paths"])     # written in the same step
            for d in (p.backup_secrets, p.gateway_custodian, p.custodian):
                self.assertNotIn(d, c["units"]["system"]["paths"])          # restic fails on a missing source
            self.assertNotIn("/etc/rancher/node/password", c["units"]["k3s"]["paths"])
            for d in (p.backup_secrets, p.gateway_custodian, p.custodian, os.path.dirname(p.node_password)):
                os.makedirs(d)
            put(p.node_password, "x")
            c = fb.backup_agent_conf(p, "0123456789ab")
            paths = c["units"]["system"]["paths"]
            self.assertEqual(paths[3:7], [p.backup_conf, p.backup_secrets, p.gateway_custodian, p.custodian])
            self.assertEqual(c["units"]["k3s"]["paths"][-1], "/etc/rancher/node/password")

    def test_an_existing_box_gets_the_recovery_index_and_keeps_the_rest(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            p = fb.Paths(t)
            os.makedirs(os.path.dirname(p.node_password))
            put(p.node_password, "x")
            os.makedirs(p.backup)
            old = fb.backup_agent_conf(p, "0123456789ab")
            old["exact_recovery"] = False                                  # written before S-X
            del old["recovery_profile"]
            old["units"]["k3s"]["paths"] = old["units"]["k3s"]["paths"][:3]
            old["retention"]["daily"] = 9                                  # an owner's own change
            with open(p.backup_conf, "w") as f:
                json.dump(old, f)
            fb.upgrade_agent_conf(p)
            fb.upgrade_agent_conf(p)                                       # idempotent
            got = json.loads(rd(p.backup_conf))
            self.assertIs(got["exact_recovery"], True)
            self.assertEqual(got["recovery_profile"], "image")
            self.assertEqual(got["units"]["k3s"]["paths"].count("/etc/rancher/node/password"), 1)
            self.assertEqual(got["retention"]["daily"], 9)
            self.assertEqual(got["units"]["k3s"]["state_db"], old["units"]["k3s"]["state_db"])

    def test_an_agent_conf_from_elsewhere_is_not_given_the_image_profile(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            p = fb.Paths(t)
            os.makedirs(p.backup)
            other = fb.backup_agent_conf(p, "0123456789ab")
            other.update(state_dir="/var/lib/onemind-backup", exact_recovery=False)
            del other["recovery_profile"]
            with open(p.backup_conf, "w") as f:
                json.dump(other, f)
            fb.upgrade_agent_conf(p)
            got = json.loads(rd(p.backup_conf))
            self.assertIs(got["exact_recovery"], False)
            self.assertNotIn("recovery_profile", got)


if __name__ == "__main__":
    unittest.main()
