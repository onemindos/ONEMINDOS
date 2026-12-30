# SPDX-License-Identifier: Apache-2.0
"""Probe the shipped rootfs, not an assembled disk, boot or authenticated API."""
import hashlib
import json
from pathlib import Path
import platform
import socket
import sqlite3
import sys

ATTRIBUTION = "Places: GeoNames (geonames.org), CC BY 4.0"

INDEX = Path("/usr/lib/onemind/maps/places/cities.sqlite")
PYTHON = Path("/usr/lib/onemind/gateway/venv/bin/python3")
BOARDS = {"x86_64-efi": ("x86_64", 62), "arm64-efi": ("aarch64", 183)}


def lookup(provider):
    positive = provider.search("Paris, FR", 1)
    negative = provider.search("onemindqxofflineplacenegativea3751", 1)
    for result in (positive, negative):
        if (result.state, result.precision, result.street_level, result.attribution) != (
            "ready", "city", False, ATTRIBUTION
        ):
            raise ValueError("The shipped city index must be ready and attributed")
    if [(hit.name, hit.country) for hit in positive.places] != [("Paris", "FR")] or negative.places:
        raise ValueError("Unexpected public town or negative-control result")
    return {"town": "Paris, FR", "negative_matches": 0, "attribution": positive.attribution}


def probe(board):
    from onemind_core.geo.map_packs import MapSettings
    from onemind_core.geo.places import Places

    arch, machine = BOARDS[board]
    with Path("/proc/self/exe").open("rb") as executable:
        elf = executable.read(20)
    if (platform.machine() != arch or elf[:6] != b"\x7fELF\x02\x01"
            or int.from_bytes(elf[18:20], "little") != machine
            or Path(sys.executable) != PYTHON):
        raise ValueError("Runner or shipped interpreter architecture mismatch")
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise ValueError("Unexpected network interface")
    mounts = [line.split() for line in Path("/proc/self/mountinfo").read_text().splitlines()]
    roots = [fields for fields in mounts if fields[4] == "/"]
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    if (len(roots) != 1 or "ro" not in roots[0][5].split(",")
            or int(status["CapEff"], 16) != 0 or status["NoNewPrivs"].strip() != "1"):
        raise ValueError("Rootfs isolation requirements were not met")
    release = platform.freedesktop_os_release()
    if (release.get("ID"), release.get("VERSION_ID")) != ("debian", "13"):
        raise ValueError("Expected Debian 13 rootfs")
    if MapSettings().places_index != INDEX or INDEX.is_symlink() or not INDEX.is_file():
        raise ValueError("Expected the shipped default index")
    with INDEX.open("rb") as index:
        digest = hashlib.file_digest(index, "sha256").hexdigest()
    print(json.dumps({"scope": "rootfs-only", "board": board, "arch": arch, "elf_machine": machine,
                      "debian": "13", "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
                      "index_sha256": digest, **lookup(Places(INDEX))}))


if __name__ == "__main__":
    probe(sys.argv[1])
