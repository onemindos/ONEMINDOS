# SPDX-License-Identifier: Apache-2.0
"""Report a problem: POST/GET /v1/system/reports, the owner-only inbox on the hub, and the redaction of every part.

Every test that matters plants real-looking secrets in each captured part (the typed line, the route, the actions,
the gateway's own log lines and errors, the client details) and proves none of them is stored on disk or answered
by the API."""

import base64
import json
import logging
from dataclasses import replace

import pytest

from conftest import ADULT, AGENT, GUEST, OWNER, make_client
from onemind_core.identity.scopes import required_scopes
from onemind_core.reports import logring
from onemind_core.reports.redact import redact_text, redact_tree
from onemind_core.reports.store import ReportsSettings, ReportStore

PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\0" * 64).decode()

# Built from parts so the repo's own secret scanner (gitleaks) does not take these test values for real keys.
STRIPE = "sk_" + "live_" + "51HbQ2eZvKYlo2C0" + "aB1cD2eF3gH4"
OM_SES = "om_" + "ses_" + "Q2hhbmdlTWVQbGVh" + "c2VUaGlzSXNBVG9rZW4"
OM_PAT = "om_" + "pat_" + "9f8e7d6c5b4a3928" + "1706f5e4d3c2b1a0"
URL_TOKEN = "AbC123" + "xyz789"

# One planted secret of every kind the task names, and the words that must still read after redaction.
SECRETS = {
    "cookie": "Cookie: om_session=s3ss10nC00k1eValue; theme=dark",
    "set_cookie": "Set-Cookie: sid=Zx9Qm2Lp7Rt4Vw8Yb3Nc6Hd1Kf5Gj0; HttpOnly",
    "authorization": "Authorization: Bearer dev-owner-token-change-me",
    "bearer": "sent bearer abcDEF123456ghiJKL7890",
    "om_token": OM_SES,
    "pat": OM_PAT,
    "api_key": "api_key=" + STRIPE,
    "password": 'password: "correct horse battery staple"',
    "password_single": "db_password = 'two words here'",
    "join_code": "join with 7KQ4-M2XP-9D3F please",
    "join_qr": "onemind-join:v2?c=7KQ4M2XP9D3F&h=hub.local&p=sha256-AbCdEf",
    "recovery_code": "my code is ABCDE-FGHJK",
    "recovery_key": "cbdefghi-jklnrtuv-cbdefghi-jklnrtuv-cbdefghi-jklnrtuv-cbdefghi-jklnrtuv",
    "url_key": "https://hub.local/v1/files?access_" + "token=" + URL_TOKEN + "&page=2",
    "url_code": "/auth/callback?code=4f3e2d1c0b9a&state=zz99yy88",
    "env": "AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
    "env_quoted": 'NATS_TOKEN="n4ts-t0ken-value"',
    "env_name_key": "STRIPE_KEY=rk_abc_123",
    "box_code": "box_code=482913",
    "pem": "-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASC\n-----END PRIVATE KEY-----",
    "hex_token": "token " + "a1b2c3d4" * 8,
    "random_token": "x-hub Zk3Lq9Rp2Tm7Vn4Wb8Xc1Yd6Hf0Gj5Sa",
}
# The secret value inside each line above (what must never appear in a report).
BEARER = "abcDEF" + "123456" + "ghiJKL7890"
VALUES = ["s3ss10nC00k1eValue", "Zx9Qm2Lp7Rt4" + "Vw8Yb3Nc6Hd1Kf5Gj0", "dev-owner-token-change-me", BEARER,
          OM_SES.removeprefix("om_ses_"), OM_PAT.removeprefix("om_pat_"), STRIPE,
          "correct horse battery staple", "horse battery staple", "battery staple", "words here", "7KQ4-M2XP-9D3F", "7KQ4M2XP9D3F", "ABCDE-FGHJK", "cbdefghi-jklnrtuv",
          URL_TOKEN, "4f3e2d" + "1c0b9a", "zz99yy88", "wJalrXUtnFEMI", "n4ts-" + "t0ken-value", "rk_abc_123", "482913",
          "MIIEvQIBADANBgkqhkiG9w0BAQEFAASC", "a1b2c3d4" * 8, "Zk3Lq9Rp2Tm7Vn4Wb8Xc1Yd6Hf0Gj5Sa"]
EVERYTHING = "\n".join(SECRETS.values())


def assert_clean(text: str) -> None:
    for v in VALUES:
        assert v not in text, f"secret {v!r} leaked"


@pytest.fixture(autouse=True)
def empty_ring():
    ring = logring.install()
    ring.clear()
    yield ring
    ring.clear()


@pytest.fixture
def box(settings, clock, tmp_path):
    sections = {**settings.sections, "reports": ReportsSettings(dir=tmp_path / "reports", max_reports=30)}
    return make_client(replace(settings, sections=sections), clock), tmp_path / "reports"


def body(**over):
    return {"summary": "the photos page went blank", "route": "/photos?album=2",
            "actions": [{"at": "2026-12-13T16:05:00Z", "kind": "navigate", "target": "/photos"},
                        {"at": "2026-12-13T16:05:02Z", "kind": "click", "target": "button: Open album"}],
            "screenshot": PNG, "viewport": "1280x800", "user_agent": "Mozilla/5.0 test", **over}


