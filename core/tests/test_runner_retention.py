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
import os
import pytest
from test_scratch import database as allocate
from test_scratch import ALLOCATIONS

@pytest.fixture
def database(tmp_path, request):
    path = allocate(request, tmp_path / "baseline.sqlite")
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

def test_crash(database):
    os._exit(42)

@pytest.mark.parametrize("index", range(40))
def test_mixed(database, index):
    if index % 10 == 0:
        pytest.skip("control")
    if index % 10 == 1:
        pytest.xfail("control")
    assert database.stat().st_size >= 16384

def test_foreign(database):
    target = database.parent / "foreign"
    target.symlink_to(database)
    assert target.is_symlink()

def test_replaced(database):
    database.rename(database.with_name("original.sqlite"))
    database.write_bytes(b"replacement")

def test_linked(database, tmp_path):
    (tmp_path / "keep-link").hardlink_to(database)

def test_outside(database, request):
    request.config.stash[ALLOCATIONS].records[-1][1] = "../foreign"

@pytest.fixture
def property_resources(tmp_path):
    path = tmp_path / "property-journal.json"
    path.write_text('{"retained": true}')
    return path

def test_property_evidence(property_resources):
    assert property_resources.read_text() == '{"retained": true}'
"""


@pytest.mark.parametrize(("case", "expected"), [
    ("passing", 0), ("mixed", 0), ("crash", 1), ("call", 1), ("setup", 1), ("teardown", 1),
    ("interrupt", 2), ("foreign", 0), ("replaced", 0), ("linked", 0),
    ("worker", 0), ("property-report", 0), ("missing-report", 0), ("outside", 0),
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
    command += ["--scratch-eligibility"]
    if case in {"worker", "mixed", "crash"}:
        command += ["-n", "2", "--dist", "loadgroup", "--max-worker-restart", "0"]
    if case in {"call", "setup", "teardown", "interrupt", "foreign", "replaced", "linked", "crash", "mixed", "outside"}:
        command += [f"test_probe.py::test_{case}"]
    if case == "mixed":
        command += ["test_probe.py::test_property_evidence"]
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
    databases = [path for path in run.rglob("*.sqlite") if path.name != "database.sqlite" or path.stat().st_size >= 16384]
    assert databases
    assert all(path.stat().st_size >= 16384 for path in databases)
    if case == "missing-report":
        assert not (run / "evidence" / "result.json").exists()
        return
    summary = json.loads((run / "evidence" / "result.json").read_text())
    count = {"mixed": 33}.get(case, 1 if expected == 0 else 0)
    if case == "outside" or not hasattr(run.stat(), "st_birthtime"):
        count = 0
    assert len(summary["eligible"]) == count, (summary, completed.stdout, completed.stderr)
    assert summary["released_bytes"] == 0
    assert summary["eligible_bytes"] <= sum(path.stat().st_size for path in databases)
    for item in summary["eligible"]:
        assert (Path(item["folder"]) / "database.sqlite").stat().st_size == item["bytes"]
    if case == "mixed":
        assert len(databases) == 41
        journal, = run.rglob("property-journal.json")
        assert journal.read_text() == '{"retained": true}'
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
    private_report, = tmp_path.glob(".onemind-junit-*.xml")
    assert ET.parse(private_report).getroot().tag == "testsuites"



@pytest.mark.parametrize("workers", [0, 2])
def test_ordinary_launcher_leaves_pytest_base_unchanged(workers, monkeypatch):
    from types import SimpleNamespace
    from test_runner import CoreTestRun

    def forbidden(*args, **kwargs):
        pytest.fail("ordinary pytest must not allocate a private run root")

    monkeypatch.setattr("test_runner.tempfile.mkdtemp", forbidden)
    options = SimpleNamespace(basetemp=None, numprocesses=workers)
    config = SimpleNamespace(option=options, getoption=lambda key, default=None: getattr(options, key, default))
    run = CoreTestRun(False)
    run.pytest_configure(config)
    assert run.root is None
    assert config.option.basetemp is None
    options.basetemp = "caller-owned"
    with pytest.raises(pytest.UsageError, match="isolated --basetemp"):
        run.pytest_configure(config)
    assert config.option.basetemp == "caller-owned"
