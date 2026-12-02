#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Trial VM images (Lane L1): turn an assembled board image into the formats a person double-clicks.

  arm64-efi  -> UTM bundle (.utm, zipped) for Apple-silicon Macs, plus the qcow2
  x86_64-efi -> OVA (VirtualBox, VMware) and VHDX (Hyper-V), plus the qcow2

Input is the board's CI artifact folder (onemind-*.img.xz or a qcow2/img, plus SHA256SUMS). The source is
checked against SHA256SUMS when it lists it. Output goes to --out with its own SHA256SUMS-trial. These are
DEVELOPMENT images with throwaway keys; nothing here signs or publishes (no release step, no real key).

The OVA and the UTM config.plist are UNVERIFIED on the real programs until Zeus imports them once; the
qcow2 and VHDX are plain qemu-img output. Run: trial-images.py --board x86_64-efi --src DIR --out DIR
"""
import argparse
import glob
import hashlib
import io
import os
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import uuid
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
OVF_TEMPLATE = os.path.join(HERE, "ova.ovf.in")

# board -> trial formats. The qcow2 comes first: later formats and the UTM disk reuse it.
PLAN = {
    "arm64-efi": ["qcow2", "utm"],
    "x86_64-efi": ["qcow2", "vhdx", "ova"],
}
# VM sizing the docs promise (L2): 4 GiB RAM, 2 cores, 40 GB disk. The disk grows on its own at first boot.
CPUS = 2
MEMORY_MIB = 4096


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_sums(path):
    """SHA256SUMS text -> {file name: hex digest} (sha256sum format, text or binary marker)."""
    out = {}
    if not os.path.isfile(path):
        return out
    with open(path) as f:
        for line in f:
            m = re.match(r"^([0-9a-f]{64}) [ *](.+)$", line.rstrip("\n"))
            if m:
                out[m.group(2)] = m.group(1)
    return out


def write_sums(out_dir, names, sums_name="SHA256SUMS-trial"):
    lines = [f"{sha256_file(os.path.join(out_dir, n))}  {n}\n" for n in sorted(names)]
    with open(os.path.join(out_dir, sums_name), "w") as f:
        f.writelines(lines)
    return lines


def plan(board):
    if board not in PLAN:
        raise SystemExit(f"no trial image for board {board!r}; known: {', '.join(sorted(PLAN))}")
    return list(PLAN[board])


def default_run(cmd):
    subprocess.run(cmd, check=True)


def find_source(src):
    """Pick the source disk in a CI artifact folder: a raw .img, else .img.xz, else a qcow2."""
    for pat in ("onemind-*.img", "onemind-*.img.xz", "onemind-*.qcow2"):
        hits = sorted(glob.glob(os.path.join(src, pat)))
        if hits:
            return hits[0]
    raise SystemExit(f"no onemind-*.img, .img.xz or .qcow2 in {src}")


def verify_source(src_file, sums):
    want = sums.get(os.path.basename(src_file))
    if want is None:
        return False
    got = sha256_file(src_file)
    if got != want:
        raise SystemExit(f"{os.path.basename(src_file)}: sha256 {got} does not match SHA256SUMS {want}")
    return True


def decompress(src_file, dst):
    """xz -> raw file. The xz tool when present (threads), else Python's lzma. Zero runs stay sparse."""
    if shutil.which("xz"):
        with open(dst, "wb") as o:
            subprocess.run(["xz", "-dc", "-T0", src_file], check=True, stdout=o)
        return
    import lzma
    with lzma.open(src_file, "rb") as i, open(dst, "wb") as o:
        for chunk in iter(lambda: i.read(1 << 22), b""):
            if chunk.count(0) == len(chunk):
                o.seek(len(chunk), os.SEEK_CUR)
            else:
                o.write(chunk)
        o.truncate()


def to_raw(src_file, work):
    """The raw disk qemu-img converts from (a raw .img is used in place; a qcow2 is read directly)."""
    if src_file.endswith(".img.xz"):
        raw = os.path.join(work, os.path.basename(src_file)[:-3])
        decompress(src_file, raw)
        return raw
    return src_file


def qemu_convert(src_file, dst, fmt, run, extra=()):
    src_fmt = "qcow2" if src_file.endswith(".qcow2") else "raw"
    run(["qemu-img", "convert", "-f", src_fmt, "-O", fmt, *extra, src_file, dst])


def virtual_size(src_file, run_json=None):
    """Virtual disk bytes. Raw: the file size; otherwise ask qemu-img."""
    if src_file.endswith(".img"):
        return os.path.getsize(src_file)
    if run_json is None:
        import json
        out = subprocess.run(["qemu-img", "info", "--output=json", src_file], check=True, capture_output=True, text=True).stdout
        return int(json.loads(out)["virtual-size"])
    return run_json(src_file)


