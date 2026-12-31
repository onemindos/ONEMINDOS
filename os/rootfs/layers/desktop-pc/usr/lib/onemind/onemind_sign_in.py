# SPDX-License-Identifier: Apache-2.0
"""WO-72: the box's one sign-in screen. The OneMind mark, the time, a tile for each person who can open this screen and
"Someone else", and a password field. It covers every monitor through the compositor's session lock.

How it works. onemind-display's lock-keeper (onemind_display.py) starts this program as the screen's user, as it starts
swaylock, waits until it writes a line to --ready-fd, and starts it again if it dies. The lock is the compositor's (labwc,
ext-session-lock-v1): while it holds, labwc shows only this program's surfaces and gives keys to nothing else, and when
this program ends without unlocking, the screen stays shut. Only two things unlock: the hub's 200 to a password typed
here, and SIGUSR1 from onemind-display, as swaylock has it: the hub said that nobody has a password yet. A signal before
the screen is locked does nothing. Ending with UNLOCKED is the only end that means "open"; any other exit code means
"it died".

After a right password the lock stays up until the page behind it says to the hub that it shows something (behind), or
until READY_WAIT is over. A lock that is asked for in that time wins: the hub then no longer knows this opening, and
onemind-display has written a new word into LOCK_ASKED, which is compared at the last moment (unlock).

It talks to the hub on loopback only, straight: no proxy is read and no redirect is followed. It starts no program and
writes no file. The password goes from the field into one request. The field is emptied before the request is sent, and a
request that gets no answer is not sent again: the person types the password once more. A password that is typed and left
is wiped after FORGET_AFTER seconds without a key (swaylock does that too), so nobody who comes by can press Enter on it.
Pasting is off in both fields: the name is readable, so pasting would show a passer-by what was copied last. No other
program of this account can read this one's memory, and a crash leaves no picture of it (PR_SET_DUMPABLE).

Debian's own binding draws it: python3-gi, GTK 3 and gir1.2-gtksessionlock-0.1. Everything above `run` needs none of them:
`Door` decides what the screen says and sends, and test/unit/test_sign_in.py checks that anywhere."""
import fcntl, glob, http.client, json, os, secrets, signal, socket, sys, threading, time
from pathlib import Path

HUB = ("127.0.0.1", 8080)
PEOPLE, UNLOCK = "/v1/auth/screen/people", "/v1/auth/screen/unlock"
HANDOFF = "/v1/auth/screen/handoff"
LOCK_REQUEST = "/data/onemind/display/lock-request"    # the hub's request for this lock; its id goes back with the password
NAME = "onemind-sign-in"        # this process's name (15 characters, the kernel's limit); onemind_display.py looks for it
UNLOCKED, DENIED, NO_DISPLAY, BROKEN = 10, 3, 4, 5   # exit codes
READY_WAIT, READY_LOOK = 10.0, 0.15    # seconds for the page behind the lock to be ready; between two looks
LOCK_ASKED = "onemind-lock-asked"      # in XDG_RUNTIME_DIR; onemind_display.py writes a new word there for each lock
OPENING_NAME = "onemind-opens"         # this process's name from the moment it opens: no longer a lock
MARK = "/usr/share/onemind/sign-in/mark.svg"
POWER = "/sys/class/power_supply"
ASK_EVERY, ASK_AGAIN = 2, 30    # seconds between two questions for the names: while the hub does not answer, and later
FORGET_AFTER = 30               # seconds without a key after which a typed password is wiped
# labwc answers "locked" at once and covers what was open up to 100 ms later (0.8.3, session-lock.c). "Locked" is said
# only after that, so that a box that goes to sleep on that word has nothing open left on its screen.
COVERED_AFTER = 200             # milliseconds
UNLOCK_WAIT = 3.0               # seconds; opening takes milliseconds. An open screen with this program still there reads as locked
MAX_PASSWORD, MAX_NAME = 1024, 64
MAX_ANSWER = 1 << 20

STARTING = "OneMind is still starting."
NO_MATCH = "That name and password do not match. Try again."
OWNER_ONLY = "Only an owner can open this screen after a restart."
BUSY = "OneMind is busy. Try again in a moment."
CAPS = "Caps Lock is on."
CHECKING = "Checking\u2026"
OPENING = "Opening OneMind\u2026"
AGAIN = "The screen stayed locked. Type your password once more."
ELSE = "Someone else"

