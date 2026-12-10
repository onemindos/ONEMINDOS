#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Wrap Debian's installed-package support reports for the gateway."""
import json
import os
import subprocess

report = {}
for status in ("ended", "limited", "earlyend"):
    report[status] = subprocess.check_output(
        ["check-support-status", "--type", status, "--no-heading"],
        env={**os.environ, "LC_ALL": "C"},
        encoding="utf-8",
    ).strip()

print(json.dumps({"schema": "onemind.debian-security-support/v1", **report},
                 ensure_ascii=False, indent=2))
