#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Secure Boot db key checks and signature read-back for release builds (Lane S part S-CD, D-019).

  sbrelease.py keys       --dir SBDIR --mode release|rehearsal [--pin db.crt]   -> prints the key to sign with
  sbrelease.py throwaway  --dir D                                                -> a THROWAWAY db key (dry runs only)
  sbrelease.py verify-disk   --image disk.img --cert db.crt [--efi-binary BOOTX64.EFI]
  sbrelease.py verify-bundle --bundle b.raucb --cert db.crt
  sbrelease.py check-cert    --cert db.crt --mode release|rehearsal [--pin db.crt]
  sbrelease.py sign-ukis     --in UNSIGNED --out SIGNED --sbdir SBDIR --mode release|rehearsal [--pin db.crt]
  sbrelease.py verify-ukis   --dir SIGNED --cert db.crt

The security nightly signs in three jobs, because a GitHub job has one environment and the RAUC signer
(`rauc-signing`) and the db key (`secureboot-signing`) never share one: build makes the UKIs unsigned (assemble.py
ukis), secureboot-sign signs them (sign-ukis), bundle-x86_64-efi verifies them against the pinned db certificate
(check-cert, verify-ukis) and RAUC-signs the bundle that carries them (build-release.sh STAGE=prepare / finish).

