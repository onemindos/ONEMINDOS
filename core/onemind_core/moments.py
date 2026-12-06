# SPDX-License-Identifier: Apache-2.0
"""Moments: short, expiring cards an app offers to OneMind instead of its own badge (ONEMIND-EXPERIENCE §2.8, X3a).

An app declares its moment kinds in its registry manifest (`moments:`). Each moment is about one real
record, request or machine (`ref`); a moment whose ref is gone is never shown. Every moment expires.
OneMind shows at most five, attention first, then timely, then info, newest first, filtered by the box
mode. Only `attention` moments may become a push, and at most three a day per person (the attention
budget, founder decision 2026-12-02), beyond Needs you and Stop, which never pass through here.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint, delete, func, select
from sqlalchemy.orm import Mapped, mapped_column

from .builtin_apps import MomentClass, Role
from .errors import ApiError
from .jsonbody import JsonBody
from .ledger import Base, utc
from .notify.catalogue import PERSON, Spec
from .store import FeatureSchema, SqlRepository

SCHEMA = FeatureSchema("moments")
RANK = {"attention": 0, "timely": 1, "info": 2}
MAX_SHOWN = 5
MAX_LIFETIME = timedelta(days=7)
PUSH_LIMIT = 3
PUSH_WINDOW = timedelta(hours=24)
MAX_DISMISSED = 200
Mode = Literal["calm", "focus", "away", "night", "ops", "omni"]
# Written rules, the same for every app. Night holds every moment until the mode ends; Stop and serious
# alerts reach people through Needs you and alerts, never through moments.
MODE_CLASSES: dict[str, frozenset[str]] = {
    "calm": frozenset(RANK), "ops": frozenset(RANK), "omni": frozenset(RANK),
    "focus": frozenset({"attention"}), "away": frozenset({"attention"}), "night": frozenset(),
}
MODE_WHY = {"focus": "Focus shows only what needs attention", "away": "Away shows only what needs attention",
            "night": "Night holds moments until morning"}
SPEC = Spec("moment.attention", "notify", "apps", "warning", "{title}", "{line}", audience=PERSON, link="{link}")


class MomentRow(Base):
    __tablename__ = "moments"
    __table_args__ = (UniqueConstraint("app", "kind", "ref_kind", "ref_id"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    app: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(40))
    ref_kind: Mapped[str] = mapped_column(String(16))
    ref_id: Mapped[str] = mapped_column(String(128))
    title: Mapped[str] = mapped_column(String(120))
    line: Mapped[str] = mapped_column(String(240))
    place: Mapped[str | None] = mapped_column(String(128))
    klass: Mapped[str] = mapped_column("class", String(16))
    action_json: Mapped[str | None] = mapped_column(Text)
    audience_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class MomentPrefsRow(Base):
    __tablename__ = "moment_prefs"
    person_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    push_limit: Mapped[int] = mapped_column(Integer)
    muted_json: Mapped[str] = mapped_column(Text)
    dismissed_json: Mapped[str] = mapped_column(Text)


class MomentPushRow(Base):
    __tablename__ = "moment_pushes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    person_id: Mapped[str] = mapped_column(String(128), index=True)
    moment_id: Mapped[str] = mapped_column(String(40))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MomentRef(JsonBody):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["record", "action", "node"]
    id: str = Field(min_length=1, max_length=128)


class MomentAction(JsonBody):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(min_length=1, max_length=40)
    href: str = Field(pattern=r"^/([A-Za-z0-9_.=&%-][A-Za-z0-9/_.=&%-]{0,198})?$", description="An in-app path")


class MomentAudience(JsonBody):
    model_config = ConfigDict(extra="forbid")
    roles: list[Role] = Field(default_factory=lambda: ["owner"], max_length=5)
    persons: list[str] = Field(default_factory=list, max_length=50)


class MomentOffer(JsonBody):
    """What an app offers. In-process built-ins call `Moments.offer`; nothing here is a person's input."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    kind: str = Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")
    ref: MomentRef
    title: str = Field(min_length=1, max_length=120)
    line: str = Field(default="", max_length=240)
    place: str | None = Field(default=None, min_length=1, max_length=128)
    class_: MomentClass = Field(alias="class")
    action: MomentAction | None = None
    expires_at: AwareDatetime
    audience: MomentAudience = Field(default_factory=MomentAudience)


