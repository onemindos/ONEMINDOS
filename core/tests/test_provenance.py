# SPDX-License-Identifier: Apache-2.0
"""Market 3.0 task 6: the box checks provenance offline before an install (appstore/provenance.py).

Three fixture images, as MARKET-3.md section 8 asks: a valid P1, a forged P1 (Blocked) and an unsigned P2.
kubectl is the fake of test_image_fetch.py; the cosign answers are what the pinned cosign v3.1.4 printed on
2026-12-02 (the refusal "no signatures found", exit 10, and a blob download that failed, exit 12), and for a
success the JSON shape cosign documents for `cosign verify`. A real verification on a k3s box is UNVERIFIED.
"""

from __future__ import annotations

import base64
import hashlib
import json
import shutil

import pytest

from conftest import OWNER, action_body, make_client
from onemind_core.appstore import imagescan as im
from onemind_core.appstore import provenance as prov
from test_box_scan import SBOM, with_image
from test_image_fetch import INDEX, FakeKubectl

HEX = hashlib.sha256(INDEX.encode()).hexdigest()
P1_REF = f"ghcr.io/example/signed:1.0@sha256:{HEX}"
P2_REF = f"docker.io/library/postgres:17@sha256:{HEX}"
CLAIM = prov.Claim("cosign", "https://github.com/example/signed/.github/workflows/release.yml@refs/tags/",
                   "https://token.actions.githubusercontent.com")
ROOT = '{"mediaType": "application/vnd.dev.sigstore.trustedroot+json;version=0.1", "tlogs": []}'


def cosign_ok(digest: str) -> str:
    """cosign verify: the checks on stderr, the verified payloads as one JSON line on stdout."""
    payload = [{"critical": {"identity": {"docker-reference": "ghcr.io/example/signed"},
                             "image": {"docker-manifest-digest": digest}, "type": "cosign container image signature"},
                "optional": {"Issuer": CLAIM.issuer, "Subject": CLAIM.identity + "v1.0"}}]
    return (f"\nVerification for {P1_REF} --\nThe following checks were performed on each of these signatures:\n"
            f"  - The cosign claims were validated\n{json.dumps(payload)}\n")


UNSIGNED = "Error: no signatures found\nerror during command execution: no signatures found\n"
OTHER_SIGNER = ("Error: no matching signatures: none of the expected identities matched what was in the certificate, "
                "got subjects [https://github.com/evil/fork/.github/workflows/release.yml@refs/tags/v1.0]\n")
NETWORK = ('Error: no matching signatures: Get "https://production.cloudfront.docker.com/registry-v2/docker/registry/v2/'
           'blobs/sha256/d1/d10c/data": dial tcp: lookup production.cloudfront.docker.com: no such host\n')


def run(ref, *, cosign=None, failed=False, claim=CLAIM, root=ROOT):
    fake = FakeKubectl()
    if cosign is not None:
        fake.logs["provenance"] = cosign
    if failed:
        fake.fail.add("provenance")
    out = im.KubeJobImageScanner(runner=fake, poll_s=0).scan_digest(ref, "amd64", claim=claim, trusted_root=root)
    return fake, out


def test_valid_p1_is_verified_offline_with_the_shipped_trust_root():
    fake, (result, detail, rec) = run(P1_REF, cosign=cosign_ok("sha256:" + HEX))
    assert result == "pass", detail
    assert fake.created == ["resolve", "provenance", "fetch", "clamsync", "offscan"]
    assert rec["entry"]["cosign"] == "verified"
    assert rec["entry"]["provenance"] == {"class": "P1", "cosign": "verified", "claim": {
        "kind": "cosign", "identity": CLAIM.identity, "issuer": CLAIM.issuer}}
    job = next(d for d in fake.jobs.values() if d["metadata"]["labels"]["app.kubernetes.io/component"] == "provenance")
    pod = job["spec"]["template"]
    args = pod["spec"]["containers"][0]["args"]
    assert args[:3] == ["verify", "--trusted-root", "/trust/trusted_root.json"] and args[-1] == P1_REF
    assert args[args.index("--certificate-oidc-issuer") + 1] == CLAIM.issuer
    assert args[args.index("--certificate-identity-regexp") + 1].startswith("^https://github\\.com/example/signed/")
    # The trust root comes from the signed release (a pod annotation read through the downward API), never
    # from Sigstore's servers; the pod reaches only the registry (it is not an offline pod, nothing else changed).
    assert pod["metadata"]["annotations"] == {im.TRUST_ANNOTATION: ROOT}
    assert {"name": "trust", "mountPath": "/trust", "readOnly": True} in pod["spec"]["containers"][0]["volumeMounts"]
    assert im.OFFLINE not in pod["metadata"]["labels"] and pod["spec"]["automountServiceAccountToken"] is False


@pytest.mark.parametrize("cosign, failed", [
    (OTHER_SIGNER, True),                       # signed, by someone else
    (UNSIGNED, True),                           # the catalogue saw a signature; the registry serves none
    (cosign_ok("sha256:" + "f" * 64), False),   # cosign succeeded, for other bytes
])
def test_forged_p1_is_blocked_and_never_copied(cosign, failed):
    fake, (result, detail, rec) = run(P1_REF, cosign=cosign, failed=failed)
    assert result == "fail" and "(Blocked)" in detail and CLAIM.identity in detail
    assert fake.created == ["resolve", "provenance"]  # the image is never copied or scanned
    assert rec["entry"]["provenance"]["class"] == "P3" and rec["entry"]["cosign"] == "refused" and rec["sbom"] is None


