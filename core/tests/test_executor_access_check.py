# SPDX-License-Identifier: Apache-2.0
"""Gate review #1458: the cluster check runs before approved actions, not before the gateway starts."""

from __future__ import annotations

import subprocess
from pathlib import Path

from onemind_core.catalog import AppEntry
from onemind_core.executors import KubernetesExecutor, make_executor

CHECK = ["kubectl", "--request-timeout=5s", "auth", "can-i", "create", "namespaces", "--quiet"]


class Cluster:
    """A fake kubectl: the access check answers `allowed` (0) or not; every other command succeeds."""

    def __init__(self, allowed: int | Exception = 0, stderr: str = ""):
        self.allowed = allowed
        self.stderr = stderr
        self.calls: list[list[str]] = []

    def __call__(self, argv, **kwargs):
        self.calls.append(list(argv))
        if list(argv) == CHECK:
            if isinstance(self.allowed, Exception):
                raise self.allowed
            return subprocess.CompletedProcess(argv, self.allowed, "", self.stderr)
        return subprocess.CompletedProcess(argv, 0, "", "")


def app() -> AppEntry:
    return AppEntry(id="demo", dir=Path("."), manifest={"metadata": {"id": "demo"}, "spec": {}})


def test_factory_turns_the_check_on_for_the_real_executor():
    assert make_executor("kubernetes").check_access is True


def test_action_fails_before_touching_the_cluster_when_access_is_denied():
    cluster = Cluster(1, "error: You must be logged in to the server (Unauthorized)")
    ex = KubernetesExecutor(runner=cluster, check_access=True)
    got = ex.run("app.stop", app())
    assert got.outcome == "failed"
    assert "nothing was changed" in got.message and "Unauthorized" in got.message
    assert cluster.calls == [CHECK]  # no scale, no apply
    assert got.steps[0]["check"] == "cluster access"


def test_unreachable_cluster_or_missing_kubectl_fails_the_action_not_the_gateway():
    for problem, words in ((subprocess.TimeoutExpired(CHECK, 15), "did not answer"),
                           (FileNotFoundError(), "not found")):
        cluster = Cluster(problem)
        got = KubernetesExecutor(runner=cluster, check_access=True).run("app.restart", app())
        assert got.outcome == "failed" and words in got.message
        assert cluster.calls == [CHECK]


def test_check_retries_until_it_passes_then_is_remembered():
    cluster = Cluster(1)
    ex = KubernetesExecutor(runner=cluster, check_access=True)
    assert ex.run("app.stop", app()).outcome == "failed"
    cluster.allowed = 0  # k3s came up: no gateway restart needed
    first = ex.run("app.stop", app())
    assert first.outcome == "succeeded"
    second = ex.run("app.stop", app())
    assert second.outcome == "succeeded"
    assert cluster.calls.count(CHECK) == 2  # failed once, passed once, then not asked again
    assert cluster.calls[-1][:2] == ["kubectl", "get"]  # the action itself ran (reads the workloads)


def test_plugin_settings_wait_for_the_same_check():
    cluster = Cluster(1)
    got = KubernetesExecutor(runner=cluster, check_access=True).configure_plugin(app(), {"a": 1})
    assert got.outcome == "failed" and cluster.calls == [CHECK]
