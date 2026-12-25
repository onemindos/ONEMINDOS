# SPDX-License-Identifier: Apache-2.0
"""Who was signed in at the box's own screen at a given moment (WO-98).

A download belongs to the person whose session was open when the file was finished, not to whoever is there when the
hub looks a second later. The session table keeps that: every session the screen opened (`screen`) has its start, its
sign-out, its expiry and its last use, and an ended session keeps its row. This only reads those rows. It names
the people with a session open then, nobody or several included, and never fills a gap with an owner or the next person."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import or_, select

from .models import SessionRow

if TYPE_CHECKING:
    from .service import IdentityService


def people_at(svc: IdentityService, when: datetime) -> set[str]:
    """The people with a screen session open at `when`: begun, and not signed out, expired or idle too long by then.
    People are counted, not sessions: two open sessions of one person name that one person."""
    idle = timedelta(hours=svc.cfg.session_idle_hours)
    return set(svc.repo.all(select(SessionRow.user_id).where(
        SessionRow.screen.is_(True), SessionRow.created_at <= when, SessionRow.expires_at > when,
        SessionRow.last_seen_at > when - idle, or_(SessionRow.revoked_at.is_(None), SessionRow.revoked_at > when))))
