# SPDX-License-Identifier: Apache-2.0

from ssl import CERT_REQUIRED
from time import monotonic, sleep

import pytest
from onemind_core.appsecrets.crypto import seal_values
from onemind_core.builtin_apps.mail import transport
from onemind_core.builtin_apps.mail.models import Account, SendRequest
from test_builtin_apps import mcp
from test_identity import SoftAuthenticator, csrf, enrol, idc, register_passkey, setup_owner  # noqa: F401

BASE = "/v1/mail"
RECORDS = "/v1/builtin-apps/mail/records"
DOMAIN = "example.test"
RECIPIENT = f"recipient@{DOMAIN}"
ACCOUNT = {"address": f"person@{DOMAIN}", "imap_host": f"imap.{DOMAIN}", "smtp_host": f"smtp.{DOMAIN}"}
MAIL_PASSWORD = "fixture-protocol-credential"
ORIGINAL = f"From: sender@{DOMAIN}\r\nSubject: Season plan\r\n\r\nRemember the pergola.\r\n".encode()


def approve(client, key, action):
    route = f"/v1/actions/{action}/approve"
    options = client.post(route + "-options", headers=csrf(client))
    assert options.status_code == 200, options.text
    response = client.post(route, headers=csrf(client), json={"webauthn": key.assert_(options.json()["challenge"])})
    assert response.status_code == 200, response.text
    return response.json()


def wait_for_action(client, action):
    limit = monotonic() + 5
    while monotonic() < limit:
        current = client.get(f"/v1/actions/{action}", headers=csrf(client)).json()
        if current["state"] in ("succeeded", "failed", "outcome_unknown"):
            return current
        sleep(0.02)
    pytest.fail("Mail action never reached a terminal state")


def test_mail_setup_vault_offline_search_and_approved_submission(idc, settings, monkeypatch):
    setup_owner(idc)
    guest = enrol(idc, "guest", "visitor")
    key = SoftAuthenticator()
    register_passkey(idc, key)
    owner = csrf(idc)
    pk = idc.get("/v1/secrets/public-key", headers=owner).json()
    setup = {"change": "setup", "account": ACCOUNT, "sealed": seal_values(pk, "mail", {"mail": {"password": MAIL_PASSWORD}})}
    setup_headers = {**owner, "Idempotency-Key": "mail-setup"}
    saved = idc.post(BASE + "/requests", headers=setup_headers, json=setup)
    assert saved.status_code == 201, saved.text
    setup_id = saved.json()["id"]
    assert idc.get(BASE + "/accounts", headers=owner).json() == []
    assert idc.get(BASE + f"/requests/{setup_id}", headers=owner).json() == {
        "change": "setup", "account": ACCOUNT, "message": None, "share": None, "title": None,
    }
    assert idc.post(f"/v1/actions/{setup_id}/approve", headers=owner).status_code == 401
    assert approve(idc, key, setup_id)["state"] == "succeeded"
    rows = idc.get(BASE + "/accounts", headers=owner).json()
    assert len(rows) == 1 and rows[0] == {**ACCOUNT, "account_id": rows[0]["account_id"]}
    account = rows[0]["account_id"]
    registry = idc.get("/v1/builtin-apps", headers=owner).json()
    entry = next(app for app in registry if app["id"] == "mail")
    assert entry["mcp_tools"] == ["list_mail_records", "get_mail_records"]
    assert set(entry["nats_subjects"]) == {f"onemind.event.mail.{name}" for name in ("created", "updated", "account_updated", "sent")}
    mail = idc.app.state.mail
    values = [value for value in mail.vault.repo.current(mail.namespace(idc.get("/v1/me", headers=owner).json()["principal"]["id"])).values()]
    assert len(values) == 1 and MAIL_PASSWORD.encode() not in values[0].ciphertext

    def receive(config):
        assert config.password == MAIL_PASSWORD
        return iter([(b"55", b"10", ORIGINAL), (b"55", b"11", None)])
    monkeypatch.setattr(transport, "receive", receive)
    sync = {**owner, "Idempotency-Key": "mail-sync"}
    assert idc.post(BASE + "/sync", headers=sync, json={"account_id": account}).json() == {"imported": 1, "skipped_large": 1}
    assert idc.post(BASE + "/sync", headers=sync, json={"account_id": account}).json() == {"imported": 0, "skipped_large": 1}
    monkeypatch.setattr(transport, "receive", lambda config: (_ for _ in ()).throw(ConnectionError()))
    assert idc.post(BASE + "/sync", headers=sync, json={"account_id": account}).status_code == 503
    inbox = idc.get(RECORDS, params={"q": "pergola"}, headers=owner).json()
    assert len(inbox) == 1 and inbox[0]["title"] == "Season plan"
    path = mail.records.app_dir(mail.entry) / "originals" / f"{inbox[0]['id']}.eml"
    assert path.read_bytes() == ORIGINAL and path.stat().st_mode & 0o777 == 0o600
    assert idc.get("/v1/search", params={"q": "pergola"}, headers=owner).json()[0]["id"] == inbox[0]["id"]
    assert guest.get(BASE + "/accounts").status_code == 403
    assert guest.get(RECORDS).status_code in (403, 404)
    assert guest.get("/v1/search", params={"q": "pergola"}).json() == []
    assert idc.post(RECORDS, headers=sync, json={"kind": "message", "title": "Forged"}).status_code == 403

    token = idc.post("/v1/tokens", headers=owner, json={
        "name": "Mail reader", "principal": {"kind": "agent", "id": "agent:mail-reader"},
        "scopes": ["builtin-records:read"],
    })
    assert token.status_code == 201, token.text
    agent = {"Authorization": "Bearer " + token.json()["one_time"]["token"]}
    tools = mcp(idc, agent, "tools/list")["tools"]
    assert {"list_mail_records", "get_mail_records"} <= {tool["name"] for tool in tools}
    assert "request_mail_records" not in {tool["name"] for tool in tools}
    args = {"name": "get_mail_records", "arguments": {"id": inbox[0]["id"]}}
    assert mcp(idc, agent, "tools/call", **args)["isError"]
    share = {"change": "share", "record_id": inbox[0]["id"], "version": 1, "agent_id": "agent:mail-reader", "allow": True}
    grant = idc.post(BASE + "/requests", headers={**owner, "Idempotency-Key": "grant-mail-read"}, json=share)
    assert grant.status_code == 201, grant.text
    assert mcp(idc, agent, "tools/call", **args)["isError"]
    assert approve(idc, key, grant.json()["id"])["state"] == "succeeded"
    assert mcp(idc, agent, "tools/call", **args)["structuredContent"]["title"] == "Season plan"
    revoke = idc.post(BASE + "/requests", headers={**owner, "Idempotency-Key": "revoke-mail-read"},
                      json={**share, "version": 2, "allow": False})
    assert revoke.status_code == 201, revoke.text
    assert approve(idc, key, revoke.json()["id"])["state"] == "succeeded"
    assert mcp(idc, agent, "tools/call", **args)["isError"]

    sent = []
    monkeypatch.setattr(transport, "submit", lambda config, draft, id, date: sent.append((config.address, draft.to, draft.body)))
    draft = {"change": "send", "account_id": account, "subject": "Re: plan", "to": RECIPIENT, "body": "private reply"}
    headers = {**owner, "Idempotency-Key": "mail-send"}
    response = idc.post(BASE + "/requests", headers=headers, json=draft)
    assert response.status_code == 201, response.text
    send_id = response.json()["id"]
    assert idc.get(BASE + f"/requests/{send_id}", headers=owner).json()["message"] == draft
    assert not sent
    approve(idc, key, send_id)
    assert wait_for_action(idc, send_id)["state"] == "succeeded"
    assert sent == [(ACCOUNT["address"], draft["to"], draft["body"])]
    replay = idc.post(BASE + "/requests", headers=headers, json=draft)
    assert replay.status_code == 200 and replay.json()["id"] == send_id
    assert len(sent) == 1
    audit = settings.audit_path.read_text()
    assert all(value not in audit for value in (MAIL_PASSWORD, "private reply", "pergola", RECIPIENT))


