# SPDX-License-Identifier: Apache-2.0
"""The rescue system on the onemind-recovery partition (Lane S part S-R, rv7 OS-16; os/recovery/rescue/README.md).

A phone has a recovery mode that still starts when the main system does not. This is OneMind's: one signed UKI,
\\EFI\\Linux\\onemind-rescue.efi on the recovery partition, made of the slot image's own Debian kernel and a small
initrd. The initrd holds only Debian programs already in the image (copied with the libraries `ldd` names), the
kernel modules for disks, filesystems, the TPM and keyboards, and the rescue scripts from os/recovery/rescue/.

Run inside the tools container, from assemble.py disk, on a tree built with --boot efi. Nothing here runs on a box.
The initrd is built from the tree itself, so its RAUC, keyring and kernel are the image's own: a bundle the image
trusts is a bundle the rescue system trusts.

Deliberately left out: the TPM libraries (libtss2-*), systemd-cryptsetup and cryptsetup's TPM token plugin. The
rescue system never unlocks /data with the TPM; it seals PCR 7 at start and asks for the recovery key instead.
"""
import os, re, shutil, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uki  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), "recovery", "rescue")
PART = "onemind-recovery"      # its GPT name (layout.yaml); the FAT on it is labelled FS_LABEL
FS_LABEL = "RESCUE"            # os/rauc/onemind-efi-entries adds the firmware entry only when it sees this label
ENTRY = "Rescue"               # the firmware boot entry's label (never A or B: RAUC finds slots by those)
UKI_PATH = f"{uki.UKI_DIR}/onemind-rescue.efi"
WORK = "tmp/onemind-rescue"    # inside the tree, removed again before this returns

# Programs, by name; each must be in the tree's /usr/bin or /usr/sbin, or the build stops. Grouped by package.
PROGRAMS = (
    "bash", "cat", "cp", "mv", "rm", "ls", "mkdir", "rmdir", "ln", "touch", "sleep", "sync", "sha256sum", "head",
    "tail", "tr", "cut", "sort", "date", "stat", "readlink", "basename", "dirname", "df", "wc", "uname", "env",
    "chmod", "od", "dd", "tee", "stty", "tty", "timeout", "seq",                                  # coreutils
    "sed", "grep", "mawk", "find", "xargs",                                                       # sed grep mawk findutils
    "mount", "umount", "mountpoint", "lsblk", "blkid", "findmnt", "setsid", "dmesg",               # util-linux, mount
    "kmod",                                                                                        # kmod (modprobe)
    "e2fsck", "fsck.fat", "btrfs", "cryptsetup", "smartctl",                                       # disk checks, unlock
    "efibootmgr", "rauc", "dbus-daemon",                                                           # firmware, updates
)
# Names the scripts call that are links to a program above (link -> target, both in /usr/bin).
LINKS = {"sh": "bash", "awk": "mawk", "modprobe": "kmod", "insmod": "kmod", "lsmod": "kmod"}
# Kernel modules with their dependencies. A module this kernel has built in, or lacks, is skipped (logged). The
# initrd also loads every module it holds that matches the hardware (modalias), so this list is what may be needed.
MODULES = (
    "ahci", "nvme", "virtio_pci", "virtio_blk", "virtio_scsi", "sd_mod", "sr_mod", "usb_storage", "uas",     # disks
    "xhci_pci", "ehci_pci", "ohci_pci", "mmc_block", "sdhci_pci",
    "usbhid", "hid_generic", "atkbd", "i8042",                                                              # keyboards
    "ext4", "vfat", "nls_cp437", "nls_iso8859_1", "nls_ascii", "btrfs", "squashfs", "loop", "efivarfs",     # filesystems
    "crc32c_generic", "crc32c_intel", "xxhash_generic", "blake2b_generic",
    "dm_mod", "dm_crypt", "dm_verity", "xts", "aesni_intel", "af_alg", "algif_skcipher", "algif_hash",       # LUKS, verity
    "tpm_tis", "tpm_crb",                                                                                   # PCR 7 seal
)
# Kernel log level 4 like the slots; no root=, no rauc.slot= (the rescue system is not a slot), no splash.
CMDLINE_TAIL = f"panic=10 loglevel=4 {uki.CMDLINE_HARDENING} onemind.rescue=1"


