# SPDX-License-Identifier: Apache-2.0
"""Debian native audit item 6 (2026-12-06): the data partition grows with systemd-repart, and nothing else on the disk
can change. Proves (1) the repart.d definition can only ever match the data partition, on every board layout; (2) the
guard refuses every unexpected table or plan before repart writes anything; (3) the wiring runs it before the data
partition is opened or mounted. The QEMU proof is F46 (test/qemu/CRITERIA-FIRSTBOOT.md section 43)."""
import configparser, copy, importlib.util, json, os, subprocess, sys, tempfile, unittest
from unittest import mock

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = os.path.join(ROOT, "os", "rootfs", "layers", "base", "usr", "lib")
spec = importlib.util.spec_from_file_location("data_repart", os.path.join(BASE, "onemind", "data_repart.py"))
dr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dr)
sys.path.insert(0, os.path.join(ROOT, "os", "assemble"))
import assemble  # noqa: E402

GENERIC = "0FC63DAF-8483-4772-8E79-3D69D8477DE4"
ESP = "C12A7328-F81F-11D2-BA4B-00A0C93EC93B"
ONEMIND = dr.DATA_TYPE.upper()          # sfdisk prints type GUIDs in upper case
GIB = 2 * 1024 * 1024                   # sectors per GiB
DEFINITION = os.path.join(BASE, "onemind", "repart.d", "50-onemind-data.conf")


def table(data_type=ONEMIND, disk_gib=32, extra=None, label="gpt"):
    """The x86_64-efi layout as `sfdisk --json` prints it, data last."""
    parts, start = [], 2048
    rows = [("onemind-esp", 1024, ESP), ("onemind-boot-a", 512, ESP), ("onemind-boot-b", 512, ESP),
            ("onemind-system-a", 10240, GENERIC), ("onemind-system-b", 10240, GENERIC), ("onemind-recovery", 1024, GENERIC)]
    for n, (name, mib, ty) in enumerate(rows, 1):
        parts.append({"node": f"/dev/vda{n}", "start": start, "size": mib * 2048, "type": ty,
                      "uuid": f"0000000{n}-0000-4000-8000-000000000000", "name": name})
        start += mib * 2048
    parts.append({"node": "/dev/vda7", "start": start, "size": disk_gib * GIB - 34 - start - 2048, "type": data_type,
                  "uuid": "0000000A-0000-4000-8000-000000000000", "name": "onemind-data"})
    parts += extra or []
    return {"partitiontable": {"label": label, "id": "11111111-2222-4333-8444-555555555555", "device": "/dev/vda",
                               "unit": "sectors", "firstlba": 34, "lastlba": disk_gib * GIB - 34, "sectorsize": 512,
                               "partitions": parts}}


# What systemd 257's JSON puts in "file": the definition's FULL path (the column is TABLE_PATH_BASENAME, which only the
# text table shortens; format-table.c table_data_to_json() returns the whole string). A fixture with the bare name hid
# the bug that refused every real plan (CRITERIA-CLOUD.md C4 on cloud-proxmox, 2026-12-06).
REPART_FILE = "/usr/lib/onemind/repart.d/50-onemind-data.conf"


def plan_rows(t, activity="resize", grow=8 << 30):
    """What `systemd-repart --json=short` prints for table `t` and our definition: one row per partition."""
    rows = []
    for p in t["partitiontable"]["partitions"]:
        ours = str(p["type"]).lower() == dr.DATA_TYPE
        rows.append({"type": p["type"].lower() if ours else "linux-generic", "label": p["name"], "uuid": p["uuid"].lower(),
                     "partno": int(p["node"][-1]) - 1, "file": REPART_FILE if ours else None, "node": p["node"],
                     "offset": p["start"] * 512, "old_size": p["size"] * 512,
                     "raw_size": p["size"] * 512 + (grow if ours and activity == "resize" else 0),
                     "old_padding": 0, "raw_padding": 0, "activity": activity if ours else "unchanged"})
    return rows