def test_imap_copies_only_current_uids_and_limits_untrusted_messages(monkeypatch):
    requests = []

    class Mailbox:
        def __init__(self, host, port, *, ssl_context, timeout):
            assert host == ACCOUNT["imap_host"] and port == 993 and timeout > 0
            assert ssl_context.check_hostname and ssl_context.verify_mode == CERT_REQUIRED

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def login(self, user, password):
            assert (user, password) == (ACCOUNT["address"], MAIL_PASSWORD)
            return "OK", []

        def select(self, name, *, readonly):
            assert name == "INBOX" and readonly
            return "OK", [b"31"]

        def response(self, kind):
            assert kind == "UIDVALIDITY"
            return kind, [b"456"]

        def uid(self, command, uid, query):
            requests.append((command, uid, query))
            if command == "SEARCH":
                return "OK", [b"82 108"]
            if uid == b"108":
                return "OK", [(b"31 (RFC822.SIZE 99999999 BODY[]<0> {0}", b""), b" UID 108)"]
            return "OK", [(f"30 (UID 82 RFC822.SIZE {len(ORIGINAL)} BODY[]<0>".encode(), ORIGINAL), b")"]

    monkeypatch.setattr(transport, "Mailbox", Mailbox)
    assert list(transport.receive(Account(**ACCOUNT, password=MAIL_PASSWORD))) == [
        (b"456", b"108", None), (b"456", b"82", ORIGINAL),
    ]
    assert requests[0] == ("SEARCH", None, "12:31")
    assert all("BODY.PEEK[]<0.262144>" in query for _, _, query in requests[1:])


def test_smtp_does_not_switch_sender_or_disable_tls(clock, monkeypatch):
    calls = []

    class Submission:
        def __init__(self, host, port, *, context, timeout):
            assert host == ACCOUNT["smtp_host"] and port == 465 and timeout > 0
            assert context.check_hostname and context.verify_mode == CERT_REQUIRED

        def login(self, user, password):
            calls.append((user, password))

        def send_message(self, msg, *, from_addr, to_addrs):
            assert from_addr == ACCOUNT["address"] and str(msg["From"]) == from_addr
            assert to_addrs == [RECIPIENT]
            assert msg["Message-ID"] == f"<action@{DOMAIN}>"
            assert msg.get_content().strip() == "Draft"
            calls.append("sent")

        def close(self):
            calls.append("closed")

    monkeypatch.setattr(transport.smtplib, "SMTP_SSL", Submission)
    draft = SendRequest(change="send", account_id="00000000-0000-4000-8000-000000000001",
                        to=RECIPIENT, subject="", body="Draft")
    transport.submit(Account(**ACCOUNT, password=MAIL_PASSWORD), draft, "action", clock())
    assert calls == [(ACCOUNT["address"], MAIL_PASSWORD), "sent", "closed"]
