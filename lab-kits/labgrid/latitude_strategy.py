# SPDX-License-Identifier: Apache-2.0
"""Latitude power and the temporary MAC-scoped PXE window."""

import base64
from enum import Enum, auto
import json
from pathlib import Path
import subprocess
import tempfile

import attr
from labgrid import step, target_factory
from labgrid.driver import ExternalConsoleDriver, ExternalPowerDriver
from labgrid.driver.common import Driver
from labgrid.driver.exception import ExecutionError
from labgrid.strategy import Strategy

CONTROL = "/usr/local/bin/latitude-control"


class BootBlocked(ExecutionError):
    pass


@target_factory.reg_driver
@attr.s(eq=False)
class LatitudePowerDriver(ExternalPowerDriver):
    @Driver.check_active
    @step()
    def off(self):
        policy = subprocess.check_output([CONTROL, "off-policy"], text=True, timeout=15).strip()
        if policy != "enabled":
            raise ExecutionError("Latitude power-off is disabled. Use reset or an OS reboot.")
        super().off()

    @Driver.check_active
    @step()
    def get(self):
        state = subprocess.check_output([CONTROL, "status"], text=True, timeout=15).strip()
        if state not in {"on", "sleep", "off"}:
            raise ExecutionError("Unknown Latitude AMT power state")
        return state != "off"


@target_factory.reg_driver
@attr.s(eq=False)
class LatitudeConsoleDriver(ExternalConsoleDriver):
    def close(self):
        # 26.0 raises from close() if the SSH child already disconnected.
        # Reads still report that failure, but releasing the place must work.
        if self._child is not None and self._child.poll() is not None:
            self._child.communicate()
            self._child = None
            self.status = 0
            return
        super().close()


class Status(Enum):
    unknown = auto()
    pxe = auto()
    booted = auto()


@target_factory.reg_driver
@attr.s(eq=False)
class LatitudeStrategy(Strategy):
    bindings = {"power": "LatitudePowerDriver", "console": "LatitudeConsoleDriver"}
    status = attr.ib(default=Status.unknown)

    @step(args=["status"])
    def transition(self, status):
        status = Status[status] if isinstance(status, str) else status
        if status is self.status:
            return
        if status is Status.pxe:
            self.prepare_pxe()
            try:
                self.power.cycle()
                self.check_boot()
            except (subprocess.SubprocessError, OSError, ExecutionError):
                self.close_pxe()
                raise
        elif status is Status.booted:
            was_in_pxe = self.status is Status.pxe
            self.close_pxe()
            self.require_powered()
            if was_in_pxe:
                self.check_boot(preflight=True)
                self.power.cycle()
            self.check_boot()
        else:
            raise ValueError(f"Unsupported Latitude status {status}")
        self.status = status

    def prepare_pxe(self, *, open_console=True):
        self.require_powered()
        if open_console:
            self.check_boot(preflight=True)
        if open_console:
            self.target.activate(self.console)
        subprocess.run([CONTROL, "pxe-start"], check=True, timeout=60)

    def require_powered(self):
        self.target.activate(self.power)
        if not self.power.get():
            raise ExecutionError("Turn on the Latitude with its power button before starting the lab.")

    def check_boot(self, *, preflight=False, output=None):
        operation = "boot-preflight" if preflight else "boot-check"
        result = subprocess.run([CONTROL, operation], capture_output=True, text=True, timeout=100)
        if result.stdout.strip():
            event = json.loads(result.stdout)
            directory = Path(output) if output else Path(tempfile.mkdtemp(prefix="latitude-boot-"))
            path = directory / "boot-blocked.png"
            path.write_bytes(base64.b64decode(event["png"], validate=True))
            raise BootBlocked(f"Latitude boot needs Zeus ({event['reason']}). Screenshot: {path}")
        result.check_returncode()

    def close_pxe(self):
        subprocess.run([CONTROL, "pxe-stop"], check=True, timeout=30)
        self.status = Status.unknown
