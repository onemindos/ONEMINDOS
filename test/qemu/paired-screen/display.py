# SPDX-License-Identifier: Apache-2.0
"""Private X11 frontend witness. Uses only root-window lifecycle events."""
from contextlib import contextmanager
import ctypes as C
import os
from pathlib import Path
import struct
import subprocess
import time

from noble_inputs import require
from runtime import executable

DISPLAY = ":91"
AUTHORITY = Path("/tmp/probe.Xauthority")


def authority(cookie):
    fields = (b"", b"91", b"MIT-MAGIC-COOKIE-1", cookie)
    return struct.pack(">H", 65535) + b"".join(struct.pack(">H", len(item)) + item for item in fields)


def mapped_after(events, mapped):
    for kind, window in events:
        if kind == 19:
            mapped.add(window)
        if kind in (17, 18):
            mapped.discard(window)
    return mapped


class WindowEvent(C.Structure):
    _fields_ = [("kind", C.c_int), ("serial", C.c_ulong), ("synthetic", C.c_int),
                ("display", C.c_void_p), ("event", C.c_ulong), ("window", C.c_ulong)]


class XEvent(C.Union):
    _fields_ = [("window", WindowEvent), ("padding", C.c_long * 24)]


class Witness:
    def __init__(self, environment):
        # Xlib reads these variables in-process. Both point into this private namespace.
        os.environ.update(environment)
        self.lib = C.CDLL("libX11.so.6")
        signatures = {
            "XOpenDisplay": ([C.c_char_p], C.c_void_p),
            "XDefaultRootWindow": ([C.c_void_p], C.c_ulong),
            "XSelectInput": ([C.c_void_p, C.c_ulong, C.c_long], C.c_int),
            "XSync": ([C.c_void_p, C.c_int], C.c_int),
            "XPending": ([C.c_void_p], C.c_int),
            "XNextEvent": ([C.c_void_p, C.POINTER(XEvent)], C.c_int),
            "XCloseDisplay": ([C.c_void_p], C.c_int),
        }
        for name, (args, result) in signatures.items():
            function = getattr(self.lib, name)
            function.argtypes, function.restype = args, result
        self.connection = self.lib.XOpenDisplay(DISPLAY.encode())
        self.mapped = set()
        if self.connection:
            root = self.lib.XDefaultRootWindow(self.connection)
            self.lib.XSelectInput(self.connection, root, 1 << 19)
            self.lib.XSync(self.connection, 0)

    def visible(self):
        self.lib.XSync(self.connection, 0)
        updates = []
        while self.lib.XPending(self.connection):
            require(len(updates) < 4096)
            event = XEvent()
            self.lib.XNextEvent(self.connection, C.byref(event))
            if not event.window.synthetic:
                updates.append((event.window.kind, event.window.window))
        return bool(mapped_after(updates, self.mapped))

    def close(self):
        self.lib.XCloseDisplay(self.connection)


@contextmanager
def frontend(prefix, board, caps):
    with AUTHORITY.open("xb") as stream:
        stream.write(authority(os.urandom(16)))
    env = {"DISPLAY": DISPLAY, "XAUTHORITY": str(AUTHORITY)}
    command = caps + executable(prefix, board, "Xvfb") + [
        DISPLAY, "-auth", str(AUTHORITY), "-nolisten", "tcp", "-noreset",
        "-screen", "0", "1024x768x24", "-fp", "built-ins",
        "-xkbdir", str(prefix / "usr/share/X11/xkb"),
    ]
    with subprocess.Popen(command, env={"PATH": "/usr/bin:/bin"}, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as server:
        witness = None
        try:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline and server.poll() is None:
                candidate = Witness(env)
                if candidate.connection:
                    witness = candidate
                    break
                time.sleep(0.2)
            require(witness is not None)
            yield env, witness
        finally:
            if witness:
                witness.close()
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
