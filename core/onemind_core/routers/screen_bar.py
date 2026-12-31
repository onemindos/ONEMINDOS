# SPDX-License-Identifier: Apache-2.0
"""The private line between OneMind's page and the bar on the box's own screen.

On that screen Debian's Waybar draws the bar, over every program. What it shows comes from OneMind's page, and a press
in it opens a panel of that page. Both talk to this one route, over loopback, and to nobody else:

    OneMind's page   -- what the bar shows now -->   GET /v1/instance/screen/bar   -- the same, checked -->   onemind-bar
    (the seat's      <-- "open or close NAME" ---    (WebSocket, two ends)         <--- a press on NAME ---   (Waybar's
     own session)    --- "done" ----------------->                                 ---- "done" ---------->    helper)

The page's end is OneMind's own page (address and origin: screenprograms.own_page) with the session that is at the
box's screen now. The bar's end is a program of the screen's account that is not a web page
(screenpeer.from_box_screen_program). It has no sign-in and gets no right: the only thing it can say is the name of one
of eleven panels, and the only thing it is told is what the bar shows. Nothing here can stop, approve, sign in or carry
a password: STOP in the bar opens the panel, and the button in the panel is pressed in the page.

After a choice in a panel over a program the page can say "front": the bar's end then brings OneMind's own window to the
front, as a press in the bar does when no page answers. It names no other window.

The words are kept in memory while the page's end is there, never written and never logged. The seat is asked again
every half second and before each thing that passes: after a lock, a sign-out, another person or the end of the session
the words are gone and the page's end is closed. A page that hangs keeps its connection but says nothing: it is asked for
a sign of life every second and a half, and after three without one the bar is told that there is no page, so an old value
never looks like a current one. When it answers again, its words are back.

The limit of all this: programs of one Linux account cannot be kept apart here. Another program of the screen's account
can hold a bar's end too, and then it reads what the bar shows and can open a panel, as it could with the mouse. It never
takes the place of the real bar: both are told, both are heard.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Annotated, Any, Literal

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError

from ..context import Gateway
from ..errors import ApiError
from ..identity.service import ctx_of
from ..screenpeer import from_box_screen_program
from ..screenprograms import own_page

ORDER = 179  # after the screen's programs (177) and its sound (178)
PATH = "/v1/instance/screen/bar"
SEAT_CHECK_S = 0.5
ASK_S, SILENT_S = 1.5, 3.0     # "are you still there?" to the page, and how long it may leave that without an answer
BARS = 4                # the bar of each screen has one end; more than this is not a bar
MAX_MESSAGE = 4096
PER_SECOND, AT_ONCE = 10, 20
REFUSAL_LOG_S = 60
log = logging.getLogger("onemind.screen_bar")

Item = Literal["onemind", "space", "app", "app-notes", "health", "network", "sound", "battery", "controls", "stop", "notifications"]
# The pictures in /usr/share/onemind/icons/bar (test/unit/test_desktop_pc.py keeps the two the same).
Picture = Literal[
    "activity", "agents", "alerts", "approvals", "apps", "ask", "automation", "backups", "boards", "box-browser",
    "box-files", "calculator", "calendar", "calls", "cameras", "clock", "contacts", "daily-ops", "dashboards", "fabric",
    "family", "feed", "file-sharing", "files", "find", "graph", "health", "help", "home", "legacy", "library", "mail",
    "map", "market", "media", "messages", "modes", "nearby", "network", "news", "notes", "onemcp", "oneradio", "photos",
    "recorder", "search", "settings", "spatial", "stop", "studio", "tak", "terminal", "tips", "updates", "vault", "weather",
    "wellness", "work", "world",
]


def _plain(text: str) -> str:
    """One line of what can be seen: no line breaks, no controls, nothing that turns the writing round."""
    return "".join(c for c in text if c.isprintable())


class Said(BaseModel):
    """One item of the bar, as it is now. Text is plain: the bar escapes it, and a picture or a tone is a name from a list."""
    model_config = ConfigDict(extra="forbid", strict=True)
    text: Annotated[str, Field(max_length=80), AfterValidator(_plain)] = ""
    count: Annotated[str, Field(pattern=r"^[1-9][0-9]?\+?$")] | None = None
    picture: Picture | None = None
    tone: Literal["ok", "warn", "bad", "unknown"] | None = None
    open: bool = False


class Words(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    look: Literal["dark", "light"]
    items: dict[Item, Said]


class FromPage(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    words: Words | None = None
    done: Annotated[int, Field(ge=1, le=2**53)] | None = None
    here: Literal[True] | None = None
    front: Literal[True] | None = None


class FromBar(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    press: Item
    number: Annotated[int, Field(ge=1, le=2**53)]


class End:
    """One open connection, with its own pace."""

    def __init__(self, ws: WebSocket, seat: tuple[str, str] | None = None):
        self.ws, self.seat = ws, seat
        self.left, self.at = float(AT_ONCE), time.monotonic()
        self.asked: float | None = None     # the page: since when a question waits for its answer
        self.silent = False

    async def hear(self, kind: type[BaseModel]) -> Any:
        """The next thing this end says; whoever says something else, too much or too fast is cut off."""
        raw = await self.ws.receive_text()
        now = time.monotonic()
        self.left = min(AT_ONCE, self.left + (now - self.at) * PER_SECOND)
        self.at = now
        if self.left < 1 or len(raw) > MAX_MESSAGE:
            raise WebSocketDisconnect(1008)
        self.left -= 1
        return kind.model_validate_json(raw)

    async def tell(self, what: dict[str, Any]) -> None:
        try:
            await asyncio.wait_for(self.ws.send_text(json.dumps(what)), 2)
        except (RuntimeError, WebSocketDisconnect, TimeoutError, OSError):
            pass  # it is gone; its own handler clears it away

    async def close(self) -> None:
        try:
            await self.ws.close(1000)
        except (RuntimeError, WebSocketDisconnect, OSError):
            pass


class BarLine:
    """Both ends and the last words. Everything here runs in the gateway's one event loop."""

    def __init__(self, seat_of):
        self.seat_of = seat_of          # session id -> the seat's generation now, or None
        self.page: End | None = None
        self.words: dict[str, Any] | None = None
        self.bars: set[End] = set()

    def now(self) -> dict[str, Any]:
        there = self.page is not None and not self.page.silent
        return {"page": there, "words": self.words if there else None}

    async def tell_bars(self, what: dict[str, Any]) -> None:
        await asyncio.gather(*(bar.tell(what) for bar in list(self.bars)))

    async def seated(self, end: End) -> bool:
        return end.seat is not None and await run_in_threadpool(self.seat_of, end.seat[0]) == end.seat[1]

    async def leave(self, end: End) -> None:
        """The page's end goes: its words first, then the line."""
        if self.page is end:
            self.page = self.words = None
            await self.tell_bars(self.now())
        await end.close()

    async def watch(self, end: End) -> None:
        while await self.seated(end):
            await self.still_there(end)
            await asyncio.sleep(SEAT_CHECK_S)
        await self.leave(end)

    async def still_there(self, end: End) -> None:
        """One question at a time, so a page that hung for an hour finds one waiting and not a thousand."""
        now = time.monotonic()
        if end.asked is None:
            if now - end.at >= ASK_S:
                end.asked = now
                await end.tell({"here": True})
        elif now - end.asked >= SILENT_S and not end.silent:
            end.silent = True
            if self.page is end:
                await self.tell_bars(self.now())

    async def serve_page(self, end: End) -> None:
        old, self.page, self.words = self.page, end, None     # a page that was loaded again: the newest one counts
        if old is not None:
            await old.close()
        await self.tell_bars(self.now())
        watch = asyncio.create_task(self.watch(end))
        try:
            while True:
                said = await end.hear(FromPage)
                if self.page is not end or not await self.seated(end):
                    return
                woke, end.asked, end.silent = end.silent, None, False
                if said.words is not None:
                    self.words = said.words.model_dump(exclude_none=True)
                if woke or said.words is not None:
                    await self.tell_bars(self.now())
                if said.done is not None:
                    await self.tell_bars({"done": said.done})
                if said.front:
                    await self.tell_bars({"front": True})
        finally:
            watch.cancel()
            await self.leave(end)

    async def serve_bar(self, end: End) -> None:
        self.bars.add(end)
        try:
            await end.tell(self.now())
            while True:
                asked = await end.hear(FromBar)
                page = self.page
                if page is None or page.silent or not await self.seated(page):
                    await end.tell({"page": False, "words": None})
                    continue
                # The moment is said too: a page that hung does not open a panel for a press of long ago.
                await page.tell({"press": asked.press, "number": asked.number, "at": int(time.time() * 1000)})
        finally:
            self.bars.discard(end)


