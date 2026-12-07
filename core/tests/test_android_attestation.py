# SPDX-License-Identifier: Apache-2.0
"""#1697: Android Key Attestation for the phone approver key (founder decision 2026-12-04, D-028 unchanged).

The test vectors are real-format X.509 chains made here: a fake root, an intermediate CA and a phone-style leaf
carrying the KeyDescription extension (OID 1.3.6.1.4.1.11129.2.1.17), encoded with the same ASN.1 schema Android
uses. The fake root is trusted only through the test's own roots file; production code reads only the bundled
Google roots. Two real chains from Google's android-key-attestation project (tests/fixtures/android-attestation)
check that the parser and chain walk work on phone-made certificates, not only on ours.
"""

from __future__ import annotations

import base64
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from fastapi.testclient import TestClient
from pyasn1.codec.der.encoder import encode as der_encode
from webauthn.helpers.asn1.android_key import KeyDescription

from onemind_core.app import create_app
from onemind_core.identity import android_attestation as aa
from onemind_core.identity.crypto import b64url
from onemind_core.identity.models import ApproverKeyRow
from test_identity import LOCAL_PEER, PASSWORD, audit_events, csrf, enrol, id_settings, new_session_client, stepped
from test_identity_approver_keys import PhoneKey, add_key, ready

NOW = datetime(2026, 11, 11, 22, 0, 0, tzinfo=UTC)  # the conftest Clock's start
FIXTURES = Path(__file__).parent / "fixtures" / "android-attestation"
PKG = "com.onemindos.mobile"


def _spki(key) -> bytes:
    return key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)


def _name(cn: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])


def _ca_cert(subject: str, key, issuer: str, issuer_key, *, ca=True, before=NOW - timedelta(days=30),
             after=NOW + timedelta(days=300), serial=None, extra=None) -> x509.Certificate:
    b = (x509.CertificateBuilder().subject_name(_name(subject)).issuer_name(_name(issuer))
         .public_key(key.public_key()).serial_number(serial or x509.random_serial_number())
         .not_valid_before(before).not_valid_after(after)
         .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True))
    if extra is not None:
        b = b.add_extension(extra, critical=False)
    return b.sign(issuer_key, hashes.SHA256())


def _app_id(*packages: str) -> bytes:
    app = aa._ApplicationId()
    infos = app["package_infos"]
    for i, name in enumerate(packages):
        info = aa._PackageInfo()
        info["package_name"] = name.encode()
        info["version"] = 1
        infos.setComponentByPosition(i, info)
    app["signature_digests"].setComponentByPosition(0, b"\x11" * 32)
    return der_encode(app)


def key_description(challenge: bytes, *, sec=1, version=300, origin=0, purpose=(2,), algorithm=3, curve=1,
                    auth_type=2, no_auth=False, timeout=None, sw_timeout=None, boot=0, locked=True, root_of_trust=True,
                    packages=(PKG,), all_apps=False, brand=None, model=None) -> bytes:
    """A KeyDescription as an Android Keystore writes it; each keyword turns one property bad."""
    kd = KeyDescription()
    kd["attestationVersion"] = version
    kd["attestationSecurityLevel"] = sec
    kd["keymasterVersion"] = version
    kd["keymasterSecurityLevel"] = sec
    kd["attestationChallenge"] = challenge
    kd["uniqueId"] = b""
    sw, hw = kd["softwareEnforced"], kd["teeEnforced"]
    if packages:
        sw["attestationApplicationId"] = _app_id(*packages)
    if sw_timeout is not None:
        sw["authTimeout"] = sw_timeout
    for i, p in enumerate(purpose):
        hw["purpose"].setComponentByPosition(i, p)
    hw["algorithm"] = algorithm
    hw["keySize"] = 256
    if curve is not None:
        hw["ecCurve"] = curve
    if origin is not None:
        hw["origin"] = origin
    if no_auth:
        hw["noAuthRequired"] = ""
    if auth_type is not None:
        hw["userAuthType"] = auth_type
    if timeout is not None:
        hw["authTimeout"] = timeout
    if all_apps:
        hw["allApplications"] = ""
    if root_of_trust:
        rot = hw["rootOfTrust"]
        rot["verifiedBootKey"] = b"\x22" * 32
        rot["deviceLocked"] = locked
        rot["verifiedBootState"] = boot
        rot["verifiedBootHash"] = b"\x33" * 32
    if brand:
        hw["attestationIdBrand"] = brand.encode()
    if model:
        hw["attestationIdModel"] = model.encode()
    return der_encode(kd)