def ovf_text(name, capacity, template=OVF_TEMPLATE):
    """The vm board's OVF 1.0 descriptor, with the UEFI firmware flag VMware reads (these boards need UEFI)."""
    with open(template) as f:
        t = f.read()
    t = t.replace("@NAME@", name).replace("@CAPACITY@", str(capacity))
    t = t.replace('<Envelope xmlns="http://schemas.dmtf.org/ovf/envelope/1"',
                  '<Envelope xmlns="http://schemas.dmtf.org/ovf/envelope/1" xmlns:vmw="http://www.vmware.com/schema/ovf"', 1)
    t = t.replace("4 vCPU, 4 GiB RAM", f"{CPUS} vCPU, {MEMORY_MIB // 1024} GiB RAM")
    t = t.replace("<rasd:ElementName>4 virtual CPUs</rasd:ElementName>", f"<rasd:ElementName>{CPUS} virtual CPUs</rasd:ElementName>")
    t = t.replace("<rasd:VirtualQuantity>4</rasd:VirtualQuantity>", f"<rasd:VirtualQuantity>{CPUS}</rasd:VirtualQuantity>")
    t = t.replace("    </VirtualHardwareSection>",
                  '      <vmw:Config ovf:required="false" vmw:key="firmware" vmw:value="efi"/>\n    </VirtualHardwareSection>', 1)
    return t


def build_ova(out_dir, name, vmdk, capacity):
    """OVA = tar with the OVF descriptor first (DMTF DSP0243), then the streamOptimized VMDK."""
    ova = os.path.join(out_dir, f"{name}.ova")
    data = ovf_text(name, capacity).encode()
    with tarfile.open(ova, "w", format=tarfile.USTAR_FORMAT) as tar:
        info = tarfile.TarInfo(f"{name}.ovf")
        info.size = len(data)
        info.mtime = 0
        tar.addfile(info, io.BytesIO(data))
        tar.add(vmdk, arcname=f"{name}.vmdk", filter=_zero_mtime)
    return ova


def _zero_mtime(ti):
    ti.mtime = 0
    ti.uid = ti.gid = 0
    ti.uname = ti.gname = ""
    return ti


def utm_config(name, disk_file, machine_uuid=None):
    """UTM 4.x config.plist for an arm64 UEFI VM with one VirtIO disk. UNVERIFIED in UTM itself."""
    return {
        "ConfigurationVersion": 4,
        "Information": {"Name": name, "UUID": machine_uuid or str(uuid.uuid4()).upper(),
                        "Notes": "OneMind OS trial box (development image, throwaway keys). Not for production."},
        "System": {"Architecture": "aarch64", "Target": "virt", "CPUCount": CPUS, "MemorySize": MEMORY_MIB,
                   "Boot": {"UEFIBoot": True, "OperatingSystem": "Linux"}},
        "QEMU": {"UEFIBoot": True, "Hypervisor": True, "RNGDevice": True, "TPMDevice": False, "BalloonDevice": False},
        "Drive": [{"ImageName": disk_file, "ImageType": "Disk", "Interface": "VirtIO", "Removable": False}],
        "Network": [{"Mode": "Shared", "Hardware": "virtio-net-pci"}],
        "Display": [{"Hardware": "virtio-gpu-pci"}],
        "Input": {"UsbBusSupport": "3.0", "UsbSharing": False},
        "Serial": [{"Mode": "Terminal", "Target": "Auto", "Terminal": {}}],
        "Sound": [],
    }