class TheDefinition(unittest.TestCase):
    def conf(self):
        c = configparser.ConfigParser(strict=True, interpolation=None)
        c.optionxform = str
        with open(DEFINITION) as f:
            c.read_file(f)
        return c

    def test_it_is_the_only_definition_and_names_only_oneminds_data_type(self):
        d = os.path.dirname(DEFINITION)
        self.assertEqual(sorted(os.listdir(d)), [dr.DEFINITION])
        c = self.conf()
        self.assertEqual(c.sections(), ["Partition"])
        self.assertEqual(c["Partition"]["Type"], assemble.DATA_TYPE_GUID)
        self.assertEqual(dr.DATA_TYPE, assemble.DATA_TYPE_GUID)
        self.assertEqual(assemble.GPT_TYPES["data"], assemble.DATA_TYPE_GUID)

    def test_it_never_formats_encrypts_copies_or_deletes(self):
        keys = set(self.conf()["Partition"])
        self.assertEqual(keys, {"Type", "Label", "FactoryReset"})       # a new key needs a reviewed test change
        self.assertEqual(self.conf()["Partition"]["FactoryReset"], "no")
        self.assertEqual(self.conf()["Partition"]["Label"], dr.LABEL)

    def test_no_other_partition_on_any_board_can_match_it(self):
        """repart matches by type GUID only: on every board layout, the data partition is the only one that could
        carry OneMind's type, and a board whose data partition has the generic type matches nothing."""
        boards = os.path.join(ROOT, "os", "boards")
        seen = 0
        for b in sorted(os.listdir(boards)):
            f = os.path.join(boards, b, "layout.yaml")
            if not os.path.exists(f):
                continue
            lay = yaml.safe_load(open(f))
            if lay.get("table") != "gpt":
                continue
            typed = [p["label"] for p in lay["partitions"] if assemble.GPT_TYPES.get(p.get("type")) == assemble.DATA_TYPE_GUID]
            self.assertIn(typed, ([], ["onemind-data"]), b)
            if typed:
                seen += 1
                self.assertEqual(lay["partitions"][-1]["label"], "onemind-data", b)      # last: the only one that can grow
        self.assertGreaterEqual(seen, 3)          # x86_64-efi, x86_64-efi-nvidia, cloud-proxmox

    def test_debians_own_repart_service_never_reads_it(self):
        """systemd-repart.service reads /usr/lib/repart.d, /etc/repart.d, /run/repart.d (and /usr/local); this is not one."""
        self.assertFalse(os.path.exists(os.path.join(BASE, "repart.d")))
        self.assertFalse(os.path.exists(os.path.join(ROOT, "os", "rootfs", "layers", "base", "etc", "repart.d")))
        self.assertEqual(dr.DEFINITIONS, "/usr/lib/onemind/repart.d")
        self.assertIn("--definitions=/usr/lib/onemind/repart.d", dr.REPART_ARGS)


class CheckTable(unittest.TestCase):
    def test_the_d020_layout_is_accepted(self):
        part, why = dr.check_table(table())
        self.assertEqual(part["node"], "/dev/vda7", why)

    def test_generic_type_is_left_to_data_extend(self):
        part, why = dr.check_table(table(GENERIC))
        self.assertIsNone(part)
        self.assertIn("data_extend.py", why)

    def test_mbr_or_no_table_refuses(self):
        self.assertIsNone(dr.check_table(table(label="dos"))[0])
        self.assertIsNone(dr.check_table({})[0])

    def test_two_partitions_with_the_data_type_refuse(self):
        t = table(extra=[{"node": "/dev/vda8", "start": 40 * GIB, "size": GIB, "type": ONEMIND, "uuid": "x", "name": "other"}])
        part, why = dr.check_table(t)
        self.assertIsNone(part)
        self.assertIn("exactly one", why)

    def test_the_data_type_on_a_partition_with_another_name_refuses(self):
        t = table()
        t["partitiontable"]["partitions"][-1]["name"] = "something-else"
        self.assertIsNone(dr.check_table(t)[0])

    def test_a_second_partition_named_onemind_data_refuses(self):
        t = table()
        t["partitiontable"]["partitions"][3]["name"] = "onemind-data"
        part, why = dr.check_table(t)
        self.assertIsNone(part)
        self.assertIn("named onemind-data", why)

    def test_a_partition_behind_the_data_partition_refuses(self):
        t = table(extra=[{"node": "/dev/vda8", "start": 40 * GIB, "size": GIB, "type": GENERIC, "uuid": "x", "name": "x"}])
        part, why = dr.check_table(t)
        self.assertIsNone(part)
        self.assertIn("not the last", why)


