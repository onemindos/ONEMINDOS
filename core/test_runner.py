# SPDX-License-Identifier: Apache-2.0
"""Run core pytest in a fresh namespace and optionally release marked SQLite scratch."""

import json
import os
import shutil
import stat
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pytest

PLUGIN = "onemind-test-runner"
PHASES = ("setup", "call", "teardown")
MAX_DATABASES = 32  # Bound the number of descriptors held until the run ends.


@dataclass
class DatabaseScratch:
    path: Path
    fd: int
    directory: os.stat_result

    def size_if_owned(self):
        folder = self.path.parent
        live = os.fstat(self.fd)
        if (
            folder.resolve(strict=True) == folder
            and os.path.samestat(folder.lstat(), self.directory)
            and stat.S_IMODE(folder.lstat().st_mode) == 0o700
            and list(folder.iterdir()) == [self.path]
            and os.path.samestat(self.path.lstat(), live)
            and stat.S_ISREG(live.st_mode)
            and stat.S_IMODE(live.st_mode) == 0o600
            and live.st_uid == os.getuid()
            and live.st_nlink == 1
        ):
            return live.st_size
        return None


class CoreTestRun:
    __name__ = PLUGIN

    def __init__(self, discard_sqlite):
        self.discard_sqlite = discard_sqlite
        self.root = None
        self.enabled = False
        self.databases = []
        self.expected = Counter()
        self.passed = Counter()
        self.clean = True
        self.finished = False
        self.report_destination = None
        self.published_report = None

    @pytest.hookimpl(wrapper=True, tryfirst=True)
    def pytest_cmdline_main(self, config):
        if config.getoption("looponfail", False) or any(
            target != "popen" for target in config.getoption("tx", [])
        ) or config.getoption("px", []):
            raise pytest.UsageError("use local xdist workers (-n) with the core test launcher")
        return (yield)

    @pytest.hookimpl(tryfirst=True)
    def pytest_configure(self, config):
        if xmlpath := config.getoption("xmlpath", None):
            # Use the same expansion as pytest's JUnit plugin after all of
            # pytest's option sources have been parsed.
            self.report_destination = Path(os.path.expanduser(os.path.expandvars(xmlpath))).absolute()
            if os.path.lexists(self.report_destination):
                self.report_destination = None
                raise pytest.UsageError("refusing to overwrite an existing JUnit output")
            try:
                parent = self.report_destination.parent
                parent.mkdir(parents=True, exist_ok=True)
                self.report_parent = parent.resolve(strict=True)
                self.report_parent_identity = self.report_parent.stat()
            except OSError as exc:
                raise pytest.UsageError(f"cannot prepare JUnit output: {exc}") from exc
        # pytest's stock factory clears a supplied base at first use. Give it
        # only an absent child of a freshly created private directory.
        requested = config.getoption("basetemp")
        parent = Path(requested).absolute().parent if requested else Path(
            os.environ.get("PYTEST_DEBUG_TEMPROOT") or tempfile.gettempdir())
        try:
            parent = parent.resolve(strict=True)
            if parent == parent.parent:
                raise pytest.UsageError("the test run requires a temporary parent below the filesystem root")
            if os.path.expandvars(str(parent)) != str(parent):
                raise pytest.UsageError("the temporary parent must not expand environment variables")
            self.root = Path(tempfile.mkdtemp(prefix="onemind-test-", dir=parent))
        except OSError as exc:
            raise pytest.UsageError(f"cannot create a private test run: {exc}") from exc
        self.root_identity = self.root.lstat()
        config.option.basetemp = str(self.root / "pytest")
        if config.getini("tmp_path_retention_policy") != "all":
            raise pytest.UsageError("the core launcher requires pytest's all retention policy")
        self.enabled = (
            self.discard_sqlite
            and not config.getoption("numprocesses", 0)
            and config.getoption("dist", "no") == "no"
            and not os.environ.get("ONEMIND_PROPERTY_ARTIFACTS")
        )
        if self.enabled or self.report_destination:
            self.evidence = self.root / "evidence"
            self.evidence.mkdir(mode=0o700)
            self.evidence_identity = self.evidence.lstat()
            self.junit = self.evidence / "junit.xml"
            config.option.xmlpath = str(self.junit)

    def publish_report(self, status):
        if self.report_destination is None or status == pytest.ExitCode.USAGE_ERROR:
            return status
        try:
            if not os.path.samestat(self.evidence.lstat(), self.evidence_identity):
                raise OSError("private evidence directory changed")
            fd = os.open(self.junit, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as source:
                if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                    raise OSError("private JUnit output is not a regular file")
                self._copy_report(source)
        except OSError as exc:
            print(f"OneMind JUnit publication failed: {exc}", file=sys.stderr)
            return status if status != pytest.ExitCode.OK else pytest.ExitCode.INTERNAL_ERROR
        return status

    def _copy_report(self, source):
        if self.report_destination.parent.resolve(strict=True) != self.report_parent:
            raise OSError("JUnit output directory changed")
        directory = os.open(self.report_parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            if not os.path.samestat(os.fstat(directory), self.report_parent_identity):
                raise OSError("JUnit output directory changed")
            fd = os.open(self.report_destination.name,
                         os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600,
                         dir_fd=directory)
            with os.fdopen(fd, "wb") as target:
                shutil.copyfileobj(source, target)
                target.flush()
                os.fsync(target.fileno())
                self.published_report = os.fstat(target.fileno())
        finally:
            os.close(directory)

    def database(self, fallback):
        if (
            not self.enabled or not self.clean or len(self.databases) >= MAX_DATABASES
            or fallback.parent.parent != self.root / "pytest"
            or fallback.parent.resolve(strict=True) != fallback.parent
        ):
            return fallback
        folder = Path(tempfile.mkdtemp(prefix="sqlite-", dir=fallback.parent))
        path = folder / "database.sqlite"
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        self.databases.append(DatabaseScratch(path, fd, folder.lstat()))
        return path

    def pytest_collection_finish(self, session):
        if self.enabled:
            for item in session.items:
                if "property_resources" in getattr(item, "fixturenames", ()):
                    self.clean = False
                self.expected.update((item.nodeid, phase) for phase in PHASES)

    def pytest_runtest_logreport(self, report):
        if self.enabled:
            self.clean &= report.passed and not hasattr(report, "wasxfail")
            self.passed[report.nodeid, report.when] += 1

    @pytest.hookimpl(wrapper=True, tryfirst=True)
    def pytest_sessionfinish(self, session):
        result = yield
        self.finished = session.exitstatus == pytest.ExitCode.OK
        return result

    def release(self, status):
        if (
            status != pytest.ExitCode.OK or not self.finished or not self.clean
            or not self.databases or not self.expected or self.expected != self.passed
        ):
            return
        try:
            if self.report_destination and self.report_destination.lstat() != self.published_report:
                return
            if (
                self.root.resolve(strict=True) != self.root
                or not os.path.samestat(self.root.lstat(), self.root_identity)
                or not os.path.samestat(self.evidence.lstat(), self.evidence_identity)
                or stat.S_IMODE(self.root.lstat().st_mode) != 0o700
                or stat.S_IMODE(self.evidence.lstat().st_mode) != 0o700
                or self.junit.resolve(strict=True) != self.junit
                or not stat.S_ISREG(self.junit.lstat().st_mode)
            ):
                return
            with self.junit.open("rb") as report:
                suite = ET.parse(report).getroot()
                os.fsync(report.fileno())
            tests = suite.findall("./testsuite/testcase")
            if suite.tag != "testsuites" or len(tests) * len(PHASES) != sum(self.expected.values()) or any(
                case.tag in ("error", "failure", "skipped") for test in tests for case in test
            ):
                return
            sizes = [database.size_if_owned() for database in self.databases]
            if any(size is None for size in sizes):
                return
            # Persist and verify the controller outcome and planned release
            # outside the database directories before touching their contents.
            summary = self.evidence / "result.json"
            record = {"exit_code": int(status), "tests": len(tests), "sqlite_bytes": sizes}
            with summary.open("x", encoding="utf-8") as stream:
                json.dump(record, stream)
                stream.flush()
                os.fsync(stream.fileno())
            if json.loads(summary.read_text(encoding="utf-8")) != record:
                return
            for database, size in zip(self.databases, sizes, strict=True):
                if database.size_if_owned() != size:
                    return
                # The descriptor has named this same inode since exclusive
                # creation. No directory entry is removed or followed.
                os.ftruncate(database.fd, 0)
        except (OSError, RuntimeError, ValueError, ET.ParseError) as exc:
            print(f"OneMind SQLite release stopped: {exc}", file=sys.stderr)


def main():
    args = sys.argv[1:]
    separator = args.index("--") if "--" in args else len(args)
    options = args[:separator]
    discard = "--discard-passing-sqlite" in options
    options = [arg for arg in options if arg != "--discard-passing-sqlite"]
    run = CoreTestRun(discard)
    try:
        status = pytest.main(options + ["-o", "tmp_path_retention_policy=all"] + args[separator:],
                             plugins=[run])
        status = run.publish_report(status)
        run.release(status)
        return status
    finally:
        for database in run.databases:
            os.close(database.fd)
        if run.root is not None:
            print(f"OneMind test run: {run.root}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
