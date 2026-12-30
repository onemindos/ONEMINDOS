# SPDX-License-Identifier: Apache-2.0
"""The on-box image scanner (CORE-DEPLOY-2): a sandboxed k3s Job that runs a pinned Trivy.

Why on the box: until now the checks that make an image safe to run (vulnerabilities, secrets baked
into layers, a signature) only ran in CI, so an app that is not in the read-only OS image (a
community source, a migrated app, a private deploy) could never be approved: "nothing unscanned
runs" had no scanner to ask. This module moves the same check onto the machine.

How it works, in plain words:
- the scan is a Kubernetes Job in its own namespace (`onemind-scan`). The Job pod is hardened: it
  runs as a non-root user, cannot gain privileges, drops every Linux capability, has a read-only
  root filesystem, a seccomp profile, no service-account token, and a hard deadline. A NetworkPolicy
  lets it reach DNS and the registry on port 443 and nothing else, so a hostile image (which Trivy
  only reads, never runs) has no route to the LAN or the cluster;
- the scanner image and the vulnerability databases are pinned by digest (never a tag), so the box
  scans with exactly the bytes we reviewed. After one online sync (`sync_database`) the databases
  live on a volume and every scan runs with `--skip-db-update --offline-scan`: no database download
  at scan time, so scans keep working without internet access to the Trivy servers;
- the verdict follows the CI gate (sdk/tools/app-gate): a CRITICAL vulnerability that has a fix, or
  a secret in the image, is a `fail`. Anything that goes wrong (Job did not finish, output is not
  JSON, no database yet) is `unavailable`, never `pass`: an unreadable scan is no evidence;
- the result is written in the same shape as apps/*/scan.json, so the existing approval check
  (scan.py, "pass and at most 7 days old") gates the install without any change.

This module never weakens a gate: it only produces the record the gates already read. It never
installs or approves anything.
"""

from __future__ import annotations

import copy
import gzip
import hashlib
import json
import logging
import platform
import re
import subprocess
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from . import provenance as prov

log = logging.getLogger("onemind.imagescan")

NAMESPACE = "onemind-scan"
CACHE_PVC = "trivy-cache"
SCAN_UID = 65532  # "nobody" style user; the volume is group-writable for it via fsGroup

# Pinned by digest (read from the registries on 2026-11-21). Update together, with the pins in
# sdk/tools/ci/install-tools.sh (trivy v0.76.2, cosign v3.1.4) so CI and the box scan alike.
TRIVY_VERSION = "0.76.2"
TRIVY_IMAGE = "ghcr.io/aquasecurity/trivy@sha256:8f6bb947dbc528902e11f2f5be52f7b519f6a39d5d148f41166f2040499768fb"
TRIVY_DB_REPO = "ghcr.io/aquasecurity/trivy-db@sha256:000cc9c23b9ac1e98e5b75477fc44d9616dbfd7c50fa7a16f5b2a35d0fe1b162"
TRIVY_JAVA_DB_REPO = "ghcr.io/aquasecurity/trivy-java-db@sha256:1c9d428182c7ee4f3000466f00a19e2be34789e5ee452a175730bbfd0ffdb797"
COSIGN_IMAGE = "ghcr.io/sigstore/cosign/cosign@sha256:0f06154836d2de34f887a5c273506d52ca43edaa1d9e53e6510fa78a48f69c2d"
# Market 3.0 task 3 (read from the registries on 2026-12-02): regctl (regclient, Apache-2.0, a scratch image
# that runs as non-root) resolves and copies an image; ClamAV 1.4.6 on Debian 13 (the version Debian 13 ships;
# this tag has amd64 and arm64) checks the copy for malware.
REGCTL_IMAGE = "ghcr.io/regclient/regctl@sha256:45b57933c2b67bb1e280b4baaa220ef1ab212c81268ab19589fa1e83719c7c82"
CLAMAV_IMAGE = "docker.io/clamav/clamav@sha256:806639a6e3a45ae1d6f3932722c3e016e5b93452f93d444538f697c39d6af16b"
OFFLINE = "onemind.io/offline"  # a pod with this label gets no network at all (offline_policy_doc)
TRUST_ANNOTATION = "onemind.io/sigstore-trusted-root"  # Market 3.0 task 6: the release's trust root, for cosign
MAX_TRUST_ROOT = 128 * 1024  # well inside the 256 KiB a pod's annotations may hold
IMAGES_DIR, CLAM_DIR = "/cache/images", "/cache/clamav"
# Market 3.0 task 7: the mirrored publisher VEX documents of the catalogue release, one ConfigMap mounted read-only.
# The offline scan reads them as files (--vex FILE). Only this reviewed mirror, shipped in the signed release, may
# suppress a CVE: the publisher's own attestation in the registry (--vex oci) is never applied, because any
# publisher could mark every CVE not_affected and turn its own app Green (second review N-02). Trivy drops a CVE a
# mirrored statement marks not_affected or fixed (and reports it apart with --show-suppressed), so parse_trivy does
# not count it; a suppressed CVE id is still kept (vex_suppressed_cves) so a KEV CVE is never hidden.
VEX_MAP, VEX_DIR = "onemind-vex", "/vex"
CLAM_SYNC_EVERY_S = 86400.0  # fresh ClamAV signatures at most a day old
# freshclam is tried at most this often per scan, with these pauses between tries (issue: e2e 409 scan_unavailable
# "ClamAV signature update failed: ERROR: Initialization error!"). A run that failed for a moment (the CDN, the
# network, the volume) gets another go before the approval is refused; a CDN cool-down (HTTP 429/403) or a run that
# hit its deadline is not retried. Every failure still ends in ScanError: nothing unscanned runs.
CLAM_SYNC_ATTEMPTS = 3
CLAM_SYNC_BACKOFF_S = (20.0, 60.0)
ARCHES = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}
INDEX_TYPES = ("application/vnd.oci.image.index.v1+json", "application/vnd.docker.distribution.manifest.list.v2+json")
DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
# The copy is scanned, then every copy is removed (one scan at a time; the volume is shared with the databases).
# ClamAV exits 1 on a hit: that is a finished scan, so only 2 and above fail the Job. A file past the raised
# limits is reported (Heuristics.Limits.Exceeded), never silently skipped.
CLAMSCAN = ('clamscan --stdout --recursive --infected --alert-exceeds-max=yes --database=' + CLAM_DIR
            + ' --tempdir=/tmp --max-filesize=4000M --max-scansize=4000M --max-files=1000000 "$1"; rc=$?; '
            + 'rm -rf ' + IMAGES_DIR + '/*; [ "$rc" -le 1 ] && exit 0; exit "$rc"')
