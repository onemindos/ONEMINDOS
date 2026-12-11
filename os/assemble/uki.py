# SPDX-License-Identifier: Apache-2.0
"""Secure Boot helpers for the OneMind image (S-13, first slice): signed unified kernel images (UKI).

A UKI is one EFI program that holds the kernel, the initrd and the kernel command line. Signing that one file
means the firmware checks the command line too, so nobody at the boot menu can add `init=/bin/sh`. The
firmware (UEFI Secure Boot) only runs files signed by a key in its `db` list.

This module only builds and signs. It never creates real keys: the real signing key is made at the founder's
signing ceremony (os/secureboot/README.md). `make_test_keys` makes throwaway keys for the QEMU test.
Tools (in the tools container): systemd-ukify, systemd-boot-efi (the stub), sbsigntool, openssl,
python3-virt-firmware.
"""
import os, re, struct, subprocess

STUB = "/usr/lib/systemd/boot/efi/linuxx64.efi.stub"
# Same words as CMDLINE in grub.cfg.in (test/unit/test_uki.py keeps them equal). In a UKI the command line is
# signed, so it also names the slot and the root partition instead of leaving them to GRUB.
CMDLINE_TAIL = "panic=10 rootwait ro loglevel=4 splash plymouth.ignore-serial-consoles"
UKI_DIR = "EFI/Linux"


# Anti-downgrade (#148 slice 2, lab finding E1, SB-3/SB-4). Every UKI names its release in its signed command line
# (onemind.version=), and the health gate refuses to commit when that is not the root's ONEMIND_VERSION, so an older
# UKI, validly signed by the same key, never commits against a newer root (os/gate/onemind-health-gate).
VERSION_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+~-]{0,63}")
# The ESP's fallback file (what the firmware starts with no boot entries: a new box, a firmware reset, a firmware
# auto-entry) is a recovery-only UKI: no rauc.slot=, so it can never commit or reject a slot. The gate only lets it
# restart into the slot entries that onemind-efi-entries recreates.
RECOVERY_FLAG = "onemind.recovery=1"
# SBAT (UEFI shim's "Secure Boot Advanced Targeting"): a generation number per component inside the signed file.
# Bump SBAT_GENERATION when a signed UKI must be revoked as a class (a kernel or initrd security hole): a loader that
# enforces SBAT (shim, or systemd-boot with an SbatLevel policy) then refuses every UKI with a lower generation without
# a dbx entry per file. The firmware itself does not read SBAT, so on today's shim-less route the generation is the
# revocation record and the gate's version match is the enforcement (os/secureboot/README.md).
SBAT_GENERATION = 1
SBAT_HEADER = "sbat,1,SBAT Version,sbat,1,https://github.com/rhboot/shim/blob/main/SBAT.md"
SBAT_UKI = "uki,1,UKI,uki,1,https://uapi-group.org/specifications/specs/unified_kernel_image/"


def uki_name(slot):
    return f"onemind-{slot}.efi"


def check_version(version):
    if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
        raise ValueError(f"release version must be one command-line word (letters, digits, ._+~-): {version!r}")
    return version


def cmdline(console, partuuid, slot, version):
    if slot not in ("A", "B"):
        raise ValueError(f"slot must be A or B: {slot!r}")
    return (f"{console} {CMDLINE_TAIL} root=PARTUUID={partuuid} rauc.slot={slot} "
            f"onemind.version={check_version(version)}")


def recovery_cmdline(console, partuuid, version):
    """The fallback UKI's command line: slot A's root (the only root a new disk has), the recovery flag and the
    release, and no rauc.slot=, so RAUC and the gate never take it for a slot."""
    return f"{console} {CMDLINE_TAIL} root=PARTUUID={partuuid} {RECOVERY_FLAG} onemind.version={check_version(version)}"


def sbat(version, generation=SBAT_GENERATION):
    """The .sbat text ukify writes into a UKI: the SBAT header, the UKI line ukify adds by default, and OneMind's
    own line (component onemind, its generation, and the release as the human-readable version)."""
    return (f"{SBAT_HEADER}\n{SBAT_UKI}\n"
            f"onemind,{int(generation)},OneMind OS,onemind,{check_version(version)},https://github.com/onemindos/ONEMINDOS\n")


