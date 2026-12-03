# SPDX-License-Identifier: Apache-2.0
"""Clock records carry a portable time zone or a timestamp with an offset."""
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ...errors import ApiError


def validate_input(record) -> None:
    if len(record.body) <= 80:
        try:
            if record.kind == "zone":
                ZoneInfo(record.body)
                return
            if datetime.fromisoformat(record.body).tzinfo is not None:
                return
        except (ZoneInfoNotFoundError, ValueError):
            pass
    raise ApiError(422, "conflict", "world clocks need an IANA zone and alarms need a timestamp with an offset")
