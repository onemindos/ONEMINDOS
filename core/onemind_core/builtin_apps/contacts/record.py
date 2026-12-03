# SPDX-License-Identifier: Apache-2.0
"""The portable contact body stored inside a built-in record."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError

from ...errors import ApiError

PREFIX = "onemind.contact/v1\n"


class Contact(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    phone: Annotated[str, StringConstraints(max_length=80)] = ""
    email: Annotated[str, StringConstraints(max_length=254)] = ""
    address: Annotated[str, StringConstraints(max_length=1024)] = ""
    notes: Annotated[str, StringConstraints(max_length=60_000)] = ""


def validate_body(body: str) -> None:
    if body.startswith(PREFIX):
        try:
            Contact.model_validate_json(body[len(PREFIX):])
        except ValidationError:
            raise ApiError(422, "conflict", "invalid structured contact", reason="invalid_contact") from None


def search_body(body: str) -> str:
    if body.startswith(PREFIX):
        try:
            contact = Contact.model_validate_json(body[len(PREFIX):])
            return " ".join([contact.phone, contact.email, contact.address, contact.notes])
        except ValidationError:
            pass  # Entries created before the Contacts app used free text.
    return body
