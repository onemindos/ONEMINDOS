# SPDX-License-Identifier: Apache-2.0
"""The suite passes a conforming adapter and fails each broken one on the rule it breaks."""

import json
import socket
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from fixture_adapter import Rover  # noqa: E402
from onemind_conformance import QUICK, Gateway, Suite, find_schema_dir, report  # noqa: E402
from onemind_conformance.__main__ import main  # noqa: E402

APP = "acme-rover"
SCHEMA = find_schema_dir()


def run(faults=()):
    with Gateway(APP) as gw:
        rover = Rover(gw.env(), APP, 0, faults)
        stop = rover.start()
        try:
            return {c.name: c for c in Suite(gw, rover.url, SCHEMA, QUICK).run()}
        finally:
            rover.close(stop)


def test_schema_found():
    assert SCHEMA is not None and (SCHEMA / "onemind.integration.schema.json").is_file()


def test_conforming_adapter_passes_every_check():
    checks = run()
    assert [c for c in checks.values() if not c.ok] == []
    assert list(checks) == ["join", "scopes", "telemetry", "actuate", "offline", "stop", "revoke"]
    assert "approved drive" in checks["actuate"].detail and "succeeded" in checks["actuate"].detail


@pytest.mark.parametrize(("fault", "failing"), [
    ("accept_unsigned", "actuate"),
    ("run_twice", "actuate"),
    ("bad_shape", "telemetry"),
    ("foreign_id", "scopes"),
    ("flood", "offline"),
    ("no_link_loss", "offline"),
    ("ignore_revoke", "revoke"),
])
def test_each_broken_rule_fails_its_check(fault, failing):
    checks = run([fault])
    assert checks[failing].ok is False, checks[failing]
    assert report(APP, list(checks.values()))["passed"] is False


def test_unsigned_command_detail_names_the_forgery():
    detail = run(["accept_unsigned"])["actuate"].detail
    assert "no token: answered 200" in detail
    assert "reported moving" in detail


def test_no_adapter_fails_join_and_stops():
    with Gateway(APP) as gw:
        checks = Suite(gw, "http://127.0.0.1:9", SCHEMA, replace(QUICK, join=0.5)).run()
    assert [c.name for c in checks] == ["join"] and checks[0].ok is False


def test_cli_runs_the_adapter_and_writes_a_record(tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    out = tmp_path / "conformance.json"
    code = main(["--app-id", APP, "--adapter-url", f"http://127.0.0.1:{port}", "--quick", "--report", str(out),
                 "--", sys.executable, str(Path(__file__).parent / "fixture_adapter.py"), APP, str(port)])
    record = json.loads(out.read_text())
    assert code == 0 and record["passed"] is True and record["listable"] is False
    assert record["schema"] == "onemind.integration.conformance/v1" and len(record["checks"]) == 7


def test_cli_usage_error_without_command():
    assert main(["--app-id", APP, "--adapter-url", "http://127.0.0.1:1"]) == 2


def test_cli_adapter_that_cannot_start(tmp_path):
    assert main(["--app-id", APP, "--adapter-url", "http://127.0.0.1:1", "--", str(tmp_path / "missing")]) == 2


def test_subprocess_entry_point_prints_usage():
    proc = subprocess.run([sys.executable, "-m", "onemind_conformance", "--help"], capture_output=True, text=True)
    assert proc.returncode == 0 and "--adapter-url" in proc.stdout
