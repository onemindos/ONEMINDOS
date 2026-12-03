# SPDX-License-Identifier: Apache-2.0
"""Scale app workloads down and read the effect back from Kubernetes."""

from __future__ import annotations

import json
from collections.abc import Callable

from .backups.kube import Kube, KubeError


class AppStop:
    def __init__(self, kube: Kube):
        self.kube = kube

    def _workloads(self, namespace: str) -> list[dict]:
        return self.kube.get_json("deployment,statefulset", "-n", namespace).get("items", [])

    def _scale(self, namespace: str, kind: str, name: str, version: str, replicas: int) -> None:
        patch = {"metadata": {"resourceVersion": version}, "spec": {"replicas": replicas}}
        # The gateway can patch Deployment/StatefulSet resources in app namespaces.
        self.kube.run(["patch", kind, name, "-n", namespace, "--type=merge", "-p", json.dumps(patch)])

    def freeze(self, app_id: str, checkpoint: Callable[[list[dict]], None]) -> tuple[bool, str]:
        namespace = f"app-{app_id}"
        try:
            objects = self._workloads(namespace)
            changes = [dict(app=app_id, kind=o["kind"].lower(), name=o["metadata"]["name"],
                            uid=o["metadata"]["uid"], version=o["metadata"]["resourceVersion"],
                            replicas=o["spec"].get("replicas", 1)) for o in objects if o["spec"].get("replicas", 1)]
            if changes:
                checkpoint(changes)  # survive a crash between changing a workload and reporting its result
            for item in changes:
                self._scale(namespace, item["kind"], item["name"], item["version"], 0)
            if any(o["spec"].get("replicas", 1) for o in self._workloads(namespace)):
                return False, "Kubernetes still requests app replicas"
            jobs = self.kube.get_json("cronjobs,horizontalpodautoscalers", "-n", namespace).get("items", [])
            if jobs:
                return False, "A scheduler or autoscaler can still start workloads in this app"
            self.kube.wait_no_pods(namespace, 5)
            return True, "Kubernetes reports zero app replicas and no pods"
        except (KubeError, KeyError, ValueError):
            return False, "Kubernetes did not confirm that the app stopped"

    def resume(self, item: dict) -> bool:
        namespace = f"app-{item['app']}"
        try:
            args = (item["kind"], item["name"], "-n", namespace)
            workload = self.kube.get_json(*args)
            if workload["metadata"]["uid"] != item["uid"]:
                return False
            desired = workload["spec"].get("replicas", 1)
            if desired == item["replicas"]:
                return True  # already restored or the request never reached Kubernetes
            if desired != 0:
                return False  # another actor changed it; do not replace their setting
            self._scale(namespace, item["kind"], item["name"], workload["metadata"]["resourceVersion"], item["replicas"])
            after = self.kube.get_json(*args)
            return after["metadata"]["uid"] == item["uid"] and after["spec"].get("replicas", 1) == item["replicas"]
        except (KubeError, KeyError, ValueError):
            return False