The db key is the key whose certificate sits in the firmware's `db` list: it signs every UKI (unified kernel image).
os/update/build-release.sh (channel bundles) and os/assemble/release-image.sh (the installer stick's disk image) take
it from SBDIR, a folder that holds exactly:
  db.crt   the db certificate (public)
  db.key   the private key as a PEM file (CI writes it from the `secureboot-signing` environment), OR
  db.uri   one line `pkcs11:...`: the key stays on a token (YubiKey, HSM) and sbsign reaches it through the OpenSSL
           pkcs11 engine (libengine-pkcs11-openssl must be installed; UNVERIFIED end to end).

`keys` refuses, before anything is signed:
  - any other file in SBDIR, both or neither of db.key and db.uri, a db.crt that is not exactly one certificate;
  - a db.key that others can read, that is not a private key, or that does not belong to db.crt;
  - a db.uri that is not one pkcs11: line or carries a PIN (pin-value=): the URI is printed in build logs;
  - mode release: a throwaway certificate ("throwaway", "DEV" or "TEST" in its subject, or one that ends within
    365 days; dev and test keys live 1 to 30 days), and a certificate that is not the pinned one (--pin, the db
    certificate the ceremony commits as os/secureboot/trust/db.crt). So a stray key in CI cannot sign a release.
  - mode rehearsal: a certificate that is NOT a throwaway, so a real key never rides in a rehearsal.
Nothing from a key file is ever printed. `throwaway` never makes a real key: its subject always says throwaway, it
lives 30 days, and `keys --mode release` refuses it.

`verify-disk` and `verify-bundle` read the signed UKIs back out of what was built (the disk image's ESP fallback file
and onemind-boot-a's two UKIs; the bundle's efi.vfat) and check each with `sbverify --cert db.crt`, so a build that
signed with another key, or did not sign, fails before anything is published. Tools: openssl, sbverify (sbsigntool),
mtools, unsquashfs (squashfs-tools); all in the tools container.
"""
import argparse
import os
import re
import struct
import subprocess
import sys
import tempfile

ALLOWED = ("db.crt", "db.key", "db.uri")
UKIS = ("EFI/Linux/onemind-A.efi", "EFI/Linux/onemind-B.efi")
YEAR = 365 * 24 * 3600
THROWAWAY = re.compile(r"throwaway", re.I)
DEVTEST = re.compile(r"\b(DEV|TEST)\b")


def refuse(msg):
    sys.exit(f"REFUSED: {msg}")


def openssl(*args, data=None):
    """openssl's stdout, or None when it fails. Its stderr is never shown: it could quote a key file."""
    r = subprocess.run(["openssl", *args], input=data, capture_output=True)
    return r.stdout if r.returncode == 0 else None


# ------------------------------------------------------------------ keys
def read_cert(path):
    with open(path, "rb") as f:
        text = f.read()
    if b"PRIVATE KEY" in text:
        refuse("db.crt holds a private key; it must be the certificate only")
    if text.count(b"-----BEGIN ") != 1 or not text.lstrip().startswith(b"-----BEGIN CERTIFICATE-----"):
        refuse("db.crt must hold exactly one certificate and nothing else")
    der = openssl("x509", "-in", path, "-outform", "DER")
    if not der:
        refuse("db.crt is not a readable X.509 certificate")
    return der


def subject(path):
    return (openssl("x509", "-in", path, "-noout", "-subject") or b"").decode(errors="replace").strip()


def is_throwaway(path):
    s = subject(path)
    if THROWAWAY.search(s) or DEVTEST.search(s):
        return True
    # -checkend N exits non-zero when the certificate ends within N seconds.
    return openssl("x509", "-in", path, "-noout", "-checkend", str(YEAR)) is None


def check_key_file(key, cert):
    st = os.stat(key)
    if st.st_mode & 0o077:
        refuse("db.key can be read by other users; write it with umask 077 (mode 600)")
    with open(key, "rb") as f:
        if b"PRIVATE KEY-----" not in f.read():
            refuse("db.key is not a PEM private key")
    pub_key = openssl("pkey", "-in", key, "-pubout")
    pub_cert = openssl("x509", "-in", cert, "-noout", "-pubkey")
    if not pub_key or not pub_cert or pub_key.strip() != pub_cert.strip():
        refuse("db.key does not belong to db.crt")


def check_uri(path):
    with open(path) as f:
        lines = [l for l in f.read().splitlines() if l.strip()]
    if len(lines) != 1 or not lines[0].startswith("pkcs11:") or re.search(r"\s", lines[0]):
        refuse("db.uri must be one line `pkcs11:...` with no spaces")
    uri = lines[0]
    if re.search(r"pin-value=", uri, re.I):
        refuse("db.uri carries a PIN (pin-value=); the URI is printed in build logs. Give the PIN to the token's "
               "own prompt or pin-source=")
    if openssl("engine", "-t", "pkcs11") is None:
        refuse("the OpenSSL pkcs11 engine is not available (install libengine-pkcs11-openssl in the tools image)")
    return uri


def check_cert(cert, mode, pin=None):
    """mode release: the pinned, long-lived ceremony certificate; mode rehearsal: a throwaway (module docstring)."""
    if mode not in ("release", "rehearsal"):
        refuse(f"mode must be release or rehearsal, not {mode!r}")
    der = read_cert(cert)
    throwaway = is_throwaway(cert)
    if mode == "release":
        if throwaway:
            refuse(f"db.crt is a throwaway or short-lived certificate ({subject(cert)}); a release needs the "
                   "ceremony's db key")
        if not pin:
            refuse("a release needs the pinned db certificate (--pin)")
        if not os.path.isfile(pin):
            refuse(f"{pin} is not committed: the ceremony's db certificate must be committed (reviewed) before any "
                   "release is signed (os/secureboot/trust/README.md)")
        if read_cert(pin) != der:
            refuse(f"db.crt is not the pinned db certificate {pin}: this key is not the one boxes enrol")
    elif not throwaway or not THROWAWAY.search(subject(cert)):
        refuse("a rehearsal signs with a throwaway db key only (sbrelease.py throwaway); never with a real one")


def check_keys(d, mode, pin=None):
    """The key to sign with (a file path or a pkcs11: URI); refuses everything else (module docstring)."""
    if mode not in ("release", "rehearsal"):
        refuse(f"mode must be release or rehearsal, not {mode!r}")
    if not d or not os.path.isdir(d):
        refuse(f"SBDIR {d!r} is not a folder")
    names = sorted(os.listdir(d))
    extra = [n for n in names if n not in ALLOWED]
    if extra:
        refuse(f"SBDIR holds {', '.join(extra)}; only {', '.join(ALLOWED)} may be given")
    cert = os.path.join(d, "db.crt")
    if "db.crt" not in names:
        refuse("SBDIR has no db.crt")
    if ("db.key" in names) == ("db.uri" in names):
        refuse("SBDIR must hold exactly one of db.key (a key file) and db.uri (a pkcs11: token URI)")
    check_cert(cert, mode, pin)
    if "db.key" in names:
        key = os.path.join(d, "db.key")
        check_key_file(key, cert)
        return key
    return check_uri(os.path.join(d, "db.uri"))


def throwaway(d):
    """A throwaway db key and certificate, for dry runs and rehearsals only."""
    os.makedirs(d, exist_ok=True)
    if os.listdir(d):
        refuse(f"{d} is not empty")
    old = os.umask(0o077)
    try:
        r = subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "30", "-sha256",
                            "-keyout", os.path.join(d, "db.key"), "-out", os.path.join(d, "db.crt"),
                            "-subj", "/O=OneMind DEV (throwaway)/CN=dev-db"], capture_output=True)
    finally:
        os.umask(old)
    if r.returncode:
        refuse("openssl could not make the throwaway db key")
    os.chmod(os.path.join(d, "db.key"), 0o600)


