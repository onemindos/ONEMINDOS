# SPDX-License-Identifier: Apache-2.0
"""Finder, Windows and Office artifacts are excluded from discovery, not file access."""

import re

_ARTIFACT = r"(?:\.ds_store|\._[^/]*|thumbs\.db|desktop\.ini|\.~lock\.[^/]*#|~\$[^/]+|\.trash-[0-9]+)"
# A system directory's contents are omitted as well. SQLite and PostgreSQL use this same expression.
SYSTEM_PATH_PATTERN = r"(?i)(?:^|/)" + _ARTIFACT + r"(?:/|$)"
_SYSTEM_PATH = re.compile(SYSTEM_PATH_PATTERN)


def system_artifact(path: str) -> bool:
    return _SYSTEM_PATH.search(path) is not None


def hidden_entry(name: str) -> bool:
    return name.startswith(".") or system_artifact(name)
