# SPDX-License-Identifier: Apache-2.0
"""Reminders, the first app on OneMind Sync (D-033, docs/design/SYNC.md).

A reminder belongs to the person who created it. Today it has the record, the sync routes
(/v1/sync/reminders/...) and the `onemind reminders` CLI group, which is a client of those routes; the
REST API for agents, MCP read tools and the screens come with the app (follow-ups in SYNC.md section 8).
onemind.app.yaml is read only once "reminders" is on the signed system apps list.
"""

from __future__ import annotations

from pydantic import AwareDatetime, ConfigDict, Field

from ..jsonbody import JsonBody
from ..sync import SyncApp


class ReminderData(JsonBody):
    """What a client sends for a reminder. The id is the operation's item_id; the gateway sets updated_at."""
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=200)
    due_at: AwareDatetime | None = None
    done: bool = False


SYNC = SyncApp("reminders", ReminderData)
