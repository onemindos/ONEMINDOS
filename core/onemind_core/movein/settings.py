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
    # The agent backup unit that copies ONEMIND_BUILTIN_RECORDS_ROOT (/data/storage/apps on the image):
    # firstboot's backup_system_paths() puts /data/storage in the `system` unit. Empty: no unit copies the
    # records, so they never read as "in a verified backup" and clean-up stays locked with that reason.
    records_unit: str = "system"
    # The unit that holds ONEMIND_PHOTOS_DIR (photos/service.py PHOTOS_UNIT). Photos is off on the image
    # today; a library placed under /data/storage is in the `system` unit, so set this to "system" then.
    photos_unit: str = "photos"
    # Vault entries live in the gateway database, which firstboot puts in the `system` unit (sqlite gateway.db).
    vault_unit: str = "system"
    max_file_bytes: int = 16 * 1024**2  # largest export file read in one request

    def validate(self) -> None:
        for name in ("records_unit", "photos_unit", "vault_unit"):
            value = getattr(self, name)
            if value and not UNIT_RE.match(value):
                raise ValueError(f"{env_name('move_in', name)} must be a backup unit name such as 'photos'")
        if not 1024 <= self.max_file_bytes <= 256 * 1024**2:
            raise ValueError(f"{env_name('move_in', 'max_file_bytes')} must be between 1 KiB and 256 MiB")