class FakeGoogle:
    """A fake attestation root and intermediate (an RKP-style chain: root, intermediate, leaf)."""

    def __init__(self):
        self.root_key = ec.generate_private_key(ec.SECP384R1())
        self.root = _ca_cert("Fake Attestation Root", self.root_key, "Fake Attestation Root", self.root_key,
                             after=NOW + timedelta(days=3650))
        self.int_key = ec.generate_private_key(ec.SECP256R1())
        self.intermediate = _ca_cert("Fake Attestation Intermediate", self.int_key, "Fake Attestation Root",
                                     self.root_key)

    @property
    def roots(self) -> tuple[aa.Root, ...]:
        return (aa.Root("Fake root", _spki(self.root.public_key())),)

    def roots_file(self, path: Path) -> Path:
        path.write_text(json.dumps({"version": 1, "roots": [
            {"name": "Fake root (test only)", "pem": self.root.public_bytes(serialization.Encoding.PEM).decode()}]}))
        return path

    def leaf(self, phone_key, statement: bytes, *, issuer_key=None, issuer="Fake Attestation Intermediate"):
        """The certificate the phone's secure hardware signs for its new key (fixed placeholder dates, as Android)."""
        return (x509.CertificateBuilder().subject_name(_name("Android Keystore Key")).issuer_name(_name(issuer))
                .public_key(phone_key.public_key()).serial_number(1)
                .not_valid_before(datetime(1970, 1, 1, tzinfo=UTC)).not_valid_after(datetime(2106, 2, 7, tzinfo=UTC))
                .add_extension(x509.UnrecognizedExtension(aa.OID_KEY_DESCRIPTION, statement), critical=False)
                .sign(issuer_key or self.int_key, hashes.SHA256()))

    def chain(self, phone_key, challenge: bytes, **bad) -> list[bytes]:
        leaf = self.leaf(phone_key, key_description(challenge, **bad))
        return [c.public_bytes(serialization.Encoding.DER) for c in (leaf, self.intermediate, self.root)]


def check(google: FakeGoogle, chain: list[bytes], phone_key, challenge: bytes, *, revoked=frozenset(), now=NOW,
          roots=None):
    return aa.verify_android(chain, challenge=challenge, public_key_der=_spki(phone_key.public_key()),
                             roots=google.roots if roots is None else roots, revoked=revoked, now=now)


def refused(fn) -> str:
    with pytest.raises(aa.AttestationError) as e:
        fn()
    return e.value.reason


@pytest.fixture
def google():
    return FakeGoogle()


@pytest.fixture
def phone():
    return ec.generate_private_key(ec.SECP256R1())


# ---- the verifier ---------------------------------------------------------------------------------------
def test_a_biometric_only_hardware_key_made_for_this_nonce_is_l3(google, phone):
    got = check(google, google.chain(phone, b"n" * 32), phone, b"n" * 32)
    assert (got.level, got.level_reason, got.security_level) == ("L3", "attested_biometric_only", "tee")
    assert got.chain_sha256.startswith("sha256:") and len(got.chain_sha256) == 71
    assert got.model is None  # a normal app gets no device ids, so no model is claimed


def test_biometric_or_pin_is_l2_and_strongbox_and_model_are_recorded(google, phone):
    got = check(google, google.chain(phone, b"c", auth_type=3, sec=2, brand="samsung", model="SM-S921B"), phone, b"c")
    assert (got.level, got.level_reason, got.security_level, got.model) == ("L2", "attested", "strongbox",
                                                                            "samsung SM-S921B")


@pytest.mark.parametrize(("bad", "reason"), [
    ({"sec": 0}, "software_key"),  # the Keystore's software fallback
    ({"origin": 2}, "exportable"),  # imported: the private key existed outside the chip
    ({"origin": None}, "exportable"),
    ({"no_auth": True}, "no_user_auth"),
    ({"auth_type": None}, "no_user_auth"),
    ({"timeout": 30}, "no_user_auth"),  # one unlock signs for 30 s: not per use
    ({"sw_timeout": 30}, "no_user_auth"),
    ({"auth_type": 1}, "no_biometric"),  # PIN or password only
    ({"boot": 2}, "boot_unverified"),  # unverified OS
    ({"boot": 1}, "boot_unverified"),  # self-signed (custom OS): a founder call, refused for now
    ({"locked": False}, "boot_unverified"),  # unlocked bootloader
    ({"root_of_trust": False}, "boot_unverified"),
    ({"packages": ("com.evil.app",)}, "wrong_app"),
    ({"packages": ()}, "wrong_app"),
    ({"purpose": (0, 1)}, "wrong_key"),  # encrypt / decrypt, not sign
    ({"algorithm": 1}, "wrong_key"),
    ({"curve": 2}, "wrong_key"),
    ({"all_apps": True}, "wrong_key"),
    ({"version": 2}, "too_old"),
])
def test_refusals(google, phone, bad, reason):
    assert refused(lambda: check(google, google.chain(phone, b"c", **bad), phone, b"c")) == reason


