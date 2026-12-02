# SPDX-License-Identifier: Apache-2.0
"""Portable fields in a Calendar event's record body."""

import json
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError, model_validator

from ...errors import ApiError


class CalendarEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["onemind.calendar-event/v1"]
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    reminder_minutes: int | None = Field(default=None, ge=0, le=10080, strict=True)
    notes: str = Field(default="", max_length=60000)

    @model_validator(mode="after")
    def ordered(self):
        if self.ends_at <= self.starts_at:
            raise ValueError("the event must end after it starts")
        return self


def parse_event(body: str) -> CalendarEvent | None:
    try:
        value = json.loads(body)
    except ValueError:
        return None
    if isinstance(value, dict) and value.get("schema_version") == "onemind.calendar-event/v1":
        return CalendarEvent.model_validate(value)
    return None


def validate_body(body: str) -> None:
    try:
        parse_event(body)
    except ValidationError as exc:
        raise ApiError(422, "conflict", f"Invalid calendar event: {exc.errors()[0]['msg']}") from None


def search_body(body: str) -> str:
    try:
        event = parse_event(body)
    except ValidationError:
        return body  # The generic editor pre-dates structured Calendar events.
    return event.notes if event else body