def cmdline(console):
    return f"{console} {CMDLINE_TAIL}"


def find_program(tree, name):
    """The program's path inside the tree (/usr/bin or /usr/sbin). The image is merged-/usr, so /bin is /usr/bin."""
    for d in ("usr/bin", "usr/sbin"):
        if os.path.isfile(os.path.join(tree, d, name)):
            return f"/{d}/{name}"
    raise SystemExit(f"ERROR: the rescue system needs {name}, which is not in the image tree ({tree})")


def parse_ldd(text):
    """`ldd` output -> the absolute library paths it names (the vDSO has no file and is skipped)."""
    libs = []
    for line in text.splitlines():
        m = re.search(r"=>\s*(/\S+)", line) or re.match(r"\s*(/\S+)\s+\(0x", line)
        if m and m.group(1) not in libs:
            libs.append(m.group(1))
        elif "=> not found" in line:
            raise SystemExit(f"ERROR: a library of a rescue program is missing: {line.strip()}")
    return libs


def parse_show_depends(text):
    """`modprobe --show-depends` output -> the module files to copy (builtin modules need none)."""
    return [m.group(1) for m in re.finditer(r"^insmod (\S+)", text, re.M)]


def chroot(tree, *cmd, check=True):
    return subprocess.run(["chroot", tree, *cmd], capture_output=True, text=True, check=check)


def copy_in(tree, dest, path):
    """Copy /path from the tree to the same path in dest, following symlinks (the file's bytes land at the name the
    loader or modprobe looks for)."""
    real = chroot(tree, "readlink", "-f", path).stdout.strip() or path
    dst = os.path.join(dest, path.lstrip("/"))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if not os.path.lexists(dst):
        shutil.copy2(os.path.join(tree, real.lstrip("/")), dst)


def skeleton(dest):
    """Empty initrd root: merged-/usr links like the image, and the mount points the init script uses."""
    for d in ("usr/bin", "usr/sbin", "usr/lib", "usr/lib64", "etc", "proc", "sys", "dev", "run", "tmp", "data",
              "boot/efi", "root"):
        os.makedirs(os.path.join(dest, d), exist_ok=True)
    for link, target in (("bin", "usr/bin"), ("sbin", "usr/sbin"), ("lib", "usr/lib"), ("lib64", "usr/lib64")):
        os.symlink(target, os.path.join(dest, link))


def rescue_rauc_conf(text):
    """The image's RAUC system.conf with its data directory in RAM (RAUC refuses to start without it, and /data is
    the owner's: it is only opened for an install the owner confirmed)."""
    if not re.search(r"^data-directory=", text, re.M):
        raise SystemExit("ERROR: the image's RAUC system.conf has no data-directory line")
    return re.sub(r"^data-directory=.*$", "data-directory=/run/onemind-rescue/rauc", text, flags=re.M)


def payload(tree, dest):
    """The rescue scripts and the image's RAUC configuration, keyring and trial-marker handler."""
    def put(src, dst, mode=0o644):
        p = os.path.join(dest, dst)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        shutil.copyfile(src, p)
        os.chmod(p, mode)
    put(os.path.join(SRC, "init"), "init", 0o755)
    put(os.path.join(SRC, "onemind-rescue"), "usr/lib/onemind/onemind-rescue", 0o755)
    put(os.path.join(SRC, "rescue-tpm"), "usr/lib/onemind/rescue-tpm")
    put(os.path.join(SRC, "dbus.conf"), "etc/onemind-rescue/dbus.conf")
    put(os.path.join(tree, "usr/lib/onemind/rauc-pre-install"), "usr/lib/onemind/rauc-pre-install", 0o755)
    put(os.path.join(tree, "etc/rauc/keyring.pem"), "etc/rauc/keyring.pem")
    put(os.path.join(tree, "usr/lib/os-release"), "usr/lib/os-release")
    with open(os.path.join(tree, "etc/rauc/system.conf")) as f:
        conf = rescue_rauc_conf(f.read())
    with open(os.path.join(dest, "etc/rauc/system.conf"), "w") as f:
        f.write(conf)
    for name, text in (("etc/passwd", "root:x:0:0:root:/root:/bin/bash\n"), ("etc/group", "root:x:0:\n")):
        with open(os.path.join(dest, name), "w") as f:
            f.write(text)
    for link, target in LINKS.items():
        os.symlink(target, os.path.join(dest, "usr/bin", link))