def test_wrong_challenge_unknown_root_and_another_key_are_refused(google, phone):
    chain = google.chain(phone, b"old nonce")
    assert refused(lambda: check(google, chain, phone, b"new nonce")) == "wrong_challenge"
    assert refused(lambda: check(google, chain, phone, b"old nonce", roots=FakeGoogle().roots)) == "unknown_root"
    assert refused(lambda: check(google, chain, phone, b"old nonce", roots=())) == "unknown_root"
    other = ec.generate_private_key(ec.SECP256R1())
    assert refused(lambda: check(google, chain, other, b"old nonce")) == "wrong_key"


def test_a_p384_phone_key_is_refused(google):
    p384 = ec.generate_private_key(ec.SECP384R1())
    assert refused(lambda: check(google, google.chain(p384, b"c"), p384, b"c")) == "wrong_key"


def test_a_revoked_intermediate_is_refused(google, phone):
    chain = google.chain(phone, b"c")
    serial = google.intermediate.serial_number
    assert refused(lambda: check(google, chain, phone, b"c", revoked=frozenset({format(serial, "x")}))) == "revoked"
    assert refused(lambda: check(google, chain, phone, b"c", revoked=frozenset({str(serial)}))) == "revoked"


def test_a_forged_leaf_signed_by_a_legitimately_attested_key_is_refused(google, phone):
    """An attacker's own attested phone key (a real signing key in a real chip) signs a made-up leaf that claims
    whatever it likes. The attested key's certificate is not a CA, so the chain stops there."""
    attacker = ec.generate_private_key(ec.SECP256R1())
    real_leaf = google.leaf(attacker, key_description(b"c", auth_type=None, no_auth=True))
    forged = google.leaf(phone, key_description(b"c"), issuer_key=attacker, issuer="Android Keystore Key")
    chain = [c.public_bytes(serialization.Encoding.DER) for c in (forged, real_leaf, google.intermediate, google.root)]
    assert refused(lambda: check(google, chain, phone, b"c")) == "chain_untrusted"


def test_a_statement_outside_the_leaf_an_expired_intermediate_and_a_broken_link_are_refused(google, phone):
    statement = key_description(b"c")
    odd = _ca_cert("Odd Intermediate", google.int_key, "Fake Attestation Root", google.root_key,
                   extra=x509.UnrecognizedExtension(aa.OID_KEY_DESCRIPTION, statement))
    leaf = google.leaf(phone, statement)
    der = [c.public_bytes(serialization.Encoding.DER) for c in (leaf, odd, google.root)]
    assert refused(lambda: check(google, der, phone, b"c")) == "chain_untrusted"
    chain = google.chain(phone, b"c")
    assert refused(lambda: check(google, chain, phone, b"c", now=NOW + timedelta(days=400))) == "chain_untrusted"
    stranger = FakeGoogle()  # the leaf is signed by our intermediate, but the chain names someone else's
    swapped = [chain[0], stranger.intermediate.public_bytes(serialization.Encoding.DER), chain[2]]
    assert refused(lambda: check(google, swapped, phone, b"c")) == "chain_untrusted"


def test_malformed_input_is_refused_without_crashing(google, phone):
    chain = google.chain(phone, b"c")
    for bad in ([chain[0]], chain * 4, [b"", *chain[1:]], [b"\x30\x03abc", *chain[1:]],
                [chain[0][:-5], *chain[1:]], [chain[0] + b"\x00", *chain[1:]], [chain[0], b"junk", chain[2]]):
        assert refused(lambda b=bad: check(google, b, phone, b"c")) == "malformed"
    no_statement = (x509.CertificateBuilder().subject_name(_name("k")).issuer_name(_name("Fake Attestation Intermediate"))
                    .public_key(phone.public_key()).serial_number(2).not_valid_before(NOW).not_valid_after(NOW)
                    .sign(google.int_key, hashes.SHA256()))
    assert refused(lambda: check(google, [no_statement.public_bytes(serialization.Encoding.DER), *chain[1:]],
                                 phone, b"c")) == "malformed"