def test_unsigned_p2_needs_no_signature_and_runs_no_cosign():
    fake, (result, detail, rec) = run(P2_REF, claim=None, root=None)
    assert result == "pass", detail
    assert "provenance" not in fake.created
    assert rec["entry"]["provenance"] == {"class": "P2", "cosign": "unchecked", "claim": None}


@pytest.mark.parametrize("kw", [{"cosign": NETWORK, "failed": True}, {"cosign": "", "failed": True},
                                {"root": None}, {"claim": prov.Claim("cosign", "https://x", "http://issuer")}])
def test_a_claim_the_box_cannot_check_is_unavailable_never_a_pass(kw):
    fake, (result, detail, rec) = run(P1_REF, **kw)
    assert result == "unavailable" and rec is None, detail
    assert "fetch" not in fake.created


def test_attestation_subject_must_be_the_pinned_digest():
    statement = {"_type": "https://in-toto.io/Statement/v1", "subject": [{"name": "x", "digest": {"sha256": HEX}}]}
    line = json.dumps({"payloadType": "application/vnd.in-toto+json",
                       "payload": base64.b64encode(json.dumps(statement).encode()).decode()})
    att = prov.Claim("attestation", CLAIM.identity, CLAIM.issuer)
    assert prov.cosign_args(P1_REF, att)[:3] == ["verify-attestation", "--type", "slsaprovenance1"]
    assert prov.outcome(True, line, P1_REF, att) == "verified"
    assert prov.outcome(True, line, P1_REF.replace(HEX, "e" * 64), att) == "refused"


# ---- wired into an install: the claim comes from the signed catalogue release the app came from -------------

class ClaimScanner:
    name, arch = "onbox-trivy", "amd64"

    def __init__(self, said):
        self.said, self.calls = said, []

    def scan_digest(self, ref, arch, claim=None, trusted_root=None):
        self.calls.append((ref, claim, trusted_root))
        entry = {"ref": ref, "cosign": self.said, "provenance": prov.record(ref, claim, self.said),
                 "clamav": {"infected": 0, "signatures": "clamav-1.4.6-8700000"}}
        if self.said == "refused":
            return "fail", f"{ref.split('@')[0]}: no such signature verifies (Blocked)", {
                "arch_digest": "sha256:" + "c" * 64, "entry": entry, "sbom": None}
        return "pass", "ok", {"arch_digest": "sha256:" + "c" * 64, "entry": entry, "sbom": SBOM}


def release(settings, tmp_path, version, identity):
    """channel/releases/<version>/ as internal/update/catalog.go leaves it: uptime-kuma without a CI record,
    index.json claiming P1 for its image, and the trust root."""
    channel = tmp_path / "chan"
    rel = channel / "releases" / version
    shutil.copytree(settings.apps_dir / "uptime-kuma", rel / "apps" / "uptime-kuma")
    (rel / "apps" / "uptime-kuma" / "scan.json").unlink()
    with_image(rel / "apps" / "uptime-kuma", P1_REF)
    img = {"ref": "ghcr.io/example/signed", "observed": {"tag": "1.0", "index_digest": "sha256:" + HEX, "archs": ["amd64"]},
           "provenance": {"class": "P1", "kind": "cosign", "identity": identity, "issuer": CLAIM.issuer}}
    (rel / "index.json").write_text(json.dumps({"apiVersion": "onemind.catalogue/v1", "version": version,
                                                "sigstore_trusted_root": "trusted_root.json",
                                                "apps": {"uptime-kuma": {"state": "listed", "images": [img]}}}))
    (rel / "trusted_root.json").write_text(ROOT)
    link = channel / "current"
    if link.is_symlink():
        link.unlink()
    link.symlink_to(f"releases/{version}")
    return channel


def install(c, clock, key):
    r = c.post("/v1/actions", json=action_body(clock, key=key), headers=OWNER)
    assert r.status_code == 201, r.text
    return c.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER)


def test_a_forged_claim_blocks_the_install(settings, clock, executor, tmp_path):
    channel = release(settings, tmp_path, "1.1", CLAIM.identity)
    with make_client(settings, clock, executor, catalog_dir=channel) as c:
        scanner = c.app.state.appstore.image_scanner = ClaimScanner("refused")
        r = install(c, clock, "k1")
    assert r.status_code == 409 and "(Blocked)" in r.json()["message"], r.text
    assert scanner.calls[0] == (P1_REF, CLAIM, ROOT) and executor.calls == []


def test_a_verified_claim_installs_and_a_new_signer_is_checked_again(settings, clock, executor, tmp_path):
    channel = release(settings, tmp_path, "1.1", CLAIM.identity)
    with make_client(settings, clock, executor, catalog_dir=channel) as c:
        scanner = c.app.state.appstore.image_scanner = ClaimScanner("verified")
        assert install(c, clock, "k1").json()["state"] == "succeeded"
        assert len(scanner.calls) == 1  # request and approval share one fresh check
        # The next release names another signer for the same digest: the stored check no longer answers for it.
        other = "https://github.com/example/signed/.github/workflows/other.yml@refs/tags/"
        release(settings, tmp_path, "1.2", other)
        box, app = c.app.state.appstore.box, c.app.state.catalog.get("uptime-kuma")
        assert box.record_for(app) is None
        box.ensure("app.update", app, "request")
        assert len(scanner.calls) == 2 and scanner.calls[-1][1] == prov.Claim("cosign", other, CLAIM.issuer)
