# SPDX-License-Identifier: Apache-2.0
"""Secure Boot key enrolment for the OneMind USB installer (Lane S part S-F, D-019; README.md "Secure Boot").

In plain words: a PC's firmware only runs boot files signed by a key in its `db` list, once Secure Boot is on. Who
may change `db` is decided by `KEK`, and who may change `KEK` by the one platform key `PK`. A firmware with no PK
is in **setup mode**: it accepts new keys without any signature, and Secure Boot is not enforced. The installer
uses that moment to write OneMind's keys:

  1. db  = OneMind's db certificates (they sign the image's UKIs and this stick's UKI) plus the vendor's db
           (Microsoft's, read from the firmware's own `dbDefault`), so graphics cards and other add-in cards whose
           firmware Microsoft signed still start;
  2. KEK = OneMind's KEK plus the vendor's KEK (`KEKDefault`);
  3. dbx = the firmware's own revocation list (`dbxDefault`), when it has one;
  4. PK  = OneMind's PK, LAST: writing PK ends setup mode, so nothing can be written unsigned after it.

Each write is read back and compared. If any write fails or reads back wrong, every variable already written is put
back as it was, and the box installs with Secure Boot off. No private key is on the stick: setup mode needs none,
which is why PK and KEK can stay offline (os/update/KEYS.md). The writes go through efivarfs: one write() per
variable, 4 bytes of attributes, then an EFI_VARIABLE_AUTHENTICATION_2 header. db, KEK and dbx carry an empty
signature (accepted in setup mode by the UEFI spec and by edk2). PK may need more: edk2 built with
PcdRequireSelfSignedPk=TRUE, which OVMF was from edk2-stable202302 until 2026-04 (Debian 13's and Ubuntu 24.04's
ovmf included), refuses an unsigned PK in setup mode with EFI_SECURITY_VIOLATION, which efivarfs reports as
EACCES. So the stick may carry PK.auth: the PK write already signed by the PK key itself, made where that key lives
(build.sh for throwaway keys, make_pk_auth at the ceremony for release keys). The installer then writes PK.auth as
it is, after checking it holds exactly the stick's PK.crt. Without PK.auth the PK write is unsigned, as before.
"""
from __future__ import annotations

import base64
import datetime
import fcntl
import os
import re
import struct
import subprocess
import uuid

EFIVARS = "/sys/firmware/efi/efivars"
CERT_DIR = "/usr/share/onemind-installer/secureboot"
GLOBAL = "8be4df61-93ca-11d2-aa0d-00e098032b8c"          # EFI_GLOBAL_VARIABLE: PK, KEK, SetupMode, *Default
IMAGE_SECURITY = "d719b2cb-3d3a-4596-a3bc-dad00e67656f"  # EFI_IMAGE_SECURITY_DATABASE: db, dbx
GUIDS = {"db": IMAGE_SECURITY, "dbx": IMAGE_SECURITY}     # every other name uses GLOBAL
CERT_X509 = uuid.UUID("a5c059a1-94e4-4aa7-87b5-ab155c2bf072")
CERT_PKCS7 = uuid.UUID("4aafd29d-68df-49ee-8aa9-347d375665a7")
OWNER = uuid.UUID("6e0a8b0e-0000-4a00-8000-0000000000ee")  # signature owner, the same as os/assemble/uki.py
NV, BS, RT, TIME_AUTH = 0x1, 0x2, 0x4, 0x20
ATTRS = NV | BS | RT | TIME_AUTH
# Assumed, needs Zeus (Lane S defaults): keep the vendor's (Microsoft's) keys next to OneMind's. False = OneMind only.
KEEP_VENDOR_KEYS = True
FS_IOC_GETFLAGS, FS_IOC_SETFLAGS, FS_IMMUTABLE_FL = 0x80086601, 0x40086602, 0x10
REASONS = {
    "no-efi": "this computer did not start in UEFI mode",
    "unsupported": "the firmware has no Secure Boot",
    "on": "Secure Boot is already on with keys this installer did not put there, so they are left alone",
    "off": "the firmware is not in setup mode: it already has Secure Boot keys",
}


class EnrolError(RuntimeError):
    pass