@pytest.mark.parametrize("name", sorted(SECRETS))
def test_each_planted_secret_is_masked(name):
    out = redact_text(SECRETS[name])
    assert_clean(out)
    assert "[redacted]" in out


def test_ordinary_text_stays_readable():
    text = ("GET /v1/photos?page=2&album=summer 200 in 12 ms; commit ebdd07dba1234567890abcdef1234567890abcd; "
            "hello-world about-faces; status_code=500; error: disk full on /data")
    assert redact_text(text) == text


def test_a_key_that_names_a_secret_is_replaced_in_a_tree():
    out = redact_tree({"headers": {"Authorization": "Basic Zm9vOmJhcg==", "cookie": "a=b", "Accept": "text/html"},
                       "join_code": "anything", "count": 3})
    assert out["headers"]["Authorization"] == "[redacted]" and out["headers"]["cookie"] == "[redacted]"
    assert out["headers"]["Accept"] == "text/html" and out["join_code"] == "[redacted]" and out["count"] == 3


def test_filing_stores_every_part_and_captures_the_hubs_logs(box):
    c, folder = box
    logging.getLogger("onemind.gateway").warning("photos index failed: disk full")
    r = c.post("/v1/system/reports", json=body(), headers=OWNER)
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    assert r.json()["has_screenshot"] is True and r.json()["actions"] == 2
    full = c.get(f"/v1/system/reports/{rid}", headers=OWNER).json()
    assert full["summary"] == "the photos page went blank" and full["route"] == "/photos?album=2"
    assert [a["kind"] for a in full["actions"]] == ["navigate", "click"]
    assert full["screenshot"] == PNG and full["filed_by"] == "owner"
    assert any("disk full" in e["message"] and e["level"] == "WARNING" for e in full["hub"]["errors"])
    assert any("disk full" in e["message"] for e in full["hub"]["logs"])
    assert (folder / f"{rid}.json").stat().st_mode & 0o777 == 0o600
    assert folder.stat().st_mode & 0o777 == 0o700
    listed = c.get("/v1/system/reports", headers=OWNER).json()
    assert [x["id"] for x in listed["reports"]] == [rid] and "screenshot" not in listed["reports"][0]


def test_planted_secrets_in_every_part_never_reach_the_disk_or_the_api(box):
    c, folder = box
    log = logging.getLogger("onemind.gateway")
    for line in SECRETS.values():
        log.warning("request failed: %s", line)
    try:
        raise RuntimeError("boom " + SECRETS["authorization"] + " " + SECRETS["env"])
    except RuntimeError:
        log.exception("handler crashed with %s", SECRETS["cookie"])
    # One report per secret, planted in every part the owner's browser sends; the hub's logs carry all of them.
    for name, secret in SECRETS.items():
        flat = secret.replace("\n", " ")
        planted = body(summary="broke: " + flat, route="/files?q=1#" + flat,
                       actions=[{"at": "2026-12-13T16:05:00Z", "kind": "error", "target": flat[:200]},
                                {"at": "2026-12-13T16:05:01Z", "kind": "navigate", "target": "/files?access_" + "token=" + URL_TOKEN}],
                       user_agent="Mozilla/5.0 " + flat[:280])
        r = c.post("/v1/system/reports", json=planted, headers=OWNER)
        assert r.status_code == 201, (name, r.text)
        assert_clean(r.text)
        rid = r.json()["id"]
        on_disk = (folder / f"{rid}.json").read_text()
        assert_clean(on_disk)
        stored = json.loads(on_disk)
        assert len(stored["hub"]["errors"]) >= len(SECRETS)  # the log lines were captured, only their secrets are gone
        assert "Traceback" in on_disk and "handler crashed" in on_disk
        full = c.get(f"/v1/system/reports/{rid}", headers=OWNER)
        assert_clean(full.text)
        for part in ("summary", "route", "user_agent"):
            assert "[redacted]" in full.json()[part], (name, part)
        assert all("[redacted]" in a["target"] for a in full.json()["actions"]), name
    assert_clean(c.get("/v1/system/reports", headers=OWNER).text)


def test_a_secret_written_to_disk_by_an_older_rule_is_masked_when_read(box):
    """Reading redacts again, so a report saved before a rule existed is cleaned too."""
    c, folder = box
    rid = c.post("/v1/system/reports", json=body(), headers=OWNER).json()["id"]
    path = folder / f"{rid}.json"
    raw = json.loads(path.read_text())
    raw["summary"] = "old " + SECRETS["join_code"]
    raw["hub"]["logs"].append({"at": "x", "level": "INFO", "logger": "t", "message": SECRETS["cookie"]})
    path.write_text(json.dumps(raw))
    assert_clean(c.get(f"/v1/system/reports/{rid}", headers=OWNER).text)
    assert_clean(c.get("/v1/system/reports", headers=OWNER).text)


