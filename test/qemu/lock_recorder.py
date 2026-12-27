#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""F84's recorder (CRITERIA-FIRSTBOOT.md section 73, WO-134): what the box's screen session starts, and when its lock's
file says "locked".

firstboot.py puts this file on the box and hands systemd a unit for one start of the virtual machine; the image is not
changed. It runs as root from before the sign-in service until after the lock, looks again and again, and only reads:

  python3 -I lock_recorder.py /run/onemind-f84.json

Each look reads the file named by ONEMIND_SCREEN_READY, then the processes of the screen's account, then the file again.
So every program is known to have been there before or after the file changed, however slow the look was. The kernel's own
times (a process's start, the file's writing) are kept for the one look in which both appear. firstboot.py's f84_judge
gives the verdict. Program names are written down; an address, a page or any other argument never is."""
import json, os, pwd, sys, time

ACCOUNT, COMPOSITOR, ADDRESS = "onemind-kiosk", "labwc", b"ONEMIND_SCREEN_READY="
SIGN_IN = "onemind-sign-in"
SIGN_IN_ENTRY = ["/usr/bin/python3", "-I", "/usr/lib/onemind/onemind_sign_in.py", "--ready-fd"]
LOCKS = {"swaylock", SIGN_IN}
# A process's name in /proc is cut to 15 characters.
WINDOWS = {"chromium", "foot", "footclient", "thunar", "fuzzel", "waybar", "mako"}
NO_WINDOW = LOCKS | {COMPOSITOR, "Xwayland", "xkbcomp", "swayidle", "kanshi", "wlopm", "wlr-randr", "grim", "wl-copy",
             "wl-paste", "lisgd", "xdg-desktop-por", "pipewire", "pipewire-pulse", "wireplumber"}
LIBRARIES = (b"/libwayland-client.so", b"/libX11.so", b"/libxcb.so")
LAUNCHER, SESSION_MODES = "onemind-desktop", ("", "desktop", "kiosk")
LAUNCHER_PARTS = {"dashboard", "browser", "terminal", "files", "launcher", "run", "app", "open", "launch-request"}
# What a program is to the rule: no window; a window by its name; a window by a library it loaded; cannot be told.
NONE, WINDOW, LIBRARY, UNKNOWN = "", "window", "window library", "cannot be named"
REST, REST_EARLY, SLOW = 0.010, 0.040, 0.050
SESSION_WITHIN, LOCK_SEEN_WITHIN, FILE_WITHIN, AFTER = 900, 400, 6, 10   # seconds the recorder waits, never a verdict


def read(path):
    """The file's bytes, or None when it cannot be read."""
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


