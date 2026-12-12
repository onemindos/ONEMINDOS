#!/usr/bin/python3
# SPDX-License-Identifier: Apache-2.0
"""At boot, remove every lab side copy of an app (scripts/lab-dev.sh app; founder decision 2026-12-12, option 1).

`lab-dev.sh app` records each side copy in RECORD (one file per app id, listing the image refs that push imported)
before it applies anything. A side copy lives in its own namespace labdev-<id>, labelled onemind.io/lab-dev=true,
with empty data, and k3s would start it again after a reboot. This runs once per boot (onemind-labdev-clean.service,
only when RECORD exists): it waits for k3s to answer, deletes every namespace with that label (their volumes go with
them), removes the recorded images and then RECORD. If k3s never answers, RECORD stays and the next boot tries again.
It never touches an app's real namespace (app-<id>) or an image the push did not import.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

RECORD = Path("/data/onemind/lab-dev-apps")
LABEL = "onemind.io/lab-dev=true"
K3S = "/usr/local/bin/k3s"
KUBECONFIG = "/run/k3s/k3s.yaml"
APP_ID = re.compile(r"^[a-z0-9]([a-z0-9-]{0,57}[a-z0-9])?$")
REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:@-]{0,511}$")


def kubectl(*args: str) -> list[str]:
    return [K3S, "kubectl", "--kubeconfig", KUBECONFIG, "--request-timeout=15s", *args]


def recorded(record: Path) -> tuple[list[str], list[str]]:
    """(app ids, image refs) from RECORD; names or lines that are not plain are skipped."""
    ids, refs = [], []
    if not record.is_dir() or record.is_symlink():
        return ids, refs
    for f in sorted(record.iterdir()):
        if not f.is_file() or f.is_symlink() or not APP_ID.match(f.name):
            continue
        ids.append(f.name)
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if REF.match(line) and line not in refs:
                refs.append(line)
    return ids, refs


def clean(record: Path = RECORD, run=subprocess.run, sleep=time.sleep, wait_s: int = 600) -> int:
    ids, refs = recorded(record)
    waited = 0
    while run(kubectl("get", "--raw", "/readyz"), capture_output=True, timeout=30).returncode != 0:
        if waited >= wait_s:
            print(f"labdev-clean: k3s did not answer within {wait_s} s; {record} stays for the next boot")
            return 1
        sleep(10)
        waited += 10
    cp = run(kubectl("delete", "namespace", "-l", LABEL, "--ignore-not-found=true", "--wait=true", "--timeout=300s"),
             capture_output=True, timeout=330)
    if cp.returncode != 0:
        print(f"labdev-clean: deleting the lab namespaces failed; {record} stays for the next boot")
        return 1
    print(f"labdev-clean: removed the lab side copies of {', '.join(ids) or 'no recorded app'}")
    for ref in refs:
        run([K3S, "ctr", "-n", "k8s.io", "images", "rm", ref], capture_output=True, timeout=60)
    shutil.rmtree(record, ignore_errors=True)
    return 0


def main() -> int:
    if not RECORD.exists():
        return 0
    return clean()


if __name__ == "__main__":
    sys.exit(main())
