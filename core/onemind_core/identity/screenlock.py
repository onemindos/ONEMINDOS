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

WO-72, one sign-in screen: the box's sign-in screen shows who can open it (GET /v1/auth/screen/people: an id and a name
each, the person who used the screen last first) and sends the chosen person, or a typed sign-in name, with the
password. Then only that person's password is checked. Without either (swaylock, the fallback) the password is tried
against everyone who may open the screen, as before. Who may open it is one rule for all of it (`_may_open`), and
every wrong try counts on one limit for the whole screen, so trying several names gives nobody more tries. The names go
only to a program of the box's own screen account, never to a web page (screenpeer.from_box_screen_program).
WO-73 adds an opt-in handoff for the native desktop. The password unlock issues a short-lived grant, and the
native desktop confirms that the same lock opened before its dashboard can redeem that grant.

**The page's own lock.** Any browser session, wherever it is, can also lock itself: the signed-in page calls
POST /v1/auth/session/lock (its cookie and its OneMind-CSRF header). It is refused on the same routes, with its own
reason (401 session_locked), so a page can tell it from the box screen's lock. There is no unlock for it: the person
signs in again, by the ordinary route with its rate limit and audit, and the hub ends the locked session
(IdentityService.start_session). Installed apps opened before go on until their own hour is over; on the box's own
screen they close with the page (IdentityService.app_session).
"""

from __future__ import annotations

import json
import os
import re
import secrets
import stat
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from threading import RLock
from typing import TYPE_CHECKING
from uuid import UUID

from fastapi import Request
from sqlalchemy import case, select, update

from ..auth import Principal
from ..errors import ApiError, ValidSignInRefused
from ..screenpeer import LOOPBACK_NAMES, from_box_screen, from_box_screen_program
from .crypto import sha256_hex, verify_password
from .models import SessionRow, UserRow, iso, utc

if TYPE_CHECKING:
    from .service import IdentityService

# Routes a locked session may still call: signing out, and the locks themselves.
IDLE_LEASE_PATH = "/v1/auth/screen/handoff/idle"
OPEN_WHEN_LOCKED = {("POST", IDLE_LEASE_PATH), ("POST", "/v1/auth/logout"), ("POST", "/v1/auth/screen/lock"), ("POST", "/v1/auth/screen/unlock"),
                    ("POST", "/v1/auth/session/lock")}
LOCK_REQUEST = "lock-request"  # in the display folder; onemind-display shows the lock until this is gone
LOCK_ANSWER = "lock-request-answer"  # the latest authenticated answer, also observable after unlink
LOCK_ANSWER_RECOVERY = "lock-request-answer-recovery"  # exact answers when the primary journal cannot be updated
BOOT_WORD = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
LOCK_TIME = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z"
RETAINED_ANSWERS = 8
REPLACED_IDS = r"(?: via ([0-9a-f]{32}(?:,[0-9a-f]{32}){0,7}))?"
LEGACY_REQUEST = re.compile(rf"{LOCK_TIME}\n(?:(setup|owner) ([0-9a-f]{{32}})\n)?")
DURABLE_REQUEST = re.compile(
    rf"pending ({BOOT_WORD}|-) ([0-9]{{1,20}}) ([0-9a-f]{{32}})(?: ([1-9][0-9]{{0,18}}){REPLACED_IDS})?\n"
    r"(setup|owner) ([0-9a-f]{32})\n"
)
DURABLE_ANSWER = re.compile(
    rf"answered ({BOOT_WORD}) (0|[1-9][0-9]{{0,18}}){REPLACED_IDS}\n([0-9a-f]{{32}}) ([0-9a-f]{{32}})\n"
)
LEGACY_ANSWER = re.compile(rf"{LOCK_TIME}\n([0-9a-f]{{32}}) ([0-9a-f]{{32}})\n")
LOCK_SECONDS = {"setup": 9, "owner": 50}
SEAT_ENDED = "seat-ended"  # in the display folder; written when the seat's session is revoked, so onemind-display covers it at once
LAST_PERSON = "last-person.json"  # in the display folder, for the gateway only: who opened the screen last, and when
SEAT_DIR = "private-seat"
LIMIT_KEY = "screen-unlock"
OWNER_ONLY = "Only an owner can open this screen after a restart."
HANDOFF_LIFETIME = timedelta(seconds=30)
FACTOR_LIFETIME = timedelta(minutes=5)
FACTOR_COOKIE = "__Host-onemind-screen-factor"
PAGE_WAITS = 5.0    # seconds; a page behind the lock asks more often than that, so without a question none waits there
BOOT_ID_PATH = Path("/proc/sys/kernel/random/boot_id")


def legacy_lock_record(pattern, text):
    match = pattern.fullmatch(text)
    if match:
        try:
            datetime.fromisoformat(text.partition("\n")[0])
        except ValueError:
            return None
    return match


def _boot_time() -> float:
    # CLOCK_BOOTTIME includes suspend, so a code cannot regain time while the seat sleeps.
    return time.clock_gettime(getattr(time, "CLOCK_BOOTTIME", time.CLOCK_MONOTONIC))


def _lock_boot_id() -> str:
    try:
        return str(UUID(BOOT_ID_PATH.read_text(encoding="ascii").strip()))
    except (OSError, ValueError):
        return "-"  # the watcher treats a missing clock identity as expired


@dataclass
class ScreenProof:
    digest: str
    user_id: str
    revision: int | None
    expires_at: datetime
    expires_on_boot_clock: float
    setup_only: bool = False

    def expired(self, now: datetime) -> bool:
        return now >= self.expires_at or _boot_time() >= self.expires_on_boot_clock


@dataclass
class ScreenGrant(ScreenProof):
    opened: bool = False
    consumed: bool = False
    held_session: str | None = None
    profile: str | None = None


@dataclass
class ScreenOpening:
    """An accepted password whose lock is still up: it opens when the page behind it says that it shows something. The
    number opens nothing; it only tells the sign-in screen that this is still about its own password."""
    number: str
    user_id: str
    since: float                     # _boot_time() of the password
    session_id: str | None = None    # the desktop's sign-in it opens; None until a new one is made
    shown: bool = False


@dataclass
class ScreenFactor(ScreenProof):
    failed: int = 0
    profile: str | None = None


class ScreenLock:
    def __init__(self, svc: IdentityService):
        self.svc = svc
        # The box runs one gateway process. All native transitions and session creation share this lock.
        # There is only one pending unlock. Losing the process invalidates it.
        self.transition = RLock()
        self.grant: ScreenGrant | None = None
        self.factor: ScreenFactor | None = None
        self.replaced: dict[str, tuple[str, datetime]] = {}
        self.seat_session: str | None = None
        # The pending owner's last sign-in in the browser on the box's screen (not through the native lock).
        self.setup_browser: str | None = None
        self.seat_profile: str | None = None
        self.switch_pending: str | None = None
        self.restart_requested: str | None = None
        self.restart_boot: str | None = None
        self.desktop_end_nonce: str | None = None
        self.launch_generation: str | None = None
        self.idle_choice = 0
        self.arrival_deadline: float | None = None
        self.aged_native_open = False
        self.idle_ack: tuple[str, int, float, bool] | None = None
        self.opening: ScreenOpening | None = None
        self.page_waiting_at: float | None = None    # when a page of the seat last heard that the screen is locked
        self._restore_seat()

    def forget_seat_eligibility(self, user_id: str) -> None:
        with self.transition:
            if self.replaced.pop(user_id, None) is not None:
                opened = self._last_opened()
                if opened:
                    self._remember(opened[1], opened[0])

    def _private_folder(self, create=False) -> Path:
        folder, _ = self._display()
        folder = Path(folder)
        if create:
            folder.mkdir(parents=True, exist_ok=True)
        outer = folder.lstat()
        if not stat.S_ISDIR(outer.st_mode) or outer.st_uid != os.geteuid() or outer.st_mode & 0o022:
            raise OSError("unsafe display folder")
        private = folder / SEAT_DIR
        if create:
            private.mkdir(mode=0o700, exist_ok=True)
        inner = private.lstat()
        if not stat.S_ISDIR(inner.st_mode) or inner.st_uid != os.geteuid() or inner.st_mode & 0o077:
            raise OSError("unsafe seat folder")
        return private

    def _seat_document(self) -> dict:
        try:
            fd = os.open(self._private_folder() / LAST_PERSON, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, encoding="utf-8") as stream:
                st = os.fstat(stream.fileno())
                if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid() or st.st_mode & 0o077 or st.st_nlink != 1:
                    return {}
                value = json.loads(stream.read(16385))
                return value if st.st_size <= 16384 and isinstance(value, dict) else {}
        except (OSError, ValueError):
            return {}

    def _restore_seat(self) -> None:
        doc = self._seat_document()
        sid = doc.get("session_id")
        if isinstance(sid, str) and len(sid) <= 40:
            row = self.svc.repo.get(SessionRow, sid)
            if (row and row.screen and row.transport == "cookie"
                    and row.user_id == doc.get("seat_person", doc.get("id"))):
                self.seat_session = sid
                self.seat_profile = self._nonce(doc.get("profile"))
                self.desktop_end_nonce = self._nonce(doc.get("desktop_end_nonce")) or secrets.token_hex(16)
                self.launch_generation = self._nonce(doc.get("launch_generation"))
        self.switch_pending = self._nonce(doc.get("switch_pending"))
        self.restart_requested = self._nonce(doc.get("restart_requested"))
        self.restart_boot = self._nonce(doc.get("restart_boot"))
        replaced = doc.get("replaced")
        if isinstance(replaced, dict):
            for uid, entry in replaced.items():
                if len(uid) > 40 or not isinstance(entry, list) or len(entry) != 2:
                    continue
                sid, deadline = entry
                if not isinstance(sid, str) or len(sid) > 40 or not isinstance(deadline, str):
                    continue
                try:
                    self.replaced[uid] = sid, utc(datetime.fromisoformat(deadline))
                except ValueError:
                    continue

    def _holders(self, sessions: list[SessionRow], now: datetime) -> set[str]:
        holders = {s.user_id for s in sessions}
        for uid, (sid, deadline) in list(self.replaced.items()):
            row = self.svc.repo.get(SessionRow, sid)
            user = self.svc.repo.get(UserRow, uid)
            if (row is None or not row.screen or row.transport != "cookie" or row.user_id != uid
                    or row.revoked_at is None or user is None or user.disabled
                    or user.credential_revision != row.credential_revision or not user.password_hash
                    or now >= min(deadline, utc(row.expires_at), utc(row.last_seen_at)
                                  + timedelta(hours=min(72, self.svc.cfg.session_idle_hours)))):
                self.replaced.pop(uid, None)
            else:
                holders.add(uid)
        return holders

    def invalidate_handoff(self, user_id: str) -> None:
        with self.transition:
            if self.grant is not None and self.grant.user_id == user_id:
                self.grant = None
            if self.factor is not None and self.factor.user_id == user_id:
                self.factor = None
            if self.opening is not None and self.opening.user_id == user_id:
                self.opening = None

    @staticmethod
    def _nonce(value) -> str | None:
        return value if isinstance(value, str) and re.fullmatch(r"[0-9a-f]{32}", value) else None

    def handoff_refused(self, reason: str = "not_opened") -> ApiError:
        self.svc.emit("auth", "screen.handoff_refused", {"reason": reason}, severity="warning")
        return ApiError(401, "unauthenticated", "sign in to OneMind", reason="screen_handoff_refused")

    def _pending_grant(self, code: str) -> ScreenGrant:
        grant = self.grant
        if grant is None or not secrets.compare_digest(grant.digest, sha256_hex(code)):
            raise self.handoff_refused()
        if grant.consumed:
            raise self.handoff_refused("already_used")
        if grant.expired(self.svc.now()):
            raise self.handoff_refused("expired")
        return grant

    def handoff_opened(self, request: Request, code: str) -> None:
        if not from_box_screen_program(request):
            raise self.handoff_refused()
        with self.transition:
            if self.switch_pending:
                raise self.handoff_refused()
            self._pending_grant(code).opened = True

    def handoff_cleanup(self, request: Request, code: str) -> None:
        if not from_box_screen_program(request):
            raise self.handoff_refused()
        with self.transition:
            grant = self._pending_grant(code)
            if self.switch_pending is None:
                return
            previous = self.switch_pending
            self.switch_pending = None
            if not self._remember(grant.user_id, self.svc.now()):
                self.switch_pending = previous
                raise self.handoff_refused()

    def redeem_handoff(self, request: Request, code: str) -> dict:
        if request.url.hostname not in LOOPBACK_NAMES or not from_box_screen(request):
            raise self.handoff_refused("not_box_window")
        with self.transition:
            grant = self._pending_grant(code)
            if not grant.opened:
                raise self.handoff_refused("not_opened")
            grant.consumed = True
            user = self.svc.repo.get(UserRow, grant.user_id)
            if (user is None or user.disabled or user.credential_revision != grant.revision
                    or bool(user.setup_pending) != grant.setup_only):
                raise self.handoff_refused()
            if user.totp_secret:
                challenge = secrets.token_urlsafe(32)
                self.factor = ScreenFactor(sha256_hex(challenge), user.id, user.credential_revision,
                                           self.svc.now() + FACTOR_LIFETIME,
                                           _boot_time() + FACTOR_LIFETIME.total_seconds(),
                                           setup_only=grant.setup_only, profile=grant.profile)
                self.svc.emit("auth", "screen.handoff_factor_required", {"user_id": user.id})
                return {"factor_challenge": challenge}
            return self._start_seat_session(request, user, "password", grant.profile)

    def _factor_refused(self, reason: str, user_id: str | None = None, *, counted: bool = False) -> ApiError:
        self.svc.emit("auth", "screen.factor_refused", {"reason": reason, "user_id": user_id}, severity="warning")
        # Authenticator failures count against the account inside the validator. The whole seat remains open to others.
        failure = ApiError if counted else ValidSignInRefused
        return failure(401, "unauthenticated", "sign in to OneMind", reason="screen_factor_refused")

    def complete_factor(self, request: Request, code: str) -> dict:
        from .service import named_cookie   # service.py imports this module
        origin = f"{request.url.scheme}://{request.url.netloc}"
        if request.url.hostname not in LOOPBACK_NAMES or not from_box_screen(request):
            raise self._factor_refused("not_screen_origin", counted=True)
        if request.headers.get("origin") != origin:
            raise self._factor_refused("not_screen_origin")
        with self.transition:
            saved = named_cookie(request, FACTOR_COOKIE)
            pending = self.factor
            if pending is None or not secrets.compare_digest(pending.digest, sha256_hex(saved)):
                raise self._factor_refused("void")
            if pending.expired(self.svc.now()):
                self.factor = None
                raise self._factor_refused("expired", pending.user_id)
            user = self.svc.repo.get(UserRow, pending.user_id)
            if (user is None or user.disabled or not user.totp_secret
                    or user.credential_revision != pending.revision or bool(user.setup_pending) != pending.setup_only):
                self.factor = None
                raise self._factor_refused("credentials_changed", pending.user_id)
            account = f"account:{user.username}"
            try:
                self.svc.limiter.check(account, self.svc.now())
            except ApiError:
                raise self._factor_refused("account_paused", user.id) from None
            try:
                self.svc._consume_totp(request, user, code or "invalid", account_only=True)
            except ApiError as exc:
                pending.failed += 1
                if pending.failed >= 5:
                    self.factor = None
                raise self._factor_refused(exc.reason or "invalid_code", user.id) from None
            self.factor = None
            try:
                return self._start_seat_session(request, user, "password+totp", pending.profile)
            except ApiError as exc:
                raise self._factor_refused(exc.reason or "sign_in_refused", user.id) from None

    def _start_seat_session(self, request: Request, user: UserRow, method: str, profile: str | None) -> dict:
        if user.setup_pending:
            # Native authentication can reopen setup. Kit confirmation must happen
            # before any handoff can establish a native seat or issue launch rights.
            # This screen has a native lock, so it is no kiosk: finishing setup gives it no app windows.
            result = self.svc.start_session(request, user, method, None, bearer=False, passkey=False)
            self.setup_browser = None
            if self.opening is not None:
                self.opening.session_id = result["session"]["id"]
            return result
        result = self.svc.start_session(request, user, method, None, bearer=False, passkey=False,
                                        replaces_screen_session=self.seat_session)
        self.seat_session = result["session"]["id"]
        if self.opening is not None:
            self.opening.session_id = self.seat_session
        self.seat_profile = profile
        self.desktop_end_nonce = secrets.token_hex(16)
        self.launch_generation = secrets.token_hex(16)
        self.idle_choice = 0
        self.arrival_deadline = _boot_time() + HANDOFF_LIFETIME.total_seconds()
        self.aged_native_open = False
        self.idle_ack = None
        self.replaced.pop(user.id, None)
        if not self._remember(user.id, self.svc.now()):
            self.launch_generation = None
        self.svc.emit("auth", "screen.handoff_redeemed", {"user_id": user.id, "session_id": self.seat_session},
                      self.svc.principal_for(user))
        return result

    def _seat_identity(self) -> tuple[SessionRow | None, UserRow | None]:
        """The native seat survives browser age, but never revocation or a credential change."""
        row = self.svc.repo.get(SessionRow, self.seat_session) if self.seat_session else None
        if row is None or not row.screen or row.transport != "cookie" or row.revoked_at is not None:
            return None, None
        user = self.svc.user(row.user_id)
        if user is None or user.disabled or user.credential_revision != row.credential_revision:
            return None, None
        return row, user

    def refuse_aged_seat_cookie(self, request: Request, row: SessionRow | None) -> None:
        """Keep the local browser's work mounted while an aged cookie has no access."""
        if row is None or row.id != self.seat_session or not from_box_screen(request):
            return
        with self.transition:
            current, _ = self._seat_identity()
            if current is not None and current.id == row.id and not self.svc._session_live(current, self.svc.now()):
                self._page_waits(request, row)
                raise ValidSignInRefused(401, "unauthenticated", "the box's screen is locked: unlock it at the box",
                                         reason="screen_locked")

    # ---- the lock opens when the page behind it is ready -------------------------------------------------------
    def _page_waits(self, request: Request, row: SessionRow) -> None:
        """A page of the desktop's own window heard that the screen is locked. It hides its content until it hears of the
        unlock, so the lock has to wait for it. An installed app's window has another host and is none."""
        if row.id == self.seat_session and request.url.hostname in LOOPBACK_NAMES and from_box_screen(request):
            self.page_waiting_at = _boot_time()

    def _current_opening(self) -> ScreenOpening | None:
        """Under transition: the accepted password that still counts. A lock, a sign-out, a page lock or a changed
        password after it ends it, and then the sign-in screen stays."""
        opening = self.opening
        if opening is not None and opening.session_id is not None:
            row = self.svc.repo.get(SessionRow, opening.session_id)
            if (row is None or row.revoked_at is not None or row.locked_at is not None or row.page_locked_at is not None):
                self.opening = opening = None
        return opening

    def page_shown(self, request: Request, session: SessionRow | None) -> None:
        """The page behind the lock shows the person's desktop, or the question for the code from their phone. It gives no
        access: the password was accepted before, and only the box's sign-in screen reads the answer."""
        from .service import named_cookie   # service.py imports this module
        with self.transition:
            opening = self._current_opening()
            if opening is not None and opening.session_id is None:
                ours = (self.factor is not None and self.factor.user_id == opening.user_id
                        and secrets.compare_digest(self.factor.digest, sha256_hex(named_cookie(request, FACTOR_COOKIE))))
            else:
                ours = opening is not None and session is not None and session.id == opening.session_id
            if not ours:
                raise ApiError(404, "not_found", "no such resource")
            opening.shown = True

    def desktop_fallback_pending(self) -> bool:
        """Under transition: the current native unlock did not carry over before its deadline."""
        now = self.svc.now()
        grant = self.grant
        if self.switch_pending is not None or grant is None or grant.consumed or not grant.expired(now):
            return False
        if self.seat_session is None:
            return True
        if grant.held_session != self.seat_session:
            return False
        row, _ = self._seat_identity()
        return row is not None and row.locked_at is not None

    def desktop_launch_generation(self, expected_session: str | None = None) -> str | None:
        """Read the live generation with transition held, optionally for an exact cookie."""
        if (self.switch_pending is not None or self.seat_session is None or self.launch_generation is None
                or (expected_session is not None and self.seat_session != expected_session)):
            return None
        row = self.svc.repo.get(SessionRow, self.seat_session)
        if (row is None or not row.screen or row.locked_at is not None or row.page_locked_at is not None
                or self.svc._browser_user(row, self.svc.now()) is None):
            return None
        return self.launch_generation

    def request_desktop_restart(self, request: Request, nonce: str) -> bool:
        """Signal the existing Debian screen restart once per boot for the pending native close."""
        if not from_box_screen_program(request):
            raise ApiError(404, "not_found", "no such resource")
        with self.transition:
            row, _ = self._seat_identity()
            pending = self.switch_pending or (self.desktop_end_nonce if self.seat_session and row is None else None)
            if nonce != pending:
                raise ApiError(404, "not_found", "no such resource")
            try:
                boot = UUID(BOOT_ID_PATH.read_text(encoding="ascii").strip())
                if boot.int == 0:
                    raise ValueError("empty boot identity")
            except (OSError, ValueError):
                raise ApiError(409, "conflict", "desktop recovery is unavailable") from None
            if self.restart_requested == nonce and self.restart_boot == boot.hex:
                return False
            opened = self._last_opened()
            if opened is None:
                raise ApiError(409, "conflict", "desktop recovery is unavailable")
            if self.restart_requested == nonce and self.restart_boot is None:
                # Older records don't say when the attempt ran. Count it against the
                # first boot that sees it; a later verified boot may retry the close.
                self.restart_boot = boot.hex
                if not self._remember(opened[1], opened[0]):
                    self.restart_boot = None
                    raise ApiError(409, "conflict", "desktop recovery is unavailable")
                return False
            from ..routers.kiosk import DEFAULT_FLAG, FLAG_ENV

            target = Path(os.environ.get(FLAG_ENV, DEFAULT_FLAG)).with_name("restart")
            staging = target.parent / ".restart-stage"
            previous = self.restart_requested, self.restart_boot
            self.restart_requested, self.restart_boot = nonce, boot.hex
            staged: Path | None = None
            try:
                info = staging.lstat()
                if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
                    raise OSError("unsafe desktop restart staging")
                with tempfile.NamedTemporaryFile(mode="w", dir=staging, prefix=".restart-",
                                                 delete=False) as stream:
                    staged = Path(stream.name)
                    stream.write(nonce + "\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                if not self._remember(opened[1], opened[0]):
                    raise OSError("desktop recovery could not be recorded")
                os.replace(staged, target)
            except OSError:
                if staged is not None:
                    try:
                        staged.unlink(missing_ok=True)
                    except OSError:
                        pass
                self.restart_requested, self.restart_boot = previous
                self._remember(opened[1], opened[0])
                raise ApiError(409, "conflict", "desktop recovery is unavailable") from None
            self.grant = None
            self.factor = None
            self.arrival_deadline = None
            self.svc.emit("auth", "screen.restart_requested", {"state": "switching" if self.switch_pending else "ended"},
                          severity="warning")
            return True

    def handoff_state(self, request: Request) -> dict:
        if not from_box_screen_program(request):
            raise ApiError(404, "not_found", "no such resource")
        with self.transition:
            state = self._handoff_state()
            # Only the sign-in screen and a late lock ask for it.
            opening = self._current_opening() if "opening" in request.query_params else None
            if opening is not None:
                state["opening"] = {"number": opening.number, "shown": opening.shown,
                                    "seconds": max(0.0, _boot_time() - opening.since)}
            return state

    def _handoff_state(self) -> dict:
        with self.transition:
            now = self.svc.now()
            row, user = self._seat_identity()
            pending = self.grant is not None and not self.grant.consumed and not self.grant.expired(now)
            fallback = {"fallback": True} if self.desktop_fallback_pending() else {}
            if self.switch_pending:
                return {"pending": pending, "state": "switching", "switch": self.switch_pending}
            if user is None:
                if self.seat_session:
                    return {"pending": pending, "state": "ended", "end": self.desktop_end_nonce}
                # A desktop which was opened for setup has to return to the native lock once
                # the first owner saves the recovery kit. The watcher reads committed state,
                # including when setup finished on the LAN or the gateway restarted.
                enrolled = self.svc.repo.one(select(UserRow.id).where(
                    UserRow.role == "owner", UserRow.disabled.is_(False), UserRow.setup_pending.is_(False),
                    UserRow.password_hash.is_not(None),
                ).limit(1)) is not None
                return {"pending": pending, "state": "waiting", **fallback,
                        **({"enrolled": True} if enrolled else {})}
            aged = not self.svc._session_live(row, now)
            locked = aged or row.locked_at is not None or row.page_locked_at is not None
            result = {"pending": pending, "profile": self.seat_profile, "person_id": user.id, "person": self._name(user),
                      "state": "locked" if locked else "live", "owner": user.role == "owner",
                      "idle_seconds": self.effective_idle() if self.seat_profile else 0, **(fallback if row.locked_at else {})}
            if aged and not self.aged_native_open and not pending and not (self.factor and not self.factor.expired(now)):
                result["age_locked"] = True
            if not locked and self.launch_generation is not None:
                result["launch_generation"] = self.launch_generation
            return result

    def effective_idle(self) -> int:
        native = self.lock_after()
        if native is None:
            return 0
        seconds = int(native.total_seconds())
        return min(seconds, self.idle_choice * 60) if self.idle_choice else seconds

    def idle_lease_ms(self) -> int:
        if self.idle_ack is None or not self.effective_idle():
            return 0
        profile, seconds, expiry, _ = self.idle_ack
        if profile != self.seat_profile or seconds != self.effective_idle():
            return 0
        return max(0, int((expiry - _boot_time()) * 1000))

    def desktop_idle_preference(self, request: Request, row: SessionRow | None, minutes: int, arrival: bool
                                ) -> tuple[int, bool, bool, int]:
        with self.transition:
            if (not from_box_screen(request) or request.url.hostname not in LOOPBACK_NAMES
                    or row is None or row.id != self.seat_session or not self.seat_profile
                    or self.switch_pending is not None):
                raise ApiError(404, "not_found", "no such resource")
            current = self.svc.repo.get(SessionRow, row.id)
            if self.svc._browser_user(current, self.svc.now()) is None or current.page_locked_at:
                raise ApiError(404, "not_found", "no such resource")
            fresh = False
            if current.locked_at is None:
                if arrival:
                    fresh = self.arrival_deadline is not None and _boot_time() < self.arrival_deadline
                else:
                    self.idle_choice = minutes
            lease = self.idle_lease_ms()
            covered = bool(lease and self.idle_ack and self.idle_ack[3])
            active_seconds = self.effective_idle() if (
                lease and not covered and self.launch_generation is not None and current.locked_at is None
            ) else 0
            return lease, covered, fresh, active_seconds

    def desktop_idle_active(self, request: Request, profile: str, seconds: int, covered: bool) -> None:
        if not from_box_screen_program(request):
            raise ApiError(404, "not_found", "no such resource")
        with self.transition:
            now = self.svc.now()
            row = self.svc.repo.get(SessionRow, self.seat_session) if self.seat_session else None
            if (self.seat_profile == profile and self.switch_pending is None and seconds == self.effective_idle()
                    and self.svc._browser_user(row, now) is not None):
                self.idle_ack = (profile, seconds, _boot_time() + 7, covered and row.locked_at is not None) if seconds else None

    # ---- settings -------------------------------------------------------------------------------------
    def _display(self):
        from ..display import DisplaySettings, load

        return self.svc.gw.settings.section(DisplaySettings).dir, load

    def desktop_programs_offered(self) -> bool:
        """The image's desktop publishes these before starting its dashboard. Cage does not."""
        from ..display import DisplaySettings
        from ..screenprograms import Programs

        display = self.svc.gw.settings.section(DisplaySettings)
        return bool(Programs(display.dir, display.session_dir, self.svc.now).offered())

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
            if (after is None or now - utc(s.last_seen_at) < after
                    or (s.id == self.seat_session and self.idle_lease_ms())):
                return
            # Nobody used it for the lock-after time: lock it now (the fallback for a screen with no idle timer).
            self.svc.repo.update(SessionRow, [SessionRow.id == s.id, SessionRow.locked_at.is_(None)], self._locked_values(now))
            self.svc.emit("auth", "screen.locked", {"session_ids": [s.id], "by": "idle", "user_id": user.id},
                          self.svc.principal_for(user))
        self._page_waits(request, s)
        # The page behind the lock goes on asking. Counted as failed sign-ins, its questions would shut out this address,
        # and the lock with it (WO-130). A wrong password at the lock (unlock, below) does count.
        raise ValidSignInRefused(401, "unauthenticated", "the box's screen is locked: unlock it at the box with your "
                                 "password, or sign in again", reason="screen_locked")

    @staticmethod
    def refuse_if_page_locked(request: Request, s: SessionRow) -> None:
        if s.page_locked_at is not None and (request.method, request.url.path) not in OPEN_WHEN_LOCKED:
            raise ValidSignInRefused(401, "unauthenticated", "this page is locked: sign in again to go on", reason="session_locked")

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

    # The app windows on the box's screen (screenapps.py) belong to one session: the one that has the screen. Only it has
    # a screen_app_epoch, which every window's cookie names. A lock gives it a new one, and so does every change of who
    # has the screen, which also takes it from the others; the windows opened before then get nothing more.
    def takes_app_windows(self, ended: str | None) -> bool:
        """Under transition: whether a new sign-in on this screen gets them. While a desktop has the screen only its
        own successor does (`ended` is the session the new one replaces), not a sign-in in another window there."""
        seat, _ = self._seat_identity()
        return seat is None or seat.id == ended

    def _give_app_windows(self, session_id: str) -> None:
        with self.svc.repo.db.session.begin() as db:
            db.execute(update(SessionRow).where(SessionRow.screen.is_(True), SessionRow.revoked_at.is_(None))
                       .values(screen_app_epoch=case((SessionRow.id == session_id, secrets.token_hex(16)), else_=None)))

    def give_setup_app_windows(self, db, session_id: str) -> None:
        """Under transition, in the transaction that finishes setup on a screen without desktop programs: the browser
        there goes on without a new sign-in, so it gets the app windows now. Only the session that signed in from the
        screen's own account does; a gateway restart forgets it, and then a new sign-in gives them."""
        if session_id == self.setup_browser and self.takes_app_windows(None):
            db.execute(update(SessionRow).where(SessionRow.screen.is_(True), SessionRow.revoked_at.is_(None))
                       .values(screen_app_epoch=case((SessionRow.id == session_id, secrets.token_hex(16)), else_=None)))

    def _live_screen_sessions(self, now: datetime) -> list[SessionRow]:
        rows = self.svc.repo.all(select(SessionRow).where(SessionRow.screen.is_(True), SessionRow.revoked_at.is_(None)))
        return [s for s in rows if self.svc._session_live(s, now)]

    def lock(self, p: Principal | None, by: str) -> dict:
        """Lock every live screen session and ask the screen to show its lock. `by`: screen (the idle timer, from
        loopback) or owner (from anywhere)."""
        with self.transition:
            self.grant = None
            self.factor = None
            self.arrival_deadline = None
            self.aged_native_open = False
            return self._lock(p, by)

    def _lock(self, p: Principal | None, by: str) -> dict:
        self.opening = None    # a password from before this lock does not open it
        now = self.svc.now()
        lock_screen = self.can_unlock()
        ids = [s.id for s in self._live_screen_sessions(now) if s.locked_at is None]
        if ids:
            self.svc.repo.update(SessionRow, [SessionRow.id.in_(ids), SessionRow.locked_at.is_(None)], self._locked_values(now))
        if lock_screen and by != "screen":
            self._request_screen_lock(now)
        self.svc.emit("auth", "screen.locked", {"session_ids": ids, "by": by, "screen_lock": lock_screen}, p)
        return {"locked_sessions": len(ids), "lock_screen": lock_screen, "locked_at": iso(now)}

    def session_revoked(self, session_id: str) -> None:
        """Under transition, once the revocation is stored: wake the screen when it was the seat's own session."""
        if self.opening is not None and session_id == self.opening.session_id:
            self.opening = None
        if session_id == self.seat_session:
            self._tell_screen(SEAT_ENDED, self.svc.now())

    def request_setup_cover(self) -> None:
        """Under transition, before setup finishes on a desktop: ask the screen for its lock, or refuse. A lock that is
        already up stays as it is (onemind_display.py serve). A live seat was opened at that lock and keeps its desktop."""
        if self._seat_identity()[0] is None and not self._request_screen_lock(self.svc.now(), "setup"):
            raise ApiError(503, "unavailable", "the box's screen could not be asked to lock; try again",
                           reason="screen_lock_unavailable")

    def _request_screen_lock(self, now: datetime, kind: str = "owner") -> bool:
        """Replace the exact answer id and carry the outstanding deadline in the same atomic write."""
        try:
            previous = self._read_lock_request()
        except (OSError, ValueError):
            previous = ""  # unreadable evidence must not restart the clock
        pending = DURABLE_REQUEST.fullmatch(previous or "")
        legacy = legacy_lock_record(LEGACY_REQUEST, previous or "")
        boot = _lock_boot_id()
        answered = bool(pending and pending[1] == boot
                        and self._has_lock_answer(boot, int(pending[4] or 0), pending[3], pending[7]))
        old_kind = pending[6] if pending else legacy[1] if legacy else None
        if old_kind == "setup" and not answered and self._seat_identity()[0] is None:
            kind = "setup"
        number = first = secrets.token_hex(16)
        revision = 1
        replaced = ""
        deadline = int((_boot_time() + LOCK_SECONDS[kind]) * 1e9)
        if pending and not answered:
            first = pending[3]
            revision = int(pending[4] or 0) + 1
            deadline = min(deadline, int(pending[2])) if pending[1] == boot else 0
            if pending[1] == boot and boot != "-":
                previous_ids = (pending[5] or "").split(",") if pending[5] else []
                replaced = " via " + ",".join([pending[7], *previous_ids][:RETAINED_ANSWERS])
        elif previous is not None and not (legacy or answered):
            deadline = 0
        return self._tell_screen(LOCK_REQUEST, now, f"{kind} {number}\n",
                                 header=f"pending {boot} {deadline} {first} {revision}{replaced}")

    def _read_lock_request(self) -> str | None:
        try:
            with (Path(self._display()[0]) / LOCK_REQUEST).open(encoding="ascii", newline="") as stream:
                return stream.read(512)
        except FileNotFoundError:
            return None

    def _read_lock_answers(self, name=LOCK_ANSWER):
        try:
            with (Path(self._display()[0]) / name).open(encoding="ascii", newline="") as stream:
                text = stream.read(4096)
        except FileNotFoundError:
            return (), None
        records = tuple(DURABLE_ANSWER.finditer(text))
        if records and len(records) <= RETAINED_ANSWERS and "".join(record[0] for record in records) == text:
            return records, None
        if legacy := legacy_lock_record(LEGACY_ANSWER, text):
            return (), legacy
        raise ValueError("malformed lock answer journal")

    def _has_lock_answer(self, boot: str, revision: int, first: str, latest: str) -> bool:
        if boot == "-":
            return False
        for name in (LOCK_ANSWER, LOCK_ANSWER_RECOVERY):
            try:
                records, legacy = self._read_lock_answers(name)
            except (OSError, ValueError):
                continue
            if any((answer[1], int(answer[2]), answer[4], answer[5]) == (boot, revision, first, latest)
                   for answer in records):
                return True
            if name == LOCK_ANSWER and revision == 0 and legacy and (legacy[1], legacy[2]) == (first, latest):
                return True
        return False

    def _record_lock_answer(self, boot, revision, first, latest, replaced, current_boot, *, name=LOCK_ANSWER):
        try:
            records, _ = self._read_lock_answers(name)
        except (OSError, ValueError):
            return False  # keep both the existing proof and the pending request for an exact retry
        if boot == "-":
            return self._tell_screen(name, self.svc.now(), f"{first} {latest}\n")
        retained = [record[0] for record in records
                    if record[1] == current_boot and (record[4], record[5]) != (first, latest)]
        ancestry = f" via {replaced}" if replaced else ""
        more = f"{first} {latest}\n" + "".join(retained[:RETAINED_ANSWERS - 1])
        return self._tell_screen(name, self.svc.now(), more, header=f"answered {boot} {revision}{ancestry}")

    def _lock_request_answered(self, number: str | None) -> None:
        """Under transition, after an accepted password from the screen's own account. Its lock sends the id of the request
        that it answers. Only that request goes, if it is still the one: every request is written under transition, so
        this is the last look before it. A newer one, and every one after a password without its id, stays and gets its
        lock (RequestCover). The id grants no access by itself. A damaged request has no id that a password could answer,
        and it would end every session: the accepted password takes it away."""
        try:
            text = self._read_lock_request()
        except OSError:
            return
        except ValueError:
            text = ""  # not even text
        if text is None:
            return
        pending = DURABLE_REQUEST.fullmatch(text)
        legacy = legacy_lock_record(LEGACY_REQUEST, text)
        latest = pending[7] if pending else legacy[2] if legacy else None
        if (pending or legacy) and latest != number:
            return
        if latest:
            current_boot = _lock_boot_id()
            # The boot in which the password was accepted. For a request from before a restart, that is a later one.
            boot = current_boot if not pending or current_boot != "-" else pending[1]
            revision = pending[4] or "0" if pending else "0"
            first = pending[3] if pending else latest
            replaced = pending[5] if pending and pending[1] == current_boot else None
            if not self._record_lock_answer(boot, revision, first, latest, replaced, current_boot):
                # Keep the primary history and request intact. The watcher can use
                # this exact same-boot receipt without a second password.
                if not pending or (boot != "-" and self._record_lock_answer(
                        boot, revision, first, latest, replaced, current_boot, name=LOCK_ANSWER_RECOVERY)):
                    return
                # No receipt can be saved. The accepted password still takes this request away, so that it does not
                # end every later session too. A watcher that already has it keeps its cutoff.
        try:
            (Path(self._display()[0]) / LOCK_REQUEST).unlink(missing_ok=True)
        except OSError:
            pass  # the authenticated receipt still answers this request

    def _tell_screen(self, name: str, now: datetime, more: str = "", *, header: str | None = None) -> bool:
        folder, _ = self._display()
        try:
            folder.mkdir(parents=True, exist_ok=True)
            tmp = Path(folder) / f".{name}.tmp"
            with tmp.open("w") as stream:
                stream.write((iso(now) if header is None else header) + "\n" + more)
                stream.flush()
                if more:
                    tmp.chmod(0o644)    # the screen's account reads it, whatever the gateway's umask
                os.fsync(stream.fileno())    # before it gets its name: a power loss leaves the old file or the whole new one
            os.replace(tmp, Path(folder) / name)
            fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError:
            return False  # no screen session on this box: the gateway's own lock, or the revocation, still holds
        return True

    # ---- who may open the screen ------------------------------------------------------------------------
    @staticmethod
    def _may_open(u: UserRow, holders: set[str]) -> bool:
        """An owner, or a person with a live screen session (`holders`); active and with a password."""
        return not u.disabled and u.password_hash is not None and (u.role == "owner" or u.id in holders)

    @staticmethod
    def _name(u: UserRow) -> str:
        return u.profile_name or u.display_name or u.username or ""

    def people(self) -> list[dict]:
        """The sign-in screen's tiles: who could open the screen now, the person who used it last first, the others by
        name. An id and a name each, nothing else."""
        with self.transition:
            now = self.svc.now()
            sessions = self._live_screen_sessions(now)
            holders = self._holders(sessions, now)
        users = [u for u in self.svc.repo.all(select(UserRow)) if self._may_open(u, holders)]
        # When each of them last opened this screen or signed in on it. Not last_seen_at: an open dashboard keeps
        # asking the gateway, also when somebody else opened the screen.
        used = [(utc(s.created_at), s.user_id) for s in sessions]
        opened = self._last_opened()
        if opened:
            used.append(opened)
        last = max((u for u in used if u[1] in {x.id for x in users}), default=(None, None))[1]
        users.sort(key=lambda u: (u.id != last, self._name(u).casefold(), u.id))
        return [{"id": u.id, "name": self._name(u)} for u in users]

    def _last_opened(self) -> tuple[datetime, str] | None:
        try:
            doc = self._seat_document()
            return utc(datetime.fromisoformat(doc["at"])), str(doc["id"])
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _remember(self, user_id: str, now: datetime) -> bool:
        try:
            folder = self._private_folder(create=True)
            row = self.svc.repo.get(SessionRow, self.seat_session) if self.seat_session else None
            with tempfile.NamedTemporaryFile(mode="w", dir=folder, prefix=".seat-", delete=False) as stream:
                replaced = {uid: [sid, iso(deadline)] for uid, (sid, deadline) in self.replaced.items()}
                json.dump({"id": user_id, "at": iso(now), "session_id": self.seat_session, "replaced": replaced,
                           "seat_person": row.user_id if row else None,
                           "profile": self.seat_profile, "switch_pending": self.switch_pending,
                           "desktop_end_nonce": self.desktop_end_nonce, "launch_generation": self.launch_generation,
                           "restart_requested": self.restart_requested, "restart_boot": self.restart_boot}, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(stream.name, folder / LAST_PERSON)
            fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError:
            return False
        return True

    def unlock(self, request: Request, password: str, person_id: str | None = None, username: str | None = None,
               *, handoff: bool = False, resume_profile: str | None = None, next_profile: str | None = None,
               replace_person_id: str | None = None, completed_end: str | None = None,
               lock_request: str | None = None) -> dict:
        if handoff and (not from_box_screen_program(request) or (person_id is None and username is None)):
            raise self.handoff_refused()
        with self.transition:
            opened = self._unlock(request, password, person_id, username, handoff, resume_profile, next_profile,
                                  replace_person_id, completed_end)
            if from_box_screen_program(request):
                self._lock_request_answered(lock_request)
            return opened

    def _unlock(self, request: Request, password: str, person_id: str | None, username: str | None, handoff: bool,
                resume_profile: str | None, next_profile: str | None, replace_person_id: str | None,
                completed_end: str | None) -> dict:
        """Loopback only. The password of an owner, or of a person whose screen session is locked, unlocks: an owner
        every screen session, anyone else their own. With person_id or username (the sign-in screen, WO-72) only that
        person's password is checked. Exit 0 of onemind-screen-unlock (PAM) means this answered 200."""
        svc, now = self.svc, self.svc.now()
        if not svc._from_this_box(request):
            svc.deny(None, "unlock the box's screen away from the box", reason="screen_not_at_box")  # audits the refusal
            raise ApiError(403, "permission_denied", "the box's screen is unlocked at the box only", reason="screen_not_at_box")
        svc.limiter.check(LIMIT_KEY, now)
        sessions = self._live_screen_sessions(now)
        holders = self._holders(sessions, now)
        named = person_id is not None or username is not None
        asked = None
        if named:
            # Compared here and not in SQL: the text comes from someone who is not signed in, and PostgreSQL answers a
            # NUL character in it with an error (a 500), not with "nobody".
            name = (username or "").strip().lower()
            asked = next((u for u in svc.repo.all(select(UserRow))
                          if (u.id == person_id if person_id is not None else u.username == name)), None)
            # Always one password check, also for a name nobody has, so the time taken does not tell the two apart.
            right = verify_password(password or "", asked.password_hash if asked is not None else None)
            who = asked if right and asked is not None and not asked.disabled else None
        else:
            who = next((u for u in svc.repo.all(select(UserRow)) if self._may_open(u, holders)
                        and verify_password(password or "", u.password_hash)), None)
        if who is None:
            svc.limiter.fail(LIMIT_KEY, now)
            tried = {"reason": "bad_credentials"}
            if named:
                # A typed name that is nobody's is not written down: people type their password into the wrong field.
                tried["user_id"] = asked.id if asked is not None else None
            svc.emit("auth", "screen.unlock_failed", tried, severity="warning")
            raise ApiError(401, "unauthenticated", "wrong name or password" if named else "wrong password",
                           reason="bad_credentials")
        if not self._may_open(who, holders):
            svc.emit("auth", "screen.unlock_failed", {"reason": "owner_only", "user_id": who.id}, severity="warning")
            raise ApiError(403, "permission_denied", OWNER_ONLY, reason="owner_only")
        current, _ = self._seat_identity()
        aged = current is not None and not svc._session_live(current, now)
        ended = self.desktop_end_nonce if self.seat_session and current is None else None
        if ended and (completed_end != ended or not from_box_screen_program(request)):
            raise ApiError(409, "conflict", "the previous desktop is still closing", reason="desktop_ending")
        switching = current is not None and current.user_id != who.id
        if switching and (not handoff or replace_person_id != current.user_id):
            raise ApiError(409, "conflict", "switching people closes the previous desktop and loses unsaved changes",
                           reason="screen_switch_confirmation")
        if self.switch_pending is not None and not handoff:
            raise self.handoff_refused()
        if ended and not handoff:
            previous = self.seat_session, self.seat_profile, self.desktop_end_nonce, self.launch_generation
            self.seat_session = self.seat_profile = self.desktop_end_nonce = self.launch_generation = None
            if not self._remember(who.id, now):
                self.seat_session, self.seat_profile, self.desktop_end_nonce, self.launch_generation = previous
                raise ApiError(409, "conflict", "the previous desktop is still closing", reason="desktop_ending")
        if switching:
            self.switch_pending = self.switch_pending or secrets.token_hex(16)
            if not self._remember(current.user_id, now):
                raise self.handoff_refused()
        self.grant = None
        self.factor = None
        self.opening = None
        self.arrival_deadline = None
        self.aged_native_open = bool(aged and not handoff and from_box_screen_program(request))
        # Keep the dashboard belonging to a different person locked even between the local unlock and redemption.
        if handoff:
            resumable = (self.switch_pending is None and current is not None and self.seat_profile is not None
                         and self.seat_profile == self._nonce(resume_profile) and current.user_id == who.id
                         and current.page_locked_at is None and current.credential_revision == who.credential_revision
                         and (not aged or (utc(current.expires_at) > now and not who.totp_secret)))
            ids = [current.id] if resumable and (aged or current.locked_at is not None) else []
            resumed = [current] if resumable else []
        else:
            ids = [s.id for s in sessions if s.locked_at is not None
                   and (who.role == "owner" or s.user_id == who.id)
                   and (s.id != self.seat_session or s.user_id == who.id)]
            resumed = [s for s in sessions if s.id in ids and s.user_id == who.id and s.page_locked_at is None
                       and (current is None or s.id == current.id)]
        if resumed:
            # Before the lock opens, so no window from before it is let in for a moment.
            self._give_app_windows(max(resumed, key=lambda s: (s.screen_app_epoch is not None, utc(s.last_seen_at))).id)
        if ids:
            # last_seen_at moves too, so the idle fallback does not lock the session again on its next request.
            svc.repo.update(SessionRow, [SessionRow.id.in_(ids)], {"locked_at": None, "last_seen_at": now})
        svc.emit("auth", "screen.unlocked", {"session_ids": ids, "user_id": who.id}, svc.principal_for(who))
        result = {"unlocked_sessions": len(ids), "person": self._name(who)}
        if handoff:
            self.opening = ScreenOpening(secrets.token_hex(16), who.id, _boot_time())
            result["opening"] = self.opening.number
            if resumable:
                self.opening.session_id = current.id
                # A page that never heard of the lock still shows its content, and a closed one never answers.
                waits = self.page_waiting_at is not None and _boot_time() - self.page_waiting_at < PAGE_WAITS
                self.opening.shown = not waits
                self._remember(who.id, now)
                return {**result, "resumed": True}
            if current is not None and current.user_id != who.id:
                if self.svc.repo.update(SessionRow, [SessionRow.id == current.id, SessionRow.revoked_at.is_(None)],
                                        {"revoked_at": now}):
                    self.replaced[current.user_id] = current.id, min(
                        utc(current.expires_at),
                        utc(current.last_seen_at) + timedelta(hours=min(72, svc.cfg.session_idle_hours)),
                    )
                self.svc.emit("auth", "session.revoked", {"session_id": current.id, "reason": "screen_person_changed"})
                self.seat_session = None
                self.launch_generation = None
                self.seat_profile = None
            held = current.id if current is not None and current.user_id == who.id else None
            if held:
                # A password without the old window's exact profile cannot reopen that browser or authorize starts.
                svc.repo.update(SessionRow, [SessionRow.id == held, SessionRow.locked_at.is_(None)], self._locked_values(now))
                self.idle_ack = None
            code = secrets.token_urlsafe(32)
            self.grant = ScreenGrant(sha256_hex(code), who.id, who.credential_revision,
                                     self.svc.now() + HANDOFF_LIFETIME, _boot_time() + HANDOFF_LIFETIME.total_seconds(),
                                     setup_only=bool(who.setup_pending), profile=self._nonce(next_profile), held_session=held)
            result["handoff"] = code
            if ended:
                result["prior_end"] = ended
            if self.switch_pending:
                result["switch"] = self.switch_pending
            self.svc.emit("auth", "screen.handoff_issued", {"user_id": who.id}, self.svc.principal_for(who))
        self._remember(who.id, now)
        return result

    def person_id(self) -> str | None:
        """Who the box's screen belongs to now (worklist 60, "tie the screen session to a person"): the person of the
        most recently used live screen session, else the first active owner. Downloads on the screen go to them."""
        now = self.svc.now()
        sessions = sorted(self._live_screen_sessions(now), key=lambda s: utc(s.last_seen_at), reverse=True)
        if sessions:
            return sessions[0].user_id
        owners = self.svc.active_owner_ids()
        return sorted(owners)[0] if owners else None
