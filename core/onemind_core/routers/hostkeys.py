# SPDX-License-Identifier: Apache-2.0
"""Keys and TPM on the Security screen (I27): GET /v1/system/hardware-keys.

The host service (`onemindd host serve`, internal/host/keys.go) reads the TPM's PCR 7 through the kernel
resource manager (/dev/tpmrm0), the FIDO2 security keys fido2-token lists, and whether each NVMe drive
offers sanitize. Owner only, read only. `available` is false, with a reason, when the host service cannot
be reached. Every host field is checked again here (H-06): a value that fails its check is dropped.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal

from fastapi import Depends, FastAPI
from pydantic import BaseModel, ConfigDict, Field

from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope
from ..storage import StorageTimeout, StorageUnavailable

ORDER = 342
HOST_SCHEMA = "onemind.host.keys/v1"
PCR = re.compile(r"^[0-9a-f]{64}$")
USB_ID = re.compile(r"^[0-9a-f]{1,4}$")
NVME = re.compile(r"^/dev/nvme[0-9]{1,3}$")
LABEL = re.compile(r"^[\x20-\x7e]{1,80}$")

register_route_scope("GET,HEAD", r"/v1/system/hardware-keys", ("system:admin",))


class TpmView(BaseModel):
    model_config = ConfigDict(extra="forbid")
    present: bool = Field(description="A TPM 2.0 resource manager (/dev/tpmrm0) exists on this box")
    pcr7_sha256: str | None = Field(default=None, description="PCR 7 (Secure Boot state) now, sha256 bank, hex; the encrypted /data unlock is bound to it")
    problem: str | None = None


class SecurityKeyView(BaseModel):
    model_config = ConfigDict(extra="forbid")
    vendor_id: str
    product_id: str
    name: str | None = None


class NvmeDriveView(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device: str
    model: str | None = None
    crypto_erase: bool
    block_erase: bool
    overwrite: bool
    sanitize: bool = Field(description="The drive offers at least one sanitize action (the fast wipe's hardware path)")


class HardwareKeysView(BaseModel):
    """GET /v1/system/hardware-keys."""

    model_config = ConfigDict(extra="forbid")
    available: bool
    reason: Literal["host_service_unreachable", "host_service_error", "bad_response"] | None = None
    message: str | None = None
    at: datetime | None = Field(default=None, description="The hub's own clock now")
    tpm: TpmView | None = None
    security_keys_available: bool | None = Field(default=None, description="fido2-token could run; false means the list is unknown, not empty")
    security_keys: list[SecurityKeyView] = Field(default_factory=list)
    nvme_available: bool | None = Field(default=None, description="nvme could run; false means the drives are unknown, not absent")
    nvme_drives: list[NvmeDriveView] = Field(default_factory=list)


def parse_keys(body: Any, now: datetime) -> HardwareKeysView:
    if not isinstance(body, dict) or body.get("schema") != HOST_SCHEMA:
        return HardwareKeysView(available=False, reason="bad_response", at=now,
                                message="the host service sent something the gateway does not understand")
    t = body.get("tpm") if isinstance(body.get("tpm"), dict) else {}
    pcr = t.get("pcr7_sha256")
    problem = t.get("problem")
    tpm = TpmView(present=t.get("present") is True, pcr7_sha256=pcr if isinstance(pcr, str) and PCR.fullmatch(pcr) else None,
                  problem=problem[:200] if isinstance(problem, str) and problem else None)
    f = body.get("fido") if isinstance(body.get("fido"), dict) else {}
    keys = []
    for k in (f.get("keys") if isinstance(f.get("keys"), list) else [])[:32]:
        if isinstance(k, dict) and isinstance(k.get("vendor_id"), str) and USB_ID.fullmatch(k["vendor_id"]) \
                and isinstance(k.get("product_id"), str) and USB_ID.fullmatch(k["product_id"]):
            name = k.get("name")
            keys.append(SecurityKeyView(vendor_id=k["vendor_id"], product_id=k["product_id"],
                                        name=name if isinstance(name, str) and LABEL.fullmatch(name) else None))
    n = body.get("nvme") if isinstance(body.get("nvme"), dict) else {}
    drives = []
    for d in (n.get("drives") if isinstance(n.get("drives"), list) else [])[:32]:
        if isinstance(d, dict) and isinstance(d.get("device"), str) and NVME.fullmatch(d["device"]):
            flags = [d.get(x) is True for x in ("crypto_erase", "block_erase", "overwrite")]
            model = d.get("model")
            drives.append(NvmeDriveView(device=d["device"], model=model if isinstance(model, str) and LABEL.fullmatch(model) else None,
                                        crypto_erase=flags[0], block_erase=flags[1], overwrite=flags[2], sanitize=any(flags)))
    return HardwareKeysView(available=True, at=now, tpm=tpm, security_keys_available=f.get("available") is True, security_keys=keys,
                            nvme_available=n.get("available") is True, nvme_drives=drives)


def register(app: FastAPI, gw: Gateway) -> None:
    @app.get("/v1/system/hardware-keys", tags=["system"], operation_id="system.hardware_keys.get", response_model=HardwareKeysView,
             responses=error_responses(401, 403), openapi_extra={"security": [{"bearer": ["system:admin"]}]})
    def hardware_keys(p: Principal = Depends(gw.principal)) -> HardwareKeysView:
        """The TPM's PCR 7, the security keys plugged in and each NVMe drive's sanitize support (read only, owner only).

        `available` is false, with a reason, when the host service cannot be reached; a part the box could
        not read says so (`security_keys_available`, `nvme_available`, `tpm.problem`) instead of showing an empty list."""
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "read the hardware keys", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "only an owner may see the TPM and security keys of this box")
        now = gw.clock()
        try:
            status, body = app.state.hostlink.client.call("GET", "/v1/keys")
        except (StorageUnavailable, StorageTimeout):
            return HardwareKeysView(available=False, reason="host_service_unreachable", at=now,
                                    message="the host service is not reachable from the gateway, so the TPM cannot be read yet")
        if status != 200:
            return HardwareKeysView(available=False, reason="host_service_error", at=now, message=f"the host service answered {status}")
        return parse_keys(body, now)