# ------------------------------------------------------------------ read-back
def gpt_partitions(image):
    """{GPT partition name: byte offset} of a disk image (sector size 512, as assemble.py writes it)."""
    with open(image, "rb") as f:
        f.seek(512)
        hdr = f.read(92)
        if hdr[:8] != b"EFI PART":
            refuse(f"{image} has no GPT header")
        entries_lba, count, size = struct.unpack_from("<QII", hdr, 72)
        f.seek(entries_lba * 512)
        table = f.read(count * size)
    parts = {}
    for i in range(count):
        e = table[i * size:(i + 1) * size]
        if e[:16] == b"\0" * 16:
            continue
        first = struct.unpack_from("<Q", e, 32)[0]
        name = e[56:128].decode("utf-16-le").split("\0", 1)[0]
        parts[name] = first * 512
    return parts


def run(cmd):
    """A tool's exit code; its output is shown (none of these tools touch a key)."""
    return subprocess.run(cmd).returncode


def mcopy(image, offset, path, dest):
    src = f"{image}@@{offset}" if offset else image
    if run(["mcopy", "-n", "-i", src, f"::/{path}", dest]) or not os.path.isfile(dest):
        refuse(f"{path} is missing from {os.path.basename(image)}")
    return dest


def sbverify(path, cert, what):
    if run(["sbverify", "--cert", cert, path]):
        refuse(f"{what} does not verify against {os.path.basename(cert)}: it is unsigned or signed by another key")


def same(a, b):
    with open(a, "rb") as x, open(b, "rb") as y:
        return x.read() == y.read()


def verify_disk(image, cert, efi_binary="BOOTX64.EFI"):
    read_cert(cert)
    parts = gpt_partitions(image)
    for label in ("onemind-esp", "onemind-boot-a"):
        if label not in parts:
            refuse(f"{os.path.basename(image)} has no {label} partition")
    with tempfile.TemporaryDirectory() as t:
        fallback = mcopy(image, parts["onemind-esp"], f"EFI/BOOT/{efi_binary}", os.path.join(t, "fallback.efi"))
        sbverify(fallback, cert, f"the ESP fallback file EFI/BOOT/{efi_binary}")
        got = {}
        for p in UKIS:
            got[p] = mcopy(image, parts["onemind-boot-a"], p, os.path.join(t, os.path.basename(p)))
            sbverify(got[p], cert, f"onemind-boot-a:{p}")
        if not same(fallback, got[UKIS[0]]):
            refuse("the ESP fallback file is not slot A's signed UKI")
    print(f"ok: the disk's fallback file and both UKIs verify against {os.path.basename(cert)}")


def verify_bundle(bundle, cert):
    read_cert(cert)
    with tempfile.TemporaryDirectory() as t:
        x = os.path.join(t, "x")
        if run(["unsquashfs", "-no-progress", "-d", x, bundle, "efi.vfat"]) or not os.path.isfile(os.path.join(x, "efi.vfat")):
            refuse(f"{os.path.basename(bundle)} carries no efi.vfat (not a signed-UKI bundle)")
        for p in UKIS:
            f = mcopy(os.path.join(x, "efi.vfat"), 0, p, os.path.join(t, os.path.basename(p)))
            sbverify(f, cert, f"the bundle's {p}")
    print(f"ok: both UKIs in {os.path.basename(bundle)} verify against {os.path.basename(cert)}")


