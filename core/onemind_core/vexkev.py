# SPDX-License-Identifier: Apache-2.0
"""Market 3.0 task 7: the CISA KEV list and the mirrored publisher VEX documents of the active catalogue release.

The signed catalogue release (sdk/tools/catalogue-build, unpacked by internal/update/catalog.go) carries
kev.json (the CVE ids on CISA's Known Exploited Vulnerabilities list) and vex/<name>.json (OpenVEX documents a
publisher or the OneMind reviewers mirrored, reviewed and shipped in the signed release: the only VEX the box
applies). The gateway only reads them: risk.py turns a KEV CVE found in an app's images into the Red row, and the on-box scan passes the VEX documents to Trivy (imagescan.py) so a CVE a
publisher says is not exploitable is not counted. No release, or a file that does not parse, gives nothing: the
box never guesses a list, and risk.py then says "kev" is still unchecked.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

log = logging.getLogger("onemind.vexkev")

CVE_RE = re.compile(r"^CVE-[0-9]{4}-[0-9]{4,}$")
VEX_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}\.json$")
MAX_BYTES = 8 << 20
MAX_VEX_TOTAL = 900 * 1024  # a Kubernetes ConfigMap holds at most 1 MiB; the mirror must fit in one


def _read(path: Path) -> object | None:
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BYTES:
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        log.warning("ignoring %s: %s", path.name, exc.__class__.__name__)
        return None


def load_kev(release: Path | None) -> frozenset[str] | None:
    """The KEV CVE ids of the release, or None when it has no readable list (so the box does not claim a check)."""
    doc = _read(release / "kev.json") if release is not None else None
    cves = doc.get("cves") if isinstance(doc, dict) else None
    if not isinstance(cves, list) or not cves:
        return None
    return frozenset(c for c in cves if isinstance(c, str) and CVE_RE.match(c))


def load_vex(release: Path | None) -> dict[str, str]:
    """{file name: OpenVEX JSON text} of the release's mirror; a document that is not OpenVEX is skipped."""
    out: dict[str, str] = {}
    folder = release / "vex" if release is not None else None
    if folder is None or folder.is_symlink() or not folder.is_dir():
        return out
    total = 0
    for p in sorted(folder.iterdir()):
        doc = _read(p) if VEX_NAME_RE.match(p.name) else None
        if not isinstance(doc, dict) or not isinstance(doc.get("statements"), list):
            continue
        text = json.dumps(doc, separators=(",", ":"))
        total += len(text)
        if total > MAX_VEX_TOTAL:
            log.warning("the VEX mirror is larger than one ConfigMap; %s and later files are not used", p.name)
            break
        out[p.name] = text
    return out