def cpio_names(root):
    """Every path under root, relative ("./x"), sorted bytewise: the cpio order does not depend on the build disk."""
    names = ["."]
    for d, dirs, files in os.walk(root):
        rel = os.path.relpath(d, root)
        for n in dirs + files:
            names.append("./" + (n if rel == "." else os.path.join(rel, n)))
    return sorted(names, key=os.fsencode)


def pack(root, out, epoch):
    """root -> zstd newc cpio at out. Same bytes from the same tree: fixed times, sorted names, owner root
    (os/rootfs/repro-check.sh). Runs in the tools container (cpio, zstd), not in the image tree."""
    names = cpio_names(root)
    for n in names:
        os.utime(os.path.join(root, n), (epoch, epoch), follow_symlinks=False)
    with open(out, "wb") as f:
        cpio = subprocess.Popen(["cpio", "--quiet", "-o", "-H", "newc", "-R", "0:0", "--reproducible"], cwd=root,
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        z = subprocess.Popen(["zstd", "-q", "-19", "-T1"], stdin=cpio.stdout, stdout=f)
        cpio.stdout.close()
        cpio.communicate(("\n".join(names) + "\n").encode())
        if cpio.wait() or z.wait():
            raise SystemExit("ERROR: packing the rescue initrd failed (cpio or zstd)")
    return out


def build_initrd(tree, kver, out, epoch):
    """The rescue initrd (zstd cpio) from the tree's own programs and modules, written to out."""
    work = os.path.join(tree, WORK)
    dest = os.path.join(work, "root")
    shutil.rmtree(work, ignore_errors=True)
    try:
        skeleton(dest)
        for name in PROGRAMS:
            prog = find_program(tree, name)
            copy_in(tree, dest, prog)
            for lib in parse_ldd(chroot(tree, "ldd", prog, check=False).stdout):
                copy_in(tree, dest, lib)
        mods = f"/lib/modules/{kver}"
        for m in MODULES:
            r = chroot(tree, "modprobe", f"--set-version={kver}", "--ignore-install", "--show-depends", m, check=False)
            if r.returncode:
                print(f"[rescue] module {m}: not in kernel {kver}, skipped", flush=True)
            for ko in parse_show_depends(r.stdout):
                copy_in(tree, dest, ko)
        for f in ("modules.order", "modules.builtin", "modules.builtin.modinfo"):
            if os.path.exists(os.path.join(tree, mods.lstrip("/"), f)):
                copy_in(tree, dest, f"{mods}/{f}")
        chroot(tree, "depmod", "-b", f"/{WORK}/root", kver)
        payload(tree, dest)
        pack(dest, out, epoch)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return out


def build(board, tree, stage, key, cert, epoch, find_kernel):
    """The signed rescue UKI, as the files of the recovery partition's FAT: {path in the FAT: file}. epoch: the
    build's SOURCE_DATE_EPOCH (None: 0, still reproducible)."""
    epoch = int(epoch or 0)
    kernel, _ = find_kernel(tree)
    kver = os.path.basename(kernel)[len("vmlinuz-"):]
    initrd = build_initrd(tree, kver, os.path.join(stage, "rescue-initrd.img"), epoch)
    osrel = os.path.join(stage, "rescue-os-release")
    with open(os.path.join(tree, "usr/lib/os-release")) as f:
        lines = [l for l in f.read().splitlines() if not l.startswith(("PRETTY_NAME=", "VARIANT=", "VARIANT_ID="))]
    with open(osrel, "w") as f:
        f.write("\n".join(lines + ['PRETTY_NAME="OneMind Rescue"', 'VARIANT="Rescue"', 'VARIANT_ID=rescue']) + "\n")
    out = os.path.join(stage, "onemind-rescue.efi")
    uki.build_uki(kernel, initrd, cmdline(board["console"]), osrel, out, key, cert)
    return {UKI_PATH: out}