# The design system's dark values (ui/src/tokens/tokens.css; test_sign_in.py compares them).
COLORS = {"bg": "#0d0e10", "surface": "#17181b", "surface-raised": "#232428", "border": "#2e2f34",
          "control-border": "#7c7d83", "text": "#f3f2ef", "text-muted": "#cdcdd0", "accent": "#5fc4cb",
          "accent-hover": "#77dbe2", "accent-text": "#0d0e10", "bad-fg": "#ff6a6f", "warn-fg": "#f2b45a"}


def css(scale):
    """The look, in pixels for a 1080-line monitor times `scale`."""
    c = {k.replace("-", "_"): v for k, v in COLORS.items()}

    def px(n):
        return f"{round(n * scale)}px"
    return f"""
* {{ font-family: "Inter Variable", "Inter", "DejaVu Sans", sans-serif; color: {c['text']}; text-shadow: none;
     -gtk-icon-shadow: none; box-shadow: none; }}
window {{ background: {c['bg']}; }}
.time {{ font-size: {px(84)}; font-weight: 600; }}
.date {{ font-size: {px(24)}; color: {c['text_muted']}; }}
.battery {{ font-size: {px(18)}; color: {c['text_muted']}; }}
.tile {{ background: transparent; border: 2px solid transparent; border-radius: {px(16)}; padding: {px(10)}; }}
.tile:hover {{ background: {c['surface']}; }}
.tile:checked {{ background: {c['surface_raised']}; border-color: {c['accent']}; }}
.tile:focus {{ outline: 2px solid {c['text']}; outline-offset: 2px; }}
.letter {{ background: {c['border']}; border-radius: 999px; font-size: {px(36)}; font-weight: 600;
           min-width: {px(88)}; min-height: {px(88)}; }}
.name {{ font-size: {px(20)}; }}
.label {{ font-size: {px(16)}; color: {c['text_muted']}; }}
entry {{ background: {c['surface']}; border: 2px solid {c['control_border']}; border-radius: {px(12)}; font-size: {px(22)};
         min-height: {px(52)}; padding: 0 {px(16)}; caret-color: {c['text']}; }}
entry:focus {{ border-color: {c['accent']}; }}
entry selection {{ background: {c['accent']}; color: {c['accent_text']}; }}
.go {{ background: {c['accent']}; border: none; border-radius: {px(12)}; min-height: {px(56)}; padding: 0 {px(24)}; }}
.go:hover {{ background: {c['accent_hover']}; }}
.go:focus {{ outline: 2px solid {c['text']}; outline-offset: 2px; }}
.go label {{ color: {c['accent_text']}; font-size: {px(20)}; font-weight: 600; }}
.message {{ font-size: {px(20)}; min-height: {px(56)}; }}
.message.bad {{ color: {c['bad_fg']}; }}
.message.wait, .caps {{ color: {c['warn_fg']}; }}
.caps {{ font-size: {px(18)}; min-height: {px(24)}; }}
"""


