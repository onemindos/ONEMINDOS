# SPDX-License-Identifier: Apache-2.0
"""Frozen Stop response models from e0662cfb0, before named scopes."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from onemind_core.jsonbody import JsonBody
from onemind_core.ledger import iso, utc

CATEGORIES = frozenset({"agents", "actions", "apps", "machines", "sessions", "tokens", "network", "physical"})


class StopScope(JsonBody):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["everything", "category", "place", "node", "started_by"]
    id: str | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def valid_target(self):
        if (self.kind == "everything") != (self.id is None):
            raise ValueError("Everything takes no id. A scoped Stop requires the target id.")
        if self.kind == "category" and self.id not in CATEGORIES:
            raise ValueError("Unknown Stop category")
        return self


class StopRequest(JsonBody):
    model_config = ConfigDict(extra="forbid")
    scope: StopScope
    level: Literal["pause", "freeze", "safe_state"]
    duration: Literal["15m", "1h", "until_resumed"]


class StopTarget(BaseModel):
    kind: str
    id: str
    status: Literal["confirmed", "unconfirmed"]
    detail: str


class StopView(StopRequest):
    id: str
    active: bool
    created_at: str
    expires_at: str | None
    resumed_at: str | None
    targets: list[StopTarget]


def older_view(row, now):
    """The pinned gateway projects the persisted broad scope and discards target extras."""
    active = row.resumed_at is None and (
        row.expires_at is None or utc(row.expires_at) > now or row.request["scope"]["kind"] == "everything"
        or bool(row.app_recovery or row.machine_recovery)
    )
    return StopView.model_validate({
        "id": row.id, **row.request, "created_at": iso(row.created_at), "expires_at": iso(row.expires_at),
        "resumed_at": iso(row.resumed_at), "active": active, "targets": row.targets,
    })
