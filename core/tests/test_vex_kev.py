# SPDX-License-Identifier: Apache-2.0
"""Market 3.0 task 7: publisher VEX and the CISA KEV list (MARKET-3.md section 8).

- a CVE a publisher's VEX document suppresses is not counted by the scan (Trivy lists it apart; parse_trivy
  ignores that list), and the VEX flags and the mirrored files reach the scan Job;
- a CVE on the KEV list, found in an app's images, makes the app Red even though its scan passed, and the
  install is refused unless the owner accepts it in person (L2) on a box that allows Red.

Nothing here runs Trivy: its JSON is a fixture shaped like the real report, and the release folder is laid out
by hand as internal/update/catalog.go leaves it.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import AGENT, OWNER, ScriptedExecutor, action_body, make_client
from test_image_fetch import REF, FakeKubectl, scanner
from test_risk import card, codes, image, put

from onemind_core.appstore import imagescan as im
from onemind_core.risk import RiskSettings
from onemind_core.vexkev import load_kev, load_vex

KEV_CVE = "CVE-2024-3094"


def suppressed_report() -> str:
    """Trivy output with a publisher VEX applied: the fixable CRITICAL moved from Vulnerabilities to
    ExperimentalModifiedFindings (--show-suppressed); one HIGH is still counted."""
    crit = {"VulnerabilityID": "CVE-2025-0001", "PkgName": "libx", "InstalledVersion": "1", "Severity": "CRITICAL",
            "FixedVersion": "2"}
    high = {"VulnerabilityID": "CVE-2025-0002", "PkgName": "liby", "InstalledVersion": "1", "Severity": "HIGH"}
    return json.dumps({"SchemaVersion": 2, "Results": [{"Target": "os", "Vulnerabilities": [high],
                      "ExperimentalModifiedFindings": [{"Type": "vex", "Status": "not_affected", "Source": "OCI",
                                                        "Statement": "vulnerable_code_not_in_execute_path",
                                                        "Finding": crit}]}]})


def unsuppressed_report() -> str:
    doc = json.loads(suppressed_report())
    res = doc["Results"][0]
    res["Vulnerabilities"].append(res.pop("ExperimentalModifiedFindings")[0]["Finding"])
    return json.dumps(doc)


# ---- VEX: a suppressed CVE is not counted ---------------------------------------------------------
def test_a_cve_suppressed_by_a_publisher_vex_is_not_counted():
    entry = im.parse_trivy(suppressed_report(), REF)
    assert entry["trivy"]["critical_fixable"] == 0 and entry["trivy"]["critical"] == 0 and entry["trivy"]["high"] == 1
    assert entry["cves"] == ["CVE-2025-0002"] and entry["vex_suppressed"] == 1
    assert im.verdict([entry])[0] == "pass"
    # The same finding without the VEX statement is counted and fails the scan.
    plain = im.parse_trivy(unsuppressed_report(), REF)
    assert plain["trivy"]["critical_fixable"] == 1 and "CVE-2025-0001" in plain["cves"] and plain["vex_suppressed"] == 0
    assert im.verdict([plain])[0] == "fail"


def test_the_box_scan_passes_with_the_vex_and_the_mirror_reaches_the_pod():
    fake = FakeKubectl()
    fake.logs["vuln"] = suppressed_report()
    applied: list[dict] = []
    inner = fake.__call__

    def runner(argv, input=None, **kw):
        if argv[1] == "apply" and input and "onemind-vex" in input:
            import yaml
            applied.extend(d for d in yaml.safe_load_all(input) if d and d["kind"] == "ConfigMap")
        return inner(argv, input=input, **kw)

    s = scanner(runner)
    s.set_vex({"acme.json": '{"statements":[]}'})
    result, detail, rec = s.scan_digest(REF, "amd64")
    assert result == "pass", detail
    assert rec["entry"]["trivy"]["critical_fixable"] == 0
    assert rec["entry"]["vex_suppressed"] == 1
    assert [d["data"] for d in applied] == [{"acme.json": '{"statements":[]}'}]
    job = next(d for d in fake.jobs.values() if d["metadata"]["labels"]["app.kubernetes.io/component"] == "offscan")
    pod = job["spec"]["template"]["spec"]
    vuln = next(c for c in pod["initContainers"] if c["name"] == "vuln")
    sbom = next(c for c in pod["initContainers"] if c["name"] == "sbom")
    assert vuln["args"][vuln["args"].index("--vex") + 1] == f"{im.VEX_DIR}/acme.json"
    assert "--vex" not in sbom["args"]  # the SBOM lists what is in the image, VEX or not
    assert {"name": "vex", "mountPath": im.VEX_DIR, "readOnly": True} in vuln["volumeMounts"]
    assert {"name": "vex", "configMap": {"name": im.VEX_MAP, "optional": True}} in pod["volumes"]


def test_the_online_scan_never_applies_the_publishers_own_vex_attestation():
    # Second review N-02: a publisher could mark every CVE not_affected in its own registry attestation, so
    # only the reviewed mirror in the signed release may suppress; the online scan applies no VEX at all.
    args = im.trivy_scan_args(REF)
    assert "--vex" not in args and "oci" not in args and args[-1] == REF
    assert "oci" not in im.vex_args(["acme.json"]) and im.vex_args() == ["--show-suppressed"]


def test_the_ci_gate_never_applies_the_publishers_own_vex_attestation():
    gate = (Path(__file__).resolve().parents[2] / "sdk" / "tools" / "app-gate").read_text(encoding="utf-8")
    assert '"--vex"' not in gate and "'--vex'" not in gate


def test_without_a_mirror_no_vex_file_flag_and_no_configmap_write():
    fake = FakeKubectl()
    s = scanner(fake)
    assert s.scan_digest(REF, "amd64")[0] == "pass"
    job = next(d for d in fake.jobs.values() if d["metadata"]["labels"]["app.kubernetes.io/component"] == "offscan")
    assert "--vex" not in job["spec"]["template"]["spec"]["initContainers"][0]["args"]


def test_the_release_vex_mirror_skips_what_is_not_openvex(tmp_path):
    rel = tmp_path / "rel"
    (rel / "vex").mkdir(parents=True)
    (rel / "vex" / "ok.json").write_text(json.dumps({"statements": []}))
    (rel / "vex" / "bad.json").write_text("not json")
    (rel / "vex" / "list.json").write_text("[]")
    assert list(load_vex(rel)) == ["ok.json"] and load_vex(None) == {} and load_vex(tmp_path / "none") == {}


# ---- KEV: a listed CVE is Red ---------------------------------------------------------------------
def release(tmp_path: Path, cves: list[str] | None) -> Path:
    channel = tmp_path / "chan"
    rel = channel / "releases" / "1.1"
    rel.mkdir(parents=True)
    if cves is not None:
        (rel / "kev.json").write_text(json.dumps({"source": "CISA KEV", "cves": cves}))
    (channel / "current").symlink_to(Path("releases") / "1.1")
    return channel


def kev_client(settings, clock, tmp_path, cves, *, allow_red=False):
    s = replace(settings, catalog_dir=release(tmp_path, cves),
                sections={**settings.sections, "risk": RiskSettings(allow_red=allow_red)})
    ex = ScriptedExecutor()
    c = make_client(s, clock, ex)
    c.executor = ex
    return c


def scanned_with(settings, clock, *cves):
    """A passed scan whose images hold these CVEs (no fixable CRITICAL, so only the KEV row can make it Red)."""
    put(settings, clock, images=[{**image(), "cves": list(cves)}])


def test_a_kev_cve_makes_the_app_red_even_though_its_scan_passed(settings, clock, tmp_path):
    scanned_with(settings, clock, "CVE-2025-1111", KEV_CVE)
    with kev_client(settings, clock, tmp_path, [KEV_CVE, "CVE-2021-44228"]) as c:
        card_ = card(c)
        assert card_["scan"]["result"] == "pass"
        assert (card_["level"], card_["approval"], card_["standing_rule_allowed"]) == ("red", "L2", False)
        assert "kev" in codes(card_) and KEV_CVE in card_["reasons"][0]["text"] and "Known Exploited" in card_["reasons"][0]["text"]
        assert card_["approvable"] is False and "red_off" in codes(card_) and "kev" not in card_["unchecked"]


def test_without_the_list_or_a_match_the_app_is_not_red_and_says_kev_is_unchecked(settings, clock, tmp_path):
    scanned_with(settings, clock, KEV_CVE)
    with kev_client(settings, clock, tmp_path, None) as c:  # a release without kev.json: nothing is guessed
        card_ = card(c)
        assert card_["level"] == "green" and "kev" in card_["unchecked"]
    with kev_client(settings, clock, tmp_path / "other", ["CVE-2021-44228"]) as c:  # list loaded, no match
        card_ = card(c)
        assert card_["level"] == "green" and "kev" not in card_["unchecked"]


def test_a_kev_cve_a_vex_statement_suppressed_still_makes_the_app_red(settings, clock, tmp_path):
    # Second review N-02: a VEX statement lowers the CVE count, never the KEV row.
    entry = im.parse_trivy(suppressed_report().replace("CVE-2025-0001", KEV_CVE), REF)
    assert KEV_CVE not in entry["cves"] and entry["vex_suppressed_cves"] == [KEV_CVE]
    put(settings, clock, images=[{**image(), "cves": entry["cves"], "vex_suppressed_cves": entry["vex_suppressed_cves"]}])
    with kev_client(settings, clock, tmp_path, [KEV_CVE]) as c:
        assert card(c)["level"] == "red" and "kev" in codes(card(c))


def test_the_box_record_keeps_the_kev_cves_a_vex_suppressed(clock):
    from onemind_core.appstore.boxscan import app_record
    from onemind_core.appstore.store import ImageScan
    entry = im.parse_trivy(suppressed_report().replace("CVE-2025-0001", KEV_CVE), REF)
    entry["clamav"] = {"signatures": "daily-1", "infected": 0}
    row = ImageScan(digest="sha256:" + "a" * 64, arch="amd64", ref=REF, arch_digest="sha256:" + "b" * 64,
                    result="pass", reason=None, entry=entry, scanner="trivy", scanned_at=clock.now)
    assert KEV_CVE in app_record([row]).findings["cves"]


def test_kev_is_checked_and_never_overridden_when_the_scan_failed(settings, clock, tmp_path):
    # Second review N-18: the KEV check used to run only after a passing scan, so F-7 could lift a KEV app.
    from onemind_core.override import OwnerOverrideSettings
    from test_risk import APP
    put(settings, clock, result="fail", images=[{**image(), "cves": [KEV_CVE]}])
    s = replace(settings, catalog_dir=release(tmp_path, [KEV_CVE]),
                sections={**settings.sections, "risk": RiskSettings(allow_red=False),
                          "override": OwnerOverrideSettings(enabled=True)})
    ex = ScriptedExecutor()
    with make_client(s, clock, ex) as c:
        aid = c.post("/v1/actions", json=action_body(clock), headers=OWNER).json()["id"]
        r = c.post(f"/v1/actions/{aid}/approve", headers=OWNER,
                   json={"override": {"reason": "I read the CVE list and accept the risk", "confirm": APP}})
        assert r.status_code == 409 and "Known Exploited" in r.json()["message"] and ex.calls == []


def test_kev_blocks_the_install_until_the_owner_accepts_it_in_person(settings, clock, tmp_path):
    scanned_with(settings, clock, KEV_CVE)
    with kev_client(settings, clock, tmp_path, [KEV_CVE]) as off:  # Red is off: refused
        aid = off.post("/v1/actions", json=action_body(clock), headers=OWNER).json()["id"]
        r = off.post(f"/v1/actions/{aid}/approve", headers=OWNER)
        assert r.status_code == 409 and "Known Exploited" in r.json()["message"] and off.executor.calls == []
    with kev_client(settings, clock, tmp_path / "on", [KEV_CVE], allow_red=True) as on:
        aid = on.post("/v1/actions", json=action_body(clock, key="k2"), headers=AGENT).json()["id"]
        assert on.post(f"/v1/actions/{aid}/approve", headers=AGENT).status_code == 403  # an agent never approves Red
        aid = on.post("/v1/actions", json=action_body(clock, key="k3"), headers=OWNER).json()["id"]
        r = on.post(f"/v1/actions/{aid}/approve", headers=OWNER)  # no passkey or code: not enough
        assert r.status_code == 401 and r.json()["reason"] == "step_up_required" and on.executor.calls == []


def test_load_kev_reads_only_a_real_list(tmp_path):
    assert load_kev(None) is None and load_kev(tmp_path) is None
    (tmp_path / "kev.json").write_text(json.dumps({"cves": [KEV_CVE, "not-a-cve", 7]}))
    assert load_kev(tmp_path) == frozenset({KEV_CVE})
    (tmp_path / "kev.json").write_text("{")
    assert load_kev(tmp_path) is None


def test_kev_row_needs_the_scan_to_name_its_cves():
    # A scan record from before this change lists no CVE ids: the app is judged as before (the card says what is unchecked).
    from onemind_core.risk import kev_hits
    assert kev_hits(type("A", (), {"scan": None})(), frozenset({KEV_CVE})) == []
