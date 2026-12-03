# SPDX-License-Identifier: Apache-2.0
"""Image provenance rules shared by validate-apps, app-gate and catalogue-build (Market 3.0 task 6).

MARKET-3.md sections 4.2 and 6. An image is P1 only when its signature (cosign) or SLSA provenance
attestation verifies against the signer the app pins in spec.provenance; the box checks it again,
offline, with the trust root the signed catalogue release carries (core appstore/provenance.py).
"""
from __future__ import annotations

import re

from . import common

GITHUB_ISSUER = "https://token.actions.githubusercontent.com"
# Bitnami's free catalogue was withdrawn on 2025-08-28 and the old images get no updates
# (github.com/bitnami/containers/issues/83267): the Docker Hub namespaces bitnami, bitnamilegacy, bitnamisecure.
BITNAMI = re.compile(r"^(?:(?:docker\.io|index\.docker\.io|registry-1\.docker\.io)/)?bitnami(?:legacy|secure)?/")
# P2, known publisher: Docker Official Images, Docker Hardened Images, LinuxServer.io.
KNOWN_PUBLISHERS = ("docker.io/library/", "dhi.io/", "lscr.io/linuxserver/", "ghcr.io/linuxserver/")
SIGNED = ("verified", "failed")  # app-gate's cosign record of an image that publishes a signature


def declared(spec: dict) -> dict[str, dict]:
    """spec.provenance by image repository."""
    return {p["image"]: p for p in spec.get("provenance") or [] if isinstance(p, dict) and "image" in p}


def verify_args(pin: dict | None, owner: str | None) -> list[str]:
    """cosign arguments (before the image) that check who signed: the pinned signer, or else any workflow
    of the upstream's GitHub owner (the gate's older check, which never makes an image P1)."""
    if pin is None:
        return ["verify", "--certificate-identity-regexp", rf"^https://github\.com/{re.escape(owner or '')}/",
                "--certificate-oidc-issuer", GITHUB_ISSUER]
    verb = ["verify-attestation", "--type", "slsaprovenance1"] if pin["kind"] == "attestation" else ["verify"]
    # The identity is pinned exactly or up to a ref (a workflow signs each tag with its own ref). cosign's Go
    # regexp reads Python's escapes of punctuation literally.
    return [*verb, "--certificate-identity-regexp", "^" + re.escape(pin["identity"]),
            "--certificate-oidc-issuer", pin["issuer"]]


def problems(spec: dict, refs: list[str], scan: dict | None) -> list[str]:
    """The validator rules: no Bitnami image; every pinned signer names an image the app runs, once; and an
    image that publishes a signature (the gate's record says so) has its signer pinned."""
    names = list(dict.fromkeys(common.split_image(r)[0] for r in refs))
    out = [f"image {n}: Bitnami images are not allowed (the free catalogue gets no updates since 2025)"
           for n in names if BITNAMI.match(n)]
    pinned = [p.get("image") for p in spec.get("provenance") or [] if isinstance(p, dict)]
    out += [f"spec.provenance names {i} more than once" for i in sorted(set(pinned)) if pinned.count(i) > 1]
    out += [f"spec.provenance names {i}, which the app does not run" for i in pinned if i not in names]
    signed = {common.split_image(str(i.get("ref", "")))[0] for i in (scan or {}).get("images") or []
              if isinstance(i, dict) and i.get("cosign") in SIGNED}
    out += [f"image {n} publishes a signature: pin who signs it in spec.provenance (identity and issuer)"
            for n in names if n in signed and n not in pinned]
    return out