# freshclam writes the signatures through a second mount of the same volume at /var/lib/clamav (#2399). A host that
# has Debian/Ubuntu's clamav-freshclam package enforces the AppArmor profile /usr/bin/freshclam on every process that
# runs that path from an unconfined container, ours included. That profile only lets freshclam write under
# /var/lib/clamav/**, so at /cache/clamav it is denied creating freshclam.dat and stops with "Initialization error!"
# (seen on every R530 CI runner: apparmor="DENIED" operation="mknod" profile="/usr/bin/freshclam"
# name="/cache/clamav/freshclam.dat"). CLAM_SYNC_DIR is the same folder as CLAM_DIR, where clamscan reads it.
# A run that was killed leaves its download folder (tmp.<random>) behind on the volume: drop those first.
CLAM_MOUNT = "/var/lib/clamav"
CLAM_SYNC_DIR = CLAM_MOUNT + "/clamav"
FRESHCLAM = ('mkdir -p ' + CLAM_SYNC_DIR + ' && rm -rf ' + CLAM_SYNC_DIR + '/tmp.* && printf "DatabaseDirectory '
             + CLAM_SYNC_DIR + '\\nDatabaseMirror database.clamav.net\\n" > /tmp/freshclam.conf'
             + ' && exec freshclam --stdout --config-file=/tmp/freshclam.conf')

# A ClamAV signature mirror on the owner's network (ONEMIND_APPSTORE_CLAMAV_MIRROR; issue #2399 follow-up): an
# http(s) URL with an IPv4 address and an optional port, for example a cvdupdate server or a plain folder of
# daily/main/bytecode.cvd behind a web server. freshclam then downloads from it (PrivateMirror) instead of the
# internet CDN. It weakens nothing: freshclam checks the ClamAV signing key on every .cvd it downloads and refuses one
# that does not verify ("Can't verify database integrity"), whichever server sent it. The address must be a literal
# IPv4 address so the box can allow exactly that address and port to the signature update and nothing else.
MIRROR_RE = re.compile(r"^(https?)://((?:[0-9]{1,3}\.){3}[0-9]{1,3})(?::([0-9]{1,5}))?/?$")
CLAM_MIRROR_POLICY = "clam-mirror"


def parse_mirror(url: str) -> tuple[str, str, int] | None:
    """(scheme, IPv4 address, port) of a ClamAV mirror URL, None for "" (the internet CDN). ValueError otherwise."""
    if not url:
        return None
    m = MIRROR_RE.match(url)
    if not m or any(int(o) > 255 for o in m.group(2).split(".")):
        raise ValueError("ONEMIND_APPSTORE_CLAMAV_MIRROR must be http(s)://<IPv4 address>[:port]")
    port = int(m.group(3) or (443 if m.group(1) == "https" else 80))
    if not 1 <= port <= 65535:
        raise ValueError("ONEMIND_APPSTORE_CLAMAV_MIRROR has a port outside 1-65535")
    return m.group(1), m.group(2), port


def freshclam_command(mirror: str = "") -> str:
    """The signature update: from the internet CDN (FRESHCLAM), or with a mirror only from that mirror."""
    found = parse_mirror(mirror)
    if found is None:
        return FRESHCLAM
    scheme, ip, port = found
    return FRESHCLAM.replace("DatabaseMirror database.clamav.net", f"PrivateMirror {scheme}://{ip}:{port}")


def clam_mirror_policy_doc(mirror: str = "") -> dict:
    """Lets the signature update pod (and no other) reach the mirror's one address and port. Without a mirror the
    policy allows nothing (NetworkPolicies only add allowances), so removing the setting removes the allowance."""
    found = parse_mirror(mirror)
    egress = [] if found is None else [{"to": [{"ipBlock": {"cidr": f"{found[1]}/32"}}],
                                        "ports": [{"protocol": "TCP", "port": found[2]}]}]
    return {"apiVersion": "networking.k8s.io/v1", "kind": "NetworkPolicy",
            "metadata": {"name": CLAM_MIRROR_POLICY, "namespace": NAMESPACE, "labels": _labels("policy")},
            "spec": {"podSelector": {"matchLabels": {"app.kubernetes.io/component": "clamsync"}},
                     "policyTypes": ["Egress"], "egress": egress}}

# Private, link-local and carrier-grade-NAT ranges the scan Job may never reach (built from parts so no
# address literal sits in the source).
NOT_REACHABLE = tuple(f"{a}.{b}.0.0/{n}" for a, b, n in ((10, 0, 8), (172, 16, 12), (192, 168, 16), (169, 254, 16),
                                                        (100, 64, 10)))
ANY_V4 = "0.0.0.0/0"

UID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")  # a Kubernetes object uid
IMAGE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,200}@sha256:[0-9a-f]{64}$")
MAX_LOG_BYTES = 32 * 1024 * 1024
# The kubelet's reasons for a container whose image it cannot get. A scan Job's pod in one of these never starts by
# itself on a box without internet (the scanner images are pulled on first use, not shipped), and the Job would only
# end at its activeDeadlineSeconds: 5 minutes for a resolve job, 25 for a scan, all of it inside the request or
# approval that asked for the scan (train alpha-4: F47's POST /v1/actions for a preloaded app timed out). Reading the
# pod's waiting reason ends the wait at the first refused pull instead; the scan is then unavailable, which a request
# survives and an approval reports (boxscan.py).
PULL_FAILED = frozenset({"ErrImagePull", "ImagePullBackOff", "InvalidImageName", "ErrImageNeverPull",
                         "ImageInspectError", "SignatureValidationFailed"})
MAX_CVES = 5000  # CVE ids kept per image entry

Runner = Callable[..., "subprocess.CompletedProcess[str]"]


class ScanError(Exception):
    """The scan could not be completed (its message is safe to show; it carries no secrets)."""


# ---- the Job documents ---------------------------------------------------------------------------

def _labels(kind: str) -> dict[str, str]:
    return {"app.kubernetes.io/name": "onemind-image-scan", "app.kubernetes.io/component": kind}