def _pem_chain(folder: str) -> list[bytes]:
    out = []
    for i in range(4):
        pem = (FIXTURES / folder / f"cert{i}.crt").read_text()
        out.append(base64.b64decode("".join(line for line in pem.splitlines() if "-----" not in line)))
    return out


def test_googles_real_tee_chain_reaches_the_shipped_google_root_and_is_refused_for_missing_user_auth():
    """A real phone-made chain (2018 TEE): the walk accepts Google's 2016 copy of the root because the box trusts
    the root by key, the statement parses, and the key is refused because it signs without any user check."""
    chain = _pem_chain("tee")
    leaf = aa._parse_leaf(chain[0])
    with pytest.raises(aa.AttestationError) as e:
        aa.verify_android(chain, challenge=b"abc", public_key_der=leaf.spki, roots=aa.load_roots(),
                          revoked=aa.load_revoked(), now=datetime(2020, 1, 1, tzinfo=UTC))
    assert e.value.reason == "no_user_auth"


def test_googles_real_strongbox_chain_parses_but_its_preproduction_root_is_not_trusted():
    """Its leaf is encoded in a way a strict X.509 parser refuses; the lenient leaf reader still checks its
    signature, and the chain ends at a root Google never listed."""
    chain = _pem_chain("strongbox")
    leaf = aa._parse_leaf(chain[0])
    with pytest.raises(aa.AttestationError) as e:
        aa.verify_android(chain, challenge=b"abc", public_key_der=leaf.spki, roots=aa.load_roots(),
                          revoked=aa.load_revoked(), now=datetime(2020, 1, 1, tzinfo=UTC))
    assert e.value.reason == "unknown_root"


def test_the_shipped_roots_and_revocation_snapshot_load():
    roots = aa.load_roots()
    assert len(roots) >= 2 and all(r.spki for r in roots)
    doc = json.loads(aa.SHIPPED_ROOTS.read_text())
    assert doc["source"] == "https://android.googleapis.com/attestation/root" and doc["fetched"]
    status = json.loads(aa.SHIPPED_STATUS.read_text())
    assert status["source"] == "https://android.googleapis.com/attestation/status"
    assert len(aa.load_revoked()) > 100


# ---- enrolment through the API ----------------------------------------------------------------------
@pytest.fixture
def ac(settings, clock, executor, tmp_path, google):
    cfg = id_settings(settings, android_attestation_roots_file=google.roots_file(tmp_path / "roots.json"))
    with TestClient(create_app(cfg, clock=clock, executor=executor), client=LOCAL_PEER) as c:
        yield c


def nonce(c: TestClient) -> str:
    r = c.post("/v1/auth/approver-keys/attestation-challenge", headers=csrf(c))
    assert r.status_code == 200, r.text
    return r.json()["challenge"]


def attested_body(google: FakeGoogle, phone_key: PhoneKey, challenge: str, label="Galaxy S24", **bad) -> dict:
    raw = base64.urlsafe_b64decode(challenge + "=" * (-len(challenge) % 4))
    return {"public_key": phone_key.spki, "label": label, "key_kind": "hardware-attested",
            "attestation": {"format": "android-key", "challenge": challenge,
                            "chain": [b64url(c) for c in google.chain(phone_key.key, raw, **bad)]}}


