# SPDX-License-Identifier: Apache-2.0
"""Latitude power and the temporary MAC-scoped PXE window."""

from enum import Enum, auto
import subprocess

import attr
from labgrid import step, target_factory
from labgrid.driver import ExternalConsoleDriver, ExternalPowerDriver
from labgrid.driver.common import Driver
from labgrid.driver.exception import ExecutionError
from labgrid.strategy import Strategy

CONTROL = "/usr/local/bin/latitude-control"


@target_factory.reg_driver
@attr.s(eq=False)
class LatitudePowerDriver(ExternalPowerDriver):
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
                subprocess.run([CONTROL, "pxe-boot"], check=True, timeout=75)
            except (subprocess.SubprocessError, OSError):
                self.close_pxe()
                raise
        elif status is Status.booted:
            self.close_pxe()
            self.target.activate(self.power)
            self.power.on()
        else:
            raise ValueError(f"Unsupported Latitude status {status}")
        self.status = status

    def prepare_pxe(self, *, open_console=True):
        self.target.activate(self.power)
        self.power.on()
        if open_console:
            self.target.activate(self.console)
        subprocess.run([CONTROL, "pxe-start"], check=True, timeout=60)

    def close_pxe(self):
        subprocess.run([CONTROL, "pxe-stop"], check=True, timeout=30)
        self.status = Status.unknown