def namespace_docs() -> list[dict]:
    """Namespace (restricted pod security), default-deny + minimal egress policy, and the DB volume."""
    ns = {
        "apiVersion": "v1", "kind": "Namespace",
        "metadata": {"name": NAMESPACE, "labels": {
            **_labels("namespace"),
            "onemind.io/app": "onemind-image-scan",  # the gateway fence (deploy/k8s/gateway-rbac.yaml) requires it
            "pod-security.kubernetes.io/enforce": "restricted",
            "pod-security.kubernetes.io/audit": "restricted",
            "pod-security.kubernetes.io/warn": "restricted",
        }},
    }
    policy = {
        "apiVersion": "networking.k8s.io/v1", "kind": "NetworkPolicy",
        "metadata": {"name": "scan-egress", "namespace": NAMESPACE, "labels": _labels("policy")},
        "spec": {
            # Every pod but the offline scan; no ingress rule: nothing may connect in.
            "podSelector": {"matchExpressions": [{"key": OFFLINE, "operator": "DoesNotExist"}]},
            "policyTypes": ["Ingress", "Egress"],
            "egress": [
                {"to": [{"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": "kube-system"}}}],
                 "ports": [{"protocol": "UDP", "port": 53}, {"protocol": "TCP", "port": 53}]},
                # Registries only on 443, and never the private ranges, so a scan cannot probe the LAN.
                {"to": [{"ipBlock": {"cidr": ANY_V4, "except": list(NOT_REACHABLE)}}],
                 "ports": [{"protocol": "TCP", "port": 443}]},
            ],
        },
    }
    pvc = {
        "apiVersion": "v1", "kind": "PersistentVolumeClaim",
        "metadata": {"name": CACHE_PVC, "namespace": NAMESPACE, "labels": _labels("cache")},
        "spec": {"accessModes": ["ReadWriteOnce"], "resources": {"requests": {"storage": "4Gi"}}},
    }
    return [ns, policy, pvc]


def offline_policy_doc() -> dict:
    """The offline scan pod gets no ingress and no egress, not even DNS: it only reads the local copy."""
    return {"apiVersion": "networking.k8s.io/v1", "kind": "NetworkPolicy",
            "metadata": {"name": "scan-offline", "namespace": NAMESPACE, "labels": _labels("policy")},
            "spec": {"podSelector": {"matchLabels": {OFFLINE: "true"}}, "policyTypes": ["Ingress", "Egress"]}}


def job_doc(name: str, kind: str, image: str, args: list[str], *, deadline_s: int, command: list[str] | None = None,
            cache: bool = True) -> dict:
    """One hardened, run-once Job. `args` are the container args (the image entrypoint is Trivy/cosign)."""
    container: dict[str, Any] = {
        "name": kind, "image": image, "args": args,
        "imagePullPolicy": "IfNotPresent",
        "securityContext": {
            "allowPrivilegeEscalation": False, "privileged": False, "readOnlyRootFilesystem": True,
            "runAsNonRoot": True, "runAsUser": SCAN_UID, "runAsGroup": SCAN_UID,
            "capabilities": {"drop": ["ALL"]}, "seccompProfile": {"type": "RuntimeDefault"},
        },
        "resources": {"requests": {"cpu": "100m", "memory": "256Mi"}, "limits": {"cpu": "2", "memory": "2Gi"}},
        "env": [{"name": "HOME", "value": "/tmp"}, {"name": "TMPDIR", "value": "/tmp"}],
        "volumeMounts": [{"name": "tmp", "mountPath": "/tmp"}],
    }
    volumes: list[dict] = [{"name": "tmp", "emptyDir": {"sizeLimit": "4Gi"}}]
    if command:
        container["command"] = command
    if cache:
        container["volumeMounts"].append({"name": "cache", "mountPath": "/cache"})
        volumes.append({"name": "cache", "persistentVolumeClaim": {"claimName": CACHE_PVC}})
    return {
        "apiVersion": "batch/v1", "kind": "Job",
        "metadata": {"name": name, "namespace": NAMESPACE, "labels": _labels(kind)},
        "spec": {
            "backoffLimit": 0, "activeDeadlineSeconds": deadline_s, "ttlSecondsAfterFinished": 600,
            "template": {
                "metadata": {"labels": _labels(kind)},
                "spec": {
                    "restartPolicy": "Never", "automountServiceAccountToken": False,
                    "hostNetwork": False, "hostPID": False, "hostIPC": False, "enableServiceLinks": False,
                    "securityContext": {"runAsNonRoot": True, "fsGroup": SCAN_UID,
                                        "seccompProfile": {"type": "RuntimeDefault"}},
                    "containers": [container], "volumes": volumes,
                },
            },
        },
    }


def clamsync_doc(name: str, mirror: str = "") -> dict:
    """The ClamAV signature update (from the owner's mirror when one is set, see freshclam_command): the cache volume
    is also mounted at CLAM_MOUNT, where a host's freshclam AppArmor profile lets freshclam write (see FRESHCLAM)."""
    doc = job_doc(name, "clamsync", CLAMAV_IMAGE, [], command=["sh", "-c", freshclam_command(mirror)], deadline_s=900)
    doc["spec"]["template"]["spec"]["containers"][0]["volumeMounts"].append({"name": "cache", "mountPath": CLAM_MOUNT})
    return doc


def vex_args(vex: tuple[str, ...] | list[str] = ()) -> list[str]:
    """Trivy's VEX flags: only the mirrored files of the signed release, never the registry's attestation."""
    return ["--show-suppressed"] + [a for n in vex for a in ("--vex", f"{VEX_DIR}/{n}")]


def trivy_scan_args(ref: str) -> list[str]:
    """Scan of a remote image: the database is on the volume; only the registry is read at scan time. No VEX
    is applied: the publisher's own attestation never lowers the count (N-02)."""
    return ["image", "--quiet", "--format", "json", "--scanners", "vuln,secret", "--image-src", "remote",
            "--cache-dir", "/cache", "--skip-db-update", "--skip-java-db-update", "--offline-scan",
            "--skip-version-check", "--timeout", "20m", ref]


def trivy_sync_args() -> list[str]:
    return ["image", "--quiet", "--download-db-only", "--cache-dir", "/cache", "--db-repository", TRIVY_DB_REPO]


def trivy_java_sync_args() -> list[str]:
    return ["image", "--quiet", "--download-java-db-only", "--cache-dir", "/cache",
            "--java-db-repository", TRIVY_JAVA_DB_REPO]


def trivy_sbom_args(path: str) -> list[str]:
    """Match an SBOM against the vulnerability database already on the volume: nothing is downloaded."""
    return ["sbom", "--quiet", "--format", "json", "--scanners", "vuln", "--cache-dir", "/cache", "--skip-db-update",
            "--skip-java-db-update", "--offline-scan", "--skip-version-check", "--timeout", "20m", path]


