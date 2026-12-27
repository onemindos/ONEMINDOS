# SPDX-License-Identifier: Apache-2.0
"""Short-lived household file offers that require a separate recipient session."""

import hashlib
import os
import re
import time
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import datetime, timedelta
from threading import Lock
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from ...auth import Principal
from ...errors import ApiError
from ...files import paths
from ...files.errors import FilesError, conflict
from ...files.shares import file_identity
from ...identity import ctx_of
from ...identity.models import UserRow
from ...identity.service import source_of
from ...netpath import SCOPE_PATH_KEY

ROLES = ("owner", "adult")
TTL = timedelta(minutes=10)
MAX_OFFERS = 256
MAX_FILE_BYTES = 64 * 1024**2
Status = Literal["offered", "accepted", "declined", "withdrawn"]


class NearbyPerson(BaseModel):
    id: str
    name: str
    same_account: bool


class NearbyOffer(BaseModel):
    id: UUID
    name: str
    size: int
    peer: str
    incoming: bool
    state: Status
    expires_at: datetime
    saved_path: str | None


class NearbyView(BaseModel):
    people: list[NearbyPerson]
    offers: list[NearbyOffer]
    max_file_bytes: int


class OfferFile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["offer"]
    to: str = Field(min_length=1, max_length=40)
    root: str = Field(min_length=1, max_length=210)
    path: str = Field(min_length=1, max_length=4096)


class DecideOffer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["accept", "decline", "withdraw"]
    id: UUID


Change = Annotated[OfferFile | DecideOffer, Field(discriminator="action")]


@dataclass
class Offer:
    id: UUID
    request: OfferFile
    item: dict
    name: str
    size: int
    sender: str
    sender_session: str
    sender_install: str | None
    expires_at: datetime
    state: Status = "offered"
    saved_path: str | None = None


def missing() -> ApiError:
    return ApiError(404, "not_found", "This file offer is no longer available")


