# SPDX-License-Identifier: Apache-2.0
"""MH-4: Synadia Agent Protocol §13 sender identity (onemind_core.agent_identity).

The VECTOR_* values are the upstream known-answer vectors, public halves only (no seed is copied):
synadia-ai/synadia-agents test-fixtures/identity/sender-vectors.json and id-sig-vectors.json, and
the spec's §13.3.3 parse fixtures (synadia-agent-sdk-docs core-protocol.md v0.3.1)."""

import base64
import json
from datetime import UTC, datetime, timedelta

import pytest

from onemind_core.agent_identity import (MAX_NONCES_PER_USER, SenderRejected, SenderVerifier, id_input,
                                         parse_header, sender_header, sender_input, valid_account,
                                         verified_registration)
from onemind_core.natsconf import load_seed, new_user_key

VECTOR_USER = "UCDUW5V44EBDBIK2FL4CTNDBQFNGBEZVJHSZGQVKRHASN4AV4IWPB5NT"
VECTOR_ACCOUNT = "AABYLMBR6Q2CDXTLGRQCFA2GP76BGCDF7NZF2OVHH4RQ7L3Y3TZWJDRL"
VECTOR_TS = datetime(2026, 8, 28, 12, 0, 0, tzinfo=UTC)
PROMPT = "agents.prompt.demo-agent.alice.example"
HELLO = b'{"prompt":"hello"}'


def signed(account, nonce, sig, *, sub=PROMPT, name=None):
    fields = {"v": 1, "account": account, "user": VECTOR_USER, **({"name": name} if name else {}),
              "sub": sub, "ts": "2026-08-28T12:00:00Z", "nonce": nonce, "sig": sig}
    return json.dumps(fields, separators=(",", ":"))


# (header, arrival subject, payload) from sender-vectors.json
SENDER_VECTORS = {
    "global-account-signed": (signed("$G", "nonce-global-account-signed",
        "NlnxA8iJk5QpVhPXXIpupBplgKpqeGKuHZVqlKMn-koXrvdnE-Er_qUMX1jkOYLEmRPR9DuthxlxZRAVFueEDw"), PROMPT, HELLO),
    "named-account-signed": (signed("ACME", "nonce-named-account-signed",
        "mnC5G9UMTeicJ5F5gQ3kVGUUraiGKs-ugwqz7nruKIdmnrWpBlVNhgBUdlIKTGgy9bt24XHZc7XpY5wXBKRXCA", name="claude-code"),
        PROMPT, HELLO),
    "operator-account-signed": (signed(VECTOR_ACCOUNT, "nonce-operator-account-signed",
        "EPGc0tNF0ZQeBqXUduwUp3zdi33k1AKIXOX-PUPSeY9QtS4V3d2EZLq-fHuPuYkw6Cc3HdVn_jVI58Y_3YBZBw", name="claude-code"),
        PROMPT, HELLO),
    "empty-payload-status": (signed("$G", "nonce-empty-payload-status",
        "Z4Dv8YE7z_cMMFRwD6qRgdhAVw2iD2JbtjYr6iOB9GkD7oXYQMHuu58_lQTQxv2P8sv8KLHIFpSq6u9s3VioAg",
        sub="agents.status.demo-agent.alice.example"), "agents.status.demo-agent.alice.example", b""),
}
VECTOR_HB_SUBJECT = "agents.hb.demo-agent.alice.example"
VECTOR_HB = base64.b64decode("eyJhZ2VudCI6ImRlbW8tYWdlbnQiLCJvd25lciI6ImFsaWNlIiwiaW5zdGFuY2VfaWQiOiJkZW1vLWFnZW50LWV4YW1w"
                             "bGUtMSIsInRzIjoiMjAyNi0wOC0yOFQxMjowMDowMFoiLCJpbnRlcnZhbF9zIjozMH0=")
VECTOR_HB_HEADER = signed("$G", "nonce-signed-heartbeat",
                          "WkuqcZx4Rrj33Q0Htym0WTEimbzvzK4CTitstqzMCkWMa0oe9549yr6lJrddOJHsHMxy2SIt-AcZordHetFUDQ",
                          sub=VECTOR_HB_SUBJECT)
# id-sig-vectors.json "subject-token-abbrev": metadata.agent differs from the wire token
VECTOR_ID = {"agent": "claude-code", "owner": "alice", "user_nkey": VECTOR_USER, "account": "$G",
             "id_sig": "CQHb49N_2H33nB99PCcvI_nflmmpF6nfHNqAt_1RvFSd6qv15TbpaIwmQN85lxVsGDajjNDthB80OiADFkpJAA"}
