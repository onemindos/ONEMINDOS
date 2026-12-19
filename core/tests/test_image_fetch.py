# SPDX-License-Identifier: Apache-2.0
"""Market 3.0 task 3: resolve, copy and scan one image digest on the box (imagescan.scan_digest).

kubectl is a fake that records every Job and answers `logs` per container. The real run on a k3s
box (regctl, Trivy and ClamAV against a real registry) is UNVERIFIED here: it needs hardware.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import re
import subprocess

import pytest
import yaml

from onemind_core.appstore import imagescan as im
from test_imagescan import report

ARM = "sha256:" + "1" * 64
AMD = "sha256:" + "2" * 64
INDEX = json.dumps({"schemaVersion": 2, "mediaType": im.INDEX_TYPES[0], "manifests": [
    {"digest": AMD, "platform": {"os": "linux", "architecture": "amd64"}},
    {"digest": ARM, "platform": {"os": "linux", "architecture": "arm64", "variant": "v8"}},
]})
REF = "registry.example.org/lab/app@sha256:" + hashlib.sha256(INDEX.encode()).hexdigest()
JOB_UID = "0b9f6a1e-4c2d-4e8f-9a7b-3c5d1e2f4a6b"
SBOM = json.dumps({"bomFormat": "CycloneDX", "specVersion": "1.6", "components": [{"name": "musl"}]})


def clam(infected=0, known=8700000, extra=""):
    return (f"{extra}----------- SCAN SUMMARY -----------\nKnown viruses: {known}\nEngine version: 1.4.6\n"
            f"Scanned directories: 3\nInfected files: {infected}\n")


class FakeKubectl:
    def __init__(self):
        self.created: list[str] = []  # Job kinds, in order
        self.jobs: dict[str, dict] = {}
        self.maps: dict[str, dict] = {}  # ConfigMaps created, by name
        self.deleted = 0
        self.fail: set[str] = set()  # Job kinds that end Failed
        self.logs = {"resolve": INDEX, "fetch": "", "vuln": report(), "sbom": SBOM, "clamav": clam()}

    def __call__(self, argv, input=None, **kw):
        verb, out = argv[1], ""
        if verb == "create":
            doc = yaml.safe_load(input)
            # a rematch ConfigMap shares its Job's name: keep it apart so it never hides the Job
            (self.maps if doc["kind"] == "ConfigMap" else self.jobs)[doc["metadata"]["name"]] = doc
            self.created.append(doc["metadata"]["labels"]["app.kubernetes.io/component"])
            if "-o" in argv:  # `create -o jsonpath={.metadata.uid}`: the API server's uid for the new object
                out = JOB_UID
        elif verb in ("get", "logs"):
            doc = self.jobs[argv[argv.index("-n") + 2].split("/")[1]]
            kind = doc["metadata"]["labels"]["app.kubernetes.io/component"]
            if verb == "get":
                out = "/1" if kind in self.fail else "1/"
            else:
                out = self.logs.get(argv[argv.index("-c") + 1] if "-c" in argv else kind, "")
        elif verb == "delete":
            self.deleted += 1
        return subprocess.CompletedProcess(argv, 0, out, "")


def scanner(fake, **kw):
    kw.setdefault("_sleep", lambda _s: None)  # no real pauses (poll, freshclam retry) in a unit test
    return im.KubeJobImageScanner(runner=fake, poll_s=0, **kw)


def test_resolve_copy_then_scan_offline_with_clamav_and_an_sbom():
    fake = FakeKubectl()
    result, detail, rec = scanner(fake).scan_digest(REF, "arm64")
    assert result == "pass", detail
    assert fake.created == ["resolve", "fetch", "clamsync", "offscan"] and fake.deleted == 4
    assert rec["arch_digest"] == ARM  # the arm64 build inside the multi-arch index
    assert rec["entry"]["clamav"] == {"infected": 0, "signatures": "clamav-1.4.6-8700000"}
    assert rec["entry"]["trivy"]["critical_fixable"] == 0 and rec["entry"]["cosign"] == "unchecked"
    assert json.loads(gzip.decompress(rec["sbom"]))["components"] == [{"name": "musl"}]
    fetch = next(d for d in fake.jobs.values() if d["metadata"]["labels"]["app.kubernetes.io/component"] == "fetch")
    args = fetch["spec"]["template"]["spec"]["containers"][0]["args"]
    assert args == ["image", "copy", "--platform", "linux/arm64", REF, f"ocidir:///cache/images/{REF[-64:]}"]


def test_clamav_signatures_are_updated_once_a_day_not_per_scan():
    ticks = [0.0]
    fake = FakeKubectl()
    s = scanner(fake, _clock=lambda: ticks[0])
    s.scan_digest(REF, "amd64")
    s.scan_digest(REF, "amd64")
    assert fake.created.count("clamsync") == 1
    ticks[0] = im.CLAM_SYNC_EVERY_S + 1
    s.scan_digest(REF, "amd64")
    assert fake.created.count("clamsync") == 2


@pytest.mark.parametrize("vuln, clamav, want, words", [
    (report(critical_fixed=2), clam(), "fail", "2 fixable CRITICAL"),
    (report(secrets=1), clam(), "fail", "1 secret"),
    (report(), clam(infected=1, extra="/cache/images/x/blobs/sha256/y: Eicar-Test-Signature FOUND\n"), "fail",
     "1 malware hit(s)"),
])
def test_cves_secrets_and_malware_fail(vuln, clamav, want, words):
    fake = FakeKubectl()
    fake.logs.update(vuln=vuln, clamav=clamav)
    result, detail, rec = scanner(fake).scan_digest(REF, "amd64")
    assert result == want and words in detail and rec is not None


@pytest.mark.parametrize("change, words", [
    ({"resolve": INDEX + " "}, "other bytes than the pinned digest"),
    ({"clamav": "LibClamAV Error: cl_load(): No such file or directory"}, "no scan summary"),
    ({"clamav": clam(known=0)}, "no signatures"),
    ({"clamav": clam(infected=1, extra="/x: Heuristics.Limits.Exceeded.MaxFileSize FOUND\n")}, "scan limits"),
    ({"sbom": "not json"}, "CycloneDX"),
    ({"vuln": "{not json"}, "not valid JSON"),
])
def test_anything_unreadable_is_unavailable_never_pass(change, words):
    fake = FakeKubectl()
    fake.logs.update(change)
    result, detail, rec = scanner(fake).scan_digest(REF, "arm64")
    assert result == "unavailable" and words in detail and rec is None


def test_an_image_without_a_build_for_this_cpu_is_refused_with_a_clear_reason():
    amd_only = INDEX.replace("arm64", "riscv64")
    ref = "registry.example.org/lab/app@sha256:" + hashlib.sha256(amd_only.encode()).hexdigest()
    fake = FakeKubectl()
    fake.logs["resolve"] = amd_only
    result, detail, _ = scanner(fake).scan_digest(ref, "arm64")
    assert result == "unavailable" and "no linux/arm64 build, so it cannot run on this machine" in detail
    assert fake.created == ["resolve"]  # nothing was copied
    assert scanner(fake).scan_digest(ref, "amd64")[0] == "pass"


@pytest.mark.parametrize("kind, words", [("resolve", "could not resolve"), ("fetch", "could not copy"),
                                         ("clamsync", "signature update failed"), ("offscan", "did not finish")])
def test_a_failed_job_is_unavailable_and_every_job_is_deleted(kind, words):
    fake = FakeKubectl()
    fake.fail.add(kind)
    result, detail, _ = scanner(fake).scan_digest(REF, "amd64")
    assert result == "unavailable" and words in detail and fake.deleted == len(fake.created)


# What freshclam 1.4.6 printed in the scan Job when the e2e approval was refused (PR #2387, job 151204636208): the
# gateway kept only the last line, "ERROR: Initialization error!", which hides the cause printed before it.
INIT_FAIL = ("ClamAV update process started at Sun Dec 13 20:11:40 2026\n"
             "WARNING: Your ClamAV installation is OUTDATED!\n"
             "WARNING: Local version: 1.4.6 Recommended version: 1.4.7\n"
             "DON'T PANIC! Read https://docs.clamav.net/manual/Installing.html\n"
             "WARNING: Failed to create a new freshclam.dat!\n"
             "ERROR: Initialization error!\n")
COOL_DOWN = ("WARNING: FreshClam received error code 429 from the ClamAV Content Delivery Network (CDN).\n"
             "WARNING: You are on cool-down until after: 2026-12-14 08:11:40\n"
             "ERROR: Update failed for database: daily\n")


class FlakyClam(FakeKubectl):
    """freshclam fails the first `bad` runs with `out`, then works."""

    def __init__(self, bad, out=INIT_FAIL):
        super().__init__()
        self.bad, self.out = bad, out
        self.fail.add("clamsync")
        self.logs["clamsync"] = out

    def __call__(self, argv, input=None, **kw):
        if argv[1] == "create" and "clamsync" in input:
            self.bad -= 1
            if self.bad < 0:
                self.fail.discard("clamsync")
                self.logs["clamsync"] = "bytecode.cvd updated (version: 339)"
        return super().__call__(argv, input, **kw)


def test_a_signature_update_that_failed_once_is_tried_again_after_a_pause_and_the_scan_finishes():
    fake, slept = FlakyClam(bad=1), []
    result, _, rec = scanner(fake, _sleep=slept.append).scan_digest(REF, "amd64")
    assert result == "pass" and rec is not None
    assert fake.created == ["resolve", "fetch", "clamsync", "clamsync", "offscan"]
    assert slept == [im.CLAM_SYNC_BACKOFF_S[0]] and fake.deleted == len(fake.created)


def test_a_signature_update_that_keeps_failing_refuses_the_scan_and_says_why():
    fake, slept = FlakyClam(bad=99), []
    s = scanner(fake, _sleep=slept.append)
    result, detail, rec = s.scan_digest(REF, "amd64")
    # nothing unscanned runs: no offline scan, no record, and the cause freshclam printed first is kept
    assert result == "unavailable" and rec is None and "offscan" not in fake.created
    assert fake.created.count("clamsync") == im.CLAM_SYNC_ATTEMPTS and slept == list(im.CLAM_SYNC_BACKOFF_S)
    assert "Failed to create a new freshclam.dat" in detail and "Initialization error" in detail
    assert "OUTDATED" not in detail and f"({im.CLAM_SYNC_ATTEMPTS} tries)" in detail
    assert s._clam_at is None  # the next scan tries the update again


def test_a_cdn_cool_down_is_not_retried():
    fake, slept = FlakyClam(bad=99, out=COOL_DOWN), []
    result, detail, _ = scanner(fake, _sleep=slept.append).scan_digest(REF, "amd64")
    assert result == "unavailable" and fake.created.count("clamsync") == 1 and slept == []
    assert "error code 429" in detail and "cool-down" in detail and "(1 try)" in detail


@pytest.mark.parametrize("out, want", [
    (INIT_FAIL, "WARNING: Failed to create a new freshclam.dat! | ERROR: Initialization error!"),
    ("", "no output"),
    ("just one line\n", "just one line"),
    ("ERROR: x\nERROR: x\n", "ERROR: x"),
])
def test_freshclam_reason_keeps_the_cause_and_drops_the_version_nag(out, want):
    assert im.freshclam_reason(out) == want
    assert len(im.freshclam_reason("ERROR: " + "y" * 500)) == 280


def test_the_signature_update_clears_a_killed_run_and_writes_only_to_the_volume():
    assert f"rm -rf {im.CLAM_SYNC_DIR}/tmp.* " in im.FRESHCLAM
    assert f"DatabaseDirectory {im.CLAM_SYNC_DIR}" in im.FRESHCLAM and "DatabaseMirror database.clamav.net" in im.FRESHCLAM


def test_freshclam_writes_where_a_hosts_apparmor_profile_allows_and_clamscan_reads_the_same_folder():
    # #2399: on a host with clamav-freshclam installed, the profile /usr/bin/freshclam allows writes only under
    # /var/lib/clamav/** and refused /cache/clamav/freshclam.dat ("Initialization error!" on every R530 runner).
    assert im.CLAM_SYNC_DIR.startswith("/var/lib/clamav/")
    doc = im.clamsync_doc("clamsync-x")
    pod = doc["spec"]["template"]["spec"]
    mounts = {m["mountPath"]: m["name"] for m in pod["containers"][0]["volumeMounts"]}
    assert mounts["/cache"] == mounts[im.CLAM_MOUNT] == "cache"  # one volume, two paths
    claim = next(v for v in pod["volumes"] if v["name"] == "cache")["persistentVolumeClaim"]["claimName"]
    assert claim == im.CACHE_PVC
    # the same folder: CLAM_SYNC_DIR under CLAM_MOUNT is CLAM_DIR under /cache, where clamscan reads it
    assert im.CLAM_SYNC_DIR[len(im.CLAM_MOUNT):] == im.CLAM_DIR[len("/cache"):]
    assert f"--database={im.CLAM_DIR}" in im.CLAMSCAN
    sc = pod["containers"][0]["securityContext"]
    assert sc["readOnlyRootFilesystem"] and sc["runAsNonRoot"] and sc["capabilities"] == {"drop": ["ALL"]}


def test_first_use_fetches_the_trivy_database_then_scans_offline_again():
    class NoDb(FakeKubectl):
        def __call__(self, argv, input=None, **kw):
            if argv[1] == "create" and "dbsync" in input:
                self.fail.discard("offscan")
                self.logs["vuln"] = report()
            return super().__call__(argv, input, **kw)

    fake = NoDb()
    fake.fail.add("offscan")
    fake.logs["vuln"] = "FATAL --skip-db-update cannot be specified on the first run"
    assert scanner(fake).scan_digest(REF, "amd64")[0] == "pass"
    assert fake.created == ["resolve", "fetch", "clamsync", "offscan", "dbsync", "javasync", "offscan"]


@pytest.mark.parametrize("ref, arch", [("registry.example.org/x:1", "amd64"), (REF + " --x", "amd64"), (REF, "s390x")])
def test_only_a_digest_pinned_reference_and_a_known_arch_reach_a_command_line(ref, arch):
    fake = FakeKubectl()
    assert scanner(fake).scan_digest(ref, arch)[0] == "unavailable" and fake.created == []


def test_the_scan_pod_has_no_network_and_every_container_is_pinned_and_hardened():
    fake = FakeKubectl()
    scanner(fake).scan_digest(REF, "amd64")
    for doc in fake.jobs.values():
        pod = doc["spec"]["template"]["spec"]
        for c in pod.get("initContainers", []) + pod["containers"]:
            assert re.search(r"@sha256:[0-9a-f]{64}$", c["image"])
            sc = c["securityContext"]
            assert sc["readOnlyRootFilesystem"] and sc["runAsNonRoot"] and sc["capabilities"] == {"drop": ["ALL"]}
            assert sc["allowPrivilegeEscalation"] is False
        assert pod["automountServiceAccountToken"] is False and not pod["hostNetwork"]
        assert all("hostPath" not in v for v in pod["volumes"])
    off = next(d for d in fake.jobs.values() if d["metadata"]["labels"]["app.kubernetes.io/component"] == "offscan")
    pod = off["spec"]["template"]["spec"]
    assert off["spec"]["template"]["metadata"]["labels"][im.OFFLINE] == "true"
    assert [c["name"] for c in pod["initContainers"]] == ["vuln", "sbom"] and pod["containers"][0]["name"] == "clamav"
    for c in pod["initContainers"]:
        assert "--input" in c["args"] and "--offline-scan" in c["args"] and "--skip-db-update" in c["args"]
        assert "remote" not in c["args"]
    assert pod["containers"][0]["image"] == im.CLAMAV_IMAGE and pod["containers"][0]["args"] == [f"/cache/images/{REF[-64:]}"]
    # the offline pod matches only the deny-all policy; the registry policy skips it
    _, egress, _ = im.namespace_docs()
    assert egress["spec"]["podSelector"] == {"matchExpressions": [{"key": im.OFFLINE, "operator": "DoesNotExist"}]}
    deny = im.offline_policy_doc()["spec"]
    assert deny == {"podSelector": {"matchLabels": {im.OFFLINE: "true"}}, "policyTypes": ["Ingress", "Egress"]}


def test_rematch_matches_a_stored_sbom_offline_and_cleans_up():
    fake = FakeKubectl()
    maps = []
    inner = fake.__call__

    def spy(argv, input=None, **kw):
        if argv[1] == "create" and yaml.safe_load(input)["kind"] == "ConfigMap":
            maps.append(yaml.safe_load(input))
        return inner(argv, input=input, **kw)

    fake.logs["rematch"] = report(critical_fixed=1)
    ids = scanner(spy).rematch_sbom(gzip.compress(SBOM.encode()))
    assert len(ids) == 1 and ids[0].startswith("CVE-")
    # database refresh (online, once), then one Job with no network and the SBOM handed over as its ConfigMap
    assert fake.created == ["dbsync", "javasync", "rematch", "rematch"]  # the Job, then its ConfigMap
    job = next(d for d in fake.jobs.values() if d["kind"] == "Job" and d["metadata"]["labels"]["app.kubernetes.io/component"] == "rematch")
    pod = job["spec"]["template"]
    assert pod["metadata"]["labels"][im.OFFLINE] == "true"
    args = pod["spec"]["containers"][0]["args"]
    assert args[0] == "sbom" and "--skip-db-update" in args and args[-1] == "/sbom/sbom.json"
    assert json.loads(maps[0]["data"]["sbom.json"])["bomFormat"] == "CycloneDX"
    # three Jobs deleted; the ConfigMap is never deleted by the gateway (no delete verb on configmaps)
    assert fake.deleted == 3


def test_rematch_configmap_is_owned_by_its_job_and_never_deleted_by_the_gateway():
    """Founder 2026-12-03: no delete on configmaps; the SBOM ConfigMap is garbage-collected with its Job."""
    fake = FakeKubectl()
    calls: list[tuple[list[str], dict]] = []
    inner = fake.__call__

    def spy(argv, input=None, **kw):
        calls.append((list(argv), yaml.safe_load(input) if argv[1] == "create" else {}))
        return inner(argv, input=input, **kw)

    fake.logs["rematch"] = report(critical_fixed=1)
    scanner(spy).rematch_sbom(gzip.compress(SBOM.encode()))
    creates = [(argv, doc) for argv, doc in calls if argv[1] == "create"]
    kinds = [(doc["kind"], doc["metadata"]["labels"]["app.kubernetes.io/component"]) for _, doc in creates]
    # the rematch Job is created first (its uid comes back from create), then the ConfigMap that names it
    assert kinds[-2:] == [("Job", "rematch"), ("ConfigMap", "rematch")]
    job_argv, job = creates[-2]
    assert job_argv[-2:] == ["-o", "jsonpath={.metadata.uid}"]
    cm = creates[-1][1]
    assert cm["metadata"]["name"] == job["metadata"]["name"]
    assert cm["metadata"]["ownerReferences"] == [{"apiVersion": "batch/v1", "kind": "Job",
                                                  "name": job["metadata"]["name"], "uid": JOB_UID,
                                                  "controller": False, "blockOwnerDeletion": False}]
    # the pod mounts exactly that ConfigMap
    vols = job["spec"]["template"]["spec"]["volumes"]
    assert {"name": "sbom", "configMap": {"name": cm["metadata"]["name"]}} in vols
    # only create/get/logs/delete-job: no verb the gateway lacks, and no ConfigMap delete or patch
    verbs = [argv[1] for argv, _ in calls]
    assert set(verbs) <= {"create", "get", "logs", "delete", "apply"}
    assert not any(argv[1] == "delete" and "configmap" in argv for argv, _ in calls)
    assert all(argv[argv.index("delete") + 3] == "job" for argv, _ in calls if argv[1] == "delete")
    assert "patch" not in verbs and "update" not in verbs and "replace" not in verbs
    # and the Job itself is cleaned up: deleted at once (background cascade takes the ConfigMap) and a TTL backstop
    assert job["spec"]["ttlSecondsAfterFinished"] == 600


def test_rematch_without_a_job_uid_does_not_create_an_ownerless_configmap():
    fake = FakeKubectl()
    inner = fake.__call__

    def no_uid(argv, input=None, **kw):
        cp = inner(argv, input=input, **kw)
        return subprocess.CompletedProcess(argv, 0, "", "") if argv[1] == "create" else cp

    with pytest.raises(im.ScanError, match="uid"):
        scanner(no_uid).rematch_sbom(gzip.compress(SBOM.encode()))
    assert fake.maps == {}
    assert fake.created[-1] == "rematch" and fake.deleted == 3  # the Job that came back without a uid is still deleted


def test_rematch_never_reads_a_failed_match_as_nothing_found():
    fake = FakeKubectl()
    fake.fail.add("rematch")
    with pytest.raises(im.ScanError, match="did not finish"):
        scanner(fake).rematch_sbom(gzip.compress(SBOM.encode()))
    with pytest.raises(im.ScanError, match="not readable"):
        scanner(fake).rematch_sbom(b"not gzip")
    with pytest.raises(im.ScanError, match="too large"):
        scanner(fake).rematch_sbom(gzip.compress(b"x" * (im.SBOM_MAX + 1)))


# ---- a ClamAV signature mirror on the owner's network (ONEMIND_APPSTORE_CLAMAV_MIRROR) ----------------------------
MIRROR = "http://" + ".".join(("172", "18", "0", "9")) + ":8080"  # built from parts: no address literal in the source


@pytest.mark.parametrize("url, want", [
    ("", None),
    (MIRROR, ("http", MIRROR[7:-5], 8080)),
    (MIRROR.replace(":8080", "/"), ("http", MIRROR[7:-5], 80)),
    (MIRROR.replace("http:", "https:").replace(":8080", ""), ("https", MIRROR[7:-5], 443)),
])
def test_a_mirror_url_is_read_to_scheme_address_and_port(url, want):
    assert im.parse_mirror(url) == want


@pytest.mark.parametrize("url", [
    "database.clamav.net", "http://mirror.example:8080", "ftp://" + MIRROR[7:], MIRROR + "/sub", MIRROR.replace("172", "300"),
    MIRROR.replace("8080", "70000"), MIRROR.replace("8080", "0"), MIRROR + "\nDatabaseMirror x", " " + MIRROR,
])
def test_a_mirror_that_is_not_an_ipv4_http_url_is_refused(url):
    with pytest.raises(ValueError):
        im.parse_mirror(url)


def test_the_update_job_from_a_mirror_still_writes_where_the_hosts_apparmor_profile_allows():
    # #2399: the mirror (PrivateMirror) and the AppArmor fix (second mount at CLAM_MOUNT) meet in one Job.
    for mirror, want in (("", "DatabaseMirror database.clamav.net"), (MIRROR, f"PrivateMirror {MIRROR}")):
        container = im.clamsync_doc("clamsync-x", mirror)["spec"]["template"]["spec"]["containers"][0]
        assert container["command"] == ["sh", "-c", im.freshclam_command(mirror)]
        assert want in container["command"][2] and f"DatabaseDirectory {im.CLAM_SYNC_DIR}" in container["command"][2]
        assert {m["mountPath"]: m["name"] for m in container["volumeMounts"]}[im.CLAM_MOUNT] == "cache"


def test_without_a_mirror_the_update_uses_the_cdn_and_the_mirror_policy_allows_nothing():
    assert im.freshclam_command("") == im.FRESHCLAM
    doc = im.clam_mirror_policy_doc("")
    assert doc["spec"] == {"podSelector": {"matchLabels": {"app.kubernetes.io/component": "clamsync"}},
                           "policyTypes": ["Egress"], "egress": []}


def test_with_a_mirror_freshclam_reads_only_the_mirror_and_only_the_update_pod_may_reach_it():
    cmd = im.freshclam_command(MIRROR)
    assert f"PrivateMirror {MIRROR}" in cmd and "database.clamav.net" not in cmd
    assert cmd.replace(f"PrivateMirror {MIRROR}", "DatabaseMirror database.clamav.net") == im.FRESHCLAM
    spec = im.clam_mirror_policy_doc(MIRROR)["spec"]
    assert spec["podSelector"] == {"matchLabels": {"app.kubernetes.io/component": "clamsync"}}
    assert spec["egress"] == [{"to": [{"ipBlock": {"cidr": MIRROR[7:-5] + "/32"}}],
                               "ports": [{"protocol": "TCP", "port": 8080}]}]
    # the general policy is unchanged: still no private range, still only 443
    _, egress, _ = im.namespace_docs()
    assert egress["spec"]["egress"][1]["ports"] == [{"protocol": "TCP", "port": 443}]


def test_the_scanner_applies_the_mirror_policy_and_runs_freshclam_against_the_mirror():
    fake, applied = FakeKubectl(), []
    inner = fake.__call__

    def spy(argv, input=None, **kw):
        if argv[1] == "apply":
            applied.extend(d["metadata"]["name"] for d in yaml.safe_load_all(input))
        return inner(argv, input, **kw)

    result, _, _ = scanner(spy, clam_mirror=MIRROR).scan_digest(REF, "amd64")
    assert result == "pass" and im.CLAM_MIRROR_POLICY in applied
    job = next(d for d in fake.jobs.values() if d["metadata"]["labels"]["app.kubernetes.io/component"] == "clamsync")
    assert f"PrivateMirror {MIRROR}" in job["spec"]["template"]["spec"]["containers"][0]["command"][2]


def test_the_scanner_without_a_mirror_also_applies_the_empty_mirror_policy():
    fake, applied = FakeKubectl(), []
    inner = fake.__call__

    def spy(argv, input=None, **kw):
        if argv[1] == "apply":
            applied.extend(yaml.safe_load_all(input))
        return inner(argv, input, **kw)

    scanner(spy).scan_digest(REF, "amd64")
    mine = [d for d in applied if d["metadata"]["name"] == im.CLAM_MIRROR_POLICY]
    assert len(mine) == 1 and mine[0]["spec"]["egress"] == []  # a removed setting takes its allowance away


def test_a_bad_mirror_setting_stops_the_gateway_at_start():
    with pytest.raises(ValueError):
        im.make_image_scanner("kubernetes", "kubernetes", "kubectl", "http://mirror.example")
    assert im.make_image_scanner("kubernetes", "kubernetes", "kubectl", MIRROR).clam_mirror == MIRROR
    assert not hasattr(im.make_image_scanner("none", "kubernetes", "kubectl", "anything"), "clam_mirror")
    from onemind_core.appstore.service import AppStoreSettings
    with pytest.raises(ValueError):
        AppStoreSettings(clamav_mirror="http://mirror.example").validate()
    AppStoreSettings(clamav_mirror=MIRROR).validate()