class Nearby:
    def __init__(self, app, gw):
        self.app = app
        self.gw = gw
        self.files = app.state.files_service
        self.registry = app.state.builtin_apps
        self.entry = self.registry.registry.get("nearby")
        self.lock = Lock()
        self.offers: dict[UUID, Offer] = {}

    def session(self, request, principal):
        ctx = ctx_of(request)
        identity = self.app.state.identity
        path = request.scope.get(SCOPE_PATH_KEY) or identity.classify_path(source_of(request), request.headers)
        connected = path in {"lan", "mesh"}
        if not (connected and ctx and ctx.user and ctx.session and self.entry
                and self.registry.allows(self.entry, request, principal)):
            raise identity.deny(principal, "open Nearby Share without an eligible sign-in over LAN or mesh",
                                reason="nearby_session_required", tell=True)
        return ctx.session

    def people(self):
        rows = self.app.state.identity.repo.all(select(UserRow).where(
            UserRow.role.in_(ROLES), UserRow.disabled.is_(False), UserRow.enrol_hash.is_(None),
        ).order_by(UserRow.display_name))
        return {row.id: row for row in rows}

    @staticmethod
    def incoming(offer, session):
        another_session = offer.sender_session != session.id
        same_install = (offer.sender == session.user_id and offer.sender_install is not None
                        and offer.sender_install == session.install_id)
        return offer.request.to == session.user_id and another_session and not same_install

    @staticmethod
    def outgoing(offer, session):
        return offer.sender_session == session.id

    def prune(self, people):
        now = self.gw.clock()
        for id, offer in list(self.offers.items()):
            if offer.expires_at <= now or offer.sender not in people or offer.request.to not in people:
                del self.offers[id]

    def reclaim_staging(self):
        # Interrupted copies can only leave their own private staging file behind.
        if self.entry is None:
            return
        # Open the existing folder only: startup must never create the Files root, `.system` or `uploads`,
        # because an unmounted storage path would then fill with directories on the system disk.
        try:
            base = os.open(self.files.settings.root, paths.O_DIR)
        except OSError:
            return
        try:
            with paths.dir_at(base, (".system", "uploads")) as uploads, os.scandir(uploads) as items:
                cutoff = time.time() - 3600
                for item in items:
                    if (re.fullmatch(r"nearby-[0-9a-f]{32}\.part", item.name) and item.is_file(follow_symlinks=False)
                            and item.stat(follow_symlinks=False).st_mtime < cutoff):
                        os.unlink(item.name, dir_fd=uploads)
        except (OSError, FilesError):
            pass  # Files may still be mounting when a development gateway runs startup.
        finally:
            os.close(base)

    def view(self, session):
        people = self.people()
        with self.lock:
            self.prune(people)
            offers = []
            for offer in self.offers.values():
                incoming = self.incoming(offer, session)
                if not (incoming or self.outgoing(offer, session)):
                    continue
                peer = people[offer.sender if incoming else offer.request.to]
                offers.append(NearbyOffer(id=offer.id, name=offer.name, size=offer.size,
                                          peer=peer.profile_name or peer.display_name, state=offer.state,
                                          incoming=incoming, expires_at=offer.expires_at,
                                          saved_path=offer.saved_path if incoming else None))
        return NearbyView(people=[NearbyPerson(id=p.id, name=p.profile_name or p.display_name,
                                              same_account=p.id == session.user_id) for p in people.values()],
                          offers=offers, max_file_bytes=min(MAX_FILE_BYTES, self.files.settings.upload_max_bytes))

    def apply(self, session, principal, change, key):
        people = self.people()
        with self.lock:
            self.prune(people)
            created = (self.offer(session, principal, change, key, people) if isinstance(change, OfferFile)
                       else self.decide(session, principal, change, people))
        if created:
            # The shared bus gets a refresh signal, with no file or people metadata.
            self.gw.events.publish_event("nearby", "changed", {}, principal={"id": "gateway", "kind": "system"})
        return self.view(session)

    def offer(self, session, principal, change, key, people):
        previous = self.offers.get(key)
        if previous:
            if self.outgoing(previous, session) and previous.request == change:
                return False
            raise conflict("The idempotency key belongs to another offer", "idempotency_mismatch")
        if change.to not in people:
            raise missing()
        if len(self.offers) >= MAX_OFFERS or sum(o.sender == principal.id for o in self.offers.values()) >= 16:
            raise ApiError(429, "rate_limited", "Too many offers. Finish one or wait for it to expire.")
        source = self.files.target(principal, change.root, change.path, "read")
        with self.files.open_file(principal, source.root.id, source.path, "nearby") as (_, stat, name):
            if stat.st_size > min(MAX_FILE_BYTES, self.files.settings.upload_max_bytes):
                raise ApiError(413, "payload_too_large", "This file exceeds the Nearby Share size limit")
            item = {"kind": "file", "root": source.root.id, "path": source.path, "identity": file_identity(stat)}
        self.offers[key] = Offer(key, change, item, name, stat.st_size, principal.id,
                                 session.id, session.install_id, self.gw.clock() + TTL)
        return True

    def decide(self, session, principal, change, people):
        offer = self.offers.get(change.id)
        if not offer or not (self.outgoing(offer, session) if change.action == "withdraw" else self.incoming(offer, session)):
            raise missing()
        state = {"accept": "accepted", "decline": "declined", "withdraw": "withdrawn"}[change.action]
        if offer.state == state:
            return False
        if offer.state != "offered":
            raise conflict("This offer has already been handled", "closed")
        if change.action == "accept":
            sender = Principal(offer.sender, "person", people[offer.sender].role)
            with ExitStack() as opened:
                try:
                    fd, _, _ = opened.enter_context(self.files.shares.open_item(sender, offer.item))
                except FilesError:
                    raise missing() from None
                home = f"home:{principal.id}"
                if offer.item["root"] == home:
                    offer.saved_path = offer.item["path"]
                else:
                    offer.saved_path = self.copy(principal, home, fd, offer)
        offer.state = state
        return True

    def copy(self, principal, home, source, offer):
        """Publish a verified staged copy atomically and fail if another writer owns the name."""
        dest = self.files.target(principal, home, offer.name, "entry")
        tmp = f"nearby-{uuid4().hex}.part"
        digest = hashlib.sha256()
        # The copy is made before the Files lock, which everybody who saves waits for; under it only the link.
        self.files.check_space(dest.root, offer.size)
        with self.files._space(dest.root) as space, self.files._system("uploads") as uploads:
            out = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o640, dir_fd=uploads)
            try:
                with os.fdopen(out, "wb") as target:
                    remaining = offer.size
                    while remaining and (chunk := os.read(source, min(1024**2, remaining))):
                        target.write(chunk)
                        digest.update(chunk)
                        remaining -= len(chunk)
                    if remaining or file_identity(os.fstat(source)) != offer.item["identity"]:
                        raise missing()
                    target.flush()
                    os.fsync(target.fileno())
                if self.gw.clock() >= offer.expires_at:
                    raise missing()
                self.files.check_space(dest.root, offer.size, staged=True)
                with self.files._lock:
                    # link(2) fails atomically if a local or SMB writer has created the destination now.
                    os.link(tmp, offer.name, src_dir_fd=uploads, dst_dir_fd=space, follow_symlinks=False)
                    os.fsync(space)
                    self.files.reindex(dest.root, dest.parts, depth=0, known_hash="sha256:" + digest.hexdigest())
            except FileExistsError:
                raise conflict("A file with this name is already in your Files Home", "exists") from None
            except OSError as exc:
                raise paths.os_error(exc) from None
            finally:
                os.unlink(tmp, dir_fd=uploads)
        return dest.path
