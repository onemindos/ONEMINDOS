# SPDX-License-Identifier: Apache-2.0
"""The box screen's lock, on the gateway's side (worklist 60, founder follow-up "a server-side lock for box sessions").

A cookie session the box's own screen opened (the browser on the box talks to the gateway over loopback, with no
proxy header: IdentityService._from_this_box) is a *screen session*. The screen is in the room, so anyone walking
past could use whatever is signed in there. Two things lock it:

- the screen's idle timer: swayidle (Debian) runs `onemind-display lock` after the owner's "lock after" minutes
  (display.py), which calls POST /v1/auth/screen/lock over loopback and shows swaylock (Debian) on the screen;
- the gateway itself, as the fallback when nothing on the screen did: a screen session no request used for that
  long is locked when it is next used (a dashboard left open keeps polling, so this catches a closed tab or a box
  without swayidle; the idle timer is the real one).

An owner can also lock it from anywhere (the dashboard's Display settings, `onemind screen lock`), and the screen
shows swaylock within seconds (the gateway writes `lock-request` in the display folder the screen reads).

A locked session is refused (401 screen_locked) on every route but sign-out and the lock routes, until it is
unlocked with the password of the person it belongs to or of an owner: swaylock asks PAM, PAM's pam_exec runs
onemind-screen-unlock, which posts the typed password to POST /v1/auth/screen/unlock over loopback. That route is
loopback only, rate limited like sign-in, and audited either way. One unlock opens the screen and its sessions.
Nothing here ever creates a session; it only locks and unlocks ones that exist.

**The page's own lock.** Any browser session, wherever it is, can also lock itself: the signed-in page calls
POST /v1/auth/session/lock (its cookie and its OneMind-CSRF header). It is refused on the same routes, with its own
reason (401 session_locked), so a page can tell it from the box screen's lock. There is no unlock for it: the person
signs in again, by the ordinary route with its rate limit and audit, and the hub ends the locked session
(IdentityService.start_session). Installed apps opened before go on until their own hour is over; on the box's own
screen they close with the page (IdentityService.app_session).
"""

from __future__ import annotations

import os
import secrets
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import Request
from sqlalchemy import case, select

from ..auth import Principal
from ..errors import ApiError, ValidSignInRefused
from .crypto import verify_password
from .models import SessionRow, UserRow, iso, utc

if TYPE_CHECKING:
    from .service import IdentityService

# Routes a locked session may still call: signing out, and the locks themselves.
OPEN_WHEN_LOCKED = {("POST", "/v1/auth/logout"), ("POST", "/v1/auth/screen/lock"), ("POST", "/v1/auth/screen/unlock"),
                    ("POST", "/v1/auth/session/lock")}
LOCK_REQUEST = "lock-request"  # in the display folder; onemind-display shows swaylock when it changes
LIMIT_KEY = "screen-unlock"