class Recorder:
    def __init__(self, uid, proc="/proc", clock=None, wall=time.time, ticks=None):
        self.uid, self.proc, self.wall = uid, proc, wall
        # The clock a process's start is counted on: seconds since the machine started, also while it slept.
        self.clock = clock or (lambda: time.clock_gettime(time.CLOCK_BOOTTIME))
        self.ticks = ticks or os.sysconf("SC_CLK_TCK")
        self.path = self.session = self.lock = self.locked = self.written = self.first_after = self.last = None
        self.text, self.late, self.busy = "", False, False
        self.programs, self.gaps, self.looks, self.ended = {}, [], 0, 0

    def owned(self, pid):
        """True when the process runs as the screen's account. The folder of a process that hides itself from other
        programs belongs to root, so the kernel's own word (the effective user) is read then."""
        try:
            if os.stat(f"{self.proc}/{pid}").st_uid == self.uid:
                return True
        except OSError:
            return False
        users = (read(f"{self.proc}/{pid}/status") or b"").partition(b"\nUid:")[2].split(None, 2)
        return len(users) > 1 and users[1] == str(self.uid).encode()

    def read_file(self):
        """Notes the first moment the file says "locked", and when it was written on the clock of a process's start."""
        if self.path is None or self.locked is not None:
            return
        try:
            with open(self.path, "rb") as f:
                text, changed = f.read(200), os.fstat(f.fileno()).st_mtime
        except OSError:
            return
        self.text = text.split(b"\n")[0].decode("utf-8", "replace")[:60]
        if self.text == "locked":
            self.locked = self.clock()
            self.written = changed - (self.wall() - self.locked)

    def program(self, pid):
        """(start, name in /proc, name to write down, what it is) of a process, or None when it ended meanwhile."""
        stat, comm = read(f"{self.proc}/{pid}/stat"), read(f"{self.proc}/{pid}/comm")
        name = (comm or b"").strip().decode("utf-8", "replace")
        if not stat or not name:
            if self.owned(pid):
                return None, "", "", UNKNOWN
            self.ended += 1
            return None
        fields = stat.rpartition(b")")[2].split()
        ended, started = fields[0] == b"Z", int(fields[19]) / self.ticks
        if name.lower() in WINDOWS or name.startswith("chrom"):
            return started, name, name, WINDOW
        if name in NO_WINDOW:
            return started, name, name, NONE
        label = name
        if name == LAUNCHER or name.startswith("python"):
            words = [w.decode("utf-8", "replace") for w in (read(f"{self.proc}/{pid}/cmdline") or b"").split(b"\0")[:-1]]
            files = [os.path.basename(w) for w in words]
            if not words:   # between two programs, or ended: which part of OneMind it is cannot be read (yet)
                return started, name, name, UNKNOWN
            # The shipped lock uses Wayland before it signals readiness and names itself onemind-sign-in.
            if words[:4] == SIGN_IN_ENTRY and len(words) == 5 and words[4].isdigit():
                return started, name, SIGN_IN, NONE
            if LAUNCHER in files:
                part = "".join(words[files.index(LAUNCHER) + 1:][:1])
                if part in SESSION_MODES:
                    return started, name, LAUNCHER, NONE
                return started, name, f"{LAUNCHER} {part if part in LAUNCHER_PARTS else 'other'}", WINDOW
            label = " ".join([name, *[f for f in files if f.endswith(".py")][:1]])
        loaded = read(f"{self.proc}/{pid}/maps")
        if loaded is None:
            return started, name, label, UNKNOWN if self.owned(pid) and not ended else NONE
        return started, name, label, LIBRARY if any(lib in loaded for lib in LIBRARIES) else NONE

    def look(self):
        begin, before_file = self.clock(), self.locked is None
        self.looks += 1
        if self.session is not None and before_file:
            self.gaps.append(begin - self.last)
        self.last = begin
        self.read_file()
        locks, new = [], []
        for pid in [int(n) for n in os.listdir(self.proc) if n.isdigit()]:
            if not self.owned(pid):
                continue
            self.busy = True
            found = self.program(pid)
            if found is None:
                continue
            started, name, label, kind = found
            if name == COMPOSITOR:
                self.session = self.clock() if self.session is None else self.session
                if self.path is None:   # again at every look until it is there: its environment can still be empty
                    for value in (read(f"{self.proc}/{pid}/environ") or b"").split(b"\0"):
                        if value.startswith(ADDRESS) and len(value) > len(ADDRESS):
                            self.path = os.fsdecode(value[len(ADDRESS):])
            elif name in LOCKS and self.lock is None:
                locks.append(started)
            known = self.programs.get((pid, started, name))
            if known:
                # It gets its arguments and loads its libraries a moment after its name. Once it was read, that it can no
                # longer be read says only that it ended.
                if known["kind"] in (NONE, UNKNOWN) and kind != UNKNOWN:
                    known.update(name=label, kind=kind)
            elif before_file:
                self.programs[pid, started, name] = entry = {"name": label, "kind": kind, "started": started,
                                                             "seen": self.clock(), "same_look": False}
                new.append(entry)
            elif kind in (WINDOW, LIBRARY) and self.first_after is None:
                self.first_after = {"name": label, "started": started, "seen": self.clock()}
        if locks:
            self.lock = min(locks)
        self.read_file()
        if self.session is None:
            self.programs.clear()   # the rule starts with the session's compositor
        self.late = self.late or (self.looks == 1 and self.session is not None)
        if self.locked is not None:
            for entry in new:
                entry["same_look"] = True

    def done(self, began):
        now = self.clock()
        if self.session is None:
            return now - began > SESSION_WITHIN
        if self.locked is not None:
            return self.first_after is not None or now - self.locked > AFTER
        return now - self.session > LOCK_SEEN_WITHIN if self.lock is None else now - self.lock > FILE_WITHIN

    def run(self, sleep=time.sleep):
        began = self.clock()
        while True:
            self.look()
            if self.done(began):
                return self.facts()
            sleep(REST if self.busy else REST_EARLY)

    def facts(self):
        def ms(start, end):
            return None if start is None or end is None else round((end - start) * 1000)

        def at(value):
            return None if value is None else round(value, 3)
        programs = [dict(p, started=at(p["started"]), seen=at(p["seen"]), ms_seen_to_locked=ms(p["seen"], self.locked))
                    for p in self.programs.values() if p["kind"]]
        after = self.first_after and dict(self.first_after, started=at(self.first_after["started"]),
                                          seen=at(self.first_after["seen"]))
        return {"session": at(self.session), "late": self.late, "address": self.path is not None, "lock": at(self.lock),
                "locked": at(self.locked), "written": at(self.written), "text": self.text,
                "ms_session_to_lock": ms(self.session, self.lock), "ms_lock_to_locked": ms(self.lock, self.locked),
                "programs": programs, "first_after": after,
                "ms_locked_to_first_after": ms(self.locked, after and after["seen"]),
                "others": sorted({p["name"] for p in self.programs.values() if not p["kind"]}), "ended_unread": self.ended,
                "looks": self.looks, "longest_gap_ms": round(max(self.gaps, default=0) * 1000),
                "gaps_over_50_ms": sum(g > SLOW for g in self.gaps)}


def main(out):
    facts = Recorder(pwd.getpwnam(ACCOUNT).pw_uid).run()
    with open(out + ".tmp", "w") as f:
        json.dump(facts, f)
    os.replace(out + ".tmp", out)   # there means whole


if __name__ == "__main__":
    main(sys.argv[1])
