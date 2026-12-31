#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""OneMind assembler (brief 30 BD-05, D-B2.2): rootfs tar -> A/B disk image + RAUC bundle.

Uses only the tools the passing labs used (sgdisk, mkfs.fat/mtools, mke2fs -d, grub-mkstandalone /
grub-mkimage from the rootfs's own GRUB, rauc bundle) [lab rauc-1152/scripts/build.sh]. No loop
devices and no privileges beyond root inside the tools container (tar ownership, chroot).

Run inside the tools container (os/rootfs/Containerfile target "tools"), as root, with python3 -I:

  assemble.py tree   --board B --rootfs rootfs.tar --work W --version V --keyring ca.pem [--overlay DIR]... [--boot efi]
  assemble.py ext4   --work W --out system.ext4 [--size-mib N]
  assemble.py disk   --board B --work W --system system.ext4 --out disk.img [--sb-key K --sb-cert C]
  assemble.py bundle --board B --system system.ext4 --version V --cert C --key K --out x.raucb [--format plain]
                     [--sb-key K --sb-cert C --work W | --uki-dir D]
  assemble.py ukis   --board B --work W --out-dir D   (the efi tree's UKIs, unsigned; signed by sbrelease.py sign-ukis)
  assemble.py image  (tree + ext4 + disk + bundle in one go; see --help)
"""
import argparse, errno, glob, hashlib, os, re, shutil, struct, subprocess, sys, tempfile, uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uki  # noqa: E402  (Secure Boot: signed unified kernel images, S-13)
import rescue  # noqa: E402  (the rescue system on onemind-recovery, Lane S part S-R)

HERE = os.path.dirname(os.path.abspath(__file__))
OS_DIR = os.path.dirname(HERE)
# Fixed namespace so partition UUIDs are the same on every box built from a layout (lab and HAOS
# do the same); RAUC finds slots by PARTLABEL, GRUB passes root=PARTUUID.
PU_NS = uuid.UUID("6e0a8b0e-0000-4a00-8000-000000000000")
# "data" is OneMind's own partition type GUID (uuid5 of "onemind-data-partition-type" in PU_NS, written out so it never
# changes): the data partition is LUKS2 or btrfs or ext4 depending on the box, so the generic Linux type 8300 (which
# every system and recovery slot also carries) says nothing about it. It is not a Discoverable Partitions Spec type, so
# systemd-gpt-auto-generator never mounts it by itself (the /srv type would).
DATA_TYPE_GUID = "d6bbb545-ec40-5f2a-9cfe-3c397e4d8112"
GPT_TYPES = {"esp": "EF00", "bios": "EF02", "linux": "8300", "data": DATA_TYPE_GUID}
CHUNK = 1 << 20


def log(msg):
    print(f"[assemble] {msg}", flush=True)


def run(*cmd, **kw):
    log("$ " + " ".join(str(c) for c in cmd))
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def out(*cmd):
    return subprocess.run([str(c) for c in cmd], check=True, capture_output=True, text=True).stdout


# ------------------------------------------------------------------ layout
def load_yaml(path):
    import yaml  # python3-yaml in the tools container
    with open(path) as f:
        return yaml.safe_load(f)


def mib(size):
    """'10GiB' / '512MiB' -> MiB (int). 'rest' -> None."""
    s = str(size).strip()
    if s == "rest":
        return None
    for suf, mul in (("GiB", 1024), ("MiB", 1)):
        if s.endswith(suf):
            return int(float(s[: -len(suf)]) * mul)
    raise ValueError(f"size must end in GiB or MiB, or be 'rest': {size!r}")


def load_board(name):
    d = os.path.join(OS_DIR, "boards", name)
    board = load_yaml(os.path.join(d, "board.yaml"))
    layout = load_yaml(os.path.join(d, board.get("layout", "layout.yaml")))
    board["layout_data"] = validate_layout(layout)
    return board


def validate_layout(layout):
    """Structural rules every layout must meet (the 01 §4.3 contract is tested in test/unit)."""
    parts = layout["partitions"]
    labels = [p["label"] for p in parts]
    assert len(set(labels)) == len(labels), "duplicate partition label"
    for need in ("onemind-esp", "onemind-system-a", "onemind-system-b", "onemind-data"):
        assert need in labels, f"layout lacks {need}"
    rest = [p for p in parts if mib(p["size"]) is None]
    assert len(rest) <= 1 and (not rest or parts[-1] is rest[0]), "only the last partition may be 'rest'"
    fixed = sum(mib(p["size"]) for p in parts if mib(p["size"]) is not None)
    total = mib(layout["disk_size"])
    assert fixed + 2 < total, f"partitions ({fixed} MiB) do not fit the disk ({total} MiB)"
    data_fs = part(layout, "onemind-data").get("fs", "ext4")
    assert data_fs in DATA_FS, f"onemind-data fs must be one of {DATA_FS}, not {data_fs!r}"
    for i, p in enumerate(parts, 1):
        p["index"] = i
        p["partuuid"] = str(uuid.uuid5(PU_NS, p["label"]))
        assert p["type"] in GPT_TYPES, f"unknown type {p['type']}"
    return layout


# The data partition ships as ext4 (existing boards) or "luks2": left BLANK in the image, and encrypted on the
# box's first boot (usr/lib/onemind/data_encrypt.py). A key made at build time would be the same on every box.
DATA_FS = ("ext4", "luks2")   # "luks2" = shipped blank; the box picks LUKS2+btrfs or plain btrfs (D-020)


def part(layout, label):
    return next(p for p in layout["partitions"] if p["label"] == label)


# ------------------------------------------------------------------ tree
def lab_board(board):
    if board["name"] != "x86_64-efi":
        sys.exit("ERROR: dev updates support x86_64-efi lab images only")
    return dict(board, compatible=board["compatible"] + "-dev")


def cmd_tree(a):
    board = load_board(a.board)
    tree = os.path.join(a.work, "tree")
    if os.path.exists(tree):
        shutil.rmtree(tree)
    os.makedirs(tree)
    run("tar", "--numeric-owner", "-xpf", a.rootfs, "-C", tree)
    dev_root = getattr(a, "dev_channel_root", None)
    if dev_root:
        board = lab_board(board)
        if getattr(a, "boot", None) == "efi":
            sys.exit("ERROR: dev updates do not ship a Secure Boot trust chain")
    finalize(tree, board, a.version, a.keyring, a.overlay or [], getattr(a, "boot", None) or "grub")
    marker = os.path.join(tree, "usr/lib/onemind/dev-update")
    root = os.path.join(tree, "usr/lib/onemind/tuf/dev/root.json")
    if any(os.path.lexists(path) for path in (marker, root)):
        sys.exit("ERROR: dev trust must come from --dev-channel-root, never from a rootfs or overlay")
    if dev_root:
        os.makedirs(os.path.dirname(root), exist_ok=True)
        shutil.copyfile(dev_root, root)
        with open(marker, "x", encoding="ascii") as stream:
            stream.write("lab-dev-v1\n")
        wants = os.path.join(tree, "etc/systemd/system/multi-user.target.wants")
        os.makedirs(wants, exist_ok=True)
        os.symlink("/usr/lib/systemd/system/onemind-update-dev.service",
                   os.path.join(wants, "onemind-update-dev.service"))
        with open(os.path.join(tree, "usr/lib/os-release"), "a", encoding="ascii") as stream:
            stream.write('ONEMIND_UPDATE_CHANNEL="dev"\n')


# Secure Boot route (S-13, #148): RAUC's efi backend picks the slot by switching firmware boot entries (BootNext for the
# one trial boot of a new slot, BootOrder for the committed ones), each entry starting that slot's signed UKI on its own
# boot partition. GRUB cannot pick slots under Secure Boot without shim (os/secureboot/README.md).
BOOT_ROUTES = ("grub", "efi")
EFI_SLOT_PARTS = ("onemind-boot-a", "onemind-boot-b")


def default_boot(board):
    """The boot route this board's images use unless a build says otherwise: board.yaml `boot:`, GRUB when absent
    (D-019, Lane S: x86_64-efi says efi; vm, cloud, cloud-proxmox, x86_64-efi-nvidia and x86_64-efi-rt stay on GRUB).
    The Makefile's SECUREBOOT default follows it; this assembler's own --boot default stays grub, so a script that
    names no route (test fixtures) keeps building what it built before."""
    boot = board.get("boot", "grub")
    if boot not in BOOT_ROUTES:
        sys.exit(f"ERROR: {board['name']}: board.yaml boot must be one of {BOOT_ROUTES}, not {boot!r}")
    return boot


def route_compatible(board, boot):
    """The RAUC compatible of this board on this boot route. The two routes never share one. RAUC refuses a bundle
    whose compatible is not the box's own (system.conf), so a GRUB-route box is never offered a signed-UKI bundle and
    a UKI-route box never a GRUB one: either would leave the box with a root that expects the other boot route."""
    if boot == "grub":
        return board["compatible"]
    if boot != "efi":
        raise ValueError(f"boot route must be one of {BOOT_ROUTES}: {boot!r}")
    c = board.get("efi_compatible")
    if not c or c == board["compatible"]:
        sys.exit(f"ERROR: {board['name']}: the efi route needs its own RAUC compatible (board.yaml efi_compatible, "
                 f"different from compatible {board['compatible']!r})")
    return c


def render_rauc_conf(board, boot="grub"):
    """/etc/rauc/system.conf for this board: the GRUB backend (default), or the efi backend for a Secure Boot image."""
    conf = open(os.path.join(OS_DIR, "rauc", "system.conf.in")).read()
    if boot == "grub":
        return conf.replace("@COMPATIBLE@", route_compatible(board, boot)).replace("@BOOTLOADER@", board["rauc_bootloader"])
    if boot != "efi":
        raise ValueError(f"boot route must be one of {BOOT_ROUTES}: {boot!r}")
    labels = [p["label"] for p in board["layout_data"]["partitions"]]
    if board.get("route") != "grub-efi" or not all(l in labels for l in EFI_SLOT_PARTS):
        sys.exit(f"ERROR: the efi boot route needs an EFI board with {' and '.join(EFI_SLOT_PARTS)} ({board['name']})")
    conf = conf.replace("@COMPATIBLE@", route_compatible(board, boot))
    lines = []
    for l in conf.splitlines():
        if l.startswith("grubenv="):
            continue    # no grubenv: slot state lives in firmware variables (os/gate/gate-slot-env-efi reads them)
        if l.startswith("bootloader="):
            l = ("bootloader=efi\n# BootNext gives a new slot exactly one trial boot; a crash, hang or power cut in it lands in"
                 "\n# BootOrder's first entry, the committed slot (rauc v1.15.2 docs, efi-use-bootnext).\nefi-use-bootnext=true")
        lines.append(l)
    return "\n".join(lines) + "\n\n" + open(os.path.join(OS_DIR, "rauc", "efi-slots.conf.in")).read()


def tree_bootloader(tree):
    """The RAUC backend a built tree was configured for ("grub", "efi", ...)."""
    for l in open(os.path.join(tree, "etc", "rauc", "system.conf")).read().splitlines():
        if l.startswith("bootloader="):
            return l.split("=", 1)[1].strip()
    return None


def install_efi_route(tree):
    """The box-side half of the efi route: the first-boot unit that creates one firmware entry per slot (before the
    health gate, whose commit needs it) and the gate's reader for slot state in firmware variables."""
    j = lambda p: os.path.join(tree, p)
    for d in ("usr/lib/onemind", "usr/lib/systemd/system", "etc/systemd/system/multi-user.target.wants"):
        os.makedirs(j(d), exist_ok=True)
    shutil.copyfile(os.path.join(OS_DIR, "rauc", "onemind-efi-entries"), j("usr/lib/onemind/onemind-efi-entries"))
    os.chmod(j("usr/lib/onemind/onemind-efi-entries"), 0o755)
    unit = "onemind-efi-entries.service"
    shutil.copyfile(os.path.join(OS_DIR, "rauc", unit), j(f"usr/lib/systemd/system/{unit}"))
    link = j(f"etc/systemd/system/multi-user.target.wants/{unit}")
    if os.path.lexists(link):
        os.remove(link)
    os.symlink(f"/usr/lib/systemd/system/{unit}", link)
    shutil.copyfile(os.path.join(OS_DIR, "gate", "gate-slot-env-efi"), j("usr/lib/onemind/gate-slot-env"))
    # Light anti-downgrade (S-E): the gate runs this before mark-good; the marker turns it on for this route only.
    shutil.copyfile(os.path.join(OS_DIR, "gate", "onemind-uki-check"), j("usr/lib/onemind/onemind-uki-check"))
    os.chmod(j("usr/lib/onemind/onemind-uki-check"), 0o755)
    open(j("usr/lib/onemind/uki-route"), "w").write("signed-uki\n")


def reset_machine_id(tree):
    """Leave no machine id in the image, so every machine built from it gets its own (#943).

    /etc/machine-id stays an empty file: on the read-only root systemd then makes a transient id at each boot
    (handbook/findings.md F-05). /var/lib/dbus/machine-id becomes the upstream symlink to /etc/machine-id: when it is
    a filled file, systemd seeds the transient id from it (machine-id(5), "Initialization"), so every machine from one
    image boots with the build container's id and only the first one can join a hub (409 duplicate_node_id).
    The first boot's id is then kept on /data and put back at every later boot (usr/lib/onemind/machine-id-keep,
    rv7 OS-07), so each box keeps one id of its own."""
    etc = os.path.join(tree, "etc", "machine-id")
    if os.path.lexists(etc):
        os.remove(etc)
    open(etc, "w").close()
    dbus = os.path.join(tree, "var", "lib", "dbus", "machine-id")
    os.makedirs(os.path.dirname(dbus), exist_ok=True)
    if os.path.lexists(dbus):
        os.remove(dbus)
    os.symlink("/etc/machine-id", dbus)


def finalize(tree, board, version, keyring, overlays, boot="grub"):
    j = lambda p: os.path.join(tree, p.lstrip("/"))
    # Version (brief 30 B5 G7): ONEMIND_VERSION in /usr/lib/os-release.
    osr = j("/usr/lib/os-release")
    lines = [l for l in open(osr).read().splitlines() if not l.startswith(("ONEMIND_VERSION=", "ONEMIND_BOARD="))]
    lines += [f'ONEMIND_VERSION="{version}"', f'ONEMIND_BOARD="{board["name"]}"']
    open(osr, "w").write("\n".join(lines) + "\n")
    apply_brand(tree)
    # RAUC: system.conf from the template + the keyring (public CA cert only).
    conf = render_rauc_conf(board, boot)
    os.makedirs(j("/etc/rauc"), exist_ok=True)
    open(j("/etc/rauc/system.conf"), "w").write(conf)
    shutil.copyfile(keyring, j("/etc/rauc/keyring.pem"))
    if boot == "efi":
        install_efi_route(tree)
    # Files a container build cannot set (they are bind mounts during RUN).
    for f in ("/etc/resolv.conf",):
        if os.path.lexists(j(f)):
            os.remove(j(f))
    os.symlink("../run/systemd/resolve/stub-resolv.conf", j("/etc/resolv.conf"))
    shutil.copyfile(os.path.join(OS_DIR, "rootfs", "layers", "base", "etc", "hostname"), j("/etc/hostname"))
    shutil.copyfile(os.path.join(OS_DIR, "rootfs", "layers", "base", "etc", "hosts"), j("/etc/hosts"))
    reset_machine_id(tree)
    for ov in overlays:
        log(f"overlay {ov}")
        run("cp", "-a", "--no-preserve=ownership", os.path.join(ov, "."), tree)
    # Safety: a shipped tree must not contain a naive gate (brief 30 B5).
    chk = open(j("/usr/lib/onemind/onemind-k3s-check")).read()
    if "NAIVE" in chk and not any("naive" in o for o in overlays):
        sys.exit("ERROR: naive gate found in a non-test tree")


# ------------------------------------------------------------------ ext4
def tree_mib(tree):
    return int(out("du", "-s", "-B1M", "--apparent-size", tree).split()[0])


def source_date_epoch(environ=None):
    """SOURCE_DATE_EPOCH (reproducible-builds.org spec) as an int, or None when unset. A set but malformed value
    is an error, never silently ignored: a build that thinks it is reproducible and is not is worse than a loud stop."""
    v = (os.environ if environ is None else environ).get("SOURCE_DATE_EPOCH", "").strip()
    if not v:
        return None
    if not v.isdigit():
        sys.exit(f"ERROR: SOURCE_DATE_EPOCH must be whole seconds since 1970, got {v!r}")
    return int(v)


def tree_release_keys(tree):
    """(ONEMIND_BOARD, ONEMIND_VERSION) that finalize() wrote into the tree's os-release."""
    kv = {}
    for l in open(os.path.join(tree, "usr", "lib", "os-release")).read().splitlines():
        k, _, v = l.partition("=")
        kv[k] = v.strip('"')
    return kv.get("ONEMIND_BOARD", ""), kv.get("ONEMIND_VERSION", "")


def root_fs_uuid(board, version, epoch):
    """The root filesystem's UUID and directory hash seed: a function of what the image is (board, version, build
    epoch), not of the build run. Two builds of the same commit then give the same rootfs.ext4; a different version
    gets a different UUID, so slot A (installed) and slot B (the next bundle) never share one."""
    return str(uuid.uuid5(PU_NS, f"onemind-root-fs:{board}:{version}:{epoch}"))


def mke2fs_root_cmd(tree, out_path, size, epoch, fs_uuid):
    """The mke2fs call for the root filesystem. With a build epoch every field that would otherwise vary between
    builds is fixed: UUID (-U), directory hash seed (hash_seed), and, through E2FSPROGS_FAKE_TIME in cmd_ext4, the
    creation and inode times. Without one (a developer's ad hoc run) the old random UUID stays."""
    cmd = ["mke2fs", "-q", "-t", "ext4", "-L", "onemind-root"]
    ext = ["root_owner=0:0"]
    if epoch is not None:
        cmd += ["-U", fs_uuid]
        ext.append(f"hash_seed={fs_uuid}")
    return cmd + ["-E", ",".join(ext), "-d", tree, out_path, f"{size}M"]


def cmd_ext4(a):
    tree = os.path.join(a.work, "tree")
    size = a.size_mib or (int(tree_mib(tree) * 1.3) + 384 + 63) // 64 * 64
    if os.path.exists(a.out):
        os.remove(a.out)
    epoch = source_date_epoch()
    board, version = tree_release_keys(tree)
    cmd = mke2fs_root_cmd(tree, a.out, size, epoch, root_fs_uuid(board, version, epoch))
    env = dict(os.environ)
    if epoch is not None:
        env["E2FSPROGS_FAKE_TIME"] = str(epoch)
    run(*cmd, env=env)
    log(f"{a.out}: {size} MiB ext4 from a {tree_mib(tree)} MiB tree")


# ------------------------------------------------------------------ boot files
BRAND_DIR = os.path.join(os.path.dirname(OS_DIR), "brand", "generated", "os")
BRAND_KEYS = ("NAME=", "PRETTY_NAME=", "HOME_URL=", "ANSI_COLOR=")


def brand_os_release(text, brand):
    """Merge brand/generated/os/os-release into an os-release text (brand/README.md "What the image
    stream must wire"): drop Debian's NAME, PRETTY_NAME, HOME_URL, ANSI_COLOR and append ours. ID and
    VERSION_ID stay Debian's: apt and k3s read them."""
    new = [l for l in brand.splitlines() if l.startswith(BRAND_KEYS)]
    keep = [l for l in text.splitlines() if not l.startswith(BRAND_KEYS)]
    return "\n".join(keep + new) + "\n"


def apply_brand(tree, brand_dir=BRAND_DIR):
    """os-release keys and /etc/motd from the brand generator. No generated files, no change."""
    osr, motd = os.path.join(brand_dir, "os-release"), os.path.join(brand_dir, "motd")
    if os.path.exists(osr):
        dst = os.path.join(tree, "usr/lib/os-release")
        merged = brand_os_release(open(dst).read(), open(osr).read())   # read both before truncating dst
        open(dst, "w").write(merged)
    if os.path.exists(motd):
        shutil.copyfile(motd, os.path.join(tree, "etc/motd"))


def brand_grub(brand_dir=BRAND_DIR):
    """The `set` lines of brand/generated/os/grub/onemind-brand.cfg (colours only: no gfxterm, so the
    serial console and the QEMU battery see the same menu)."""
    f = os.path.join(brand_dir, "grub", "onemind-brand.cfg")
    if not os.path.exists(f):
        return ""
    return "".join(l + "\n" for l in open(f).read().splitlines() if l.startswith("set "))


def render_grub_cfg(board):
    lay = board["layout_data"]
    a, b = part(lay, "onemind-system-a"), part(lay, "onemind-system-b")
    t = open(os.path.join(HERE, "grub.cfg.in")).read()
    for k, v in (("@ESP_FSUUID@", esp_fsuuid(lay)), ("@IDX_A@", a["index"]), ("@IDX_B@", b["index"]),
                 ("@PU_A@", a["partuuid"]), ("@PU_B@", b["partuuid"]), ("@CONSOLE@", board["console"])):
        t = t.replace(k, str(v))
    return t.replace("@BRAND@\n", brand_grub())


def esp_volid(lay):
    return str(part(lay, "onemind-esp")["volume_id"]).upper()


def esp_fsuuid(lay):
    v = esp_volid(lay)
    return f"{v[:4]}-{v[4:]}"


def find_kernel(tree):
    """(kernel, initrd) of the one installed kernel in the rootfs tree."""
    k = sorted(glob.glob(os.path.join(tree, "boot", "vmlinuz-*")))
    i = sorted(glob.glob(os.path.join(tree, "boot", "initrd.img-*")))
    if len(k) != 1 or len(i) != 1:
        sys.exit(f"ERROR: expected one kernel and one initrd in {tree}/boot, found {len(k)} and {len(i)}")
    return k[0], i[0]


def build_ukis(board, tree, stage, key, cert, signed=True):
    """One signed UKI per slot (own root partition and rauc.slot= in its signed command line), as the files of one
    boot-partition image {path in the vfat: file}. The same image goes to whichever slot an update targets (RAUC
    writes it to the target's boot partition), so it holds both; each slot's firmware entry loads its own file.
    signed=False (`assemble.py ukis`): the same UKIs unsigned, for the security nightly's secureboot-sign job."""
    lay = board["layout_data"]
    kernel, initrd = find_kernel(tree)
    files = {}
    for slot in ("A", "B"):
        root = part(lay, f"onemind-system-{slot.lower()}")
        out = os.path.join(stage, uki.uki_name(slot))
        cmd, osrel = uki.cmdline(board["console"], root["partuuid"], slot), os.path.join(tree, "usr/lib/os-release")
        if signed:
            uki.build_uki(kernel, initrd, cmd, osrel, out, key, cert)
        else:
            uki.build_unsigned_uki(kernel, initrd, cmd, osrel, out)
        files[f"{uki.UKI_DIR}/{uki.uki_name(slot)}"] = out
    return files


def presigned_ukis(d):
    """{path in the vfat: file} of UKIs signed in another job (sbrelease.py sign-ukis): exactly onemind-A.efi and
    onemind-B.efi, with the public db.crt they were signed for allowed next to them."""
    names = {uki.uki_name(s) for s in ("A", "B")}
    extra = sorted(set(os.listdir(d)) - names - {"db.crt"})
    if extra:
        sys.exit(f"ERROR: {d} holds {', '.join(extra)}; only {', '.join(sorted(names))} and db.crt may be given")
    files = {}
    for n in sorted(names):
        p = os.path.join(d, n)
        if not os.path.isfile(p):
            sys.exit(f"ERROR: {d} has no {n}")
        files[f"{uki.UKI_DIR}/{n}"] = p
    return files


def cmd_ukis(a):
    """The unsigned UKIs of an efi tree (security nightly, job build): sbrelease.py sign-ukis signs them elsewhere."""
    board = load_board(a.board)
    tree = os.path.join(a.work, "tree")
    if tree_bootloader(tree) != "efi":
        sys.exit(f"ERROR: the tree in {a.work} is not built for the efi backend (assemble.py tree --boot efi)")
    os.makedirs(a.out_dir, exist_ok=True)
    build_ukis(board, tree, a.out_dir, None, None, signed=False)


def rescue_partition_files(board, tree, stage, key, cert):
    """The recovery partition's FAT on the signed-UKI route: {path in the FAT: file} with the signed rescue UKI. A
    board without onemind-recovery (none today) simply has no rescue system."""
    if not any(p["label"] == rescue.PART for p in board["layout_data"]["partitions"]):
        log(f"board {board['name']} has no {rescue.PART} partition: no rescue system")
        return {}
    return rescue.build(board, tree, stage, key, cert, source_date_epoch(), find_kernel)


def boot_partition_files(efi_files):
    """A fresh disk: the UKIs on onemind-boot-a only. Slot B's root is empty until the first update, so its boot
    partition stays empty too (a firmware entry "B" then fails to load and the firmware moves on); the first
    bundle writes B's partition together with B's root."""
    return {"onemind-boot-a": efi_files}


def efi_vfat_mib(total_bytes, part_mib):
    """Size of a bundle's boot-partition image: the UKIs plus a fifth and 16 MiB for FAT, at least 64 MiB (FAT32),
    in 8 MiB steps, and never more than the boot partition."""
    size = max(64, -(-(total_bytes * 6 // 5) // (1 << 20)) + 16)
    size = -(-size // 8) * 8
    if size > part_mib:
        sys.exit(f"ERROR: the UKIs need a {size} MiB boot image; the boot partition has {part_mib} MiB")
    return size


def grub_binaries(board, tree, stage):
    """Build GRUB from the rootfs's own GRUB packages (same arch: native runner or emulated container)."""
    lay = board["layout_data"]
    # Partition maps are not auto-loaded, so load them before searching (the lab did the same).
    embed = f"insmod part_gpt\ninsmod fat\nsearch --no-floppy --fs-uuid --set=root {esp_fsuuid(lay)}\n"
    tmp = os.path.join(tree, "tmp", "onemind-grub")
    os.makedirs(tmp, exist_ok=True)
    files = {}
    if board["route"] == "grub-efi":
        open(os.path.join(tmp, "embed.cfg"), "w").write(embed + "configfile ($root)/EFI/BOOT/grub.cfg\n")
        name = board["efi_binary"]
        run("chroot", tree, "grub-mkstandalone", "-O", board["grub_target"], "-o", f"/tmp/onemind-grub/{name}",
            "boot/grub/grub.cfg=/tmp/onemind-grub/embed.cfg")
        files[f"EFI/BOOT/{name}"] = os.path.join(tmp, name)
    elif board["route"] == "grub-bios":
        # Minimal core.img; normal.mod and friends load from the ESP's /boot/grub/i386-pc
        # (what grub-install does). Embedded config finds the ESP by UUID and sets the prefix.
        open(os.path.join(tmp, "embed.cfg"), "w").write(embed + "set prefix=($root)/boot/grub\n")
        run("chroot", tree, "grub-mkimage", "-O", "i386-pc", "-o", "/tmp/onemind-grub/core.img",
            "-c", "/tmp/onemind-grub/embed.cfg", "-p", "/boot/grub",
            "biosdisk", "part_gpt", "fat", "search", "search_fs_uuid")
        shutil.copyfile(os.path.join(tree, "usr/lib/grub/i386-pc/boot.img"), os.path.join(stage, "boot.img"))
        shutil.copyfile(os.path.join(tmp, "core.img"), os.path.join(stage, "core.img"))
        open(os.path.join(stage, "esp-grub.cfg"), "w").write("configfile ($root)/EFI/BOOT/grub.cfg\n")
        files["boot/grub/grub.cfg"] = os.path.join(stage, "esp-grub.cfg")
        files["boot/grub/i386-pc/"] = os.path.join(tree, "usr/lib/grub/i386-pc")
    else:
        raise SystemExit(f"unknown route {board['route']}")
    for k, v in list(files.items()):
        if v.startswith(tmp):
            dst = os.path.join(stage, os.path.basename(v))
            shutil.copyfile(v, dst)
            files[k] = dst
    shutil.rmtree(tmp)
    return files


def install_bios_boot(disk, stage, core_lba, max_sectors):
    """What grub-bios-setup does for a GPT disk with a BIOS boot partition, without a loop device.
    Offsets from GRUB 2.12 include/grub/i386/pc/boot.h and grub-core/boot/i386/pc/diskboot.S:
    boot.img KERNEL_SECTOR 0x5c (u64), BOOT_DRIVE 0x64, DRIVE_CHECK 0x66; diskboot's blocklist is the
    last 12 bytes of core.img's first sector {u64 start, u16 len, u16 segment=0x820}."""
    boot = bytearray(open(os.path.join(stage, "boot.img"), "rb").read())
    core = bytearray(open(os.path.join(stage, "core.img"), "rb").read())
    assert len(boot) == 512
    nsec = (len(core) + 511) // 512
    assert nsec <= max_sectors, f"core.img ({nsec} sectors) does not fit the BIOS boot partition"
    core += b"\0" * (nsec * 512 - len(core))
    struct.pack_into("<Q", boot, 0x5C, core_lba)
    boot[0x64] = 0xFF              # use the drive the BIOS booted from
    boot[0x66:0x68] = b"\x90\x90"  # hard disk: skip the floppy drive check (grub-bios-setup does this)
    struct.pack_into("<QHH", core, 0x200 - 12, core_lba + 1, nsec - 1, 0x820)
    with open(disk, "r+b") as f:
        f.seek(0)
        f.write(boot[:0x1B8])      # boot code only; keep the disk signature and the protective MBR table
        f.seek(core_lba * 512)
        f.write(core)
    log(f"BIOS boot: boot.img -> MBR, core.img ({nsec} sectors) -> LBA {core_lba}")


def fat_image(path, size_mib, label, volid=None, files=None):
    if os.path.exists(path):
        os.remove(path)
    cmd = ["mkfs.fat", "-F", "32", "-n", label]
    if volid:
        cmd += ["-i", volid]
    run(*cmd, "-C", path, size_mib * 1024, stdout=subprocess.DEVNULL)
    for dst, src in (files or {}).items():
        parts = dst.strip("/").split("/")
        for i in range(1, len(parts)):
            subprocess.run(["mmd", "-D", "s", "-i", path, "::/" + "/".join(parts[:i])], stderr=subprocess.DEVNULL)
        if dst.endswith("/"):
            run("mcopy", "-s", "-i", path, src, "::/" + dst.rstrip("/").rsplit("/", 1)[0] + "/")
        else:
            run("mcopy", "-i", path, src, "::/" + dst)


def sparse_copy(src, dst_path, offset):
    with open(src, "rb") as s, open(dst_path, "r+b") as d:
        pos = offset
        while True:
            buf = s.read(CHUNK)
            if not buf:
                break
            if buf.count(0) != len(buf):
                d.seek(pos)
                d.write(buf)
            pos += len(buf)


# ------------------------------------------------------------------ disk
def cmd_disk(a):
    board = load_board(a.board)
    lay = board["layout_data"]
    tree = os.path.join(a.work, "tree")
    stage = os.path.join(a.work, "stage")
    os.makedirs(stage, exist_ok=True)
    sb_key, sb_cert = getattr(a, "sb_key", None), getattr(a, "sb_cert", None)
    secure = bool(sb_key or sb_cert)
    boot_files = {}
    if secure:
        if board["route"] != "grub-efi" or not (sb_key and sb_cert):
            sys.exit("ERROR: Secure Boot needs an EFI board and both --sb-key and --sb-cert")
        if tree_bootloader(tree) != "efi":
            sys.exit("ERROR: a Secure Boot disk needs a tree built with --boot efi (RAUC's efi backend picks the slot)")
        efi = build_ukis(board, tree, stage, sb_key, sb_cert)
        boot_files = boot_partition_files(efi)
        # No GRUB: GRUB cannot pick slots under Secure Boot without shim (it refuses to chainload: "shim_lock protocol
        # not found", and with that check off, "verification requested but nobody cares"; both seen under OVMF).
        # The firmware's boot entries pick the slot (RAUC efi backend); the box creates them on its first boot
        # (os/rauc/onemind-efi-entries). Until then, and after a firmware reset, the firmware starts the fallback file:
        # the signed slot-A UKI. No grubenv: the slot state lives in firmware variables.
        files = {f"EFI/BOOT/{board['efi_binary']}": efi[f"{uki.UKI_DIR}/{uki.uki_name('A')}"]}
        # The rescue system (rv7 OS-16): its own signed UKI on onemind-recovery, a FAT labelled RESCUE, which the box
        # gives a third firmware entry right after the slots (os/rauc/onemind-efi-entries).
        rescue_files = rescue_partition_files(board, tree, stage, sb_key, sb_cert)
    else:
        files = grub_binaries(board, tree, stage)
        open(os.path.join(stage, "grub.cfg"), "w").write(render_grub_cfg(board))
        files["EFI/BOOT/grub.cfg"] = os.path.join(stage, "grub.cfg")
        env = os.path.join(stage, "grubenv")
        if os.path.exists(env):
            os.remove(env)
        run("grub-editenv", env, "create")
        run("grub-editenv", env, "set", "ORDER=A B", "A_OK=1", "A_TRY=0", "B_OK=0", "B_TRY=0")
        files["EFI/BOOT/grubenv"] = env
    # First-boot settings a user can edit after flashing (all commented out: the wizard runs).
    files["onemind.conf"] = os.path.join(HERE, "onemind.conf.in")

    disk = a.out
    if os.path.exists(disk):
        os.remove(disk)
    with open(disk, "wb") as f:
        f.truncate(mib(lay["disk_size"]) << 20)
    run("sgdisk", "-Z", disk, stdout=subprocess.DEVNULL)
    args = []
    for p in lay["partitions"]:
        size = mib(p["size"])
        args += ["-n", f"{p['index']}:0:" + (f"+{size}M" if size else "0"), "-t", f"{p['index']}:{GPT_TYPES[p['type']]}",
                 "-c", f"{p['index']}:{p['label']}", "-u", f"{p['index']}:{p['partuuid']}"]
    run("sgdisk", *args, disk, stdout=subprocess.DEVNULL)
    geo = {}
    for p in lay["partitions"]:
        info = out("sgdisk", "-i", p["index"], disk)
        first = int(next(l for l in info.splitlines() if l.startswith("First sector")).split()[2])
        last = int(next(l for l in info.splitlines() if l.startswith("Last sector")).split()[2])
        geo[p["label"]] = (first, last - first + 1)

    for p in lay["partitions"]:
        first, nsec = geo[p["label"]]
        size_mib = nsec * 512 >> 20
        img = os.path.join(stage, p["label"] + ".img")
        fs = p.get("fs", "none")
        if p["label"] == "onemind-esp":
            fat_image(img, size_mib, "ONEMIND-ESP", esp_volid(lay), files)
        elif fs == "vfat":
            fat_image(img, size_mib, p.get("fs_label", p["label"][-6:].upper()), files=boot_files.get(p["label"]))
        elif p["label"] == rescue.PART and secure:
            fat_image(img, size_mib, rescue.FS_LABEL, files=rescue_files)
        elif p["label"] == "onemind-system-a":
            img = a.system
        elif p["label"] == "onemind-data" and (getattr(a, "data_fs", None) or fs) == "luks2":
            continue  # blank on purpose: the box formats it as LUKS2 on first boot, with keys only it has
        elif p["label"] == "onemind-data":
            datafs = os.path.join(a.work, "datafs")
            shutil.rmtree(datafs, ignore_errors=True)
            for d in ("onemind", "rauc", "k3s", "state/var-tmp"):
                os.makedirs(os.path.join(datafs, d))
            if os.path.exists(img):
                os.remove(img)
            run("mke2fs", "-q", "-t", "ext4", "-L", "onemind-data", "-E", "root_owner=0:0", "-d", datafs, img, f"{size_mib}M")
        else:
            continue  # bios (written below), system-b (filled by the first update), recovery on GRUB (empty, B2.3)
        if os.path.getsize(img) > nsec * 512:
            sys.exit(f"ERROR: {img} is larger than partition {p['label']}")
        sparse_copy(img, disk, first * 512)
        if img != a.system:
            os.remove(img)
    if board["route"] == "grub-bios":
        bios = next(p for p in lay["partitions"] if p["type"] == "bios")
        first, nsec = geo[bios["label"]]
        install_bios_boot(disk, stage, first, nsec)
    print(out("sgdisk", "-p", disk))
    log(f"disk {disk} ({lay['disk_size']}) for board {board['name']}")


# ------------------------------------------------------------------ bundle
DATA_FORMAT_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "rootfs", "layers", "base", "usr", "lib", "onemind", "data-format")


def data_format():
    """The newest data disk format the image reads (#1117): ONEMIND_DATA_FORMAT in the image's data-format file."""
    with open(DATA_FORMAT_FILE) as source:
        m = re.search(r"(?m)^ONEMIND_DATA_FORMAT=([0-9]+)$", source.read())
    if not m:
        sys.exit(f"ERROR: {DATA_FORMAT_FILE} has no ONEMIND_DATA_FORMAT=<n> line")
    return int(m.group(1))


def bundle_meta():
    """RAUC custom metadata ([meta.<label>]): rauc-pre-install on the box reads data-format and refuses a bundle
    that could not read the box's data disk (#1117). A bundle without it is from before #1117: format 1 (ext4)."""
    return f"\n[meta.onemind]\ndata-format={data_format()}\n"


def bundle_manifest(board, version, fmt, efi=False):
    # A bundle that carries signed UKIs is a UKI-route bundle and says so in its compatible (route_compatible).
    m = (f"[update]\ncompatible={route_compatible(board, 'efi' if efi else 'grub')}\nversion={version}\n\n"
         f"[bundle]\nformat={fmt}\n\n[image.rootfs]\nfilename=rootfs.ext4\n")
    if efi:   # the slot's signed UKIs, written to the target's boot partition (system.conf: [slot.efi.N] parent=rootfs.N)
        m += "\n[image.efi]\nfilename=efi.vfat\n"
    return m + bundle_meta()


def x86_slot_limit_mib(board, label, installed_mib):
    """An installed machine keeps its original slots when updated (#2080)."""
    layout = board["layout_data"]
    slot_a = mib(part(layout, f"{label}-a")["size"])
    slot_b = mib(part(layout, f"{label}-b")["size"])
    return min(installed_mib, slot_a, slot_b)


def check_bundle_image(path, filename, limit_mib):
    size = os.path.getsize(path)  # logical length, including sparse blocks RAUC writes to the slot
    limit = limit_mib << 20
    if size > limit:
        sys.exit(f"ERROR: {filename}: {size} bytes exceeds the x86 update slot limit of {limit} bytes")
    log(f"{filename}: {size} bytes of {limit} bytes available in the x86 update slot")


def cmd_bundle(a):
    board = load_board(a.board)
    if getattr(a, "dev_channel", False):
        board = lab_board(board)
    sb_key, sb_cert, work = getattr(a, "sb_key", None), getattr(a, "sb_cert", None), getattr(a, "work", None)
    uki_dir = getattr(a, "uki_dir", None)
    if uki_dir and (sb_key or sb_cert):
        sys.exit("ERROR: --uki-dir takes UKIs signed elsewhere; it never comes with --sb-key/--sb-cert")
    efi = bool(sb_key or sb_cert or uki_dir)
    if efi and not uki_dir and not (sb_key and sb_cert and work):
        sys.exit("ERROR: a Secure Boot bundle needs --sb-key, --sb-cert and --work (the tree its kernel comes from)")
    if efi and getattr(a, "dev_channel", False):
        sys.exit("ERROR: dev updates do not ship a Secure Boot trust chain")
    # The bundle's route must be the route of the root it carries: a UKI bundle whose root expects GRUB (or the
    # reverse) would pass RAUC's compatible check on the wrong boxes. With --work the tree tells which route it is.
    if work and os.path.exists(os.path.join(work, "tree", "etc", "rauc", "system.conf")):
        tree_boot = tree_bootloader(os.path.join(work, "tree"))
        if (tree_boot == "efi") != efi:
            sys.exit(f"ERROR: the tree in {work} is built for the {tree_boot} backend, but this bundle is a "
                     f"{'signed-UKI' if efi else 'GRUB'}-route bundle (give --sb-key/--sb-cert exactly for an efi tree)")
    stock_x86 = board["name"] == "x86_64-efi"
    if stock_x86:
        # The stock installer shipped 10 GiB system slots. A larger layout for new disks cannot raise this ceiling.
        root_limit = x86_slot_limit_mib(board, "onemind-system", 10 * 1024)
        check_bundle_image(a.system, "rootfs.ext4", root_limit)
    d = tempfile.mkdtemp(prefix="bundle-", dir=os.path.dirname(os.path.abspath(a.out)))
    try:
        link_or_copy(a.system, os.path.join(d, "rootfs.ext4"))
        if efi:
            # Signed at build time, never on the box (the box does not hold the key; os/secureboot/README.md).
            # --uki-dir: signed in the secureboot-sign job of the security nightly (sbrelease.py sign-ukis).
            stage = os.path.join(d, "uki")
            os.makedirs(stage)
            files = presigned_ukis(uki_dir) if uki_dir else build_ukis(board, os.path.join(work, "tree"), stage, sb_key, sb_cert)
            boot_limit = (x86_slot_limit_mib(board, "onemind-boot", 512) if stock_x86
                          else mib(part(board["layout_data"], "onemind-boot-a")["size"]))
            size = efi_vfat_mib(sum(os.path.getsize(f) for f in files.values()), boot_limit)
            boot_image = os.path.join(d, "efi.vfat")
            fat_image(boot_image, size, "ONEMIND-UKI", files=files)
            if stock_x86:
                check_bundle_image(boot_image, "efi.vfat", boot_limit)
            shutil.rmtree(stage)
        with open(os.path.join(d, "manifest.raucm"), "w") as manifest:
            manifest.write(bundle_manifest(board, a.version, a.format, efi))
        if os.path.exists(a.out):
            os.remove(a.out)
        run("rauc", "bundle", f"--cert={a.cert}", f"--key={a.key}", d, a.out, stdout=subprocess.DEVNULL)
    finally:
        shutil.rmtree(d)


def same_fs(p, d):
    return os.stat(p).st_dev == os.stat(d).st_dev


def link_or_copy(src, dst):
    """Hard-link src to dst when the kernel allows it, else copy. st_dev can match across a container's bind
    mounts while link(2) still answers EXDEV (security nightly bundle job, 2026-12-07), so try, don't predict."""
    if same_fs(src, os.path.dirname(dst) or "."):
        try:
            os.link(src, dst)
            return
        except OSError as e:
            if e.errno not in (errno.EXDEV, errno.EPERM, errno.EMLINK):
                raise
    shutil.copyfile(src, dst)


# ------------------------------------------------------------------ image
def cmd_image(a):
    if getattr(a, "dev_channel_root", None) and any(
            getattr(a, key, None) for key in ("cert", "key", "sb_key", "sb_cert")):
        sys.exit("ERROR: a dev channel image takes public trust only")
    os.makedirs(a.out_dir, exist_ok=True)
    sb = dict(sb_key=getattr(a, "sb_key", None), sb_cert=getattr(a, "sb_cert", None))
    if sb["sb_key"] or sb["sb_cert"]:
        a.boot = "efi"     # a Secure Boot image picks its slot with RAUC's efi backend
        sb["work"] = a.work
    cmd_tree(a)
    system = os.path.join(a.work, "system.ext4")
    cmd_ext4(argparse.Namespace(work=a.work, out=system, size_mib=None))
    disk = os.path.join(a.out_dir, f"onemind-{a.board}-{a.version}.img")
    cmd_disk(argparse.Namespace(board=a.board, work=a.work, system=system, out=disk,
                                sb_key=sb["sb_key"], sb_cert=sb["sb_cert"]))
    outs = [disk]
    if a.cert and a.key:
        bundle = os.path.join(a.out_dir, f"onemind-{a.board}-{a.version}.raucb")
        cmd_bundle(argparse.Namespace(board=a.board, system=system, version=a.version, cert=a.cert,
                                      key=a.key, out=bundle, format="verity", **dict(sb, work=a.work)))
        outs.append(bundle)
        # A second bundle one version later, signed by the same throwaway CA, so a founder kit
        # (LT-DO-01, LT-X86-01) can run a real A -> B update on the image it just flashed.
        nxt = f"{a.version}-next"
        osr = os.path.join(a.work, "tree", "usr/lib/os-release")
        txt = open(osr).read().replace(f'ONEMIND_VERSION="{a.version}"', f'ONEMIND_VERSION="{nxt}"')
        open(osr, "w").write(txt)
        cmd_ext4(argparse.Namespace(work=a.work, out=system, size_mib=None))
        nbundle = os.path.join(a.out_dir, f"onemind-{a.board}-{nxt}.raucb")
        cmd_bundle(argparse.Namespace(board=a.board, system=system, version=nxt, cert=a.cert,
                                      key=a.key, out=nbundle, format="verity", **dict(sb, work=a.work)))
        outs.append(nbundle)
    shutil.copyfile(os.path.join(a.work, "tree", "usr/lib/onemind/packages.txt"),
                    os.path.join(a.out_dir, f"onemind-{a.board}-{a.version}.packages.txt"))
    with open(os.path.join(a.out_dir, "SHA256SUMS"), "a") as f:
        for o in outs:
            h = hashlib.sha256()
            with open(o, "rb") as s:
                for buf in iter(lambda: s.read(CHUNK), b""):
                    h.update(buf)
            f.write(f"{h.hexdigest()}  {os.path.basename(o)}\n")
    os.remove(system)
    log("done: " + ", ".join(os.path.basename(o) for o in outs))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    t = sp.add_parser("tree"); t.set_defaults(fn=cmd_tree)
    e = sp.add_parser("ext4"); e.set_defaults(fn=cmd_ext4)
    d = sp.add_parser("disk"); d.set_defaults(fn=cmd_disk)
    b = sp.add_parser("bundle"); b.set_defaults(fn=cmd_bundle)
    i = sp.add_parser("image"); i.set_defaults(fn=cmd_image)
    u = sp.add_parser("ukis"); u.set_defaults(fn=cmd_ukis)
    u.add_argument("--board", required=True); u.add_argument("--work", required=True)
    u.add_argument("--out-dir", required=True)
    for p in (t, i):
        p.add_argument("--board", required=True); p.add_argument("--rootfs", required=True)
        p.add_argument("--work", required=True); p.add_argument("--version", required=True)
        p.add_argument("--keyring", required=True); p.add_argument("--overlay", action="append")
        p.add_argument("--dev-channel-root", help="public lab-only TUF root (x86_64-efi only)")
        p.add_argument("--boot", choices=BOOT_ROUTES, help="RAUC backend: grub (default) or efi (Secure Boot image)")
    e.add_argument("--work", required=True); e.add_argument("--out", required=True)
    e.add_argument("--size-mib", type=int)
    d.add_argument("--board", required=True); d.add_argument("--work", required=True)
    d.add_argument("--system", required=True); d.add_argument("--out", required=True)
    d.add_argument("--data-fs", choices=DATA_FS, help="override the layout's data filesystem (CI: luks2)")
    for p in (b,):
        p.add_argument("--board", required=True); p.add_argument("--system", required=True)
        p.add_argument("--version", required=True); p.add_argument("--out", required=True)
        p.add_argument("--format", default="verity", choices=["verity", "plain"])
    for p in (b, i):
        p.add_argument("--cert", required=p is b); p.add_argument("--key", required=p is b)
    i.add_argument("--out-dir", required=True)
    for p in (d, i, b):   # Secure Boot (S-13): one signed UKI per slot on the disk and in the bundle; a dev image has none
        p.add_argument("--sb-key"); p.add_argument("--sb-cert")
    b.add_argument("--work", help="the assembler work dir whose tree/ the root came from: required for a Secure Boot "
                                  "bundle (its kernel and initrd); with it, the bundle's route must match the tree's")
    b.add_argument("--dev-channel", action="store_true", help="lab-only RAUC compatibility")
    b.add_argument("--uki-dir", help="UKIs already signed with the db key (onemind-A.efi, onemind-B.efi; security "
                                     "nightly job secureboot-sign) instead of --sb-key/--sb-cert")
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
