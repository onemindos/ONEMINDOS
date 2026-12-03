# SPDX-License-Identifier: Apache-2.0
"""Create a key file once, so that a power cut leaves either no file or the whole key.

The gateway makes several keys the first time it starts (the browser profile secret, the secret
store key, the Web Push keys, the backup job key, ...) and refuses to start when one is malformed.
Written the plain way (open, write, close), a new file can reach the disk as a name with no data:
after a power cut it is empty, and every later start fails on it, so the box never comes back by
itself (CI #1627, F26-F35: the gateway in a crash loop after the power cut).

`create_once` writes the key to a private temp file, flushes it to the disk (fsync), hard-links it
into place and then flushes the folder, so the name only ever points at a complete key. The link
fails when the file already exists: a key that may already have sealed data is never replaced.
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path


def fsync_dir(folder: Path) -> None:
    """Make the folder's entries (a new name, a removed temp file) durable. Best effort."""
    try:
        fd = os.open(folder, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def create_once(path: Path, data: bytes, mode: int = 0o600) -> bool:
    """Create `path` holding `data` (file mode `mode`), durably, unless it exists.

    Returns True when this call created it, False when a file was already there (it is left as it
    is: the caller reads it). The folder must exist."""
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        try:
            os.link(tmp, path)
        except FileExistsError:
            return False
        return True
    finally:
        tmp.unlink(missing_ok=True)
        fsync_dir(path.parent)
