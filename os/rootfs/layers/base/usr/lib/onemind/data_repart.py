# SPDX-License-Identifier: Apache-2.0
"""Grow the onemind-data partition to the end of its disk with Debian's systemd-repart, early in boot, before the
partition is unlocked or mounted (founder rule 2026-12-06 "Debian native first"; docs/quality/DEBIAN-NATIVE-AUDIT-
2026-12-06.md item 6; IMG-02 #149). Criteria: test/qemu/CRITERIA-FIRSTBOOT.md section 43 (F46).

Who does what (all Debian, systemd 257):
  - systemd-repart grows the partition table entry, from the one definition in /usr/lib/onemind/repart.d/, which names
    only OneMind's own data type GUID. repart leaves every partition that matches no definition alone.
  - systemd-growfs grows btrfs or ext4 when /data is mounted (x-systemd.growfs in /etc/fstab).
  - A LUKS2 volume needs nothing: this runs before onemind-data-encrypt.service opens it, and a LUKS2 data segment has
    a dynamic size, so the volume opened afterwards covers the whole grown partition. (Growing an already-open LUKS2
    volume is what systemd-growfs cannot do: libcryptsetup's crypt_resize() returns EPERM when the volume key is in the
    kernel keyring, which is where systemd-cryptsetup puts it. Growing before the unlock avoids the question.)

This file is the guard around repart, not a partitioner: it never writes the disk itself. It refuses (logs why, exits 0,
changes nothing) unless all of this holds:
  - / sits on a GPT disk (the OneMind layouts keep the slots and /data on one disk) and the table reads;
  - exactly one partition carries OneMind's data type, it is named onemind-data, it is the only one with that name, and
    it is the last partition on the disk;
  - nothing holds it yet (not opened by dm-crypt, not mounted);
  - repart's own dry run (--json) matches our definition to that partition and nothing else, and plans no new partition
    and no change to any other partition.
Before the dry run, when the disk is bigger than its GPT says (an image written to, or a VM disk enlarged to, a bigger
disk), it first moves the backup GPT header to the real end of the disk with util-linux's own
`sfdisk --relocate gpt-bak-std` (see relocate_needed()). systemd-repart does not: it takes the free space from the
header's last usable LBA, so without this it sees no space behind the data partition, and when that partition ends off a
4 KiB boundary (the images end it on the last usable sector) it refuses outright ("Can't fit requested partitions into
available free space (1004K)", CRITERIA-CLOUD.md C4 on cloud-proxmox, lab VM 701 journal, 2026-12-06).
After the real run it reads the table again and logs loudly if anything but the data partition's size changed.

Boards whose data partition has the generic Linux type (vm, vm-do, arm64-efi, the clouds other than Proxmox, boxes from
before D-020) are left to data_extend.py: repart matches by type only, and the generic type is also the system slots'
type, so no definition could single the data partition out. The Pi 5 (MBR) keeps rpi5-grow: repart is GPT only.
"""
import json, os, subprocess, sys

LABEL = "onemind-data"
DATA_TYPE = "d6bbb545-ec40-5f2a-9cfe-3c397e4d8112"     # os/assemble/assemble.py DATA_TYPE_GUID
DEFINITIONS = "/usr/lib/onemind/repart.d"
DEFINITION = "50-onemind-data.conf"
REPART = "systemd-repart"
# --discard=no: no BLKDISCARD on anything (repart would otherwise discard the gap before the first partition).
# --factory-reset=no: never repart's factory-reset mode, whatever the kernel command line or an EFI variable say.
REPART_ARGS = ["--no-pager", "--json=short", "--discard=no", "--factory-reset=no", "--definitions=" + DEFINITIONS]
# How repart's JSON names the definition a partition matched. The column is TABLE_PATH_BASENAME: the text table shows
# the bare file name, but the JSON carries the FULL path (systemd v257 src/shared/format-table.c table_data_to_json(),
# which returns d->string for TABLE_PATH_BASENAME; src/repart/repart.c context_dump_partitions()). Comparing the JSON to
# the bare name alone matched nothing, so every plan was refused and the partition never grew (CRITERIA-CLOUD.md C4 on
# cloud-proxmox, 2026-12-06: cloud-init's growpart grew the partition after /data was mounted, the filesystem stayed).
OURS = (os.path.join(DEFINITIONS, DEFINITION), DEFINITION)


def say(msg):
    line = f"onemind-data-repart: {msg}"
    print(line, flush=True)
    try:
        with open("/dev/console", "w") as c:
            c.write(line + "\n")
    except OSError:
        pass


def run(cmd):
    """stdout of `cmd`; its stderr (repart's own log lines, sfdisk's warnings) goes to the journal as it is."""
    return subprocess.run(cmd, check=True, stdout=subprocess.PIPE, text=True).stdout


