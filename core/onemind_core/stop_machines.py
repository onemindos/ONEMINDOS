# SPDX-License-Identifier: Apache-2.0
"""Confirm a software-only KubeVirt pause using the live VirtualMachineInstance."""

from __future__ import annotations

import re
import time
from collections.abc import Callable

from .backups.kube import Kube, KubeError
from .machines.spec import NAME_PATTERN, NAMESPACE

RESOURCE = "virtualmachineinstances.kubevirt.io"


def _pause_condition(vmi: dict) -> dict | None:
    return next((c for c in vmi.get("status", {}).get("conditions", [])
                 if c["type"] == "Paused" and c["status"] == "True"), None)


class MachineStop:
    def __init__(self, kube: Kube):
        self.kube = kube

    def _read(self, name: str) -> dict:
        return self.kube.get_json(RESOURCE, name, "-n", NAMESPACE, "--ignore-not-found")

    def _change(self, name: str, op: str) -> None:
        path = f"/apis/subresources.kubevirt.io/v1/namespaces/{NAMESPACE}/virtualmachineinstances/{name}/{op}"
        self.kube.run(["replace", "--raw", path, "-f", "-"], stdin="{}")

    @staticmethod
    def _software_only(vmi: dict, name: str) -> bool:
        meta, spec = vmi.get("metadata", {}), vmi.get("spec", {})
        devices = spec.get("domain", {}).get("devices")
        return (meta.get("labels", {}).get("onemind.io/machine") == name
                and not meta.get("deletionTimestamp")
                and devices is not None and not devices.get("hostDevices") and not devices.get("gpus")
                and devices.get("clientPassthrough") is None
                and not any("hostDisk" in volume for volume in spec.get("volumes", []))
                and all(network.get("pod") is not None for network in spec.get("networks", [])))

    def _read_after(self, name: str, uid: str, paused: bool) -> dict:
        deadline = time.monotonic() + 4
        while True:
            vmi = self._read(name)
            if vmi.get("metadata", {}).get("uid") != uid or not self._software_only(vmi, name):
                raise KubeError("The live machine changed during Stop")
            if bool(_pause_condition(vmi)) == paused:
                return vmi
            if time.monotonic() >= deadline:
                raise KubeError("KubeVirt did not report the requested pause state")
            time.sleep(0.2)

    def pause(self, name: str, checkpoint: Callable[[dict], None]) -> tuple[bool, str]:
        try:
            if not re.fullmatch(NAME_PATTERN, name):
                return False, "The machine name is invalid"
            vmi = self._read(name)
            uid = vmi.get("metadata", {}).get("uid")
            if not uid:
                return False, "KubeVirt has no live instance to suspend"
            if not self._software_only(vmi, name):
                return False, "Only managed software-only instances can be suspended by Stop"
            if _pause_condition(vmi):
                return True, "KubeVirt already reports the instance paused"
            if vmi.get("status", {}).get("phase") != "Running":
                return False, "KubeVirt does not report a running instance"
            checkpoint({"uid": uid, "transition": None})
            self._change(name, "pause")
            condition = _pause_condition(self._read_after(name, uid, paused=True))
            if condition and condition.get("reason") == "PausedByUser":
                checkpoint({"uid": uid, "transition": condition.get("lastTransitionTime")})
            return True, "KubeVirt reports the live instance paused"
        except (KubeError, ValueError):
            return False, "KubeVirt pause could not be confirmed"

    def resume(self, item: dict) -> bool:
        name, uid = item["name"], item["uid"]
        try:
            vmi = self._read(name)
            if vmi.get("metadata", {}).get("uid") != uid:
                return True  # The instance paused by this Stop no longer exists.
            condition = _pause_condition(vmi)
            if not condition:
                return True
            if (not self._software_only(vmi, name) or condition.get("reason") != "PausedByUser"
                    or not item["transition"] or condition.get("lastTransitionTime") != item["transition"]):
                return False
            self._change(name, "unpause")
            self._read_after(name, uid, paused=False)
            return True
        except (KubeError, ValueError):
            return False