# ---- the hub ----------------------------------------------------------------------------------------------------
def ask(method, path, body=None, timeout=15, connect=http.client.HTTPConnection):
    """(status, parsed body or {}, seconds to wait or None) from the hub on loopback; (0, {}, None) when it does not answer.
    Goes straight to HUB: no proxy from the environment, no redirect."""
    c = connect(*HUB, timeout=timeout)
    try:
        c.request(method, path, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"})
        r = c.getresponse()
        after = (r.getheader("Retry-After") or "").strip()
        try:
            doc = json.loads(r.read(MAX_ANSWER) or b"{}")
        except ValueError:
            doc = {}
        return r.status, doc if isinstance(doc, dict) else {}, int(after) if after.isascii() and after.isdigit() else None
    except (OSError, http.client.HTTPException):
        return 0, {}, None
    finally:
        c.close()


def refused(doc, after):
    """What a 429 means: ("wait", seconds) after too many wrong passwords, on this screen (too_many_failures) or from any
    program on the box (auth_backoff); ("busy", seconds) for too many requests at once, which is nobody's mistake.
    Never a word about the password: it was not checked."""
    return "busy" if doc.get("reason") == "rate" else "wait", after or 60


def people(ask=ask):
    """The tiles: ("people", [(id, name)]), the last person first; or ("wait" | "busy", seconds), or ("starting", None)."""
    status, doc, after = ask("GET", PEOPLE, timeout=5)
    if status == 429:
        return refused(doc, after)
    listed = doc.get("people") if status == 200 else None
    if isinstance(listed, list):
        return "people", [(p["id"], p["name"]) for p in listed if isinstance(p, dict) and isinstance(p.get("id"), str)
                          and isinstance(p.get("name"), str)]
    return ("people", []) if status == 404 else ("starting", None)     # 404: no names for this screen; "Someone else" works


def lock_request():
    """The id of the lock request that is there now, as the hub wrote it (screenlock.py), for the body of a password. The
    hub takes away only that request; one that comes later gets its own lock. The id opens nothing."""
    words = _word(LOCK_REQUEST).split("\n")
    kind, _, number = words[1].partition(" ") if len(words) == 2 else ("", "", "")
    known = kind in ("setup", "owner") and len(number) == 32 and set(number) <= set("0123456789abcdef")
    return {"lock_request": number} if known else {}


def sign_in(password, person=None, name=None, ask=ask):
    """One try: ("open" | "wrong" | "owner" | "wait" | "busy" | "starting", seconds or None). Never sent twice. "wrong" only
    when the hub said so; an answer this program does not know is not the person's mistake."""
    who = {"person_id": person} if person is not None else {"username": name}
    status, doc, after = ask("POST", UNLOCK, {"password": password, **who, **lock_request()})
    if status == 200:
        return "open", None
    if status == 429:
        return refused(doc, after)
    if status in (401, 422):
        return "wrong", None
    if status == 403 and doc.get("reason") == "owner_only":
        return "owner", None
    return "starting", None


def closing_answer(ready, ask):
    try:
        exhausted = ready.with_name("desktop-restart-exhausted").read_text(encoding="ascii")
    except OSError:
        return "cleanup_failed", None
    status, state, _ = ask("GET", f"{HANDOFF}/state")
    if status == 200 and exhausted in (state.get("switch"), state.get("end")):
        return "restart_required", None
    return "cleanup_failed", None


def closing_locally(directory):
    for name in ("desktop-ending", "desktop-restart-in-flight"):
        try:
            (directory / name).lstat()
            return True
        except FileNotFoundError:
            pass
        except OSError:
            return True
    return False


def behind(number, ask, pause=time.sleep, now=None):
    """Wait, with the lock up, for the page behind it: "open" when the hub says that it shows something, or at the time
    limit while the hub still stands by this password. "again" when it does not: the screen was locked again, or the
    sign-in ended. "starting" when the hub does not answer at the limit: nothing opens on an old word."""
    if number is None:
        return "open"
    now = now or seconds_now
    end = now() + READY_WAIT
    while True:
        status, state, _ = ask("GET", f"{HANDOFF}/state?opening=1", timeout=2)
        opening = state.get("opening") if status == 200 else None
        if status == 200:
            if not isinstance(opening, dict) or opening.get("number") != number:
                return "again"
            if opening.get("shown") is True:
                return "open"
        if now() >= end:
            return "open" if opening else "starting"
        pause(READY_LOOK)


def former_closed(directory, end, profile):
    """The desktop before this one is surely closed: its receipt is there, or the new page has already taken the receipt
    and written its own tag (onemind-desktop writes the tag first, so the order here leaves no gap)."""
    for name, word in (("desktop-end-complete", end), ("dashboard-profile-tag", profile)):
        try:
            if (directory / name).read_text(encoding="ascii") == word:
                return True
        except (OSError, ValueError):
            pass
    return False


def desktop_sign_in(password, person, name, channel, confirmed, accepted=lambda: None, ask=ask):
    """Password once, with the lock still up while the keeper accepts the transition and the page behind it gets ready."""
    who = {"person_id": person} if person is not None else {"username": name}
    profile = secrets.token_hex(16)
    ready = Path(os.environ["ONEMIND_SCREEN_READY"]).parent / "dashboard-profile-tag"
    try:
        resumed = ready.read_text(encoding="ascii")
    except OSError:
        resumed = None
    try:
        complete = ready.with_name("desktop-end-complete").read_text(encoding="ascii")
    except OSError:
        complete = None
    if closing_locally(ready.parent):
        return closing_answer(ready, ask)
    started = seconds_now()
    status, doc, after = ask("POST", f"{HANDOFF}/unlock",
                             {"password": password, **who, "resume_profile": resumed,
                              "next_profile": profile, "replace_person_id": confirmed, "completed_end": complete,
                              **lock_request()})
    if status == 409 and doc.get("reason") == "screen_switch_confirmation":
        _, prior, _ = ask("GET", f"{HANDOFF}/state")
        return "switch", (prior.get("person_id"), prior.get("person"))
    if status == 200 and doc.get("resumed") is True:
        accepted()
        return behind(doc.get("opening"), ask), None
    if status == 200 and isinstance(doc.get("handoff"), str):
        try:
            channel.sendall(json.dumps({"grant": doc["handoff"], "profile": profile,
                                        "switch": doc.get("switch"), "prior_end": doc.get("prior_end"),
                                        "deadline": started + 30}).encode("ascii"))
            if channel.recv(16) == b"ok":
                accepted()
                return behind(doc.get("opening"), ask), doc.get("prior_end") and (doc["prior_end"], profile)
        except OSError:
            pass
        return closing_answer(ready, ask)
    if status == 429:
        return refused(doc, after)
    if status == 403 and doc.get("reason") == "owner_only":
        return "owner", None
    if status == 409 and doc.get("reason") == "desktop_ending":
        return closing_answer(ready, ask)
    if status in (401, 422):
        return "wrong", None
    return "starting", None


def wait_words(seconds):
    """What a person reads after too many tries: whole minutes, rounded up."""
    minutes = max(1, -(-seconds // 60))
    return f"Too many tries. Wait {minutes} minute{'' if minutes == 1 else 's'}."


def seconds_now():
    """A clock that goes on while the box sleeps (CLOCK_BOOTTIME), so a wait is over when it is over."""
    return time.clock_gettime(getattr(time, "CLOCK_BOOTTIME", time.CLOCK_MONOTONIC))


class Door:
    """What the form says, whom it is about and what it sends, apart from any toolkit. It never holds a password."""

    def __init__(self, now=seconds_now):
        self.now = now
        self.people, self.person, self.picked = None, None, False    # person None: "Someone else"
        self.text, self.kind = "", ""                                # the message; kind: "", "bad" or "wait"
        self.checking = self.asking = False                          # a password, the names: the hub has not answered yet
        self.until, self.ask_at = 0.0, 0.0                           # when the wait is over; when to ask for the names

    def say(self, text="", kind=""):
        self.text, self.kind = text, kind

    def waiting(self):
        """Whole seconds until the hub takes a password again."""
        return max(0, int(-(-(self.until - self.now()) // 1)))

    def wait(self, seconds):
        self.until = max(self.until, self.now() + seconds)
        self.say(wait_words(self.waiting()), "wait")

    def tick(self):
        """Once a second: the wait counts down, and goes away when it is over."""
        if self.until and not self.checking:
            left = self.waiting()
            if left:
                self.say(wait_words(left), "wait")
            else:
                self.until = 0.0
                self.say()

    def due(self):
        """True when it is time to ask the hub for the names; the caller asks."""
        if self.asking or self.now() < self.ask_at:
            return False
        self.asking = True
        return True

    def named(self, answer, typed=False):
        """The hub's answer to the question for the names. typed: something is in one of the fields. True when the tiles
        changed. A chosen person stays chosen; so does "Someone else" for whoever picked it or is typing there."""
        kind, value = answer
        self.asking = False
        self.ask_at = self.now() + {"people": ASK_AGAIN, "wait": ASK_AGAIN, "busy": value}.get(kind, ASK_EVERY)
        if kind == "wait" and not self.checking:
            self.wait(value)
        elif kind == "starting" and not self.checking and not self.waiting():
            self.say(STARTING, "wait")
        if kind != "people":
            return False
        if self.text == STARTING:
            self.say()
        if value == self.people:
            return False
        self.people = value
        ids = [i for i, _ in value]
        if self.person not in ids and not (self.person is None and (self.picked or typed)):
            self.person, self.picked = ids[0] if ids else None, False
        return True

    def choose(self, person):
        """A person picked a tile. True when it is another one: what was typed for the first goes."""
        changed, self.person, self.picked = person != self.person, person, True
        if changed and not self.checking and not self.waiting():
            self.say()
        return changed

    def submit(self, name, password):
        """Whom to ask the hub about, as sign_in's two arguments, or None: nothing to send, or not now."""
        if self.checking or self.waiting() or not password or (self.person is None and not name):
            return None
        self.checking = True
        self.say(CHECKING)
        return self.person, name if self.person is None else None

    def answered(self, answer):
        """The hub's answer to a password. True: open the screen, and only then."""
        kind, value = answer
        self.checking = False
        if kind == "open":
            return True
        if kind == "wait":
            self.wait(value)
        else:
            self.say(*{"wrong": (NO_MATCH, "bad"), "owner": (OWNER_ONLY, "bad"), "busy": (BUSY, "wait"),
                        "again": (AGAIN, "wait")}.get(
                kind, (STARTING, "wait")))
        if kind == "starting":
            self.ask_at = 0.0        # ask for the names until the hub is there, and then take the message away
        return False


# ---- the time and the battery -----------------------------------------------------------------------------------
def clock(now=None):
    """("17:05", "Friday, December 25") in the box's time zone, taken the way `date` takes it: by the C library, which
    follows /etc/localtime all the way (a link to /data/state/localtime, itself a link to the zone's file). tzset looks
    at that file again, so a zone changed while the screen is locked shows on the next tick. As the bar's clock (24 hours)."""
    os.environ.pop("TZ", None)
    time.tzset()
    t = time.localtime(now)
    return time.strftime("%H:%M", t), f"{time.strftime('%A, %B', t)} {t.tm_mday}"


def _word(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except (OSError, ValueError):
        return ""


def battery(folder=POWER):
    """"Battery 82%" for the box's own battery, or "" when it has none. A mouse or a headset (scope Device) is not it."""
    for d in sorted(glob.glob(os.path.join(folder, "*"))):
        if _word(f"{d}/type") != "Battery" or _word(f"{d}/scope") == "Device":
            continue
        level = _word(f"{d}/capacity")
        if level.isdigit() and int(level) <= 100:
            return f"Battery {level}%" + (", charging" if _word(f"{d}/status") == "Charging" else "")
    return ""


def lock_asked():
    """The word of the last lock that was asked for."""
    return _word(os.path.join(os.environ.get("XDG_RUNTIME_DIR", ""), LOCK_ASKED))


def hold_asked():
    """Hold the file of that word, so that no lock is asked for while the screen opens: what to close when it stays shut,
    or None when one is being asked for now. Without the file there is nothing to hold (-1)."""
    path = os.path.join(os.environ.get("XDG_RUNTIME_DIR", ""), LOCK_ASKED)
    try:
        held = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return -1
    try:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(held)
        return None
    return held


def main_monitor(places):
    """Which of [(x, y, width, height)] is the main screen: onemind-display puts it at 0,0. None without any."""
    return next((i for i, (x, y, w, h) in enumerate(places) if x <= 0 < x + w and y <= 0 < y + h), 0 if places else None)


def scale_for(height):
    """Larger letters on a monitor with many lines, a little smaller on 768 lines."""
    return max(0.8, min(2.5, height / 1080))


def letter(name):
    return (name.strip()[:1] or "?").upper()


def prctl(option, value):
    """prctl(2) through the C library; False when the kernel refused."""
    import ctypes
    return ctypes.CDLL(None).prctl(option, value, 0, 0, 0) == 0


def process_name(name=NAME):
    """What /proc/<pid>/comm says (PR_SET_NAME), so that onemind-display finds this program as it finds swaylock."""
    return prctl(15, name.encode())


def keep_to_itself():
    """No picture of this process's memory after a crash, and no look into it for other programs of the same account
    (PR_SET_DUMPABLE; a core limit of 0 does not stop a dump that goes to a program, core(5))."""
    return prctl(4, 0)


def ready_fd(argv):
    """The file descriptor after --ready-fd (as swaylock's option), or None."""
    return int(argv[1]) if len(argv) == 2 and argv[0] == "--ready-fd" and argv[1].isdigit() else None


# ---- the screen (GTK 3 on the session lock) ---------------------------------------------------------------------
def run(ready):
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_version("GtkSessionLock", "0.1")
    from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, GtkSessionLock, Pango

    display = Gdk.Display.get_default()      # None when importing Gtk could not open the display
    if display is None or not GtkSessionLock.is_supported():
        return NO_DISPLAY
    handoff_fd = os.environ.get("ONEMIND_HANDOFF_FD")
    channel = socket.socket(fileno=int(handoff_fd)) if handoff_fd else None
    if channel is not None:
        channel.set_inheritable(False)
    keymap = Gdk.Keymap.get_for_display(display)
    ENTER = (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter)

    def styled(widget, *classes):
        for c in classes:
            widget.get_style_context().add_class(c)
        return widget

    def off_the_ui(work, then):
        """Run `work` in a thread and hand its answer to `then` on the screen's own thread. Work that breaks is no answer:
        the form must never wait for one that does not come."""
        def go():
            try:
                answer = work()
            except Exception:  # noqa: BLE001
                answer = "starting", None
            GLib.idle_add(then, answer)
        threading.Thread(target=go, daemon=True).start()

    def or_end(work):
        """A callback without which the screen is of no use. If it breaks, this program ends and the keeper starts it again;
        GTK would print the error and leave a dead form on a shut screen."""
        def call(*_):
            try:
                work()
            except Exception as exc:  # noqa: BLE001
                sys.stderr.write(f"sign-in screen: {type(exc).__name__}\n")
                os._exit(BROKEN)
            return False
        return call

    class Form:
        """The tiles, the two fields and the message. One of them; it sits on the main monitor. `door` decides."""

        def __init__(self):
            self.door, self.typed_at, self.building = Door(), 0.0, False
            self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, halign=Gtk.Align.CENTER)
            self.tiles = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER, margin=6)   # room for the ring around a tile
            self.scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.AUTOMATIC, vscrollbar_policy=Gtk.PolicyType.NEVER,
                                             propagate_natural_width=True, propagate_natural_height=True)
            self.scroll.add(self.tiles)
            self.tiles.set_focus_hadjustment(self.scroll.get_hadjustment())   # the arrow keys bring a far tile into view
            self.name, name_label = self.field("Your sign-in name", MAX_NAME)
            self.password, password_label = self.field("Password", MAX_PASSWORD)
            self.password.set_visibility(False)
            self.password.set_invisible_char("\u2022")
            self.password.set_input_purpose(Gtk.InputPurpose.PASSWORD)
            go = styled(Gtk.Button(label="Sign in"), "go")
            go.connect("clicked", lambda *_: self.submit())
            self.name.connect("activate", lambda *_: self.focus(self.password))
            self.password.connect("activate", lambda *_: self.submit())
            self.password.connect("changed", self.typed)
            row = Gtk.Box(spacing=12)
            row.pack_start(self.password, True, True, 0)
            row.pack_start(go, False, False, 0)
            self.name_part = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)     # shown under "Someone else"
            password_part = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            for part, label, line in ((self.name_part, name_label, self.name), (password_part, password_label, row)):
                part.pack_start(label, False, False, 0)
                part.pack_start(line, False, False, 0)
            fields = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, halign=Gtk.Align.CENTER)
            fields.pack_start(self.name_part, False, False, 0)
            fields.pack_start(password_part, False, False, 0)
            self.caps = styled(Gtk.Label(), "caps")          # always there, so that nothing jumps when it speaks
            self.message = styled(Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER, max_width_chars=48), "message")
            for w in (self.scroll, fields, self.caps, self.message):
                self.box.pack_start(w, False, False, 0)
            self.box.show_all()
            self.show_people()
            keymap.connect("state-changed", self.show_caps)
            self.show_caps()

        def field(self, what, longest):
            """A field and the label above it. Not GTK's own hint: that goes as soon as the field has the cursor."""
            e = Gtk.Entry(max_length=longest, width_chars=26, caps_lock_warning=False,
                          input_hints=Gtk.InputHints.NO_EMOJI | Gtk.InputHints.NO_SPELLCHECK)
            e.get_accessible().set_name(what)
            # No paste (the module's note) and no menu: the session lock has no place for a pop-up window.
            e.connect("paste-clipboard", lambda w: w.stop_emission_by_name("paste-clipboard"))
            e.connect("button-press-event", lambda w, event: event.button != 1)
            e.connect("popup-menu", lambda w: True)
            e.drag_dest_unset()
            return e, styled(Gtk.Label(label=what, halign=Gtk.Align.START), "label")

        def typed(self, *_):
            self.typed_at = seconds_now()

        def show_caps(self, *_):
            self.caps.set_text(CAPS if keymap.get_caps_lock_state() else "")

        def show_message(self):
            if self.message.get_text() == self.door.text:
                return
            style = self.message.get_style_context()
            for c in ("bad", "wait"):
                (style.add_class if c == self.door.kind else style.remove_class)(c)
            self.message.set_text(self.door.text)

        def show_people(self):
            """The tiles, and the name field under "Someone else"."""
            self.building = True
            on_a_tile = any(b.has_focus() for b in self.tiles.get_children())
            for old in self.tiles.get_children():
                old.destroy()
            group = None
            for ident, name in [*(self.door.people or []), (None, ELSE)]:
                b = Gtk.RadioButton(group=group, draw_indicator=False)
                group = group or b
                b.set_focus_on_click(False)   # a click or a finger goes on to the field; the arrow keys stay on the tiles
                styled(b, "tile")
                inside = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
                inside.pack_start(styled(Gtk.Label(label=letter(name) if ident is not None else "+",
                                                   halign=Gtk.Align.CENTER), "letter"), False, False, 0)
                inside.pack_start(styled(Gtk.Label(label=name, ellipsize=Pango.EllipsizeMode.END, max_width_chars=14),
                                         "name"), False, False, 0)
                b.add(inside)
                b.get_accessible().set_name(name)
                b.set_active(ident == self.door.person)
                b.connect("clicked", self.choose, ident)
                self.tiles.pack_start(b, False, False, 0)
            self.tiles.show_all()
            self.building = False
            self.name_part.set_visible(self.door.person is None)
            if on_a_tile or (panes and panes[0].window.get_focus() is None):
                self.focus()                      # a field that is hidden loses the cursor, and GTK gives it to nobody

        def choose(self, button, ident):
            if self.building or not button.get_active():
                return                            # a tile that lets go tells it too
            if self.door.choose(ident):
                self.password.set_text("")
                self.confirmed_person = None
            self.name_part.set_visible(ident is None)
            self.show_message()
            if not button.has_focus():
                self.focus()

        def focus(self, field=None):
            """Into the field that is next. Without selecting what is in it, or the next key would replace it all."""
            field = field or (self.name if self.door.person is None and not self.name.get_text() else self.password)
            if not field.has_focus():
                field.grab_focus_without_selecting()

        def on_a_tile(self, window):
            return window.get_focus() in self.tiles.get_children()

        def tick(self):
            if self.password.get_text_length() and seconds_now() - self.typed_at >= FORGET_AFTER:
                self.password.set_text("")
            self.door.tick()
            self.show_message()
            if self.door.due():
                off_the_ui(people, or_answer(self.named))

        def named(self, answer):
            before = self.door.person
            typed = bool(self.name.get_text_length() or self.password.get_text_length())
            if self.door.named(answer, typed):
                if self.door.person != before:
                    self.password.set_text("")    # it was typed for somebody who is not on the list any more
                self.show_people()
            self.show_message()

        def submit(self):
            name, password = self.name.get_text().strip(), self.password.get_text()
            who = self.door.submit(name, password)
            if who is None:
                self.focus()
                return
            self.password.set_text("")
            self.show_message()
            state["asked"] = lock_asked()
            confirmed = getattr(self, "confirmed_person", None)
            work = (lambda: sign_in(password, *who)) if channel is None else (
                lambda: desktop_sign_in(password, *who, channel, confirmed, lambda: GLib.idle_add(self.accepted)))
            off_the_ui(work, or_answer(self.answered))

        def accepted(self):
            """The password was right. The screen stays shut until the page behind it is ready."""
            if self.door.checking:
                self.door.say(OPENING)
                self.show_message()

        def answered(self, answer):
            kind, value = answer
            if kind == "switch":
                prior, name = value
                self.door.checking = False
                if prior:
                    self.confirmed_person = None
                    self.confirm_switch(prior, name)
                    return
                self.door.say(STARTING, "wait")
            elif kind == "cleanup_failed":
                self.door.checking = False
                self.door.say("Closing the previous desktop. Try again in a moment.", "bad")
            elif kind == "restart_required":
                self.door.checking = False
                self.door.say("The previous desktop could not be verified closed. Reboot the box to retry recovery.", "bad")
            elif self.door.answered(answer):
                state["prior_end"] = value
                unlock()
                self.door.say(AGAIN, "wait")      # it did not open: a new lock, or the desktop is closing
            self.show_message()
            self.focus(self.password)

        def confirm_switch(self, prior, name):
            self.door.say(f"{name or 'The previous person'} is still signed in. Switching closes their work. "
                          "Unsaved text and changes will be lost.", "wait")
            self.show_message()
            choice = Gtk.Box(spacing=8)
            accept = Gtk.Button(label="Switch person")
            cancel = Gtk.Button(label="Cancel")
            for button in (cancel, accept):
                choice.pack_start(button, False, False, 0)
            self.box.pack_start(choice, False, False, 0)
            self.door.checking = True

            def chose(confirmed):
                self.confirmed_person = prior if confirmed else None
                self.door.checking = False
                choice.destroy()
                self.door.say("Type your password again to switch." if confirmed else "")
                self.show_message()
                self.focus(self.password)

            accept.connect("clicked", lambda _: chose(True))
            cancel.connect("clicked", lambda _: chose(False))
            choice.show_all()
            cancel.grab_focus()

    def or_answer(work):
        """As or_end, for a callback that takes the hub's answer."""
        return lambda answer: or_end(lambda: work(answer))()

    class Pane:
        """One monitor: the mark, the time and the date, and a place for the form."""

        def __init__(self, monitor):
            self.monitor = monitor
            self.window = Gtk.Window(decorated=False)        # else GTK draws a title bar of its own on Wayland
            self.window.connect("key-press-event", self.key)
            self.window.connect("key-release-event", self.key)
            self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
            size = round(72 * scale_for(monitor.get_geometry().height))
            try:
                mark = Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(MARK, size, size))
            except GLib.Error:
                mark = Gtk.Label(label="OneMind")            # the screen must come up without its picture too
            self.time = styled(Gtk.Label(), "time")
            self.date = styled(Gtk.Label(), "date")
            self.battery = styled(Gtk.Label(), "battery")
            for w in (mark, self.time, self.date, self.battery):
                self.box.pack_start(w, False, False, 0)
            self.window.add(self.box)

        def key(self, window, event):
            """labwc gives the keyboard to the first of our surfaces and leaves it there, also when the main screen
            changes. Keys that reach another monitor's window go to the form's window."""
            home = panes[0].window if panes else None
            if home is None:
                return False
            if window is not home:
                home.event(event)
                return True
            if event.type == Gdk.EventType.KEY_PRESS and event.keyval in ENTER and form.on_a_tile(home):
                home.get_focus().set_active(True)            # Enter on a tile: that is me (the arrow keys only move the ring)
                form.focus()                                 # now my password
                return True
            return False

    provider = Gtk.CssProvider()
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    panes, state, lock = [], {"locked": False}, GtkSessionLock.prepare_lock()

    def unlock(*_):
        if state["locked"]:
            asked, held = state.pop("asked", None), hold_asked()
            if held is None:
                return True
            shut = asked not in (None, lock_asked())      # a lock from after the password
            if channel is not None and not shut:
                directory = Path(os.environ["ONEMIND_SCREEN_READY"]).parent
                shut = closing_locally(directory) or bool(
                    state.get("prior_end") and not former_closed(directory, *state["prior_end"]))
            if shut:
                if held >= 0:
                    os.close(held)
                return True
            process_name(OPENING_NAME)
            # Should the compositor not answer, this program ends as "it died" and the keeper locks again.
            late = threading.Timer(UNLOCK_WAIT, os._exit, (BROKEN,))
            late.daemon = True
            late.start()
            lock.unlock_and_destroy()
            display.sync()       # the compositor has it before this program is gone
            os._exit(UNLOCKED)
        return True              # a signal before the screen is locked opens nothing

    def arrange():
        """A pane on every monitor; the form on the main one, which is panes[0]."""
        monitors = [display.get_monitor(i) for i in range(display.get_n_monitors())]
        if form.box.get_parent() is not None:
            form.box.get_parent().remove(form.box)
        for p in [p for p in panes if p.monitor not in monitors]:
            panes.remove(p)
            GtkSessionLock.unmap_lock_window(p.window)
            p.window.destroy()
        places = [(g.x, g.y, g.width, g.height) for g in (m.get_geometry() for m in monitors)]
        at = main_monitor(places)
        if at is None:
            return               # no monitor now: the compositor keeps the screen shut, and the next one brings this back
        provider.load_from_data(css(scale_for(places[at][3])).encode())
        form.scroll.set_max_content_width(round(places[at][2] * 0.8))
        new = []
        for m in [monitors[at], *(m for m in monitors if m is not monitors[at])]:   # the main one first: it gets the keyboard
            pane = next((p for p in panes if p.monitor is m), None)
            if pane is None:
                pane = Pane(m)
                new.append(pane)
            else:
                panes.remove(pane)
            panes.append(pane)
        panes[0].box.pack_start(form.box, False, False, 18)
        show_time()
        for p in new:
            lock.new_surface(p.window, p.monitor)
            p.window.show_all()
        form.name_part.set_visible(form.door.person is None)
        form.focus()

    def show_time():
        now, today = clock()
        power = battery()
        for p in panes:
            for label, text in ((p.time, now), (p.date, today), (p.battery, power)):
                if label.get_text() != text:
                    label.set_text(text)

    def tick():
        """Once a second, for as long as this program runs."""
        or_end(lambda: (show_time(), form.tick()))()
        return True

    def locked(_):
        GLib.timeout_add(COVERED_AFTER, or_end(say_ready))

    def say_ready():
        state["locked"] = True
        process_name()           # from now on onemind-display takes this process for a lock
        if ready is not None:
            try:
                os.write(ready, b"\n")
                os.close(ready)
            except OSError:
                pass             # the keeper is gone; the screen is locked all the same

    lock.connect("locked", locked)
    lock.connect("finished", lambda _: os._exit(DENIED))   # refused: something else holds the lock
    # Not above GDK's own priority: such a callback runs while GDK holds its place to read from the compositor, and the
    # sync in unlock would then wait for itself for good (gdkeventsource.c, wl_display_prepare_read).
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, unlock)
    lock.lock_lock()             # first, before anything is drawn: the screen is covered as early as possible
    form = Form()
    arrange()
    Gdk.Screen.get_default().connect("monitors-changed", or_end(arrange))
    display.connect("monitor-added", lambda *_: GLib.idle_add(or_end(arrange)))
    display.connect("monitor-removed", lambda *_: GLib.idle_add(or_end(arrange)))
    GLib.timeout_add_seconds(1, tick)
    tick()
    Gtk.main()
    return BROKEN                # nothing ends the loop


if __name__ == "__main__":
    keep_to_itself()
    sys.exit(run(ready_fd(sys.argv[1:])))