class Moment(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    id: str
    app: str
    kind: str
    ref: MomentRef
    title: str
    line: str
    place: str | None
    class_: MomentClass = Field(alias="class")
    actions: list[MomentAction] = Field(description="Open first, then at most one app action (a link, never a write)")
    created_at: datetime
    expires_at: datetime
    why: str = Field(description="The written rule that put this card here")


class MomentList(BaseModel):
    mode: Mode
    moments: list[Moment] = Field(max_length=MAX_SHOWN)
    held: int = Field(description="Moments the mode holds back for now")
    more: int = Field(description="Moments beyond the five shown")
    available: bool = Field(description="Something on this box offers moments; false means the rail stays empty")
    reason: str | None = Field(default=None, description="Why the rail is not available (available false)")


class MomentSettings(JsonBody):
    model_config = ConfigDict(extra="forbid")
    push_limit: int = Field(default=PUSH_LIMIT, ge=0, le=PUSH_LIMIT,
                            description="Pushes a day from attention moments; never more than three")
    muted: list[str] = Field(default_factory=list, max_length=200,
                             description="'<app>' mutes an app, '<app>:<kind>' one kind (Fewer like this)")


class MomentSettingsView(MomentSettings):
    pushes_used: int
    push_window_resets_at: datetime | None


class Dismiss(JsonBody):
    model_config = ConfigDict(extra="forbid")
    scope: Literal["this", "kind", "app"] = Field(
        default="this", description="this: hide this card; kind: Fewer like this; app: Not from this app")


def _loads(text: str | None, default):
    return json.loads(text) if text else default


class Moments(SqlRepository):
    def __init__(self, app, gw):
        super().__init__(gw.db)
        self.app, self.gw = app, gw
        # The apps whose code really offers moments (register_producer). A declared kind in a manifest is not
        # enough: until an app's code calls offer, nothing ever reaches the rail. Empty today (alpha truth batch).
        self.producers: set[str] = set()

    def register_producer(self, app_id: str) -> None:
        """Called by an app's code that offers moments, so the rail can say it is available."""
        self.producers.add(app_id)

    def offer_proposal(self, action: dict) -> None:
        """The Agents moment: an agent's request waits for a person. The card is about that action, lives until
        the action's own expiry (at most seven days) and goes away when the action is decided."""
        now = self.gw.clock()
        expires = min(datetime.fromisoformat(action["expires_at"].replace("Z", "+00:00")), now + MAX_LIFETIME)
        if expires <= now:
            return
        who = (action.get("requested_by") or {}).get("id", "An agent")
        self.offer("agents", MomentOffer(
            kind="proposal", class_="attention", ref=MomentRef(kind="action", id=action["id"]),
            title="Proposal waiting", line=f"{who} asks to {action['type']}"[:240], expires_at=expires,
            action=MomentAction(label="Review", href=f"/approvals/{action['id']}"),
            audience=MomentAudience(roles=["owner", "adult"])), push=False)  # Needs you already notifies

    def availability(self) -> tuple[bool, str | None]:
        if self.producers:
            return True, None
        return False, ("Moments are not available on this box yet, because no app on this box offers moments yet; "
                       "the rail stays empty until one does.")

    # ---- offering (apps) --------------------------------------------------------------------
    def declared(self, app_id: str, kind: str):
        entry = self.app.state.builtin_apps.registry.get(app_id)
        found = next((m for m in entry.moments if m.kind == kind), None) if entry else None
        return entry, found

    def ref_alive(self, entry, ref: MomentRef, viewer=None) -> bool:
        if ref.kind == "record":
            if entry.state != "records":
                return False
            try:
                UUID(ref.id)
            except ValueError:
                return False
            if viewer is not None:
                try:
                    self.app.state.builtin_apps.records.current(entry, UUID(ref.id), viewer)
                except ApiError:
                    return False
                return True
            records = self.app.state.builtin_apps.records
            rows = records.revisions(records.path(entry, ref.id))
            return bool(rows) and not rows[-1].deleted
        if ref.kind == "action":
            try:
                found = self.gw.actions.get(ref.id)
            except ApiError:
                return False
            # A card about a request is only for as long as the request still waits for a person.
            return found.get("state") in ("requested", "awaiting_approval")
        return self.gw.registry.get(ref.id) is not None

    def offer(self, app_id: str, offer: MomentOffer, *, push: bool = True) -> Moment:
        """A built-in app offers (or refreshes) one moment. ValueError says why it was refused."""
        entry, decl = self.declared(app_id, offer.kind)
        if entry is None or decl is None:
            raise ValueError(f"{app_id} declares no moment kind {offer.kind!r} in its manifest")
        if offer.class_ != decl.class_:
            raise ValueError(f"{app_id}.{offer.kind} is declared as {decl.class_}")
        now = self.gw.clock()
        if not now < offer.expires_at <= now + MAX_LIFETIME:
            raise ValueError("a moment expires in the future and within seven days")
        if not self.ref_alive(entry, offer.ref):
            raise ValueError("a moment must be about a record, request or machine that exists")
        audience = {"roles": [r for r in offer.audience.roles if r in entry.roles], "persons": offer.audience.persons}
        values = dict(title=offer.title, line=offer.line, place=offer.place, klass=offer.class_,
                      action_json=offer.action.model_dump_json() if offer.action else None,
                      audience_json=json.dumps(audience), expires_at=offer.expires_at)
        with self.db.session.begin() as s:
            row = s.scalars(select(MomentRow).filter_by(app=app_id, kind=offer.kind, ref_kind=offer.ref.kind,
                                                        ref_id=offer.ref.id)).one_or_none()
            fresh = row is None or utc(row.expires_at) <= now
            if row is None:
                row = MomentRow(id="mom_" + secrets.token_hex(12), app=app_id, kind=offer.kind, ref_kind=offer.ref.kind,
                                ref_id=offer.ref.id, created_at=now, **values)
                s.add(row)
            else:
                for key, value in values.items():
                    setattr(row, key, value)
                if fresh:
                    row.created_at = now
            s.flush()
            view = self._view(entry, row, "Offered by " + entry.name)
        if push and fresh and offer.class_ == "attention":
            self._push(entry, view, audience)
        return view

    def withdraw(self, app_id: str, kind: str, ref: MomentRef) -> None:
        with self.db.session.begin() as s:
            s.execute(delete(MomentRow).filter_by(app=app_id, kind=kind, ref_kind=ref.kind, ref_id=ref.id))

    # ---- reading (people) -------------------------------------------------------------------
    def box_mode(self) -> str:
        from .routers.desktop_mode import DesktopModeRepository

        return DesktopModeRepository(self.db).get(self.gw.clock()).mode

    def _view(self, entry, row: MomentRow, why: str) -> Moment:
        ref = MomentRef(kind=row.ref_kind, id=row.ref_id)
        open_href = f"{entry.route}/records/{row.ref_id}" if ref.kind == "record" else entry.route
        actions = [MomentAction(label="Open", href=open_href or "/")]
        if row.action_json:
            actions.append(MomentAction.model_validate_json(row.action_json))
        return Moment(id=row.id, app=row.app, kind=row.kind, ref=ref, title=row.title, line=row.line, place=row.place,
                      class_=row.klass, actions=actions, created_at=utc(row.created_at),
                      expires_at=utc(row.expires_at), why=why)

    def _visible(self, p, request) -> list[Moment]:
        now = self.gw.clock()
        prefs = self.settings_row(p.id)
        muted, dismissed = set(_loads(prefs.muted_json, [])), set(_loads(prefs.dismissed_json, []))
        builtins = self.app.state.builtin_apps
        with self.db.session() as s:
            rows = s.scalars(select(MomentRow).where(MomentRow.expires_at > now)).all()
        out = []
        for row in rows:
            audience = _loads(row.audience_json, {})
            entry = builtins.registry.get(row.app)
            if (entry is None or row.id in dismissed or row.app in muted or f"{row.app}:{row.kind}" in muted
                    or not (p.role in audience.get("roles", []) or p.id in audience.get("persons", []))
                    or not builtins.allows(entry, request, p)):
                continue
            if not self.ref_alive(entry, MomentRef(kind=row.ref_kind, id=row.ref_id), p):
                continue  # an orphan: its record was deleted or this person may not read it
            decl = next((m for m in entry.moments if m.kind == row.kind), None)
            out.append(self._view(entry, row, f"Shown because {entry.name}: {decl.title if decl else row.kind}"))
        out.sort(key=lambda m: (RANK[m.class_], -m.created_at.timestamp()))
        return out

    def list_for(self, p, request, mode: str | None = None) -> MomentList:
        mode = mode or self.box_mode()
        found = self._visible(p, request)
        allowed = [m for m in found if m.class_ in MODE_CLASSES[mode]]
        available, reason = self.availability()
        return MomentList(mode=mode, moments=allowed[:MAX_SHOWN], held=len(found) - len(allowed),
                          more=max(0, len(allowed) - MAX_SHOWN), available=available, reason=reason)

    # ---- the person's own choices -----------------------------------------------------------
    def settings_row(self, person_id: str) -> MomentPrefsRow:
        with self.db.session() as s:
            row = s.get(MomentPrefsRow, person_id)
        return row or MomentPrefsRow(person_id=person_id, push_limit=PUSH_LIMIT, muted_json="[]", dismissed_json="[]")

    def settings(self, person_id: str) -> MomentSettingsView:
        row = self.settings_row(person_id)
        used, oldest = self._pushes(person_id)
        return MomentSettingsView(push_limit=row.push_limit, muted=_loads(row.muted_json, []), pushes_used=used,
                                  push_window_resets_at=oldest + PUSH_WINDOW if oldest else None)

    def _save(self, person_id: str, **changes) -> None:
        with self.db.session.begin() as s:
            row = s.get(MomentPrefsRow, person_id)
            if row is None:
                row = MomentPrefsRow(person_id=person_id, push_limit=PUSH_LIMIT, muted_json="[]", dismissed_json="[]")
                s.add(row)
            for key, value in changes.items():
                setattr(row, key, value)

    def save_settings(self, person_id: str, body: MomentSettings) -> MomentSettingsView:
        self._save(person_id, push_limit=body.push_limit, muted_json=json.dumps(sorted(set(body.muted))))
        return self.settings(person_id)

    def dismiss(self, p, request, moment_id: str, scope: str) -> MomentSettingsView:
        found = next((m for m in self._visible(p, request) if m.id == moment_id), None)
        if found is None:
            raise ApiError(404, "not_found", "no such moment")
        row = self.settings_row(p.id)
        if scope == "this":
            with self.db.session() as s:
                live = set(s.scalars(select(MomentRow.id).where(MomentRow.expires_at > self.gw.clock())).all())
            kept = [i for i in _loads(row.dismissed_json, []) if i in live] + [moment_id]
            self._save(p.id, dismissed_json=json.dumps(kept[-MAX_DISMISSED:]))
        else:
            muted = set(_loads(row.muted_json, [])) | {found.app if scope == "app" else f"{found.app}:{found.kind}"}
            self._save(p.id, muted_json=json.dumps(sorted(muted)))
        return self.settings(p.id)

    # ---- the attention budget ---------------------------------------------------------------
    def _pushes(self, person_id: str) -> tuple[int, datetime | None]:
        since = self.gw.clock() - PUSH_WINDOW
        with self.db.session() as s:
            used, oldest = s.execute(select(func.count(), func.min(MomentPushRow.at)).where(
                MomentPushRow.person_id == person_id, MomentPushRow.at > since)).one()
        return used, utc(oldest) if oldest else None

    def _push(self, entry, moment: Moment, audience: dict) -> None:
        notify = getattr(self.app.state, "notify", None)
        if notify is None or self.box_mode() in ("night", "focus"):
            return  # Night and Focus hold proactive pushes; the card still waits in the rail
        for pid, role in notify.people().items():
            if role not in entry.roles or not (role in audience["roles"] or pid in audience["persons"]):
                continue
            prefs = self.settings(pid)
            if moment.app in prefs.muted or f"{moment.app}:{moment.kind}" in prefs.muted:
                continue
            if prefs.pushes_used >= prefs.push_limit:
                continue  # over today's budget: the card waits quietly in the rail
            with self.db.session.begin() as s:
                s.add(MomentPushRow(person_id=pid, moment_id=moment.id, at=self.gw.clock()))
            key = hashlib.sha256(f"moment:{moment.id}:{moment.created_at.isoformat()}:{pid}".encode()).hexdigest()[:40]
            notify.ingest(SPEC, {"person_id": pid, "title": moment.title, "line": moment.line,
                                 "link": moment.actions[0].href}, delivery_id=key)