def register(app: FastAPI, gw: Gateway) -> None:
    refused = {"at": float("-inf"), "more": 0}

    def seat_of(session_id: str) -> str | None:
        screen = app.state.identity.screen
        with screen.transition:
            return screen.desktop_launch_generation(session_id)

    line = app.state.screen_bar = BarLine(seat_of)

    def page_seat(request: Request) -> tuple[str, str] | None:
        """The session of the person at the box's screen, when it is this page that asks."""
        if "origin" not in request.headers or not own_page(request):
            return None
        try:
            who = gw.principal(request)
        except ApiError:
            return None
        ctx = ctx_of(request)
        if who.kind != "person" or ctx is None or ctx.session is None or ctx.session.transport != "cookie":
            return None
        generation = seat_of(ctx.session.id)
        return (ctx.session.id, generation) if generation else None

    def refuse(request: Request) -> None:
        now = time.monotonic()
        if now - refused["at"] < REFUSAL_LOG_S:
            refused["more"] += 1
            return
        gw.audit.append("authz.denied", None, None, {"attempted": "the bar of the box's screen", "reason": "not_the_screen",
                                                     "suppressed_since_last": refused["more"]})
        refused.update(at=now, more=0)

    @app.websocket(PATH)
    async def screen_bar(ws: WebSocket) -> None:
        # The checks are written for requests; a WebSocket starts as one (GET, with the same headers and cookies).
        request = Request({**ws.scope, "type": "http", "method": "GET", "scheme": "https" if ws.scope.get("scheme") == "wss" else "http"})
        seat = await run_in_threadpool(page_seat, request)
        bar = seat is None and await run_in_threadpool(from_box_screen_program, request)
        if seat is None and (not bar or len(line.bars) >= BARS):
            if bar or not own_page(request):          # OneMind's own page before the sign-in is nobody to report
                await run_in_threadpool(refuse, request)
            await ws.close(1008)
            return
        await ws.accept()
        name = "bar" if bar else "page"
        log.info("screen bar: %s connected", name)
        try:
            await (line.serve_bar(End(ws)) if bar else line.serve_page(End(ws, seat)))
        except (WebSocketDisconnect, RuntimeError, KeyError, ValidationError):
            pass  # gone, or it said something this line does not carry: either way it ends here
        finally:
            log.info("screen bar: %s disconnected", name)
            await End(ws).close()