SBOM_MAX = 900 * 1024  # a ConfigMap holds at most 1 MiB


def fixable_critical(raw: str) -> list[str]:
    """The sorted ids of every CRITICAL vulnerability with a fix in a Trivy JSON report."""
    start = raw.find("{")
    if start < 0:
        raise ScanError("the scanner printed no JSON")
    try:
        doc, _ = json.JSONDecoder().raw_decode(raw[start:])
    except ValueError as exc:
        raise ScanError("the scanner output is not valid JSON") from exc
    if not isinstance(doc, dict) or "Results" not in doc and "SchemaVersion" not in doc:
        raise ScanError("the scanner output is not a Trivy report")
    return sorted({str(v.get("VulnerabilityID")) for res in doc.get("Results") or []
                   for v in res.get("Vulnerabilities") or []
                   if v.get("Severity") == "CRITICAL" and v.get("FixedVersion")})


def host_arch() -> str:
    machine = platform.machine().lower()
    return ARCHES.get(machine, machine)


def _hex(ref: str) -> str:
    return ref.rsplit("@sha256:", 1)[1]


def resolve_args(ref: str) -> list[str]:
    return ["manifest", "get", "--format", "raw-body", ref]


def fetch_args(ref: str, arch: str) -> list[str]:
    return ["image", "copy", "--platform", f"linux/{arch}", ref, f"ocidir://{IMAGES_DIR}/{_hex(ref)}"]


def trivy_input_args(ref: str, fmt: str, vex: tuple[str, ...] | list[str] = ()) -> list[str]:
    """Offline scan of the local copy (an OCI layout): no registry, no database download. `vex` names the
    mirrored VEX files (in VEX_DIR) the CVE scan applies; the SBOM is not filtered."""
    return ["image", "--quiet", "--format", fmt, "--scanners", "vuln,secret" if fmt == "json" else "vuln",
            "--input", f"{IMAGES_DIR}/{_hex(ref)}", "--cache-dir", "/cache", "--skip-db-update",
            "--skip-java-db-update", "--offline-scan", "--skip-version-check", "--timeout", "20m",
            *(vex_args(vex) if fmt == "json" else [])]


def vex_map_doc(docs: dict[str, str]) -> dict:
    """The ConfigMap holding the mirrored VEX documents (empty when the release has none)."""
    return {"apiVersion": "v1", "kind": "ConfigMap",
            "metadata": {"name": VEX_MAP, "namespace": NAMESPACE, "labels": _labels("vex")}, "data": dict(docs)}


def sbom_map_doc(job_name: str, job_uid: str, sbom_json: str) -> dict:
    """The rematch SBOM as a ConfigMap owned by its Job (same name), so it is removed with the Job.
    blockOwnerDeletion is false: true would need update on jobs/finalizers under
    OwnerReferencesPermissionEnforcement, and nothing has to wait for this ConfigMap."""
    return {"apiVersion": "v1", "kind": "ConfigMap",
            "metadata": {"name": job_name, "namespace": NAMESPACE, "labels": _labels("rematch"),
                         "ownerReferences": [{"apiVersion": "batch/v1", "kind": "Job", "name": job_name,
                                              "uid": job_uid, "controller": False,
                                              "blockOwnerDeletion": False}]},
            "data": {"sbom.json": sbom_json}}


def offline_scan_doc(name: str, ref: str, deadline_s: int, vex: tuple[str, ...] | list[str] = ()) -> dict:
    """One pod with no network: Trivy for CVEs and secrets, Trivy for the CycloneDX SBOM, then ClamAV.
    The two Trivy runs are init containers so they never share the cache at the same time."""
    doc = job_doc(name, "offscan", TRIVY_IMAGE, trivy_input_args(ref, "json", vex), deadline_s=deadline_s)
    tmpl = doc["spec"]["template"]
    tmpl["spec"]["volumes"].append({"name": "vex", "configMap": {"name": VEX_MAP, "optional": True}})
    tmpl["spec"]["containers"][0]["volumeMounts"].append({"name": "vex", "mountPath": VEX_DIR, "readOnly": True})
    tmpl["metadata"]["labels"][OFFLINE] = "true"
    vuln = tmpl["spec"]["containers"][0]
    vuln["name"] = "vuln"
    sbom = {**copy.deepcopy(vuln), "name": "sbom", "args": trivy_input_args(ref, "cyclonedx")}
    clam = {**copy.deepcopy(vuln), "name": "clamav", "image": CLAMAV_IMAGE,
            "command": ["sh", "-c", CLAMSCAN, "clamscan"], "args": [f"{IMAGES_DIR}/{_hex(ref)}"]}
    tmpl["spec"]["initContainers"], tmpl["spec"]["containers"] = [vuln, sbom], [clam]
    return doc


def parse_manifest(raw: str, ref: str, arch: str) -> str:
    """The digest of ref's build for arch, after checking the registry served exactly the pinned bytes."""
    want = ref.rsplit("@", 1)[1]
    if not any("sha256:" + hashlib.sha256(b).hexdigest() == want for b in (raw.encode(), raw.rstrip("\n").encode())):
        raise ScanError("the registry answered with other bytes than the pinned digest")
    try:
        doc = json.loads(raw)
    except ValueError as exc:
        raise ScanError("the image manifest is not JSON") from exc
    if not isinstance(doc, dict):
        raise ScanError("the image manifest is not a JSON object")
    if doc.get("mediaType") not in INDEX_TYPES and not isinstance(doc.get("manifests"), list):
        return want  # a single-arch image: the pinned digest is the build
    for m in doc.get("manifests") or []:
        plat = m.get("platform") if isinstance(m, dict) and isinstance(m.get("platform"), dict) else {}
        if plat.get("os") == "linux" and plat.get("architecture") == arch and DIGEST_RE.match(str(m.get("digest"))):
            return m["digest"]
    raise ScanError(f"the image has no linux/{arch} build, so it cannot run on this machine")


