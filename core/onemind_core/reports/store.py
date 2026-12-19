# SPDX-License-Identifier: Apache-2.0
"""The problem-report inbox on the hub: /data/onemind/gateway/reports, one JSON file per report.

It lives in the gateway's own folder on /data, which its systemd unit and AppArmor profile already let it write
(os/rootfs/.../onemind-gateway.service ReadWritePaths, /etc/apparmor.d/onemind-gateway); a hub installed with
deploy/install.sh keeps it in the gateway's state directory instead (/var/lib/onemind/reports).

Bounded twice: at most `max_reports` files and `max_total_bytes` in all; filing a new report removes the oldest
until both hold. Files are written whole (temporary file, then rename) with mode 0600 in a 0700 directory, so a
half-written report is never listed and only the gateway's own user can read the folder. Ids are generated here
and checked against ID_RE before any path is built, so a request can never name a file outside the inbox."""

from __future__ import annotations

import json
import os
import re
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..sections import config_section

ID_RE = re.compile(r"^rpt_[0-9]{13}_[0-9a-f]{12}$")


@config_section("reports")
@dataclass(frozen=True)
class ReportsSettings:
    dir: Path = Path("/data/onemind/gateway/reports")  # ONEMIND_REPORTS_DIR: the owner's inbox, the gateway's alone
    max_reports: int = 100                             # ONEMIND_REPORTS_MAX_REPORTS: the oldest go first beyond this
    max_total_bytes: int = 32 * 1024 * 1024            # ONEMIND_REPORTS_MAX_TOTAL_BYTES: all reports together


def new_id() -> str:
    return f"rpt_{int(time.time() * 1000):013d}_{secrets.token_hex(6)}"


class ReportStore:
    def __init__(self, cfg: ReportsSettings):
        self.dir = Path(cfg.dir)
        self.max_reports = max(1, int(cfg.max_reports))
        self.max_total_bytes = max(64 * 1024, int(cfg.max_total_bytes))

    def _files(self) -> list[Path]:
        try:
            names = sorted(p for p in self.dir.iterdir() if p.suffix == ".json" and ID_RE.match(p.stem))
        except FileNotFoundError:
            return []
        return names

    def save(self, report: dict[str, Any]) -> None:
        rid = report["id"]
        if not ID_RE.match(rid):
            raise ValueError("bad report id")
        self.dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.dir, 0o700)
        data = json.dumps(report, separators=(",", ":"), ensure_ascii=False).encode()
        tmp = self.dir / f".{rid}.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.dir / f"{rid}.json")
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        self._trim()

    def _trim(self) -> None:
        files = self._files()
        sizes = {p: p.stat().st_size for p in files}
        total = sum(sizes.values())
        while files and (len(files) > self.max_reports or total > self.max_total_bytes):
            oldest = files.pop(0)
            total -= sizes[oldest]
            oldest.unlink(missing_ok=True)

    def list(self) -> list[dict[str, Any]]:
        """Newest first."""
        out = []
        for p in reversed(self._files()):
            r = self._read(p)
            if r is not None:
                out.append(r)
        return out

    def get(self, rid: str) -> dict[str, Any] | None:
        if not ID_RE.match(rid):
            return None
        return self._read(self.dir / f"{rid}.json")

    @staticmethod
    def _read(p: Path) -> dict[str, Any] | None:
        try:
            r = json.loads(p.read_bytes())
        except (OSError, ValueError):
            return None
        return r if isinstance(r, dict) else None