class CheckPlan(unittest.TestCase):
    def setUp(self):
        self.t = table()
        self.part = self.t["partitiontable"]["partitions"][-1]

    def test_a_plan_that_grows_only_the_data_partition_passes(self):
        self.assertEqual(dr.check_plan(plan_rows(self.t), self.part), (True, "ok"))

    def test_nothing_to_do_passes_too(self):
        self.assertTrue(dr.check_plan(plan_rows(self.t, activity="unchanged"), self.part)[0])

    def test_a_plan_that_creates_a_partition_refuses(self):
        rows = plan_rows(self.t) + [{"type": dr.DATA_TYPE, "label": "onemind-data", "file": dr.DEFINITION, "node": "-",
                                     "offset": 0, "old_size": 0, "raw_size": 1 << 30, "activity": "create"}]
        ok, why = dr.check_plan(rows, self.part)
        self.assertFalse(ok)
        rows = plan_rows(self.t)
        rows[-1]["activity"] = "create"
        self.assertFalse(dr.check_plan(rows, self.part)[0])

    def test_a_change_to_any_other_partition_refuses(self):
        for i in range(6):
            rows = plan_rows(self.t)
            rows[i]["activity"] = "resize"
            ok, why = dr.check_plan(rows, self.part)
            self.assertFalse(ok, i)
            self.assertIn(rows[i]["node"], why)

    def test_our_definition_matched_to_another_partition_refuses(self):
        rows = plan_rows(self.t)
        rows[-1]["file"], rows[3]["file"] = None, REPART_FILE
        self.assertFalse(dr.check_plan(rows, self.part)[0])

    def test_a_second_definition_refuses(self):
        rows = plan_rows(self.t)
        rows[0]["file"] = "00-esp.conf"
        self.assertFalse(dr.check_plan(rows, self.part)[0])
        rows = plan_rows(self.t)
        rows[0]["file"] = "/usr/lib/repart.d/00-esp.conf"
        self.assertFalse(dr.check_plan(rows, self.part)[0])

    def test_repart_names_our_definition_by_its_full_path(self):
        """systemd 257 --json: "file" is the full path; this is the path the service passes with --definitions=."""
        self.assertEqual(dr.OURS[0], REPART_FILE)
        self.assertEqual(os.path.join(dr.DEFINITIONS, dr.DEFINITION), REPART_FILE)
        self.assertEqual(dr.check_plan(plan_rows(self.t), self.part), (True, "ok"))

    def test_the_bare_file_name_is_read_too(self):
        """The text table's spelling (and any repart that shortens the JSON too) still matches our one definition."""
        rows = plan_rows(self.t)
        rows[-1]["file"] = dr.DEFINITION
        self.assertEqual(dr.check_plan(rows, self.part), (True, "ok"))

    def test_a_same_named_definition_from_another_directory_refuses(self):
        rows = plan_rows(self.t)
        rows[-1]["file"] = "/etc/repart.d/50-onemind-data.conf"
        ok, why = dr.check_plan(rows, self.part)
        self.assertFalse(ok)
        self.assertIn("0 times", why)

    def test_a_moved_or_shrunk_or_mismeasured_data_partition_refuses(self):
        for key, value in (("offset", 4096), ("old_size", 1 << 30), ("raw_size", 1 << 20), ("type", "linux-generic"),
                           ("node", "/dev/vda4")):
            rows = plan_rows(self.t)
            rows[-1][key] = value
            self.assertFalse(dr.check_plan(rows, self.part)[0], key)

    def test_missing_fields_refuse(self):
        rows = plan_rows(self.t)
        del rows[-1]["old_size"]
        self.assertFalse(dr.check_plan(rows, self.part)[0])
        self.assertFalse(dr.check_plan({"not": "a list"}, self.part)[0])
        self.assertFalse(dr.check_plan([], self.part)[0])

    def test_space_named_fields_are_read_too(self):
        """Before systemd 257 the JSON names kept the column's space ("old size"); both spellings are read."""
        rows = plan_rows(self.t)
        rows[-1]["old size"], rows[-1]["raw size"] = rows[-1].pop("old_size"), rows[-1].pop("raw_size")
        self.assertTrue(dr.check_plan(rows, self.part)[0])