def parse_clamscan(raw: str) -> dict:
    """clamscan's summary to {infected, signatures}. No summary or no signatures is never "clean"."""
    infected = re.search(r"^Infected files:\s*(\d+)\s*$", raw or "", re.M)
    known = re.search(r"^Known viruses:\s*(\d+)\s*$", raw or "", re.M)
    if not infected or not known:
        raise ScanError("ClamAV printed no scan summary")
    if int(known.group(1)) == 0:
        raise ScanError("ClamAV has no signatures yet")
    over = sum(1 for ln in raw.splitlines() if "Heuristics.Limits.Exceeded" in ln and ln.endswith(" FOUND"))
    if over:
        raise ScanError(f"{over} file(s) in the image are larger than ClamAV's scan limits; the image was not fully checked")
    engine = re.search(r"^Engine version:\s*(\S+)", raw, re.M)
    return {"infected": int(infected.group(1)),
            "signatures": f"clamav-{engine.group(1) if engine else 'unknown'}-{known.group(1)}"}


def parse_sbom(raw: str) -> bytes:
    """The CycloneDX document Trivy printed, gzip-compressed for the database."""
    start = (raw or "").find("{")
    try:
        doc, _ = json.JSONDecoder().raw_decode(raw[start:]) if start >= 0 else (None, 0)
    except ValueError as exc:
        raise ScanError("the SBOM is not valid JSON") from exc
    if not isinstance(doc, dict) or doc.get("bomFormat") != "CycloneDX":
        raise ScanError("the scanner printed no CycloneDX SBOM")
    return gzip.compress(json.dumps(doc, separators=(",", ":")).encode(), mtime=0)


def provenance_doc(name: str, ref: str, claim: prov.Claim, trusted_root: str) -> dict:
    """Market 3.0 task 6: cosign checks a P1 claim. It reaches only the registry (scan-egress) and reads the
    signed release's trust root from a pod annotation through a downward API volume, so the gateway's narrow
    rights in onemind-scan (Jobs, policy, volume) stay as they are."""
    doc = job_doc(name, "provenance", COSIGN_IMAGE, prov.cosign_args(ref, claim), deadline_s=300, cache=False)
    tmpl = doc["spec"]["template"]
    tmpl["metadata"]["annotations"] = {TRUST_ANNOTATION: trusted_root}
    tmpl["spec"]["volumes"].append({"name": "trust", "downwardAPI": {"items": [
        {"path": prov.TRUST_FILE, "fieldRef": {"fieldPath": f"metadata.annotations['{TRUST_ANNOTATION}']"}}]}})
    tmpl["spec"]["containers"][0]["volumeMounts"].append({"name": "trust", "mountPath": prov.TRUST_DIR, "readOnly": True})
    return doc


def cosign_args(ref: str) -> list[str]:
    # "Is there any valid keyless signature?" Informational, like app-gate: unsigned does not fail.
    return ["verify", "--certificate-identity-regexp", ".*", "--certificate-oidc-issuer-regexp", ".*", ref]


# ---- reading Trivy's answer ----------------------------------------------------------------------

def parse_trivy(raw: str, ref: str) -> dict:
    """Trivy JSON (possibly preceded by log lines) to the app-gate `images[]` entry, minus clamav/archs."""
    start = raw.find("{")
    if start < 0:
        raise ScanError("the scanner printed no JSON")
    try:
        doc, _ = json.JSONDecoder().raw_decode(raw[start:])
    except ValueError as exc:
        raise ScanError("the scanner output is not valid JSON") from exc
    if not isinstance(doc, dict) or "Results" not in doc and "SchemaVersion" not in doc:
        raise ScanError("the scanner output is not a Trivy report")
    vulns: dict[tuple, dict] = {}
    secrets: set[tuple] = set()
    suppressed: set[tuple] = set()
    for res in doc.get("Results") or []:
        # A finding a VEX statement suppressed is listed apart (--show-suppressed) and is never counted.
        for m in res.get("ExperimentalModifiedFindings") or []:
            f = m.get("Finding") or {}
            suppressed.add((f.get("VulnerabilityID"), f.get("PkgName"), f.get("InstalledVersion")))
        for v in res.get("Vulnerabilities") or []:
            vulns[(v.get("VulnerabilityID"), v.get("PkgName"), v.get("InstalledVersion"))] = v
        for s in res.get("Secrets") or []:
            secrets.add((res.get("Target"), s.get("RuleID"), s.get("StartLine")))
    crit = [v for v in vulns.values() if v.get("Severity") == "CRITICAL"]
    fixable = [v for v in crit if v.get("FixedVersion")]
    return {
        "ref": ref,
        "trivy": {"version": TRIVY_VERSION, "critical_fixable": len(fixable), "critical": len(crit),
                  "high": sum(1 for v in vulns.values() if v.get("Severity") == "HIGH")},
        "secrets": len(secrets),
        # Every CVE id still counted (the KEV row of risk.py looks them up) and how many a VEX statement removed.
        "cves": sorted({str(i[0]) for i in vulns if i[0]})[:MAX_CVES],
        "vex_suppressed": len(suppressed - set(vulns)),
        # The CVE ids a mirrored VEX statement suppressed: not counted, but the KEV row still sees them (N-02).
        "vex_suppressed_cves": sorted({str(i[0]) for i in suppressed - set(vulns) if i[0]})[:MAX_CVES],
    }


def verdict(entries: list[dict]) -> tuple[str, str]:
    bad = [e for e in entries if e["trivy"]["critical_fixable"] or e["secrets"]]
    if bad:
        parts = [f"{e['ref'].split('@')[0]}: {e['trivy']['critical_fixable']} fixable CRITICAL, {e['secrets']} secret(s)"
                 for e in bad]
        return "fail", "; ".join(parts)[:300]
    return "pass", f"{len(entries)} image(s): no fixable CRITICAL vulnerability, no secret"


def scan_json(entries: list[dict], result: str, now: datetime, *, licence: dict | None = None) -> dict:
    """The record apps/*/scan.json holds (scan.py reads result and scanned_at; ClamAV is not run on the box)."""
    out: dict[str, Any] = {
        "scanned_at": now.isoformat().replace("+00:00", "Z"), "result": result,
        "images": [{**e, "scanner": "onbox-trivy"} for e in entries],
        "smoke": "unchecked",
    }
    if licence:
        out["licence"] = licence
    return out


def write_scan_json(app_dir: Path, record: dict) -> None:
    """Atomically replace scan.json (a reader never sees half a file)."""
    tmp = app_dir / f".scan.json.{uuid.uuid4().hex[:8]}"
    tmp.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    tmp.replace(app_dir / "scan.json")


# ---- the scanner ---------------------------------------------------------------------------------