def root_disk(sys_root="/sys", dev=None):
    """/dev/<disk> holding the root filesystem, or None when / is not on a block device partition table (a live system on
    overlay, a container). Follows one device-mapper layer (dm-verity) down to the partition."""
    if dev is None:
        dev = os.stat("/").st_dev
    path = os.path.join(sys_root, "dev", "block", f"{os.major(dev)}:{os.minor(dev)}")
    if not os.path.exists(path):
        return None
    real = os.path.realpath(path)
    slaves = os.path.join(real, "slaves")
    if os.path.isdir(slaves):
        under = sorted(os.listdir(slaves))
        if len(under) > 1:
            return None
        if under:
            real = os.path.realpath(os.path.join(slaves, under[0]))
    if os.path.exists(os.path.join(real, "partition")):
        real = os.path.dirname(real)
    return "/dev/" + os.path.basename(real)


def check_table(table, label=LABEL):
    """(the data partition's sfdisk entry, why) or (None, why) when repart must not run. `table` is `sfdisk --json`."""
    pt = table.get("partitiontable") or {}
    if pt.get("label") != "gpt":
        return None, f"the system disk has a {pt.get('label') or 'missing'} partition table, not GPT; nothing to do"
    parts = pt.get("partitions") or []
    typed = [p for p in parts if str(p.get("type", "")).lower() == DATA_TYPE]
    named = [p for p in parts if p.get("name") == label]
    if not typed:
        if named:
            return None, (f"{named[0].get('node')} is named {label} but carries the generic type, not OneMind's own; "
                          "repart cannot tell it from the system slots, so data_extend.py grows it")
        return None, f"no partition carries OneMind's data type; nothing to do"
    if len(typed) != 1:
        return None, f"{len(typed)} partitions carry OneMind's data type, expected exactly one; refusing"
    d = typed[0]
    if d.get("name") != label:
        return None, f"the partition with OneMind's data type is named {d.get('name')!r}, not {label}; refusing"
    if len(named) != 1:
        return None, f"{len(named)} partitions are named {label}, expected exactly one; refusing"
    end = int(d["start"]) + int(d["size"])
    if any(int(p["start"]) + int(p["size"]) > end for p in parts if p is not d):
        return None, "the data partition is not the last one on the disk; refusing"
    return d, "ok"


def size_of(row, key):
    v = row.get(key, row.get(key.replace("_", " ")))
    return int(v) if isinstance(v, int) or (isinstance(v, str) and v.isdigit()) else None


def check_plan(rows, part, sector_size=512):
    """(True, why) when repart's plan (`--json=short` rows) touches only the data partition, else (False, why)."""
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        return False, "repart's plan is not a list of partitions"
    ours = [r for r in rows if r.get("file") in OURS]
    if len(ours) != 1:
        return False, f"repart matched our definition {len(ours)} times, expected once"
    for r in rows:
        if r.get("activity") == "create":
            return False, f"repart would create a partition ({r.get('file') or r.get('label')}); refusing"
        if r is not ours[0]:
            if r.get("file") not in (None, "", "-"):
                return False, f"another definition ({r.get('file')}) matched {r.get('node')}; refusing"
            if r.get("activity") != "unchanged":
                return False, f"repart would change {r.get('node')} ({r.get('activity')}); refusing"
    o = ours[0]
    if o.get("node") != part.get("node"):
        return False, f"repart matched {o.get('node')}, not the data partition {part.get('node')}; refusing"
    if str(o.get("type", DATA_TYPE)).lower() != DATA_TYPE:
        return False, f"repart's match has type {o.get('type')}; refusing"
    if o.get("activity") not in ("unchanged", "resize"):
        return False, f"repart plans {o.get('activity')!r} for the data partition; refusing"
    if size_of(o, "offset") != int(part["start"]) * sector_size:
        return False, "repart's start of the data partition differs from the table's; refusing"
    old, new = size_of(o, "old_size"), size_of(o, "raw_size")
    if old != int(part["size"]) * sector_size:
        return False, f"repart's current size of the data partition ({old}) differs from the table's; refusing"
    if new is not None and new < old:
        return False, "repart would shrink the data partition; refusing"
    return True, "ok"


KEYS = ("start", "size", "type", "uuid", "name", "attrs")
SLACK = 1 << 20     # bytes: less than this between two places is alignment, not room to grow
RELOCATE = ["sfdisk", "--no-reread", "--no-tell-kernel", "--relocate", "gpt-bak-std"]


def relocate_needed(table, disk_bytes):
    """True when the disk is bigger than its GPT: the last usable LBA stops more than SLACK before the disk's end (the
    backup header and its 16 KiB entry array take only the last few sectors). `sfdisk --relocate gpt-bak-std` then moves
    the backup header to the end and the last usable LBA with it: a rewrite of the GPT headers only, no partition moves,
    which is why the kernel need not be told (--no-tell-kernel) and the disk may be in use (--no-reread)."""
    pt = table["partitiontable"]
    sector = int(pt.get("sectorsize", 512))
    return disk_bytes - (int(pt["lastlba"]) + 1) * sector > SLACK


def room_behind(table, part):
    """Bytes between the end of `part` and the GPT's last usable LBA."""
    pt = table["partitiontable"]
    return (int(pt["lastlba"]) + 1 - int(part["start"]) - int(part["size"])) * int(pt.get("sectorsize", 512))