class Compare(unittest.TestCase):
    def test_only_the_data_partition_getting_bigger_is_clean(self):
        before, after = table(), table(disk_gib=48)
        after["partitiontable"]["partitions"][-1]["start"] = before["partitiontable"]["partitions"][-1]["start"]
        self.assertEqual(dr.compare(before, after), [])

    def test_every_other_change_is_reported(self):
        before = table()
        for mutate in (lambda t: t["partitiontable"]["partitions"][0].update(size=1),
                       lambda t: t["partitiontable"]["partitions"][4].update(uuid="changed"),
                       lambda t: t["partitiontable"]["partitions"][3].update(name="renamed"),
                       lambda t: t["partitiontable"]["partitions"][-1].update(start=4096),
                       lambda t: t["partitiontable"]["partitions"][-1].update(size=1),
                       lambda t: t["partitiontable"]["partitions"][-1].update(type=GENERIC),
                       lambda t: t["partitiontable"].update(id="other"),
                       lambda t: t["partitiontable"]["partitions"].append({"node": "/dev/vda8", "start": 1, "size": 1})):
            after = copy.deepcopy(before)
            mutate(after)
            self.assertNotEqual(dr.compare(before, after), [], after)


class RootDisk(unittest.TestCase):
    def sysfs(self, tmp, layout):
        for path in layout:
            os.makedirs(os.path.join(tmp, path), exist_ok=True)

    def test_a_partition_resolves_to_its_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.sysfs(tmp, ["devices/pci0/block/vda/vda4", "dev/block"])
            open(os.path.join(tmp, "devices/pci0/block/vda/vda4/partition"), "w").write("4\n")
            os.symlink(os.path.join(tmp, "devices/pci0/block/vda/vda4"), os.path.join(tmp, "dev/block/253:4"))
            self.assertEqual(dr.root_disk(tmp, os.makedev(253, 4)), "/dev/vda")

    def test_a_dm_verity_root_follows_its_one_partition(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.sysfs(tmp, ["devices/pci0/block/nvme0n1/nvme0n1p4", "devices/virtual/block/dm-0/slaves", "dev/block"])
            open(os.path.join(tmp, "devices/pci0/block/nvme0n1/nvme0n1p4/partition"), "w").write("4\n")
            os.symlink(os.path.join(tmp, "devices/pci0/block/nvme0n1/nvme0n1p4"),
                       os.path.join(tmp, "devices/virtual/block/dm-0/slaves/nvme0n1p4"))
            os.symlink(os.path.join(tmp, "devices/virtual/block/dm-0"), os.path.join(tmp, "dev/block/254:0"))
            self.assertEqual(dr.root_disk(tmp, os.makedev(254, 0)), "/dev/nvme0n1")

    def test_no_block_device_or_two_under_it_is_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.sysfs(tmp, ["devices/virtual/block/dm-1/slaves/a", "devices/virtual/block/dm-1/slaves/b", "dev/block"])
            os.symlink(os.path.join(tmp, "devices/virtual/block/dm-1"), os.path.join(tmp, "dev/block/254:1"))
            self.assertIsNone(dr.root_disk(tmp, os.makedev(254, 1)))
            self.assertIsNone(dr.root_disk(tmp, os.makedev(0, 33)))           # overlay or tmpfs root


class Mounted(unittest.TestCase):
    def info(self, tmp, line):
        p = os.path.join(tmp, "mountinfo")
        with open(p, "w") as f:
            f.write("22 1 8:4 / / ro,relatime shared:1 - ext4 /dev/sda4 ro\n" + line)
        return p

    def test_a_btrfs_mount_is_seen_by_its_source(self):
        """btrfs shows an anonymous device number (0:NN) in mountinfo; the source still names the partition."""
        with tempfile.TemporaryDirectory() as tmp:
            node = os.path.join(tmp, "sda7")
            open(node, "w").close()
            st = mock.Mock(st_rdev=os.makedev(8, 7))
            line = f"60 22 0:52 /@ /data rw,noatime shared:30 - btrfs {node} rw,space_cache=v2,subvolid=256\n"
            with mock.patch.object(dr.os, "stat", lambda p: st), \
                    mock.patch.object(dr.os.path, "realpath", lambda p: p.replace("/dev/", tmp + "/")):
                self.assertTrue(dr.mounted(node, self.info(tmp, line.replace(node, "/dev/sda7"))))
                self.assertFalse(dr.mounted(node, self.info(tmp, line.replace(node, "/dev/sdb1"))))

    def test_a_mount_by_device_number_is_seen(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = mock.Mock(st_rdev=os.makedev(8, 7))
            with mock.patch.object(dr.os, "stat", lambda p: st):
                self.assertTrue(dr.mounted("/dev/sda7", self.info(tmp, "61 22 8:7 / /data rw - ext4 /dev/sda7 rw\n")))


class Main(unittest.TestCase):
    """main() with every command faked: what it runs, in which order, and that it stops before writing when it must."""

    def scenario(self, before=None, plan=None, after=None, busy=False, disk_gib=None, moved=None):
        """`disk_gib`: the real disk size (blockdev); by default the size `before`'s GPT already covers. `moved`: the
        table after `sfdisk --relocate` (default: `before` with its last usable LBA at the real end)."""
        before = before or table()
        after = after or table(disk_gib=48)
        if after is not before:
            after["partitiontable"]["partitions"][-1]["start"] = before["partitiontable"]["partitions"][-1]["start"]
        disk_bytes = disk_gib * GIB * 512 if disk_gib else (before["partitiontable"]["lastlba"] + 34) * 512
        if moved is None:
            moved = copy.deepcopy(before)
            moved["partitiontable"]["lastlba"] = disk_bytes // 512 - 34
        plan = plan_rows(before) if plan is None else plan
        calls, lines, tables = [], [], [before, after]
        self.relocated = False

        def run(cmd):
            calls.append(" ".join(cmd[:2]))
            if cmd[0] == "blockdev":
                self.assertEqual(cmd, ["blockdev", "--getsize64", "/dev/vda"])
                return f"{disk_bytes}\n"
            if cmd[0] == "sfdisk" and "--relocate" in cmd:
                self.assertEqual(cmd, ["sfdisk", "--no-reread", "--no-tell-kernel", "--relocate", "gpt-bak-std", "/dev/vda"])
                tables.insert(0, moved)
                self.relocated = True
                return ""
            if cmd[0] == "sfdisk":
                return json.dumps(tables.pop(0) if len(tables) > 1 else tables[0])
            if cmd[0] == dr.REPART:
                self.assertIn("--discard=no", cmd)
                self.assertIn("--factory-reset=no", cmd)
                self.assertIn("--json=short", cmd)
                self.assertEqual(cmd[-1], "/dev/vda")
                return json.dumps(plan)
            return ""
        sub = mock.Mock(return_value=subprocess.CompletedProcess([], 0))
        with mock.patch.object(dr, "run", run), mock.patch.object(dr, "say", lines.append), \
                mock.patch.object(dr, "root_disk", lambda: "/dev/vda"), mock.patch.object(dr, "holders", lambda n: ["dm-0"] if busy else []), \
                mock.patch.object(dr, "mounted", lambda n: False), mock.patch.object(dr.subprocess, "run", sub):
            self.assertEqual(dr.main(), 0)
        return calls, lines

    def test_a_bigger_disk_dry_runs_then_grows_then_checks_the_table(self):
        t = table()
        t["partitiontable"]["lastlba"] += 8 * GIB      # a GPT that already spans the bigger disk: no relocation
        calls, lines = self.scenario(before=t)
        self.assertEqual(calls, ["sfdisk --json", "blockdev --getsize64", "systemd-repart --dry-run=yes",
                                 "systemd-repart --dry-run=no", "sfdisk --json"])
        self.assertTrue(any(l.startswith("grew /dev/vda7 by ") for l in lines), lines)

    def test_a_disk_bigger_than_its_gpt_moves_the_backup_header_first(self):
        """C4 on cloud-proxmox (2026-12-06): the image's GPT ends at 16 GiB on a 24 GiB disk; repart reads the free space
        from the header's last usable LBA and refused ("Can't fit ... (1004K)"). sfdisk --relocate comes first."""
        calls, lines = self.scenario(disk_gib=48)
        self.assertTrue(self.relocated)
        self.assertEqual(calls, ["sfdisk --json", "blockdev --getsize64", "sfdisk --no-reread", "sfdisk --json",
                                 "systemd-repart --dry-run=yes", "systemd-repart --dry-run=no", "sfdisk --json"])
        self.assertTrue(any(l.startswith("moved the backup GPT header") for l in lines), lines)
        self.assertTrue(any(l.startswith("grew /dev/vda7 by ") for l in lines), lines)

    def test_a_relocation_that_changed_a_partition_stops_before_repart(self):
        t = table()
        moved = copy.deepcopy(t)
        moved["partitiontable"]["lastlba"] = 48 * GIB - 34
        moved["partitiontable"]["partitions"][2]["name"] = "renamed"
        calls, lines = self.scenario(before=t, disk_gib=48, moved=moved)
        self.assertNotIn("systemd-repart --dry-run=yes", calls)
        self.assertIn("WARNING", lines[-1])

    def test_no_room_behind_the_partition_never_runs_repart(self):
        """An odd-sized data partition that ends on the last usable sector (growpart's doing, or an image's) makes
        repart refuse every boot; with no room behind it there is nothing to ask repart for."""
        t = table()
        d = t["partitiontable"]["partitions"][-1]
        d["size"] = t["partitiontable"]["lastlba"] + 1 - d["start"] - 1    # odd, one sector short of the end
        calls, lines = self.scenario(before=t, after=t)
        self.assertEqual(calls, ["sfdisk --json", "blockdev --getsize64"])
        self.assertIn("already fills", lines[-1])

    def test_a_refused_plan_never_runs_repart_for_real(self):
        rows = plan_rows(table())
        rows[3]["activity"] = "resize"
        calls, lines = self.scenario(plan=rows)
        self.assertNotIn("systemd-repart --dry-run=no", calls)
        self.assertIn("refusing", lines[-1])

    def test_an_open_data_partition_is_never_touched(self):
        calls, lines = self.scenario(busy=True)
        self.assertEqual(calls, ["sfdisk --json"])

    def test_a_generic_type_disk_never_runs_repart(self):
        t = table(GENERIC)
        calls, lines = self.scenario(before=t, after=t)
        self.assertEqual(calls, ["sfdisk --json"])
        self.assertIn("data_extend.py", lines[-1])

    def test_nothing_to_grow_says_so_and_never_claims_growth(self):
        t = table()
        calls, lines = self.scenario(before=t, after=copy.deepcopy(t), plan=plan_rows(t, activity="unchanged"))
        self.assertIn("already fills", lines[-1])
        self.assertFalse(any("grew" in l for l in lines))

    def test_a_table_that_changed_elsewhere_is_reported_loudly(self):
        after = table(disk_gib=48)
        after["partitiontable"]["partitions"][0]["uuid"] = "changed"
        calls, lines = self.scenario(after=after)
        self.assertIn("WARNING", lines[-1])
        self.assertFalse(any(l.startswith("grew") for l in lines))

    def test_a_table_short_of_the_disk_end_needs_relocation(self):
        t = table()                                  # GPT for 32 GiB
        self.assertFalse(dr.relocate_needed(t, 32 * GIB * 512))
        self.assertFalse(dr.relocate_needed(t, 32 * GIB * 512 + (512 << 10)))
        self.assertTrue(dr.relocate_needed(t, 48 * GIB * 512))

    def test_every_failure_exits_zero(self):
        for boom in (subprocess.CalledProcessError(1, ["systemd-repart"], stderr="x"), FileNotFoundError("systemd-repart"),
                     ValueError("bad json")):
            with mock.patch.object(dr, "main", side_effect=boom), mock.patch.object(dr, "say", lambda m: None):
                self.assertEqual(dr.safe_main(), 0)


class Wiring(unittest.TestCase):
    def read(self, *p):
        with open(os.path.join(ROOT, *p)) as f:
            return f.read()

    def unit(self):
        return self.read("os", "rootfs", "layers", "base", "usr", "lib", "systemd", "system", "onemind-data-repart.service")

    def test_it_runs_before_the_unlock_the_fsck_and_the_mount(self):
        u = self.unit()
        self.assertRegex(u, r"(?m)^Before=onemind-data-encrypt\.service local-fs-pre\.target$")
        self.assertIn("DefaultDependencies=no", u)
        self.assertIn("After=systemd-udevd.service", u)
        self.assertNotIn("Requires", u)
        self.assertRegex(u, r"(?m)^ExecStart=-/usr/lib/onemind/data-repart$")      # never a failed unit
        self.assertRegex(u, r"(?m)^WantedBy=sysinit\.target$")

    def test_it_is_enabled_with_the_unlock_and_runs_the_gateway_python(self):
        link = os.path.join(BASE, "systemd", "system", "sysinit.target.wants", "onemind-data-repart.service")
        self.assertEqual(os.readlink(link), "../onemind-data-repart.service")
        self.assertTrue(os.path.islink(os.path.join(BASE, "systemd", "system", "sysinit.target.wants", "onemind-data-encrypt.service")))
        wrapper = os.path.join(BASE, "onemind", "data-repart")
        self.assertTrue(os.access(wrapper, os.X_OK))
        self.assertIn("/usr/lib/onemind/gateway/venv/bin/python3 -I /usr/lib/onemind/data_repart.py", self.read(wrapper))

    def test_systemd_repart_is_installed_by_name(self):
        """Recommends are off: Debian 13 ships systemd-repart in its own package, so it must be listed."""
        for leg in ("debian", "ubuntu"):
            words = {w for line in self.read("os", "rootfs", "packages", f"{leg}-common.txt").splitlines()
                     for w in line.split("#")[0].split()}
            self.assertIn("systemd-repart", words, leg)
            self.assertIn("fdisk", words, leg)          # sfdisk, which reads the table before and after

    def test_fstab_still_grows_the_filesystem_after_the_mount(self):
        line = next(l for l in self.read("os", "rootfs", "layers", "base", "etc", "fstab").splitlines()
                    if l.startswith("PARTLABEL=onemind-data"))
        self.assertIn("x-systemd.growfs", line.split()[3].split(","))

    def test_data_extend_leaves_a_onemind_type_partition_alone(self):
        de_spec = importlib.util.spec_from_file_location("data_extend", os.path.join(BASE, "onemind", "data_extend.py"))
        de = importlib.util.module_from_spec(de_spec)
        de_spec.loader.exec_module(de)
        self.assertEqual(de.DATA_TYPE, dr.DATA_TYPE)
        self.assertTrue(de.native(table()))
        self.assertFalse(de.native(table(GENERIC)))
        self.assertFalse(de.native({}))


if __name__ == "__main__":
    unittest.main()
