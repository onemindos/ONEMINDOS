# SPDX-License-Identifier: Apache-2.0
"""Short-lived, person-bound consent for the Files resize action (R03)."""
from __future__ import annotations

import logging
import os
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from threading import Lock

from sqlalchemy.exc import OperationalError, SQLAlchemyError

from ..auth import Principal
from ..errors import ApiError
from . import paths
from .access import Root, parse_root
from .errors import FilesError, conflict, not_found
from .media import SMALL_COPY_EDGE, SMALL_COPY_MAX_INPUT, MediaRefused, MediaUnavailable
from .service import FilesService
from .shares import file_identity
from .store import new_id
from .versions import RESTORE_DIR

MAX_SELECTION = 4
MAX_PLANS = 64
TTL = timedelta(minutes=10)
FORMATS = {".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff", ".png": b"\x89PNG\r\n\x1a\n"}
log = logging.getLogger(__name__)


def _temporary_readback_error(exc: SQLAlchemyError) -> bool:
    if not isinstance(exc, OperationalError):
        return False
    if isinstance(exc.orig, sqlite3.Error):
        code = getattr(exc.orig, "sqlite_errorcode", None)
        # SQLite keeps the primary result code in the low byte of an extended code.
        return code is not None and (code & 0xFF) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
    return exc.connection_invalidated


@dataclass
class Item:
    source: str
    identity: list[int]
    name: str
    attempts: int = 0
    result: dict | None = None


@dataclass
class Plan:
    id: str
    person: str
    root: str
    folder: tuple[str, ...]
    folder_identity: tuple[int, int]
    expires: datetime
    items: list[Item]
    cancelled: bool = False
    running: bool = False

    def view(self) -> dict:
        return {"id": self.id, "root": self.root, "folder": paths.join(self.folder), "max_edge": SMALL_COPY_EDGE,
                "cancelled": self.cancelled,
                "items": [{"source": i.source, "destination": paths.join(self.folder + (i.name,)),
                           **(i.result or {"state": "pending"})} for i in self.items]}


def folder_identity(fd: int) -> tuple[int, int]:
    st = os.fstat(fd)
    return st.st_dev, st.st_ino