def sbat_generation(text, component="onemind"):
    """The generation of `component` in an .sbat text, or None."""
    for line in text.splitlines():
        f = line.split(",")
        if len(f) >= 2 and f[0] == component and f[1].isdigit():
            return int(f[1])
    return None


def pe_section(path, name):
    """The raw bytes of one section (".sbat", ".cmdline", ".osrel") of a PE/EFI file, or None."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:2] != b"MZ":
        raise ValueError(f"{path} is not a PE file")
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe:pe + 4] != b"PE\0\0":
        raise ValueError(f"{path} is not a PE file")
    count, opt = struct.unpack_from("<H", data, pe + 6)[0], struct.unpack_from("<H", data, pe + 20)[0]
    sec = pe + 24 + opt
    for i in range(count):
        o = sec + 40 * i
        n = data[o:o + 8].rstrip(b"\0").decode("ascii", "replace")
        vsize, _, rsize, rptr = struct.unpack_from("<IIII", data, o + 8)
        if n == name:
            return data[rptr:rptr + (min(vsize, rsize) if vsize else rsize)]
    return None


def need_files(*paths):
    for p in paths:
        if not p or not os.path.isfile(p):
            raise SystemExit(f"ERROR: Secure Boot signing needs the file {p!r}")


def run(cmd):
    print("[uki] $ " + " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], check=True)


def ukify_cmd(kernel, initrd, cmd, osrel, out, key, cert, stub=STUB, sbat_text=None):
    """The ukify command that builds and signs one UKI (sbsign does the signing), with an SBAT section if given."""
    c = ["ukify", "build", f"--linux={kernel}", f"--initrd={initrd}", f"--cmdline={cmd}",
         f"--os-release=@{osrel}", f"--stub={stub}", "--signtool=sbsign",
         f"--secureboot-private-key={key}", f"--secureboot-certificate={cert}", f"--output={out}"]
    if sbat_text:
        c.insert(-1, f"--sbat={sbat_text}")
    return c


def build_uki(kernel, initrd, cmd, osrel, out, key, cert, stub=STUB, sbat_text=None):
    need_files(kernel, initrd, osrel, key, cert, stub)
    run(ukify_cmd(kernel, initrd, cmd, osrel, out, key, cert, stub, sbat_text))
    return out


def sbsign_cmd(src, dst, key, cert):
    return ["sbsign", "--key", key, "--cert", cert, "--output", dst, src]


def sign_efi(src, dst, key, cert):
    """Sign a plain EFI program (the GRUB binary) with the db key."""
    need_files(src, key, cert)
    run(sbsign_cmd(src, dst, key, cert))
    return dst


def make_test_keys(d):
    """Throwaway PK, KEK and db (RSA 2048, one day). TEST ONLY: the QEMU test makes them inside its own work
    directory and they die with it."""
    os.makedirs(d, exist_ok=True)
    for n in ("PK", "KEK", "db"):
        run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-sha256",
             "-keyout", os.path.join(d, f"{n}.key"), "-out", os.path.join(d, f"{n}.crt"),
             "-subj", f"/O=OneMind TEST (throwaway)/CN=test-{n}"])
    return {n: (os.path.join(d, f"{n}.key"), os.path.join(d, f"{n}.crt")) for n in ("PK", "KEK", "db")}


def enroll_cmd(vars_in, vars_out, keys_dir, owner="6e0a8b0e-0000-4a00-8000-0000000000ee"):
    """virt-fw-vars command that writes a copy of the firmware variable store with our PK, KEK and db enrolled
    and Secure Boot on (no Microsoft keys: this box trusts only the owner)."""
    c = lambda n: os.path.join(keys_dir, f"{n}.crt")
    return ["virt-fw-vars", "--input", vars_in, "--output", vars_out, "--set-pk", owner, c("PK"),
            "--add-kek", owner, c("KEK"), "--add-db", owner, c("db"), "--secure-boot"]


def enroll(vars_in, vars_out, keys_dir):
    run(enroll_cmd(vars_in, vars_out, keys_dir))
    return vars_out
