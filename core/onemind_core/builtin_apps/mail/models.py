# SPDX-License-Identifier: Apache-2.0

from email.errors import HeaderParseError
from email.headerregistry import Address
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, field_validator

from ...appsecrets.api import SealedInput
from ...jsonbody import JsonBody

Hostname = Annotated[str, StringConstraints(pattern=r"(?i)^[a-z0-9-]+(?:\.[a-z0-9-]+)*$", max_length=253)]
Text = Annotated[str, StringConstraints(min_length=1, max_length=254)]


def mailbox(value: str) -> str:
    try:
        address = Address(addr_spec=value)
    except (IndexError, HeaderParseError):
        raise ValueError("enter a single ASCII mail address") from None
    if not value.isascii() or not address.username or not address.domain or address.addr_spec != value:
        raise ValueError("enter a single ASCII mail address")
    return value


class AccountPublic(JsonBody):
    address: Text
    imap_host: Hostname
    smtp_host: Hostname
    _mailbox = field_validator("address")(mailbox)


class Account(AccountPublic):
    password: Annotated[str, StringConstraints(pattern=r"^[ -~]+$", min_length=1, max_length=1024)] = Field(repr=False)


class SetupRequest(JsonBody):
    change: Literal["setup"]
    account: AccountPublic
    sealed: SealedInput


class AccountRef(JsonBody):
    account_id: UUID


class SendRequest(AccountRef):
    change: Literal["send"]
    to: Text
    subject: Annotated[str, StringConstraints(pattern=r"^[^\x00-\x1f\x7f]*$", max_length=200)]
    body: Annotated[str, StringConstraints(min_length=1, max_length=16000)]
    _mailbox = field_validator("to")(mailbox)


class ShareRequest(JsonBody):
    change: Literal["share"]
    record_id: UUID
    version: int = Field(ge=1)
    agent_id: Annotated[str, StringConstraints(pattern=r"^agent:[a-zA-Z0-9_-]+$", max_length=100)]
    allow: bool


MailRequest = Annotated[SetupRequest | SendRequest | ShareRequest, Field(discriminator="change")]


class AccountSummary(AccountRef, AccountPublic):
    pass


class MailSync(JsonBody):
    imported: int
    skipped_large: int


class MailPreview(JsonBody):
    change: Literal["setup", "send", "share"]
    account: AccountPublic | None = None
    message: SendRequest | None = None
    share: ShareRequest | None = None
    title: str | None = None