@dataclass
class KubeJobImageScanner:
    """ImageScanner (sources.py) that runs Trivy as a Job. One scan at a time (one volume, one node)."""

    kubectl: str = "kubectl"
    runner: Runner = subprocess.run
    job_timeout_s: int = 1500
    cosign: bool = True
    poll_s: float = 2.0
    _clock: Callable[[], float] = field(default=time.monotonic, repr=False)
    _sleep: Callable[[float], None] = field(default=time.sleep, repr=False)
    name: str = "onbox-trivy"
    last_entries: list[dict] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _ready: bool = field(default=False, repr=False)
    _synced: bool = field(default=False, repr=False)
    _synced_at: float | None = field(default=None, repr=False)  # monotonic time of the last database sync (rematch)
    _vex_applied: bool = field(default=False, repr=False)
    _clam_at: float | None = field(default=None, repr=False)  # monotonic time of the last ClamAV signature update
    vex: dict[str, str] = field(default_factory=dict)  # the release's mirrored VEX documents (set_vex)
    arch: str = field(default_factory=host_arch)  # the CPU arch the box scans for (the hub; task 9 adds a node)
    clam_mirror: str = ""  # ONEMIND_APPSTORE_CLAMAV_MIRROR: freshclam's only source when set (parse_mirror)

    # -- kubectl plumbing
    def _kc(self, *args: str, stdin: str | None = None, timeout: float = 60) -> subprocess.CompletedProcess:
        try:
            cp = self.runner([self.kubectl, *args], input=stdin, capture_output=True, text=True,
                             timeout=timeout, check=False)
        except FileNotFoundError as exc:
            raise ScanError(f"{self.kubectl} not found on PATH") from exc
        except subprocess.TimeoutExpired as exc:
            raise ScanError(f"kubectl {args[0]} timed out after {timeout:.0f}s") from exc
        return cp

    def _apply(self, docs: list[dict]) -> None:
        text = "---\n".join(yaml.safe_dump(d) for d in docs)
        cp = self._kc("apply", "--server-side", "--field-manager=onemind-gateway", "--force-conflicts", "-f", "-", stdin=text)
        if cp.returncode != 0:
            raise ScanError(f"could not set up the scan namespace: {_last(cp.stderr)}")

    def ensure_namespace(self) -> None:
        if not self._ready:
            self._apply(namespace_docs() + [offline_policy_doc(), clam_mirror_policy_doc(self.clam_mirror)])
            self._ready = True

    def _run_job(self, doc: dict, wait_s: int, containers: tuple[str, ...] = (),
                 on_created: Callable[[str], None] | None = None) -> tuple[bool, Any]:
        """Create the Job, wait, return (succeeded, stdout of its pod), or with `containers` a dict of
        each named container's stdout. Always deletes the Job. `on_created` gets the new Job's uid
        before the wait (rematch_sbom hangs its ConfigMap on it)."""
        name = doc["metadata"]["name"]
        try:
            extra = ("-o", "jsonpath={.metadata.uid}") if on_created else ()
            cp = self._kc("create", "-f", "-", *extra, stdin=yaml.safe_dump(doc))
            if cp.returncode != 0:
                raise ScanError(f"could not start the scan job: {_last(cp.stderr)}")
            if on_created:
                uid = (cp.stdout or "").strip()
                if not UID_RE.match(uid):
                    raise ScanError("the scan job came back without a usable uid")
                on_created(uid)
            ok, why = self._await_job(name, wait_s)
            if containers:
                return ok, {c: (self._kc("logs", "-n", NAMESPACE, f"job/{name}", "-c", c, timeout=120).stdout
                                or "")[:MAX_LOG_BYTES] for c in containers}
            logs = self._kc("logs", "-n", NAMESPACE, f"job/{name}", timeout=120)
            out = (logs.stdout or "")[:MAX_LOG_BYTES]
            if not ok and not out.strip():
                out = logs.stderr or why
            return ok, out
        finally:
            self._kc("delete", "-n", NAMESPACE, "job", name, "--ignore-not-found", "--wait=false")

    def _await_job(self, name: str, wait_s: int) -> tuple[bool, str]:
        """Poll until the Job Succeeded or Failed (whichever comes first); (succeeded, reason if not).

        Not `kubectl wait --for=condition=complete`: a failed Job never becomes Complete, so that
        command sleeps until its timeout (25 minutes here) while the one global lock is held. Polling
        `.status` returns the moment either end state is reached. A Job that vanished is an error."""
        deadline = self._clock() + wait_s
        while True:
            cp = self._kc("get", "-n", NAMESPACE, f"job/{name}", "-o",
                          "jsonpath={.status.succeeded}/{.status.failed}", timeout=30)
            if cp.returncode != 0:
                raise ScanError(f"lost track of the scan job: {_last(cp.stderr)}")
            done, _, failed = (cp.stdout or "").strip().partition("/")
            if done.isdigit() and int(done) > 0:
                return True, ""
            if failed.isdigit() and int(failed) > 0:
                return False, "the job failed"
            pull = self._pull_failure(name)
            if pull:
                return False, f"the scanner image could not be pulled ({pull}); is the box offline?"
            if self._clock() >= deadline:
                return False, f"the job did not finish within {wait_s}s"
            self._sleep(self.poll_s)

    def _pull_failure(self, name: str) -> str | None:
        """The kubelet's reason when a container of the Job's pod cannot get its image (PULL_FAILED), else None.
        A pod not created yet, or a read that fails, is None: the poll goes on and the deadline still holds."""
        try:
            cp = self._kc("get", "pods", "-n", NAMESPACE, "-l", f"job-name={name}", "-o",
                          "jsonpath={.items[*].status..waiting.reason}", timeout=30)
        except ScanError:
            return None
        if cp.returncode != 0:
            return None
        return next((r for r in (cp.stdout or "").split() if r in PULL_FAILED), None)

    @staticmethod
    def _job_name(kind: str, ref: str) -> str:
        return f"{kind}-{hashlib.sha256(ref.encode()).hexdigest()[:10]}-{uuid.uuid4().hex[:5]}"

    # -- public
    def sync_database(self) -> None:
        """Download the pinned vulnerability databases onto the volume (the only step that needs internet)."""
        with self._lock:
            self._sync_locked()
            self._synced = True

    def _sync_locked(self) -> None:
        self.ensure_namespace()
        for kind, args in (("dbsync", trivy_sync_args()), ("javasync", trivy_java_sync_args())):
            ok, out = self._run_job(job_doc(self._job_name(kind, kind), kind, TRIVY_IMAGE, args,
                                            deadline_s=self.job_timeout_s), self.job_timeout_s)
            if not ok:
                raise ScanError(f"database sync ({kind}) failed: {_last(out)}")

    def _scan_one(self, ref: str) -> tuple[bool, str]:
        return self._run_job(job_doc(self._job_name("scan", ref), "scan", TRIVY_IMAGE, trivy_scan_args(ref),
                                     deadline_s=self.job_timeout_s), self.job_timeout_s)

    def signature(self, ref: str) -> str:
        """signed | unsigned | unknown. Informational (CI records it the same way); never gates."""
        ok, _ = self._run_job(job_doc(self._job_name("cosign", ref), "cosign", COSIGN_IMAGE, cosign_args(ref),
                                      deadline_s=300, cache=False), 300)
        return "signed" if ok else "unsigned"

    def scan_images(self, images: list[str]) -> tuple[str, str, list[dict]]:
        """(pass | fail | unavailable, detail, scan.json images[] entries)."""
        if not images:
            return "pass", "the app uses no images", []
        bad = [i for i in images if not IMAGE_RE.match(i)]
        if bad:  # never pass a name through to a command line unless it is a digest-pinned reference
            return "unavailable", "an image reference is not digest-pinned or has odd characters", []
        entries: list[dict] = []
        try:
            with self._lock:
                self.ensure_namespace()
                for ref in images:
                    ok, out = self._scan_one(ref)
                    if not ok and _db_missing(out) and not self._synced:
                        # First use on this box: fetch the pinned database once, then scan offline from then on.
                        # Mark it done only after it worked: a network blip must not lock the scanner out
                        # until the gateway restarts. A failed sync raises ScanError (-> "unavailable") and
                        # the next scan tries again.
                        self._sync_locked()
                        self._synced = True
                        ok, out = self._scan_one(ref)
                    if not ok:
                        raise ScanError(f"scan of {ref.split('@')[0]} did not finish: {_last(out)}")
                    entry = parse_trivy(out, ref)
                    entry["cosign"] = self.signature(ref) if self.cosign else "unchecked"
                    entries.append(entry)
        except ScanError as exc:
            log.warning("image scan unavailable: %s", exc)
            return "unavailable", str(exc)[:300], []
        result, detail = verdict(entries)
        self.last_entries = entries
        return result, detail, entries

    # -- Market 3.0 task 3: resolve, copy, then scan the copy with no network (one image digest at a time)
    def scan_digest(self, ref: str, arch: str, claim: prov.Claim | None = None,
                    trusted_root: str | None = None) -> tuple[str, str, dict | None]:
        """(pass | fail | unavailable, detail, record). The record holds arch_digest, the images[] entry
        (with ClamAV and the provenance) and the gzip CycloneDX SBOM; it is None unless the scan finished.
        With a P1 claim from the signed catalogue, cosign checks it first (provenance.py): a refused claim is a
        fail (Blocked) and the image is never copied; a check that could not finish makes the scan unavailable."""
        if not IMAGE_RE.match(ref) or arch not in ARCHES.values():
            return "unavailable", "the image reference is not digest-pinned or has odd characters", None
        short = ref.split("@")[0]
        try:
            with self._lock:
                self.ensure_namespace()
                ok, raw = self._run_job(job_doc(self._job_name("resolve", ref), "resolve", REGCTL_IMAGE,
                                                resolve_args(ref), deadline_s=300, cache=False), 300)
                if not ok:
                    raise ScanError(f"could not resolve {short}: {_last(raw)}")
                arch_digest = parse_manifest(raw, ref, arch)
                said = self._provenance(ref, claim, trusted_root) if claim is not None else "unchecked"
                if said == "refused":
                    entry = {"ref": ref, "cosign": said, "provenance": prov.record(ref, claim, said)}
                    why = f"{short}: the catalogue says {claim.identity} signs it, but no such signature verifies (Blocked)"
                    return "fail", why[:300], {"arch_digest": arch_digest, "entry": entry, "sbom": None}
                ok, out = self._run_job(job_doc(self._job_name("fetch", ref), "fetch", REGCTL_IMAGE,
                                                fetch_args(ref, arch), deadline_s=self.job_timeout_s), self.job_timeout_s)
                if not ok:
                    raise ScanError(f"could not copy {short} to this box: {_last(out)}")
                if self._clam_at is None or self._clock() - self._clam_at > CLAM_SYNC_EVERY_S:
                    self._clam_sync(ref)
                ok, logs = self._offline(ref)
                if not ok and _db_missing(logs["vuln"]) and not self._synced:
                    self._sync_locked()  # first use: the pinned Trivy database, then offline from then on
                    self._synced = True
                    ok, logs = self._offline(ref)
                if not ok:
                    why = next((_last(v) for v in logs.values() if v.strip()), "the job failed")
                    raise ScanError(f"offline scan of {short} did not finish: {why}")
                entry = parse_trivy(logs["vuln"], ref)
                entry["clamav"], entry["cosign"] = parse_clamscan(logs["clamav"]), said
                entry["provenance"] = prov.record(ref, claim, said)
                sbom = parse_sbom(logs["sbom"])
        except ScanError as exc:
            log.warning("image scan unavailable: %s", exc)
            return "unavailable", str(exc)[:300], None
        result, detail = verdict([entry])
        if entry["clamav"]["infected"]:
            hits = f"{short}: {entry['clamav']['infected']} malware hit(s)"
            result, detail = "fail", (hits + ("; " + detail if result == "fail" else ""))[:300]
        return result, detail, {"arch_digest": arch_digest, "entry": entry, "sbom": sbom}

    def _clam_sync(self, ref: str) -> None:
        """Fresh ClamAV signatures on the volume, or ScanError with freshclam's own reason (never a pass).

        freshclam prints the cause first and its summary last ("ERROR: Initialization error!" says nothing), so
        the error keeps every ERROR/WARNING line. A failed run is tried again after a pause, up to
        CLAM_SYNC_ATTEMPTS, except when the CDN put this address on cool-down or the run hit its deadline."""
        why, tries = "no output", 0
        for tries in range(1, CLAM_SYNC_ATTEMPTS + 1):
            ok, out = self._run_job(clamsync_doc(self._job_name("clamsync", ref), self.clam_mirror), 900)
            if ok:
                self._clam_at = self._clock()
                return
            why = freshclam_reason(out)
            log.warning("ClamAV signature update failed (try %d of %d): %s", tries, CLAM_SYNC_ATTEMPTS, why)
            if _clam_no_retry(out) or tries == CLAM_SYNC_ATTEMPTS:
                break
            self._sleep(CLAM_SYNC_BACKOFF_S[min(tries, len(CLAM_SYNC_BACKOFF_S)) - 1])
        raise ScanError(f"ClamAV signature update failed ({tries} {'try' if tries == 1 else 'tries'}): {why}")

    def _provenance(self, ref: str, claim: prov.Claim, trusted_root: str | None) -> str:
        """verified | refused for a P1 claim; ScanError when the box cannot tell (never a pass)."""
        if not claim.valid() or not trusted_root or len(trusted_root) > MAX_TRUST_ROOT:
            raise ScanError("the catalogue claims a signature but its release has no usable claim or trust root")
        ok, out = self._run_job(provenance_doc(self._job_name("provenance", ref), ref, claim, trusted_root), 300)
        said = prov.outcome(ok, out, ref, claim)
        if said == "unavailable":
            raise ScanError(f"could not check the signature of {ref.split('@')[0]}: {_last(out)}")
        return said

    # -- Market 3.0 task 8: match a stored SBOM against today's database, no image and no network
    def rematch_sbom(self, sbom_gz: bytes) -> list[str]:
        """The ids of the fixable CRITICAL vulnerabilities this SBOM matches now, after refreshing the
        vulnerability database (the one online step). ScanError when it could not finish: an
        unreadable match is never "nothing found"."""
        try:
            sbom = gzip.decompress(sbom_gz)
        except (OSError, EOFError) as exc:
            raise ScanError("the stored SBOM is not readable") from exc
        if len(sbom) > SBOM_MAX:
            raise ScanError("the SBOM is too large to match on the box")
        name = self._job_name("rematch", hashlib.sha256(sbom).hexdigest())
        doc = job_doc(name, "rematch", TRIVY_IMAGE, trivy_sbom_args("/sbom/sbom.json"), deadline_s=self.job_timeout_s)
        tmpl = doc["spec"]["template"]
        tmpl["metadata"]["labels"][OFFLINE] = "true"
        tmpl["spec"]["volumes"].append({"name": "sbom", "configMap": {"name": name}})
        tmpl["spec"]["containers"][0]["volumeMounts"].append({"name": "sbom", "mountPath": "/sbom", "readOnly": True})
        text = sbom.decode("utf-8", "replace")

        def hand_over(job_uid: str) -> None:
            # The Job exists first, then its ConfigMap is created already owned by it: Kubernetes
            # garbage-collects the ConfigMap when the Job goes (the delete in _run_job, or the Job's
            # TTL). Only `create` on configmaps is used; the gateway has no delete there (on purpose)
            # and patching an owner in later would be a change OwnerReferencesPermissionEnforcement
            # checks. The pod waits in ContainerCreating until the ConfigMap appears.
            cp = self._kc("create", "-f", "-", stdin=yaml.safe_dump(sbom_map_doc(name, job_uid, text)))
            if cp.returncode != 0:
                raise ScanError(f"could not hand the SBOM to the scanner: {_last(cp.stderr)}")

        with self._lock:
            self.ensure_namespace()
            if self._synced_at is None or self._clock() - self._synced_at > CLAM_SYNC_EVERY_S:
                self._sync_locked()
                self._synced, self._synced_at = True, self._clock()
            ok, out = self._run_job(doc, self.job_timeout_s, on_created=hand_over)
        if not ok:
            raise ScanError(f"the SBOM match did not finish: {_last(out)}")
        return fixable_critical(out)

    def set_vex(self, docs: dict[str, str]) -> None:
        """The mirrored VEX documents the next offline scans apply (boxscan.py hands in the release's)."""
        self.vex = dict(docs)

    def _offline(self, ref: str) -> tuple[bool, dict[str, str]]:
        vex = sorted(self.vex)
        if vex or self._vex_applied:  # keep the ConfigMap equal to the release's mirror, also when it became empty
            self._apply([vex_map_doc(self.vex)])
            self._vex_applied = bool(vex)
        return self._run_job(offline_scan_doc(self._job_name("offscan", ref), ref, self.job_timeout_s, vex),
                             self.job_timeout_s, ("vuln", "sbom", "clamav"))

    def scan(self, images: list[str]) -> tuple[str, str]:  # ImageScanner protocol (appstore/sources.py)
        result, detail, _ = self.scan_images(images)
        return result, detail