class ScreenLock:
    def __init__(self, svc: IdentityService):
        self.svc = svc

    # ---- settings -------------------------------------------------------------------------------------
    def _display(self):
        from ..display import DisplaySettings, load

        return self.svc.gw.settings.section(DisplaySettings).dir, load

    def lock_after(self) -> timedelta | None:
        """The owner's "lock after" minutes (Settings > Display); None when the owner chose never."""
        folder, load = self._display()
        minutes = load(folder).lock_after_minutes
        return timedelta(minutes=minutes) if minutes > 0 else None

    # ---- the check on every request ---------------------------------------------------------------
    def refuse_if_locked(self, request: Request, s: SessionRow, user: UserRow, now: datetime) -> None:
        if (request.method, request.url.path) in OPEN_WHEN_LOCKED:
            return
        if s.locked_at is None:
            after = self.lock_after()
            if after is None or now - utc(s.last_seen_at) < after:
                return
            # Nobody used it for the lock-after time: lock it now (the fallback for a screen with no idle timer).
            self.svc.repo.update(SessionRow, [SessionRow.id == s.id, SessionRow.locked_at.is_(None)], self._locked_values(now))
            self.svc.emit("auth", "screen.locked", {"session_ids": [s.id], "by": "idle", "user_id": user.id},
                          self.svc.principal_for(user))
        # The page behind the lock goes on asking. Counted as failed sign-ins, its questions would shut out this address,
        # and the lock with it (WO-130). A wrong password at the lock (unlock, below) does count.
        raise ValidSignInRefused(401, "unauthenticated", "the box's screen is locked: unlock it at the box with your "
                                 "password, or sign in again", reason="screen_locked")

    @staticmethod
    def refuse_if_page_locked(request: Request, s: SessionRow) -> None:
        if s.page_locked_at is not None and (request.method, request.url.path) not in OPEN_WHEN_LOCKED:
            raise ApiError(401, "unauthenticated", "this page is locked: sign in again to go on", reason="session_locked")

    # ---- lock and unlock ------------------------------------------------------------------------------
    def can_unlock(self) -> bool:
        """Somebody could unlock a lock now: an active account with a password. Before setup nobody could, so the
        screen does not lock (it would stay locked for good)."""
        return self.svc.repo.one(select(UserRow.id).where(
            UserRow.disabled.is_(False), UserRow.password_hash.is_not(None)).limit(1)) is not None

    @staticmethod
    def _locked_values(now: datetime) -> dict:
        # A new lock invalidates prior app cookies but cannot restore the grant
        # eligibility of a desktop session already replaced by another person.
        return {"locked_at": now, "screen_app_epoch": case(
            (SessionRow.screen_app_epoch.is_not(None), secrets.token_hex(16)), else_=None)}

    def _live_screen_sessions(self, now: datetime) -> list[SessionRow]:
        rows = self.svc.repo.all(select(SessionRow).where(SessionRow.screen.is_(True), SessionRow.revoked_at.is_(None)))
        return [s for s in rows if self.svc._session_live(s, now)]

    def lock(self, p: Principal | None, by: str) -> dict:
        """Lock every live screen session and ask the screen to show its lock. `by`: screen (the idle timer, from
        loopback) or owner (from anywhere)."""
        now = self.svc.now()
        lock_screen = self.can_unlock()
        ids = [s.id for s in self._live_screen_sessions(now) if s.locked_at is None]
        if ids:
            self.svc.repo.update(SessionRow, [SessionRow.id.in_(ids), SessionRow.locked_at.is_(None)], self._locked_values(now))
        if lock_screen and by != "screen":
            self._request_screen_lock(now)
        self.svc.emit("auth", "screen.locked", {"session_ids": ids, "by": by, "screen_lock": lock_screen}, p)
        return {"locked_sessions": len(ids), "lock_screen": lock_screen, "locked_at": iso(now)}

    def _request_screen_lock(self, now: datetime) -> None:
        folder, _ = self._display()
        try:
            folder.mkdir(parents=True, exist_ok=True)
            tmp = Path(folder) / f".{LOCK_REQUEST}.tmp"
            tmp.write_text(iso(now) + "\n")
            os.replace(tmp, Path(folder) / LOCK_REQUEST)
        except OSError:
            pass  # no screen session on this box: the gateway's own lock still holds

    def unlock(self, request: Request, password: str) -> dict:
        """Loopback only. The password of an owner, or of a person whose screen session is locked, unlocks: an owner
        every screen session, anyone else their own. Exit 0 of onemind-screen-unlock (PAM) means this answered 200."""
        svc, now = self.svc, self.svc.now()
        if not svc._from_this_box(request):
            svc.deny(None, "unlock the box's screen away from the box", reason="screen_not_at_box")  # audits the refusal
            raise ApiError(403, "permission_denied", "the box's screen is unlocked at the box only", reason="screen_not_at_box")
        svc.limiter.check(LIMIT_KEY, now)
        sessions = self._live_screen_sessions(now)
        holders = {s.user_id for s in sessions}
        users = svc.repo.all(select(UserRow).where(UserRow.disabled.is_(False), UserRow.password_hash.is_not(None)))
        who = next((u for u in users if (u.role == "owner" or u.id in holders)
                    and verify_password(password or "", u.password_hash)), None)
        if who is None:
            svc.limiter.fail(LIMIT_KEY, now)
            svc.emit("auth", "screen.unlock_failed", {"reason": "bad_credentials"}, severity="warning")
            raise ApiError(401, "unauthenticated", "wrong password", reason="bad_credentials")
        ids = [s.id for s in sessions if s.locked_at is not None and (who.role == "owner" or s.user_id == who.id)]
        if ids:
            # last_seen_at moves too, so the idle fallback does not lock the session again on its next request.
            svc.repo.update(SessionRow, [SessionRow.id.in_(ids)], {"locked_at": None, "last_seen_at": now})
        svc.emit("auth", "screen.unlocked", {"session_ids": ids, "user_id": who.id}, svc.principal_for(who))
        return {"unlocked_sessions": len(ids), "person": who.profile_name or who.display_name or who.username}

    def person_id(self) -> str | None:
        """Who the box's screen belongs to now (worklist 60, "tie the screen session to a person"): the person of the
        most recently used live screen session, else the first active owner. Downloads on the screen go to them."""
        now = self.svc.now()
        sessions = sorted(self._live_screen_sessions(now), key=lambda s: utc(s.last_seen_at), reverse=True)
        if sessions:
            return sessions[0].user_id
        owners = self.svc.active_owner_ids()
        return sorted(owners)[0] if owners else None
