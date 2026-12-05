#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""ONEMIND-REHEARSAL-STAND-IN: stand-ins for `ykman` and `gh`, used ONLY by the rehearsal of the guided YubiKey
ceremony (`scripts/ceremony-guide.py --yubikey --rehearsal`, CEREMONY-CHECKLIST.md part Y) and its tests.

They let the rehearsal run the SAME guide code and the SAME ceremony scripts as the real day
(tuf-bootstrap-root.sh yubikey-key, create, check, test-sign; rauc-ca.sh ca and signer; age), with no YubiKey and
no GitHub:
- `ykman`: each "YubiKey" is a throwaway SoftHSM token labelled "YubiKey PIV #<serial>" (the label Yubico's PKCS#11
  module gives a real device), so tuf-repo.py signs with it through PKCS#11 exactly as it signs with a YubiKey. The
  slot 9c key is made ON the token; the attestation is signed by a throwaway "Yubico CA" made here, so
  piv-attest.py checks it the same way. Which tokens are "plugged in" is a file the guide's rehearsal writes (the
  stand-in for the person's hands).
- `gh`: answers the two environment checks and records `gh secret set` NAMES (never a value: only its length and
  whether it looked like a PEM private key or a certificate) in a state file the tests read.

The guide refuses to run a REAL ceremony when `ykman` or `gh` on PATH is this file (it looks for the marker line
above). Nothing here is ever a real key, PIN or secret.

    rehearsal-standins.py setup <state-dir> <serial>...    throwaway CA + one SoftHSM token per serial
    rehearsal-standins.py ykman <args>                     ($ONEMIND_STANDIN_STATE, $PYKCS11LIB, $ONEMIND_TUF_PIN)
    rehearsal-standins.py gh <args>

