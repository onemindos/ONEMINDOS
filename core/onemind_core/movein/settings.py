# SPDX-License-Identifier: Apache-2.0
"""Move to OneMind settings: ONEMIND_MOVE_IN_*."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..sections import config_section, env_name

UNIT_RE = re.compile(r"^[a-z0-9][a-z0-9:_-]{0,63}$")


@config_section("move_in")
@dataclass(frozen=True)
class MoveInSettings:
    # Lane L3 sets this on a trial box: a banner shows and clean-up at the source stays locked.
    trial_box: bool = False
    # The agent backup unit that copies ONEMIND_BUILTIN_RECORDS_ROOT. Empty: no unit does (the shipped
    # image's `system` unit copies /data/onemind, not /data/storage/apps), so imported contacts, events
    # and notes can never read as "in a verified backup", and clean-up stays locked with that reason.
    records_unit: str = ""
    photos_unit: str = "photos"  # the unit that holds ONEMIND_PHOTOS_DIR (photos/service.py PHOTOS_UNIT)
    max_file_bytes: int = 16 * 1024**2  # largest export file read in one request

    def validate(self) -> None:
        for name in ("records_unit", "photos_unit"):
            value = getattr(self, name)
            if value and not UNIT_RE.match(value):
                raise ValueError(f"{env_name('move_in', name)} must be a backup unit name such as 'photos'")
        if not 1024 <= self.max_file_bytes <= 256 * 1024**2:
            raise ValueError(f"{env_name('move_in', 'max_file_bytes')} must be between 1 KiB and 256 MiB")
