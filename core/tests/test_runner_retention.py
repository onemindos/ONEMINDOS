# SPDX-License-Identifier: Apache-2.0
"""Exercise the launcher with fresh SQLite files and inspect its actual output."""

import getpass
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

CORE = Path(__file__).resolve().parents[1]
PROBE = """
import sqlite3
import pytest

@pytest.fixture
def database(tmp_path, request):
    runner = request.config.pluginmanager.get_plugin("onemind-test-runner")
    path = runner.database(tmp_path / "baseline.sqlite") if runner else tmp_path / "baseline.sqlite"
    with sqlite3.connect(path) as connection:
        connection.execute("create table scratch (payload blob)")
        connection.execute("insert into scratch values (zeroblob(16384))")
    connection.close()
    (tmp_path / "replay.json").write_text('{"keep": true}')
    return path

@pytest.fixture
def setup_error(database):
    raise ValueError("setup control")

@pytest.fixture
def teardown_error(database):
    yield
    raise ValueError("teardown control")

def test_a_pass(database):
    assert database.stat().st_size >= 16384

def test_call(database):
    assert False, "call control"

def test_setup(setup_error):
    raise AssertionError("unreachable")

def test_teardown(teardown_error):
    pass

def test_interrupt(database):
    raise KeyboardInterrupt

def test_foreign(database):
    target = database.parent / "foreign"
    target.symlink_to(database)
    assert target.is_symlink()

def test_replaced(database):
    database.rename(database.with_name("original.sqlite"))
    database.write_bytes(b"replacement")

def test_linked(database, tmp_path):
    (tmp_path / "keep-link").hardlink_to(database)
"""


@pytest.mark.parametrize(("case", "expected"), [
    ("passing", 0), ("baseline", 0), ("call", 1), ("setup", 1), ("teardown", 1),
    ("interrupt", 2), ("foreign", 0), ("replaced", 0), ("linked", 0),
    ("worker", 0), ("property-report", 0), ("missing-report", 0),
])
def test_core_launcher_keeps_evidence(tmp_path, case, expected):
    probe = tmp_path / "test_probe.py"
    probe.write_text(PROBE)
    config = tmp_path / "pytest.ini"
    config.write_text("[pytest]\n")
    caller = tmp_path / "existing-basetemp"
    caller.mkdir()
    (caller / "sentinel").write_bytes(b"preserve")
    numbered = tmp_path / f"pytest-of-{getpass.getuser()}" / "pytest-0"
    numbered.mkdir(parents=True)
    (numbered / "sentinel").write_bytes(b"earlier numbered run")
    report = tmp_path / "junit.xml"
    env = {
        "PATH": os.environ["PATH"], "PYTHONPATH": str(CORE), "TMPDIR": str(tmp_path),
        "HOME": str(tmp_path), "PYTHONDONTWRITEBYTECODE": "1",
    }
    if case == "property-report":
        property_root = tmp_path / "property-evidence"
        property_root.mkdir()
        (property_root / "shard.json").write_text('{"property_tests": 0}')
        env["ONEMIND_PROPERTY_ARTIFACTS"] = str(property_root)
    command = [sys.executable, "-m", "test_runner", "-q", "-c", str(config), "-p", "no:cacheprovider",
               "--basetemp", str(caller), "test_probe.py::test_a_pass"]
    command += ["-p", "no:junitxml"] if case == "missing-report" else ["--junitxml", str(report)]
    if case != "baseline":
        command += ["--discard-passing-sqlite"]
    if case == "worker":
        command += ["-n", "2", "--dist", "loadgroup"]
    if case in {"call", "setup", "teardown", "interrupt", "foreign", "replaced", "linked"}:
        command += [f"test_probe.py::test_{case}"]
    completed = subprocess.run(command, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=45)
    assert completed.returncode == expected, completed.stdout + completed.stderr
    assert list(caller.iterdir()) == [caller / "sentinel"]
    assert (caller / "sentinel").read_bytes() == b"preserve"
    assert (numbered / "sentinel").read_bytes() == b"earlier numbered run"
    if case != "missing-report":
        assert ET.parse(report).getroot().tag == "testsuites"
    assert len(list(tmp_path.glob("onemind-test-*"))) == 1
    run, = tmp_path.glob("onemind-test-*")
    assert list(run.rglob("replay.json"))
    if case == "passing":
        database, = run.rglob("database.sqlite")
        assert database.stat().st_size == 0
        summary = json.loads((run / "evidence" / "result.json").read_text())
        assert summary["exit_code"] == 0 and summary["sqlite_bytes"][0] >= 16384
    else:
        assert not (run / "evidence" / "result.json").exists()
        assert any(p.stat().st_size >= 16384 for p in run.rglob("*.sqlite"))
        if case in {"call", "setup", "teardown", "interrupt", "foreign", "linked"}:
            assert len(list(run.rglob("database.sqlite"))) == 2
            assert all(p.stat().st_size >= 16384 for p in run.rglob("database.sqlite"))
        if case == "worker":
            assert list(run.glob("pytest/popen-gw*/test_*/*sqlite"))
        if case == "property-report":
            assert (property_root / "shard.json").read_text() == '{"property_tests": 0}'


@pytest.mark.parametrize("option_source", ["cli", "environment", "ini"])
def test_refuses_expanded_existing_junit(tmp_path, option_source):
    report = tmp_path / "previous.xml"
    report.write_bytes(b"protected prior report")
    (tmp_path / "test_probe.py").write_text("def test_must_not_run(): assert False\n")
    config = tmp_path / "pytest.ini"
    config.write_text("[pytest]\n")
    env = {"PATH": os.environ["PATH"], "PYTHONPATH": str(CORE), "TMPDIR": str(tmp_path),
           "HOME": str(tmp_path), "PYTHONDONTWRITEBYTECODE": "1"}
    command = [sys.executable, "-m", "test_runner", "-c", str(config), "-p", "no:cacheprovider"]
    if option_source == "cli":
        command += ["--junitxml=~/previous.xml"]
    elif option_source == "environment":
        env["PYTEST_ADDOPTS"] = "--junitxml=$HOME/previous.xml"
    else:
        config.write_text("[pytest]\naddopts = --junitxml=${HOME}/previous.xml\n")
    completed = subprocess.run(command, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=45)
    assert completed.returncode == 4, completed.stdout + completed.stderr
    assert "refusing to overwrite" in completed.stderr
    assert report.read_bytes() == b"protected prior report"
    assert not list(tmp_path.glob("onemind-test-*"))


def test_refuses_junit_created_during_the_run(tmp_path):
    probe = tmp_path / "test_probe.py"
    probe.write_text(
        "from pathlib import Path\n"
        "def test_create_report():\n"
        "    Path('report.xml').write_bytes(b'other writer')\n"
    )
    config = tmp_path / "pytest.ini"
    config.write_text("[pytest]\n")
    env = {"PATH": os.environ["PATH"], "PYTHONPATH": str(CORE), "TMPDIR": str(tmp_path),
           "HOME": str(tmp_path), "PYTHONDONTWRITEBYTECODE": "1"}
    result = subprocess.run(
        [sys.executable, "-m", "test_runner", "-c", str(config), "-p", "no:cacheprovider",
         "--junitxml", "report.xml", str(probe)],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=45,
    )
    assert result.returncode == 3, result.stdout + result.stderr
    assert (tmp_path / "report.xml").read_bytes() == b"other writer"
    private_report, = tmp_path.glob("onemind-test-*/evidence/junit.xml")
    assert ET.parse(private_report).getroot().tag == "testsuites"