def test_an_attested_phone_key_enrols_at_l3_and_only_digests_are_kept(ac, settings, google):
    ready(ac)
    phone = PhoneKey()
    r = stepped(ac, "POST", "/v1/auth/approver-keys", json=attested_body(google, phone, nonce(ac)))
    assert r.status_code == 201, r.text
    key = r.json()
    assert (key["key_kind"], key["level"], key["level_reason"], key["security_level"]) == \
        ("hardware-attested", "L3", "attested_biometric_only", "tee")
    assert ac.get("/v1/auth/approver-keys").json()[0]["level"] == "L3"
    row = ac.app.state.identity.repo.get(ApproverKeyRow, key["key_id"])
    assert (row.level, row.att_security, row.model) == ("L3", "tee", None)
    event = [e for e in audit_events(settings) if e["event"] == "auth.approver_key.registered"][-1]
    data = event["data"]["payload"]
    assert data["level"] == "L3" and data["chain_sha256"].startswith("sha256:") and data["security_level"] == "tee"
    assert data["root"] == "Fake root (test only)"
    assert row.att_chain_sha256 == data["chain_sha256"]
    # #1706: the chain's serials (leaf, intermediate, root) are kept so each use re-checks revocation.
    assert row.att_serials == ",".join(format(n, "x") for n in (1, google.intermediate.serial_number,
                                                                 google.root.serial_number))
    assert ac.app.state.identity.approver_key_level(row) == (3, None)
    text = json.dumps(event)
    assert "uniqueId" not in text and "verifiedBootKey" not in text and "chain" not in data


def test_a_reported_key_stays_l1(ac):
    ready(ac)
    k = add_key(ac, PhoneKey()).json()
    assert (k["level"], k["level_reason"], k["security_level"]) == ("L1", "not_attested", None)
    s = add_key(ac, PhoneKey(), label="Old tablet", kind="software").json()
    assert (s["level"], s["level_reason"]) == ("L1", "software")


def test_attested_enrolment_refusals(ac, settings, google):
    ready(ac)
    phone = PhoneKey()
    # hardware-attested with no chain, or a chain sent with another kind
    no_chain = {"public_key": phone.spki, "label": "S24", "key_kind": "hardware-attested"}
    assert stepped(ac, "POST", "/v1/auth/approver-keys", json=no_chain).json()["reason"] == "attestation_missing"
    mixed = attested_body(google, phone, nonce(ac)) | {"key_kind": "hardware-reported"}
    assert stepped(ac, "POST", "/v1/auth/approver-keys", json=mixed).json()["reason"] == "attestation_unexpected"
    # a challenge the box never issued
    fake = attested_body(google, phone, b64url(b"x" * 32))
    r = stepped(ac, "POST", "/v1/auth/approver-keys", json=fake)
    assert r.status_code == 422 and r.json()["reason"] == "attestation_refused"
    # a software key; then the same nonce again (single use, spent by the refusal)
    ch = nonce(ac)
    r = stepped(ac, "POST", "/v1/auth/approver-keys", json=attested_body(google, phone, ch, sec=0))
    assert r.json()["reason"] == "attestation_refused" and {"attestation": "software_key"} in r.json()["details"]
    r = stepped(ac, "POST", "/v1/auth/approver-keys", json=attested_body(google, phone, ch))
    assert {"attestation": "challenge_invalid"} in r.json()["details"]
    # a key that signs without asking
    r = stepped(ac, "POST", "/v1/auth/approver-keys", json=attested_body(google, phone, nonce(ac), no_auth=True))
    assert {"attestation": "no_user_auth"} in r.json()["details"]
    assert ac.get("/v1/auth/approver-keys").json() == []
    refusals = [e["data"]["payload"]["reason"] for e in audit_events(settings) if e["event"] == "auth.approver_key.attestation_refused"]
    assert refusals == ["challenge_invalid", "software_key", "challenge_invalid", "no_user_auth"]


def test_a_nonce_from_another_session_does_not_fit(ac, google):
    ready(ac)
    phone = PhoneKey()
    second = new_session_client(ac)
    assert second.post("/v1/auth/login", json={"username": "zeus", "password": PASSWORD}).status_code == 200
    theirs = nonce(second)
    r = stepped(ac, "POST", "/v1/auth/approver-keys", json=attested_body(google, phone, theirs))
    assert r.status_code == 422 and {"attestation": "challenge_invalid"} in r.json()["details"]


def test_the_nonce_is_owner_only_short_lived_and_bounded(ac, clock, google):
    ready(ac)
    adult = enrol(ac, "adult", "ana")
    assert adult.post("/v1/auth/approver-keys/attestation-challenge", headers=csrf(adult)).status_code == 403
    for _ in range(5):
        nonce(ac)
    assert ac.post("/v1/auth/approver-keys/attestation-challenge", headers=csrf(ac)).status_code == 429
    clock.advance(121)  # two minutes: the open ones expire
    ch = nonce(ac)
    clock.advance(121)
    r = stepped(ac, "POST", "/v1/auth/approver-keys", json=attested_body(google, PhoneKey(), ch))
    assert {"attestation": "challenge_invalid"} in r.json()["details"]