VECTOR_ID_PROMPT = "agents.prompt.cc.alice.laptop"


def info(metadata, prompt=VECTOR_ID_PROMPT):
    return {"name": "agents", "id": "VMKS6MHK71PCPWGY38A7N5", "version": "0.1.0", "metadata": metadata,
            "endpoints": [{"name": "prompt", "subject": prompt, "queue_group": "agents"},
                          {"name": "status", "subject": prompt.replace(".prompt.", ".status."), "queue_group": "agents"}]}


def at(when):
    return lambda: when


def test_signed_input_is_the_spec_bytes():
    assert sender_input(VECTOR_ACCOUNT, VECTOR_USER, PROMPT, "2026-08-28T12:00:00Z",
                        "nonce-operator-account-signed", HELLO) == (
        b"AGENT-SENDER-V1\n" + VECTOR_ACCOUNT.encode() + b"\n" + VECTOR_USER.encode() + b"\n" + PROMPT.encode()
        + b"\n2026-08-28T12:00:00Z\nnonce-operator-account-signed\n"
        b"8a44725210b9dcd4fefd9f0eca07b70ae45e69274a3105fb25eb426a2cf8bbf4\n")
    assert id_input(VECTOR_USER, "$G", "claude-code", "alice", VECTOR_ID_PROMPT) == (
        b"AGENT-ID-V1\n" + VECTOR_USER.encode() + b"\n$G\nclaude-code\nalice\nagents.prompt.cc.alice.laptop\n")


@pytest.mark.parametrize("name", sorted(SENDER_VECTORS))
def test_upstream_signed_requests_verify(name):
    header, subject, payload = SENDER_VECTORS[name]
    sender = SenderVerifier(at(VECTOR_TS + timedelta(seconds=10))).classify(header, subject, payload, user=VECTOR_USER)
    assert (sender.user, sender.trust) == (VECTOR_USER, "verified")


def test_upstream_signed_heartbeat_verifies_once_inside_its_window():
    verifier = SenderVerifier(at(VECTOR_TS + timedelta(seconds=29)))
    assert verifier.classify(VECTOR_HB_HEADER, VECTOR_HB_SUBJECT, VECTOR_HB, user=VECTOR_USER).trust == "verified"
    with pytest.raises(SenderRejected) as replay:
        verifier.classify(VECTOR_HB_HEADER, VECTOR_HB_SUBJECT, VECTOR_HB, user=VECTOR_USER)
    assert replay.value.code == 401 and str(replay.value) == "replayed"
    late = SenderVerifier(at(VECTOR_TS + timedelta(seconds=31)))
    with pytest.raises(SenderRejected, match="replay window"):
        late.classify(VECTOR_HB_HEADER, VECTOR_HB_SUBJECT, VECTOR_HB, user=VECTOR_USER)


def test_a_forged_or_moved_signature_never_verifies():
    verifier = SenderVerifier(at(VECTOR_TS))
    header, subject, payload = SENDER_VECTORS["global-account-signed"]
    fields = json.loads(header)
    forged = json.dumps({**fields, "sig": "A" + fields["sig"][1:]})
    cases = [(forged, subject, payload), (header, subject, b'{"prompt":"rm -rf"}'),     # other payload
             (header, "agents.prompt.demo-agent.alice.other", payload),                    # transplanted
             (json.dumps({**fields, "account": "ACME"}), subject, payload),                # swapped agent ID
             (json.dumps({**fields, "ts": "2026-08-28T12:00:01Z"}), subject, payload)]     # moved in time
    for value, arrival, body in cases:
        with pytest.raises(SenderRejected) as rejected:
            verifier.classify(value, arrival, body, user=VECTOR_USER)
        assert rejected.value.code == 401
    with pytest.raises(SenderRejected) as other_key:  # a valid signature by a key we do not expect
        verifier.classify(header, subject, payload, user=new_user_key()[1])
    assert other_key.value.code == 403
    # None of the failures used the nonce up: the genuine request still verifies once.
    assert verifier.classify(header, subject, payload, user=VECTOR_USER).trust == "verified"