# ------------------------------------------------------------------ EFI signature lists
def pem_to_der(text: str) -> bytes:
    m = re.search(r"-----BEGIN CERTIFICATE-----(.+?)-----END CERTIFICATE-----", text, re.S)
    if not m:
        raise EnrolError("not a PEM certificate")
    return base64.b64decode("".join(m.group(1).split()))


def esl(ders: list[bytes], owner: uuid.UUID = OWNER) -> bytes:
    """One EFI_SIGNATURE_LIST per X.509 certificate (certificates differ in size, a list holds one size)."""
    out = b""
    for der in ders:
        size = 16 + len(der)
        out += CERT_X509.bytes_le + struct.pack("<III", 28 + size, 0, size) + owner.bytes_le + der
    return out


def parse_esl(data: bytes) -> list[tuple[uuid.UUID, uuid.UUID, bytes]]:
    """EFI signature lists -> [(signature type, owner, data)]. Raises EnrolError on a malformed list."""
    out, off = [], 0
    while off < len(data):
        if len(data) - off < 28:
            raise EnrolError("signature list header cut short")
        stype = uuid.UUID(bytes_le=data[off:off + 16])
        lsize, hsize, ssize = struct.unpack_from("<III", data, off + 16)
        body = lsize - 28 - hsize
        if ssize < 16 or body < 0 or body % ssize or off + lsize > len(data):
            raise EnrolError("malformed signature list")
        p = off + 28 + hsize
        for i in range(body // ssize):
            e = data[p + i * ssize:p + (i + 1) * ssize]
            out.append((stype, uuid.UUID(bytes_le=e[:16]), e[16:]))
        off += lsize
    return out


def entries(data: bytes | None) -> set[tuple[uuid.UUID, bytes]]:
    """What a variable trusts, owner ignored: {(signature type, certificate or hash)}."""
    return {(t, d) for t, _, d in parse_esl(data or b"")}


def efi_time(now: datetime.datetime | None = None) -> bytes:
    """EFI_TIME as time-based authenticated writes want it: pad, nanoseconds, time zone and daylight all zero."""
    t = now or datetime.datetime.now(datetime.timezone.utc)
    return struct.pack("<HBBBBBBIhBB", t.year, t.month, t.day, t.hour, t.minute, t.second, 0, 0, 0, 0, 0)


def auth2(payload: bytes, now: datetime.datetime | None = None, signature: bytes = b"",
          stamp: bytes | None = None) -> bytes:
    """EFI_VARIABLE_AUTHENTICATION_2 (empty PKCS#7 signature unless one is given), then the payload."""
    stamp = stamp if stamp is not None else efi_time(now)
    return (stamp + struct.pack("<IHH", 24 + len(signature), 0x0200, 0x0EF1) + CERT_PKCS7.bytes_le + signature
            + payload)


def split_auth2(blob: bytes) -> tuple[bytes, bytes, bytes]:
    """An EFI_VARIABLE_AUTHENTICATION_2 write -> (timestamp, signature, payload). Raises EnrolError when malformed."""
    if len(blob) < 40:
        raise EnrolError("authenticated variable header cut short")
    length, rev, ctype = struct.unpack_from("<IHH", blob, 16)
    if rev != 0x0200 or ctype != 0x0EF1 or uuid.UUID(bytes_le=blob[24:40]) != CERT_PKCS7 or length < 24 \
            or 16 + length > len(blob):
        raise EnrolError("not an EFI_VARIABLE_AUTHENTICATION_2 write with a PKCS#7 signature")
    return blob[:16], blob[40:16 + length], blob[16 + length:]


def signed_data(name: str, stamp: bytes, payload: bytes, attrs: int = ATTRS) -> bytes:
    """What a time-based authenticated write signs: name (UTF-16, no terminator), vendor GUID, attributes, time,
    payload (UEFI spec 8.2.2)."""
    return (name.encode("utf-16-le") + uuid.UUID(GUIDS.get(name, GLOBAL)).bytes_le + struct.pack("<I", attrs)
            + stamp + payload)


def _der_len(b: bytes, i: int) -> tuple[int, int]:
    """DER length at b[i] -> (length, index of the first content byte)."""
    n = b[i]
    if n < 0x80:
        return n, i + 1
    k = n & 0x7F
    return int.from_bytes(b[i + 1:i + 1 + k], "big"), i + 1 + k


def bare_signed_data(der: bytes) -> bytes:
    """openssl writes PKCS#7 as ContentInfo{signedData, [0] SignedData}; edk2 wants the SignedData alone (it looks
    for the SHA-256 OID at a fixed offset inside it, AuthService.c). Already bare input comes back unchanged."""
    if der[:1] != b"\x30":
        raise EnrolError("signature is not DER")
    _, i = _der_len(der, 1)
    if der[i:i + 11] != bytes.fromhex("06092a864886f70d010702"):        # OID 1.2.840.113549.1.7.2 signedData
        return der
    i += 11
    if der[i:i + 1] != b"\xa0":
        raise EnrolError("PKCS#7 ContentInfo without its [0] content")
    n, j = _der_len(der, i + 1)
    return der[j:j + n]


def make_pk_auth(pk_key: str, pk_crt: str, out: str, now: datetime.datetime | None = None,
                 openssl: str = "openssl") -> bytes:
    """Write PK.auth: the setup-mode PK write signed by the PK key itself, for firmware that wants a self-signed PK.
    Runs where the PK key is (build.sh for throwaway keys; the key ceremony for release keys). Public output."""
    payload = esl([pem_to_der(open(pk_crt, encoding="ascii").read())])
    stamp = efi_time(now)
    r = subprocess.run([openssl, "smime", "-sign", "-binary", "-noattr", "-md", "sha256", "-outform", "DER",
                        "-signer", pk_crt, "-inkey", pk_key], input=signed_data("PK", stamp, payload),
                       capture_output=True, check=True)
    blob = auth2(payload, signature=bare_signed_data(r.stdout), stamp=stamp)
    with open(out, "wb") as f:
        f.write(blob)
    return blob


# ------------------------------------------------------------------ firmware variables
class Efivars:
    """The firmware's variables through efivarfs (`root` is a plain directory in the unit tests)."""

    def __init__(self, root: str = EFIVARS):
        self.root = root

    def present(self) -> bool:
        return os.path.isdir(self.root)

    def path(self, name: str) -> str:
        return os.path.join(self.root, f"{name}-{GUIDS.get(name, GLOBAL)}")

    def read(self, name: str) -> bytes | None:
        try:
            with open(self.path(name), "rb") as f:
                raw = f.read()
        except FileNotFoundError:
            return None
        return raw[4:]

    def flag(self, name: str) -> int | None:
        d = self.read(name)
        return d[0] if d else None

    def write(self, name: str, attrs: int, data: bytes) -> None:
        """One write() of attributes + data, as efivarfs requires. Raises OSError when the firmware refuses."""
        p = self.path(name)
        _mutable(p)
        fd = os.open(p, os.O_WRONLY | os.O_CREAT, 0o644)
        try:
            buf = struct.pack("<I", attrs) + data
            if os.write(fd, buf) != len(buf):
                raise OSError(f"short write to {name}")
        finally:
            os.close(fd)


def _mutable(path: str) -> None:
    """efivarfs marks existing variables immutable (chattr +i); clear that before a write."""
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        flags = struct.unpack_from("<i", fcntl.ioctl(fd, FS_IOC_GETFLAGS, bytes(8)))[0]
        if flags & FS_IMMUTABLE_FL:
            fcntl.ioctl(fd, FS_IOC_SETFLAGS, struct.pack("<q", flags & ~FS_IMMUTABLE_FL))
    except OSError:
        pass
    finally:
        os.close(fd)


def state(ev: Efivars) -> str:
    """no-efi | unsupported (no Secure Boot in the firmware) | setup | on | off (keys present, Secure Boot off)."""
    if not ev.present():
        return "no-efi"
    setup = ev.flag("SetupMode")
    if setup is None:
        return "unsupported"
    if setup == 1:
        return "setup"
    return "on" if ev.flag("SecureBoot") == 1 else "off"


# ------------------------------------------------------------------ what to write
def load_certs(d: str = CERT_DIR) -> dict | None:
    """The stick's public certificates: PK.crt, KEK.crt, db*.crt. None when the stick carries none."""
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return None
    dbs = [n for n in names if n.startswith("db") and n.endswith(".crt")]
    if "PK.crt" not in names or "KEK.crt" not in names or not dbs:
        return None
    der = lambda n: pem_to_der(open(os.path.join(d, n), encoding="ascii").read())
    pk_auth = None
    if "PK.auth" in names:
        with open(os.path.join(d, "PK.auth"), "rb") as f:
            pk_auth = f.read()
    return {"PK": der("PK.crt"), "KEK": der("KEK.crt"), "db": [der(n) for n in dbs],
            "db_paths": [os.path.join(d, n) for n in dbs], "throwaway": "THROWAWAY" in names, "PK_auth": pk_auth}


def is_vm() -> bool:
    return subprocess.run(["systemd-detect-virt", "--vm", "--quiet"], capture_output=True).returncode == 0


def build_plan(ev: Efivars, certs: dict, keep_vendor: bool = KEEP_VENDOR_KEYS, vm=is_vm) -> dict:
    """The payload of each write, in order. Raises EnrolError when enrolling would be unsafe."""
    vdb, vkek, vdbx = (ev.read(n) or b"" for n in ("dbDefault", "KEKDefault", "dbxDefault"))
    for name, data in (("dbDefault", vdb), ("KEKDefault", vkek), ("dbxDefault", vdbx)):
        parse_esl(data)   # a malformed default list stops here, before anything is written
    note = "OneMind keys only"
    if keep_vendor and vdb and vkek:
        note = f"vendor keys kept: {len(entries(vdb))} db and {len(entries(vkek))} KEK entries"
    elif keep_vendor and not vm():
        raise EnrolError("the firmware has no factory vendor keys (dbDefault, KEKDefault) to keep; with OneMind's "
                         "keys alone, add-in cards (a graphics card) could stop showing a picture at power-on")
    else:
        vdb = vkek = b""
        note += " (virtual machine without factory keys)" if keep_vendor else ""
    order = [("db", esl(certs["db"]) + vdb), ("KEK", esl([certs["KEK"]]) + vkek)]
    if vdbx:
        order.append(("dbx", vdbx))
        note += f"; the firmware's {len(entries(vdbx))} dbx revocations kept"
    pk = esl([certs["PK"]])
    order.append(("PK", pk))
    signed = {}
    if certs.get("PK_auth"):
        stamp, sig, payload = split_auth2(certs["PK_auth"])
        if payload != pk or not sig:
            raise EnrolError("the stick's PK.auth is not a signed write of its PK.crt")
        signed["PK"] = certs["PK_auth"]
        note += "; PK self-signed"
    return {"order": order, "note": note, "signed": signed}


def signed_by(boot_file: str, cert_paths: list[str], run) -> bool:
    """True when sbverify accepts the boot file with one of the certificates (run: the installer's _run)."""
    return any(run("sbverify", "--cert", c, boot_file, check=False).returncode == 0 for c in cert_paths)


# ------------------------------------------------------------------ the writes
def enrol(ev: Efivars, plan: dict) -> list[str]:
    """Write db, KEK, (dbx,) PK in that order, verifying each. On any failure put back what was changed and raise
    EnrolError naming the cause and what was put back. Returns the names written."""
    if state(ev) != "setup":
        raise EnrolError("the firmware is not in setup mode")
    before = {name: ev.read(name) for name, _ in plan["order"]}
    done = []
    try:
        for name, payload in plan["order"]:
            ev.write(name, ATTRS, plan.get("signed", {}).get(name) or auth2(payload))
            done.append(name)
            got, want = entries(ev.read(name)), entries(payload)
            if (got != want) if name == "PK" else not want <= got:
                raise EnrolError(f"{name} reads back different from what was written")
        if ev.flag("SetupMode") != 0:
            raise EnrolError("the firmware still reports setup mode after PK was written")
    except (OSError, EnrolError) as exc:
        raise EnrolError(f"{exc}; {restore(ev, before, done)}") from None
    return done


def restore(ev: Efivars, before: dict, done: list[str]) -> str:
    """Put each written variable back (an empty payload deletes it), newest first. Only possible in setup mode."""
    back, stuck = [], []
    for name in reversed(done):
        try:
            ev.write(name, ATTRS, auth2(before.get(name) or b""))
            back.append(name)
        except OSError:
            stuck.append(name)
    msg = f"put back: {', '.join(back) or 'nothing was written'}"
    return msg + (f"; COULD NOT put back {', '.join(stuck)} (clear the keys in the firmware setup)" if stuck else "")