def test_a_repeat_with_the_same_idempotency_key_files_once(box):
    c, folder = box
    h = {**OWNER, "Idempotency-Key": "report-1"}
    first = c.post("/v1/system/reports", json=body(), headers=h).json()["id"]
    assert c.post("/v1/system/reports", json=body(), headers=h).json()["id"] == first
    assert c.post("/v1/system/reports", json=body(), headers={**OWNER, "Idempotency-Key": "report-2"}).json()["id"] != first
    assert len(list(folder.glob("*.json"))) == 2
    assert "report-1" not in (folder / f"{first}.json").read_text()


def test_the_access_log_is_not_captured(box):
    c, _ = box
    logging.getLogger("uvicorn.access").warning('1.2.3.4 - "GET /v1/files?x=1 HTTP/1.1" 200')
    rid = c.post("/v1/system/reports", json=body(), headers=OWNER).json()["id"]
    assert "GET /v1/files" not in c.get(f"/v1/system/reports/{rid}", headers=OWNER).text


def test_only_the_owner_may_file_or_read(box):
    c, folder = box
    rid = c.post("/v1/system/reports", json=body(), headers=OWNER).json()["id"]
    for h in (ADULT, GUEST, AGENT):
        assert c.post("/v1/system/reports", json=body(), headers=h).status_code == 403
        assert c.get("/v1/system/reports", headers=h).status_code == 403
        assert c.get(f"/v1/system/reports/{rid}", headers=h).status_code == 403
    assert c.post("/v1/system/reports", json=body()).status_code == 401
    assert c.get("/v1/system/reports").status_code == 401
    assert c.get(f"/v1/system/reports/{rid}").status_code == 401
    assert len(list(folder.glob("*.json"))) == 1
    assert required_scopes("POST", "/v1/system/reports") == ("users:admin",)
    assert required_scopes("GET", "/v1/system/reports") == ("instance:read",)


def test_unknown_or_unsafe_ids_are_404(box):
    c, folder = box
    (folder.parent / "outside.json").write_text("{}")
    for bad in ("rpt_0000000000000_000000000000", "..%2Foutside", "outside", "rpt_1_2"):
        assert c.get(f"/v1/system/reports/{bad}", headers=OWNER).status_code == 404


@pytest.mark.parametrize("bad", [
    {"summary": ""}, {"summary": "   "}, {"summary": "x" * 501}, {"route": "/" * 513},
    {"actions": [{"at": "t", "kind": "typed", "target": "x"}]},
    {"actions": [{"at": "t", "kind": "click", "target": "x", "value": "hunter2"}]},
    {"actions": [{"at": "t", "kind": "click", "target": "x"}] * 51},
    {"screenshot": "data:image/svg+xml;base64,PHN2Zz4="}, {"screenshot": "data:image/png;base64,AAAA"},
    {"screenshot": "https://example.com/x.png"}, {"viewport": "big"}, {"extra": 1},
])
def test_bad_reports_are_refused_and_store_nothing(box, bad):
    c, folder = box
    assert c.post("/v1/system/reports", json=body(**bad), headers=OWNER).status_code == 422
    assert not folder.exists() or not list(folder.glob("*.json"))


def test_a_body_over_the_guard_cap_is_413(box):
    c, folder = box
    big = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\0" * 300_000).decode()
    assert c.post("/v1/system/reports", json=body(screenshot=big), headers=OWNER).status_code == 413
    assert not folder.exists()


def test_the_inbox_keeps_only_the_newest_reports(settings, clock, tmp_path):
    sections = {**settings.sections, "reports": ReportsSettings(dir=tmp_path / "reports", max_reports=5)}
    c, folder = make_client(replace(settings, sections=sections), clock), tmp_path / "reports"
    ids = [c.post("/v1/system/reports", json=body(summary=f"problem {i}"), headers=OWNER).json()["id"] for i in range(8)]
    listed = [x["id"] for x in c.get("/v1/system/reports", headers=OWNER).json()["reports"]]
    assert listed == list(reversed(ids))[:5]
    assert len(list(folder.glob("*.json"))) == 5


def test_the_inbox_is_bounded_in_bytes_too(tmp_path):
    store = ReportStore(ReportsSettings(dir=tmp_path / "r", max_reports=100, max_total_bytes=64 * 1024))
    for i in range(10):
        store.save({"id": f"rpt_{i:013d}_{i:012x}", "summary": "x" * 20_000})
    sizes = [p.stat().st_size for p in (tmp_path / "r").glob("*.json")]
    assert sum(sizes) <= 64 * 1024 and len(sizes) == 3
    assert store.list()[0]["id"] == "rpt_0000000000009_000000000009"


def test_the_ring_is_bounded_and_installed_once(empty_ring):
    assert logring.install() is empty_ring
    assert sum(1 for h in logging.getLogger().handlers if isinstance(h, logring.RingHandler)) == 1
    log = logging.getLogger("onemind.test")
    for i in range(logring.LINES + 30):
        log.warning("line %d", i)
    lines, errors = empty_ring.snapshot()
    assert len(lines) == logring.LINES and len(errors) == logring.ERRORS
    assert lines[-1]["message"] == f"line {logring.LINES + 29}"
