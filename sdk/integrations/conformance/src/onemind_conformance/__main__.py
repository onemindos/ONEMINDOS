# SPDX-License-Identifier: Apache-2.0
"""onemind-integration-conformance: run one adapter against a stand-in box and print the verdict.

    onemind-integration-conformance --app-id acme-rover --adapter-url http://127.0.0.1:8090 \\
        --report conformance.json -- python3 -m acme_rover

The command after `--` starts the adapter with ONEMIND_GATEWAY_URL, ONEMIND_PLUGIN_TOKEN and
ONEMIND_DISPATCH_PUBKEY pointing at the stand-in box. Exit 0: every check passed. 1: a check
failed. 2: usage error or the adapter could not be started.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from .gateway import Gateway
from .suite import QUICK, Check, Suite, Timing, find_schema_dir, report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="onemind-integration-conformance", description=__doc__.split("\n\n")[0])
    ap.add_argument("--app-id", required=True, help="the integration's app id (its manifest metadata.id)")
    ap.add_argument("--adapter-url", required=True, help="where the adapter serves /onemind/v1/integration/*")
    ap.add_argument("--schema-dir", type=Path, help="sdk/schema of a OneMind checkout (found automatically inside one)")
    ap.add_argument("--report", type=Path, help="write the onemind.integration.conformance/v1 record here")
    ap.add_argument("--quick", action="store_true",
                    help="shorter waits for a fast simulator while developing; listing needs the default timing")
    ap.add_argument("command", nargs=argparse.REMAINDER, help="-- then the command that starts the adapter")
    args = ap.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    schema_dir = args.schema_dir or find_schema_dir()
    if not command or schema_dir is None:
        ap.print_usage(sys.stderr)
        print("give the adapter command after -- and, outside a OneMind checkout, --schema-dir", file=sys.stderr)
        return 2
    with Gateway(args.app_id) as gw:
        try:
            proc = subprocess.Popen(command, env={**os.environ, **gw.env()})
        except OSError as exc:
            print(f"could not start the adapter: {exc}", file=sys.stderr)
            return 2
        try:
            timing = QUICK if args.quick else Timing()
            checks = Suite(gw, args.adapter_url, schema_dir, timing).run()
            if proc.poll() is not None:
                checks.append(Check("process", False, f"the adapter exited with {proc.returncode} during the run"))
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
    record = report(args.app_id, checks, timing)
    for c in checks:
        mark = {True: "pass", False: "FAIL", None: "n/a "}[c.ok]
        print(f"{mark}  {c.name:<10} {c.detail}")
    print("conformant" if record["passed"] else "not conformant")
    if args.report:
        args.report.write_text(json.dumps(record, indent=2) + "\n")
    return 0 if record["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
