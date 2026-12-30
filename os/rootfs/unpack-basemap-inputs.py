# SPDX-License-Identifier: Apache-2.0
"""Unpack the checksum-verified GitHub basemap handoff into a fresh directory."""

from pathlib import Path
import shutil
import stat
import sys
from zipfile import ZipFile

# Raw byte sizes of the dated pair in versions.lock.yaml.
SIZES = {"cities1000.zip": 11134776, "admin1.txt": 149456}


def unpack(archive, destination, sizes=SIZES):
    with ZipFile(archive) as source:
        members = source.infolist()
        if len(members) != len(sizes) or {entry.filename for entry in members} != sizes.keys():
            raise ValueError("unexpected basemap archive layout")
        for entry in members:
            if (entry.file_size != sizes[entry.filename] or entry.flag_bits & 1
                    or stat.S_IFMT(entry.external_attr >> 16) not in (0, stat.S_IFREG)):
                raise ValueError("unexpected basemap archive member")
        for entry in members:
            with source.open(entry) as data, (destination / entry.filename).open("xb") as target:
                shutil.copyfileobj(data, target)


if __name__ == "__main__":
    unpack(Path(sys.argv[1]), Path(sys.argv[2]))
