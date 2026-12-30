# SPDX-License-Identifier: Apache-2.0
"""WO-91 point 6, the output only: tells the gateway which kind of output the box's own screen plays through now.

Debian does the sound: PipeWire, with WirePlumber choosing the output. pactl (pulseaudio-utils) reads it over PipeWire's
PulseAudio socket of this session. This module only looks: it changes nothing and asks for nothing that records.

Every few seconds, while a person's session on this screen is live and unlocked, it writes one small file beside
outputs.json: {"report": "<text>", "mac": "<hex>"}. The text says the state, the kind of output from a closed list, the
level, whether it is off, and the time since the box started. It carries no name, serial number or address. The mac is
HMAC-SHA256 with the seat's launch generation as the key: a random value that only the gateway and programs of the
screen's account know, and only while that seat is live. It is never written, so a file of another box or session does
not pass. The limit: any program of the screen's own account can learn the value, so that account is the boundary.

It runs in a thread of its own, because the loop that locks the screen must never wait for a sound server."""
import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
import threading
import time

OUT = "/run/onemind-display/sound.json"   # the folder belongs to onemind-display.service; none is made here
PACTL = "/usr/bin/pactl"
PURPOSE = b"onemind sound report 1\n"     # also in core/onemind_core/sound.py
EVERY, TIMEOUT, MAX_ANSWER = 3.0, 2, 262_144
NOT_REAL = ("onemind-stream-sink", "auto_null")   # OneMind's sink for streamed apps; the sound server's stand-in for no card
KINDS = ("speakers", "headphones", "monitor", "bluetooth", "other")
PORTS = {"Speaker": "speakers", "Headphones": "headphones", "Headset": "headphones", "HDMI": "monitor", "Bluetooth": "bluetooth"}
EMPTY = {"kind": None, "level": None, "muted": None}
_GENERATION = re.compile(r"[0-9a-f]{32}")


def _boot_ms():
    """The kernel's clock since the start, sleep included: the gateway reads the same one, and nobody can set it."""
    return time.clock_gettime_ns(getattr(time, "CLOCK_BOOTTIME", time.CLOCK_MONOTONIC)) // 1_000_000


def _said(state):
    return {"state": state, **EMPTY}


def describe(default, sinks):
    """The chosen output in the report's words. "ready" needs device.api, which pipewire-pulse copies from the sound
    card behind the output (alsa, alsa:acp) and WirePlumber sets for a Bluetooth device (bluez5). The HARDWARE flag alone
    proves nothing: pipewire-pulse 1.4.2 sets it on everything not marked virtual (pulse-server.c). It is asked for as well, so an output
    that is marked virtual never passes. A card that Linux itself only plays (snd-dummy, snd-aloop) still counts as one."""
    if not isinstance(sinks, list) or not all(isinstance(s, dict) for s in sinks):
        return _said("unreadable")
    chosen = [s for s in sinks if s.get("name") == default]
    if not default or default in NOT_REAL or not chosen:
        return _said("no_output")
    sink = chosen[0]
    flags, props, ports, volume = (sink.get(k) for k in ("flags", "properties", "ports", "volume"))
    ports = [] if ports is None else ports
    if (len(chosen) != 1 or not isinstance(flags, list) or not isinstance(props, dict) or not isinstance(ports, list)
            or not all(isinstance(p, dict) for p in ports) or not isinstance(sink.get("mute"), bool)
            or not isinstance(volume, dict) or not volume):
        return _said("unreadable")
    levels = set()
    for channel in volume.values():
        value = channel.get("value_percent") if isinstance(channel, dict) else None
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,3}%", value):
            return _said("unreadable")
        levels.add(int(value[:-1]))
    api = props.get("device.api")
    if "HARDWARE" not in flags or api not in ("alsa", "alsa:acp", "bluez5") or props.get("node.virtual") not in (None, "false"):
        return _said("unconfirmed")
    port = next((p for p in ports if p.get("name") == sink.get("active_port")), {})
    if port.get("availability") == "not available":
        return _said("no_output")
    kind = "bluetooth" if api == "bluez5" else PORTS.get(str(port.get("type")), "other")
    return {"state": "ready", "kind": kind, "level": levels.pop() if len(levels) == 1 else None, "muted": sink["mute"]}


class SoundReport:
    def __init__(self, env, out=OUT, run=subprocess.run, boot_ms=_boot_ms):
        runtime = env.get("XDG_RUNTIME_DIR", "")
        self.socket = os.path.join(runtime, "pulse", "native")
        # Only this session's own server: PULSE_SERVER or a settings file could name another machine.
        self.env = {"XDG_RUNTIME_DIR": runtime, "LC_ALL": "C"}
        self.out, self.run, self.boot_ms = out, run, boot_ms
        self.generation = None
        self.stopped = threading.Event()

    def observe(self, seat):
        """What the gateway said about the seat in the loop's last round."""
        value = seat.get("launch_generation") if isinstance(seat, dict) and seat.get("state") == "live" else None
        self.generation = value if isinstance(value, str) and _GENERATION.fullmatch(value) else None

    def _ask(self, *words):
        done = self.run([PACTL, f"--server=unix:{self.socket}", *words], env=self.env, stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=TIMEOUT, check=False)
        return done.stdout if done.returncode == 0 else None

    def look(self):
        if not os.path.exists(self.socket):
            return _said("no_server")
        try:
            default = self._ask("get-default-sink")
            sinks = self._ask("--format=json", "list", "sinks") if default is not None else None
        except (OSError, subprocess.SubprocessError):
            return _said("no_server")
        if sinks is None:
            return _said("no_server")
        if len(sinks) > MAX_ANSWER:
            return _said("unreadable")
        try:
            return describe(default.decode().strip(), json.loads(sinks))
        except (ValueError, RecursionError):
            return _said("unreadable")

    def step(self):
        """One look and one report. False when nothing was written."""
        generation = self.generation
        if generation is None:
            return False
        at = self.boot_ms()   # before the look: a slow answer counts as an old one
        said = self.look()
        if self.generation != generation:
            return False      # the person locked, left or changed while it looked
        text = json.dumps({"version": 1, "boot_ms": at, **said})
        mac = hmac.new(generation.encode(), PURPOSE + text.encode(), hashlib.sha256).hexdigest()
        tmp = self.out + ".tmp"
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o644)
            with os.fdopen(fd, "w") as f:
                os.fchmod(fd, 0o644)   # the session's umask is 0077, and the gateway is another account
                f.write(json.dumps({"report": text, "mac": mac}))
            os.replace(tmp, self.out)
        except OSError:
            return False
        return True

    def follow(self):
        while not self.stopped.wait(EVERY):
            try:
                self.step()
            except Exception as e:  # a surprise in one look must not end the reports for this session
                print(f"sound: {type(e).__name__} while reading the output", file=sys.stderr, flush=True)

    def start(self):
        threading.Thread(target=self.follow, name="sound-report", daemon=True).start()

    def stop(self):
        self.generation = None
        self.stopped.set()
