# SPDX-License-Identifier: Apache-2.0
"""Lane S item G, rv7 OS-05: the owner is told plainly what the data disk's encryption protects in this boot's
state, and a TPM re-seal done at boot lands in the audit log exactly once."""

from __future__ import annotations

import json

import pytest

from onemind_core import diskcrypt

from conftest import GUEST
from test_storage import booted, node  # noqa: F401 (pytest fixture)


@pytest.mark.parametrize("state, protects", [
    ({"state": "plain", "fs": "btrfs"}, "nothing"),
    ({"state": "encrypted", "tpm2": True, "sealed": True, "secure_boot": "off"}, "removed-disk"),
    ({"state": "encrypted", "tpm2": True, "sealed": True, "secure_boot": "unknown"}, "removed-disk"),
    ({"state": "encrypted", "tpm2": True, "sealed": True, "secure_boot": "surprise"}, "removed-disk"),
    ({"state": "encrypted", "tpm2": True, "sealed": True}, "removed-disk"),  # an older box: never claims more
    ({"state": "encrypted", "tpm2": True, "sealed": True, "secure_boot": "on"}, "stolen-box"),
    ({"state": "encrypted", "unlock": "passphrase", "tpm2": False, "sealed": False, "secure_boot": "no-efi"}, "typed-key"),
    ({"state": "encrypted", "unlock": "recovery-key", "tpm2": True, "sealed": False, "secure_boot": "on"}, "typed-key"),
    ({"state": "locked"}, "unknown"),
])
def test_what_the_encryption_protects_follows_secure_boot_and_the_seal(state, protects):
    v = diskcrypt.view(state)
    assert v["protects"] == protects and v["summary"].startswith(diskcrypt.SUMMARY[protects])
    assert v["tpm_sealed"] is (state.get("sealed") is True)
    assert ("firmware_change" in v) is v["tpm_sealed"]


def test_the_sentences_say_plainly_what_is_and_is_not_protected():
    assert "not a stolen box" in diskcrypt.SUMMARY["removed-disk"] and "Turn on Secure Boot" in diskcrypt.SUMMARY["removed-disk"]
    assert "stolen box" in diskcrypt.SUMMARY["stolen-box"] and "Not encrypted" in diskcrypt.SUMMARY["nothing"]
    hint = diskcrypt.view({"state": "encrypted", "tpm2": True, "sealed": False})["summary"]
    assert "data-encrypt reseal" in hint                      # a TPM box whose seal failed says how to fix it
    assert "reseal" not in diskcrypt.view({"state": "encrypted", "tpm2": False, "sealed": False})["summary"]


@pytest.mark.parametrize("bad", [None, [], {}, {"state": 3}])
def test_no_state_means_no_claim(bad):
    assert diskcrypt.view(bad) is None


class Log:
    def __init__(self):
        self.lines = []

    def append(self, event, principal=None, action_id=None, data=None):
        self.lines.append((event, principal, data))


def test_a_re_seal_is_audited_once_and_a_new_one_again(tmp_path):
    rec = {"id": "r1", "at": "2026-12-02T10:00:00Z", "trigger": "boot", "ok": True, "pcrs": "7", "secure_boot": "on",
           "extra": "dropped"}
    f, marker, log = tmp_path / "tpm-reseal.json", tmp_path / "tpm-reseal.audited", Log()
    assert diskcrypt.audit_reseal(log, f, marker) is False          # nothing re-sealed this boot
    f.write_text(json.dumps(rec))
    assert diskcrypt.audit_reseal(log, f, marker) is True
    assert diskcrypt.audit_reseal(log, f, marker) is False          # a restarted gateway does not copy it twice
    f.write_text(json.dumps({**rec, "id": "r2", "trigger": "owner"}))
    assert diskcrypt.audit_reseal(log, f, marker) is True
    assert [(e, p, d["id"], d["trigger"]) for e, p, d in log.lines] == [
        ("storage.tpm_resealed", None, "r1", "boot"), ("storage.tpm_resealed", None, "r2", "owner")]
    assert "extra" not in log.lines[0][2] and log.lines[0][2]["secure_boot"] == "on"


def test_the_summary_and_the_audit_log_through_the_gateway(settings, clock, node, tmp_path):  # noqa: F811
    state, reseal = tmp_path / "data-crypt.json", tmp_path / "tpm-reseal.json"
    state.write_text(json.dumps({"state": "encrypted", "unlock": "recovery-key", "tpm2": True, "sealed": True,
                                 "secure_boot": "off", "resealed_at": "2026-12-02T10:00:00Z"}))
    reseal.write_text(json.dumps({"id": "r9", "at": "2026-12-02T10:00:00Z", "trigger": "boot", "ok": True,
                                  "pcrs": "7", "secure_boot": "off"}))
    key = None
    for _ in range(2):                                              # the second start must not audit it again
        with booted(settings, clock, node, enabled=False, key=key, disk_state_file=state, reseal_file=reseal) as c:
            enc, key = c.get("/v1/storage", headers=GUEST).json()["encryption"], c.key
    assert enc["protects"] == "removed-disk" and enc["resealed_at"] == "2026-12-02T10:00:00Z"
    events = [json.loads(line)["event"] for line in settings.audit_path.read_text().splitlines()]
    assert events.count("storage.tpm_resealed") == 1
