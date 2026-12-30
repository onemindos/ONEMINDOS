"""Qualify the official ntfy record for upload without rewriting it."""

import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

INDEX = "921f9adcb8687d2e72904519b572f7dafdcba51fc37984d0df5466c88ec15559"
IMAGE = f"docker.io/binwiederhier/ntfy:v2.38.4@sha256:{INDEX}"
ARCHS = ["amd64", "arm64"]
CREATION_REF = "refs/heads/test/ntfy-gate-evidence"
QUALITY = {
    "bronze": "gate_pass licence_green images_clean upstream_alive nothing_unverified",
    "silver": "smoke_pass non_root support_links security_updates",
    "gold": "images_signed no_critical patch_automerge backup_declared",
}
CHECKS = set("manifests licence pinning vulnerabilities secrets malware supply-chain smoke".split())


def require(condition):
    if not condition:
        raise ValueError("evidence rejected")


def fields(obj, names):
    require(type(obj) is dict and obj.keys() == set(names.split()))
    return obj


def object_pairs(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs))
    return obj


def bounded(path, limit):
    require(not path.is_symlink() and path.is_file())
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    require(0 < len(data) <= limit)
    return data


def decode(data):
    return json.loads(data, object_pairs_hook=object_pairs)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def platform_digests(path):
    raw = bounded(path, 128 * 1024)
    # crane may print a single trailing newline after the manifest bytes.
    require(sha(raw) == INDEX or (raw.endswith(b"\n") and sha(raw[:-1]) == INDEX))
    index = decode(raw)
    require(index["schemaVersion"] == 2 and index["mediaType"] in (
        "application/vnd.oci.image.index.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
    ))
    children = {}
    for manifest in index["manifests"]:
        platform = manifest.get("platform", {})
        arch = platform.get("architecture")
        if platform.get("os") == "linux" and arch in ARCHS:
            require(arch != "amd64" or not platform.get("variant"))
            digest = manifest["digest"]
            require(arch not in children and re.fullmatch("sha256:[0-9a-f]{64}", digest))
            children[arch] = digest
    require(set(children) == set(ARCHS) and len(set(children.values())) == len(ARCHS))
    return children


def scan_record(raw, prior, started, ended):
    scan = fields(decode(raw), "scanned_at result images licence smoke quality")
    require(sha(raw) != prior and scan["result"] == scan["smoke"] == "pass")
    stamp = scan["scanned_at"]
    require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", stamp))
    scanned = dt.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    require(started <= scanned.timestamp() <= ended)
    licence = fields(scan["licence"], "spdx class")
    require(licence["spdx"] == "Apache-2.0 OR GPL-2.0" and licence["class"] in ("L1", "L2"))
    require(type(scan["images"]) is list and len(scan["images"]) == 1)
    image = fields(scan["images"][0], "ref archs trivy clamav secrets cves cosign")
    require(image["ref"] == IMAGE and image["archs"] == ARCHS)
    # This pinned app claims no signature. A published signature is still verified by the gate.
    require(image["cosign"] in ("verified", "unsigned"))
    trivy = fields(image["trivy"], "version critical_fixable critical high")
    clam = fields(image["clamav"], "signatures infected")
    require(trivy["version"] == "0.76.2" and re.fullmatch(r"daily-[0-9]{1,8}", clam["signatures"]))
    require(all(type(n) is int and n == 0 for n in (trivy["critical_fixable"], clam["infected"], image["secrets"])))
    require(all(type(n) is int and 0 <= n <= 100_000 for n in (trivy["critical"], trivy["high"])))
    cves = image["cves"]
    require(type(cves) is list and len(cves) <= 1024 and all(
        re.fullmatch(r"CVE-[0-9]{4}-[0-9]{4,12}", cve) for cve in cves
    ))
    require(cves == sorted(set(cves)))
    quality = fields(scan["quality"], "tier evidence")
    require(quality["tier"] in ("none", *QUALITY))
    evidence = fields(quality["evidence"], "bronze silver gold")
    for tier, names in QUALITY.items():
        require(all(type(value) is bool for value in fields(evidence[tier], names).values()))
    require(evidence["bronze"]["gate_pass"] and evidence["silver"]["smoke_pass"])
    return scan


def gate_pass(report, quality_tier):
    require(type(report) is list and len(report) == 1)
    entry = report[0]
    require(entry["app"] == "ntfy" and entry["result"] == "pass")
    require(entry["computed_tier"] in ("blocked", "community", "verified"))
    require(entry["quality_tier"] == quality_tier)
    checks = entry["checks"]
    require(type(checks) is dict and CHECKS <= checks.keys() <= CHECKS | {"unverified"})
    require(all(fields(check, "ok notes")["ok"] is True for check in checks.values()))
    # Scorecard is informational under the official policy, including when unavailable.


def record(root, children, prior, started, ended, base, commit, tree, run, attempt, job):
    require(re.fullmatch("[0-9a-f]{64}", prior))
    require(all(re.fullmatch("[0-9a-f]{40}", value) for value in (base, commit, tree)))
    require(re.fullmatch("[1-9][0-9]{0,15}", run) and attempt == "1" and job == "official-ntfy-gate")
    start, end = int(started), int(ended)
    require(0 < start <= end and end - start <= 21600)
    raw = bounded(Path("apps/ntfy/scan.json"), 32 * 1024)
    scan = scan_record(raw, prior, start, end)
    report = bounded(root / "report.json", 512 * 1024)
    gate_pass(decode(report), scan["quality"]["tier"])
    out = root / "evidence"
    require(out.is_dir() and not out.is_symlink() and not any(out.iterdir()))
    receipt = {
        "schema": 2, "base": base, "checkout": commit, "tree": tree,
        "creation": {
            "event": "push", "ref": CREATION_REF, "before": "0" * 40, "after": commit,
            "created": True, "deleted": False, "forced": False,
        },
        "run": int(run), "attempt": 1, "job": job, "runner": "ubuntu-24.04",
        "image": IMAGE, "children": children, "gate": "pass", "smoke": "pass",
        "scanned_at": scan["scanned_at"], "gate_started_unix": start, "gate_ended_unix": end,
        "bytes": len(raw), "sha256": sha(raw),
    }
    (out / "scan.json").write_bytes(raw)
    (out / "receipt.json").write_text(json.dumps(receipt, sort_keys=True) + "\n", encoding="ascii")


def main():
    stage, directory, *args = sys.argv[1:]
    root = Path(directory)
    children = platform_digests(root / "index.json")
    if stage == "record":
        record(root, children, *args)
    else:
        require(stage == "index" and not args)


if __name__ == "__main__":
    try:
        main()
    except (AttributeError, KeyError, OSError, OverflowError, RecursionError, TypeError, ValueError):
        sys.exit("ntfy evidence rejected")
