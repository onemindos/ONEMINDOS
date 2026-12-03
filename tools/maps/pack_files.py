#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Writes pack.json and the region catalogue (onemind.map.regions/v1) for packs cut by build-packs.sh.

Formats match core/onemind_core/geo/map_packs.py: pack.json = {id, region, bytes, sha256, installed_at};
catalogue = {"schema": "onemind.map.regions/v1", "regions": [{id, region, bytes, sha256, url}]}.
"""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--packs", required=True, help="directory holding <id>/archive.pmtiles and <id>/region.txt")
    ap.add_argument("--base-url", required=True, help="HTTPS URL prefix; the archive is <base-url>/<id>.pmtiles")
    ap.add_argument("--catalogue", required=True)
    args = ap.parse_args(argv)
    base = urlsplit(args.base_url)
    if base.scheme != "https" or not base.hostname or base.username or base.fragment:
        print("--base-url must be https without credentials", file=sys.stderr)
        return 2
    packs = Path(args.packs)
    regions = []
    for folder in sorted(p for p in packs.iterdir() if p.is_dir()):
        if not ID.match(folder.name):
            print(f"bad pack id {folder.name!r}", file=sys.stderr)
            return 2
        archive = folder / "archive.pmtiles"
        name = (folder / "region.txt").read_text(encoding="utf-8").strip()
        record = {"id": folder.name, "region": name, "bytes": archive.stat().st_size, "sha256": sha256(archive)}
        installed = {**record, "installed_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        (folder / "pack.json").write_text(json.dumps(installed, indent=2) + "\n", encoding="utf-8")
        regions.append({**record, "url": f"{args.base_url.rstrip('/')}/{folder.name}.pmtiles"})
    document = {"schema": "onemind.map.regions/v1", "regions": regions}
    Path(args.catalogue).write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{len(regions)} pack(s) described")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
