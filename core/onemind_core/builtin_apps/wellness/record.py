# SPDX-License-Identifier: Apache-2.0
"""Portable daily measurements stored in the Wellness built-in record body."""

from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from ...errors import ApiError

PREFIX = "onemind.wellness-day/v1\n"


class WellnessDay(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    date: date
    sleep_minutes: Annotated[int, Field(ge=0, le=1440)] | None = None
    steps: Annotated[int, Field(ge=0, le=2_147_483_647)] | None = None
    heart_rate_bpm: Annotated[int, Field(ge=1, le=1000)] | None = None
    notes: Annotated[str, StringConstraints(max_length=60_000)] = ""


def validate_body(body: str) -> None:
    if body.startswith(PREFIX):
        try:
            WellnessDay.model_validate_json(body[len(PREFIX):])
        except ValidationError:
            raise ApiError(422, "conflict", "invalid daily wellness entry", reason="invalid_wellness_day") from None


def search_body(body: str) -> str:
    if body.startswith(PREFIX):
        try:
            day = WellnessDay.model_validate_json(body[len(PREFIX):])
            return " ".join(str(value) for value in day.model_dump(mode="json", exclude_none=True).values())
        except ValidationError:
            pass  # Older records can contain arbitrary text.
    return body