class SmallerCopies:
    def __init__(self, files: FilesService):
        self.files = files
        self.plans: dict[str, Plan] = {}
        self.lock = Lock()
        self.worker = Lock()  # Only one resize can use the shared media sandbox at a time.

    def _person(self, p: Principal) -> None:
        if p.kind != "person":
            raise self.files._deny(p, "files smaller copies", "sign in as a person to make copies", "person_required")

    def _item(self, p: Principal, root: str, folder: tuple[str, ...], source: str, changed_at: str) -> Item:
        src = self.files.target(p, root, source, "read")
        if not src.parts or src.parts[:-1] != folder:
            raise conflict("Choose files from the destination folder.", "different_folder")
        with self.files.open_file(p, root, src.path, "smaller_copy") as (fd, st, name):
            if changed_at != self.files._entry(name, folder, st)["changed_at"]:
                raise FilesError(409, "stale_precondition", "A selected image changed. Refresh Files and select it again.")
            self._check_input(fd, st, name)
            return Item(src.path, file_identity(st), paths.validate_name(f"{name}.small.jpg"))

    @staticmethod
    def _check_input(fd: int, st: os.stat_result, name: str) -> None:
        if st.st_nlink != 1:
            raise conflict("Choose an image with a single file link.", "linked_image")
        if not 0 < st.st_size <= SMALL_COPY_MAX_INPUT:
            raise FilesError(413, "payload_too_large", "Each image must be between 1 byte and 16 MiB.")
        prefix = FORMATS.get(os.path.splitext(name)[1].lower())
        if prefix is None or os.pread(fd, len(prefix), 0) != prefix:
            raise conflict("Choose JPEG or PNG images.", "unsupported_image")

    def prepare(self, p: Principal, root: str, folder: str, selection: list[tuple[str, str]]) -> dict:
        self._person(p)
        dst = self.files.target(p, root, folder, "write")
        with self.files._space(dst.root) as space, paths.dir_at(space, dst.parts) as dest:
            identity = folder_identity(dest)
            items = [self._item(p, root, dst.parts, src, stamp) for src, stamp in selection]
            if len({i.source for i in items}) != len(items):
                raise conflict("Select each image just once.", "duplicate_selection")
            if any(paths.exists_at(dest, i.name) for i in items):
                raise conflict("A copy name is already in use. Choose images without existing copies.", "exists")
        with self.lock:
            now = self.files.clock()
            self.plans = {key: plan for key, plan in self.plans.items() if plan.running or plan.expires > now}
            if len(self.plans) >= MAX_PLANS:
                raise FilesError(429, "rate_limited", "Too many copy previews. Wait a few minutes, then try again.")
            plan = Plan(new_id("scp"), p.id, root, dst.parts, identity, now + TTL, items)
            self.plans[plan.id] = plan
        self.files.event("smaller_copy.prepared", p, {"request_id": plan.id, "count": len(items)})
        return plan.view()

    def _get(self, p: Principal, plan_id: str, *, check_destination: bool = True) -> Plan:
        self._person(p)
        plan = self.plans.get(plan_id)
        if plan is None or plan.person != p.id:
            raise not_found("No such copy plan. Refresh Files and select the images again.")
        if self.files.clock() >= plan.expires:
            raise FilesError(409, "expired", "The copy plan expired. Refresh Files and select the images again.")
        if check_destination:
            self.files.target(p, plan.root, paths.join(plan.folder), "write")
        return plan

    def cancel(self, p: Principal, plan_id: str) -> dict:
        with self.lock:
            plan = self._get(p, plan_id, check_destination=False)
            changed = not plan.cancelled
            plan.cancelled = True
            view = plan.view()
        if changed:
            self.files.event("smaller_copy.cancelled", p, {"request_id": plan.id})
        return view

    def run(self, p: Principal, plan_id: str, index: int, authenticate: Callable[[], Principal]) -> dict:
        with self.lock:
            plan = self._get(p, plan_id)
            if index >= len(plan.items):
                raise not_found("No such selected image.")
            item = plan.items[index]
            if plan.cancelled or (item.result and not item.result.get("retryable")):
                return plan.view()
            if not self.worker.acquire(blocking=False):
                raise FilesError(503, "unavailable", "The image worker is busy. Wait for it to finish and retry.",
                                 reason="image_worker_busy")
            plan.running = True
            item.attempts += 1
        failure = None
        try:
            self._copy(p, plan, item, authenticate)
        except MediaUnavailable:
            failure = "tool_unavailable"
            message = "The image tool is unavailable. Retry after it returns." if item.attempts < 2 else "The image tool is still unavailable. Refresh Files before starting a new selection."
            self._failed(plan, item, message, item.attempts < 2)
        except MediaRefused:
            failure = "image_refused"
            self._failed(plan, item, "Use an intact JPEG or PNG above 1280 px on one edge and at most 40 megapixels.")
        except FilesError as exc:
            failure = exc.reason or exc.error
            message = exc.message
            if exc.reason in {"role", "no_grant"}:
                message = "Your Files access changed. Refresh Files and select the images again."
            self._failed(plan, item, message)
        except OSError:
            failure = "write_failed"
            self._failed(plan, item, "Could not write the copy. Refresh the destination before trying again.")
        finally:
            with self.lock:
                plan.running = False
                result = item.result
                view = plan.view()
                self.worker.release()
        if result and result["state"] in {"copied", "uncertain"}:
            self.files.reindex(parse_root(plan.root), plan.folder + (item.name,), depth=0)
            event = "created" if result["state"] == "copied" else "publication_uncertain"
            try:
                self.files.event(f"smaller_copy.{event}", p, {"request_id": plan.id, "index": index,
                                                              "size": result["size"]})
            except OSError:
                if result["state"] != "uncertain":
                    raise
                log.warning("Could not confirm the audit write for an unverified smaller copy")
        elif failure:
            self.files.event("smaller_copy.failed", p, {"request_id": plan.id, "index": index, "reason": failure})
        return view

    def _failed(self, plan: Plan, item: Item, message: str, retryable: bool = False) -> None:
        with self.lock:
            if not plan.cancelled and (not item.result or item.result["state"] not in {"copied", "uncertain"}):
                item.result = {"state": "failed", "message": message, "retryable": retryable}

    def _unchanged(self, fd: int, item: Item) -> None:
        st = os.fstat(fd)
        if file_identity(st) != item.identity or st.st_nlink != 1:
            raise FilesError(409, "stale_precondition", "A selected image changed. Refresh Files and select it again.")

    def _copy(self, p: Principal, plan: Plan, item: Item, authenticate: Callable[[], Principal]) -> None:
        dst = self.files.target(p, plan.root, paths.join(plan.folder), "write")
        with self.files._space(dst.root) as space, paths.dir_at(space, dst.parts) as dest:
            self._check_destination(plan, item, dest)
        with self.files.open_file(p, plan.root, item.source, "smaller_copy") as (src, st, _):
            self._unchanged(src, item)
            data = self.files.media.smaller_copy(src, st.st_size)
            self._unchanged(src, item)
        # Cancellation and publication share this lock. Only copies already published can survive a cancel.
        p = authenticate()
        with self.lock, self.files._lock:
            self._get(p, plan.id)
            if plan.cancelled:
                return
            with self.files.open_file(p, plan.root, item.source, "smaller_copy") as (src, _, __):
                self._unchanged(src, item)
                dst = self.files.target(p, plan.root, paths.join(plan.folder), "write")
                with self.files._space(dst.root) as space, paths.dir_at(space, dst.parts) as dest:
                    self._check_destination(plan, item, dest)
                    self._publish(dst.root, dest, src, item, data,
                                  confirm=lambda: self._confirm(plan, item, authenticate),
                                  readback=lambda: self._readback(plan, item, authenticate))

    def _confirm(self, plan: Plan, item: Item, authenticate: Callable[[], Principal]) -> None:
        """Repeat every check just before the link: waiting for the locks and staging the bytes both take time.

        Runs under self.lock and the Files lock. Sign-in may then take its own locks, and never the other way round:
        nothing that holds a sign-in lock asks for the Files lock."""
        p = authenticate()
        self._get(p, plan.id)
        with self.files.open_file(p, plan.root, item.source, "smaller_copy") as (src, _, __):
            self._unchanged(src, item)
        dst = self.files.target(p, plan.root, paths.join(plan.folder), "write")
        with self.files._space(dst.root) as space, paths.dir_at(space, dst.parts) as dest:
            self._check_destination(plan, item, dest)

    @staticmethod
    def _check_destination(plan: Plan, item: Item, dest: int) -> None:
        if folder_identity(dest) != plan.folder_identity:
            raise conflict("The destination folder changed. Select the images again.", "folder_changed")
        if paths.exists_at(dest, item.name):
            raise conflict("A copy name is already taken. Refresh the destination.", "exists")

    def _readback(self, plan: Plan, item: Item, authenticate: Callable[[], Principal]) -> os.stat_result | None:
        # The descriptor used by link can still name a directory that moved. Resolve the
        # authorized path again for the receipt, without looking up the directory's new name.
        p = authenticate()
        self._get(p, plan.id)
        dst = self.files.target(p, plan.root, paths.join(plan.folder), "write")
        with self.files._space(dst.root) as space, paths.dir_at(space, dst.parts) as dest:
            if folder_identity(dest) != plan.folder_identity:
                return None
            return paths.lstat_at(dest, item.name)

    def _publish(self, root: Root, dest: int, src: int, item: Item, data: bytes, *,
                 confirm: Callable[[], None], readback: Callable[[], os.stat_result | None]) -> None:
        self.files.check_space(root, len(data))
        with self.files._system(RESTORE_DIR) as work:
            name = new_id("rst")
            fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o640, dir_fd=work)
            try:
                with os.fdopen(fd, "wb") as staged:
                    staged.write(data)
                    staged.flush()
                    os.fsync(staged.fileno())
                    written = os.fstat(staged.fileno())
                self._unchanged(src, item)
                confirm()
                try:
                    os.link(name, item.name, src_dir_fd=work, dst_dir_fd=dest, follow_symlinks=False)
                except FileExistsError:
                    raise conflict("A copy name is already taken. Refresh the destination.", "exists") from None
                # The link is the commit point. Latch it before any fallible housekeeping.
                item.result = {"state": "uncertain", "size": len(data),
                               "message": "A copy was linked, but its location could not be verified. Refresh the destination to check it."}
                synced = True
                try:
                    os.fsync(dest)
                except OSError:
                    synced = False
                try:
                    found = readback()
                except (ApiError, FilesError, OSError):
                    return
                except SQLAlchemyError as exc:
                    if _temporary_readback_error(exc):
                        return
                    # Keep the linked receipt terminal and report the fault without exception details.
                    item.result["message"] = (
                        "A copy was linked, but its location could not be verified due to an internal error. "
                        "Refresh the destination to check it."
                    )
                    log.error("Unexpected database error verifying a linked smaller copy")
                    return
                if found is not None and os.path.samestat(written, found) and found.st_size == len(data):
                    item.result = {"state": "copied", "size": len(data)}
                    if not synced:
                        item.result["message"] = "The copy is visible. The box could not confirm it was synced to disk."
            finally:
                try:
                    os.unlink(name, dir_fd=work)
                except OSError:
                    # Only the private stage is eligible for cleanup. Startup can reclaim it.
                    if item.result and item.result["state"] == "copied":
                        item.result.setdefault("message", "The copy is visible. Temporary storage cleanup is pending.")
