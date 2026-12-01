# SPDX-License-Identifier: Apache-2.0
"""Verified-TLS connections to the owner's mail providers."""

import imaplib
import re
import smtplib
import ssl
from collections.abc import Iterator
from datetime import datetime
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser

TIMEOUT = 6
BATCH = 20
MAX_MESSAGE = 256 * 1024


class Mailbox(imaplib.IMAP4_SSL):
    def read(self, size: int) -> bytes:
        # A malformed server can ignore the FETCH partial limit.
        if size > MAX_MESSAGE:
            raise self.abort("mailbox literal exceeded the maximum copy size")
        return super().read(size)


class UnconfirmedSubmission(Exception):
    pass


def _ok(response):
    status, data = response
    if status != "OK":
        raise imaplib.IMAP4.error("mailbox operation refused")
    return data


def receive(account) -> Iterator[tuple[bytes, bytes, bytes | None]]:
    """Read a bounded snapshot of recent INBOX messages without changing server flags."""
    with Mailbox(account.imap_host, 993, ssl_context=ssl.create_default_context(), timeout=TIMEOUT) as box:
        _ok(box.login(account.address, account.password))
        count = int(_ok(box.select("INBOX", readonly=True))[0])
        _, values = box.response("UIDVALIDITY")
        if not values or not isinstance(values[-1], bytes) or not re.fullmatch(rb"[0-9]{1,10}", values[-1]):
            raise imaplib.IMAP4.error("mailbox omitted UIDVALIDITY")
        validity = values[-1]
        if count < 1:
            return
        sequence = f"{max(1, count - BATCH + 1)}:{count}"
        uids = _ok(box.uid("SEARCH", None, sequence))[0].split()
        for uid in reversed(uids[-BATCH:]):
            if not re.fullmatch(rb"[0-9]{1,10}", uid):
                raise imaplib.IMAP4.error("mailbox returned an invalid message UID")
            rows = _ok(box.uid("FETCH", uid, f"(UID RFC822.SIZE BODY.PEEK[]<0.{MAX_MESSAGE}>)"))
            for row in rows:
                if not isinstance(row, tuple):
                    continue
                header, raw = row
                fields = b" ".join([header, *(part for part in rows if isinstance(part, bytes))])
                received_uid = re.search(rb"\bUID ([0-9]{1,10})\b", fields)
                size = re.search(rb"\bRFC822.SIZE ([0-9]{1,12})\b", fields)
                if not received_uid or received_uid[1] != uid or not size:
                    raise imaplib.IMAP4.error("mailbox returned the wrong message identity or size")
                yield validity, uid, raw if len(raw) == int(size[1]) <= MAX_MESSAGE else None
                break


def projection(raw: bytes) -> tuple[str, str]:
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    body = msg.get_body(preferencelist=("plain",))
    try:
        text = body.get_content() if body else "No plain-text body. The original message is saved on this box."
    except (LookupError, UnicodeError):
        text = "Could not decode the plain-text body. The original message is saved on this box."
    title = str(msg.get("Subject", "")).strip()[:200] or "(No subject)"
    return title, f"From {msg.get('From', '')}\nDate {msg.get('Date', '')}\n\n{text}"[:65536]


def submit(account, draft, action_id: str, date: datetime) -> None:
    """Return after SMTP accepts DATA. Closing the socket cannot change acceptance."""
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = account.address, draft.to, draft.subject
    msg["Date"] = date
    msg["Message-ID"] = f"<{action_id}@{account.address.rsplit('@', 1)[1]}>"
    msg.set_content(draft.body)
    smtp = smtplib.SMTP_SSL(account.smtp_host, 465, context=ssl.create_default_context(), timeout=TIMEOUT)
    try:
        smtp.login(account.address, account.password)
        try:
            smtp.send_message(msg, from_addr=account.address, to_addrs=[draft.to])
        except (OSError, smtplib.SMTPServerDisconnected):
            raise UnconfirmedSubmission from None
    finally:
        smtp.close()