def test_absent_claimed_and_malformed_headers():
    verifier = SenderVerifier(at(VECTOR_TS))
    assert verifier.classify(None, PROMPT, HELLO, user=VECTOR_USER) is None
    assert verifier.classify('{"v":2,"anything":true}', PROMPT, HELLO, user=VECTOR_USER) is None  # unknown v: absent
    claim = verifier.classify(json.dumps({"v": 1, "account": "$G", "user": VECTOR_USER, "name": "claude-code"}),
                              PROMPT, HELLO, user=new_user_key()[1])
    assert claim.trust == "claimed"  # display only, whoever it names
    header = json.loads(SENDER_VECTORS["global-account-signed"][0])
    for bad in ("not json", "[]", json.dumps({**header, "v": "1"}), json.dumps({k: v for k, v in header.items() if k != "user"}),
                json.dumps({**header, "user": VECTOR_USER[:-1] + "J"}), json.dumps({**header, "account": "acme corp"}),
                json.dumps({**header, "account": VECTOR_ACCOUNT[:-1] + "M"}),  # NKEY shape, bad CRC
                json.dumps({k: v for k, v in header.items() if k != "nonce"}), json.dumps({**header, "nonce": "a.b"}),
                json.dumps({**header, "ts": "yesterday"}), json.dumps({**header, "ts": "2026-08-28T12:00:00"}),
                json.dumps({**header, "sig": header["sig"] + "=="}), json.dumps({**header, "name": 7})):
        with pytest.raises(SenderRejected) as rejected:
            parse_header(bad)
        assert rejected.value.code == 400


def test_agent_id_accounts_follow_the_spec_fixtures():
    for good in (VECTOR_ACCOUNT, "ACME", "$G", "AGENTS", "ONEMIND"):
        assert valid_account(good)
    for bad in ("", "acme corp", "a.b", "*", VECTOR_ACCOUNT[:-1] + "M", "A" + VECTOR_ACCOUNT[1:].lower(), None):
        assert not valid_account(bad)  # an A-prefixed 56-character account must pass the NKEY check


def test_hub_signature_round_trips_and_is_spent_once(tmp_path):
    seed, public = new_user_key()
    (tmp_path / "gateway.nk").write_text(seed)
    pub, sign = load_seed(tmp_path / "gateway.nk")
    now = datetime(2026, 11, 11, 22, 0, 0, tzinfo=UTC)
    value = sender_header(sign, pub, "ONEMIND", PROMPT, HELLO, now, name="onemind")
    fields = json.loads(value)
    assert list(fields) == ["v", "account", "user", "name", "sub", "ts", "nonce", "sig"] and " " not in value
    assert (fields["user"], fields["ts"], len(fields["nonce"])) == (public, "2026-11-11T22:00:00Z", 22)
    verifier = SenderVerifier(at(now + timedelta(seconds=3)))
    assert verifier.classify(value, PROMPT, HELLO, user=public).trust == "verified"
    with pytest.raises(SenderRejected, match="replayed"):
        verifier.classify(value, PROMPT, HELLO, user=public)
    assert json.loads(sender_header(sign, pub, "ONEMIND", PROMPT, HELLO, now))["nonce"] != fields["nonce"]


def test_one_key_cannot_flood_the_nonce_set(tmp_path):
    seed, public = new_user_key()
    (tmp_path / "agent.nk").write_text(seed)
    pub, sign = load_seed(tmp_path / "agent.nk")
    now = datetime(2026, 11, 11, 22, 0, 0, tzinfo=UTC)
    verifier = SenderVerifier(at(now))
    for _ in range(MAX_NONCES_PER_USER):
        verifier.classify(sender_header(sign, pub, "AGENTS", PROMPT, HELLO, now), PROMPT, HELLO, user=public)
    with pytest.raises(SenderRejected, match="too many"):
        verifier.classify(sender_header(sign, pub, "AGENTS", PROMPT, HELLO, now), PROMPT, HELLO, user=public)
    verifier.clock = at(now + timedelta(seconds=31))  # the window moved on: old nonces are forgotten
    later = sender_header(sign, pub, "AGENTS", PROMPT, HELLO, now + timedelta(seconds=31))
    assert verifier.classify(later, PROMPT, HELLO, user=public).trust == "verified"


def test_registration_id_sig_verifies_only_over_the_agents_own_fields():
    assert verified_registration(info(VECTOR_ID)) == (VECTOR_USER, VECTOR_ID_PROMPT)
    stolen = new_user_key()[1]
    for claim in (info({k: v for k, v in VECTOR_ID.items() if k != "id_sig"}),      # no id_sig
                  info(VECTOR_ID, prompt="agents.prompt.cc.alice.mac"),               # misdirected prompt subject
                  info({**VECTOR_ID, "owner": "mallory"}),
                  info({**VECTOR_ID, "account": "ACME"}),
                  info({**VECTOR_ID, "user_nkey": stolen}),                           # someone else's key
                  {**info(VECTOR_ID), "name": "other-service"},
                  {**info(VECTOR_ID), "endpoints": "prompt"}, {"name": "agents"}, None, []):
        assert verified_registration(claim) is None