def compare(before, after, label=LABEL):
    """Every way `after` differs from `before` other than the data partition getting bigger (both `sfdisk --json`)."""
    out = []
    b, a = before["partitiontable"], after["partitiontable"]
    for k in ("label", "id", "sectorsize"):
        if b.get(k) != a.get(k):
            out.append(f"table {k} {b.get(k)} -> {a.get(k)}")
    bp, ap = {p["node"]: p for p in b.get("partitions", [])}, {p["node"]: p for p in a.get("partitions", [])}
    if set(bp) != set(ap):
        out.append(f"partitions {sorted(bp)} -> {sorted(ap)}")
    for node in sorted(set(bp) & set(ap)):
        x, y = bp[node], ap[node]
        for k in KEYS:
            if k == "size" and x.get("name") == label:
                if int(y.get("size", 0)) < int(x.get("size", 0)):
                    out.append(f"{node} shrank")
                continue
            if x.get(k) != y.get(k):
                out.append(f"{node} {k} {x.get(k)} -> {y.get(k)}")
    return out


def holders(node, sys_root="/sys"):
    base = os.path.basename(os.path.realpath(node))
    try:
        return os.listdir(os.path.join(sys_root, "class", "block", base, "holders"))
    except OSError:
        return []


def mounted(node, mountinfo="/proc/self/mountinfo"):
    """True when `node` is mounted. By device number, and by mount source too: btrfs reports an anonymous device
    number (0:NN) in mountinfo, never the partition's, so the number alone misses a mounted btrfs."""
    try:
        st = os.stat(node).st_rdev
        want = f"{os.major(st)}:{os.minor(st)}"
        real = os.path.realpath(node)
        with open(mountinfo) as f:
            for line in f:
                fields = line.split()
                if fields[2] == want:
                    return True
                if "-" in fields:
                    after = fields[fields.index("-") + 1:]
                    if len(after) > 1 and after[1].startswith("/dev/") and os.path.realpath(after[1]) == real:
                        return True
        return False
    except (OSError, IndexError, ValueError):
        return False


def table_of(disk):
    return json.loads(run(["sfdisk", "--json", disk]))


def main():
    disk = root_disk()
    if not disk:
        say("the root filesystem is not on a partitioned disk; nothing to do")
        return 0
    try:
        before = table_of(disk)
    except (subprocess.CalledProcessError, ValueError):
        say(f"{disk} has no partition table sfdisk can read; nothing to do")
        return 0
    part, why = check_table(before)
    if part is None:
        say(why)
        return 0
    node = part["node"]
    if holders(node) or mounted(node):
        say(f"{node} is already open or mounted; a partition is never resized under its user, so nothing is done this boot")
        return 0
    if relocate_needed(before, int(run(["blockdev", "--getsize64", disk]).strip())):
        run([*RELOCATE, disk])
        moved = table_of(disk)
        problems = compare(before, moved)
        if problems:
            say("WARNING: moving the backup GPT header changed the partition table: " + "; ".join(problems))
            return 0
        say(f"moved the backup GPT header to the end of {disk} (sfdisk --relocate gpt-bak-std): the disk is bigger "
            "than its partition table said")
        before = moved
        part = next(p for p in before["partitiontable"]["partitions"] if p["node"] == node)
    if room_behind(before, part) < SLACK:
        say(f"{node} already fills {disk}")
        return 0
    sector = int(before["partitiontable"].get("sectorsize", 512))
    plan = json.loads(run([REPART, "--dry-run=yes", *REPART_ARGS, disk]))
    ok, why = check_plan(plan, part, sector)
    if not ok:
        say(why)
        return 0
    json.loads(run([REPART, "--dry-run=no", *REPART_ARGS, disk]))
    subprocess.run(["udevadm", "settle", "--timeout=30"], capture_output=True)
    after = table_of(disk)
    problems = compare(before, after)
    if problems:
        say("WARNING: the partition table changed beyond the data partition: " + "; ".join(problems))
        return 0
    new = next(p for p in after["partitiontable"]["partitions"] if p["node"] == node)
    grown = (int(new["size"]) - int(part["size"])) * sector
    if grown > 0:
        say(f"grew {node} by {grown >> 20} MiB to the end of {disk} (systemd-repart); systemd-growfs grows the "
            "filesystem when /data is mounted")
    else:
        say(f"{node} already fills {disk}")
    return 0


def safe_main():
    """Growing the disk is a convenience, never a reason for a box not to boot: any failure is logged, the exit is 0."""
    try:
        return main()
    except subprocess.CalledProcessError as exc:
        say(f"not grown (command failed): {' '.join(map(str, exc.cmd))}: {(exc.stderr or '').strip()[-300:]}")
    except Exception as exc:  # noqa: BLE001 (nothing may fail the boot)
        say(f"not grown ({type(exc).__name__}): {str(exc)[:300]}")
    return 0


if __name__ == "__main__":
    sys.exit(safe_main())
