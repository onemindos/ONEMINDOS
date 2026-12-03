# SPDX-License-Identifier: Apache-2.0
"""Market 3.0 task 6: the box checks an image's provenance before an install (MARKET-3.md sections 4.2 to 4.4).

The signed catalogue release (index.json, checked by internal/update/catalog.go before it was activated) gives
each image a provenance class. P1 means the catalogue job verified a signature (cosign) or a SLSA provenance
attestation against the signer the app pins (kind, identity, issuer), and a release with a P1 image carries
Sigstore's trusted_root.json.

In plain words, for each image digest the box scans:
- a P1 claim is checked again on the box: the pinned cosign runs in a hardened Job with the release's trust root
  (--trusted-root: cosign fetches no Sigstore root and asks no Sigstore service; the signature comes from the
  registry, like the image) and the pinned identity and issuer.
  - verified (cosign succeeded and its output names the pinned digest): P1;
  - refused (no signature, another signer, a bad signature): Blocked. "A claimed signature that fails or names
    the wrong identity" proves tampering somewhere, so the digest's scan is stored as a fail with that reason;
  - anything else (the registry or the network failed, the Job did not run): the scan is unavailable. Nothing is
    stored and the approval is refused until the box can check it. A P1 claim never passes unchecked.
- without a P1 claim the image is P2 (a known publisher) or P3, and nothing runs: a missing signature never blocks.
Nothing here installs, approves or runs an app.
"""

from __future__ import annotations

import base64
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

TRUST_FILE = "trusted_root.json"
TRUST_DIR = "/trust"
# P2, known publisher: Docker Official Images, Docker Hardened Images, LinuxServer.io (sdk/tools/applib/provenance.py).
KNOWN_PUBLISHERS = ("docker.io/library/", "dhi.io/", "lscr.io/linuxserver/", "ghcr.io/linuxserver/")
KINDS = ("cosign", "attestation")
HTTPS = re.compile(r"^https://[^\s*]{1,400}$")
# cosign saying it ran and refused. Seen with the pinned cosign v3.1.4: "no signatures found" (exit 10).
REFUSED = ("no signatures found", "no matching signatures", "no matching attestations",
           "none of the expected identities matched", "invalid signature")
# A registry or network failure, never a verdict. cosign v3.1.4 reports a failed signature download as
# "no matching signatures: Get ...: dial tcp: lookup ...: no such host" (exit 12), so these are read first.
TRANSPORT = ("dial tcp", "no such host", "i/o timeout", "connection refused", "connection reset", "tls handshake",
             "context deadline exceeded", "unexpected eof", "toomanyrequests", "service unavailable", "bad gateway")


@dataclass(frozen=True)
class Claim:
    """A P1 claim from the signed catalogue release: how the image is signed and by whom."""

    kind: str
    identity: str
    issuer: str

    def valid(self) -> bool:
        return self.kind in KINDS and bool(HTTPS.match(self.identity)) and bool(HTTPS.match(self.issuer))


def repository(ref: str) -> str:
    """'reg/org/name:tag@sha256:x' -> 'reg/org/name'."""
    name = ref.rsplit("@", 1)[0]
    head, _, last = name.rpartition("/")
    return f"{head}/{last.split(':', 1)[0]}" if head else last.split(":", 1)[0]


def publisher_class(ref: str) -> str:
    return "P2" if repository(ref).startswith(KNOWN_PUBLISHERS) else "P3"


def release_claims(app_dir: Path, channel_dir: Path | None) -> tuple[dict[str, Claim], str | None]:
    """({repository: P1 claim}, the release's trust root text) for an app of the signed catalogue channel, read
    from the release the app's manifest came from. An app from the OS image has no claims."""
    if channel_dir is None:
        return {}, None
    try:
        release = app_dir.resolve(strict=True).parent.parent
        if release.parent != (channel_dir / "releases").resolve(strict=True):
            return {}, None
        index = json.loads((release / "index.json").read_text(encoding="utf-8"))
        images = index["apps"][app_dir.name].get("images") or []
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}, None
    claims = {}
    for img in images:
        prov = img.get("provenance") if isinstance(img, dict) else None
        if isinstance(prov, dict) and prov.get("class") == "P1":
            claims[str(img.get("ref"))] = Claim(str(prov.get("kind")), str(prov.get("identity")), str(prov.get("issuer")))
    root = None
    if claims and index.get("sigstore_trusted_root") == TRUST_FILE:
        try:
            root = (release / TRUST_FILE).read_text(encoding="utf-8")
        except OSError:
            root = None
    return claims, root


def cosign_args(ref: str, claim: Claim) -> list[str]:
    """Verify ref against the pinned signer with the release's trust root. The identity is pinned exactly or up
    to a ref (a workflow signs each tag with its own ref); cosign's Go regexp reads Python's escapes literally."""
    verb = ["verify-attestation", "--type", "slsaprovenance1"] if claim.kind == "attestation" else ["verify"]
    return [*verb, "--trusted-root", f"{TRUST_DIR}/{TRUST_FILE}", "--certificate-identity-regexp",
            "^" + re.escape(claim.identity), "--certificate-oidc-issuer", claim.issuer, ref]


def _names_digest(item: object, kind: str, want: str) -> bool:
    if not isinstance(item, dict):
        return False
    if kind == "cosign":  # a cosign signature payload names the signed manifest digest
        image = item.get("critical", {}).get("image", {}) if isinstance(item.get("critical"), dict) else {}
        return isinstance(image, dict) and image.get("docker-manifest-digest") == want
    try:  # an attestation: a DSSE envelope around an in-toto statement whose subject is the image
        statement = json.loads(base64.b64decode(str(item.get("payload", "")), validate=True))
        subjects = statement.get("subject") or []
    except (ValueError, TypeError, AttributeError):
        return False
    return any(isinstance(s, dict) and isinstance(s.get("digest"), dict)
               and "sha256:" + str(s["digest"].get("sha256")) == want for s in subjects)


def verified(out: str, ref: str, kind: str) -> bool:
    """cosign's JSON output names the pinned digest (a success for other bytes is no success)."""
    want = ref.rsplit("@", 1)[-1]
    for line in (out or "").splitlines():
        line = line.strip()
        if not line.startswith(("[", "{")):
            continue
        try:
            doc = json.loads(line)
        except ValueError:
            continue
        if any(_names_digest(item, kind, want) for item in (doc if isinstance(doc, list) else [doc])):
            return True
    return False


def outcome(ok: bool, out: str, ref: str, claim: Claim) -> str:
    """verified | refused | unavailable for one cosign run."""
    if ok and verified(out, ref, claim.kind):
        return "verified"
    low = (out or "").lower()
    if any(t in low for t in TRANSPORT):
        return "unavailable"
    if ok or any(r in low for r in REFUSED):
        return "refused"
    return "unavailable"


def record(ref: str, claim: Claim | None, result: str) -> dict:
    """The images[] entry's provenance: its class, what cosign said (verified, refused or unchecked) and the claim
    it was checked against. A refused claim is never P1; the scan's fail is what blocks it."""
    klass = "P1" if result == "verified" else publisher_class(ref)
    return {"class": klass, "cosign": result, "claim": asdict(claim) if claim else None}


def covers(entry: dict, claim: Claim | None) -> bool:
    """A stored scan answers for this claim: checked against the same signer, or no claim then and now."""
    prov = entry.get("provenance") if isinstance(entry.get("provenance"), dict) else {}
    return prov.get("claim") == (asdict(claim) if claim else None)
