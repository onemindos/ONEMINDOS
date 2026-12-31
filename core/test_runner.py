# SPDX-License-Identifier: Apache-2.0
"""Run core pytest and optionally record dry-run SQLite scratch eligibility."""

import json
import os
import shutil
import stat
import sys
import tempfile
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import test_scratch

PLUGIN = "onemind-test-runner"


class CoreTestRun:
    __name__ = PLUGIN

    def __init__(self, pilot):
        self.pilot = pilot
        self.root = None
        self.evidence = None
        self.report_destination = None
        self.published_report = None
        self.scopes = {}
        self.completed = {}
        self.phases = {}
        self.finished = False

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
        requested = config.getoption("basetemp")
        if requested and not self.pilot:
            raise pytest.UsageError("use --scratch-eligibility for an isolated --basetemp run")
        if self.pilot:
            parent = Path(requested).absolute().parent if requested else Path(
                os.environ.get("PYTEST_DEBUG_TEMPROOT") or tempfile.gettempdir())
            try:
                parent = parent.resolve(strict=True)
                if parent == parent.parent or os.path.expandvars(str(parent)) != str(parent):
                    raise pytest.UsageError("the isolated run requires a literal temporary parent below the root")
                self.root = Path(tempfile.mkdtemp(prefix="onemind-test-", dir=parent))
            except OSError as exc:
                raise pytest.UsageError(f"cannot create a private test run: {exc}") from exc
            self.root_identity = test_scratch.identity(self.root.lstat())
            config.option.basetemp = str(self.root / "pytest")
            if config.getini("tmp_path_retention_policy") != "all":
                raise pytest.UsageError("the isolated launcher requires pytest's all retention policy")
            if not config.getoption("numprocesses", 0) and config.getoption("dist", "no") == "no":
                config.stash[test_scratch.ALLOCATIONS] = self.new_scope("serial")
            self.evidence = self.root / "evidence"
            self.evidence.mkdir(mode=0o700)
        elif self.report_destination:
            parent = self.report_parent
            directory = parent.stat()
            if (
                os.path.expandvars(str(parent)) != str(parent)
                or directory.st_uid != os.getuid() or directory.st_mode & 0o022
            ):
                raise pytest.UsageError("the JUnit staging parent must be literal and owner-writable only")
            self.evidence = parent
        if self.evidence:
            self.evidence_identity = self.evidence.lstat()
            self.junit = self.evidence / (
                "junit.xml" if self.pilot else f".onemind-junit-{uuid.uuid4().hex}.xml"
            )
            if os.path.lexists(self.junit):
                raise pytest.UsageError("JUnit staging output already exists")
            config.option.xmlpath = str(self.junit)

    def new_scope(self, owner):
        scope = test_scratch.Allocations(Path(tempfile.mkdtemp(prefix="sqlite-owner-", dir=self.root)))
        self.scopes[owner] = scope
        return scope

    @pytest.hookimpl(optionalhook=True)
    def pytest_configure_node(self, node):
        if self.pilot:
            owner = node.gateway.id
            node.workerinput[test_scratch.TRANSFER] = str(self.new_scope(owner).root)

    @pytest.hookimpl(optionalhook=True)
    def pytest_testnodedown(self, node, error):
        if self.pilot:
            output = getattr(node, "workeroutput", {})
            if error is None and output.get("exitstatus") == pytest.ExitCode.OK:
                self.completed[node.gateway.id] = output.get(test_scratch.TRANSFER)

    def pytest_runtest_logreport(self, report):
        if self.pilot:
            key = (getattr(report, "worker_id", "serial"), report.nodeid, report.when)
            self.phases[key] = key not in self.phases and report.passed and not hasattr(report, "wasxfail")

    @pytest.hookimpl(wrapper=True, tryfirst=True)
    def pytest_sessionfinish(self, session):
        result = yield
        self.finished = session.exitstatus == pytest.ExitCode.OK
        if "serial" in self.scopes:
            self.completed["serial"] = self.scopes["serial"].records
        return result

    def publish_report(self, status):
        if self.report_destination is None or self.evidence is None or status == pytest.ExitCode.USAGE_ERROR:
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

    def record_eligibility(self, status):
        if not self.pilot:
            return
        eligible = []
        reason = "evaluated"
        try:
            if (
                self.root.resolve(strict=True) != self.root
                or test_scratch.identity(self.root.lstat()) != self.root_identity
                or not os.path.samestat(self.evidence.lstat(), self.evidence_identity)
            ):
                print("OneMind scratch retained: run or evidence directory changed", file=sys.stderr)
                return
            if status != pytest.ExitCode.OK or not self.finished:
                reason = "controller failed or was interrupted"
            elif not self.scopes or self.completed.keys() != self.scopes.keys() or any(
                not isinstance(records, list) for records in self.completed.values()
            ):
                reason = "missing or failed worker ownership report"
            elif None in self.root_identity:
                reason = "filesystem birth identity unavailable"
            elif (
                self.junit.resolve(strict=True) != self.junit
                or not stat.S_ISREG(self.junit.lstat().st_mode)
                or (self.report_destination and self.report_destination.lstat() != self.published_report)
            ):
                reason = "run or report identity changed"
            else:
                suite = ET.parse(self.junit).getroot()
                cases = suite.findall("./testsuite/testcase")
                calls = sum(phase == "teardown" for _, _, phase in self.phases)
                if suite.tag != "testsuites" or not calls or len(cases) != calls:
                    reason = "incomplete JUnit evidence"
                else:
                    for owner, records in self.completed.items():
                        eligible.extend(self.scopes[owner].verify(records, owner, self.phases))
            summary = self.evidence / "result.json"
            with summary.open("x", encoding="utf-8") as stream:
                json.dump({"exit_code": int(status), "reason": reason, "eligible": eligible,
                           "eligible_bytes": sum(item["bytes"] for item in eligible),
                           "released_bytes": 0}, stream)
                stream.flush()
                os.fsync(stream.fileno())
        except (OSError, RuntimeError, ValueError, ET.ParseError) as exc:
            print(f"OneMind scratch retained: eligibility evidence unavailable: {exc}", file=sys.stderr)


def main():
    args = sys.argv[1:]
    separator = args.index("--") if "--" in args else len(args)
    options = args[:separator]
    pilot_flags = {"--scratch-eligibility", "--discard-passing-sqlite"}
    pilot = any(arg in pilot_flags for arg in options)
    options = [arg for arg in options if arg not in pilot_flags]
    if pilot:
        options += ["-p", "test_scratch", "-o", "tmp_path_retention_policy=all"]
    run = CoreTestRun(pilot)
    try:
        status = pytest.main(options + args[separator:], plugins=[run])
        status = run.publish_report(status)
        run.record_eligibility(status)
        return status
    finally:
        if run.root is not None:
            print(f"OneMind test run: {run.root}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