Test hooks ($ONEMIND_STANDIN_BAD): otherkey (the attestation is of another key), defaults (PIN, PUK and management
key changes do nothing), noreset (piv reset keeps the key). ($ONEMIND_STANDIN_GH): protected (the environment is on
"Protected branches"), dropsecret (secret list misses one name).
"""
import datetime, json, os, subprocess, sys

MARKER = "ONEMIND-REHEARSAL-STAND-IN"
LABEL = "YubiKey PIV #{}"
SO_PIN = "87654321"                                    # throwaway, rehearsal only
OID_FIRMWARE, OID_SERIAL, OID_POLICY = "1.3.6.1.4.1.41482.3.3", "1.3.6.1.4.1.41482.3.7", "1.3.6.1.4.1.41482.3.8"


def die(msg, code=1):
    sys.stderr.write(msg + "\n")
    sys.exit(code)


def state_dir():
    d = os.environ.get("ONEMIND_STANDIN_STATE")
    if not d or not os.path.isdir(d):
        die("rehearsal stand-in: ONEMIND_STANDIN_STATE is not set (this is not a real ykman or gh)")
    return d


def load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


# ------------------------------------------------------------------ certificates (the throwaway "Yubico" chain)
def _x509():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    return x509, hashes, serialization, ec, NameOID


def _cert(subject, pub, issuer_name, issuer_key, exts=(), ca=False):
    x509, hashes, _s, _ec, NameOID = _x509()
    now = datetime.datetime.now(datetime.timezone.utc)
    b = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, subject)]))
         .issuer_name(issuer_name).public_key(pub).serial_number(x509.random_serial_number())
         .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=3650)))
    if ca:
        b = b.add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
    for oid, raw in exts:
        b = b.add_extension(x509.UnrecognizedExtension(x509.ObjectIdentifier(oid), raw), critical=False)
    return b.sign(issuer_key, hashes.SHA256())


def _pem(c):
    _x, _h, serialization, _e, _n = _x509()
    return c.public_bytes(serialization.Encoding.PEM)


def setup(d, serials):
    x509, _h, serialization, ec, NameOID = _x509()
    os.makedirs(os.path.join(d, "tokens"), exist_ok=True)
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "REHEARSAL stand-in PIV CA (not Yubico)")])
    with open(os.path.join(d, "ca.pem"), "wb") as f:
        f.write(_pem(_cert("REHEARSAL stand-in PIV CA (not Yubico)", key.public_key(), name, key, ca=True)))
    with open(os.path.join(d, "ca.key"), "wb") as f:
        f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                  serialization.NoEncryption()))
    util = os.environ.get("SOFTHSM2_UTIL") or "softhsm2-util"
    for s in serials:
        r = subprocess.run([util, "--init-token", "--free", "--label", LABEL.format(s), "--so-pin", SO_PIN,
                            "--pin", os.environ["ONEMIND_TUF_PIN"]], capture_output=True, text=True)
        if r.returncode:
            die(f"could not make the rehearsal token {s}: {r.stderr.strip()}")
    save(os.path.join(d, "plugged.json"), [])


# ------------------------------------------------------------------ ykman
def ykman(args):
    d = state_dir()
    bad = os.environ.get("ONEMIND_STANDIN_BAD", "")
    with open(os.path.join(d, "ykman.log"), "a") as f:
        f.write(" ".join(args) + "\n")
    plugged = load(os.path.join(d, "plugged.json"), [])
    if args[:2] == ["list", "--serials"]:
        for s in plugged:
            print(s)
        return 0
    if len(args) < 3 or args[0] != "--device":
        die("rehearsal ykman: unexpected " + " ".join(args))
    serial, a = args[1], args[2:]
    if serial not in plugged:
        die(f"Error: Failed connecting to a YubiKey with serial: {serial}")
    import pkcs11, pkcs11.util.ec
    tok = pkcs11.lib(os.environ["PYKCS11LIB"]).get_token(token_label=LABEL.format(serial))
    pin = os.environ["ONEMIND_TUF_PIN"]
    sp = os.path.join(d, serial + ".json")
    st = load(sp, {})

    def pub():
        _x, _h, serialization, _e, _n = _x509()
        with tok.open(user_pin=pin) as s:
            k = s.get_key(pkcs11.ObjectClass.PUBLIC_KEY, pkcs11.KeyType.EC, id=b"\x02")
            return serialization.load_der_public_key(pkcs11.util.ec.encode_ec_public_key(k))

    if a == ["piv", "reset"]:
        if bad != "noreset":
            with tok.open(rw=True, user_pin=pin) as s:
                for o in list(s.get_objects({pkcs11.Attribute.ID: b"\x02"})):
                    o.destroy()
            st = {}
            att = os.path.join(d, serial)
            for n in ("attest.pem", "f9.pem"):
                if os.path.exists(os.path.join(att, n)):
                    os.remove(os.path.join(att, n))
        save(sp, st)
        print("Resetting PIV data...\nSuccess! All PIV data have been cleared from the YubiKey.")
        return 0
    if a[:2] == ["piv", "access"]:
        what = {"change-pin": "pin", "change-puk": "puk", "change-management-key": "mgm"}.get(a[2])
        if not what:
            die("rehearsal ykman: unexpected " + " ".join(args))
        if what == "mgm" and a[3:] != ["--generate", "--protect"]:
            die("rehearsal ykman: the ceremony uses change-management-key --generate --protect")
        if bad != "defaults":
            st[what] = True
        save(sp, st)
        print({"pin": "New PIN set.", "puk": "New PUK set.", "mgm": "New management key set."}[what])
        return 0
    if a == ["piv", "info"]:
        print("PIV version:              5.7.1\nPIN tries remaining:      3/3")
        for k, word in (("pin", "PIN"), ("puk", "PUK"), ("mgm", "Management key")):
            if not st.get(k):
                print(f"WARNING: Using default {word}!")
        if st.get("mgm"):
            print("Management key is stored on the YubiKey, protected by PIN.")
        if st.get("key"):
            print("Slot 9C (SIGNATURE):\n  Algorithm:   ECCP256")
        return 0
    if a == ["piv", "keys", "info", "9c"]:
        if st.get("key"):
            print("Key slot: 9C (SIGNATURE)\nAlgorithm: ECCP256")
            return 0
        die("Error: No key stored in slot 9C.")
    if a[:3] == ["piv", "keys", "generate"]:
        if not st.get("mgm"):
            die("Error: the management key is the default one; prepare the YubiKey first")
        pp, tp = a[a.index("--pin-policy") + 1], a[a.index("--touch-policy") + 1]
        with tok.open(rw=True, user_pin=pin) as s:
            params = s.create_domain_parameters(pkcs11.KeyType.EC, {pkcs11.Attribute.EC_PARAMS:
                                                pkcs11.util.ec.encode_named_curve_parameters("secp256r1")}, local=True)
            params.generate_keypair(store=True, id=b"\x02", label="9c", private_template={
                pkcs11.Attribute.EXTRACTABLE: False, pkcs11.Attribute.SENSITIVE: True,
                pkcs11.Attribute.ALWAYS_AUTHENTICATE: pp == "ALWAYS"})
        st.update(key=True, pinpol=pp, touchpol=tp)
        save(sp, st)
        _x, _h, serialization, _e, _n = _x509()
        with open(a[-1], "wb") as f:
            f.write(pub().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
        return 0
    if a[:3] == ["piv", "certificates", "generate"]:
        return 0
    if a[:3] == ["piv", "keys", "attest"] or a[:4] == ["piv", "certificates", "export", "f9"]:
        att = os.path.join(d, serial)
        if not os.path.exists(os.path.join(att, "attest.pem")):
            x509, _h, serialization, ec, _n = _x509()
            os.makedirs(att, exist_ok=True)
            ca = x509.load_pem_x509_certificate(open(os.path.join(d, "ca.pem"), "rb").read())
            ca_key = serialization.load_pem_private_key(open(os.path.join(d, "ca.key"), "rb").read(), None)
            f9_key = ec.generate_private_key(ec.SECP256R1())
            f9 = _cert(f"REHEARSAL PIV Attestation {serial}", f9_key.public_key(), ca.subject, ca_key, ca=True)
            attested = ec.generate_private_key(ec.SECP256R1()).public_key() if bad == "otherkey" else pub()
            pol = bytes([{"ALWAYS": 3, "ONCE": 2, "NEVER": 1}[st["pinpol"]], {"ALWAYS": 2, "CACHED": 3, "NEVER": 1}[st["touchpol"]]])
            exts = [(OID_FIRMWARE, bytes([5, 7, 1])), (OID_SERIAL, b"\x02\x04" + int(serial).to_bytes(4, "big")),
                    (OID_POLICY, pol)]
            open(os.path.join(att, "attest.pem"), "wb").write(_pem(_cert("YubiKey PIV Attestation 9c", attested, f9.subject,
                                                                         f9_key, exts)))
            open(os.path.join(att, "f9.pem"), "wb").write(_pem(f9))
        src = "attest.pem" if a[2] == "attest" else "f9.pem"
        with open(a[-1], "wb") as f:
            f.write(open(os.path.join(att, src), "rb").read())
        return 0
    die("rehearsal ykman: unexpected " + " ".join(args))


# ------------------------------------------------------------------ gh
def gh(args):
    d = state_dir()
    mode = os.environ.get("ONEMIND_STANDIN_GH", "")
    sp = os.path.join(d, "gh.json")
    st = load(sp, {"secrets": {}, "calls": []})
    st["calls"].append(" ".join(args))
    save(sp, st)
    if args[:1] == ["api"]:
        path = args[1]
        if path.endswith("/deployment-branch-policies"):
            print("main")
            return 0
        if "/environments/" in path:
            if mode == "protected":
                print(json.dumps({"protected_branches": True, "custom_branch_policies": False}))
            else:
                print(json.dumps({"protected_branches": False, "custom_branch_policies": True}))
            return 0
    if args[:2] == ["secret", "set"]:
        name, env = args[2], args[args.index("--env") + 1]
        if "-R" not in args:
            die("rehearsal gh: secret set without -R")
        data = sys.stdin.buffer.read()
        if not data:
            die("rehearsal gh: empty secret")
        st["secrets"].setdefault(env, {})[name] = {"bytes": len(data), "private_pem": b"PRIVATE KEY" in data,
                                                    "certificate": b"BEGIN CERTIFICATE" in data and b"PRIVATE" not in data}
        save(sp, st)
        print(f"✓ Set Actions secret {name} for {env} (rehearsal stand-in: nothing sent anywhere)")
        return 0
    if args[:2] == ["secret", "list"]:
        env = args[args.index("--env") + 1]
        names = sorted(st["secrets"].get(env, {}))
        if mode == "dropsecret" and names:
            names = names[1:]
        for n in names:
            print(f"{n}\t2026-12-05T00:00:00Z")
        return 0
    die("rehearsal gh: unexpected " + " ".join(args))


def main(argv):
    if not argv:
        die(__doc__)
    if argv[0] == "setup":
        setup(argv[1], argv[2:])
        return 0
    if argv[0] == "ykman":
        return ykman(argv[1:])
    if argv[0] == "gh":
        return gh(argv[1:])
    die(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