def _db_missing(out: str) -> bool:
    low = (out or "").lower()
    # Narrow on purpose: a bad image reference ("manifest unknown") must not look like a missing database.
    return "skip-db-update" in low or "first run" in low or ("db" in low and "no such file" in low)


# freshclam's own noise on every run: an older ClamAV than the newest release is not why a run failed.
_FRESHCLAM_NOISE = ("installation is outdated", "local version:", "don't panic")


def freshclam_reason(out: str | None) -> str:
    """The ERROR and WARNING lines of a failed freshclam run, in order and once each (cause first, summary
    last), or its last line when it printed none. At most 280 characters, cut at the end."""
    lines = [ln.strip() for ln in (out or "").splitlines() if ln.strip()]
    said = [ln for ln in lines if ln.upper().startswith(("ERROR", "WARNING", "LIBCLAMAV ERROR"))
            and not any(n in ln.lower() for n in _FRESHCLAM_NOISE)]
    text = " | ".join(dict.fromkeys(said)) if said else _last(out)
    return text if len(text) <= 280 else text[:277] + "..."


def _clam_no_retry(out: str | None) -> bool:
    """True when another freshclam run now cannot help: the CDN refused this address (429/403, cool-down)
    or the run hit its deadline."""
    low = (out or "").lower()
    return "cool-down" in low or "error code 429" in low or "error code 403" in low or "did not finish within" in low


def _last(text: str | None) -> str:
    lines = [ln for ln in (text or "").strip().splitlines() if ln.strip()]
    return (lines[-1] if lines else "no output")[:200]


def make_image_scanner(mode: str, executor_name: str, kubectl: str, clam_mirror: str = "") -> Any:
    """`none` | `kubernetes` | `auto` (kubernetes when the gateway applies apps through kubectl)."""
    from .sources import NoImageScanner

    use = mode == "kubernetes" or (mode == "auto" and executor_name == "kubernetes")
    if not use:
        return NoImageScanner()
    parse_mirror(clam_mirror)  # a bad mirror setting stops the gateway at start, never at the first scan
    return KubeJobImageScanner(kubectl=kubectl, clam_mirror=clam_mirror)