# ------------------------------------------------------------------ split signing (security nightly)
def uki_names():
    return sorted(os.path.basename(p) for p in UKIS)


def sign_ukis(src, out, sbdir, mode, pin=None):
    """Sign the unsigned UKIs in src (exactly onemind-A.efi and onemind-B.efi, from `assemble.py ukis` in the build job)
    with the db key in sbdir, into the empty folder out, and read each signature back. out also gets db.crt (public).
    The security nightly's secureboot-sign job runs this: it holds the db key and no RAUC key."""
    key = check_keys(sbdir, mode, pin)
    cert = os.path.join(sbdir, "db.crt")
    if not os.path.isdir(src) or sorted(os.listdir(src)) != uki_names():
        refuse(f"{src} must hold exactly {', '.join(uki_names())} (assemble.py ukis)")
    os.makedirs(out, exist_ok=True)
    if os.listdir(out):
        refuse(f"{out} is not empty")
    engine = ["--engine", "pkcs11"] if key.startswith("pkcs11:") else []
    for n in uki_names():
        dst = os.path.join(out, n)
        if run(["sbsign", *engine, "--key", key, "--cert", cert, "--output", dst, os.path.join(src, n)]) or not os.path.isfile(dst):
            refuse(f"sbsign could not sign {n}")
        sbverify(dst, cert, f"the signed {n}")
    with open(cert, "rb") as f, open(os.path.join(out, "db.crt"), "wb") as g:
        g.write(f.read())
    print(f"ok: {', '.join(uki_names())} signed with the {mode} db key and verified against db.crt")


def verify_ukis(d, cert):
    """Both signed UKIs in d verify against cert (the bundle job, before it builds the bundle)."""
    read_cert(cert)
    for n in uki_names():
        p = os.path.join(d, n)
        if not os.path.isfile(p):
            refuse(f"{d} has no {n}")
        sbverify(p, cert, f"the signed {n}")
    print(f"ok: {', '.join(uki_names())} verify against {os.path.basename(cert)}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("keys")
    k.add_argument("--dir", required=True)
    k.add_argument("--mode", required=True)
    k.add_argument("--pin")
    sub.add_parser("throwaway").add_argument("--dir", required=True)
    v = sub.add_parser("verify-disk")
    v.add_argument("--image", required=True)
    v.add_argument("--cert", required=True)
    v.add_argument("--efi-binary", default="BOOTX64.EFI")
    b = sub.add_parser("verify-bundle")
    b.add_argument("--bundle", required=True)
    b.add_argument("--cert", required=True)
    c = sub.add_parser("check-cert")
    c.add_argument("--cert", required=True)
    c.add_argument("--mode", required=True)
    c.add_argument("--pin")
    s = sub.add_parser("sign-ukis")
    s.add_argument("--in", dest="src", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--sbdir", required=True)
    s.add_argument("--mode", required=True)
    s.add_argument("--pin")
    u = sub.add_parser("verify-ukis")
    u.add_argument("--dir", required=True)
    u.add_argument("--cert", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "keys":
        print(check_keys(a.dir, a.mode, a.pin))
    elif a.cmd == "check-cert":
        check_cert(a.cert, a.mode, a.pin)
        print(f"ok: {os.path.basename(a.cert)} is fit for a {a.mode}")
    elif a.cmd == "sign-ukis":
        sign_ukis(a.src, a.out, a.sbdir, a.mode, a.pin)
    elif a.cmd == "verify-ukis":
        verify_ukis(a.dir, a.cert)
    elif a.cmd == "throwaway":
        throwaway(a.dir)
    elif a.cmd == "verify-disk":
        verify_disk(a.image, a.cert, a.efi_binary)
    else:
        verify_bundle(a.bundle, a.cert)


if __name__ == "__main__":
    main()