def build_utm(out_dir, name, qcow2):
    """<name>.utm.zip holding <name>.utm/{config.plist, Data/<disk>.qcow2} (double-click opens it in UTM)."""
    disk = f"{name}.qcow2"
    zpath = os.path.join(out_dir, f"{name}.utm.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
        z.writestr(f"{name}.utm/config.plist", plistlib.dumps(utm_config(name, disk)))
        z.write(qcow2, f"{name}.utm/Data/{disk}")
    return zpath


ESP_TYPE_GUID = uuid.UUID("C12A7328-F81F-11D2-BA4B-00A0C93EC93B").bytes_le


def esp_offset(raw_path):
    """Byte offset of the EFI System Partition in a raw disk with a GPT, else None (first entry of the ESP type)."""
    with open(raw_path, "rb") as f:
        f.seek(512)
        hdr = f.read(92)
        if len(hdr) < 92 or hdr[:8] != b"EFI PART":
            return None
        entries_lba, count, size = struct.unpack("<QII", hdr[72:88])
        f.seek(entries_lba * 512)
        for _ in range(min(count, 256)):
            e = f.read(size)
            if len(e) < 40:
                break
            if e[:16] == ESP_TYPE_GUID:
                return struct.unpack("<Q", e[32:40])[0] * 512
    return None


def with_trial_line(text):
    """onemind.conf text with exactly one `trial = yes` line (an existing trial line is replaced)."""
    keep = [ln for ln in (text or "").splitlines() if not re.match(r"^\s*#?\s*trial\s*=", ln)]
    return "\n".join(keep + ["trial = yes"]) + "\n"


def default_mtype(img):
    r = subprocess.run(["mtype", "-i", img, "::onemind.conf"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def stamp_trial_conf(raw_path, run=default_run, which=shutil.which, mtype=default_mtype):
    """Write `trial = yes` into onemind.conf on the image's ESP, so the box marks itself as a trial box at first boot
    (onemind-firstboot reads it, L3). Needs mtools (mcopy, mtype); without them, or on a disk with no GPT ESP, it does
    nothing and says so: the startup flag onemind.trial=1 still works (docs/learning/trial-box.md). Returns a status line."""
    if not (which("mcopy") and which("mtype")):
        return "not stamped: mtools (mcopy, mtype) not found; add onemind.trial=1 to the kernel command line instead"
    off = esp_offset(raw_path)
    if off is None:
        return "not stamped: no GPT EFI System Partition in the source disk"
    img = f"{raw_path}@@{off}"
    text = with_trial_line(mtype(img))
    with tempfile.NamedTemporaryFile("w", suffix=".conf", delete=False) as t:
        t.write(text)
    try:
        run(["mcopy", "-o", "-i", img, t.name, "::onemind.conf"])
    finally:
        os.unlink(t.name)
    return "stamped: trial = yes in onemind.conf on the ESP"


def have_mtools(which=shutil.which):
    return bool(which("mcopy") and which("mtype"))


def sparse_copy(src, dst):
    """Copy a raw disk keeping its holes where cp can (GNU cp on Linux CI), so a 32 GB image does not grow to 32 GB."""
    if sys.platform.startswith("linux") and shutil.which("cp"):
        subprocess.run(["cp", "--sparse=always", src, dst], check=True)
    else:
        shutil.copyfile(src, dst)


def build(board, src, out, run=default_run, run_json=None, stamp=stamp_trial_conf, can_stamp=None):
    formats = plan(board)
    os.makedirs(out, exist_ok=True)
    src_file = find_source(src)
    verified = verify_source(src_file, read_sums(os.path.join(src, "SHA256SUMS")))
    base = re.sub(r"\.(img(\.xz)?|qcow2)$", "", os.path.basename(src_file))
    made = []
    work = os.path.join(out, ".work")
    os.makedirs(work, exist_ok=True)
    try:
        raw = to_raw(src_file, work)
        if can_stamp is None:
            can_stamp = have_mtools()
        if not can_stamp:
            trial_flag = stamp_trial_conf(raw, which=lambda _name: None)  # the "not stamped, here is why" line
        else:
            if raw == src_file:  # never touch the CI artifact: stamp a copy (a qcow2 is read as a plain disk first)
                own = os.path.join(work, "disk.raw")
                if src_file.endswith(".qcow2"):
                    run(["qemu-img", "convert", "-f", "qcow2", "-O", "raw", src_file, own])
                else:
                    sparse_copy(src_file, own)
                raw = own
            trial_flag = stamp(raw)
        qcow2 = os.path.join(out, f"{base}.qcow2")
        if "qcow2" in formats:
            if src_file.endswith(".qcow2") and raw == src_file:  # unstamped qcow2 source: copy as is
                shutil.copyfile(src_file, qcow2)
            else:
                qemu_convert(raw, qcow2, "qcow2", run, ("-c",))
            made.append(os.path.basename(qcow2))
        for fmt in formats:
            if fmt == "vhdx":  # dynamic (grows), which Hyper-V accepts; fixed would write the whole disk
                dst = os.path.join(out, f"{base}.vhdx")
                qemu_convert(raw, dst, "vhdx", run, ("-o", "subformat=dynamic"))
                made.append(os.path.basename(dst))
            elif fmt == "ova":
                vmdk = os.path.join(work, f"{base}.vmdk")
                qemu_convert(raw, vmdk, "vmdk", run, ("-o", "subformat=streamOptimized"))
                build_ova(out, base, vmdk, virtual_size(raw, run_json))
                made.append(f"{base}.ova")
            elif fmt == "utm":
                made.append(os.path.basename(build_utm(out, base, qcow2)))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    lines = write_sums(out, made)
    return {"board": board, "source": os.path.basename(src_file), "source_verified": verified, "files": made, "sums": lines,
            "trial_flag": trial_flag}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--board", required=True, choices=sorted(PLAN))
    ap.add_argument("--src", required=True, help="folder with the board's image artifact")
    ap.add_argument("--out", required=True, help="folder for the trial files")
    a = ap.parse_args(argv)
    r = build(a.board, a.src, a.out)
    print(f"trial flag: {r['trial_flag']}")
    print(f"{r['board']}: {len(r['files'])} files from {r['source']} (source checked against SHA256SUMS: {r['source_verified']})")
    sys.stdout.writelines(r["sums"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
