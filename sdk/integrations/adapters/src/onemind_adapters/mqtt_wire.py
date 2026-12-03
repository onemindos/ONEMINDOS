# SPDX-License-Identifier: Apache-2.0
"""A minimal MQTT 3.1.1 client (QoS 0 only), written from the OASIS spec, for the mapped adapter.

CONNECT/CONNACK, SUBSCRIBE/SUBACK, PUBLISH both ways, PINGREQ. Source:
https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/mqtt-v3.1.1.html. Enough for status topics and
command topics on a local broker such as Mosquitto (Debian package `mosquitto`).
"""

from __future__ import annotations

import socket
import struct
import threading
from collections.abc import Callable


def _str(s: str) -> bytes:
    raw = s.encode()
    return struct.pack(">H", len(raw)) + raw


def packet(kind: int, body: bytes, flags: int = 0) -> bytes:
    n, size = len(body), bytearray()
    while True:
        byte, n = n % 128, n // 128
        size.append(byte | (0x80 if n else 0))
        if not n:
            return bytes([kind << 4 | flags]) + bytes(size) + body


def read_packet(sock: socket.socket) -> tuple[int, bytes]:
    def exact(n: int) -> bytes:
        data = b""
        while len(data) < n:
            chunk = sock.recv(n - len(data))
            if not chunk:
                raise ConnectionError("broker closed the connection")
            data += chunk
        return data
    head, length, shift = exact(1)[0], 0, 0
    while True:
        b = exact(1)[0]
        length |= (b & 0x7F) << shift
        shift += 7
        if not b & 0x80:
            break
    return head, exact(length)


class Client:
    def __init__(self, host: str, port: int, client_id: str, *, username: str = "", password: str = ""):
        self.sock = socket.create_connection((host, port), timeout=5)
        flags, payload = 0x02, _str(client_id)  # clean session
        if username:
            flags, payload = flags | 0x80, payload + _str(username)
        if password:
            flags, payload = flags | 0x40, payload + _str(password)
        self.lock = threading.Lock()
        self.sock.sendall(packet(1, _str("MQTT") + bytes([4, flags]) + struct.pack(">H", 30) + payload))
        head, body = read_packet(self.sock)
        if head >> 4 != 2 or len(body) < 2 or body[1] != 0:
            raise ConnectionError("the broker refused the connection")
        self.sock.settimeout(15)

    def subscribe(self, topics: list[str]) -> None:
        body = struct.pack(">H", 1) + b"".join(_str(t) + b"\0" for t in topics)
        with self.lock:
            self.sock.sendall(packet(8, body, 0x2))

    def publish(self, topic: str, payload: bytes) -> None:
        with self.lock:
            self.sock.sendall(packet(3, _str(topic) + payload))

    def loop(self, on_message: Callable[[str, bytes], None], stop: threading.Event) -> None:
        """Deliver PUBLISH packets until stopped or the broker goes away; ping when idle."""
        while not stop.is_set():
            try:
                head, body = read_packet(self.sock)
            except TimeoutError:
                with self.lock:
                    self.sock.sendall(packet(12, b""))
                continue
            if head >> 4 == 3:
                n = struct.unpack(">H", body[:2])[0]
                start = 2 + n + (2 if (head >> 1) & 0x3 else 0)
                on_message(body[2:2 + n].decode("utf-8", "replace"), body[start:])

    def close(self) -> None:
        try:
            self.sock.sendall(packet(14, b""))
        except OSError:
            pass
        self.sock.close()
